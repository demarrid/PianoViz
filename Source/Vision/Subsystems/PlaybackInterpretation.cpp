// The part of playback that changes who is playing, and how, while the music goes on.
#include "Subsystems/NoteManagerSubsystem.h"

#include "Actors/FallingNoteActor.h"
#include "Algo/BinarySearch.h"
#include "Async/Async.h"
#include "Misc/App.h"

static double PerformanceClock()
{
	return FApp::UseFixedTimeStep() ? FApp::GetCurrentTime() : FPlatformTime::Seconds();
}

void UNoteManagerSubsystem::SetSource(const FString& Path, int32 FirstPage, int32 Cut, bool bClock)
{
	SourcePath = Path;
	SourcePage = FirstPage;
	SourceCut = Cut;
	bSourceClock = bClock;
}

void UNoteManagerSubsystem::InterpretScore(const TArray<FRecordedEvent>& Midi, const std::vector<Performer::FBeatPoint>& Clock)
{
	Study = FInterpreter::Study(Page.Written, Midi, Clock, BPM, Interpreter.bMap ? &Interpreter.Map : nullptr, Interpreter.FirstBar);
}

void UNoteManagerSubsystem::Exchange(FPreparedPlayback& Next)
{
	// Ribbons on screen stay with their notes and glide to the new times.
	TSet<int32> Now;
	for (int32 i : ShownNotes)
	{
		if (!PlaybackRoll.IsValidIndex(i)) continue;
		FRollNote& Old = PlaybackRoll[i];
		const int32* At = Next.Strokes.Find(Old.Key);
		if (At && Old.Bar.IsValid() && Next.Roll[*At].Hand == Old.Hand) { Next.Roll[*At].Bar = Old.Bar; Old.Bar.Reset(); Now.Add(*At); }
		else HideBar(Old);
	}
	ShownNotes = MoveTemp(Now);
	if (Next.Sheet != PerformedSheet) ++SheetRevision;
	Swap(ActivePlan, Next.Plan);
	Swap(PlaybackRoll, Next.Roll);
	Swap(PlaybackRollEnds, Next.RollEnds);
	Swap(RollStrokes, Next.Strokes);
	Swap(PerformedSheet, Next.Sheet);
	Swap(SheetSpans, Next.SheetSpans);
	Swap(SheetFirst, Next.SheetFirst);
	Swap(VisitOn, Next.VisitOn);
	Swap(Bursts, Next.Bursts);
	Swap(Duration, Next.Duration);
	Swap(Lowest, Next.Lowest);
	Swap(Highest, Next.Highest);
	Next.bReady = !Next.Plan.Events.IsEmpty();
}

void UNoteManagerSubsystem::UseClean()
{
	if (!Clean) return;
	Exchange(*Clean);
	Clean.Reset();
	PlaybackEventIndex = SentEventIndex = 0;
}

void UNoteManagerSubsystem::NextTake()
{
	// Nobody plays a piece twice in exactly the same way.
	if (Interpreter.Book.bLockSeed || !Study) return;
	Interpreter.Book.Seed = Interpreter.Book.Seed % 1000000 + 1;
	Interpreter.SaveAt = FPlatformTime::Seconds() + .8;
	Reinterpret();
}

void UNoteManagerSubsystem::Reinterpret()
{
	if (!HasPerformance()) return;
	if (!bAskAgain) AskedAt = PerformanceClock();
	bAskAgain = true;
}

void UNoteManagerSubsystem::CheckInterpretation()
{
	if (Preparing.IsValid() && Preparing.IsReady())
	{
		FInterpretationResult Done = Preparing.Consume();
		if (PreparingFor == Generation)
		{
			if (bMatching || IsMatched()) bAskAgain = true;
			else Install(MoveTemp(Done));
		}
	}
	if (bAskAgain) SendTone();
	if (bAskAgain && !Preparing.IsValid() && !bMatching && !IsMatched() && !bIsRecording) StartInterpreting();
}

void UNoteManagerSubsystem::StartInterpreting()
{
	bAskAgain = false;
	PreparingFor = Generation;
	if (!Shared) Shared = MakeShared<FPlayedPage>(Page);
	const bool bJoin = bUseML && bIsPlayingBack && !bFollowing && !Look.Practice && Study;
	Preparing = Async(EAsyncExecution::Thread, [Score = Shared, Midi = SharedMidi, Clock = SourceClock, Tempo = BPM, Music = Study, Model = Interpreter.Model,
		Regions = Study ? Interpreter.Regions(*Study) : std::vector<Interpretation::FRegion>(), Options = Interpreter.Simple(), Seed = uint32(Interpreter.Book.Seed), Shown = PerformedSheet,
		bJoin, Playing = bJoin ? ActivePlan : FPlaybackPlan(), Time = PlaybackClock, Now = PerformanceClock(), Margin = JoinMargin]()
	{
		const double Begun = FPlatformTime::Seconds();
		static const TArray<FRecordedEvent> None;
		const auto& Source = Midi ? *Midi : None;
		FInterpretationResult Out;
		auto Plan = Music ? FInterpreter::Play(*Music, Regions, Model.get(), Seed, Score->Played, Source) : FPlaybackPlan::Build(Score->Played, Source, Clock, Tempo, true, Options);
		Out.Whole = MakeShared<FPreparedPlayback>(FPreparedPlayback::Make(MoveTemp(Plan), *Score, true, Shown));
		if (bJoin && !Playing.Beats.empty() && Out.Whole->Plan.Clock.size() > 1)
		{
			// The next beat that can still be reached. In slow music half a beat will do.
			const double Limit = Time.At(Now + FPlatformTime::Seconds() - Begun + Margin);
			const double At = FMath::Max(0., Playing.BeatAt(Limit)), Pace = Playing.TimeAt(At + 1) - Playing.TimeAt(At), Step = Pace > .9 ? .5 : 1;
			const double End = Out.Whole->Plan.Clock.back().Beat;
			for (double Beat = Limit <= 0 ? 0 : FMath::CeilToDouble(At / Step) * Step; Beat < End; Beat += Step)
			{
				auto Both = Playing.Join(Out.Whole->Plan, Beat, Out.From);
				if (Out.From <= Limit && Limit > -.5) continue;
				Out.Joined = MakeShared<FPreparedPlayback>(FPreparedPlayback::Make(MoveTemp(Both), *Score, true, Out.Whole->Sheet));
				break;
			}
		}
		Out.Work = FPlatformTime::Seconds() - Begun;
		return Out;
	});
}

void UNoteManagerSubsystem::Install(FInterpretationResult&& Done)
{
	LastWork = Done.Work;
	const double Now = PerformanceClock();
	if (!bUseML)
	{
		Alternate = MoveTemp(*Done.Whole);
		return;
	}
	if (!bIsPlayingBack || bFollowing || Look.Practice)
	{
		const double Beat = TimeToBeat(Position);
		const bool bAtEnd = bFinished, bAtStart = Position <= 0, bShown = CurrentMode == EVisionMode::Playback;
		Clean.Reset();
		Exchange(*Done.Whole);
		LastWait = Now - AskedAt;
		if (bShown) JumpTo(bAtEnd ? Duration : bAtStart ? 0. : FMath::Clamp(BeatToTime(Beat), 0., Duration));
		else { Position = PositionFloor = 0; PlaybackEventIndex = 0; }
		SentEventIndex = 0;
		if (bIsPlayingBack)
		{
			FollowedPosition = SentUntil = Position;
			PlaybackClock.Reset(Now, Position, PlaybackRate);
		}
		return;
	}
	if (!Done.Joined)
	{
		// Too close to the end to change anything now. The next start has it.
		Clean = Done.Whole;
		return;
	}
	if (Done.From < PlaybackClock.At(Now + .06))
	{
		// The music got there first. Try again with more time in hand.
		JoinMargin = FMath::Min(2., JoinMargin * 2);
		Clean = Done.Whole;
		bAskAgain = true;
		return;
	}
	if (Done.From < SentUntil) SendLine(FString::Printf(TEXT("K %.6f\n"), PlaybackClock.Inverse(Done.From) - HostStart));
	Exchange(*Done.Joined);
	Clean = Done.Whole;
	SentEventIndex = FMath::Min(SentEventIndex, int32(Algo::LowerBoundBy(ActivePlan.Events, Done.From, &FRecordedEvent::TimestampSeconds)));
	SentUntil = FMath::Min(SentUntil, Done.From);
	LastWait = PlaybackClock.Inverse(Done.From) - AskedAt;
	JoinMargin = FMath::Max(.12, JoinMargin * .8);
	SendAhead();
	UE_LOG(LogTemp, Verbose, TEXT("[Vision] Interpretation joined at %.2f s, %.0f ms of work, heard after %.0f ms"), Done.From, LastWork * 1000, LastWait * 1000);
}

double UNoteManagerSubsystem::SourceBeat(int32 Bar) const
{
	// A bar under a repeat is reached the first time it is played.
	const int32 i = Bar - Interpreter.FirstBar;
	if (i <= 0 || Page.Visits.empty()) return 0;
	for (const auto& Visit : Page.Visits) if (Visit.Bar >= i) return Visit.Beat;
	return Page.Visits.back().Beat + Page.Visits.back().Length;
}

void UNoteManagerSubsystem::SeekSourceBar(int32 Bar)
{
	const double Beat = SourceBeat(Bar);
	// Whoever goes to another piece has finished repeating this one.
	if (bLoop && (BeatToTime(Beat) < LoopStart() - .01 || BeatToTime(Beat) >= LoopEnd())) ReleaseLoop();
	Seek(Beat <= 0 ? 0. : BeatToTime(Beat));
}

void UNoteManagerSubsystem::ReleaseLoop()
{
	bLoop = false;
	LoopA = LoopB = -1;
}

void UNoteManagerSubsystem::PlaySourceBars(int32 First, int32 End, bool bRepeat)
{
	if (!HasPerformance() || bIsRecording) return;
	PausePlayback();
	UseClean();
	const double A = SourceBeat(First), B = SourceBeat(End);
	const bool bLast = End >= Interpreter.FirstBar + int32(Page.Written.Bars.size());
	bLoop = bRepeat;
	LoopA = bRepeat ? A : -1.;
	LoopB = bRepeat && !bLast ? B : -1.;
	Seek(A <= 0 ? 0. : BeatToTime(A));
	StopBeat = bRepeat || bLast ? -1. : B;
	StartPlayback();
}

void UNoteManagerSubsystem::SendTone()
{
	// The sound of the instrument changes under the hand. It need not wait for the next beat.
	if (!bUseML || !bIsPlayingBack || bFollowing || bMediaSound || Look.Practice || !Study) return;
	const int32 At = GetSourceBar(), Piece = Interpreter.bMap ? FMath::Max(0, Interpreter.Map.PieceAt(At)) : 0;
	int32 Section = 0;
	if (Interpreter.bMap && Piece < int32(Interpreter.Map.Pieces.size()))
		for (int32 i = 0; i < int32(Interpreter.Map.Pieces[Piece].Sections.size()); ++i) if (Interpreter.Map.Pieces[Piece].Sections[i].Bar <= At) Section = i;
	const auto& Style = Interpreter.Effective(FInterpreter::EScope::Section, Piece, Section).Style;
	TSet<int32> Channels;
	for (int32 i = 0; i < FMath::Min(ActivePlan.Events.Num(), 64); ++i) if (ActivePlan.Events[i].Status == 0xC0) Channels.Add(ActivePlan.Events[i].Channel);
	FString Lines;
	const double Now = FMath::Max(0., PerformanceClock() - HostStart);
	for (int32 k = 0; k < Interpretation::KnobCount; ++k)
	{
		const int32 CC = Interpretation::Knobs[k].Controller;
		if (!CC) continue;
		const int32 Value = Interpretation::ToneValue(k, Sounds.IsOpen() ? Style.V[k] : 0);
		int32& Last = Tone.FindOrAdd(CC, -1);
		if (Last == Value) continue;
		Last = Value;
		for (int32 Channel : Channels) Lines += FString::Printf(TEXT("E %.4f %d %d %d\n"), Now, 0xB0 | Channel, CC, Value);
	}
	if (!Lines.IsEmpty()) SendLine(Lines);
}

void UNoteManagerSubsystem::TellSound()
{
	const int32 At = GetSourceBar(), Piece = Interpreter.bMap ? FMath::Max(0, Interpreter.Map.PieceAt(At)) : 0;
	Sounds.Place(HasPerformance() ? Interpreter.PlaceKey(FInterpreter::EScope::Piece, Piece, 0) : FString(), InRenderedScene() ? Look.Scene : bCinema ? Look.Room : 0);
	Sounds.Suggest(Interpreter.Effective(FInterpreter::EScope::Piece, Piece, 0).Style);
	const FString Line = Sounds.Tell();
	if (!Line.IsEmpty()) SendLine(Line);
	if (bToneOpen != Sounds.IsOpen())
	{
		bToneOpen = Sounds.IsOpen();
		Tone.Reset();
		SendTone();
	}
}

void UNoteManagerSubsystem::FollowTo(double Seconds)
{
	if (!bFollowing) return;
	// Repeats, cuts and breaks jump. Everything else glides.
	if (Seconds < Position - .25 || Seconds > Position + 1.5) JumpTo(FMath::Clamp(Seconds, 0., Duration));
	FollowedPosition = FMath::Max(Position, Seconds);
}

void UNoteManagerSubsystem::FollowRecording(bool bFollow)
{
	if (bFollow == bFollowing || (bFollow && (!HasPerformance() || bIsRecording))) return;
	if (!bFollow) { PausePlayback(); return; }
	if (bIsPlayingBack) PausePlayback();
	SetMode(EVisionMode::Playback);
	bFinished = false;
	ReleaseLoop();                       // the sound of a recording does not go in circles
	StopBeat = -1;
	FollowedPosition = Position = PositionFloor = FMath::Max(0., Position);
	SendLine(TEXT("X\n"));
	bIsPlayingBack = bFollowing = true;
}
