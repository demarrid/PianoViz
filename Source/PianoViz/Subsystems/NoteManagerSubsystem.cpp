#include "Subsystems/NoteManagerSubsystem.h"

#include "Actors/FallingNoteActor.h"
#include "Actors/PianoKeyActor.h"
#include "Engine/World.h"
#include "Misc/App.h"
#include "Notation/Engraver.h"
#include "Parsing/SheetMusicParser.h"
#include "Tickable.h"
#include "Algo/BinarySearch.h"
#include <algorithm>

static TAutoConsoleVariable<float> CVarHumanize(TEXT("piano.Humanize"), 1.f,
	TEXT("Timing and touch variation when playing a score. 0 keeps the written rhythm exactly."));
static TAutoConsoleVariable<float> CVarExpression(TEXT("piano.Expression"), 1.f,
	TEXT("Phrasing and balance when playing a score. 0 keeps only the written dynamics."));

// A piece starts after a count-in that lets its first notes fall. Anywhere else the
// lead only has to outlast the pipe and one audio buffer.
static constexpr double CountIn = 1.2;
static constexpr double ResumeLead = .07;
// Events go to the instrument this early. A tempo change has to wait as long.
static constexpr double SendEarly = .4;
static constexpr double SparkTime = .6;

/** Real time, like the audio device. Offscreen tests run on their fixed step instead. */
static double ClockNow()
{
	return FApp::UseFixedTimeStep() ? FApp::GetCurrentTime() : FPlatformTime::Seconds();
}

// ---------------------------------------------------------------------------
// Lifecycle
// ---------------------------------------------------------------------------

void UNoteManagerSubsystem::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);
#if PLATFORM_WINDOWS
	const FString Exe = FPaths::ConvertRelativePathToFull(FPaths::ProjectDir() / TEXT("Instrument/Bin/PianoHost.exe"));
	void* ReadEnd = nullptr;
	if (!FParse::Param(FCommandLine::Get(),TEXT("nosound")) && FPaths::FileExists(Exe)
	    && FPlatformProcess::CreatePipe(ReadEnd, HostInput, true))
	{
		Host = FPlatformProcess::CreateProc(*Exe, TEXT(""), false, true, true, nullptr, 0, nullptr, nullptr, ReadEnd);
		FPlatformProcess::ClosePipe(ReadEnd, nullptr);
		UE_LOG(LogTemp, Log, TEXT("[PianoViz] Felt host started: %d"), Host.IsValid());
	}
#endif

	ResetLiveClock();

	// Register a global tick via FTSTicker so we don't rely on the actor tick.
	TickHandle = FTSTicker::GetCoreTicker().AddTicker(
		FTickerDelegate::CreateUObject(this, &UNoteManagerSubsystem::TickInternal),
		0.f);
}

void UNoteManagerSubsystem::SendNote(int32 Note, int32 Velocity)
{
	SendLine(FString::Printf(TEXT("%d %d\n"), Note, Velocity));
}

void UNoteManagerSubsystem::SendLine(const FString& Line)
{
	if (HostInput && HasInstrument()) FPlatformProcess::WritePipe(HostInput, Line);
}

void UNoteManagerSubsystem::Deinitialize()
{
	FTSTicker::GetCoreTicker().RemoveTicker(TickHandle);
	SendNote(-1, 0);
	if (HostInput) FPlatformProcess::ClosePipe(nullptr, HostInput);
	HostInput = nullptr;
	if (Host.IsValid()) FPlatformProcess::CloseProc(Host);
	Super::Deinitialize();
}

// Adapter so FTSTicker can call our Tick
bool UNoteManagerSubsystem::TickInternal(float DeltaTime)
{
	Tick(DeltaTime);
	return true;
}

void UNoteManagerSubsystem::Tick(float DeltaTime)
{
	// The picture follows in UpdateRoll. The instrument is fed here even when nothing is drawn.
	if (bIsPlayingBack) SendAhead();
	if (!LoadedScore.IsEmpty() && CurrentMode == EPianoVizMode::Live)
	{
		AdvanceScore(DeltaTime);
	}
}

// ---------------------------------------------------------------------------
// Setup
// ---------------------------------------------------------------------------

void UNoteManagerSubsystem::RegisterKeyActor(int32 MidiNote, APianoKeyActor* Actor)
{
	KeyActors.Add(MidiNote, Actor);
}

void UNoteManagerSubsystem::SetNoteBarMaterial(UMaterialInterface* InMaterial)
{
	NoteBarMaterial = InMaterial;
}

void UNoteManagerSubsystem::SetFallingNoteClass(TSubclassOf<AFallingNoteActor> InClass)
{
	FallingNoteClass = InClass;
}

void UNoteManagerSubsystem::SetMode(EPianoVizMode NewMode)
{
	if (NewMode != CurrentMode)
	{
		// The two directions never share the screen.
		ClearRoll();
		if (NewMode != EPianoVizMode::Playback) ResetLiveClock();
	}
	CurrentMode = NewMode;
}

APianoKeyActor* UNoteManagerSubsystem::GetKeyActor(int32 MidiNote) const
{
	if (const TObjectPtr<APianoKeyActor>* Found = KeyActors.Find(MidiNote))
	{
		return Found->Get();
	}
	return nullptr;
}

// ---------------------------------------------------------------------------
// Note events
// ---------------------------------------------------------------------------

void UNoteManagerSubsystem::HandleNoteOn(int32 MidiNote, int32 Velocity)
{
	if (Velocity == 0)
	{
		// Some devices send note_on with velocity 0 as note_off
		HandleNoteOff(MidiNote);
		return;
	}
	// Playing along lights the keys. Playing after the end returns to live mode.
	if (CurrentMode == EPianoVizMode::Playback && bFinished) StopPlayback();

	SendNote(MidiNote, Velocity);
	KeyDown(MidiNote, Velocity, -1);
	if (CurrentMode != EPianoVizMode::Playback)
	{
		EndLiveNote(MidiNote);
		FRollNote& Note = LiveRoll.AddDefaulted_GetRef();
		Note.Start = LiveTime();
		Note.Pitch = MidiNote;
	}

	if (bIsRecording)
	{
		FRecordedEvent Ev;
		Ev.MidiNote         = MidiNote;
		Ev.Velocity         = Velocity;
		Ev.TimestampSeconds = LiveTime();
		Ev.bIsNoteOn        = true;
		RecordingBuffer.Add(Ev);
	}

	// Score matching
	if (!LoadedScore.IsEmpty() && CurrentMode == EPianoVizMode::Live)
	{
		const bool bCorrect = TryMatchScoreNote(MidiNote);
		OnScoreNoteMatched.Broadcast(MidiNote, bCorrect);
	}
}

void UNoteManagerSubsystem::HandleNoteOff(int32 MidiNote)
{
	SendNote(MidiNote, 0);
	KeyUp(MidiNote);
	EndLiveNote(MidiNote);

	if (bIsRecording)
	{
		FRecordedEvent Ev;
		Ev.MidiNote         = MidiNote;
		Ev.Velocity         = 0;
		Ev.TimestampSeconds = LiveTime();
		Ev.bIsNoteOn        = false;
		RecordingBuffer.Add(Ev);
	}
}

void UNoteManagerSubsystem::HandlePedal(int32 Controller, int32 Value)
{
	SendLine(FString::Printf(TEXT("C %d %d\n"), Controller, Value));
	if (!bIsRecording) return;
	FRecordedEvent Ev;
	Ev.Status           = 0xB0;
	Ev.MidiNote         = Controller;
	Ev.Velocity         = Value;
	Ev.bIsNoteOn        = false;
	Ev.TimestampSeconds = LiveTime();
	RecordingBuffer.Add(Ev);
}

void UNoteManagerSubsystem::KeyDown(int32 MidiNote, int32 Velocity, int32 Hand)
{
	if (APianoKeyActor* Key = GetKeyActor(MidiNote)) Key->OnNoteOn(Velocity, GetHandColor(MidiNote, Hand));
	OnNoteOn.Broadcast(MidiNote, Velocity);
}

void UNoteManagerSubsystem::KeyUp(int32 MidiNote)
{
	if (APianoKeyActor* Key = GetKeyActor(MidiNote)) Key->OnNoteOff();
	OnNoteOff.Broadcast(MidiNote);
}

void UNoteManagerSubsystem::ReleaseKeys()
{
	TArray<int32> Held;
	PlaybackHolds.GetKeys(Held);
	PlaybackHolds.Reset();
	for (int32 Note : Held) KeyUp(Note);
}

FLinearColor UNoteManagerSubsystem::GetHandColor(int32 MidiNote, int32 Hand)
{
	return Hand == 0 ? FLinearColor(.05f, 1.f, .26f) : Hand == 1 ? FLinearColor(.05f, .36f, 1.f) : APianoKeyActor::GetNoteColor(MidiNote);
}

// ---------------------------------------------------------------------------
// Roll. Every height is a time difference times NoteBarSpeed.
// ---------------------------------------------------------------------------

void UNoteManagerSubsystem::SetRollView(float KeyZ, float TopZ, float LeftX)
{
	RollKeyZ = KeyZ;
	RollTopZ = TopZ;
	RollLeftX = LeftX;
}

FVector UNoteManagerSubsystem::GetRollPoint(float Seconds) const
{
	return FVector(RollLeftX, -60.f, RollKeyZ + Seconds * NoteBarSpeed);
}

double UNoteManagerSubsystem::LiveTime() const
{
	return ClockNow() - LiveStart;
}

void UNoteManagerSubsystem::ResetLiveClock()
{
	for (FRollNote& Note : LiveRoll) HideBar(Note);
	LiveRoll.Reset();
	LiveStart = ClockNow();
	LiveClock.Reset(0, 0, LiveBPM / 60.);
}

void UNoteManagerSubsystem::ShowBar(FRollNote& Note, double Bottom, double Top, double Struck, double Released)
{
	AFallingNoteActor* Bar = Note.Bar.Get();
	if (!Bar)
	{
		UWorld* World = GetWorld();
		const APianoKeyActor* Key = GetKeyActor(Note.Pitch);
		if (!World || !FallingNoteClass || !Key) return;
		while (!Bar && !SpareBars.IsEmpty()) Bar = SpareBars.Pop().Get();
		if (!Bar) Bar = World->SpawnActor<AFallingNoteActor>(FallingNoteClass, FTransform::Identity);
		if (!Bar) return;
		Bar->Assign(Note.Pitch, RollKeyZ, Key->GetKeyTopCenter().X, Key->GetActorScale3D().X * 100.f,
			GetHandColor(Note.Pitch, Note.Hand), NoteBarMaterial);
		Note.Bar = Bar;
	}
	Bar->Place(RollKeyZ + float(FMath::Max(Bottom, 0.) * NoteBarSpeed), RollKeyZ + float(Top * NoteBarSpeed), float(Struck), float(Released));
}

void UNoteManagerSubsystem::HideBar(FRollNote& Note)
{
	if (AFallingNoteActor* Bar = Note.Bar.Get())
	{
		Bar->Retire();
		SpareBars.Add(Bar);
	}
	Note.Bar.Reset();
}

void UNoteManagerSubsystem::ClearRoll()
{
	for (int32 Index : ShownNotes) if (PlaybackRoll.IsValidIndex(Index)) HideBar(PlaybackRoll[Index]);
	ShownNotes.Reset();
	for (FRollNote& Note : LiveRoll) HideBar(Note);
	LiveRoll.Reset();
}

void UNoteManagerSubsystem::EndLiveNote(int32 MidiNote)
{
	for (int32 i = LiveRoll.Num() - 1; i >= 0; --i)
		if (LiveRoll[i].Pitch == MidiNote && LiveRoll[i].End < 0) { LiveRoll[i].End = LiveTime(); return; }
}

void UNoteManagerSubsystem::UpdateRoll()
{
	if (CurrentMode == EPianoVizMode::Playback)
	{
		if (bIsPlayingBack) AdvancePlayback(FMath::Max(PositionFloor, PlaybackClock.At(ClockNow())));
		ShowPlaybackBars();
	}
	else ShowLiveBars();
}

void UNoteManagerSubsystem::ShowPlaybackBars()
{
	const double Ahead = (RollTopZ - RollKeyZ) / NoteBarSpeed;
	const int32 First = Algo::UpperBound(PlaybackRollEnds, Position - SparkTime);
	TSet<int32> Now;
	for (int32 i = First; i < PlaybackRoll.Num() && PlaybackRoll[i].Start < Position + Ahead; ++i)
	{
		FRollNote& Note = PlaybackRoll[i];
		if (Note.End < Position - SparkTime) continue;
		ShowBar(Note, Note.Start - Position, Note.End - Position, Position - Note.Start, Position - Note.End);
		Now.Add(i);
	}
	for (int32 i : ShownNotes) if (!Now.Contains(i)) HideBar(PlaybackRoll[i]);
	ShownNotes = MoveTemp(Now);
}

void UNoteManagerSubsystem::ShowLiveBars()
{
	const double Now = LiveTime();
	const double Ahead = (RollTopZ - RollKeyZ) / NoteBarSpeed;
	for (int32 i = 0; i < LiveRoll.Num();)
	{
		FRollNote& Note = LiveRoll[i];
		const double Bottom = Note.End < 0 ? 0 : Now - Note.End;
		if (Bottom > Ahead)
		{
			// Off the top of the screen, at full brightness.
			HideBar(Note);
			LiveRoll.RemoveAt(i);
			continue;
		}
		ShowBar(Note, Bottom, FMath::Max(Now - Note.Start, 0.), Now - Note.Start, Bottom);
		++i;
	}
}

void UNoteManagerSubsystem::GetRollLines(TArray<FRollLine>& Out) const
{
	Out.Reset();
	const double Ahead = (RollTopZ - RollKeyZ) / NoteBarSpeed;
	if (CurrentMode != EPianoVizMode::Playback)
	{
		// Live beats leave the keyboard and rise with the notes.
		const double Now = LiveTime();
		const int32 Last = FMath::FloorToInt32(LiveClock.At(Now) + 1e-6);
		for (int32 Beat = Last; Beat >= 0; --Beat)
		{
			const double Seconds = Now - LiveClock.Inverse(Beat);
			if (Seconds > Ahead) break;
			Out.Add({float(Seconds), Beat % LiveBeatsPerMeasure == 0, Beat / LiveBeatsPerMeasure + 1});
		}
		return;
	}
	const std::vector<Performer::FBar>& Bars = Written.Bars;
	for (int32 b = GetBarAt(TimeToBeat(Position)); b < (int32)Bars.size(); ++b)
	{
		const Performer::FBar& Bar = Bars[b];
		if (b + 1 < (int32)Bars.size() && Bars[b + 1].Beat <= Bar.Beat + 1e-3) continue;
		if (BeatToTime(Bar.Beat) - Position > Ahead) return;
		const int32 Top = FMath::RoundToInt32((Bar.Meter > 0 ? Bar.Meter : Bar.Length) * Bar.BeatType / 4);
		const double Step = Bar.BeatType >= 8 && Top % 3 == 0 ? 12. / Bar.BeatType : FMath::Max(4. / Bar.BeatType, .5);
		for (int32 k = 0; k * Step < Bar.Length - .01; ++k)
		{
			const double Seconds = BeatToTime(Bar.Beat + k * Step) - Position;
			if (Seconds >= 0 && Seconds <= Ahead) Out.Add({float(Seconds), k == 0, Engraver::BarNumber(Bars, b)});
		}
	}
}

// ---------------------------------------------------------------------------
// Beats and seconds
// ---------------------------------------------------------------------------

double UNoteManagerSubsystem::TimeToBeat(double Seconds) const
{
	if (BeatClock.size() < 2) return Seconds * BPM / 60.;
	auto After = std::upper_bound(BeatClock.begin() + 1, BeatClock.end() - 1, Seconds,
		[](double T, const Performer::FBeatPoint& P) { return T < P.Time; });
	const Performer::FBeatPoint& A = *(After - 1);
	return A.Beat + (Seconds - A.Time) * (After->Beat - A.Beat) / FMath::Max(1e-9, After->Time - A.Time);
}

double UNoteManagerSubsystem::BeatToTime(double Beat) const
{
	if (BeatClock.size() < 2) return Beat * 60. / BPM;
	auto After = std::upper_bound(BeatClock.begin() + 1, BeatClock.end() - 1, Beat,
		[](double B, const Performer::FBeatPoint& P) { return B < P.Beat; });
	const Performer::FBeatPoint& A = *(After - 1);
	return A.Time + (Beat - A.Beat) * (After->Time - A.Time) / FMath::Max(1e-9, After->Beat - A.Beat);
}

int32 UNoteManagerSubsystem::GetBarAt(double Beat) const
{
	const auto After = std::upper_bound(Written.Bars.begin(), Written.Bars.end(), Beat + 1e-3,
		[](double B, const Performer::FBar& Bar) { return B < Bar.Beat; });
	return FMath::Max(0, int32(After - Written.Bars.begin()) - 1);
}

float UNoteManagerSubsystem::GetCurrentTempo() const
{
	if (CurrentMode != EPianoVizMode::Playback) return LiveBPM;
	const double At = FMath::Max(Position, 0.);
	return float((TimeToBeat(At + .01) - TimeToBeat(At)) * 6000. * PlaybackRate);
}

void UNoteManagerSubsystem::SetLiveTempo(float InBPM, int32 InBeatsPerMeasure)
{
	LiveBPM = LiveBPMDefault = FMath::Clamp(InBPM, 20.f, 300.f);
	LiveBeatsPerMeasure = FMath::Max(1, InBeatsPerMeasure);
	LiveClock.SetRate(LiveClock.At(LiveTime()), LiveBPM / 60.);
}

void UNoteManagerSubsystem::StepTempo(int32 Steps)
{
	if (CurrentMode != EPianoVizMode::Playback)
	{
		LiveBPM = FMath::Clamp((FMath::RoundToFloat(LiveBPM / 5.f) + Steps) * 5.f, 20.f, 300.f);
		LiveClock.SetRate(LiveClock.At(LiveTime()), LiveBPM / 60.);
		return;
	}
	PlaybackRate = FMath::Clamp((FMath::RoundToFloat(PlaybackRate * 20.f) + Steps) / 20.f, .25f, 2.f);
	// Notes already with the instrument keep their time. The rest move together.
	if (bIsPlayingBack) PlaybackClock.SetRate(FMath::Max(SentUntil, Position), PlaybackRate);
}

void UNoteManagerSubsystem::ResetTempo()
{
	if (CurrentMode != EPianoVizMode::Playback) LiveBPM = LiveBPMDefault;
	else PlaybackRate = 1.f;
	StepTempo(0);
}

// ---------------------------------------------------------------------------
// Recording
// ---------------------------------------------------------------------------

void UNoteManagerSubsystem::StartRecording()
{
	if (CurrentMode == EPianoVizMode::Playback) StopPlayback();
	SetMode(EPianoVizMode::Recording);
	RecordingBuffer.Reset();
	// Bar 1 starts now.
	ResetLiveClock();
	bIsRecording = true;
}

void UNoteManagerSubsystem::StopRecording()
{
	if (!bIsRecording) return;
	bIsRecording = false;
	const double End = LiveTime();
	// A key still down when the take ends would otherwise ring on in playback.
	TSet<int32> Down;
	bool bPedal[128] = {};
	for (const FRecordedEvent& Ev : RecordingBuffer)
	{
		if (Ev.Status == 0xB0) bPedal[Ev.MidiNote & 127] = Ev.Velocity > 0;
		else if (Ev.Status == 0) { if (Ev.bIsNoteOn) Down.Add(Ev.MidiNote); else Down.Remove(Ev.MidiNote); }
	}
	for (int32 Note : Down)
	{
		FRecordedEvent& Ev = RecordingBuffer.AddDefaulted_GetRef();
		Ev.MidiNote = Note;
		Ev.bIsNoteOn = false;
		Ev.TimestampSeconds = End;
	}
	for (int32 Control = 0; Control < 128; ++Control) if (bPedal[Control])
	{
		FRecordedEvent& Ev = RecordingBuffer.AddDefaulted_GetRef();
		Ev.Status = 0xB0;
		Ev.MidiNote = Control;
		Ev.bIsNoteOn = false;
		Ev.TimestampSeconds = End;
	}
	RecordingClock.clear();
	for (const FRollClock::FPoint& Point : LiveClock.Points)
		if (Point.From >= 0) RecordingClock.push_back({Point.From, Point.To});
	RecordingClock.push_back({End + 60., LiveClock.At(End + 60.)});
}

// ---------------------------------------------------------------------------
// Playback
// ---------------------------------------------------------------------------

void UNoteManagerSubsystem::LoadRecording(const TArray<FRecordedEvent>& Events)
{
	LoadTake(Events, {});
}

void UNoteManagerSubsystem::LoadLastRecording()
{
	LoadTake(RecordingBuffer, RecordingClock);
}

void UNoteManagerSubsystem::LoadTake(const TArray<FRecordedEvent>& Events, const std::vector<Performer::FBeatPoint>& Clock)
{
	if (CurrentMode == EPianoVizMode::Playback) StopPlayback();
	BeatClock = Clock;
	Written = Performer::FScore();
	LoadedScore.Reset();
	BPM = LiveBPM;
	PlaybackEvents = Events;
	PlaybackEvents.StableSort([](const FRecordedEvent& A, const FRecordedEvent& B)
	{
		// Simultaneous CCs and note events must keep the source order.
		return A.TimestampSeconds < B.TimestampSeconds;
	});
	bPlayedBefore = false;
	PreparePlayback();

	TArray<FNoteEvent> Notes;
	for (const FRollNote& Note : PlaybackRoll)
	{
		FNoteEvent& Ev = Notes.AddDefaulted_GetRef();
		Ev.MidiNote = Note.Pitch;
		Ev.StartBeat = float(TimeToBeat(Note.Start));
		Ev.DurationBeats = float(TimeToBeat(Note.End)) - Ev.StartBeat;
		Ev.Staff = Note.Pitch < 60 ? 1 : 0;
	}
	BuildSheet(Notes, false);
	TimeSheet();
	++SheetRevision;
}

void UNoteManagerSubsystem::PreparePlayback()
{
	ClearRoll();
	PlaybackRoll.Reset();
	PlaybackRollEnds.Reset();
	Duration = PlaybackEvents.IsEmpty() ? 0 : PlaybackEvents.Last().TimestampSeconds;
	Position = PositionFloor = 0;
	bFinished = false;
	PlaybackEventIndex = SentEventIndex = 0;

	TMap<int32, TArray<int32>> Open;
	for (const FRecordedEvent& Ev : PlaybackEvents)
	{
		if (Ev.Status != 0 || Ev.Channel == 9) continue;
		TArray<int32>& Held = Open.FindOrAdd(Ev.Channel * 128 + Ev.MidiNote);
		if (Ev.bIsNoteOn && Ev.Velocity > 0)
		{
			Held.Add(PlaybackRoll.Num());
			FRollNote& Note = PlaybackRoll.AddDefaulted_GetRef();
			Note.Start = Ev.TimestampSeconds;
			Note.End = Duration;
			Note.Pitch = Ev.MidiNote;
			Note.Hand = Ev.Hand;
		}
		else if (!Held.IsEmpty())
		{
			PlaybackRoll[Held[0]].End = Ev.TimestampSeconds;
			Held.RemoveAt(0);
		}
	}
	// One key shows one bar at a time, with a gap before it is struck again.
	TMap<int32, int32> Last;
	TArray<bool> Drop;
	Drop.SetNumZeroed(PlaybackRoll.Num());
	for (int32 i = 0; i < PlaybackRoll.Num(); ++i)
	{
		FRollNote& Note = PlaybackRoll[i];
		if (const int32* Before = Last.Find(Note.Pitch))
		{
			FRollNote& Other = PlaybackRoll[*Before];
			if (Note.Start - Other.Start < .03) { Other.End = FMath::Max(Other.End, Note.End); Drop[i] = true; continue; }
			Other.End = FMath::Min(Other.End, FMath::Max(Other.Start + .02, Note.Start - .025));
		}
		Last.Add(Note.Pitch, i);
	}
	int32 Kept = 0;
	for (int32 i = 0; i < PlaybackRoll.Num(); ++i) if (!Drop[i]) PlaybackRoll[Kept++] = PlaybackRoll[i];
	PlaybackRoll.SetNum(Kept);
	double Latest = -1;
	for (const FRollNote& Note : PlaybackRoll) PlaybackRollEnds.Add(Latest = FMath::Max(Latest, Note.End));
	TimeSheet();
}

void UNoteManagerSubsystem::BuildSheet(const TArray<FNoteEvent>& Notes, bool bKeyKnown)
{
	std::vector<Engraver::FPlayed> Played;
	double End = 1;
	for (const FNoteEvent& Note : Notes)
	{
		Played.push_back({Note.MidiNote, Note.StartBeat, FMath::Max(Note.DurationBeats, .02f), Note.Staff, Note.Hand});
		End = FMath::Max(End, double(Note.StartBeat + Note.DurationBeats));
	}
	if (Written.Bars.empty())
		for (double Beat = 0; Beat < End - .05; Beat += LiveBeatsPerMeasure)
		{
			Performer::FBar& Bar = Written.Bars.emplace_back();
			Bar.Beat = Beat;
			Bar.Length = Bar.Meter = LiveBeatsPerMeasure;
		}
	if (!bKeyKnown)
	{
		const int Fifths = Engraver::GuessKey(Played);
		for (Performer::FBar& Bar : Written.Bars) Bar.Fifths = Fifths;
	}
	Written.Sheet = Engraver::Transcribe(Played, Written.Bars);
}

void UNoteManagerSubsystem::TimeSheet()
{
	const int32 Count = (int32)Written.Sheet.size();
	SheetOn.SetNumUninitialized(Count);
	SheetOff.SetNumUninitialized(Count);
	TArray<double> On, Off;
	On.Init(-1, (int32)Written.Notes.size());
	Off.Init(-1, (int32)Written.Notes.size());
	for (const FRecordedEvent& Ev : PlaybackEvents)
	{
		if (!On.IsValidIndex(Ev.Source)) continue;
		if (Ev.bIsNoteOn) { if (On[Ev.Source] < 0) On[Ev.Source] = Ev.TimestampSeconds; }
		else Off[Ev.Source] = Ev.TimestampSeconds;
	}
	for (int32 i = 0; i < Count; ++i)
	{
		const Performer::FSheetNote& Note = Written.Sheet[i];
		SheetOn[i] = BeatToTime(Note.At >= 0 && !Note.bContinued ? Note.At : Note.Beat);
		SheetOff[i] = BeatToTime(Note.AtEnd >= 0 ? Note.AtEnd : Note.Beat + Note.Length);
		if (On.IsValidIndex(Note.Source) && On[Note.Source] >= 0)
		{
			// The second half of a tie is not struck, so it appears on its beat.
			if (!Note.bContinued) SheetOn[i] = On[Note.Source];
			SheetOff[i] = Off[Note.Source];
		}
	}
}

void UNoteManagerSubsystem::StartPlayback()
{
	if (bIsPlayingBack) return;
	if (bIsRecording) StopRecording();
	if (PlaybackEvents.IsEmpty()) return;

	const bool bFromTop = CurrentMode != EPianoVizMode::Playback || bFinished || Position <= 0;
	if (bFromTop)
	{
		// No two performances are quite the same. Jumping around stays within one.
		if (bPlayedBefore && !Written.Notes.empty())
		{
			Interpret();
			PreparePlayback();
		}
		JumpTo(0);
	}
	SetMode(EPianoVizMode::Playback);
	bPlayedBefore = true;
	bFinished = false;
	bIsPlayingBack = true;
	StartAudio(bFromTop ? CountIn : ResumeLead);
	PositionFloor = bFromTop ? -CountIn * PlaybackRate : Position;
	if (bFromTop) Position = PositionFloor;
}

void UNoteManagerSubsystem::PausePlayback()
{
	if (!bIsPlayingBack) return;
	UpdateRoll();
	if (!bIsPlayingBack) return;
	bIsPlayingBack = false;
	SendLine(TEXT("X\n"));
}

void UNoteManagerSubsystem::TogglePlayback()
{
	if (bIsPlayingBack) PausePlayback();
	else StartPlayback();
}

void UNoteManagerSubsystem::StopPlayback()
{
	if (bIsPlayingBack) SendLine(TEXT("X\n"));
	bIsPlayingBack = bScrubbing = bFinished = false;
	ReleaseKeys();
	Position = PositionFloor = 0;
	PlaybackEventIndex = 0;
	CurrentBeat = 0;
	ScoreMatchIndex = 0;
	if (CurrentMode == EPianoVizMode::Playback) SetMode(EPianoVizMode::Live);
}

void UNoteManagerSubsystem::Seek(double Seconds)
{
	if (PlaybackEvents.IsEmpty() || bIsRecording) return;
	SetMode(EPianoVizMode::Playback);
	bPlayedBefore = true;
	JumpTo(FMath::Clamp(Seconds, 0., Duration));
	if (bIsPlayingBack) StartAudio(ResumeLead);
}

void UNoteManagerSubsystem::BeginScrub()
{
	if (bScrubbing || PlaybackEvents.IsEmpty() || bIsRecording) return;
	bScrubbing = true;
	bResumeAfterScrub = bIsPlayingBack;
	PausePlayback();
}

void UNoteManagerSubsystem::EndScrub()
{
	if (!bScrubbing) return;
	bScrubbing = false;
	if (bResumeAfterScrub && !bFinished) StartPlayback();
}

void UNoteManagerSubsystem::JumpTo(double Seconds)
{
	Position = PositionFloor = Seconds;
	bFinished = Seconds >= Duration && Duration > 0;
	CurrentBeat = float(TimeToBeat(Seconds));
	ReleaseKeys();
	PlaybackEventIndex = 0;
	// At the very start the first notes are still to be struck.
	while (Seconds > 0 && PlaybackEventIndex < PlaybackEvents.Num() && PlaybackEvents[PlaybackEventIndex].TimestampSeconds <= Seconds)
	{
		const FRecordedEvent& Ev = PlaybackEvents[PlaybackEventIndex++];
		if (Ev.Status != 0) continue;
		FHold& Hold = PlaybackHolds.FindOrAdd(Ev.MidiNote);
		if (Ev.bIsNoteOn) { ++Hold.Count; Hold.Velocity = Ev.Velocity; Hold.Hand = Ev.Hand; }
		else if (--Hold.Count <= 0) PlaybackHolds.Remove(Ev.MidiNote);
	}
	for (const auto& Pair : PlaybackHolds) KeyDown(Pair.Key, Pair.Value.Velocity, Pair.Value.Hand);
}

void UNoteManagerSubsystem::StartAudio(double Lead)
{
	HostStart = ClockNow() + Lead;
	PlaybackClock.Reset(HostStart, Position, PlaybackRate);
	PositionFloor = Position;
	SentUntil = Position;
	FString Lines = FString::Printf(TEXT("X\nS %.4f\n"), Lead);

	// The instrument forgets its state on X. Give back patches, pedals and bends, and
	// hold any note that would still be sounding on a sustained instrument.
	TMap<int32, FRecordedEvent> State;
	TMap<int32, int32> Programs;
	TMap<int32, FRecordedEvent> Held;
	for (SentEventIndex = 0; SentEventIndex < PlaybackEvents.Num(); ++SentEventIndex)
	{
		const FRecordedEvent& Ev = PlaybackEvents[SentEventIndex];
		if (Ev.TimestampSeconds > Position || Position <= 0) break;
		if (Ev.Status == 0)
		{
			const int32 Key = Ev.Channel * 128 + Ev.MidiNote;
			if (Ev.bIsNoteOn && Ev.Velocity > 0) Held.Add(Key, Ev);
			else Held.Remove(Key);
			continue;
		}
		if (Ev.Status == 0xC0) Programs.Add(Ev.Channel, Ev.MidiNote);
		State.Add(Ev.Status * 4096 + Ev.Channel * 128 + (Ev.Status == 0xB0 ? Ev.MidiNote : 0), Ev);
	}
	const auto Restore = [&Lines](const FRecordedEvent& Ev, int32 Status)
	{
		Lines += FString::Printf(TEXT("E 0 %d %d %d\n"), Status | Ev.Channel, Ev.MidiNote, Ev.Velocity);
	};
	for (int32 Status : {0xC0, 0xB0, 0xE0}) for (const auto& Pair : State) if (Pair.Value.Status == Status) Restore(Pair.Value, Status);
	for (const auto& Pair : Held)
	{
		const int32* Program = Programs.Find(Pair.Value.Channel);
		if (Program && !Performer::IsKeyboard(*Program)) Restore(Pair.Value, 0x90);
	}
	SendLine(Lines);
	SendAhead();
}

void UNoteManagerSubsystem::SendAhead()
{
	const double Until = PlaybackClock.At(ClockNow() + SendEarly);
	FString Lines;
	while (SentEventIndex < PlaybackEvents.Num() && PlaybackEvents[SentEventIndex].TimestampSeconds < Until)
	{
		const FRecordedEvent& Ev = PlaybackEvents[SentEventIndex++];
		const int32 Status = Ev.Status ? Ev.Status : Ev.bIsNoteOn && Ev.Velocity > 0 ? 0x90 : 0x80;
		Lines += FString::Printf(TEXT("E %.8f %d %d %d\n"), PlaybackClock.Inverse(Ev.TimestampSeconds) - HostStart,
			Status | Ev.Channel, Ev.MidiNote, Ev.Velocity);
	}
	SentUntil = FMath::Max(SentUntil, Until);
	if (!Lines.IsEmpty()) SendLine(Lines);
}

void UNoteManagerSubsystem::AdvancePlayback(double Song)
{
	Position = Song;
	CurrentBeat = float(TimeToBeat(FMath::Max(Song, 0.)));
	while (PlaybackEventIndex < PlaybackEvents.Num())
	{
		const FRecordedEvent& Ev = PlaybackEvents[PlaybackEventIndex];
		if (Ev.TimestampSeconds > Song) break;
		++PlaybackEventIndex;
		// Pedals and programs concern only the instrument.
		if (Ev.Status != 0) continue;
		if (Ev.bIsNoteOn)
		{
			FHold& Hold = PlaybackHolds.FindOrAdd(Ev.MidiNote);
			++Hold.Count;
			Hold.Velocity = Ev.Velocity;
			Hold.Hand = Ev.Hand;
			KeyDown(Ev.MidiNote, Ev.Velocity, Ev.Hand);
		}
		else if (FHold* Hold = PlaybackHolds.Find(Ev.MidiNote); Hold && --Hold->Count <= 0)
		{
			PlaybackHolds.Remove(Ev.MidiNote);
			KeyUp(Ev.MidiNote);
		}
	}

	// Rest on the last bar and let the instrument ring out. Play starts over from here.
	if (PlaybackEventIndex >= PlaybackEvents.Num() && Song >= Duration + SparkTime)
	{
		bIsPlayingBack = false;
		bFinished = true;
		ReleaseKeys();
	}
}

// ---------------------------------------------------------------------------
// Score / matching
// ---------------------------------------------------------------------------

void UNoteManagerSubsystem::LoadScore(const TArray<FNoteEvent>& Score, float InBPM)
{
	FParsedScore Plain;
	Plain.Notes = Score;
	Plain.BPM = InBPM;
	Plain.bKeyKnown = false;
	Plain.Written.Programs = {0};
	Plain.Written.Tempos.push_back({0., FMath::Max(InBPM, 20.f)});
	for (const FNoteEvent& Note : Score)
	{
		Performer::FNote& Into = Plain.Written.Notes.emplace_back();
		Into.Pitch  = Note.MidiNote;
		Into.Beat   = Note.StartBeat;
		Into.Length = Note.DurationBeats;
		Into.Staff  = Note.Staff;
		Into.Hand   = Note.Hand;
	}
	LoadParsedScore(Plain);
}

void UNoteManagerSubsystem::LoadParsedScore(const FParsedScore& Score)
{
	if (Score.Performance.IsEmpty() && Score.Written.Notes.empty())
	{
		if (!Score.Notes.IsEmpty()) LoadScore(Score.Notes, Score.BPM);
		return;
	}
	if (CurrentMode == EPianoVizMode::Playback) StopPlayback();
	LoadedScore = Score.Notes;
	BPM = FMath::Max(Score.BPM, 20.f);
	CurrentBeat = 0.f;
	ScoreMatchIndex = 0;
	Written = Score.Written;
	BeatClock = Score.MidiClock;
	PlaybackEvents = Score.Performance;
	bPlayedBefore = false;
	if (PlaybackEvents.IsEmpty()) Interpret();
	if (Written.Sheet.empty()) BuildSheet(Score.Notes, Score.bKeyKnown);
	++SheetRevision;
	PreparePlayback();
}

void UNoteManagerSubsystem::Interpret()
{
	Performer::FOptions Options;
	Options.Humanize   = CVarHumanize.GetValueOnGameThread();
	Options.Expression = CVarExpression.GetValueOnGameThread();
	Options.Seed       = FPlatformTime::Cycles();
	const std::vector<Performer::FEvent> Played = Performer::Perform(Written, Options, &BeatClock);
	PlaybackEvents.Reset((int32)Played.size());
	for (const Performer::FEvent& Event : Played)
	{
		FRecordedEvent& Ev  = PlaybackEvents.AddDefaulted_GetRef();
		Ev.TimestampSeconds = Event.Time;
		Ev.MidiNote         = Event.Data1;
		Ev.Velocity         = Event.Data2;
		Ev.bIsNoteOn        = Event.IsOn();
		Ev.Channel          = Event.Status & 0x0F;
		Ev.Status           = Event.IsOn() || Event.IsOff() ? 0 : Event.Status & 0xF0;
		Ev.Source           = Event.Note;
		if (Event.Note >= 0) Ev.Hand = Written.Notes[Event.Note].Hand;
	}
}

void UNoteManagerSubsystem::ClearScore()
{
	LoadedScore.Reset();
	CurrentBeat     = 0.f;
	ScoreMatchIndex = 0;
}

void UNoteManagerSubsystem::AdvanceScore(float DeltaTime)
{
	const float BeatsPerSecond = BPM / 60.f;
	CurrentBeat += BeatsPerSecond * DeltaTime;

	// Advance match index past notes we can no longer hit
	while (ScoreMatchIndex < LoadedScore.Num() &&
	       LoadedScore[ScoreMatchIndex].StartBeat + 0.5f < CurrentBeat)
	{
		++ScoreMatchIndex;
	}
}

bool UNoteManagerSubsystem::TryMatchScoreNote(int32 MidiNote) const
{
	const float ToleranceBeats = 0.25f;

	for (int32 i = ScoreMatchIndex; i < LoadedScore.Num(); ++i)
	{
		const FNoteEvent& Ev = LoadedScore[i];
		if (Ev.StartBeat - ToleranceBeats > CurrentBeat + ToleranceBeats)
		{
			break; // beyond the lookahead window
		}
		if (Ev.MidiNote == MidiNote &&
		    FMath::Abs(Ev.StartBeat - CurrentBeat) <= ToleranceBeats)
		{
			return true;
		}
	}
	return false;
}
