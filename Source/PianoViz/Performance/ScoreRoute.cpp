#include "Performance/ScorePerformer.h"

#include <algorithm>
#include <cmath>
#include <map>

// From the printed page to what is heard: which bar is played when, and the notes of every visit.
// The page itself never changes. Each played note remembers the printed note it came from.

namespace Performer
{
namespace
{
constexpr double Near = 1e-3;
constexpr int MostPasses = 9;

/** The signs that take part in playback, after setting aside those that make no sense together. */
struct FSigns
{
	std::vector<uint32_t> Ending;      // passes on which a bar is played, 0 for all
	std::vector<int> Group;            // endings side by side share a number, -1 outside
	std::vector<bool> Last;            // the ending taken when nothing is repeated
	std::vector<int> Passes;           // of the whole section, at each repeat end. 1 does not go back
};

/** Whether a piece or a variation begins here. No repeat reaches back over it. The page says so with a final or thick double bar line, or by
 *  printing the time signature in force once more at the start of a line. */
bool Opens(const std::vector<FBar>& Bars, int i)
{
	if (i <= 0) return false;
	const FBar &Bar = Bars[i], &Last = Bars[i - 1];
	return ((Last.Line == FBar::Final || Last.Line == FBar::Heavy) && !Last.bRepeatEnd)
		|| (Bar.bSystem && Bar.Sign != FBar::NoSign && Bar.BeatType == Last.BeatType && std::abs(Bar.Meter - Last.Meter) < Near);
}

/** Where D.C. or D.S. leads, and the bar after which the music goes on behind it. */
struct FReturn { int To = -1, Stop = -1; };

FReturn ReturnFrom(const std::vector<FBar>& Bars, int i)
{
	const int N = int(Bars.size());
	const auto Before = [&](int From, auto Is) { while (From >= 0 && !Is(From)) --From; return From; };
	const auto Opening = [&](int From) { return std::max(0, Before(From, [&](int k) { return Opens(Bars, k); })); };
	const auto Closes = [&](int k) { return Bars[k].bRepeatEnd || Bars[k].Line != FBar::Plain; };
	// A part that is played again without the word Fine ends where its first section does, with the last of its endings.
	const auto First = [&](int From)
	{
		while (From < i && !Closes(From)) ++From;
		while (From + 1 < i && Bars[From].Ending && Bars[From + 1].Ending && !(Bars[From + 1].Ending & 1)) ++From;
		return From < i ? From : -1;
	};
	if (Bars[i].Jump & FBar::DalSegno)
	{
		// The nearest sign before it. One that stands in the same bar only counts when there is no other.
		const auto Is = [&](int k) { return (Bars[k].Jump & FBar::Segno) != 0; };
		int To = Before(i - 1, Is);
		if (To < 0 && Is(i)) To = i;
		return {To, -1};
	}
	const int Fine = Before(i, [&](int k) { return (Bars[k].Jump & FBar::Fine) != 0; });
	// Old editions mark the head of a variation with the sign and write D.C. for the way back to it. A sign that a D.S. asks for is not meant.
	const int Sign = Before(i - 1, [&](int k) { return (Bars[k].Jump & FBar::Segno) != 0; });
	const int Past = Before(i - 1, [&](int k) { return (Bars[k].Jump & FBar::DaCapo) != 0; });
	// Behind another D.C. a new variation has begun. Without a sign and the word Fine, its two sections still tell: A :||: B D.C. is A, A, B, A.
	// Not if the D.C. before it led to an earlier dance: a second trio goes there as well.
	if (Past >= 0 && Sign <= Past && Fine <= Past && ReturnFrom(Bars, Past).To >= Opening(Past))
	{
		const int End = Before(i - 1, [&](int k) { return Bars[k].bRepeatEnd; });
		int To = End;
		while (To > Past + 1 && !Bars[To].bRepeatStart && !Opens(Bars, To) && !Bars[To - 1].bRepeatEnd) --To;
		if (End > Past) return {To, First(End)};
	}
	if (Sign > Past && Sign >= Opening(i) && (Sign == 0 || Closes(Sign - 1) || Bars[Sign].bRepeatStart || Opens(Bars, Sign)))
	{
		bool bAsked = false;
		for (int k = Sign; k < N && !bAsked && !(k > Sign && (Bars[k].Jump & FBar::Segno)); ++k) bAsked = (Bars[k].Jump & FBar::DalSegno) != 0;
		if (!bAsked) return {Sign, Fine >= Sign ? -1 : First(Sign)};
	}
	// To the beginning of the piece, dance or variation that has the word Fine.
	if (Fine >= 0) return {Fine > Past ? std::max(Opening(Fine), Past + 1) : Opening(Fine), -1};
	for (int k = 0; k < i; ++k) if (Bars[k].Jump & FBar::ToCoda) return {Opening(k), -1};
	// Without that word it stands at the end of something. A trio leads back to the dance before it.
	const bool bEnds = i + 1 == N || Bars[i].Line != FBar::Plain || Bars[i].bRepeatEnd || Opens(Bars, i + 1);
	const int Here = Opening(i);
	return !bEnds ? FReturn() : Here > 0 ? FReturn{Opening(Here - 1), Here - 1} : FReturn{0, -1};
}

FSigns Settle(const std::vector<FBar>& Bars)
{
	const int N = int(Bars.size());
	FSigns S;
	S.Ending.assign(N, 0); S.Group.assign(N, -1); S.Last.assign(N, false); S.Passes.assign(N, 1);
	for (int i = 0; i < N; ++i) if (Bars[i].bRepeatEnd) S.Passes[i] = std::max(1, std::min(Bars[i].Times, MostPasses));

	struct FBracket { int First, Last; uint32_t Passes; };
	std::vector<FBracket> Brackets;
	for (int i = 0; i < N; ++i)
	{
		if (!Bars[i].Ending) continue;
		if (i == 0 || Bars[i].bEndingStart || Bars[i - 1].Ending != Bars[i].Ending || Bars[i - 1].bRepeatEnd) Brackets.push_back({i, i, Bars[i].Ending});
		else Brackets.back().Last = i;
	}
	int Groups = 0;
	for (size_t a = 0; a < Brackets.size();)
	{
		size_t b = a + 1;
		while (b < Brackets.size() && Brackets[b].First == Brackets[b - 1].Last + 1 && !(Brackets[b].Passes & 1)) ++b;
		uint32_t All = 0, Seen = 0;
		bool bSound = (Brackets[a].Passes & 1) != 0;                 // begins with a first ending
		for (size_t k = a; k < b; ++k)
		{
			bSound &= !(Seen & Brackets[k].Passes);                  // no pass has two endings
			Seen |= Brackets[k].Passes; All |= Brackets[k].Passes;
		}
		int Most = 0;
		while (Most < MostPasses && (All >> Most & 1)) ++Most;
		bSound &= !(All >> Most);                                    // and none is missing
		const FBracket& First = Brackets[a];
		// A lone first ending needs its repeat sign. Followed by a second ending, the second proves it.
		if (b == a + 1 && !Bars[First.Last].bRepeatEnd) bSound = false;
		if (bSound)
		{
			// Cut off from where it goes back to, the section is played once, with its last ending.
			bool bHeld = false;
			for (size_t k = a; k < b; ++k) bHeld |= Bars[Brackets[k].Last].bRepeatEnd && Bars[Brackets[k].Last].Times <= 1;
			for (size_t k = a; k < b; ++k)
			{
				const uint32_t Passes = !bHeld ? Brackets[k].Passes : k + 1 == b ? 1u : 2u;
				for (int i = Brackets[k].First; i <= Brackets[k].Last; ++i) { S.Ending[i] = Passes; S.Group[i] = Groups; S.Last[i] = k + 1 == b; }
				S.Passes[Brackets[k].Last] = bHeld ? 1 : std::max(Most, b == a + 1 ? 2 : 1);
			}
			++Groups;
		}
		a = b;
	}
	return S;
}
}

std::vector<int> RepeatTargets(const std::vector<FBar>& Bars)
{
	const FSigns S = Settle(Bars);
	std::vector<int> Out(Bars.size(), -1);
	int Start = 0;
	for (int i = 0; i < int(Bars.size()); ++i)
	{
		if (Bars[i].bRepeatStart || Opens(Bars, i)) Start = i;
		if (S.Passes[i] > 1) Out[i] = Start;
		const bool bLeaves = S.Group[i] >= 0 ? i + 1 >= int(Bars.size()) || S.Group[i + 1] != S.Group[i] : S.Passes[i] > 1;
		if (bLeaves) Start = i + 1;
	}
	return Out;
}

std::vector<FVisit> Route(const std::vector<FBar>& Bars)
{
	const int N = int(Bars.size());
	const FSigns S = Settle(Bars);
	std::vector<FVisit> Out;
	double Beat = 0;
	int Start = 0, Pass = 1;
	int Jump = -1, Stop = -1;                     // the D.C. or D.S. being played, and where it stops without the word Fine
	std::vector<bool> Used(N, false);
	const auto Taken = [&](int i)                 // on such a return: the ending with the word Fine, or else the last one
	{
		int First = i, End = i;
		while (First > 0 && S.Group[First - 1] == S.Group[i]) --First;
		while (End < N && S.Group[End] == S.Group[i]) ++End;
		for (int k = First; k < End; ++k) if (Bars[k].Jump & FBar::Fine) return S.Ending[k] == S.Ending[i];
		return bool(S.Last[i]);
	};
	const auto Find = [&](uint8_t Sign, int From)
	{
		for (int i = From; i < N; ++i) if (Bars[i].Jump & Sign) return i;
		return -1;
	};
	// Every step back raises the pass or happens once, so this always ends.
	for (int i = 0; i < N;)
	{
		const bool bReturned = Jump >= 0;         // repeats are not taken again
		if ((Bars[i].bRepeatStart || Opens(Bars, i)) && i != Start) { Start = i; Pass = 1; }
		if (S.Ending[i])
		{
			int Last = i;                         // of the endings standing here
			while (Last < N && S.Group[Last] == S.Group[i]) ++Last;
			if (bReturned ? !Taken(i) : !(S.Ending[i] >> (Pass - 1) & 1))
			{
				const uint32_t Skip = S.Ending[i];
				while (i < Last && S.Ending[i] == Skip) ++i;
				if (i == Last) { Start = i; Pass = 1; }
				continue;
			}
		}
		Out.push_back({i, Pass, Beat, Bars[i].Length});
		Beat += Bars[i].Length;
		if (bReturned && ((Bars[i].Jump & FBar::Fine) || i == Stop || i == Jump))
		{
			// What follows the jump has not been played yet, such as the next variation.
			i = Start = Jump + 1; Pass = 1; Jump = Stop = -1;
			continue;
		}
		if (S.Passes[i] > Pass && !bReturned) { ++Pass; i = Start; continue; }
		const bool bLeaves = S.Group[i] >= 0 ? i + 1 >= N || S.Group[i + 1] != S.Group[i] : S.Passes[i] > 1;
		if (S.Group[i] >= 0 && !bLeaves && S.Ending[i + 1] != S.Ending[i])
		{
			// This ending is the last one asked for. What stands beside it has been played.
			const int Here = S.Group[i];
			while (i < N && S.Group[i] == Here) ++i;
			Start = i; Pass = 1;
			continue;
		}
		if (bLeaves) { Start = i + 1; Pass = 1; }
		if (bReturned && (Bars[i].Jump & FBar::ToCoda))
		{
			const int Coda = Find(FBar::Coda, i + 1);
			if (Coda >= 0)
			{
				if (Coda > Jump) Jump = Stop = -1;        // new music, with its own repeats
				i = Start = Coda; Pass = 1;
				continue;
			}
		}
		if (!bReturned && !Used[i] && (Bars[i].Jump & (FBar::DaCapo | FBar::DalSegno)))
		{
			Used[i] = true;
			const FReturn Back = ReturnFrom(Bars, i);
			if (Back.To >= 0 && Back.To <= i) { Jump = i; Stop = Back.Stop; i = Start = Back.To; Pass = 1; continue; }
		}
		++i;
	}
	return Out;
}

bool IsPlain(const std::vector<FVisit>& Visits)
{
	for (size_t i = 0; i < Visits.size(); ++i) if (Visits[i].Bar != int(i)) return false;
	return true;
}

namespace
{
/** A tremolo between two chords, written out. */
std::vector<FNote> Shaken(const std::vector<FNote>& Notes)
{
	struct FKey
	{
		int Part, Bar, Voice;
		bool operator<(const FKey& B) const { return Part != B.Part ? Part < B.Part : Bar != B.Bar ? Bar < B.Bar : Voice < B.Voice; }
	};
	std::map<FKey, std::vector<size_t>> Lines;
	std::vector<FNote> Out;
	Out.reserve(Notes.size());
	for (size_t i = 0; i < Notes.size(); ++i)
	{
		if (Notes[i].Shake) Lines[{Notes[i].Part, Notes[i].Bar, Notes[i].Voice}].push_back(i);
		else Out.push_back(Notes[i]);
	}
	for (auto& Line : Lines)
	{
		std::stable_sort(Line.second.begin(), Line.second.end(), [&](size_t A, size_t B) { return Notes[A].Beat < Notes[B].Beat; });
		for (size_t a = 0; a < Line.second.size();)
		{
			const auto Chord = [&](size_t From)
			{
				size_t To = From;
				while (To < Line.second.size() && Notes[Line.second[To]].Beat < Notes[Line.second[From]].Beat + Near) ++To;
				return To;
			};
			const size_t b = Chord(a);
			const FNote& First = Notes[Line.second[a]];
			if (First.Shake != 1 || b >= Line.second.size() || Notes[Line.second[b]].Shake != 2)
			{
				// Half a tremolo. The chord keeps the length it was given.
				for (; a < b; ++a) { Out.push_back(Notes[Line.second[a]]); Out.back().Shake = 0; Out.back().Tremolo = 0; }
				continue;
			}
			const size_t c = Chord(b);
			const FNote& Second = Notes[Line.second[b]];
			const double Total = Second.Beat + Second.Length - First.Beat;
			const int Count = std::max(2, std::min(128, int(std::lround(Total * (1 << std::max(0, std::min(First.Tremolo, 5)))))));
			for (int k = 0; k < Count; ++k)
				for (size_t j = k % 2 ? b : a; j < (k % 2 ? c : b); ++j)
				{
					FNote Stroke = Notes[Line.second[j]];
					Stroke.Beat = First.Beat + Total * k / Count;
					Stroke.Length = Total / Count;
					Stroke.Shake = Stroke.Tremolo = 0;
					if (k > 1) Stroke.Marks &= ~uint32_t(Accent | Marcato | Sforzando | Arpeggio | ArpeggioDown);
					Stroke.Marks &= ~uint32_t(Staccato | Staccatissimo);
					Out.push_back(Stroke);
				}
			a = c;
		}
	}
	return Out;
}
}

FScore Unfold(const FScore& Source, const std::vector<FVisit>& Visits)
{
	FScore Out;
	Out.Programs = Source.Programs;
	const std::vector<FBar>& Bars = Source.Bars;
	const int Count = int(Bars.size());
	const auto BarOf = [&](double Beat)
	{
		auto It = std::upper_bound(Bars.begin(), Bars.end(), Beat + Near, [](double B, const FBar& X) { return B < X.Beat; });
		return std::max(0, int(It - Bars.begin()) - 1);
	};
	const auto EndOf = [&](int Bar) { return Bars[Bar].Beat + Bars[Bar].Length; };

	std::vector<FNote> Notes = Source.Notes;
	for (size_t i = 0; i < Notes.size(); ++i)
	{
		Notes[i].Written = int(i);
		if (Count && (Notes[i].Bar < 0 || Notes[i].Bar >= Count)) Notes[i].Bar = BarOf(Notes[i].Beat);
	}
	bool bAsPrinted = IsPlain(Visits) && int(Visits.size()) == Count;
	for (int v = 0; v < Count && bAsPrinted; ++v) bAsPrinted = std::abs(Visits[v].Beat - Bars[v].Beat) < Near;
	for (const FNote& N : Notes) bAsPrinted &= N.Shake == 0;
	if (bAsPrinted || !Count)
	{
		// Nothing is played out, so every note keeps its place in the list.
		if (!bAsPrinted) Notes = Shaken(Notes);
		Out = Source;
		Out.Sheet.clear();
		for (FNote& N : Notes) if (Count) N.Visit = N.Bar;
		for (int b = 0; b < Count; ++b) { Out.Bars[b].Written = b; Out.Bars[b].Pass = 1; }
		Out.Notes = std::move(Notes);
		return Out;
	}
	Notes = Shaken(Notes);
	std::vector<std::vector<int>> Struck(Count), Held(Count);
	for (int i = 0; i < int(Notes.size()); ++i)
	{
		const FNote& N = Notes[i];
		Struck[N.Bar].push_back(i);
		if (!(N.Marks & Grace))
			for (int b = N.Bar + 1; b < Count && Bars[b].Beat < N.Beat + N.Length - Near; ++b) Held[b].push_back(i);
	}

	struct FOpen { int Out, Part, Pitch; };
	std::map<int, FOpen> Open;                          // printed notes still sounding when the last visit ended
	const auto Answer = [&](const FNote& N)             // the same key held up to this bar line
	{
		for (auto It = Open.begin(); It != Open.end(); ++It) if (It->second.Part == N.Part && It->second.Pitch == N.Pitch) return It;
		return Open.end();
	};
	int Run = -1;
	std::vector<int> Runs;                              // first visit of every stretch read straight on
	for (int v = 0; v < int(Visits.size()); ++v)
	{
		const FVisit& Visit = Visits[v];
		const int b = Visit.Bar;
		const double Shift = Visit.Beat - Bars[b].Beat;
		const bool bOn = v > 0 && Visits[v - 1].Bar + 1 == b;
		if (!bOn) { Runs.push_back(v); ++Run; }

		FBar Bar = Bars[b];
		Bar.Beat = Visit.Beat;
		Bar.Written = b;
		Bar.Pass = Visit.Pass;
		Out.Bars.push_back(Bar);

		std::map<int, FOpen> Now;
		const auto Slur = [&](FNote& N) { if (N.Slur >= 0) N.Slur += Run * 1000000; };
		for (int i : Held[b])
		{
			const FNote& N = Notes[i];
			const double Rest = std::min(N.Beat + N.Length, EndOf(b)) - Bars[b].Beat;
			auto Found = bOn ? Open.find(i) : Answer(N);
			int At;
			if (Found != Open.end()) { At = Found->second.Out; Out.Notes[At].Length += Rest; Open.erase(Found); }
			else
			{
				// Reached from elsewhere: nothing is sounding that could be held on, so the key goes down again.
				FNote Again = N;
				Again.Beat = Visit.Beat; Again.Length = Rest; Again.Visit = v; Again.Bar = v;
				Again.Marks &= Fermata; Again.Tremolo = 0;
				Slur(Again);
				At = int(Out.Notes.size());
				Out.Notes.push_back(Again);
			}
			if (N.Beat + N.Length > EndOf(b) + Near) Now[i] = {At, N.Part, N.Pitch};
		}
		for (int i : Struck[b])
		{
			const FNote& N = Notes[i];
			const bool bGrace = (N.Marks & Grace) != 0;
			const bool bLong = !bGrace && b + 1 < Count && N.Beat + N.Length > EndOf(b) + Near;
			const double Length = bLong ? EndOf(b) - N.Beat : N.Length;
			int At = -1;
			if (N.bTieIn && !bOn && !bGrace && N.Beat < Bars[b].Beat + Near)
			{
				auto Found = Answer(N);
				if (Found != Open.end()) { At = Found->second.Out; Out.Notes[At].Length += Length; Open.erase(Found); }
			}
			if (At < 0)
			{
				FNote Play = N;
				Play.Beat += Shift; Play.Length = Length; Play.Visit = v; Play.Bar = v;
				Slur(Play);
				At = int(Out.Notes.size());
				Out.Notes.push_back(Play);
			}
			if (bLong || (N.bTieOut && !bGrace && N.Beat + N.Length > EndOf(b) - Near)) Now[i] = {At, N.Part, N.Pitch};
		}
		Open.swap(Now);
	}
	std::stable_sort(Out.Notes.begin(), Out.Notes.end(), [](const FNote& A, const FNote& B) { return A.Beat < B.Beat; });

	// Everything else belongs to a stretch of bars read straight on.
	const bool bLevels = !Source.Dynamics.empty() || !Source.Hairpins.empty();
	for (size_t r = 0; r < Runs.size(); ++r)
	{
		const int First = Runs[r], Last = (r + 1 < Runs.size() ? Runs[r + 1] : int(Visits.size())) - 1;
		const double From = Bars[Visits[First].Bar].Beat, To = EndOf(Visits[Last].Bar), Shift = Visits[First].Beat - From;
		const bool bEnd = Visits[Last].Bar + 1 == Count, bBack = First > 0 && Visits[First].Bar <= Visits[First - 1].Bar;
		const auto Inside = [&](double Beat) { return Beat > From - Near && (Beat < To - Near || (bEnd && Beat < To + 1)); };
		const auto Copy = [&](const auto& List, auto& Into)
		{
			for (auto Item : List) if (Inside(Item.Beat)) { Item.Beat += Shift; Into.push_back(Item); }
		};
		if (bBack)
		{
			// Going back restores what was printed there. Going forward past an ending keeps what is being played.
			if (bLevels)
				for (int Part = 0; Part < std::max(1, int(Source.Programs.size())); ++Part)
				{
					bool bSaid = false;
					for (const FDynamic& D : Source.Dynamics) bSaid |= D.Part == Part && D.Beat > From - Near && D.Beat < From + .3;
					if (bSaid) continue;
					const float Up = LevelAt(Source, Part, 0, From), Down = LevelAt(Source, Part, 1, From);
					Out.Dynamics.push_back({From + Shift, Part, 0, Up, true});
					if (Up != Down) Out.Dynamics.push_back({From + Shift, Part, 1, Down, false});
				}
			const FTempo* Pace = nullptr;
			bool bEver = false;
			for (const FTempo& T : Source.Tempos) { bEver = true; if (T.Beat < From + Near && (!Pace || T.Beat >= Pace->Beat)) Pace = &T; }
			if (Pace) { if (Pace->Beat < From - Near) Out.Tempos.push_back({From + Shift, Pace->BPM}); }
			else if (bEver) Out.Tempos.push_back({From + Shift, 120});
			std::map<std::pair<int, int>, FTechnique> Set;
			for (const FTechnique& T : Source.Techniques) if (T.Beat < From - Near) Set.insert_or_assign({T.Part, T.Control}, T);
			for (auto& T : Set) { T.second.Beat = From + Shift; Out.Techniques.push_back(T.second); }
		}
		Copy(Source.Dynamics, Out.Dynamics);
		Copy(Source.Tempos, Out.Tempos);
		Copy(Source.Techniques, Out.Techniques);

		// The foot comes up before a jump and goes down again where the page has it down.
		std::map<int, bool> Down;
		std::vector<FPedal> Pedals = Source.Pedals;
		std::stable_sort(Pedals.begin(), Pedals.end(), [](const FPedal& A, const FPedal& B) { return A.Beat < B.Beat; });
		if (First > 0)
		{
			for (const FPedal& P : Pedals) if (P.Beat < From - Near) Down[P.Part] = P.bDown;
			for (const auto& P : Down) if (P.second) Out.Pedals.push_back({From + Shift, P.first, true});
		}
		for (FPedal P : Pedals) if (Inside(P.Beat)) { Down[P.Part] = P.bDown; P.Beat += Shift; Out.Pedals.push_back(P); }
		if (r + 1 < Runs.size()) for (const auto& P : Down) if (P.second) Out.Pedals.push_back({To + Shift, P.first, false});

		const auto Clip = [&](const auto& List, auto& Into)
		{
			for (auto Item : List)
			{
				Item.Start = std::max(Item.Start, From); Item.End = std::min(Item.End, bEnd ? 1e9 : To);
				if (Item.End < Item.Start + .1 || Item.Start > To) continue;
				Item.Start += Shift; Item.End += Shift;
				Into.push_back(Item);
			}
		};
		Clip(Source.Hairpins, Out.Hairpins);
		Clip(Source.Ramps, Out.Ramps);
	}
	std::stable_sort(Out.Pedals.begin(), Out.Pedals.end(), [](const FPedal& A, const FPedal& B) { return A.Beat != B.Beat ? A.Beat < B.Beat : !A.bDown && B.bDown; });
	return Out;
}
}
