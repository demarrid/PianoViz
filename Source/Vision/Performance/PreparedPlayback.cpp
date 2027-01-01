#include "Performance/PreparedPlayback.h"

#include "Actors/FallingNoteActor.h"
#include "Notation/Engraver.h"
#include "Algo/Sort.h"

namespace
{
/** Staccato lights the page least, then sforzando, then tremolo, and an accent most. Plain notes do not light it. */
float BurstWeight(const Performer::FNote& Note, const Performer::FNote* Written)
{
	using namespace Performer;
	if (Note.Marks & (Accent | Marcato)) return 1.f;
	// Chords that alternate are played out as plain strokes, so the printed note tells.
	if (Note.Tremolo > 0 || (Written && (Written->Tremolo > 0 || Written->Shake > 0))) return .75f;
	if (Note.Marks & Sforzando) return .55f;
	return Note.Marks & (Staccato | Staccatissimo) ? .35f : 0.f;
}

TArray<FPageBurst> FindBursts(const TArray<FRecordedEvent>& Events, const FPlayedPage& Page)
{
	constexpr double Together = .045;
	constexpr int32 Full = 8;                // notes that reach the full light
	TArray<FPageBurst> Out;
	float Weight = 0.f;
	int32 Count = 0, Loudest = 0;
	for (const FRecordedEvent& Ev : Events)
	{
		if (Ev.Status != 0 || Ev.Channel == 9 || !Ev.bIsNoteOn || Ev.Velocity <= 0 || Ev.Source < 0 || Ev.Source >= int32(Page.Played.Notes.size())) continue;
		const Performer::FNote& Note = Page.Played.Notes[Ev.Source];
		const int32 From = Note.Written >= 0 ? Note.Written : Ev.Source;
		const float Own = BurstWeight(Note, From < int32(Page.Written.Notes.size()) ? &Page.Written.Notes[From] : nullptr);
		if (Own <= 0.f) continue;
		if (Out.IsEmpty() || Ev.TimestampSeconds - Out.Last().Time > Together)
		{
			Out.Add({Ev.TimestampSeconds, 0.f});
			Weight = 0.f;
			Count = Loudest = 0;
		}
		Weight = FMath::Max(Weight, Own);
		Loudest = FMath::Max(Loudest, Ev.Velocity);
		++Count;
		Out.Last().Force = Weight * Loudest / 127.f * FMath::Lerp(.5f, 1.f, float(FMath::Min(Count, Full) - 1) / (Full - 1));
	}
	return Out;
}
}

FPreparedPlayback FPreparedPlayback::Make(FPlaybackPlan&& InPlan, const FPlayedPage& Page, bool bPerformedSheet, TSharedPtr<const FPerformedSheet> Like)
{
	const Performer::FScore& Score = Page.Played;
	FPreparedPlayback P;
	P.Plan = MoveTemp(InPlan);
	P.bReady = true;
	const auto& Events = P.Plan.Events;
	P.Duration = Events.IsEmpty() ? 0 : Events.Last().TimestampSeconds;
	P.Bursts = FindBursts(Events, Page);

	const int32 Sources = int32(Score.Notes.size());
	TArray<int32> Counts;
	Counts.Init(0, Sources + 128);
	TMap<int32, TArray<int32>> Open;
	for (const FRecordedEvent& Ev : Events)
	{
		if (Ev.Status != 0 || Ev.Channel == 9) continue;
		TArray<int32>& Held = Open.FindOrAdd(Ev.Channel * 128 + Ev.MidiNote);
		if (Ev.bIsNoteOn && Ev.Velocity > 0)
		{
			const int32 Index = P.Roll.Num();
			Held.Add(Index);
			FRollNote& Note = P.Roll.AddDefaulted_GetRef();
			Note.Start = Ev.TimestampSeconds;
			Note.End = P.Duration;
			Note.Pitch = Ev.MidiNote;
			Note.Velocity = Ev.Velocity;
			Note.Hand = Ev.Hand;
			Note.Source = Ev.Source;
			P.Lowest = FMath::Min(P.Lowest, Note.Pitch);
			P.Highest = FMath::Max(P.Highest, Note.Pitch);
			const bool bWritten = Ev.Source >= 0 && Ev.Source < Sources;
			if (bWritten) Note.Staff = Score.Notes[Ev.Source].Staff;
			Note.Key = StrokeKey(bWritten ? Ev.Source : -1, Note.Pitch & 127, Counts[bWritten ? Ev.Source : Sources + (Note.Pitch & 127)]++);
			P.Strokes.Add(Note.Key, Index);
		}
		else if (!Held.IsEmpty())
		{
			P.Roll[Held[0]].End = Ev.TimestampSeconds;
			Held.RemoveAt(0);
		}
	}
	// Each actual attack keeps its own interval, even on a rapid repeated key.
	double Latest = -1;
	P.RollEnds.Reserve(P.Roll.Num());
	for (const FRollNote& Note : P.Roll) P.RollEnds.Add(Latest = FMath::Max(Latest, Note.End));

	// A performance that came without a page is written down from its sounding strokes. The engraver
	// snaps the drawn rhythm, while the highlights below keep the exact played times.
	if (bPerformedSheet && !Page.bPrinted && !Score.Bars.empty())
	{
		// Two attacks on one key that come too close become one, and which ones do depends on the timing. The page
		// shows them all, except where the same note is written twice on one staff.
		for (const FRecordedEvent& Ev : Events) if (Ev.Channel == 9 && Ev.Source >= 0 && Ev.Source < Sources) Counts[Ev.Source] = -1;
		TSet<uint64> Places;
		Places.Reserve(Sources);
		TArray<int32> Silent;
		for (int32 i = 0; i < Sources; ++i)
		{
			const auto& Note = Score.Notes[i];
			if (Counts[i] < 0 || Counts[i] > 1) continue;
			bool bTwice = false;
			Places.Add(uint64(FMath::RoundToInt64(FMath::Max(0., Note.Beat) * 96)) << 9 | uint64(Note.Staff > 0) << 8 | uint64(Note.Pitch & 127) << 1 | uint64((Note.Marks & Performer::Grace) != 0), &bTwice);
			if (!bTwice && Counts[i] == 0) Silent.Add(i);
			Counts[i] = bTwice ? -1 : 1;
		}
		// A trill with a few strokes more or less keeps its picture, so that a change of style does not engrave everything again.
		bool bSame = Like && Like->Counts.Num() == Counts.Num();
		for (int32 i = 0; bSame && i < Counts.Num(); ++i)
		{
			const int32 A = Like->Counts[i], B = Counts[i];
			bSame = A == B || (i < Sources && A > 1 && B > 1 && A <= B * 2 && B <= A * 2);
		}
		if (bSame) P.Sheet = Like;
		else
		{
			std::vector<Engraver::FPlayed> Played;
			Played.reserve(P.Roll.Num() + Silent.Num());
			TArray<int32> Keys;
			Keys.Reserve(P.Roll.Num() + Silent.Num());
			for (int32 i = 0; i < P.Roll.Num(); ++i)
			{
				const FRollNote& N = P.Roll[i];
				Keys.Add(N.Key);
				if (N.Source >= 0 && N.Source < Sources && Counts[N.Source] < 0) continue;
				double Beat = FMath::Max(0., P.Plan.BeatAt(N.Start)), Length = FMath::Max(.02, P.Plan.BeatAt(N.End) - Beat);
				// A note that is simply played looks the way it is written, however freely it is timed.
				if (N.Source >= 0 && N.Source < Sources && Counts[N.Source] == 1 && !P.Plan.Beats.empty())
				{
					const auto& Note = Score.Notes[N.Source];
					if (!(Note.Marks & Performer::Grace)) { Beat = Note.Beat; Length = Note.Length; }
				}
				const int Staff = N.Staff >= 0 ? N.Staff : N.Hand >= 0 ? N.Hand : int(N.Pitch < 60);
				Played.push_back({N.Pitch, Beat, Length, Staff > 0 ? 1 : 0, N.Hand, i});
			}
			for (int32 i : Silent)
			{
				const auto& Note = Score.Notes[i];
				const int Staff = Note.Staff >= 0 ? Note.Staff : Note.Hand >= 0 ? Note.Hand : int(Note.Pitch < 60);
				Played.push_back({Note.Pitch, Note.Beat, Note.Length, Staff > 0 ? 1 : 0, Note.Hand, Keys.Num()});
				Keys.Add(StrokeKey(i, Note.Pitch & 127, 0));
			}
			auto Sheet = MakeShared<FPerformedSheet>();
			Sheet->Notes = Engraver::Transcribe(Played, Score.Bars);
			Sheet->Counts = Counts;
			Sheet->Strokes.Reserve(int32(Sheet->Notes.size()));
			for (const auto& Note : Sheet->Notes) Sheet->Strokes.Add(Keys.IsValidIndex(Note.Stroke) ? Keys[Note.Stroke] : -1);
			P.Sheet = Sheet;
		}
	}

	const std::vector<Performer::FSheetNote>& Shown = P.Sheet ? P.Sheet->Notes : Page.Written.Sheet;
	const int32 Count = int32(Shown.size());
	const auto& Visits = Page.Visits;
	const auto& Bars = Page.Written.Bars;

	// When every played note sounds. A trill counts from its first stroke to its last.
	TArray<FSheetSpan> Heard;
	Heard.Init({-1., -1.}, Sources);
	for (const Performer::FVisit& Visit : Visits) P.VisitOn.Add(P.Plan.TimeAt(Visit.Beat));
	for (const FRecordedEvent& Ev : Events)
	{
		if (Ev.Status != 0 || !Heard.IsValidIndex(Ev.Source)) continue;
		FSheetSpan& Span = Heard[Ev.Source];
		if (!Ev.bIsNoteOn) { Span.Off = Ev.TimestampSeconds; continue; }
		if (Span.On < 0.) { Span.On = Ev.TimestampSeconds; Span.Velocity = Ev.Velocity; }
		if (const int32 Visit = Score.Notes[Ev.Source].Visit; P.VisitOn.IsValidIndex(Visit)) P.VisitOn[Visit] = FMath::Min(P.VisitOn[Visit], Ev.TimestampSeconds);
	}
	// The last time playback went back before each visit. Everything it is about to play again waits from there.
	TArray<double> TurnedBack;
	for (int32 v = 0; v < int32(Visits.size()); ++v)
		TurnedBack.Add(v == 0 || Visits[v].Bar <= Visits[v - 1].Bar ? P.VisitOn[v] : double(TurnedBack[v - 1]));
	TArray<TArray<int32>> Strokes, Visited;   // of each printed note on every visit, and of each printed bar
	Strokes.SetNum(int32(Page.Written.Notes.size()));
	for (int32 i = 0; i < Heard.Num(); ++i)
		if (const int32 From = Score.Notes[i].Written >= 0 ? Score.Notes[i].Written : i; Heard[i].On >= 0. && Strokes.IsValidIndex(From)) Strokes[From].Add(i);
	Visited.SetNum(int32(Bars.size()));
	for (int32 v = 0; v < int32(Visits.size()); ++v) Visited[Visits[v].Bar].Add(v);

	P.SheetFirst.Reserve(Count + 1);
	P.SheetSpans.Reserve(Count);
	for (int32 i = 0; i < Count; ++i)
	{
		const Performer::FSheetNote& Note = Shown[i];
		const int32 First = P.SheetSpans.Num();
		P.SheetFirst.Add(First);
		int32 Key = P.Sheet ? P.Sheet->Strokes[i] : -1;
		if (Key >= 0)
		{
			const int32 From = Key & ((1 << 21) - 1), Drawn = P.Sheet->Counts[From], Played = Counts[From];
			if (Drawn > 1 && Played > 1 && Drawn != Played) Key = StrokeKey(From, 0, FMath::RoundToInt32(double(Key >> 21) * (Played - 1) / (Drawn - 1)));
		}
		if (const int32* Stroke = Key != -1 ? P.Strokes.Find(Key) : nullptr)
		{
			const FRollNote& Roll = P.Roll[*Stroke];
			P.SheetSpans.Add({Note.bContinued ? P.Plan.TimeAt(Note.Beat) : Roll.Start, Roll.End, Roll.Velocity});
			continue;
		}
		const int32 Bar = Note.Bar >= 0 ? Note.Bar : [&]
		{
			const auto After = std::upper_bound(Bars.begin(), Bars.end(), Note.Beat + 1e-3, [](double B, const Performer::FBar& X) { return B < X.Beat; });
			return FMath::Max(0, int32(After - Bars.begin()) - 1);
		}();
		const auto AddSpan = [&](double Shift)
		{
			// The second half of a tie is not struck, so it appears on its beat.
			const double Start = Shift + Note.Beat;
			FSheetSpan Span{P.Plan.TimeAt(Note.At >= 0 && !Note.bContinued ? Shift + Note.At : Start), P.Plan.TimeAt(Note.AtEnd >= 0 ? Shift + Note.AtEnd : Start + Note.Length)};
			if (Strokes.IsValidIndex(Note.Source))
				for (const int32 k : Strokes[Note.Source])
				{
					const Performer::FNote& Head = Score.Notes[k];
					if (Head.Beat < Start - 1e-3 && Head.Beat + Head.Length > Start + 1e-3) { Span.Off = Heard[k].Off; Span.Velocity = Heard[k].Velocity; }
				}
			P.SheetSpans.Add(Span);
		};
		if (!Visited.IsValidIndex(Bar) || Visited[Bar].IsEmpty()) { AddSpan(0.); continue; }
		for (const int32 v : Visited[Bar])
		{
			const int32 New = P.SheetSpans.Num();
			bool bStruck = false;
			const double Shift = Visits[v].Beat - Bars[Bar].Beat;
			if (Strokes.IsValidIndex(Note.Source))
				for (const int32 k : Strokes[Note.Source])
				{
					// A tied note that is reached by a jump is struck again at the head that stands there.
					const Performer::FNote& Head = Score.Notes[k];
					if (Head.Visit != v || (Note.bContinued && Head.Beat < Note.Beat + Shift - 1e-3)) continue;
					P.SheetSpans.Add(Heard[k]);
					bStruck = true;
				}
			if (!bStruck) AddSpan(Shift);
			for (int32 s = New; s < P.SheetSpans.Num(); ++s) P.SheetSpans[s].From = FMath::Min(TurnedBack[v], P.SheetSpans[s].On);
		}
		Algo::Sort(MakeArrayView(P.SheetSpans).RightChop(First), [](const FSheetSpan& A, const FSheetSpan& B) { return A.On < B.On; });
	}
	P.SheetFirst.Add(P.SheetSpans.Num());
	return P;
}
