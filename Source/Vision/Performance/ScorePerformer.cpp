#include "Performance/ScorePerformer.h"

#include <algorithm>
#include <cmath>
#include <functional>
#include <map>
#include <set>

// The approach follows what NotePerformer documents about itself. Phrases are
// read before they are played. Dynamics, articulation, balance and small timing
// shifts come from context, and the written rhythm stays intact. Several of the
// context rules are in the spirit of the KTH performance rules: phrase arches,
// melodic charge, duration contrast.
//
// Expression is worked out in dynamic levels (p to mp is one level) and becomes
// velocity at the end. Timing is worked out in seconds against the tempo map.

namespace Performer
{
namespace
{
constexpr double Eps = 1e-3;

struct FRandom
{
	uint32_t S;
	float Uni() { S ^= S << 13; S ^= S >> 17; S ^= S << 5; return (S >> 8) / 16777216.f; }
	float Bi() { return Uni() * 2 - 1; }
};

template <class T> T Clamp(T X, T Lo, T Hi) { return X < Lo ? Lo : X > Hi ? Hi : X; }
float Velocity(float Level) { return 22.f + 13.4f * Level; }

// ---------------------------------------------------------------------------
// Beats to seconds, including written tempo changes and fermatas.
// ---------------------------------------------------------------------------
class FClock
{
	static constexpr int Steps = 48;     // per beat, so triplets and 64ths land on the grid
	std::vector<double> At;
public:
	FClock(const FScore& Score, double End)
	{
		const int N = int(std::ceil((End + 8) * Steps)) + 1;
		std::vector<double> Slow(N, 1.0);
		for (const FTempoRamp& R : Score.Ramps)
			for (int i = std::max(0, int(R.Start * Steps)); i < N && i < R.End * Steps; ++i)
				Slow[i] *= 1 + (1 / R.Ratio - 1) * (i - R.Start * Steps) / std::max(1.0, (R.End - R.Start) * Steps);
		std::map<int, double> Holds;     // one hold per moment, however many voices carry the sign
		for (const FNote& Note : Score.Notes)
			if (Note.Marks & Fermata)
			{
				double& Length = Holds[int(std::lround((Note.Beat + Note.Length) * Steps))];
				Length = Length > 0 ? std::min(Length, Note.Length) : Note.Length;
			}
		for (const auto& Hold : Holds)
			for (int i = std::max(0, Hold.first - int(Hold.second * Steps)); i < Hold.first && i < N; ++i) Slow[i] *= 1.75;
		std::vector<FTempo> Tempos = Score.Tempos;
		std::stable_sort(Tempos.begin(), Tempos.end(), [](const FTempo& A, const FTempo& B) { return A.Beat < B.Beat; });
		At.resize(N);
		double T = 0, BPM = 120; size_t Next = 0;
		for (int i = 0; i < N; ++i)
		{
			while (Next < Tempos.size() && Tempos[Next].Beat * Steps <= i + .5) BPM = Clamp(double(Tempos[Next++].BPM), 20.0, 400.0);
			At[i] = T;
			T += 60 / BPM * Slow[i] / Steps;
		}
		// Preserve the opening grace notes after applying the real tempo map.
		double Lead = 0;
		for (const auto& Note : Score.Notes)
			if (Note.Marks & Grace) Lead = std::max(Lead, .072 * std::max(1, Note.GraceOrder) - (*this)(Note.Beat));
		if (Lead > 0) for (auto& Time : At) Time += Lead;
	}
	double operator()(double Beat) const
	{
		const double X = Clamp(Beat * Steps, 0.0, double(At.size() - 2));
		const int i = int(X);
		return At[i] + (At[i + 1] - At[i]) * (X - i);
	}
	void Export(std::vector<FBeatPoint>& Points) const
	{
		Points.clear();
		for (size_t i = 0; i < At.size(); ++i)
			if (i == 0 || i + 1 == At.size() || std::abs((At[i+1]-At[i]) - (At[i]-At[i-1])) > 1e-10)
				Points.push_back({At[i], double(i)/Steps});
	}
	double Length(double Beat, double Beats) const { return (*this)(Beat + Beats) - (*this)(Beat); }
};

// ---------------------------------------------------------------------------
// Written dynamics as a level at any beat.
// ---------------------------------------------------------------------------
class FDynamics
{
	struct FPoint { double Beat; float Level; };
	std::map<int, std::vector<FPoint>> Lines;       // part * 2 + hand
	std::vector<FHairpin> Pins;

	static float Plain(const std::vector<FPoint>& Line, double Beat)
	{
		float L = 4;
		for (const FPoint& P : Line) { if (P.Beat > Beat + Eps) break; L = P.Level; }
		return L;
	}
public:
	explicit FDynamics(const FScore& Score) : Pins(Score.Hairpins)
	{
		std::vector<FDynamic> Marks = Score.Dynamics;
		std::stable_sort(Marks.begin(), Marks.end(), [](const FDynamic& A, const FDynamic& B) { return A.Beat < B.Beat; });
		for (size_t i = 0; i < Marks.size();)
		{
			// Two different marks at one moment are for different hands. Otherwise a
			// mark applies to the whole keyboard, wherever it was engraved.
			size_t End = i + 1;
			while (End < Marks.size() && Marks[End].Beat < Marks[i].Beat + .26) ++End;
			for (size_t k = i; k < End; ++k)
			{
				const FDynamic* Rival = nullptr;
				for (size_t j = i; j < End; ++j)
					if (j != k && Marks[j].Part == Marks[k].Part && Marks[j].Level != Marks[k].Level) Rival = &Marks[j];
				const FDynamic& M = Marks[k];
				const auto Hand = [](const FDynamic& D) { return D.Staff > 0 ? 1 : D.bAbove ? 0 : -1; };
				bool bUpper = true, bLower = true;
				if (Rival)
				{
					int Mine = Hand(M), Theirs = Hand(*Rival);
					if (Mine < 0) Mine = Theirs == 1 ? 0 : 1;
					if (Theirs < 0) Theirs = Mine == 1 ? 0 : 1;
					if (Mine != Theirs) { bUpper = Mine == 0; bLower = Mine == 1; }
				}
				if (bUpper) Lines[M.Part * 2].push_back({M.Beat, M.Level});
				if (bLower) Lines[M.Part * 2 + 1].push_back({M.Beat, M.Level});
			}
			i = End;
		}
		// A hairpin with nothing written at its end moves one level and stays there.
		std::stable_sort(Pins.begin(), Pins.end(), [](const FHairpin& A, const FHairpin& B) { return A.Start < B.Start; });
		for (const FHairpin& Pin : Pins)
			for (int Hand = 0; Hand < 2; ++Hand)
			{
				auto& Line = Lines[Pin.Part * 2 + Hand];
				const bool bTarget = std::any_of(Line.begin(), Line.end(), [&](const FPoint& P) { return P.Beat > Pin.Start + .3 && P.Beat < Pin.End + 1.05; });
				if (bTarget) continue;
				const float L = Clamp(Plain(Line, Pin.Start) + (Pin.bGrow ? 1.f : -1.f), 0.f, 7.f);
				Line.push_back({Pin.End, L});
				std::stable_sort(Line.begin(), Line.end(), [](const FPoint& A, const FPoint& B) { return A.Beat < B.Beat; });
			}
	}
	float At(int Part, int Staff, double Beat) const
	{
		const auto Found = Lines.find(Part * 2 + (Staff > 0));
		if (Found == Lines.end()) return 4;
		const auto& Line = Found->second;
		float L = Plain(Line, Beat);
		for (const FHairpin& Pin : Pins)
		{
			if (Pin.Part != Part || Beat <= Pin.Start || Beat >= Pin.End) continue;
			const float From = Plain(Line, Pin.Start);
			float To = From + (Pin.bGrow ? 1.f : -1.f);
			for (const FPoint& P : Line) if (P.Beat > Pin.Start + .3 && P.Beat < Pin.End + 1.05) { To = P.Level; break; }
			// A misread sign must not turn a crescendo into a drop.
			if ((To - From) * (Pin.bGrow ? 1 : -1) < 0) To = From + (Pin.bGrow ? .7f : -.7f);
			const float X = float((Beat - Pin.Start) / std::max(Eps, Pin.End - Pin.Start));
			L = From + (To - From) * X * (.65f + .35f * X);
		}
		return L;
	}
};

struct FPhrase { double Start, End, Peak; };

// Rises to the peak, then relaxes. 0 at both ends, 1 at the top.
double Arch(const FPhrase& P, double Beat)
{
	if (Beat <= P.Start || Beat >= P.End) return 0;
	const double X = Beat < P.Peak ? (P.Peak - Beat) / (P.Peak - P.Start) : (Beat - P.Peak) / (P.End - P.Peak);
	return 1 - X * X;
}

struct FPlay
{
	const FNote* Note = nullptr;
	float Level = 4;
	double On = 0, Off = 0;
	bool bMelody = false, bBass = false;
	int Channel = 0;
};

int Upper(int Pitch, int Fifths, int Direction)
{
	// Neighbour in the key signature.
	static const int Major[7] = {0, 2, 4, 5, 7, 9, 11};
	const int Tonic = ((Fifths * 7) % 12 + 12) % 12;
	for (int d = 1; d < 4; ++d)
	{
		const int Degree = (((Pitch + d * Direction - Tonic) % 12) + 12) % 12;
		if (std::find(Major, Major + 7, Degree) != Major + 7) return Pitch + d * Direction;
	}
	return Pitch + 2 * Direction;
}
}

float LevelAt(const FScore& Score, int Part, int Staff, double Beat) { return FDynamics(Score).At(Part, Staff, Beat); }
int ChannelFor(int Part) { static const int Map[] = {1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14, 15}; return Map[Part % 14]; }
bool IsKeyboard(int Program) { return Program < 8; }

static void OrderEvents(std::vector<FEvent>& Out)
{
	std::stable_sort(Out.begin(), Out.end(), [](const FEvent& A, const FEvent& B)
	{
		if (A.Time != B.Time) return A.Time < B.Time;
		const auto Order = [](const FEvent& E) { const int K = E.Status & 0xf0; return K == 0xC0 ? 0 : K == 0x80 ? 1 : K == 0xB0 ? 2 : 3; };
		return Order(A) < Order(B);
	});
}

/** Trills, mordents, turns and repeated notes in even written values. Every stroke keeps the Id of its note. */
static std::vector<FNote> Measured(const std::vector<FNote>& Notes, const std::vector<FBar>& Bars, const std::function<double(double)>& Time)
{
	std::vector<FNote> Out;
	Out.reserve(Notes.size());
	for (const FNote& N : Notes)
	{
		if ((N.Marks & Grace) || N.Length <= 0 || !(N.Tremolo > 0 || (N.Marks & (Trill | Mordent | InvertedMordent | Turn)))) { Out.push_back(N); continue; }
		auto Bar = std::upper_bound(Bars.begin(), Bars.end(), N.Beat + 1e-6, [](double X, const FBar& B) { return X < B.Beat; });
		const int Fifths = Bar == Bars.begin() ? 0 : (Bar - 1)->Fifths;
		const int Above = Upper(N.Pitch, Fifths, 1), Below = Upper(N.Pitch, Fifths, -1);
		const double Second = std::max(1e-3, Time(N.Beat + N.Length) - Time(N.Beat)) / N.Length;       // of one beat
		const auto Put = [&](double From, double To, int Pitch)
		{
			FNote Stroke = N;
			Stroke.Beat = N.Beat + From; Stroke.Length = To - From; Stroke.Pitch = Pitch;
			Stroke.Tremolo = 0; Stroke.Marks &= ~uint32_t(Trill | Mordent | InvertedMordent | Turn);
			if (From > 0) Stroke.Marks &= ~uint32_t(Accent | Marcato | Sforzando | Arpeggio | ArpeggioDown);
			Out.push_back(Stroke);
		};
		if (N.Marks & Trill)
		{
			double Step = .125;                                  // 32nds, or slower where they would blur
			while (Step * Second < .06) Step *= 2;
			int Count = int(N.Length / Step + 1e-6);
			Count -= Count % 2 == 0;                             // it ends on its own note
			if (Count < 3) { Out.push_back(N); continue; }
			for (int k = 0; k < Count; ++k) Put(k * Step, k + 1 < Count ? (k + 1) * Step : N.Length, k % 2 ? Above : N.Pitch);
		}
		else if (N.Marks & (Mordent | InvertedMordent))
		{
			const double Step = std::min(std::max(.125, .06 / Second), N.Length / 4);
			Put(0, Step, N.Pitch); Put(Step, 2 * Step, N.Marks & Mordent ? Below : Above); Put(2 * Step, N.Length, N.Pitch);
		}
		else if (N.Marks & Turn)
		{
			const bool bLate = (N.Marks & DelayedTurn) != 0, bBelow = (N.Marks & InvertedTurn) != 0;
			const double Step = std::min(std::max(.125, .06 / Second), N.Length / (bLate ? 8 : 5)), From = bLate ? N.Length - 4 * Step : 0;
			const int Order[4] = {bBelow ? Below : Above, N.Pitch, bBelow ? Above : Below, N.Pitch};
			if (bLate) Put(0, From, N.Pitch);
			for (int k = 0; k < 4; ++k) Put(From + k * Step, k == 3 ? N.Length : From + (k + 1) * Step, Order[k]);
		}
		else
		{
			double Step = 1. / (1 << std::min(N.Tremolo, 6));
			while (Step * Second < .045) Step *= 2;
			const int Count = std::max(1, int(std::lround(N.Length / Step)));
			for (int k = 0; k < Count; ++k) Put(k * N.Length / Count, (k + 1) * N.Length / Count, N.Pitch);
		}
	}
	return Out;
}

std::vector<FEvent> Straight(const FScore& Score, std::vector<FBeatPoint>& Clock)
{
	// Integrate the tempo map exactly, including changes between beat subdivisions.
	Clock = {{0, 0}};
	double SecondsPerBeat = .5;
	auto Tempos = Score.Tempos;
	std::stable_sort(Tempos.begin(), Tempos.end(), [](const FTempo& A, const FTempo& B) { return A.Beat < B.Beat; });
	for (const auto& Marking : Tempos)
	{
		const auto Last = Clock.back();
		if (Marking.Beat > Last.Beat) Clock.push_back({Last.Time + (Marking.Beat - Last.Beat) * SecondsPerBeat, Marking.Beat});
		if (Marking.BPM > 0) SecondsPerBeat = 60. / Marking.BPM;
	}
	Clock.push_back({Clock.back().Time + SecondsPerBeat, Clock.back().Beat + 1});
	const auto Time = [&Clock](double Beat)
	{
		auto B = std::upper_bound(Clock.begin() + 1, Clock.end() - 1, Beat, [](double X, const FBeatPoint& P) { return X < P.Beat; });
		const auto& A = *(B - 1);
		return A.Time + (Beat - A.Beat) * (B->Time - A.Time) / (B->Beat - A.Beat);
	};
	// Untimed grace notes take a fixed fraction of a beat, including at the very start.
	double Lead = 0;
	for (const auto& N : Score.Notes)
		if (N.Marks & Grace) Lead = std::max(Lead, -Time(N.Beat - .125 * std::max(N.GraceOrder, 1)));
	for (auto& P : Clock) P.Time += Lead;

	std::vector<FEvent> Out;
	const auto Send = [&](double T, int Status, int A, int B, int Id = -1)
	{
		Out.push_back({std::max(0., T), uint8_t(Status), uint8_t(Clamp(A, 0, 127)), uint8_t(Clamp(B, 0, 127)), Id});
	};
	const FDynamics Dynamics(Score);
	std::set<int> Parts;
	std::vector<FNote> Notes = Score.Notes;
	for (int i = 0; i < int(Notes.size()); ++i)
	{
		FNote& N = Notes[i];
		N.Id = i;
		if (Parts.insert(N.Part).second) Send(0, 0xC0 | ChannelFor(N.Part), N.Part < int(Score.Programs.size()) ? Score.Programs[N.Part] : 0, 0);
		if (N.Marks & Grace)
		{
			N.Beat -= .125 * std::max(1, N.GraceOrder);
			N.Length = .125;
		}
	}
	for (const auto& M : Score.Techniques)
	{
		const int Ch = ChannelFor(M.Part);
		if (M.Control < 0) Send(Time(M.Beat), 0xC0 | Ch, M.Value, 0);
		else Send(Time(M.Beat), 0xB0 | Ch, M.Control, M.Value);
	}
	for (const auto& P : Score.Pedals) Send(Time(P.Beat), 0xB0 | ChannelFor(P.Part), 64, P.bDown ? 127 : 0);

	Notes = Measured(Notes, Score.Bars, Time);
	std::stable_sort(Notes.begin(), Notes.end(), [](const FNote& A, const FNote& B) { return A.Beat < B.Beat; });
	std::map<int, size_t> LastOff;
	for (const auto& N : Notes)
	{
		if (N.Pitch < 0 || N.Pitch > 127 || N.Length <= 0) continue;
		const int Ch = ChannelFor(N.Part), Key = Ch * 128 + N.Pitch;
		const double On = std::max(0., Time(N.Beat)), Off = Time(N.Beat + N.Length);
		if (Off <= On) continue;
		auto Previous = LastOff.find(Key);
		if (Previous != LastOff.end())
		{
			auto& Up = Out[Previous->second];
			if (std::abs(Out[Previous->second - 1].Time - On) < 1e-8)
			{
				Up.Time = std::max(Up.Time, Off);
				continue;
			}
			Up.Time = std::min(Up.Time, On);
		}
		Send(On, 0x90 | Ch, N.Pitch, int(std::lround(Velocity(Dynamics.At(N.Part, N.Staff, N.Beat)))), N.Id);
		LastOff[Key] = Out.size();
		Send(Off, 0x80 | Ch, N.Pitch, 0, N.Id);
	}
	OrderEvents(Out);
	std::set<int> Down;
	for (const auto& Ev : Out)
		if ((Ev.Status & 0xf0) == 0xb0 && Ev.Data1 == 64)
		{
			if (Ev.Data2 >= 64) Down.insert(Ev.Status);
			else Down.erase(Ev.Status);
		}
	for (int Channel : Down) Send(Out.back().Time, Channel, 64, 0);
	return Out;
}

std::vector<FEvent> Perform(const FScore& Score, const FOptions& Options, std::vector<FBeatPoint>* ClockPoints, FPerformanceCounts* Counts)
{
	if (Counts) *Counts = {int(Score.Notes.size()), 0, 0, 0};
	if (ClockPoints) ClockPoints->clear();
	std::vector<FEvent> Out;
	if (Score.Notes.empty()) return Out;
	const float Human = Clamp(Options.Humanize, 0.f, 1.f), Expr = Clamp(Options.Expression, 0.f, 2.f);
	FRandom Random{Options.Seed * 2654435761u | 1u};
	for (int i = 0; i < 4; ++i) Random.Uni();

	std::vector<FNote> Notes = Score.Notes;
	for (size_t i = 0; i < Notes.size(); ++i) Notes[i].Id = int(i);
	std::stable_sort(Notes.begin(), Notes.end(), [](const FNote& A, const FNote& B)
	{
		if (A.Beat != B.Beat) return A.Beat < B.Beat;
		return A.Part != B.Part ? A.Part < B.Part : A.Pitch < B.Pitch;
	});
	// One key cannot be struck twice at once: unisons between voices become one note.
	{
		std::vector<FNote> Kept;
		for (const FNote& Note : Notes)
		{
			FNote* Same = nullptr;
			for (size_t k = Kept.size(); k-- > 0 && Kept[k].Beat > Note.Beat - Eps;)
				if (Kept[k].Part == Note.Part && Kept[k].Pitch == Note.Pitch && Kept[k].GraceOrder == Note.GraceOrder && !((Kept[k].Marks ^ Note.Marks) & Grace)) { Same = &Kept[k]; break; }
			if (!Same) { Kept.push_back(Note); continue; }
			Same->Length = std::max(Same->Length, Note.Length);
			Same->Marks |= Note.Marks;
			if (Same->Slur < 0) Same->Slur = Note.Slur;
		}
		if (Counts) Counts->Unisons = int(Notes.size() - Kept.size());
		Notes.swap(Kept);
	}
	double End = 0;
	int Parts = int(Score.Programs.size());
	for (const FNote& Note : Notes) { End = std::max(End, Note.Beat + Note.Length); Parts = std::max(Parts, Note.Part + 1); }

	const FClock Clock(Score, End);
	if (ClockPoints) Clock.Export(*ClockPoints);
	const FDynamics Dynamics(Score);
	auto BarAt = [&](double Beat)
	{
		FBar Bar;
		if (Score.Bars.empty()) { Bar.Beat = std::floor(Beat / 4 + Eps) * 4; return Bar; }
		auto It = std::upper_bound(Score.Bars.begin(), Score.Bars.end(), Beat + Eps, [](double B, const FBar& X) { return B < X.Beat; });
		return It == Score.Bars.begin() ? Score.Bars.front() : *(It - 1);
	};
	auto ProgramOf = [&](int Part) { return Part < int(Score.Programs.size()) ? Score.Programs[Part] : 0; };

	std::vector<FPlay> Plays(Notes.size());
	for (size_t i = 0; i < Notes.size(); ++i) { Plays[i].Note = &Notes[i]; Plays[i].Channel = ChannelFor(Notes[i].Part); }

	// --- Roles -------------------------------------------------------------
	// The melody is the top sounding note of the upper staff, the bass the lowest
	// of the lower one. A figure moving under a held note is accompaniment.
	for (int Part = 0; Part < Parts; ++Part)
	{
		std::vector<size_t> Mine;
		int LastStaff = 0;
		for (size_t i = 0; i < Notes.size(); ++i) if (Notes[i].Part == Part) { Mine.push_back(i); LastStaff = std::max(LastStaff, Notes[i].Staff); }
		for (size_t a = 0; a < Mine.size(); ++a)
		{
			const FNote& Note = Notes[Mine[a]];
			bool bTop = Note.Staff == 0, bLow = Note.Staff == LastStaff && LastStaff > 0;
			const auto Compare = [&](const FNote& Other)
			{
				if (Other.Staff != Note.Staff || (Other.Marks & Grace)) return;
				const double Over = Other.Beat + Other.Length - Note.Beat;
				if (Over < .05) return;
				if (Other.Pitch > Note.Pitch) bTop = false;
				if (Other.Pitch < Note.Pitch && Other.Beat > Note.Beat - Eps) bLow = false;
			};
			for (size_t b = a; b-- > 0 && Notes[Mine[b]].Beat > Note.Beat - 8;) Compare(Notes[Mine[b]]);
			for (size_t b = a + 1; b < Mine.size() && Notes[Mine[b]].Beat < Note.Beat + Eps; ++b) Compare(Notes[Mine[b]]);
			Plays[Mine[a]].bMelody = bTop;
			Plays[Mine[a]].bBass = bLow;
		}
	}

	// --- Phrases -----------------------------------------------------------
	std::vector<std::vector<FPhrase>> Phrases(Parts);
	std::vector<std::vector<size_t>> Melody(Parts);
	for (size_t i = 0; i < Notes.size(); ++i)
		if (Plays[i].bMelody && !(Notes[i].Marks & Grace)) Melody[Notes[i].Part].push_back(i);
	for (int Part = 0; Part < Parts; ++Part)
	{
		const auto& Line = Melody[Part];
		if (Line.empty()) continue;
		std::vector<double> Lengths;
		for (size_t i : Line) Lengths.push_back(Notes[i].Length);
		std::nth_element(Lengths.begin(), Lengths.begin() + Lengths.size() / 2, Lengths.end());
		const double Median = Lengths[Lengths.size() / 2];
		double Start = Notes[Line[0]].Beat;
		size_t First = 0;
		for (size_t k = 1; k <= Line.size(); ++k)
		{
			const FNote& Last = Notes[Line[k - 1]];
			const double Now = k < Line.size() ? Notes[Line[k]].Beat : Last.Beat + Last.Length;
			bool bBreak = k == Line.size();
			if (!bBreak)
			{
				const double Span = Now - Start, Bar = BarAt(Start).Length;
				const FNote& Next = Notes[Line[k]];
				const bool bRest = Now - (Last.Beat + Last.Length) > .45;
				const bool bSlur = Next.Slur >= 0 && Next.Slur != Last.Slur;
				const bool bLong = Last.Length >= std::max(1.0, Median * 2.5);
				const bool bDownbeat = std::abs(Now - BarAt(Now).Beat) < Eps;
				bBreak = (bRest && Span >= 1.5) || (Span >= Bar - Eps && (bSlur || bLong)) || (Span >= Bar * 4 - Eps && bDownbeat);
			}
			if (!bBreak) continue;
			FPhrase P{Start, Now, 0};
			// Lean toward the highest note, but never peak right at either edge.
			double Best = -1e9;
			for (size_t j = First; j < k; ++j)
			{
				const FNote& N = Notes[Line[j]];
				const double X = (N.Beat - Start) / std::max(Eps, Now - Start);
				const double V = N.Pitch * .12 + std::min(N.Length, 2.0) * .35 - 5 * (X - .58) * (X - .58);
				if (V > Best) { Best = V; P.Peak = N.Beat; }
			}
			P.Peak = Clamp(P.Peak, Start + (Now - Start) * .25, Start + (Now - Start) * .85);
			Phrases[Part].push_back(P);
			Start = Now; First = k;
		}
	}
	const auto PhraseAt = [&](int Part, double Beat) -> const FPhrase*
	{
		const auto& List = Phrases[Part];
		auto It = std::upper_bound(List.begin(), List.end(), Beat + Eps, [](double B, const FPhrase& P) { return B < P.Start; });
		return It == List.begin() ? nullptr : &*(It - 1);
	};
	// The part with the most melody leads, so that everyone breathes together.
	int Leader = 0;
	for (int Part = 1; Part < Parts; ++Part) if (Melody[Part].size() > Melody[Leader].size()) Leader = Part;

	struct FSlur { double Start = 1e18, End = -1; int Low = 127, High = 0; };
	std::map<int, FSlur> Slurs;
	for (const FNote& Note : Notes) if (Note.Slur >= 0)
	{
		FSlur& S = Slurs[Note.Slur];
		S.Start = std::min(S.Start, Note.Beat); S.End = std::max(S.End, Note.Beat);
		S.Low = std::min(S.Low, Note.Pitch); S.High = std::max(S.High, Note.Pitch);
	}

	// --- Level and time of each note ----------------------------------------
	static const float Charge[12] = {0, 6.5f, 2, 4.5f, 4, 2.5f, 6, 1, 5.5f, 3, 3.5f, 5};
	std::map<std::pair<int, long long>, double> Together;    // one shared shift per hand per chord
	std::map<int, float> Wander;
	std::map<int, const FNote*> Previous;                    // melody neighbour, by part
	std::map<std::pair<int, long long>, int> ChordSize;
	const auto Moment = [](double Beat) { return (long long)std::llround(Beat * 480); };
	for (const FNote& Note : Notes) if (!(Note.Marks & Grace)) ++ChordSize[{Note.Part * 4 + Note.Staff, Moment(Note.Beat)}];

	for (size_t i = 0; i < Notes.size(); ++i)
	{
		const FNote& Note = Notes[i];
		FPlay& Play = Plays[i];
		const bool bKeys = IsKeyboard(ProgramOf(Note.Part));
		const FBar Bar = BarAt(Note.Beat);
		const double Seconds = Clock.Length(Note.Beat, Note.Length);
		const int Chord = ChordSize[{Note.Part * 4 + Note.Staff, Moment(Note.Beat)}];
		float Shape = 0, Mark = 0;

		// Metre
		const double In = Note.Beat - Bar.Beat, Unit = 4.0 / Bar.BeatType;
		const double Half = std::abs(std::fmod(Bar.Length / Unit, 3.0)) < Eps ? Unit * 3 : Bar.Length / 2;
		if (In < Eps) Shape += .2f;
		else if (std::abs(std::fmod(In + Eps, Half)) < 2 * Eps) Shape += .09f;
		else if (std::abs(std::fmod(In + Eps, Unit)) > 2 * Eps) Shape -= .1f;

		// Balance. Bigger chords give the inner notes less each.
		if (bKeys)
		{
			if (Play.bMelody) Shape += .34f + .05f * std::min(Chord - 1, 4);
			else if (Play.bBass) Shape += .02f;
			else Shape -= .38f + .07f * std::min(Chord - 1, 4);
		}

		const FPhrase* Phrase = PhraseAt(Note.Part, Note.Beat);
		if (Phrase)
		{
			const double Size = Clamp((Phrase->End - Phrase->Start) / 8, .35, 1.0);
			Shape += float(.75 * Size * (Arch(*Phrase, Note.Beat) - .45));
		}
		if (Play.bMelody)
		{
			const int Tonic = ((Bar.Fifths * 7) % 12 + 12) % 12;
			Shape += .035f * (Charge[((Note.Pitch - Tonic) % 12 + 12) % 12] - 3);
			Shape += .012f * Clamp(Note.Pitch - 67, -18, 18);
			if (const FNote* Before = Previous[Note.Part])
			{
				const int Leap = Note.Pitch - Before->Pitch;
				if (Leap > 4) Shape += std::min(.2f, .02f * (Leap - 4));
				if (Leap == 0) Shape -= .09f;                // repeated notes lead somewhere, never hammer
			}
		}
		const auto Slur = Note.Slur >= 0 ? Slurs.find(Note.Slur) : Slurs.end();
		const bool bSlurEnd = Slur != Slurs.end() && Slur->second.End > Slur->second.Start + Eps && Note.Beat > Slur->second.End - Eps;
		if (Slur != Slurs.end() && Slur->second.End > Slur->second.Start + Eps)
		{
			const double X = (Note.Beat - Slur->second.Start) / (Slur->second.End - Slur->second.Start);
			Shape += float(.32 * std::sin(3.14159265 * X)) - (bSlurEnd ? .3f : 0.f);
			if (Slur->second.High - Slur->second.Low > 2)
				Shape += .16f * (float(Note.Pitch - Slur->second.Low) / (Slur->second.High - Slur->second.Low) - .5f);
		}
		if (Seconds < .2) Shape -= float(.2 * (1 - Seconds / .2));

		// Articulation. Under a slur an accent leans instead of striking.
		const float Lean = Note.Slur >= 0 && !bSlurEnd ? .65f : 1.f;
		if (Note.Marks & Accent) Mark = std::max(Mark, 1.15f * Lean);
		if (Note.Marks & Marcato) Mark = std::max(Mark, 1.5f * Lean);
		if (Note.Marks & Sforzando) Mark = std::max(Mark, 1.6f);
		if (Note.Marks & Tenuto) Mark = std::max(Mark, .28f);
		if (Note.Marks & Fermata) Mark = std::max(Mark, .15f);
		if (Note.Marks & Grace) Mark -= .55f;
		if (bKeys && !Play.bMelody) Mark *= .85f;

		float& Slow = Wander[Note.Part * 4 + Note.Staff];
		Slow = Slow * .86f + Random.Bi() * .5f;
		const float Loose = Human * (.09f * Slow + .1f * Random.Bi());
		Play.Level = Dynamics.At(Note.Part, Note.Staff, Note.Beat) + Expr * Clamp(Shape, -1.4f, 1.4f) + Mark + Loose;

		// Timing. Everything here is a few milliseconds and depends on context.
		const auto Key = std::make_pair(Note.Part * 4 + Note.Staff, Moment(Note.Beat));
		auto Shared = Together.find(Key);
		if (Shared == Together.end())
		{
			double Shift = .003 * Random.Bi() + .0022 * Slow;
			if (const FPhrase* Lead = PhraseAt(Leader, Note.Beat))
			{
				const double Size = Clamp((Lead->End - Lead->Start) / 8, .3, 1.0);
				const double X = (Note.Beat - Lead->Start) / (Lead->End - Lead->Start);
				if (X >= 0 && X <= 1)
				{
					Shift -= .014 * Size * std::sin(3.14159265 * X);     // presses on through the middle
					if (X > .8) Shift += .012 * Size * (X - .8) / .2;    // and settles at the close
				}
				if (std::abs(Note.Beat - Lead->Peak) < Eps) Shift += .007;
			}
			if (Play.bMelody || !bKeys)
				if (const FNote* Before = Previous[Note.Part])
				{
					const int Leap = std::abs(Note.Pitch - Before->Pitch);
					if (Leap > 7) Shift += std::min(.011, .0011 * (Leap - 7));
				}
			// Never enough to disturb a fast passage.
			const double Most = std::min(.024, Seconds * .12);
			Shared = Together.emplace(Key, Clamp(Shift, -Most, Most)).first;
		}
		double Shift = Shared->second;
		if (Play.bMelody && bKeys && Chord + ChordSize[{Note.Part * 4 + 1, Moment(Note.Beat)}] > 1) Shift -= .0075;
		// Struck chords stay together. More spread than this sounds strummed.
		if (bKeys) Shift += .0011 * Random.Bi();
		Play.On = Clock(Note.Beat) + Shift * Human;

		// Length. The written note is a slot; how much sounds depends on touch.
		double Ratio = .88;
		if (Note.Slur >= 0 && !bSlurEnd) Ratio = 1;
		else if (bSlurEnd) Ratio = .86;
		if (Note.Marks & Tenuto) Ratio = std::max(Ratio, .98);
		if (Note.Marks & Marcato) Ratio = std::min(Ratio, .8);
		if (Note.Marks & Staccato) Ratio = Note.Marks & Tenuto ? .74 : Note.Slur >= 0 ? .68 : .48;
		if (Note.Marks & Staccatissimo) Ratio = .3;
		if (Note.Marks & Fermata) Ratio = 1;
		double Sound = Clock.Length(Note.Beat, Note.Length * Ratio);
		if (!(Note.Marks & (Staccato | Staccatissimo | Marcato))) Sound = std::max(Sound, Seconds - .11);
		else Sound = Clamp(Sound, std::min(.07, Seconds), Note.Marks & Tenuto ? 1.2 : .42);
		if (Note.Slur >= 0 && !bSlurEnd && !(Note.Marks & (Staccato | Staccatissimo))) Sound += bKeys ? .028 : .02;
		Play.Off = Play.On + std::max(.035, Sound);

		if (Play.bMelody && !(Note.Marks & Grace)) Previous[Note.Part] = &Note;
	}

	// --- Rolled chords -------------------------------------------------------
	for (size_t i = 0; i < Notes.size(); ++i)
	{
		if (!(Notes[i].Marks & Arpeggio)) continue;
		std::vector<size_t> Roll;
		bool bFirst = true, bDown = false;
		for (size_t k = i; k-- > 0 && Notes[k].Beat > Notes[i].Beat - Eps;)
			if (Notes[k].Part == Notes[i].Part && (Notes[k].Marks & Arpeggio)) bFirst = false;
		if (!bFirst) continue;
		for (size_t k = i; k < Notes.size() && Notes[k].Beat < Notes[i].Beat + Eps; ++k)
			if (Notes[k].Part == Notes[i].Part && (Notes[k].Marks & Arpeggio)) { Roll.push_back(k); bDown |= (Notes[k].Marks & ArpeggioDown) != 0; }
		if (Roll.size() < 2) continue;
		std::sort(Roll.begin(), Roll.end(), [&](size_t A, size_t B) { return bDown ? Notes[A].Pitch > Notes[B].Pitch : Notes[A].Pitch < Notes[B].Pitch; });
		const double Room = Clock.Length(Notes[i].Beat, Notes[i].Length);
		const double Step = std::min(.042, Room * .5 / Roll.size()), Base = Clock(Notes[i].Beat) - Step * (Roll.size() - 1) * .35;
		double T = std::max(0.0, Base);
		for (size_t k = 0; k < Roll.size(); ++k)
		{
			Plays[Roll[k]].On = T;
			Plays[Roll[k]].Off = std::max(Plays[Roll[k]].Off, T + .06);
			Plays[Roll[k]].Level += .3f * k / (Roll.size() - 1) - .15f;
			T += Step * (1.12 - .24 * k / Roll.size()) * (1 + .1 * Human * Random.Bi());
		}
	}
	// Grace notes fall just before the note they decorate.
	for (size_t i = 0; i < Notes.size(); ++i) if (Notes[i].Marks & Grace)
	{
		const double Each = .072, T = Clock(Notes[i].Beat) - Each * std::max(1, Notes[i].GraceOrder);
		Plays[i].On = std::max(0.0, T); Plays[i].Off = Plays[i].On + Each * 1.05;
	}

	// --- Ornaments and tremolo become real notes -------------------------------
	struct FStroke { double On, Off; int Pitch; float Level; int Channel, Note; };
	std::vector<FStroke> Strokes;
	for (size_t i = 0; i < Notes.size(); ++i)
	{
		const FNote& Note = Notes[i];
		const FPlay& Play = Plays[i];
		const bool bKeys = IsKeyboard(ProgramOf(Note.Part));
		const int Fifths = BarAt(Note.Beat).Fifths;
		const double Length = Play.Off - Play.On;
		const auto Put = [&](double On, double Off, int Pitch, float Level) { Strokes.push_back({On, Off, Pitch, Level, Play.Channel, Note.Id}); };
		const int Above = Upper(Note.Pitch, Fifths, 1), Below = Upper(Note.Pitch, Fifths, -1);
		if ((Note.Marks & Trill) && Length > .18)
		{
			// Starts deliberately, then runs at a speed fingers can manage.
			double T = Play.On, Step = .098;
			std::vector<double> Starts;
			while (T < Play.Off - .05) { Starts.push_back(T); T += Step * (1 + .07 * Human * Random.Bi()); Step = std::max(.071, Step * .93); }
			if (Starts.size() % 2 == 0) Starts.pop_back();
			for (size_t k = 0; k < Starts.size(); ++k)
			{
				const double Off = k + 1 < Starts.size() ? Starts[k + 1] : Play.Off;
				Put(Starts[k], Off, k % 2 ? Above : Note.Pitch, Play.Level - (k ? .45f : 0) + .3f * k / Starts.size());
			}
		}
		else if ((Note.Marks & (Mordent | InvertedMordent)) && Length > .15)
		{
			const double Step = std::min(.068, Length / 4);
			Put(Play.On, Play.On + Step, Note.Pitch, Play.Level);
			Put(Play.On + Step, Play.On + 2 * Step, Note.Marks & Mordent ? Below : Above, Play.Level - .35f);
			Put(Play.On + 2 * Step, Play.Off, Note.Pitch, Play.Level - .05f);
		}
		else if ((Note.Marks & Turn) && Length > .24)
		{
			// Printed after its note, the turn leads into the next one.
			const bool bLate = (Note.Marks & DelayedTurn) != 0, bBelow = (Note.Marks & InvertedTurn) != 0;
			const double Step = std::min(.085, Length / (bLate ? 8 : 5)), From = bLate ? Play.Off - 4 * Step : Play.On;
			const int Order[4] = {bBelow ? Below : Above, Note.Pitch, bBelow ? Above : Below, Note.Pitch};
			if (bLate) Put(Play.On, From, Note.Pitch, Play.Level);
			for (int k = 0; k < 4; ++k) Put(From + k * Step, k == 3 ? Play.Off : From + (k + 1) * Step, Order[k], Play.Level - (k || bLate ? .25f : 0));
		}
		else if (Note.Tremolo > 0 && Length > .1)
		{
			// Written subdivisions, except where no player could keep up.
			const double Beat = Clock.Length(Note.Beat, 1.0);
			const double Step = std::max(bKeys ? .078 : .062, Beat / (1 << Note.Tremolo));
			const int Count = std::max(1, int(std::lround(Length / Step)));
			for (int k = 0; k < Count; ++k)
				Put(Play.On + k * Length / Count, Play.On + (k + .85) * Length / Count, Note.Pitch, Play.Level - (k % 2 ? .22f : .05f) + Human * .1f * Random.Bi());
		}
		else Put(Play.On, Play.Off, Note.Pitch, Play.Level);
	}

	// A key must come up before it can be struck again.
	std::stable_sort(Strokes.begin(), Strokes.end(), [](const FStroke& A, const FStroke& B) { return A.On < B.On; });
	std::map<int, size_t> Down;
	if (Counts) Counts->Strokes = int(Strokes.size());
	std::vector<bool> Skip(Strokes.size(), false);
	for (size_t i = 0; i < Strokes.size(); ++i)
	{
		FStroke& Now = Strokes[i];
		auto It = Down.find(Now.Channel * 128 + Now.Pitch);
		if (It != Down.end())
		{
			FStroke& Last = Strokes[It->second];
			const double Gap = Now.On - Last.On;
			if (Gap < .03) { Last.Off = std::max(Last.Off, Now.Off); Last.Level = std::max(Last.Level, Now.Level); Skip[i] = true; if (Counts) ++Counts->CloseStrikes; continue; }
			Last.Off = std::min(Last.Off, Now.On - std::min(.045, Gap * .22));
		}
		Down[Now.Channel * 128 + Now.Pitch] = i;
	}

	const auto Send = [&](double T, int Status, int A, int B, int Note = -1) { Out.push_back({std::max(0.0, T), uint8_t(Status), uint8_t(Clamp(A, 0, 127)), uint8_t(Clamp(B, 0, 127)), Note}); };
	for (int Part = 0; Part < Parts; ++Part)
		if (std::any_of(Notes.begin(), Notes.end(), [=](const FNote& N){ return N.Part == Part; }))
			Send(0, 0xC0 | ChannelFor(Part), ProgramOf(Part), 0);
	for (const auto& M : Score.Techniques)
	{
		// Set up before the earliest humanized attack on this beat.
		double T = Clock(M.Beat);
		for (const auto& Play : Plays)
			if (Play.Note->Part == M.Part && std::abs(Play.Note->Beat - M.Beat) < Eps)
				T = std::min(T, Play.On);
		const int Channel = ChannelFor(M.Part);
		if (M.Control < 0) Send(T-.001, 0xC0 | Channel, M.Value, 0);
		else Send(T-.001, 0xB0 | Channel, M.Control, M.Value);
	}
	for (size_t i = 0; i < Strokes.size(); ++i)
	{
		if (Skip[i]) continue;
		const FStroke& S = Strokes[i];
		if (S.Pitch < 0 || S.Pitch > 127) continue;
		Send(S.On, 0x90 | S.Channel, S.Pitch, Clamp(int(std::lround(Velocity(S.Level))), 8, 127), S.Note);
		Send(S.Off, 0x80 | S.Channel, S.Pitch, 0, S.Note);
	}

	// --- Pedal -----------------------------------------------------------------
	for (int Part = 0; Part < Parts; ++Part)
	{
		if (!IsKeyboard(ProgramOf(Part))) continue;
		std::vector<FPedal> Marks;
		for (const FPedal& P : Score.Pedals) if (P.Part == Part) Marks.push_back(P);
		std::stable_sort(Marks.begin(), Marks.end(), [](const FPedal& A, const FPedal& B)
		{
			return A.Beat != B.Beat ? A.Beat < B.Beat : !A.bDown && B.bDown;
		});
		// Scans lose signs. A release without a press implies one after the last
		// release in that bar. A press without a release ends with the next bar.
		struct FSpan { double Start, End; };
		std::vector<FSpan> Spans;
		double Start = -1, LastUp = -1;
		for (const FPedal& P : Marks)
		{
			if (P.bDown)
			{
				if (Start >= 0 && P.Beat > Start + Eps) { const FBar Bar = BarAt(Start); Spans.push_back({Start, std::min(P.Beat, Bar.Beat + Bar.Length * 2)}); }
				Start = P.Beat;
				continue;
			}
			double From = Start >= 0 ? Start : std::max(LastUp, BarAt(P.Beat - .01).Beat);
			const FBar Bar = BarAt(From);
			if (Start >= 0 && P.Beat > Bar.Beat + Bar.Length * 4) Spans.push_back({From, Bar.Beat + Bar.Length * 2});
			else if (P.Beat > From + .2) Spans.push_back({From, P.Beat});
			Start = -1; LastUp = P.Beat;
		}
		if (Start >= 0) { const FBar Bar = BarAt(Start); Spans.push_back({Start, std::min(End, Bar.Beat + Bar.Length * 2)}); }
		const int Channel = 0xB0 | ChannelFor(Part);
		double Up = -1;
		for (size_t k = 0; k < Spans.size(); ++k)
		{
			// Legato pedalling: lift with the new harmony, catch it just after.
			const double T = Clock(Spans[k].Start), Room = Clock(Spans[k].End) - T;
			const double Catch = T + (T - Up < .12 ? std::min(.085, Room * .3) : -.02) + .008 * Human * Random.Bi();
			const bool bJoined = k + 1 < Spans.size() && Spans[k + 1].Start - Spans[k].End < .3;
			Up = Clock(Spans[k].End) + (bJoined ? .012 : -.015);
			Up = std::max(Up, Catch + .05);
			Send(Catch, Channel, 64, 127);
			Send(Up, Channel, 64, 0);
		}
	}

	// --- Sustained instruments follow a continuous dynamic -----------------------
	for (int Part = 0; Part < Parts; ++Part)
	{
		if (IsKeyboard(ProgramOf(Part))) continue;
		const int Channel = ChannelFor(Part);
		// A channel has one mod wheel. Follow the most recent chord as a unit,
		// then return to any sustained lower voices without competing CC streams.
		std::vector<const FPlay*> Line, Active;
		for (const auto& Play : Plays) if (Play.Note->Part == Part) Line.push_back(&Play);
		std::stable_sort(Line.begin(), Line.end(), [](const FPlay* A,const FPlay* B){return A->On < B->On;});
		size_t Next = 0;
		bool bLegato = false;
		int Last = -1;
		double T = 0;
		while (Next < Line.size() || !Active.empty())
		{
			if (Active.empty() && Next < Line.size()) T = Line[Next]->On;
			Active.erase(std::remove_if(Active.begin(), Active.end(), [=](const FPlay* P){ return P->Off <= T; }), Active.end());
			bool Attack = false;
			while (Next < Line.size() && Line[Next]->On <= T + 1e-7)
			{
				Active.push_back(Line[Next++]);
				Attack = true;
			}
			if (Active.empty()) continue;
			const auto& Play = *Active.back();
			const auto& Note = *Play.Note;
			if (Attack)
			{
				const bool bSingle = std::count_if(Active.begin(), Active.end(),
					[&](const FPlay* P){return std::abs(P->On-Play.On) < .015;}) == 1;
				const bool bJoin = bSingle && Note.Slur >= 0 && Note.Beat > Slurs.at(Note.Slur).Start + Eps
					&& !(Note.Marks & (Staccato | Staccatissimo | Marcato));
				if (bJoin != bLegato) { Send(T - .001, 0xB0 | Channel, 68, bJoin ? 127 : 0); bLegato = bJoin; }
			}
			const double Length = Play.Off - Play.On;
			const double Elapsed = T - Play.On, X = Elapsed / Length;
			const float Swell = float(Clamp((Length - .5) / 1.5, 0.0, 1.0)) * .55f * Expr;
			float L = Dynamics.At(Part, 0, Note.Beat + Note.Length * X)
				+ (Play.Level - Dynamics.At(Part, 0, Note.Beat)) * float(std::exp(-Elapsed * 1.5) * .5 + .5);
			L += Swell * float(std::sin(3.14159265 * std::pow(X, .8)) - .35);
			const int V = Clamp(int(std::lround(Velocity(L))), 4, 127);
			if (V != Last) { Send(T - .002, 0xB0 | Channel, 1, V); Last = V; }
			T = Next < Line.size() ? std::min(T + .04, Line[Next]->On) : T + .04;
		}
	}

	OrderEvents(Out);
	return Out;
}
}
