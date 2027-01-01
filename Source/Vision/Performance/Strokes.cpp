#include "Performance/Strokes.h"

#include <algorithm>
#include <cmath>
#include <map>
#include <tuple>

namespace Performer
{
std::vector<FGraceGroup> GroupGraces(const std::vector<FGraceNote>& Graces)
{
	// By voice. Small notes that end a bar belong before those that open the next one, whatever their voices are called.
	struct FKey
	{
		int Part, Hand, Voice; long long Tick;
		bool operator<(const FKey& B) const { return std::tie(Tick, Part, Hand, Voice) < std::tie(B.Tick, B.Part, B.Hand, B.Voice); }
	};
	std::map<FKey, std::vector<int>> Found;
	for (int i = 0; i < int(Graces.size()); ++i)
	{
		const auto& G = Graces[i];
		Found[{G.Part, G.Hand, G.Voice, std::llround(G.Beat * 960)}].push_back(i);
	}
	std::vector<FGraceGroup> Out;
	for (auto& [Key, List] : Found)
	{
		std::stable_sort(List.begin(), List.end(), [&](int A, int B)
		{
			return Graces[A].Bar != Graces[B].Bar ? Graces[A].Bar < Graces[B].Bar : Graces[A].Order > Graces[B].Order;
		});
		FGraceGroup G{Key.Part, Key.Voice, Key.Hand, Graces[List[0]].Beat, {}};
		for (size_t k = 0; k < List.size(); ++k)
		{
			if (!k || Graces[List[k]].Order != Graces[List[k-1]].Order || Graces[List[k]].Bar != Graces[List[k-1]].Bar) G.Places.push_back({});
			G.Places.back().push_back(List[k]);
		}
		Out.push_back(std::move(G));
	}
	return Out;
}

FGraceTiming FitGraces(const FGraceRoom& Room, int Many)
{
	const double Before = std::max(1e-3, Room.Before), After = std::max(1e-3, Room.After);
	FGraceTiming T;
	Many = std::max(1, Many);
	if (Room.Lean > 0)
	{
		T.Main = std::min(Room.Lean, After * .75);
		T.Each = T.Main / Many;
		return T;
	}
	if (Room.Previous >= 0 || Room.Following >= 0)
	{
		// The file says whose time they take. Both notes keep at least a tenth of it.
		const double Early = std::min(std::max(0., Room.Previous), Before * .9), Late = std::min(std::max(0., Room.Following), After * .9);
		if (Early + Late > 1e-4) { T.First = -Early; T.Main = Late; T.Each = (Early + Late) / Many; return T; }
	}
	double Late = Room.Late;
	T.Each = Room.Usual;
	if (Late > .5) T.Each = std::min(T.Each, After * .4 / Many);
	// They must not run into the note before. What has no room ahead of the beat falls on it.
	if (T.Each * Many * (1 - Late) > Before * .6)
	{
		// Where even both shares are too little, both notes give up more.
		const double Share = (Before * .6 + After * .4) / Many < .024 ? 1.4 : 1.;
		T.Each = std::min(T.Each, Share * (Before * .6 + After * .4) / Many);
		Late = std::max(Late, 1 - Share * Before * .6 / (T.Each * Many));
	}
	T.First = -(1 - Late) * T.Each * Many;
	T.Main = Late * T.Each * Many;
	return T;
}

void HoldBack(FGraceTiming& T, double Least, double After, int Many)
{
	if (T.First >= Least) return;
	constexpr double Close = .02;
	T.Main = std::max(T.Main, std::min(Least + Many * Close, After * .6));
	T.First = std::min(Least, T.Main - Many * Close);
	T.Each = (T.Main - T.First) / Many;
}

double LongAppoggiatura(const FNote& Small, const FNote& Main)
{
	// Only where the source shows a small note without a stroke through it, a step away, with room for its printed value.
	if (Small.Slash != 0 || Small.GraceValue <= 0 || Small.Pitch == Main.Pitch || std::abs(Small.Pitch - Main.Pitch) > 2) return 0;
	if (Main.Marks & (Trill | Mordent | InvertedMordent | Turn | Staccato | Staccatissimo | Arpeggio)) return 0;
	return Small.GraceValue <= Main.Length * .5 + 1e-3 ? double(Small.GraceValue) : 0;
}

void NumberGraces(std::vector<FNote>& Notes)
{
	std::map<std::tuple<int, int, int, int, long long>, std::vector<int>> Groups;
	for (int i = 0; i < int(Notes.size()); ++i)
		if (Notes[i].Marks & Grace) Groups[{Notes[i].Part, Notes[i].Staff, Notes[i].Voice, Notes[i].Bar, std::llround(Notes[i].Beat * 960)}].push_back(i);
	for (auto& [Key, List] : Groups)
	{
		std::vector<int> Numbers;
		for (int i : List) Numbers.push_back(Notes[i].GraceOrder);
		std::sort(Numbers.begin(), Numbers.end());
		Numbers.erase(std::unique(Numbers.begin(), Numbers.end()), Numbers.end());
		for (int i : List) Notes[i].GraceOrder = int(Numbers.end() - std::lower_bound(Numbers.begin(), Numbers.end(), Notes[i].GraceOrder));
	}
}

std::vector<FSign> Squeeze(const FNote& Note, double On, double Room, int Above, int Below)
{
	std::vector<int> Pitches;
	const bool bBelow = (Note.Marks & InvertedTurn) != 0;
	if (Note.Marks & Trill) Pitches = {Note.Pitch, Above, Note.Pitch};
	else if (Note.Marks & (Mordent | InvertedMordent)) Pitches = {Note.Pitch, Note.Marks & Mordent ? Below : Above, Note.Pitch};
	else if (Note.Marks & Turn)
	{
		Pitches = {bBelow ? Below : Above, Note.Pitch, bBelow ? Above : Below, Note.Pitch};
		if (Note.Marks & DelayedTurn) Pitches.insert(Pitches.begin(), Note.Pitch);
	}
	const int Count = int(Pitches.size());
	std::vector<FSign> Out;
	if (!Count || Room < Count * FastestStroke) return Out;
	const double Step = std::min(.068, Room / (Count + .4));
	// The long stroke is the last one, or the first if the turn stands behind its note.
	const double Spare = Room - Step * Count;
	double T = On;
	for (int k = 0; k < Count; ++k)
	{
		const double Length = Step + (k == (Note.Marks & Turn && Note.Marks & DelayedTurn ? 0 : Count - 1) ? Spare : 0);
		Out.push_back({T, T + Length, Pitches[k], k, Count});
		T += Length;
	}
	return Out;
}

int TremoloCount(int Strokes, double Beats, double SecondsPerBeat)
{
	double Step = 1. / (1 << std::clamp(Strokes, 1, 6));
	const double Least = Strokes <= 2 ? FastestStroke : .045;
	while (Step * SecondsPerBeat < Least) Step *= 2;
	return std::max(1, int(std::lround(Beats / Step)));
}

std::vector<FStroke> Separate(std::vector<FStroke> Strokes, const std::function<double(const FStroke&, double)>& Air, bool bPlayed, std::vector<std::pair<int, int>>* Same)
{
	const auto Sooner = [](const FStroke& A, const FStroke& B) { return A.On < B.On; };
	std::stable_sort(Strokes.begin(), Strokes.end(), Sooner);
	std::map<int, std::vector<size_t>> Keys;
	for (size_t i = 0; i < Strokes.size(); ++i) Keys[Strokes[i].Channel * 128 + Strokes[i].Pitch].push_back(i);
	std::vector<bool> Skip(Strokes.size(), false);
	for (auto& [Key, List] : Keys)
	{
		std::vector<size_t> Kept;
		for (const size_t i : List)
		{
			FStroke& Now = Strokes[i];
			// Written at one moment for two voices, it is one key going down. A file that was played has no moments, so there its clock decides.
			bool bTwin = false;
			for (size_t k = Kept.size(); k-- > 0 && !bTwin && Strokes[Kept[k]].On > Now.On - .25;)
			{
				FStroke& Other = Strokes[Kept[k]];
				bTwin = bPlayed ? std::abs(Now.Slot - Other.Slot) < .004 : Now.Beat >= 0 && Other.Beat >= 0 && std::abs(Now.Beat - Other.Beat) < 1e-3 && Now.Note != Other.Note;
				if (!bTwin) continue;
				Other.Off = std::max(Other.Off, Now.Off); Other.Level = std::max(Other.Level, Now.Level);
				if (Same) Same->push_back({Now.Note, Other.Note});
			}
			if (bTwin) { Skip[i] = true; continue; }
			Kept.push_back(i);
		}
		for (size_t k = 1; k < Kept.size(); ++k)
		{
			FStroke& Last = Strokes[Kept[k-1]];
			FStroke& Now = Strokes[Kept[k]];
			// Expression may have moved two strokes together. They keep most of their written distance, up to what a key needs to return.
			const double Apart = Now.Slot - Last.Slot, Written = Apart > 1e-4 ? std::min(FastestStroke, Apart * .8) : FastestStroke * .8;
			const double Least = bPlayed ? Written : std::max(.008, Written);
			if (Now.On < Last.On + Least) { Now.On = Last.On + Least; Now.Off = std::max(Now.Off, Now.On + Least * .6); }
			const double Gap = Now.On - Last.On;
			Last.Off = std::min(Last.Off, Now.On - std::min(Air(Now, Gap), Gap * .6));
			Last.Off = std::max(Last.Off, Last.On + std::min(.015, Gap * .55));
		}
	}
	std::vector<FStroke> Out;
	Out.reserve(Strokes.size());
	for (size_t i = 0; i < Strokes.size(); ++i) if (!Skip[i]) Out.push_back(Strokes[i]);
	std::stable_sort(Out.begin(), Out.end(), Sooner);
	return Out;
}
}
