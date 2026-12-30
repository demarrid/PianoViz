#include "Subsystems/NoteManagerSubsystem.h"

#include "Actors/FallingNoteActor.h"
#include "Actors/PianoKeyActor.h"
#include "Engine/World.h"
#include "Misc/App.h"
#include "Misc/ConfigCacheIni.h"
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
static constexpr const TCHAR* PlaybackSection = TEXT("/Script/PianoViz.Playback");
static constexpr double ResumeLead = .07;
// Events go to the instrument this early. A tempo change has to wait as long.
static constexpr double SendEarly = .4;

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
	if (!FParse::Param(FCommandLine::Get(), TEXT("RenderOffscreen")))
		bExplicitMode = GConfig->GetBool(PlaybackSection, TEXT("UseML"), bUseML, GGameUserSettingsIni);
	Studio.Load();
	PlaybackRate = Studio.Rate;
	Look = Studio.Current;
	ApplyPreferences();
	bSavePending = false;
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
	if (bIsRecording) StopRecording();
	if (bSavePending) SaveStudio();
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
	const double Now = ClockNow();
	if (bSavePending && Now >= SaveAt) SaveStudio();
	if (bIsRecording && Studio.bSaveTakes && Now >= CheckpointAt)
	{
		CheckpointAt = Now + 5.;
		if (RecordingBuffer.Num() != CheckpointCount && SaveMidi(true)) CheckpointCount = RecordingBuffer.Num();
	}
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

	if (Look.LiveTouch > 0.f) SendNote(MidiNote, FMath::Clamp(FMath::RoundToInt(Velocity * Look.LiveTouch),1,127));
	KeyDown(MidiNote, Velocity, -1);
	if (IsWaiting())
	{
		const bool Hit = RequiredKeys.Remove(MidiNote) > 0;
		OnScoreNoteMatched.Broadcast(MidiNote,Hit);
		if (Hit && RequiredKeys.IsEmpty())
		{
			PositionFloor = SentUntil = Position;
			PlaybackClock.Reset(ClockNow(),Position,PlaybackRate);
		}
	}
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
	if (Controller == 64) bLivePedal = Value >= 64;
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
	if (APianoKeyActor* Key = GetKeyActor(MidiNote)) Key->OnNoteOn(Velocity, GetHandColor(MidiNote, Hand), !InRenderedScene());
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

FLinearColor UNoteManagerSubsystem::GetHandColor(int32 MidiNote, int32 Hand) const
{
	return Look.Color(MidiNote, Hand);
}

void UNoteManagerSubsystem::QueueSave()
{
	bSavePending = true;
	SaveAt = ClockNow() + .65;
}

bool UNoteManagerSubsystem::SaveStudio()
{
	Studio.Current = Look;
	Studio.Rate = PlaybackRate;
	bSavePending = !Studio.Save();
	SaveStatus = bSavePending ? TEXT("Save failed. Retrying") : TEXT("All changes saved");
	SaveAt = ClockNow() + 10.;
	return !bSavePending;
}

void UNoteManagerSubsystem::ApplyPreferences()
{
	QueueSave();
	NoteBarSpeed = Look.Speed;
	if (ActivePractice != Look.Practice)
	{
		ActivePractice = Look.Practice;
		RequiredKeys.Reset();
		if (CurrentMode == EPianoVizMode::Playback) Seek(FMath::Max(0.,Position));
	}
	CVarExpression.AsVariable()->Set(Look.Expression, ECVF_SetByGameSetting);
	CVarHumanize.AsVariable()->Set(Look.Humanize, ECVF_SetByGameSetting);
	// Reassign visible bars on the next tick without losing held or recorded notes.
	for (int32 Index : ShownNotes) HideBar(PlaybackRoll[Index]);
	for (FRollNote& Note : LiveRoll) HideBar(Note);
}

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
	if (InRenderedScene()) { HideBar(Note); return; }
	AFallingNoteActor* Bar = Note.Bar.Get();
	if (!Bar)
	{
		UWorld* World = GetWorld();
		const APianoKeyActor* Key = GetKeyActor(Note.Pitch);
		if (!World || !FallingNoteClass || !Key) return;
		while (!Bar && !SpareBars.IsEmpty()) Bar = SpareBars.Pop().Get();
		if (!Bar) Bar = World->SpawnActor<AFallingNoteActor>(FallingNoteClass, FTransform::Identity);
		if (!Bar) return;
		Bar->Assign(Note.Pitch, RollKeyZ, Key->GetKeyTopCenter().X, Key->GetActorScale3D().X * 100.f * Look.Width / .85f,
			GetHandColor(Note.Pitch, Note.Hand) * Look.Glow, NoteBarMaterial);
		Note.Bar = Bar;
	}
	Bar->Place(RollKeyZ + float(FMath::Max(Bottom, 0.) * NoteBarSpeed), RollKeyZ + float(Top * NoteBarSpeed), float(Struck), float(Released), Look.bSparks, Look.bBounce && Look.bRoll, Look.bRoll, Look.SparkLevel, Look.SparkTail);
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
	const int32 First = Algo::UpperBound(PlaybackRollEnds, Position - (Look.bRise ? Ahead : Look.SparkTail));
	TSet<int32> Now;
	for (int32 i = First; i < PlaybackRoll.Num() && PlaybackRoll[i].Start < Position + Ahead; ++i)
	{
		FRollNote& Note = PlaybackRoll[i];
		if (Look.bRise)
		{
			if (Note.Start > Position) break;
			if (Note.End < Position - Ahead) continue;
			ShowBar(Note, Position - Note.End, Position - Note.Start, Position - Note.Start, Position - Note.End);
		}
		else
		{
			if (Note.End < Position - Look.SparkTail) continue;
			ShowBar(Note, Note.Start - Position, Note.End - Position, Position - Note.Start, Position - Note.End);
		}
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
	if (!Look.bGrid) return;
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
	const double From = Look.bRise ? Position - Ahead : Position;
	for (int32 b = GetBarAt(TimeToBeat(From)); b < (int32)Bars.size(); ++b)
	{
		const Performer::FBar& Bar = Bars[b];
		if (b + 1 < (int32)Bars.size() && Bars[b + 1].Beat <= Bar.Beat + 1e-3) continue;
		if (BeatToTime(Bar.Beat) - From > Ahead) return;
		const int32 Top = FMath::RoundToInt32((Bar.Meter > 0 ? Bar.Meter : Bar.Length) * Bar.BeatType / 4);
		const double Step = Bar.BeatType >= 8 && Top % 3 == 0 ? 12. / Bar.BeatType : FMath::Max(4. / Bar.BeatType, .5);
		for (int32 k = 0; k * Step < Bar.Length - .01; ++k)
		{
			const double Seconds = (BeatToTime(Bar.Beat + k * Step) - Position) * (Look.bRise ? -1. : 1.);
			if (Seconds >= 0 && Seconds <= Ahead) Out.Add({float(Seconds), k == 0, Engraver::BarNumber(Bars, b)});
		}
	}
}

// ---------------------------------------------------------------------------
// Beats and seconds
// ---------------------------------------------------------------------------

double UNoteManagerSubsystem::TimeToBeat(double Seconds) const
{
	if (ActivePlan.Clock.size() < 2) return Seconds * BPM / 60.;
	auto After = std::upper_bound(ActivePlan.Clock.begin() + 1, ActivePlan.Clock.end() - 1, Seconds,
		[](double T, const Performer::FBeatPoint& P) { return T < P.Time; });
	const Performer::FBeatPoint& A = *(After - 1);
	return A.Beat + (Seconds - A.Time) * (After->Beat - A.Beat) / FMath::Max(1e-9, After->Time - A.Time);
}

double UNoteManagerSubsystem::BeatToTime(double Beat) const
{
	if (ActivePlan.Clock.size() < 2) return Beat * 60. / BPM;
	auto After = std::upper_bound(ActivePlan.Clock.begin() + 1, ActivePlan.Clock.end() - 1, Beat,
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
	if (Studio.LiveTempo > 0) LiveBPM = Studio.LiveTempo;
	LiveBeatsPerMeasure = FMath::Max(1, InBeatsPerMeasure);
	LiveClock.SetRate(LiveClock.At(LiveTime()), LiveBPM / 60.);
}

void UNoteManagerSubsystem::StepTempo(int32 Steps)
{
	QueueSave();
	if (CurrentMode != EPianoVizMode::Playback)
	{
		LiveBPM = FMath::Clamp((FMath::RoundToFloat(LiveBPM / 5.f) + Steps) * 5.f, 20.f, 300.f);
		Studio.LiveTempo = LiveBPM;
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
	TakePath.Reset();
	MidiStatus.Reset();
	CheckpointCount = 0;
	CheckpointAt = ClockNow() + 5.;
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
	if (Studio.bSaveTakes && !RecordingBuffer.IsEmpty()) SaveMidi(true);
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
	Written = Performer::FScore();
	LoadedScore.Reset();
	BPM = LiveBPM;
	BuildPlans(Events, Clock);
	// Always derive the take's original sheet from the untouched capture.
	if (bUseML) Swap(ActivePlan, AlternatePlan);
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
	if (bUseML)
	{
		Swap(ActivePlan, AlternatePlan);
		PreparePlayback();
	}
	else TimeSheet();
}

void UNoteManagerSubsystem::PreparePlayback()
{
	if (CurrentMode == EPianoVizMode::Playback) ClearRoll();
	Lowest = 108;
	Highest = 21;
	PlaybackRoll.Reset();
	PlaybackRollEnds.Reset();
	Duration = ActivePlan.Events.IsEmpty() ? 0 : ActivePlan.Events.Last().TimestampSeconds;
	Position = PositionFloor = 0;
	bFinished = false;
	PlaybackEventIndex = SentEventIndex = 0;

	TMap<int32, TArray<int32>> Open;
	for (const FRecordedEvent& Ev : ActivePlan.Events)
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
			Lowest = FMath::Min(Lowest,Note.Pitch);
			Highest = FMath::Max(Highest,Note.Pitch);
			Note.Hand = Ev.Hand;
			if (Ev.Source >= 0 && Ev.Source < int32(Written.Notes.size())) Note.Staff = Written.Notes[Ev.Source].Staff;
		}
		else if (!Held.IsEmpty())
		{
			PlaybackRoll[Held[0]].End = Ev.TimestampSeconds;
			Held.RemoveAt(0);
		}
	}
	// Each actual attack keeps its own interval, even on a rapid repeated key.
	double Latest = -1;
	for (const FRollNote& Note : PlaybackRoll) PlaybackRollEnds.Add(Latest = FMath::Max(Latest, Note.End));
	TimeSheet();
	++SheetRevision;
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
	// Engrave the sounding strokes, including turns, trills and tremolo. The
	// engraver snaps the drawn rhythm but retains the exact played highlight times.
	if (bUseML && PerformedSheet.empty() && !Written.Bars.empty())
	{
		std::vector<Engraver::FPlayed> Played;
		Played.reserve(PlaybackRoll.Num());
		for (int32 i = 0; i < PlaybackRoll.Num(); ++i)
		{
			const FRollNote& N = PlaybackRoll[i];
			const double Beat = TimeToBeat(N.Start);
			const int Staff = N.Staff >= 0 ? N.Staff : N.Hand >= 0 ? N.Hand : int(N.Pitch < 60);
			Played.push_back({N.Pitch, FMath::Max(0., Beat), FMath::Max(.02, TimeToBeat(N.End) - Beat), Staff > 0 ? 1 : 0, N.Hand, i});
		}
		PerformedSheet = Engraver::Transcribe(Played, Written.Bars);
	}
	const auto& Sheet = GetSheet();
	const int32 Count = int32(Sheet.size());
	SheetOn.SetNumUninitialized(Count);
	SheetOff.SetNumUninitialized(Count);
	TArray<double> On, Off;
	On.Init(-1, (int32)Written.Notes.size());
	Off.Init(-1, (int32)Written.Notes.size());
	for (const FRecordedEvent& Ev : ActivePlan.Events)
	{
		if (!On.IsValidIndex(Ev.Source)) continue;
		if (Ev.bIsNoteOn) { if (On[Ev.Source] < 0) On[Ev.Source] = Ev.TimestampSeconds; }
		else Off[Ev.Source] = Ev.TimestampSeconds;
	}
	for (int32 i = 0; i < Count; ++i)
	{
		const Performer::FSheetNote& Note = Sheet[i];
		SheetOn[i] = BeatToTime(Note.At >= 0 && !Note.bContinued ? Note.At : Note.Beat);
		SheetOff[i] = BeatToTime(Note.AtEnd >= 0 ? Note.AtEnd : Note.Beat + Note.Length);
		if (PlaybackRoll.IsValidIndex(Note.Stroke))
		{
			const auto& Stroke = PlaybackRoll[Note.Stroke];
			if (!Note.bContinued) SheetOn[i] = Stroke.Start;
			SheetOff[i] = Stroke.End;
		}
		else if (On.IsValidIndex(Note.Source) && On[Note.Source] >= 0)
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
	if (ActivePlan.Events.IsEmpty()) return;

	const bool bFromTop = CurrentMode != EPianoVizMode::Playback || bFinished || Position <= 0;
	if (bFromTop)
	{
		if (bUseML && !bMatching && !IsMatched()) RefreshExpression();
		JumpTo(bLoop ? LoopStart() : 0.);
	}
	if (bLoop && (Position < LoopStart() || Position >= LoopEnd())) JumpTo(LoopStart());
	SetMode(EPianoVizMode::Playback);
	bFinished = false;
	bIsPlayingBack = true;
	const bool Intro = bFromTop && Position <= 0;
	const double Lead = Intro && Look.bLead && !bCinema && !Look.bRise ? Look.LeadSeconds : ResumeLead;
	StartAudio(Lead);
	PositionFloor = Intro ? -Lead * PlaybackRate : Position;
	if (Intro) Position = PositionFloor;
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
	RequiredKeys.Reset();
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
	if (ActivePlan.Events.IsEmpty() || bIsRecording) return;
	SetMode(EPianoVizMode::Playback);
	JumpTo(FMath::Clamp(Seconds, 0., Duration));
	if (bIsPlayingBack) StartAudio(ResumeLead);
}

void UNoteManagerSubsystem::BeginScrub()
{
	if (bScrubbing || ActivePlan.Events.IsEmpty() || bIsRecording) return;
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
	RequiredKeys.Reset();
	bSongPedal = false;
	Position = PositionFloor = Seconds;
	bFinished = Seconds >= Duration && Duration > 0;
	CurrentBeat = float(TimeToBeat(Seconds));
	ReleaseKeys();
	PlaybackEventIndex = 0;
	// At the very start the first notes are still to be struck.
	while (Seconds > 0 && PlaybackEventIndex < ActivePlan.Events.Num() && ActivePlan.Events[PlaybackEventIndex].TimestampSeconds <= Seconds - (Look.Practice ? 1.e-7 : 0.))
	{
		const FRecordedEvent& Ev = ActivePlan.Events[PlaybackEventIndex++];
		if (Ev.Status == 0xB0 && Ev.MidiNote == 64) bSongPedal = Ev.Velocity >= 64;
		if (Ev.Status != 0) continue;
		FHold& Hold = PlaybackHolds.FindOrAdd(Ev.MidiNote);
		if (Ev.bIsNoteOn) { ++Hold.Count; Hold.Velocity = Ev.Velocity; Hold.Hand = Ev.Hand; }
		else if (--Hold.Count <= 0) PlaybackHolds.Remove(Ev.MidiNote);
	}
	for (const auto& Pair : PlaybackHolds) KeyDown(Pair.Key, Pair.Value.Velocity, Pair.Value.Hand);
}

void UNoteManagerSubsystem::StartAudio(double Lead, double PreviousTime)
{
	HostStart = ClockNow() + Lead;
	PlaybackClock.Reset(HostStart, Position, PlaybackRate);
	PositionFloor = Position;
	SentUntil = Position;
	if (Look.Practice)
	{
		// Guided playback provides a visual score. Only the player's live MIDI goes to Felt.
		SendLine(TEXT("X\n"));
		return;
	}
	const bool bSwitching = PreviousTime > 0 && Position > 0;
	FString Lines = FString::Printf(TEXT("%sS %.4f\n"), bSwitching ? TEXT("") : TEXT("X\n"), Lead);

	// The instrument forgets its state on X. Give back patches, pedals and bends, and
	// hold any note that would still be sounding on a sustained instrument.
	TMap<int32, FRecordedEvent> State;
	TMap<int32, int32> Programs;
	TMap<int32, FRecordedEvent> Held;
	for (SentEventIndex = 0; SentEventIndex < ActivePlan.Events.Num(); ++SentEventIndex)
	{
		const FRecordedEvent& Ev = ActivePlan.Events[SentEventIndex];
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
	// S discards queued events without silencing the current voices. On a
	// switch leave notes common to both plans ringing through the handoff.
	TSet<int32> Common;
	if (bSwitching)
	{
		TSet<int32> ChangedChannels;
		for (const auto& Ev : AlternatePlan.Events)
		{
			if (Ev.TimestampSeconds > PreviousTime) break;
			if (Ev.Status != 0) { ChangedChannels.Add(Ev.Channel); continue; }
			const int32 Key = Ev.Channel * 128 + Ev.MidiNote;
			if (Ev.bIsNoteOn && Ev.Velocity > 0) Common.Add(Key);
			else Common.Remove(Key);
		}
		for (int32 Key : Common)
			if (!Held.Contains(Key)) Lines += FString::Printf(TEXT("E 0 %d %d 0\n"), 0x80 | (Key / 128), Key % 128);
		for (int32 Channel : ChangedChannels)
			Lines += FString::Printf(TEXT("E 0 %d 121 0\n"), 0xB0 | Channel);
	}
	const auto Restore = [this,&Lines](const FRecordedEvent& Ev, int32 Status)
	{
		const int32 Velocity = PlaybackVelocity(Ev);
		if (Status == 0x90 && !Velocity) return;
		Lines += FString::Printf(TEXT("E 0 %d %d %d\n"), Status | Ev.Channel, Ev.MidiNote, Velocity);
	};
	for (int32 Status : {0xC0, 0xB0, 0xE0}) for (const auto& Pair : State) if (Pair.Value.Status == Status) Restore(Pair.Value, Status);
	for (const auto& Pair : Held)
	{
		if (Common.Contains(Pair.Key)) continue;
		const int32* Program = Programs.Find(Pair.Value.Channel);
		if (Program && !Performer::IsKeyboard(*Program)) Restore(Pair.Value, 0x90);
		else if ((bSwitching || bLoop) && Pair.Value.Channel != 9)
		{
			// Rejoin any newly audible held keys at a decayed level.
			auto Key = Pair.Value;
			Key.Velocity = FMath::Max(1, FMath::RoundToInt32(Key.Velocity * FMath::Exp(-1.6 * (Position - Key.TimestampSeconds))));
			Restore(Key, 0x90);
		}
	}
	SendLine(Lines);
	SendAhead();
}

void UNoteManagerSubsystem::SendAhead()
{
	if (Look.Practice) return;
	double Until = PlaybackClock.At(ClockNow() + SendEarly);
	if (bLoop) Until = FMath::Min(Until, LoopEnd());
	FString Lines;
	while (SentEventIndex < ActivePlan.Events.Num() && ActivePlan.Events[SentEventIndex].TimestampSeconds < Until)
	{
		const FRecordedEvent& Ev = ActivePlan.Events[SentEventIndex++];
		const int32 Status = Ev.Status ? Ev.Status : Ev.bIsNoteOn && Ev.Velocity > 0 ? 0x90 : 0x80;
		const int32 Velocity = PlaybackVelocity(Ev);
		if (Status == 0x90 && !Velocity) continue;
		Lines += FString::Printf(TEXT("E %.8f %d %d %d\n"), PlaybackClock.Inverse(Ev.TimestampSeconds) - HostStart,
			Status | Ev.Channel, Ev.MidiNote, Velocity);
	}
	SentUntil = FMath::Max(SentUntil, Until);
	if (!Lines.IsEmpty()) SendLine(Lines);
}

void UNoteManagerSubsystem::AdvancePlayback(double Song)
{
	if (!RequiredKeys.IsEmpty()) return;
	if (Look.Practice) Song = PracticeLimit(Song);
	if (bLoop && Song >= LoopEnd())
	{
		JumpTo(LoopStart());
		StartAudio(.015);
		return;
	}
	Position = Song;
	CurrentBeat = float(TimeToBeat(FMath::Max(Song, 0.)));
	while (PlaybackEventIndex < ActivePlan.Events.Num())
	{
		const FRecordedEvent& Ev = ActivePlan.Events[PlaybackEventIndex];
		if (Ev.TimestampSeconds > Song) break;
		++PlaybackEventIndex;
		if (Ev.Status == 0xB0 && Ev.MidiNote == 64) bSongPedal = Ev.Velocity >= 64;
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
	if (PlaybackEventIndex >= ActivePlan.Events.Num() && Song >= Duration + Look.SparkTail)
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
	BuildPlans(Score.Performance, Score.MidiClock);
	if (Written.Sheet.empty()) BuildSheet(Score.Notes, Score.bKeyKnown);
	PreparePlayback();
}

FString UNoteManagerSubsystem::MatchInput() const
{
	FString Data;
	for (const auto& E : IsMatched() ? OriginalEvents : ActivePlan.Events)
		if (!E.Status && E.Channel != 9 && E.bIsNoteOn && E.Velocity > 0)
			Data += FString::Printf(TEXT("%.8f %d\n"), E.TimestampSeconds, E.MidiNote);
	return Data;
}

void UNoteManagerSubsystem::ApplyMatch(const FPerformanceMatch& Match)
{
	if (Match.Points.Num() < 3 || IsRecording() || !HasPerformance()) return;
	StopPlayback();
	if (!IsMatched())
	{
		OriginalEvents = ActivePlan.Events;
		OriginalClock = ActivePlan.Clock;
	}
	ActivePlan.Events = OriginalEvents;
	ActivePlan.Clock = OriginalClock;
	// Keep every tempo boundary and insert every attack. This also covers MIDI
	// takes with just one tempo and recordings with no written note IDs.
	TArray<FVector2D> Knots = Match.Points;
	for (const auto& Point : OriginalClock) Knots.Emplace(Point.Time, Match.At(Point.Time));
	Knots.Sort([](const FVector2D& A, const FVector2D& B){ return A.X < B.X; });
	std::vector<Performer::FBeatPoint> NewClock;
	for (const FVector2D& Point : Knots)
	{
		if (!NewClock.empty() && Point.Y <= NewClock.back().Time + 1.e-7) continue;
		NewClock.push_back({Point.Y, TimeToBeat(Point.X)});
	}
	ActivePlan.Clock = MoveTemp(NewClock);
	for (auto& E : ActivePlan.Events)
		E.TimestampSeconds = FMath::Max(0., Match.At(E.TimestampSeconds));
	PreparePlayback();
	Seek(0.);
	UE_LOG(LogTemp, Display, TEXT("[PianoViz] Matched %d attacks, first %.3fs, last %.3fs"),
		Match.Points.Num(), Match.Points[0].Y, Match.Points.Last().Y);
}

void UNoteManagerSubsystem::ClearMatch()
{
	if (!IsMatched()) return;
	StopPlayback();
	ActivePlan.Events = MoveTemp(OriginalEvents);
	ActivePlan.Clock = MoveTemp(OriginalClock);
	PreparePlayback();
	Seek(0.);
}

void UNoteManagerSubsystem::BuildPlans(const TArray<FRecordedEvent>& Midi, const std::vector<Performer::FBeatPoint>& Clock)
{
	bLoop = false;
	LoopA = LoopB = -1.;
	OriginalEvents.Reset();
	OriginalClock.clear();
	// Keep the legacy default until the player makes an explicit choice.
	bMidiSource = !Midi.IsEmpty();
	if (!bExplicitMode) bUseML = !bMidiSource && !Written.Notes.empty();
	Performer::FOptions Options;
	Options.Humanize = CVarHumanize.GetValueOnGameThread();
	Options.Expression = CVarExpression.GetValueOnGameThread();
	PlanOptions = Options;
	PerformedSheet.clear();
	ActivePlan = FPlaybackPlan::Build(Written, Midi, Clock, BPM, bUseML, Options);
	AlternatePlan = FPlaybackPlan::Build(Written, Midi, Clock, BPM, !bUseML, Options);
}

void UNoteManagerSubsystem::RefreshExpression()
{
	// Rebuild only the expressive take, always from the unmodified source.
	const float Humanize = CVarHumanize.GetValueOnGameThread();
	const float Expression = CVarExpression.GetValueOnGameThread();
	if (PlanOptions.Humanize == Humanize && PlanOptions.Expression == Expression) return;
	PlanOptions.Humanize = Humanize;
	PlanOptions.Expression = Expression;
	PerformedSheet.clear();
	ActivePlan = bMidiSource
		? FPlaybackPlan::Build(Written, AlternatePlan.Events, AlternatePlan.Clock, BPM, true, PlanOptions)
		: FPlaybackPlan::Build(Written, {}, {}, BPM, true, PlanOptions);
	PreparePlayback();
}

void UNoteManagerSubsystem::SetMLPlayback(bool bEnabled)
{
	if (bIsRecording || bMatching || IsMatched()) return;
	if ((!bExplicitMode || bEnabled != bUseML) && !FParse::Param(FCommandLine::Get(), TEXT("RenderOffscreen")))
	{
		GConfig->SetBool(PlaybackSection, TEXT("UseML"), bEnabled, GGameUserSettingsIni);
		GConfig->Flush(false, GGameUserSettingsIni);
	}
	bExplicitMode = true;
	if (bEnabled == bUseML) return;
	const bool bInPlayback = CurrentMode == EPianoVizMode::Playback;
	if (bIsPlayingBack) UpdateRoll();
	const double OldPosition = Position;
	const double Beat = TimeToBeat(OldPosition);
	const bool bAtEnd = bFinished;
	bUseML = bEnabled;
	Swap(ActivePlan, AlternatePlan);
	PreparePlayback();
	if (!bInPlayback) return;

	// Map by beat so a tempo change, fermata or opening grace note cannot
	// move the player to a different passage. Preserve the remaining count-in.
	JumpTo(bAtEnd ? Duration : OldPosition <= 0 ? 0. : FMath::Clamp(BeatToTime(Beat), 0., Duration));
	if (bIsPlayingBack && (bFinished || ActivePlan.Events.IsEmpty()))
	{
		SendLine(TEXT("X\n"));
		bIsPlayingBack = false;
	}
	if (!bIsPlayingBack) return;
	if (OldPosition < 0)
	{
		StartAudio(-OldPosition / PlaybackRate);
		PositionFloor = Position = OldPosition;
	}
	else StartAudio(.015, OldPosition);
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

int32 UNoteManagerSubsystem::PlaybackVelocity(const FRecordedEvent& E) const
{
	if (E.Status != 0 || !E.bIsNoteOn || E.Channel == 9 || E.Velocity == 0) return E.Velocity;
	const bool Left = E.Hand == 1 || (E.Hand < 0 && E.MidiNote < Look.Split);
	const float Touch = Left ? Look.LeftTouch : Look.RightTouch;
	return Touch == 0 ? 0 : FMath::Clamp(FMath::RoundToInt(E.Velocity * Touch),1,127);
}

// Keep markers in beats, so switching performance or matching a video keeps the passage.
double UNoteManagerSubsystem::LoopStart() const
{
	return LoopA < 0 ? 0. : FMath::Clamp(BeatToTime(LoopA),0.,FMath::Max(0.,Duration-.1));
}

double UNoteManagerSubsystem::LoopEnd() const
{
	return LoopB < 0 ? Duration : FMath::Min(Duration, FMath::Max(LoopStart()+.1,BeatToTime(LoopB)));
}

void UNoteManagerSubsystem::SetLoopPoint(bool bEnd)
{
	if (!HasPerformance() || IsRecording() || Duration < .1) return;
	const double Mark = FMath::Clamp(Position,0.,Duration);
	if (bEnd)
	{
		if (Mark < .1) return;
		if (Mark < LoopStart()+.1) LoopA = -1.;
		LoopB = TimeToBeat(Mark);
		bLoop = true;
	}
	else
	{
		if (Duration - Mark < .1) return;
		if (Mark >= LoopEnd()-.1) LoopB = -1.;
		LoopA = TimeToBeat(Mark);
	}
	if (bLoop && bIsPlayingBack) Seek(Position >= LoopEnd() ? LoopStart() : Position);
}

void UNoteManagerSubsystem::ToggleLoop()
{
	if (!HasPerformance() || IsRecording() || Duration < .1) return;
	bLoop = !bLoop;
	if (bLoop && (Position < LoopStart() || Position >= LoopEnd())) Seek(LoopStart());
	else if (bIsPlayingBack && Position >= 0) Seek(Position);
}

void UNoteManagerSubsystem::ClearLoop()
{
	const bool Restart = bLoop && bIsPlayingBack && Position >= 0;
	bLoop = false;
	LoopA = LoopB = -1.;
	if (Restart) Seek(Position);
}

void UNoteManagerSubsystem::GetRollLabels(TArray<FCaption>& Out) const
{
	auto Add = [&Out](const FRollNote& Note)
	{
		if (auto* Actor = Note.Bar.Get(); Actor && !Actor->IsHidden() && Actor->GetActorScale3D().Z > .12)
			Out.Add({Note.Pitch, Actor->GetActorLocation()});
	};
	if (CurrentMode == EPianoVizMode::Playback)
	{
		for (int32 I : ShownNotes) if (PlaybackRoll.IsValidIndex(I) && PlaybackRoll[I].End > Position - (Look.bRise ? 100. : 0.))
			Add(PlaybackRoll[I]);
	}
	else for (const auto& Note : LiveRoll) Add(Note);
}

// Stop at the next selected attack. Group a slightly rolled chord, but never
// swallow a repeated attack of the same pitch or look past a loop boundary.
double UNoteManagerSubsystem::PracticeLimit(double Song)
{
	double Limit = Song;
	const double Boundary = bLoop ? LoopEnd() : Duration + 1.;
	for (int32 I = PlaybackEventIndex; I<ActivePlan.Events.Num(); ++I)
	{
		const auto& E = ActivePlan.Events[I];
		if (E.TimestampSeconds >= Boundary || E.TimestampSeconds > Limit) break;
		if (E.Status || E.Channel==9 || !E.bIsNoteOn || !E.Velocity || E.MidiNote<21 || E.MidiNote>108) continue;
		const bool Left = E.Hand == 1 || (E.Hand < 0 && E.MidiNote < Look.Split);
		if ((Look.Practice == 2 && !Left) || (Look.Practice == 3 && Left)) continue;
		if (RequiredKeys.IsEmpty()) Limit = E.TimestampSeconds + .045;
		else if (RequiredKeys.Contains(E.MidiNote) && E.TimestampSeconds > Song) break;
		RequiredKeys.Add(E.MidiNote);
		Song = E.TimestampSeconds;
	}
	return Song;
}

FString UNoteManagerSubsystem::PracticePrompt() const
{
	if (!IsWaiting()) return FString();
	static const TCHAR* Names[] = {TEXT("C"),TEXT("C#"),TEXT("D"),TEXT("D#"),TEXT("E"),TEXT("F"),
		TEXT("F#"),TEXT("G"),TEXT("G#"),TEXT("A"),TEXT("A#"),TEXT("B")};
	auto Keys = RequiredKeys.Array();
	Keys.Sort();
	FString Prompt(TEXT("Play"));
	for (int32 Key : Keys) Prompt += FString::Printf(TEXT("   %s%d"),Names[Key%12],Key/12-1);
	return Prompt;
}
