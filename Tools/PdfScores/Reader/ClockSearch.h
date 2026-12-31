#pragma once

// Rhythm as independent voices that must each add up. Standard C++ only, shared by the experiments and the app.
//
// The printed events of a bar are taken left to right. An event starts together with the one before it, or later
// at a moment when some voice has run out, and then occupies its own written time. Holes, late entries, broken
// tuplets and overfull bars are possible and priced. The cheapest explanation wins.

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <unordered_map>
#include <vector>

namespace ClockSearch
{
constexpr int64_t Quarter = 1441440;              // divides 128ths and tuplets of 3, 5, 6, 7, 9, 10, 11 and 13
constexpr int OnsetBins = 768;                    // 1/48 of a quarter each
constexpr int MaxVoices = 10;

struct FOption { int64_t Ticks; int32_t Ratio; double Value, Tuplet; };   // Ratio 0 is a plain value, from 100 on one worked out for a whole beam

struct FEvent
{
	double X = 0.;
	int32_t Staff = 0, Stem = 0, Slot = 1, Group = -1;
	double Skip = -1.;                             // price of ignoring a doubtful rest, negative for notes
	std::vector<FOption> Options;
	const float* Onset = nullptr;                  // probability per bin, or none
	int64_t Likely[3] = {-1, -1, -1};
	// Result
	int64_t On = 0;
	int32_t Choice = -1;
};

struct FCosts
{
	double Onset = .30, Space = .35, Gap = 2.6, Enter = 2.2, Dangle = 1.5, Over = 7., Cross = 2.4, Stem = .55,
		Voice = .35, Grid = 2.2, Same = 1.6, Apart = 2.2, Jump = 2.8, Tail = 1.2, Covered = .45, Unlike = 3.,
		Inside = .25, Prune = 14., Broken = 6., Split = 3.;
};

struct FThread
{
	int64_t End = 0;
	int32_t Staff = 0, Stem = 0, Slot = 0, Ratio = 0, Group = -1;
	bool operator==(const FThread& O) const
	{
		return End == O.End && Staff == O.Staff && Stem == O.Stem && Slot == O.Slot && Ratio == O.Ratio && Group == O.Group;
	}
	bool operator<(const FThread& O) const
	{
		if (Staff != O.Staff) return Staff < O.Staff;
		if (End != O.End) return End < O.End;
		if (Stem != O.Stem) return Stem < O.Stem;
		if (Slot != O.Slot) return Slot < O.Slot;
		if (Ratio != O.Ratio) return Ratio < O.Ratio;
		return Group < O.Group;
	}
};

struct FState
{
	int64_t Time = 0;
	double X = 0.;
	int32_t Count = 0;
	FThread Voices[MaxVoices];
	bool operator==(const FState& O) const
	{
		return Time == O.Time && X == O.X && Count == O.Count && std::equal(Voices, Voices + Count, O.Voices);
	}
};

struct FHash
{
	size_t operator()(const FState& S) const
	{
		uint64_t H = 1469598103934665603ull;
		const auto Mix = [&H](uint64_t V) { H = (H ^ V) * 1099511628211ull; H ^= H >> 29; };
		Mix(uint64_t(S.Time)); Mix(uint64_t(int64_t(S.X * 16.)));
		for (int32_t I = 0; I < S.Count; ++I)
		{
			const FThread& T = S.Voices[I];
			Mix(uint64_t(T.End)); Mix(uint64_t(T.Staff * 64 + T.Stem * 8 + T.Slot)); Mix(uint64_t(T.Ratio * 4096 + T.Group));
		}
		return size_t(H);
	}
};

struct FNode { FState State; double Cost = 0.; int32_t Back = -1; int64_t On = -1; int32_t Choice = -1; };

static_assert(Quarter % 32 == 0, "The grid must divide a quarter exactly");
inline bool Fits(int64_t T) { return T % (Quarter / 32) == 0; }

/** Places the events of one bar, sorted by X. Returns the price of the explanation, 1e6 when there is none. */
inline double Decode(std::vector<FEvent>& Events, int64_t Length, double Space, const FCosts& C, size_t Beam)
{
	if (Events.empty()) return 0.;
	const double Width = std::max(Events.back().X - Events.front().X, Space);
	int32_t Places = 1;
	for (size_t I = 1; I < Events.size(); ++I)
		Places += std::nearbyint(Events[I].X / Space) != std::nearbyint(Events[I - 1].X / Space);
	const double PerPixel = double(Length) / (Width + Width / Places);

	std::vector<std::vector<FNode>> Layers(Events.size() + 1);
	Layers[0].emplace_back();
	Layers[0][0].State.X = Events[0].X;
	std::unordered_map<FState, int32_t, FHash> Index;
	std::vector<std::pair<int64_t, double>> Moves;
	std::vector<std::pair<int32_t, double>> Entries;

	for (size_t N = 0; N < Events.size(); ++N)
	{
		const FEvent& E = Events[N];
		std::vector<FNode>& Next = Layers[N + 1];
		Index.clear();
		double Floor = 1e18;
		const auto Offer = [&](const FState& S, double Cost, int32_t Back, int64_t On, int32_t Choice)
		{
			if (Cost > Floor + C.Prune && Next.size() > 8) return;      // could never survive the cut below
			Floor = std::min(Floor, Cost);
			const auto Found = Index.find(S);
			if (Found == Index.end())
			{
				Index.emplace(S, int32_t(Next.size()));
				Next.push_back({S, Cost, Back, On, Choice});
			}
			else if (Cost < Next[Found->second].Cost) Next[Found->second] = {S, Cost, Back, On, Choice};
		};
		const auto Seen = [&](int64_t T)
		{
			if (!E.Onset) return 1.;
			const double At = double(T) * 48. / double(Quarter);
			const int64_t K = int64_t(std::nearbyint(At));
			const double P = K < OnsetBins && std::fabs(double(K) - At) < .51 ? E.Onset[K] : 0.;
			return -std::log(std::max(P, .01));
		};
		for (int32_t B = 0; B < int32_t(Layers[N].size()); ++B)
		{
			const FNode Node = Layers[N][B];
			const FState& S = Node.State;
			const double Dx = (E.X - S.X) / Space;
			Moves.clear();
			if (N == 0)
			{
				Moves.push_back({0, 0.});
				for (int64_t U : E.Likely) if (U > 0 && U < Length) Moves.push_back({U, C.Jump + C.Enter});
			}
			else
			{
				if (Dx < 2.4) { const double D = std::max(0., Dx - .35); Moves.push_back({S.Time, C.Same * D * D * 2.}); }
				if (Dx > .3)
				{
					const double Apart = C.Apart * std::max(0., 1.25 - Dx) * 2.;
					int64_t First = INT64_MAX;
					for (int32_t I = 0; I < S.Count; ++I) if (S.Voices[I].End > S.Time) First = std::min(First, S.Voices[I].End);
					const size_t From = Moves.size();
					const auto Known = [&](int64_t U)
					{
						for (size_t K = From; K < Moves.size(); ++K) if (Moves[K].first == U) return true;
						return false;
					};
					for (int32_t I = 0; I < S.Count; ++I)
					{
						const int64_t U = S.Voices[I].End;
						if (U > S.Time && U < Length && !Known(U)) Moves.push_back({U, Apart + (U != First ? C.Gap * .5 : 0.)});
					}
					for (int64_t U : E.Likely) if (U > S.Time && U < Length && !Known(U)) Moves.push_back({U, Apart + C.Jump});
				}
			}
			if (Moves.empty())
			{
				// Nothing explains when this comes. Its place on the paper is better than losing the note.
				const int64_t Step = Quarter / 4;
				const int64_t U = std::min(S.Time + Step * std::max<int64_t>(1, int64_t(std::nearbyint(Dx * Space * PerPixel / double(Step)))), Length - Step);
				Moves.push_back({std::max(U, S.Time), 2. * C.Jump});
			}
			for (const auto& Move : Moves)
			{
				const int64_t U = Move.first;
				double Base = Node.Cost + Move.second + C.Onset * Seen(U);
				if (U > S.Time && N)
				{
					const double Want = std::max(.02, Dx * Space * PerPixel / double(Quarter));
					Base += C.Space * std::min(2.5, std::fabs(std::log2(double(U - S.Time) / double(Quarter) / Want)));
				}
				const bool Plain = Fits(U);
				Entries.clear();
				bool Shares = false, Held = false;
				for (int32_t I = 0; I < S.Count; ++I)
				{
					const FThread& T = S.Voices[I];
					Shares |= T.Staff == E.Staff;
					if (T.End > U) continue;
					const bool Together = T.Group >= 0 && T.Group == E.Group;
					double P = T.Staff != E.Staff && !Together ? C.Cross : 0.;
					if (T.End < U)
					{
						bool Shared = false;
						for (int32_t K = 0; K < S.Count; ++K)
							Shared |= K != I && S.Voices[K].Staff == T.Staff && S.Voices[K].End >= U;
						P += C.Gap * (Shared ? C.Covered : 1.) + (Fits(T.End) ? 0. : C.Grid);
					}
					if (E.Stem && T.Stem && E.Stem != T.Stem && !Together) P += C.Stem;
					if (E.Slot != T.Slot && !Together) P += C.Voice;
					Entries.push_back({I, P});
				}
				if (E.Group >= 0)
				{
					// A beam stays in one voice.
					int32_t Own = -1;
					for (int32_t I = 0; I < S.Count; ++I) if (S.Voices[I].Group == E.Group) Own = I;
					if (Own >= 0) for (auto& Entry : Entries) if (Entry.first != Own) Entry.second += C.Split;
					Held = Own >= 0;
				}
				if (S.Count < MaxVoices) Entries.push_back({-1, (U == 0 ? (Shares ? .25 : 0.) : C.Enter) + (Held ? C.Split : 0.)});
				if (Entries.empty())
				{
					// More strands than voices. Cut the one that ends first instead of losing the note.
					int32_t First = 0;
					for (int32_t I = 1; I < S.Count; ++I) if (S.Voices[I].End < S.Voices[First].End) First = I;
					Entries.push_back({First, C.Enter + C.Over});
				}
				if (Entries.size() > 3)
				{
					std::stable_sort(Entries.begin(), Entries.end(), [](const auto& A, const auto& D) { return A.second < D.second; });
					Entries.resize(3);
				}
				for (const auto& Entry : Entries)
				{
					const FThread* Last = Entry.first >= 0 ? &S.Voices[Entry.first] : nullptr;
					const bool Bound = Last && E.Group >= 0 && Last->Group == E.Group;
					for (int32_t O = 0; O < int32_t(E.Options.size()); ++O)
					{
						const FOption& Option = E.Options[O];
						// One beam has one ratio and pays for it once.
						const double Tuplet = !Bound ? Option.Tuplet : Last->Ratio == Option.Ratio ? Option.Tuplet * C.Inside :
							Option.Tuplet + C.Unlike + (Last->Ratio >= 100 || Option.Ratio >= 100 ? C.Broken : 0.);
						double Cost = Base + Entry.second + Option.Value + Tuplet;
						if (!Option.Ratio && !Plain) Cost += C.Grid;
						const int64_t End = U + Option.Ticks;
						if (End > Length) Cost += C.Over * (1. + double(End - Length) / double(Length));
						FState To;
						To.Time = U;
						To.X = U != S.Time || N == 0 ? E.X : S.X;
						for (int32_t I = 0; I < S.Count; ++I) if (I != Entry.first) To.Voices[To.Count++] = S.Voices[I];
						To.Voices[To.Count++] = {End, E.Staff, E.Stem, E.Slot, Option.Ratio, E.Group};
						std::sort(To.Voices, To.Voices + To.Count);
						Offer(To, Cost, B, U, O);
					}
				}
			}
			if (E.Skip >= 0.) Offer(S, Node.Cost + E.Skip, B, -1, -1);
		}
		std::sort(Next.begin(), Next.end(), [](const FNode& A, const FNode& D) { return A.Cost < D.Cost; });
		if (Next.size() > Beam) Next.resize(Beam);
		while (Next.size() > 8 && Next.back().Cost > Next.front().Cost + C.Prune) Next.pop_back();
		if (Next.empty()) return 1e6;
	}

	double Best = 1e18;
	int32_t At = -1;
	const std::vector<FNode>& End = Layers.back();
	for (int32_t B = 0; B < int32_t(End.size()); ++B)
	{
		const FState& S = End[B].State;
		double Cost = End[B].Cost;
		int64_t Reach = 0;
		for (int32_t I = 0; I < S.Count; ++I)
		{
			const FThread& T = S.Voices[I];
			Reach = std::max(Reach, T.End);
			if (T.End >= Length) continue;
			bool Full = false;
			for (int32_t K = 0; K < S.Count; ++K) Full |= S.Voices[K].Staff == T.Staff && S.Voices[K].End == Length;
			Cost += C.Dangle * (Full ? C.Covered : 1.) + (Fits(T.End) ? 0. : C.Grid);
		}
		if (S.Count && Reach < Length) Cost += C.Tail + C.Gap;
		if (Cost < Best) { Best = Cost; At = B; }
	}
	for (size_t N = Events.size(); N > 0; --N)
	{
		const FNode& Node = Layers[N][At];
		Events[N - 1].On = Node.On;
		Events[N - 1].Choice = Node.Choice;
		At = Node.Back;
	}
	return Best;
}
}
