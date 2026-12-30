#include "Parsing/RhythmRepair.h"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <map>

// A misread dot, flag or voice makes a bar too long or too short, and as read
// every later note moves with it. The page holds more evidence than the
// durations: notes above one another sound together, notes further right sound
// later, and a bar lasts as long as its meter says. The onsets chosen here are
// those which contradict this evidence least, by weighted absolute difference.
// That is a linear programme over differences. Its dual is a minimum cost
// circulation, small enough to solve exactly by cancelling negative cycles.

namespace Rhythm
{
namespace
{
constexpr int Unit = 10080;            // per quarter: exact for tuplets of 3, 5, 7 and 9
constexpr int RepairInfinity = 1 << 28;

int Ticks(double Beats) { return (int)std::lround(Beats * Unit); }

class FOnsets
{
	struct FArc { int From, To, Room; int64_t Cost; };
	struct FTerm { int A, B, Gap, Weight; };
	std::vector<FArc> Arcs;            // arc i ^ 1 is the reverse of i
	std::vector<FTerm> Terms;
	int Count;

	void Arc(int From, int To, int Room, int Cost)
	{
		Arcs.push_back({From, To, Room, Cost});
		Arcs.push_back({To, From, 0, -(int64_t)Cost});
	}

public:
	explicit FOnsets(int InCount) : Count(InCount) {}

	/** B should come Gap after A. */
	void Expect(int A, int B, int Gap, int Weight)
	{
		if (A == B) return;
		Terms.push_back({A, B, Gap, Weight});
		Arc(A, B, Weight, -Gap);
		Arc(B, A, Weight, Gap);
	}
	/** B must come at least Gap after A. */
	void Require(int A, int B, int Gap) { Arc(A, B, RepairInfinity, -Gap); }

	int64_t Solve(std::vector<int>& Times)
	{
		std::vector<int64_t> Dist(Count);
		std::vector<int> Via(Count);
		for (int Round = 0; Round < 20000; ++Round)
		{
			std::fill(Dist.begin(), Dist.end(), 0);
			std::fill(Via.begin(), Via.end(), -1);
			int Changed = -1;
			for (int Pass = 0; Pass <= Count; ++Pass)
			{
				Changed = -1;
				for (int i = 0; i < (int)Arcs.size(); ++i)
				{
					const FArc& Edge = Arcs[i];
					if (Edge.Room > 0 && Dist[Edge.From] + Edge.Cost < Dist[Edge.To])
					{
						Dist[Edge.To] = Dist[Edge.From] + Edge.Cost;
						Via[Edge.To] = i;
						Changed = Edge.To;
					}
				}
				if (Changed < 0) break;
			}
			if (Changed < 0) break;
			for (int i = 0; i < Count; ++i) Changed = Arcs[Via[Changed]].From;
			int Room = RepairInfinity;
			int Node = Changed;
			do { Room = std::min(Room, Arcs[Via[Node]].Room); Node = Arcs[Via[Node]].From; } while (Node != Changed);
			do
			{
				Arcs[Via[Node]].Room -= Room;
				Arcs[Via[Node] ^ 1].Room += Room;
				Node = Arcs[Via[Node]].From;
			} while (Node != Changed);
		}
		Times.resize(Count);
		for (int i = 0; i < Count; ++i) Times[i] = (int)(Dist[0] - Dist[i]);
		int64_t Total = 0;
		for (const FTerm& Term : Terms) Total += (int64_t)Term.Weight * std::abs(Times[Term.B] - Times[Term.A] - Term.Gap);
		return Total;
	}
};

double Plain(double Beats)
{
	static const double Values[] = {.125, .25, 1. / 3, .5, .75, 1, 1.5, 2, 3, 4};
	double Best = Values[0];
	for (double Value : Values) if (std::fabs(std::log(Beats / Value)) < std::fabs(std::log(Beats / Best))) Best = Value;
	return Best;
}

/** Chords printed above one another. Returns the column of each chord. */
int Columns(const FBar& Bar, std::vector<int>& Column, std::vector<double>& X)
{
	const int Count = (int)Bar.Chords.size();
	std::vector<int> Order(Count);
	for (int i = 0; i < Count; ++i) Order[i] = i;
	std::stable_sort(Order.begin(), Order.end(), [&Bar](int A, int B) { return Bar.Chords[A].X < Bar.Chords[B].X; });
	Column.assign(Count, 0);
	X.clear();
	std::vector<int> Members;
	for (int i : Order)
	{
		const FChord& Chord = Bar.Chords[i];
		bool bNew = X.empty();
		if (!bNew)
		{
			const double Gap = Chord.X - X.back();
			// Two voices a second apart are printed side by side, about one note head.
			bool bSame = false, bVoice = false;
			for (int Other : Members)
			{
				bSame |= std::fabs(Bar.Chords[Other].Onset - Chord.Onset) < .01;
				bVoice |= Bar.Chords[Other].Voice == Chord.Voice;
			}
			bNew = bVoice || Gap > (bSame ? 15. : 3.5);
		}
		if (bNew) { X.push_back(Chord.X); Members.clear(); }
		Members.push_back(i);
		Column[i] = (int)X.size() - 1;
	}
	return (int)X.size();
}

/** Which chord a chord hands over to, or -1 for the end of the bar. */
struct FLink { int From, To, Weight; };

std::vector<FLink> Links(const FBar& Bar, const std::vector<int>& Column, int Count)
{
	const std::vector<FChord>& Chords = Bar.Chords;
	std::vector<FLink> Found;
	std::vector<char> bLed(Chords.size(), 0), bLeads(Chords.size(), 0);
	std::map<int, int> Last;
	std::vector<int> Starts;
	for (int i = 0; i < (int)Chords.size(); ++i)
		if (Last.emplace(Chords[i].Voice, i).second) Starts.push_back(i);
	Last.clear();
	for (int i = 0; i < (int)Chords.size(); ++i)
	{
		const auto Before = Last.find(Chords[i].Voice);
		if (Before != Last.end() && Chords[i].bFollows && Column[i] > Column[Before->second])
		{
			const FChord& From = Chords[Before->second];
			// Under one beam the order is certain. Between beams the reader may
			// have joined two voices, more so if a third one starts in between.
			int Weight = From.Beam >= 0 && From.Beam == Chords[i].Beam ? 8 : 4;
			if (Weight == 4) for (int k : Starts)
				if (Chords[k].Staff == From.Staff && Column[k] > Column[Before->second] && Column[k] < Column[i]) Weight = 2;
			Found.push_back({Before->second, i, Weight});
			if (Weight > 2) bLeads[Before->second] = bLed[i] = 1;
		}
		Last[Chords[i].Voice] = i;
	}
	// The reader often drops a voice and picks it up again under another number.
	for (int i = 0; i < (int)Chords.size(); ++i)
	{
		if (bLeads[i]) continue;
		int Next = -1;
		for (int k = 0; k < (int)Chords.size(); ++k)
			if (!bLed[k] && Chords[k].Staff == Chords[i].Staff && Column[k] > Column[i] && (Next < 0 || Column[k] < Column[Next])) Next = k;
		if (Next >= 0) Found.push_back({i, Next, 3});
		else Found.push_back({i, -1, Column[i] == Count - 1 ? 5 : 2});
	}
	return Found;
}

/** Best onsets for a bar of a given length. Returns the disagreement in weighted ticks. */
int64_t Fit(const std::vector<FLink>& Handovers, const std::vector<double>& Lengths, int Total, std::vector<int>& Times,
	const std::vector<int>& Column, const std::vector<double>& X)
{
	const int Count = (int)X.size(), Start = 0, End = Count + 1;
	FOnsets Onsets(Count + 2);
	Onsets.Require(Start, 1, 0);
	for (int c = 0; c < Count; ++c)
	{
		const bool bClose = c + 1 < Count && X[c + 1] - X[c] < 9;
		Onsets.Require(c + 1, c + 2, bClose ? 0 : Unit / 24);
		if (bClose) Onsets.Expect(c + 1, c + 2, 0, 1);
	}
	Onsets.Expect(Start, End, Total, 1000);
	Onsets.Expect(Start, 1, 0, 20);

	// Wider gaps last longer. Weak: it only settles what the durations leave open.
	const double Width = Count > 1 ? X.back() - X.front() : 0;
	for (int c = 0; c + 1 < Count; ++c)
		if (X[c + 1] - X[c] >= 9) Onsets.Expect(c + 1, c + 2, Ticks(Plain(Total * .85 / Unit * (X[c + 1] - X[c]) / Width)), 1);

	for (const FLink& Link : Handovers)
		Onsets.Expect(Column[Link.From] + 1, Link.To < 0 ? End : Column[Link.To] + 1, Ticks(Lengths[Link.From]), Link.Weight);
	return Onsets.Solve(Times);
}

void RepairBar(FBar& Bar, double Meter, bool bFirst)
{
	if (Bar.Chords.empty()) return;
	std::vector<FChord>& Chords = Bar.Chords;
	std::vector<int> Column;
	std::vector<double> X;
	const int Width = Columns(Bar, Column, X);
	const std::vector<FLink> Handovers = Links(Bar, Column, Width);
	std::vector<double> Lengths;
	for (const FChord& Chord : Chords) Lengths.push_back(Chord.Length);

	// Usually the meter. Other lengths need the voices to agree on them:
	// a pickup, or two bars whose bar line was missed.
	std::map<int, int> Ends;
	std::map<int, double> VoiceEnd;
	for (const FChord& Chord : Chords) VoiceEnd[Chord.Voice] = std::max(VoiceEnd[Chord.Voice], Chord.Onset + Chord.Length);
	for (const auto& Entry : VoiceEnd) ++Ends[Ticks(Entry.second)];
	std::map<int, int64_t> Totals;
	const int Normal = Ticks(Meter);
	Totals[Normal] = 0;
	if (Ticks(Bar.Length) > Normal * 3 / 2) Totals[Normal * 2] = Unit;
	// Every voice has to agree, and one voice alone is only believed at the start.
	if (Ends.size() == 1 && Ends.begin()->first > 0 && (bFirst || VoiceEnd.size() > 1))
		Totals.emplace(Ends.begin()->first, bFirst ? 0 : 2 * Unit);

	int64_t Best = INT64_MAX;
	int Total = Normal;
	std::vector<int> Times, Trial;
	for (const auto& Entry : Totals)
	{
		const int64_t Cost = Fit(Handovers, Lengths, Entry.first, Trial, Column, X) + Entry.second;
		if (Cost < Best) { Best = Cost; Total = Entry.first; Times = Trial; }
	}

	// Triplets are often printed without their number, and a beam too many or
	// too few changes every note under it.
	std::map<int, std::vector<int>> Beams;
	for (int i = 0; i < (int)Chords.size(); ++i) if (Chords[i].Beam >= 0) Beams[Chords[i].Beam].push_back(i);
	std::vector<std::vector<int>> Groups, Even;
	std::map<int, std::vector<int>> Alike;
	for (auto& Beam : Beams)
	{
		std::vector<int> Group = Beam.second;
		Groups.push_back(Group);
		if (Group.size() % 3 == 2)
			for (int i : {Group.front() - 1, Group.back() + 1})
				if (i >= 0 && i < (int)Chords.size() && Chords[i].bRest && Chords[i].Voice == Chords[Group[0]].Voice)
				{
					Group.push_back(i);
					break;
				}
		bool bEven = Group.size() % 3 == 0;
		for (int i : Group) bEven &= !Chords[i].bTuplet && std::fabs(Chords[i].Length - Chords[Group[0]].Length) < 1e-6;
		if (!bEven) continue;
		Even.push_back(Group);
		std::vector<int>& Same = Alike[Ticks(Chords[Group[0]].Length)];
		Same.insert(Same.end(), Group.begin(), Group.end());
	}
	const auto Try = [&](const std::vector<int>& Group, double Factor, int64_t Doubt)
	{
		std::vector<double> Changed = Lengths;
		for (int i : Group) Changed[i] = Chords[i].Length * Factor;
		const int64_t Cost = Fit(Handovers, Changed, Total, Trial, Column, X) + Doubt;
		if (Cost < Best) { Best = Cost; Times = Trial; Lengths = Changed; }
	};
	if (Best > Unit)
	{
		for (const auto& Same : Alike) if (Same.second.size() > 3) Try(Same.second, 2. / 3, Unit / 2);
		for (const auto& Group : Even) Try(Group, 2. / 3, Unit / 2);
		for (const auto& Group : Groups) { Try(Group, .5, 2 * Unit); Try(Group, 2, 2 * Unit); }
	}

	const double Origin = Times[0];
	for (int i = 0; i < (int)Chords.size(); ++i) Chords[i].Onset = (Times[Column[i] + 1] - Origin) / Unit;
	std::map<int, int> Next;
	for (int i = (int)Chords.size() - 1; i >= 0; --i)
	{
		// Hold a note until its voice moves on, unless it was read as shorter.
		double Limit = (double)Total / Unit;
		const auto After = Next.find(Chords[i].Voice);
		if (After != Next.end()) Limit = Chords[After->second].Onset;
		const double Room = Limit - Chords[i].Onset;
		Chords[i].Length = Room > .01 ? std::min(Lengths[i], Room) : std::min(Lengths[i], .25);
		Next[Chords[i].Voice] = i;
	}
	Bar.Length = (double)Total / Unit;
}
}

void Repair(std::vector<FBar>& Bars)
{
	// The length most voices have nearby stands in for a time signature that
	// was missed, or was read where the page has none.
	const int Count = (int)Bars.size();
	std::vector<std::map<int, int>> Votes(Count);
	for (int b = 0; b < Count; ++b)
	{
		std::map<int, double> Ends;
		for (const FChord& Chord : Bars[b].Chords) Ends[Chord.Voice] = std::max(Ends[Chord.Voice], Chord.Onset + Chord.Length);
		for (const auto& Entry : Ends) ++Votes[b][Ticks(Entry.second)];
	}
	std::vector<double> Meters(Count);
	for (int b = 0; b < Count; ++b)
	{
		std::map<int, int> Near;
		int All = 0;
		for (int k = std::max(0, b - 8); k <= std::min(Count - 1, b + 8); ++k)
			for (const auto& Vote : Votes[k]) { Near[Vote.first] += Vote.second; All += Vote.second; }
		int Common = 0, Most = 0;
		for (const auto& Vote : Near) if (Vote.first >= Unit && Vote.second > Most) { Most = Vote.second; Common = Vote.first; }
		const int Read = Ticks(Bars[b].Meter);
		const auto Support = Near.find(Read);
		const int Agree = Support == Near.end() ? 0 : Support->second;
		Meters[b] = Read > 0 && (Agree * 4 >= Most || Most * 3 < All) ? Bars[b].Meter : Common ? (double)Common / Unit : 4.;
	}
	for (int b = 0; b < Count; ++b) RepairBar(Bars[b], Meters[b], b == 0);
}
}
