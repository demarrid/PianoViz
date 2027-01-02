#include "Notation/Harmony.h"

#include <algorithm>
#include <array>
#include <cctype>
#include <cmath>
#include <limits>
#include <map>
#include <set>

namespace Harmony
{
using namespace Performer;

namespace
{
constexpr double Eps = 1e-6;
constexpr int Grid = 48;

struct FTone { double On = 0, Dur = 0; int Pitch = 60, Staff = 0, Bar = 0; double End() const { return On + Dur; } };

enum ELine { Plain, DoubleLine, EndLine, Repeat, HeavyLine };
struct FMeasure { double Start = 0, Length = 4; int Fifths = 0; int Num = 0, Den = 0; ELine Line = Plain; bool HasMeter() const { return Num > 0; } };

const char* Names[12] = {"C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"};
const char* FlatNames[12] = {"C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"};

// Krumhansl and Kessler (1982), tonic first.
const double MajorProfile[12] = {6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88};
const double MinorProfile[12] = {6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17};

enum EQuality { Maj, Min, Dim, Aug, Dom7, Maj7, Min7, HDim7, Dim7, Sus4, QualityCount };
struct FQuality { std::vector<int> Tones, Need; const char* Symbol; };
const FQuality Qualities[QualityCount] = {
	{{0, 4, 7}, {0, 4}, ""}, {{0, 3, 7}, {0, 3}, "m"}, {{0, 3, 6}, {0, 3, 6}, "dim"}, {{0, 4, 8}, {0, 4, 8}, "+"},
	{{0, 4, 7, 10}, {0, 4, 10}, "7"}, {{0, 4, 7, 11}, {0, 4, 11}, "maj7"}, {{0, 3, 7, 10}, {0, 3, 10}, "m7"},
	{{0, 3, 6, 10}, {0, 3, 6, 10}, "m7b5"}, {{0, 3, 6, 9}, {0, 3, 6, 9}, "dim7"}, {{0, 5, 7}, {0, 5, 7}, "sus4"},
};
bool IsSeventh(int Q) { return Q == Dom7 || Q == Maj7 || Q == Min7 || Q == HDim7 || Q == Dim7; }
const std::pair<int, const char*> ExtensionNames[] = {{1, "b9"}, {2, "9"}, {3, "#9"}, {5, "11"}, {6, "#11"}, {8, "b13"}, {9, "13"}};

int Mod12(int V) { return ((V % 12) + 12) % 12; }

// Qualities each degree of a key takes without chromatic notes. The first is the usual one.
const std::vector<int>* DiatonicAt(bool bMinor, int Degree)
{
	static const std::map<int, std::vector<int>> Major = {{0, {Maj, Maj7}}, {2, {Min, Min7}}, {4, {Min, Min7}}, {5, {Maj, Maj7}},
		{7, {Maj, Dom7, Sus4}}, {9, {Min, Min7}}, {11, {Dim, HDim7}}};
	static const std::map<int, std::vector<int>> Minor = {{0, {Min, Min7}}, {2, {Dim, HDim7}}, {3, {Maj, Maj7, Aug}}, {5, {Min, Min7}},
		{7, {Maj, Dom7, Sus4}}, {8, {Maj, Maj7}}, {10, {Maj, Dom7}}, {11, {Dim, Dim7}}};
	const auto& Table = bMinor ? Minor : Major;
	const auto It = Table.find(Mod12(Degree));
	return It == Table.end() ? nullptr : &It->second;
}

bool Diatonic(int Root, int Quality, const FKey& Key)
{
	const auto* Q = DiatonicAt(Key.bMinor, Root - Key.Tonic);
	return Q && std::find(Q->begin(), Q->end(), Quality) != Q->end();
}

bool InScale(const FKey& Key, int Degree)
{
	static const std::set<int> Major = {0, 2, 4, 5, 7, 9, 11}, Minor = {0, 2, 3, 5, 7, 8, 10, 11};
	return (Key.bMinor ? Minor : Major).count(Mod12(Degree)) > 0;
}

// ------------------------------------------------------------------------------------------------------ keys

const std::vector<FKey>& AllKeys()
{
	static const std::vector<FKey> Keys = [] { std::vector<FKey> K; for (int m = 0; m < 2; ++m) for (int t = 0; t < 12; ++t) K.push_back({t, m == 1}); return K; }();
	return Keys;
}

int Related(const FKey& A, const FKey& B)
{
	if (A == B) return 0;
	const int D = Mod12(B.Tonic - A.Tonic);
	if (A.bMinor == B.bMinor && (D == 5 || D == 7)) return 1;
	if (A.bMinor != B.bMinor && ((!A.bMinor && D == 9) || (A.bMinor && D == 3) || D == 0)) return 1;
	return 2;
}

double Correlation(const double* V, const double* P)
{
	double Mv = 0, Mp = 0;
	for (int i = 0; i < 12; ++i) { Mv += V[i]; Mp += P[i]; }
	Mv /= 12; Mp /= 12;
	double Sxy = 0, Sxx = 0, Syy = 0;
	for (int i = 0; i < 12; ++i) { Sxy += (V[i] - Mv) * (P[i] - Mp); Sxx += (V[i] - Mv) * (V[i] - Mv); Syy += (P[i] - Mp) * (P[i] - Mp); }
	return Sxx > 0 && Syy > 0 ? Sxy / std::sqrt(Sxx * Syy) : 0;
}

std::vector<FKey> Keys(const std::vector<FTone>& Tones, const std::vector<FMeasure>& Measures)
{
	const int N = int(Measures.size());
	if (!N) return {};
	std::vector<std::array<double, 12>> Pcs(N);
	for (auto& P : Pcs) P.fill(0);
	for (const FTone& T : Tones)
		if (T.Bar >= 0 && T.Bar < N) Pcs[T.Bar][Mod12(T.Pitch)] += T.Dur * (T.Staff == 1 ? 1.5 : 1.);
	const auto& K = AllKeys();
	const int S = int(K.size());
	std::vector<std::vector<double>> Fit(N, std::vector<double>(S, 0));
	for (int i = 0; i < N; ++i)
	{
		double W[12], Std = 0, Sum = 0;
		for (int p = 0; p < 12; ++p) { W[p] = Pcs[i][p] + (i && Measures[i - 1].Fifths == Measures[i].Fifths ? .5 * Pcs[i - 1][p] : 0) + (i + 1 < N && Measures[i + 1].Fifths == Measures[i].Fifths ? .5 * Pcs[i + 1][p] : 0); Sum += W[p]; }
		for (int p = 0; p < 12; ++p) Std += (W[p] - Sum / 12) * (W[p] - Sum / 12);
		const FKey SignMajor{Mod12(7 * Measures[i].Fifths), false}, SignMinor{Mod12(7 * Measures[i].Fifths + 9), true};
		for (int k = 0; k < S; ++k)
		{
			double P[12];
			for (int p = 0; p < 12; ++p) P[p] = (K[k].bMinor ? MinorProfile : MajorProfile)[Mod12(p - K[k].Tonic)];
			const double C = Sum > Eps && Std > Eps ? Correlation(W, P) : 0;
			Fit[i][k] = -4 * C + ((K[k] == SignMajor || K[k] == SignMinor) ? 0 : .35);
		}
	}
	const double Move[3] = {0, 2.5, 5};
	std::vector<double> Score = Fit[0];
	std::vector<std::vector<int>> Back;
	for (int i = 1; i < N; ++i)
	{
		std::vector<double> Next(S);
		std::vector<int> Take(S);
		for (int b = 0; b < S; ++b)
		{
			double Best = std::numeric_limits<double>::infinity();
			for (int a = 0; a < S; ++a)
			{
				const double V = Score[a] + Move[Related(K[a], K[b])];
				if (V < Best) { Best = V; Take[b] = a; }
			}
			Next[b] = Best + Fit[i][b];
		}
		Score = Next;
		Back.push_back(Take);
	}
	int k = int(std::min_element(Score.begin(), Score.end()) - Score.begin());
	std::vector<int> Path = {k};
	for (auto It = Back.rbegin(); It != Back.rend(); ++It) { k = (*It)[k]; Path.push_back(k); }
	std::reverse(Path.begin(), Path.end());
	std::vector<FKey> Out;
	for (int P : Path) Out.push_back(K[P]);
	return Out;
}

// ---------------------------------------------------------------------------------------------------- chords

double BeatOf(const FMeasure& M)
{
	if (M.HasMeter())
	{
		if (M.Den == 8 && M.Num % 3 == 0 && M.Num > 3) return 1.5;
		return 4. / M.Den;
	}
	return std::abs(M.Length - std::round(M.Length)) < Eps ? 1. : .5;
}

void Salience(const std::vector<const FTone*>& Tones, double A, double B, double* W, int& Bass)
{
	std::fill(W, W + 12, 0.);
	int Lowest = -1;
	for (const FTone* T : Tones)
	{
		const double Ov = std::min(T->End(), B) - std::max(T->On, A);
		if (Ov <= Eps) continue;
		const bool bStarts = A - Eps <= T->On && T->On < B;
		W[Mod12(T->Pitch)] += Ov * (bStarts ? 1.25 : 1.);
		if ((Ov >= .2 * (B - A) || bStarts) && (Lowest < 0 || T->Pitch < Lowest)) Lowest = T->Pitch;
	}
	Bass = Lowest >= 0 ? Mod12(Lowest) : -1;
}

struct FLabel { double Score = 0; int Root = -1, Quality = 0; bool bValid = false; };

FLabel Label(const double* W, int Bass, const FKey& Key)
{
	double Total = 0;
	for (int p = 0; p < 12; ++p) Total += W[p];
	FLabel Best;
	if (Total <= Eps) return Best;
	for (int Root = 0; Root < 12; ++Root)
		for (int Q = 0; Q < QualityCount; ++Q)
		{
			bool bMissing = false;
			for (int I : Qualities[Q].Need) if (I && W[Mod12(Root + I)] < .08 * Total) bMissing = true;
			if (bMissing || (W[Root] < .05 * Total && Q != Dim7)) continue;
			if (Q == Sus4 && Bass != Root) continue;     // otherwise a suspension over a plain chord
			std::set<int> Pcs;
			for (int I : Qualities[Q].Tones) Pcs.insert(Mod12(Root + I));
			double Inside = 0;
			for (int P : Pcs) Inside += W[P];
			double S = Inside - 1.1 * (Total - Inside);
			if (IsSeventh(Q)) S -= .06 * Total;
			if (Q == Aug || Q == Sus4) S -= .12 * Total;
			if (Bass == Root) S += .15 * Total;
			else if (Pcs.count(Bass)) S += .04 * Total;
			else if (Bass >= 0) S -= .08 * Total;
			if (Diatonic(Root, Q, Key)) S += .1 * Total;
			if (!Best.bValid || S > Best.Score) Best = {S, Root, Q, true};
		}
	if (!Best.bValid)
	{
		// An open fifth or a single line.
		int Root = Bass;
		if (Root < 0) Root = int(std::max_element(W, W + 12) - W);
		const int D = Mod12(Root - Key.Tonic);
		int Q = (Key.bMinor && (D == 0 || D == 5)) || (!Key.bMinor && (D == 2 || D == 4 || D == 9)) ? Min : Maj;
		if ((!Key.bMinor && D == 11) || (Key.bMinor && D == 2)) Q = Dim;
		double Inside = 0;
		for (int I : Qualities[Q].Tones) Inside += W[Mod12(Root + I)];
		Best = {Inside - 1.1 * (Total - Inside) - .2 * Total, Root, Q, true};
	}
	return Best;
}

int InversionOf(int Root, int Quality, int Bass)
{
	if (Bass < 0) return 0;
	const int D = Mod12(Bass - Root);
	const auto& T = Qualities[Quality].Tones;
	const auto It = std::find(T.begin(), T.end(), D);
	return It == T.end() ? 0 : int(It - T.begin());
}

std::vector<std::string> ExtensionsOf(const double* W, int Root, int Quality, const std::vector<const FTone*>& Near, double A, double B)
{
	double Total = 0;
	for (int p = 0; p < 12; ++p) Total += W[p];
	std::set<int> Chord;
	for (int I : Qualities[Quality].Tones) Chord.insert(Mod12(Root + I));
	std::vector<std::string> Out;
	for (const auto& [D, Name] : ExtensionNames)
	{
		const int P = Mod12(Root + D);
		if (Chord.count(P) || W[P] < .22 * Total) continue;
		for (const FTone* T : Near)
			if (Mod12(T->Pitch) == P && T->On <= A + Eps && T->End() >= B - Eps) { Out.push_back(Name); break; }
	}
	return Out;
}

const char* RomanMajor[12] = {"I", "bII", "II", "bIII", "III", "IV", "#IV", "V", "bVI", "VI", "bVII", "VII"};
const char* RomanMinor[12] = {"I", "bII", "II", "III", "#III", "IV", "#IV", "V", "VI", "#VI", "VII", "#VII"};
const char* TriadFigure[3] = {"", "6", "64"};
const char* SeventhFigure[4] = {"7", "65", "43", "42"};
const char* Degree = "\xC2\xB0";      // °
const char* HalfDim = "\xC3\xB8";     // ø

std::string NumeralOf(int D, int Quality, bool bMinor)
{
	std::string R = (bMinor ? RomanMinor : RomanMajor)[Mod12(D)], Acc;
	while (!R.empty() && (R[0] == 'b' || R[0] == '#')) { Acc += R[0]; R.erase(0, 1); }
	if (Quality == Min || Quality == Min7 || Quality == Dim || Quality == HDim7 || Quality == Dim7)
		for (char& C : R) C = char(std::tolower(static_cast<unsigned char>(C)));
	if (Quality == Dim || Quality == Dim7) R += Degree;
	else if (Quality == HDim7) R += HalfDim;
	else if (Quality == Aug) R += "+";
	return Acc + R;
}

std::string FigureOf(const FChord& C)
{
	return IsSeventh(C.Quality) ? SeventhFigure[std::min(C.Inversion, 3)] : TriadFigure[std::min(C.Inversion, 2)];
}

void Roman(FChord& C)
{
	if (C.Root < 0) return;
	const FKey& K = C.Key;
	const int D = Mod12(C.Root - K.Tonic);
	C.Figure = FigureOf(C);
	if (Diatonic(C.Root, C.Quality, K) || (K.bMinor && D == 7 && (C.Quality == Maj || C.Quality == Dom7)))
	{
		C.Roman = NumeralOf(D, C.Quality == Sus4 ? Maj : C.Quality, K.bMinor) + (C.Quality == Sus4 ? "sus4" : "");
		const bool bTonic = K.bMinor ? (D == 0 || D == 8 || D == 3) : (D == 0 || D == 9 || D == 4);
		C.Function = bTonic ? "tonic" : (D == 7 || D == 11 || (K.bMinor && D == 10)) ? "dominant" : "predominant";
		return;
	}
	if (D == 1 && C.Quality == Maj)
	{
		C.Roman = "N"; C.Function = "predominant"; C.Figure = TriadFigure[std::min(C.Inversion, 2)];
		return;
	}
	const auto Plain = [&](int Target) { const auto* Q = DiatonicAt(K.bMinor, Target); return Q && (*Q)[0] != Dim; };
	if (C.Quality == Maj || C.Quality == Dom7)
	{
		const int Target = Mod12(D - 7);
		if (InScale(K, Target) && Target != 0 && Plain(Target))
		{
			C.Roman = "V/" + NumeralOf(Target, (*DiatonicAt(K.bMinor, Target))[0], K.bMinor);
			C.Function = "secondary";
			return;
		}
	}
	if (C.Quality == Dim || C.Quality == Dim7 || C.Quality == HDim7)
	{
		const int Target = Mod12(D + 1);
		if (InScale(K, Target) && Target != 0 && Plain(Target))
		{
			C.Roman = std::string("vii") + (C.Quality == HDim7 ? HalfDim : Degree) + "/" + NumeralOf(Target, (*DiatonicAt(K.bMinor, Target))[0], K.bMinor);
			C.Function = "secondary";
			return;
		}
	}
	// Mixture from the parallel key.
	const FKey Other{K.Tonic, !K.bMinor};
	if (Diatonic(C.Root, C.Quality, Other))
	{
		C.Roman = NumeralOf(D, C.Quality, !K.bMinor ? true : K.bMinor);
		if (!K.bMinor && (D == 3 || D == 8 || D == 10))
		{
			std::string R = NumeralOf(D, C.Quality, true);
			while (!R.empty() && (R[0] == 'b' || R[0] == '#')) R.erase(0, 1);
			C.Roman = "b" + R;
		}
		C.Function = "chromatic";
		return;
	}
	C.Roman = NumeralOf(D, C.Quality, K.bMinor);
	C.Function = "chromatic";
}

// ---------------------------------------------------------------------------------------------------- phrases

std::vector<std::pair<int, int>> SectionsOf(const std::vector<FMeasure>& M)
{
	std::vector<std::pair<int, int>> Out;
	int First = 0;
	for (int i = 0; i < int(M.size()); ++i)
	{
		const bool bEnd = M[i].Line == Repeat || M[i].Line == DoubleLine || M[i].Line == EndLine || M[i].Line == HeavyLine;
		const bool bChange = i + 1 < int(M.size()) && ((M[i + 1].HasMeter() && M[i].HasMeter() && (M[i + 1].Num != M[i].Num || M[i + 1].Den != M[i].Den))
			|| M[i + 1].Fifths != M[i].Fifths);
		if (bEnd || bChange || i + 1 == int(M.size())) { Out.push_back({First, i + 1}); First = i + 1; }
	}
	return Out;
}

std::set<int> PhraseEnds(const std::vector<FMeasure>& M, const std::vector<std::pair<int, int>>& Spans)
{
	std::set<int> Ends;
	for (const auto& [A, B] : Spans)
	{
		Ends.insert(B - 1);
		const bool bPickup = M[A].HasMeter() && M[A].Length < 4. * M[A].Num / M[A].Den - Eps;
		const int First = bPickup ? A + 1 : A;
		for (int i = A; i < B; ++i) if (M[i].Line == Repeat) Ends.insert(i);
		if ((B - First) % 4 == 0 || ((B - First) % 4 == 1 && First != A))
			for (int i = First + 3; i < B; i += 4) Ends.insert(i);
	}
	return Ends;
}

void Cadences(std::vector<FChord>& Seq, const std::vector<FMeasure>& M, const std::vector<std::pair<int, int>>& Spans)
{
	const std::set<int> Ends = PhraseEnds(M, Spans);
	for (size_t i = 0; i < Seq.size(); ++i)
	{
		FChord& C = Seq[i];
		if (!Ends.count(C.Bar) || C.Root < 0) continue;
		if (i + 1 < Seq.size() && Seq[i + 1].Bar == C.Bar && Seq[i + 1].Root >= 0) continue;
		const FChord* Prev = nullptr;
		for (size_t j = i; j-- > 0;) if (Seq[j].Root >= 0 && Seq[j].Roman != C.Roman) { Prev = &Seq[j]; break; }
		const int T = C.Key.Tonic, D = Mod12(C.Root - T);
		if (D == 0 && (C.Quality == Maj || C.Quality == Min) && !C.bCadential64 && Prev)
		{
			const int Pd = Mod12(Prev->Root - T);
			if ((Pd == 7 || Pd == 11) && Prev->Roman.find('/') == std::string::npos)
				C.Cadence = C.Inversion == 0 && Prev->Inversion == 0 && Pd == 7 && (C.Top < 0 ? T : C.Top) == T ? "PAC" : "IAC";
			else if (Pd == 5) C.Cadence = "PC";
		}
		else if (D == 7 && C.Roman.find('/') == std::string::npos && (C.Quality == Maj || C.Quality == Dom7)) C.Cadence = "HC";
		else if (Prev && Mod12(Prev->Root - T) == 7 && (D == 9 || D == 8) && (C.Quality == Min || C.Quality == Maj)) C.Cadence = "DC";
	}
}

// ---------------------------------------------------------------------------------------------------- rhythm

std::vector<std::vector<int>> BeatPatterns(const std::vector<const FTone*>& Tones, const FMeasure& M, int Staff)
{
	const double Beat = BeatOf(M);
	std::vector<std::vector<int>> Out;
	for (double X = M.Start; X < M.Start + M.Length - Eps; X += Beat)
	{
		const double End = std::min(X + Beat, M.Start + M.Length);
		std::set<int> On;
		for (const FTone* T : Tones)
			if (T->Staff == Staff && X - Eps <= T->On && T->On < End - Eps) On.insert(int(std::lround((T->On - X) * Grid)));
		Out.emplace_back(On.begin(), On.end());
	}
	return Out;
}

std::string DivisionOf(const std::vector<int>& Pattern, double Beat)
{
	const int Q = int(std::lround(Beat * Grid));
	std::vector<int> Inner;
	for (int O : Pattern) if (O) Inner.push_back(O);
	if (Inner.empty()) return "";
	bool bThird = Q % 3 == 0, bHalf = Q % 4 == 0, bOffHalf = false;
	for (int O : Inner)
	{
		if (Q % 3 == 0 && O % (Q / 3)) bThird = false;
		if (Q % 4 == 0 && O % (Q / 4)) bHalf = false;
		if (O % (Q / 2)) bOffHalf = true;
	}
	bThird = bThird && bOffHalf;
	if (bThird && !bHalf) return "triplet";
	if (bHalf && !bThird) return "duplet";
	return "mixed";
}

std::string Describe(const FFiguration& F)
{
	const int Q = int(std::lround(F.Beat * Grid)), N = int(F.Pattern.size());
	if (!N) return "rests";
	if (N == 1) return F.Pattern[0] ? "offbeat entries" : "one note a beat";
	bool bEven = F.Pattern[0] == 0;
	for (int k = 0; k + 1 < N; ++k) if (F.Pattern[k + 1] - F.Pattern[k] != Q / N) bEven = false;
	std::string Kind;
	switch (N) { case 2: Kind = "duplets"; break; case 3: Kind = "triplets"; break; case 4: Kind = "four to a beat"; break;
		case 6: Kind = "sextuplets"; break; case 8: Kind = "eight to a beat"; break; default: Kind = std::to_string(N) + " to a beat"; }
	if (std::abs(F.Beat - 1) < Eps && bEven)
		switch (N) { case 2: Kind = "eighths"; break; case 3: Kind = "triplet eighths"; break; case 4: Kind = "sixteenths"; break;
			case 6: Kind = "triplet sixteenths"; break; case 8: Kind = "thirty-seconds"; break; default: break; }
	if (std::abs(F.Beat - 1.5) < Eps && bEven)
		switch (N) { case 3: Kind = "eighths"; break; case 6: Kind = "sixteenths"; break; default: break; }
	if (!bEven) Kind = "dotted or mixed rhythm";
	if (F.Texture > 1) Kind += ", " + std::to_string(F.Texture) + " notes at a time";
	return Kind;
}

bool Full(const FMeasure& M) { return !M.HasMeter() || M.Length >= 4. * M.Num / M.Den - Eps; }

std::vector<FFiguration> Figurations(const std::vector<FTone>& Tones, const std::vector<FMeasure>& M, const std::vector<std::pair<int, int>>& Spans)
{
	std::map<int, std::vector<const FTone*>> ByBar;
	for (const FTone& T : Tones) ByBar[T.Bar].push_back(&T);
	std::vector<FFiguration> Out;
	for (const auto& [A, B] : Spans)
		for (int Staff = 0; Staff < 2; ++Staff)
		{
			std::map<std::vector<int>, int> Beats;
			std::map<int, int> Sizes;
			std::vector<std::vector<int>> Order;            // first appearance, as Python's Counter breaks ties
			std::vector<int> SizeOrder;
			const double Beat = BeatOf(M[A]);
			int Total = 0;
			for (int i = A; i < B; ++i)
			{
				const auto& Here = ByBar[i];
				if (Full(M[i]))
					for (const auto& P : BeatPatterns(Here, M[i], Staff))
					{
						if (!Beats.count(P)) Order.push_back(P);
						++Beats[P]; ++Total;
					}
				std::map<long, int> At;
				std::vector<long> AtOrder;
				for (const FTone* T : Here)
					if (T->Staff == Staff)
					{
						const long G = std::lround(T->On * Grid);
						if (!At.count(G)) AtOrder.push_back(G);
						++At[G];
					}
				for (long G : AtOrder) { if (!Sizes.count(At[G])) SizeOrder.push_back(At[G]); ++Sizes[At[G]]; }
			}
			if (!Total || Beats.empty()) continue;
			const std::vector<int>* Pattern = &Order[0];
			for (const auto& P : Order) if (Beats[P] > Beats[*Pattern]) Pattern = &P;
			int Size = 0, SizeCount = 0, SizeTotal = 0;
			for (int S : SizeOrder) { SizeTotal += Sizes[S]; if (Sizes[S] > SizeCount) { Size = S; SizeCount = Sizes[S]; } }
			FFiguration F;
			F.First = A; F.Last = B; F.Staff = Staff; F.Beat = Beat; F.Pattern = *Pattern;
			F.Share = float(Beats[*Pattern]) / Total;
			F.Texture = Size; F.TextureShare = float(SizeCount) / std::max(1, SizeTotal);
			F.Division = DivisionOf(F.Pattern, Beat);
			F.Name = Describe(F);
			Out.push_back(F);
		}
	// A triplet pulse can pass between staves. Neither staff alone
	// supplies all the offbeats. Allow independent short pickups.
	int FirstShared = -1;
	for (int i = 0; i < int(M.size()); ++i)
	{
		const int N = int(std::lround(M[i].Length));
		bool Shared = N >= 2 && N <= 12 && std::abs(N - M[i].Length) < Eps && std::abs(BeatOf(M[i]) - 1) < Eps;
		if (Shared)
		{
			std::map<int, int> Attacks;
			for (const FTone* T : ByBar[i])
				if ((T->Staff == 0 || T->Staff == 1) && T->On >= M[i].Start - Eps && T->On < M[i].Start + M[i].Length - Eps)
					Attacks[int(std::lround((T->On - M[i].Start) * Grid))] |= 1 << T->Staff;
			int Common = 3;
			for (int Tick = 0; Tick < N * Grid; Tick += Grid / 3)
			{
				const int Hands = Attacks[Tick];
				if (!Hands) Shared = false;
				if (Tick % Grid) Common &= Hands;
			}
			Shared = Shared && !Common && int(Attacks.size()) <= 3 * N + N / 2;
		}
		if (Shared && FirstShared < 0) FirstShared = i;
		if (FirstShared >= 0 && (!Shared || i + 1 == int(M.size())))
		{
			const int End = i + int(Shared);
			if (End - FirstShared >= 2)
			{
				FFiguration F;
				F.First = FirstShared; F.Last = End; F.Staff = 2; F.Pattern = {0, Grid / 3, 2 * Grid / 3};
				F.Share = 1; F.Division = "triplet"; F.Name = "cross-staff triplets";
				Out.push_back(F);
			}
			FirstShared = -1;
		}
	}
	return Out;
}

std::vector<std::pair<int, int>> Hemiolas(const std::vector<FTone>& Tones, const std::vector<FMeasure>& M, const std::vector<FChord>& Seq,
	const std::vector<std::pair<int, int>>& Spans)
{
	std::vector<std::pair<int, int>> Out;
	std::map<int, std::vector<const FTone*>> ByBar;
	for (const FTone& T : Tones) ByBar[T.Bar].push_back(&T);
	for (const auto& [A, B] : Spans)
		for (int i = A; i < B; ++i)
		{
			const FMeasure& Bar = M[i];
			if (!Bar.HasMeter()) continue;
			std::vector<const FTone*> Near;
			for (int j = i - 1; j <= i + 1; ++j) { const auto It = ByBar.find(j); if (It != ByBar.end()) Near.insert(Near.end(), It->second.begin(), It->second.end()); }
			const double Beat = 4. / Bar.Den;
			if (Bar.Num == 3 && i + 1 < B && M[i + 1].Num == Bar.Num && M[i + 1].Den == Bar.Den)
			{
				double Grid6[6], Accent[6] = {};
				for (int k = 0; k < 6; ++k) Grid6[k] = Bar.Start + k * Beat;
				bool bCrossing = false;
				for (const FTone* T : Near)
					for (int k = 0; k < 6; ++k)
						if (std::abs(T->On - Grid6[k]) < Eps)
						{
							const bool bLong = T->Dur >= 2 * Beat - Eps;
							Accent[k] += 1 + 2 * bLong;
							if (bLong && k == 2 && T->End() > Grid6[3] + Eps) bCrossing = true;
						}
				for (const FChord& C : Seq)
					for (int k = 0; k < 6; ++k)
						if (k != 3 && std::abs(C.Beat - Grid6[k]) < Eps && C.Root >= 0) Accent[k] += 1.5;
				if (bCrossing && Accent[3] <= 1 && std::min({Accent[0], Accent[2], Accent[4]}) >= 2) Out.push_back({i, i + 1});
			}
			if (Bar.Den == 8 && Bar.Num == 6)
			{
				std::set<long> On;
				bool bQuarters = true;
				for (const FTone* T : ByBar[i])
				{
					On.insert(std::lround((T->On - Bar.Start) * Grid));
					if (T->Staff == 0 && std::abs(T->Dur - 1) > Eps) bQuarters = false;
				}
				if (On == std::set<long>{0, Grid, 2 * Grid} && bQuarters) Out.push_back({i, i});
			}
		}
	return Out;
}

// -------------------------------------------------------------------------------------------------- analysis

std::vector<FChord> Chords(const std::vector<FTone>& Tones, const std::vector<FMeasure>& M, const std::vector<FKey>& Local)
{
	std::map<int, std::vector<const FTone*>> ByBar;
	for (const FTone& T : Tones) ByBar[T.Bar].push_back(&T);
	constexpr double Change = .3, Offbeat = .25;
	constexpr int Span = 4;
	std::vector<FChord> Seq;
	for (int i = 0; i < int(M.size()); ++i)
	{
		const double Beat = BeatOf(M[i]);
		std::vector<double> Cuts;
		for (double X = M[i].Start; X < M[i].Start + M[i].Length - Eps; X += Beat) Cuts.push_back(X);
		Cuts.push_back(M[i].Start + M[i].Length);
		std::vector<const FTone*> Near = ByBar[i];
		for (const FTone* T : ByBar[i - 1]) if (T->End() > M[i].Start + Eps) Near.push_back(T);
		const int N = int(Cuts.size()) - 1;
		if (N <= 0) continue;
		std::vector<double> Best(N + 1, std::numeric_limits<double>::infinity());
		std::vector<int> Back(N + 1, -1);
		Best[0] = 0;
		struct FCell { FLabel L; int Bass; std::array<double, 12> W; };
		std::map<std::pair<int, int>, FCell> Cache;
		for (int j = 1; j <= N; ++j)
			for (int k = std::max(0, j - Span); k < j; ++k)
			{
				FCell Cell;
				Salience(Near, Cuts[k], Cuts[j], Cell.W.data(), Cell.Bass);
				Cell.L = Label(Cell.W.data(), Cell.Bass, Local[i]);
				const double Score = Cell.L.bValid ? Cell.L.Score : 0;
				const double Cost = Best[k] - Score + Change * Beat + (k % 2 ? Offbeat * Beat : 0);
				if (Cost < Best[j]) { Best[j] = Cost; Back[j] = k; Cache[{k, j}] = Cell; }
			}
		std::vector<std::pair<int, int>> Spans;
		for (int j = N; j; j = Back[j]) Spans.push_back({Back[j], j});
		std::reverse(Spans.begin(), Spans.end());
		for (const auto& [k, j] : Spans)
		{
			const FCell& Cell = Cache[{k, j}];
			FChord C;
			C.Beat = Cuts[k]; C.Length = Cuts[j] - Cuts[k]; C.Bar = i; C.Key = Local[i];
			if (Cell.L.bValid)
			{
				C.Fit = float(Cell.L.Score); C.Root = Cell.L.Root; C.Quality = Cell.L.Quality; C.Bass = Cell.Bass;
				C.Inversion = InversionOf(C.Root, C.Quality, C.Bass);
				C.Extensions = ExtensionsOf(Cell.W.data(), C.Root, C.Quality, Near, Cuts[k], Cuts[j]);
				double Total = 0;
				for (double V : Cell.W) Total += V;
				C.bFifth = Cell.W[Mod12(C.Root + 7)] >= .08 * Total;
			}
			Seq.push_back(C);
		}
	}
	// Hear a brief upper neighbour over V resolving to I, as in theory.chords.
	for (size_t i = 0; i + 1 < Seq.size(); ++i)
	{
		FChord& A = Seq[i];
		const FChord& B = Seq[i + 1];
		const int Tonic = A.Key.Tonic;
		if (A.Key == B.Key && A.Quality == Min7 && Mod12(A.Root - Tonic) == 4
			&& A.Bass == Mod12(Tonic + 7) && B.Root == Tonic && B.Bass == Tonic
			&& B.Quality == Maj && B.Bar == A.Bar + 1)
		{
			double W[12] = {};
			int Bass = -1;
			Salience(ByBar[A.Bar], A.Beat, A.Beat + A.Length, W, Bass);
			if (W[Mod12(Tonic + 2)] > W[A.Root] && W[A.Root] > 0 && W[A.Root] < .5 * W[A.Bass])
			{
				A.Root = A.Bass; A.Quality = Maj; A.Inversion = 0; A.Extensions.clear();
				A.bFifth = W[Mod12(A.Root + 7)] > 0;
			}
		}
	}
	// Neighbouring spans with the same chord, also across a bar line, are one chord. A new section starts anew.
	std::set<int> Starts;
	for (const auto& Section : SectionsOf(M)) Starts.insert(Section.second);
	std::vector<FChord> Out;
	for (const FChord& C : Seq)
	{
		if (!Out.empty() && !Starts.count(C.Bar))
		{
			FChord& P = Out.back();
			if (P.Root == C.Root && P.Quality == C.Quality && P.Bass == C.Bass && P.Key == C.Key && std::abs(P.Beat + P.Length - C.Beat) < Eps)
			{
				P.Length = C.Beat + C.Length - P.Beat;
				continue;
			}
		}
		Out.push_back(C);
	}
	for (FChord& C : Out) Roman(C);
	for (size_t i = 0; i + 1 < Out.size(); ++i)
	{
		FChord &A = Out[i], &B = Out[i + 1];
		if (A.Root < 0 || B.Root < 0) continue;
		const int T = A.Key.Tonic;
		if (Mod12(A.Root - T) == 0 && A.Inversion == 2 && (A.Quality == Maj || A.Quality == Min) && Mod12(B.Root - T) == 7)
		{
			A.bCadential64 = true;
			A.Function = "dominant";
		}
		const bool bGoes = Mod12(B.Root - T) == 7 || (Mod12(B.Root - T) == 0 && B.Inversion == 2);
		const int Flat6 = Mod12(T + 8);
		if (A.Quality == Dom7 && bGoes && A.Root == Flat6 && A.Bass == Flat6)
		{
			A.Roman = A.bFifth ? "Ger+6" : "It+6"; A.Figure = ""; A.Function = "predominant";
		}
	}
	for (FChord& C : Out)
	{
		int Top = -1;
		for (int j = C.Bar - 1; j <= C.Bar; ++j)
			for (const FTone* T : ByBar[j]) if (T->On <= C.Beat + Eps && T->End() > C.Beat + Eps && T->Pitch > Top) Top = T->Pitch;
		C.Top = Top >= 0 ? Mod12(Top) : -1;
	}
	return Out;
}
}

std::string KeyName(const FKey& Key)
{
	const int T = Key.Tonic;
	const bool bFlat = (!Key.bMinor && (T == 1 || T == 3 || T == 5 || T == 6 || T == 8 || T == 10)) ||
		(Key.bMinor && (T == 0 || T == 2 || T == 5 || T == 7 || T == 10 || T == 3));
	std::string N = (bFlat ? FlatNames : Names)[T];
	if (Key.bMinor) for (char& C : N) C = char(std::tolower(static_cast<unsigned char>(C)));
	return N;
}

const char* QualityName(int Quality) { return Quality >= 0 && Quality < QualityCount ? Qualities[Quality].Symbol : ""; }

std::string FChord::Symbol() const
{
	if (Root < 0) return "";
	std::string S = std::string(Names[Root]) + QualityName(Quality);
	if (!Extensions.empty())
	{
		S += "(";
		for (size_t i = 0; i < Extensions.size(); ++i) S += (i ? "," : "") + Extensions[i];
		S += ")";
	}
	if (Bass >= 0 && Bass != Root) S += std::string("/") + Names[Bass];
	return S;
}

std::string FChord::Numeral() const
{
	if (Roman.empty()) return "";
	const size_t Slash = Roman.find('/');
	return Slash == std::string::npos ? Roman + Figure : Roman.substr(0, Slash) + Figure + Roman.substr(Slash);
}

FAnalysis Analyse(const std::vector<FSheetNote>& Sheet, const std::vector<FBar>& Bars)
{
	FAnalysis A;
	if (Bars.empty()) return A;
	std::vector<FMeasure> M;
	int Num = 0, Den = 0;
	for (size_t i = 0; i < Bars.size(); ++i)
	{
		const FBar& B = Bars[i];
		FMeasure X;
		X.Start = B.Beat; X.Length = B.Length; X.Fifths = B.Fifths;
		if (B.Meter > 0 && B.BeatType > 0) { Den = B.BeatType; Num = int(std::lround(B.Meter * B.BeatType / 4)); }
		X.Num = Num; X.Den = Den;
		if (!X.HasMeter())
			for (auto [N, D] : std::vector<std::pair<int, int>>{{2, 4}, {3, 4}, {4, 4}, {6, 8}, {3, 8}, {2, 2}, {9, 8}, {12, 8}, {5, 4}, {3, 2}})
				if (std::abs(4. * N / D - B.Length) < Eps) { X.Num = N; X.Den = D; break; }
		X.Line = B.bRepeatEnd ? Repeat : B.Line == FBar::Final ? EndLine : B.Line == FBar::Double ? DoubleLine : B.Line == FBar::Heavy ? HeavyLine : Plain;
		M.push_back(X);
	}
	// A time signature printed again, as at the head of a variation, starts a new section.
	for (size_t i = 1; i < Bars.size(); ++i)
		if (Bars[i].Sign != FBar::NoSign && M[i - 1].Line == Plain) M[i - 1].Line = DoubleLine;
	// Sounding notes: rests and grace notes left out, ties joined.
	std::vector<FTone> Tones;
	std::vector<const FSheetNote*> Order;
	for (const FSheetNote& N : Sheet) if (!N.bRest && !N.bGrace) Order.push_back(&N);
	std::stable_sort(Order.begin(), Order.end(), [](const FSheetNote* X, const FSheetNote* Y) { return X->Beat < Y->Beat; });
	const auto BarOf = [&](const FSheetNote& N)
	{
		if (N.Bar >= 0 && N.Bar < int(Bars.size())) return N.Bar;
		int k = 0;
		while (k + 1 < int(Bars.size()) && Bars[k + 1].Beat <= N.Beat + 1e-4) ++k;
		return k;
	};
	for (const FSheetNote* N : Order)
	{
		if (N->bContinued)
		{
			FTone* From = nullptr;
			for (auto It = Tones.rbegin(); It != Tones.rend(); ++It)
				if (It->Pitch == N->Pitch && std::abs(It->End() - N->Beat) < 1e-3) { From = &*It; break; }
			if (From) { From->Dur += N->Length; continue; }
		}
		FTone T;
		T.On = N->Beat; T.Dur = N->Length; T.Pitch = N->Pitch; T.Staff = std::min(1, std::max(0, N->Staff)); T.Bar = BarOf(*N);
		Tones.push_back(T);
	}
	A.Sections = SectionsOf(M);
	A.Keys = Keys(Tones, M);
	A.Chords = Chords(Tones, M, A.Keys);
	Cadences(A.Chords, M, A.Sections);
	A.Figurations = Figurations(Tones, M, A.Sections);
	A.Hemiolas = Hemiolas(Tones, M, A.Chords, A.Sections);
	return A;
}

void Annotate(std::vector<Engraver::FSystem>& Systems, const FAnalysis& Analysis, int Show)
{
	if (!Show) return;
	using Engraver::FItem;
	const auto Write = [](Engraver::FSystem& S, const std::string& Text, float X, float Y, float Size, FItem::EStyle Style)
	{
		FItem Item;
		Item.Kind = FItem::Words; Item.Code = uint32_t(S.Words.size()); Item.X = X; Item.Y = Y; Item.Size = Size;
		Item.Style = Style == FItem::Bold ? FItem::AnalysisBold : Style == FItem::Upright ? FItem::Analysis : Style;
		S.Words.push_back(Text);
		S.Items.push_back(Item);
	};
	const auto Width = [](const std::string& Text, float Size)
	{
		int Letters = 0;
		for (char Byte : Text) Letters += (Byte & 0xC0) != 0x80;
		return Letters * Size * .56f;
	};
	FKey Shown{-1, false};
	std::set<int> SectionStart;
	for (const auto& Span : Analysis.Sections) SectionStart.insert(Span.first);
	int KeyedSection = -1;
	for (Engraver::FSystem& S : Systems)
	{
		const float Below = S.Bottom + 2.2f, Above = S.Top - 1.f;
		float Lowest = S.Bottom, Highest = S.Top, Free = -1e6f, FreeAbove = -1e6f;
		for (const FChord& C : Analysis.Chords)
		{
			if (C.Root < 0 || C.Bar < S.First || C.Bar >= S.Last) continue;
			const size_t BeginChord = S.Items.size();
			const float X = S.XAt(C.Beat);
			if (Show & Numerals)
			{
				float At = std::max(X, Free);
				if (!(C.Key == Shown) || (SectionStart.count(C.Bar) && KeyedSection != C.Bar))
				{
					KeyedSection = C.Bar;
					const std::string Key = KeyName(C.Key) + ":";
					Write(S, Key, At - Width(Key, 1.5f) - .3f, Below, 1.5f, FItem::Bold);
					Shown = C.Key;
				}
				const size_t Slash = C.Roman.find('/');
				const std::string Main = C.Roman.substr(0, Slash), Target = Slash == std::string::npos ? "" : C.Roman.substr(Slash);
				Write(S, Main, At, Below, 1.5f, FItem::Upright);
				At += Width(Main, 1.5f) + .3f;
				// Figures stacked as a figured bass: 65 is a 6 over a 5.
				if (!C.Figure.empty())
				{
					if (C.Figure.size() == 2)
					{
						Write(S, C.Figure.substr(0, 1), At, Below - .75f, .95f, FItem::Upright);
						Write(S, C.Figure.substr(1, 1), At, Below + .2f, .95f, FItem::Upright);
					}
					else Write(S, C.Figure, At, Below - .75f, .95f, FItem::Upright);
					At += .6f;
				}
				if (!Target.empty()) { Write(S, Target, At, Below, 1.5f, FItem::Upright); At += Width(Target, 1.5f); }
				if (!C.Cadence.empty()) Write(S, C.Cadence, X, Below + 1.6f, 1.1f, FItem::Italic);
				Free = At + .5f;
				Lowest = std::max(Lowest, Below + (C.Cadence.empty() ? .6f : 2.f));
			}
			if (Show & Symbols)
			{
				const std::string Sym = C.Symbol();
				const float At = std::max(X, FreeAbove);
				Write(S, Sym, At, Above, 1.3f, FItem::Upright);
				FreeAbove = At + Width(Sym, 1.3f) + .4f;
				Highest = std::min(Highest, Above - 1.2f);
			}
			for (size_t j = BeginChord; j < S.Items.size(); ++j) S.Items[j].RevealBeat = C.Beat;
		}
		if (Show & Rhythm)
		{
			const size_t BeginRhythm = S.Items.size();
			const float Y = Highest - (Show & Symbols ? .4f : 1.f);
			for (const FFiguration& F : Analysis.Figurations)
			{
				if (F.First < S.First || F.First >= S.Last || F.Share < .6f || F.Pattern.empty() || (F.Pattern.size() == 1 && !F.Pattern[0])) continue;
				if (F.Staff == 2)
				{
					float Position = S.XAt(S.Start);
					for (const FChord& C : Analysis.Chords)
						if (C.Bar == F.First) { Position = S.XAt(C.Beat); break; }
					Write(S, F.Name, Position, Highest - .6f, 1.2f, FItem::Italic);
					Highest -= 1.8f;
					continue;
				}
				const float X = S.XAt(S.Start);
				Write(S, std::string(F.Staff ? "left hand: " : "right hand: ") + F.Name, X + (F.Staff ? 14.f : 0.f), Y, 1.2f, FItem::Italic);
				Highest = std::min(Highest, Y - 1.1f);
			}
			for (const auto& [First, Last] : Analysis.Hemiolas)
			{
				if (First < S.First || First >= S.Last) continue;
				double Start = 0, End = 0;
				for (const FChord& C : Analysis.Chords) { if (C.Bar == First && !Start) Start = C.Beat; if (C.Bar == Last) End = C.Beat + C.Length; }
				const float X0 = S.XAt(Start), X1 = std::max(X0 + 4.f, S.XAt(End) - .5f), BracketY = Highest - .6f;
				FItem Line; Line.Kind = FItem::Line; Line.X = X0; Line.Y = BracketY; Line.X2 = X1; Line.Y2 = BracketY; Line.Size = .12f;
				S.Items.push_back(Line);
				Write(S, "hemiola", X0 + .3f, BracketY - .4f, 1.1f, FItem::Italic);
				Highest = std::min(Highest, BracketY - 1.4f);
			}
			for (size_t j = BeginRhythm; j < S.Items.size(); ++j) S.Items[j].RevealBeat = S.BeatAt(S.Items[j].X);
		}
		S.Top = std::min(S.Top, Highest);
		S.Bottom = std::max(S.Bottom, Lowest);
	}
}
}
