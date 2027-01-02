#include "Performance/Interpretation.h"
#include "Performance/InterpretationParts.h"
#include "Performance/Strokes.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <map>
#include <numeric>
#include <sstream>
#include <unordered_map>

// How a performance is made.
//
// The tempo curve is the sum of shapes at several levels: what the model has learned about each moment, arches over
// phrases and sections, cadences, breaths, holds, written changes and a little unplanned drift. The sum is held in
// check by an elastic limit and integrated once, so audio, falling notes and the page share one clock and nothing can
// accumulate against the score. Levels are built the same way: written dynamics, phrase, chord, voice, touch.
// Everything unplanned comes from a hash of the seed and the place in the score, so the same settings and seed always
// give the same performance, and changing one bar leaves the others alone.

namespace Interpretation
{
using namespace Performer;
using Performer::FEvent;

namespace
{
constexpr double Hair = 4e-3;
constexpr int Steps = 24;                 // of the tempo curve per quarter note
constexpr double Pi = 3.14159265358979;

uint32_t Hash(uint32_t A, uint32_t B, uint32_t C)
{
	uint32_t H = A * 2654435761u ^ (B + 0x9e3779b9u + (A << 6)) * 1597334677u ^ (C + 0x7f4a7c15u) * 3812015801u;
	H ^= H >> 15; H *= 2246822519u; H ^= H >> 13; H *= 3266489917u; return H ^ (H >> 16);
}
float Uni(uint32_t H) { return (H >> 8) / 16777216.f; }
float Bell(uint32_t A, uint32_t B, uint32_t C) { return Uni(Hash(A, B, C)) + Uni(Hash(A, B, C + 77777u)) - 1; }     // -1 to 1, mostly near 0

/** Smooth noise with about one wave in `Period` beats. */
float Drift(uint32_t Seed, uint32_t Salt, double Beat, double Period)
{
	const double X = Beat / Period;
	const int i = int(std::floor(X));
	const float F = float(X - i), S = F * F * (3 - 2 * F);
	return Bell(Seed, uint32_t(i + 1000000), Salt) * (1 - S) + Bell(Seed, uint32_t(i + 1000001), Salt) * S;
}

double Clip(double X, double Lo, double Hi) { return X < Lo ? Lo : X > Hi ? Hi : X; }
float ToVelocity(float Level) { return 22.f + 13.4f * Level; }

void Smooth(std::vector<double>& V, double Sigma)
{
	// Three box filters make a good bell and cost the same at any width.
	const int R = int(std::lround(Sigma));
	if (R < 1 || V.size() < 3) return;
	const int N = int(V.size());
	std::vector<double> Sum(N + 1);
	for (int Pass = 0; Pass < 3; ++Pass)
	{
		for (int i = 0; i < N; ++i) Sum[i+1] = Sum[i] + V[i];
		for (int i = 0; i < N; ++i)
		{
			const int A = std::max(0, i - R), B = std::min(N, i + R + 1);
			V[i] = (Sum[B] - Sum[A]) / (B - A);
		}
	}
}

int Neighbour(int Pitch, int Fifths, int Direction)
{
	static const int Major[7] = {0, 2, 4, 5, 7, 9, 11};
	const int Tonic = ((Fifths * 7) % 12 + 12) % 12;
	for (int d = 1; d < 4; ++d)
		if (std::find(Major, Major + 7, (((Pitch + d * Direction - Tonic) % 12) + 12) % 12) != Major + 7) return Pitch + d * Direction;
	return Pitch + 2 * Direction;
}
}

// --- The learned part ---------------------------------------------------------------------------------------------------

/** The model is several small networks side by side, so most of each matrix is empty. */
static void Reach(FModel::FLayer& L)
{
	L.Span.resize(L.In);
	for (int i = 0; i < L.In; ++i)
	{
		const float* W = &L.W[size_t(i) * L.Out];
		int From = 0, To = L.Out;
		while (From < To && W[From] == 0) ++From;
		while (To > From && W[To-1] == 0) --To;
		L.Span[i] = {From, To};
	}
}

bool FModel::Read(const std::vector<uint8_t>& Bytes)
{
	*this = {};
	size_t At = 0;
	bool bGood = true;
	const auto Int = [&]() { int32_t V = 0; if (At + 4 <= Bytes.size()) std::memcpy(&V, &Bytes[At], 4); else bGood = false; At += 4; return V; };
	const auto Floats = [&](std::vector<float>& Out, size_t N)
	{
		if (!bGood || N > (1u << 24) || At + N * 4 > Bytes.size()) { bGood = false; return; }
		Out.resize(N); if (N) std::memcpy(Out.data(), &Bytes[At], N * 4); At += N * 4;
	};
	const auto Layer = [&](FLayer& L) { L.In = Int(); L.Out = Int(); if (L.In < 1 || L.Out < 1 || L.In > 4096 || L.Out > 4096) { bGood = false; return; } Floats(L.W, size_t(L.In) * L.Out); Floats(L.B, L.Out); if (bGood) Reach(L); };
	if (Int() != 0x4d495650) return false;                 // "PVIM"
	const int Version = Int();
	if (Version != 1 && Version != 2) return false;
	bPedal = Version == 2;
	const int Name = Int();
	if (Name < 0 || Name > 256 || At + Name > Bytes.size()) return false;
	Release.assign(reinterpret_cast<const char*>(&Bytes[At]), Name); At += Name;
	EventInputs = Int(); NoteInputs = Int(); const int W = Int(); Blocks = Int();
	if (EventInputs != EventFeatures || NoteInputs != NoteFeatures || Blocks < 0 || Blocks > 16 || Int() != Traits) return false;
	std::vector<float> Z;
	Floats(EventMean, EventInputs); Floats(EventScale, EventInputs); Floats(NoteMean, NoteInputs); Floats(NoteScale, NoteInputs); Floats(TargetScale, 6); Floats(Z, Traits);
	Layer(Enter); Layer(EventOut); Layer(NoteHidden); Layer(NoteOut);
	Conv.resize(Blocks); Film.resize(Blocks); Mix.resize(Blocks);
	for (int b = 0; b < Blocks && bGood; ++b)
	{
		Layer(Conv[b]); Layer(Film[b]); Layer(Mix[b]);
		bGood &= Conv[b].In == W * 3 && Conv[b].Out == W && Film[b].In == Traits && Film[b].Out == W * 2 && Mix[b].In == W && Mix[b].Out == W;
	}
	bGood &= Enter.In == EventInputs && Enter.Out == W && EventOut.In == W && EventOut.Out == 3 && NoteHidden.In == W + NoteInputs + Traits && NoteOut.In == NoteHidden.Out && NoteOut.Out == 3;
	for (const auto* V : {&EventMean, &EventScale, &NoteMean, &NoteScale, &TargetScale, &Enter.W, &EventOut.W, &NoteHidden.W, &NoteOut.W})
		for (float F : *V) bGood &= std::isfinite(F);
	if (!bGood) { *this = {}; return false; }
	std::copy(Z.begin(), Z.end(), Average.begin());
	Width = W;
	return true;
}

static void Apply(const FModel::FLayer& L, const float* X, float* Y)
{
	for (int o = 0; o < L.Out; ++o) Y[o] = L.B[o];
	// Weights are stored by input, so that the inner loop runs along one row and vectorizes.
	for (int i = 0; i < L.In; ++i)
	{
		const float V = X[i];
		if (V == 0) continue;
		const float* W = &L.W[size_t(i) * L.Out];
		for (int o = L.Span[i].first, To = L.Span[i].second; o < To; ++o) Y[o] += V * W[o];
	}
}
static float Swish(float X) { return X / (1 + std::exp(-X)); }

void Predict(const FAnalysis& Score, const FModel& Model, const std::array<float, Traits>& Trait, std::vector<float>& EventsOut, std::vector<float>& NotesOut)
{
	const int N = int(Score.Events.size()), W = Model.Width;
	std::vector<float> H(size_t(N) * W), Y(size_t(N) * W), X(std::max({EventFeatures, W * 3, W + NoteFeatures + Traits})), T(W), F(W * 2);
	for (int e = 0; e < N; ++e)
	{
		for (int k = 0; k < EventFeatures; ++k) X[k] = float(Clip((Score.EventX[size_t(e) * EventFeatures + k] - Model.EventMean[k]) * Model.EventScale[k], -6, 6));
		Apply(Model.Enter, X.data(), &H[size_t(e) * W]);
	}
	for (int b = 0; b < Model.Blocks; ++b)
	{
		const int D = 1 << b;
		Apply(Model.Film[b], Trait.data(), F.data());
		for (int e = 0; e < N; ++e)
		{
			for (int k = 0; k < 3; ++k)
			{
				const int From = e + (k - 1) * D;
				// Pieces of a collection must not hear each other.
				const bool bInside = From >= 0 && From < N && Score.Events[From].Piece == Score.Events[e].Piece;
				if (bInside) std::copy_n(&H[size_t(From) * W], W, &X[k * W]); else std::fill_n(&X[k * W], W, 0.f);
			}
			Apply(Model.Conv[b], X.data(), T.data());
			for (int o = 0; o < W; ++o) T[o] = Swish(T[o] * (1 + F[o]) + F[W + o]);
			Apply(Model.Mix[b], T.data(), &Y[size_t(e) * W]);
		}
		for (size_t i = 0; i < H.size(); ++i) H[i] += Y[i];
	}
	EventsOut.assign(size_t(N) * 3, 0);
	for (int e = 0; e < N; ++e)
	{
		Apply(Model.EventOut, &H[size_t(e) * W], &EventsOut[size_t(e) * 3]);
		for (int k = 0; k < 3; ++k) EventsOut[size_t(e) * 3 + k] *= Model.TargetScale[k];
	}
	NotesOut.assign(Score.Notes.size() * 3, 0);
	std::vector<float> M(Model.NoteHidden.Out);
	for (size_t i = 0; i < Score.Notes.size(); ++i)
	{
		std::copy_n(&H[size_t(Score.Notes[i].Event) * W], W, X.data());
		for (int k = 0; k < NoteFeatures; ++k) X[W + k] = float(Clip((Score.NoteX[i * NoteFeatures + k] - Model.NoteMean[k]) * Model.NoteScale[k], -6, 6));
		std::copy_n(Trait.data(), Traits, &X[W + NoteFeatures]);
		Apply(Model.NoteHidden, X.data(), M.data());
		for (float& V : M) V = Swish(V);
		Apply(Model.NoteOut, M.data(), &NotesOut[i * 3]);
		for (int k = 0; k < 3; ++k) NotesOut[i * 3 + k] *= Model.TargetScale[3 + k];
	}
}

using FValues = std::shared_ptr<const std::pair<std::vector<float>, std::vector<float>>>;
static FValues Recall(const FAnalysis& Score, const FModel& Model, const std::array<float, Traits>& Trait)
{
	{
		std::lock_guard Lock(Score.Foresight->Guard);
		for (const auto& R : Score.Foresight->Rows) if (R.Model == &Model && R.Trait == Trait) return R.Values;
	}
	auto Made = std::make_shared<std::pair<std::vector<float>, std::vector<float>>>();
	Predict(Score, Model, Trait, Made->first, Made->second);
	std::lock_guard Lock(Score.Foresight->Guard);
	auto& Rows = Score.Foresight->Rows;
	if (Rows.size() >= 6) Rows.erase(Rows.begin());
	Rows.push_back({&Model, Trait, Made});
	return Made;
}

int ToneValue(int Knob, float Value)
{
	// The hall has its own resting place, 50.
	const int Rest = Knob == Reverb ? 50 : 64;
	return Rest + int(std::lround((Value < 0 && Knob == Reverb ? 50 : 127 - Rest) * Value / 100));
}

bool FProfile::Read(const std::string& Text)
{
	*this = {};
	std::istringstream In(Text);
	std::string Line;
	if (!std::getline(In, Line) || Line.rfind("pianoviz-profile\t1", 0) != 0) return false;
	while (std::getline(In, Line))
	{
		const size_t Tab = Line.find('\t');
		if (Tab == std::string::npos) continue;
		const std::string Kind = Line.substr(0, Tab);
		std::string Rest = Line.substr(Tab + 1);
		if (!Rest.empty() && Rest.back() == '\r') Rest.pop_back();
		if (Kind.size() == 1)
		{
			double V[5] = {};
			int Count = 0;
			for (const char* At = Rest.c_str(); Count < 5; ++Count)
			{
				char* Next = nullptr;
				V[Count] = std::strtod(At, &Next);
				if (Next == At) break;
				At = Next;
			}
			if (Kind == "t" && Count == 4) Curve.push_back({int(V[0]), float(V[1]), float(V[2]), float(V[3])});
			else if (Kind == "n" && Count == 5) Notes.push_back({int(V[0]), float(V[1]), int(V[2]), float(V[3]), float(V[4])});
			else if (Kind == "p" && Count == 3) Feet.push_back({int(V[0]), float(V[1]), float(V[2])});
			else if (Kind == "s" && Count == 3) Sound.push_back({float(V[0]), int(V[1]), float(V[2])});
		}
		else if (Kind == "id") Id = Rest;
		else if (Kind == "name") Name = Rest;
		else if (Kind == "score") Score = Rest;
		else if (Kind == "reading") Reading = Rest;
		else if (Kind == "bpm") BPM = std::atof(Rest.c_str());
		else if (Kind == "confidence") Confidence = float(std::atof(Rest.c_str()));
		else if (Kind == "traits") { std::istringstream Z(Rest); for (float& V : Trait) Z >> V; }
	}
	return !Id.empty();
}

// --- A performance ------------------------------------------------------------------------------------------------------

FPerformance Perform(const FAnalysis& A, const std::vector<FRegion>& Given, const FModel* Model, uint32_t Seed)
{
	FPerformance Out;
	const auto& Notes = A.Notes;
	const auto& Events = A.Events;
	const int Count = int(Events.size());
	if (!Count) return Out;
	std::vector<FRegion> Regions = Given;
	if (Regions.empty()) Regions.push_back({});
	for (auto& R : Regions) R.Style.Tidy();
	const auto RegionAt = [&](double Beat) { for (size_t i = Regions.size(); i-- > 0;) if (Beat > Regions[i].Start - Hair && Beat < Regions[i].End - Hair) return int(i); return 0; };
	std::vector<int> Where(Count);
	for (int e = 0; e < Count; ++e) Where[e] = RegionAt(Events[e].Beat);
	const auto Knob = [&](int e, EKnob K) { return Regions[Where[e]].Style.V[K]; };
	const auto Part = [&](int e, EKnob K) { return Regions[Where[e]].Style.V[K] / 100.f; };          // 1 is normal
	const auto Free = [&](int e, EKnob K) { return Part(e, K) * Part(e, Strength); };                 // also under the master control
	// Chance that is the same whenever the music is the same, or only in this place, or only in this take.
	const auto Chance = [&](int e, uint32_t Place, uint32_t Salt)
	{
		const float C = Part(e, Consistency), V = Part(e, Variation);
		const float Here = Bell(Seed, uint32_t(Events[e].Beat * 480) + Place, Salt), Always = Bell(1, uint32_t(Events[e].Beat * 480) + Place, Salt);
		const float Same = Bell(Seed, Events[e].Content + Place, Salt), Ever = Bell(1, Events[e].Content + Place, Salt);
		const float Cv = std::cos(V * 1.5708f), Sv = std::sin(V * 1.5708f), Norm = std::sqrt((1 - C) * (1 - C) + C * C);
		return ((1 - C) * (Here * Sv + Always * Cv) + C * (Same * Sv + Ever * Cv)) / Norm;
	};
	const auto Loose = [&](int e) { return std::min(2.5f, (100 - Knob(e, Precision)) / 40.f); };

	// --- What has been learned, and what a chosen recording does ---------------------------------------------------------
	std::vector<double> Slow(Count, 0), Loud(Count, 0), Foot(Count, .5), FootSure(Count, 0), RefSlow(Count, 0), RefLoud(Count, 0), RefFoot(Count, 0), FootKnown(Count, 0), Cover(Count, 0);
	std::vector<float> Weight(Notes.size(), 0), Offset(Notes.size(), 0), RefWeight(Notes.size(), 0), RefOffset(Notes.size(), 0), RefKnown(Notes.size(), 0);
	bool bModel = false;
	if (Model && Model->Ready())
		for (size_t r = 0; r < Regions.size(); ++r)
		{
			if (std::none_of(Where.begin(), Where.end(), [=](int W) { return W == int(r); }) || Regions[r].Style[Learned] <= 0) continue;
			std::array<float, Traits> Z = Model->Average;
			float Sum = 0;
			for (const auto& P : Regions[r].Profiles) if (P.Profile) Sum += std::max(0.f, P.Weight);
			if (Sum > 0)
			{
				Z = {};
				for (const auto& P : Regions[r].Profiles) if (P.Profile) for (int k = 0; k < Traits; ++k) Z[k] += P.Profile->Trait[k] * std::max(0.f, P.Weight) / Sum;
			}
			const auto Values = Recall(A, *Model, Z);
			bModel = true;
			for (int e = 0; e < Count; ++e) if (Where[e] == int(r))
			{
				Slow[e] = Values->first[size_t(e) * 3]; Loud[e] = Values->first[size_t(e) * 3 + 1];
				if (Model->bPedal) { Foot[e] = Clip(.5 + Values->first[size_t(e) * 3 + 2], 0, 1); FootSure[e] = 1; }
				for (int i = Events[e].First; i < Events[e].First + Events[e].Count; ++i) { Weight[i] = Values->second[size_t(i) * 3]; Offset[i] = Values->second[size_t(i) * 3 + 1]; }
			}
		}
	for (size_t r = 0; r < Regions.size(); ++r)
	{
		if (Regions[r].Style[Reference] <= 0) continue;
		for (const auto& Pick : Regions[r].Profiles)
		{
			if (!Pick.Profile || Pick.Weight <= 0 || Pick.Profile->Curve.empty() || A.Text.Score.Bars.empty()) continue;
			const auto& P = *Pick.Profile;
			std::unordered_map<int64_t, const FProfile::FTouch*> Table;
			const auto Key = [](int Bar, double Beat, int Pitch) { return (int64_t(Bar) * 4096 + std::lround(Beat * 24)) * 128 + Pitch; };
			for (const auto& N : P.Notes) Table[Key(N.Bar, N.Beat, N.Pitch)] = &N;
			std::unordered_map<int64_t, float> Feet;
			for (const auto& F : P.Feet) Feet[Key(F.Bar, F.Beat, 0)] = F.Down;
			for (int e = 0; e < Count; ++e)
			{
				if (Where[e] != int(r)) continue;
				const int Local = A.BarAt(Events[e].Beat), Printed = A.Text.Score.Bars[Local].Written, Bar = (Printed >= 0 ? Printed : Local) + A.FirstBar;
				const double In = Events[e].Beat - A.Text.Score.Bars[Local].Beat;
				auto It = std::lower_bound(P.Curve.begin(), P.Curve.end(), std::make_pair(Bar, In), [](const FProfile::FPoint& X, const std::pair<int, double>& Y) { return X.Bar != Y.first ? X.Bar < Y.first : X.Beat < Y.second - .13; });
				if (It == P.Curve.end() || It->Bar != Bar || std::abs(It->Beat - In) > .3) continue;
				Cover[e] += Pick.Weight; RefSlow[e] += Pick.Weight * It->Slow; RefLoud[e] += Pick.Weight * It->Level;
				if (const auto F = Feet.find(Key(It->Bar, It->Beat, 0)); F != Feet.end()) { RefFoot[e] += Pick.Weight * F->second; FootKnown[e] += Pick.Weight; }
				for (int i = Events[e].First; i < Events[e].First + Events[e].Count; ++i)
				{
					const auto Hit = Table.find(Key(Bar, In, Notes[i].Pitch));
					if (Hit != Table.end()) { RefKnown[i] += Pick.Weight; RefWeight[i] += Pick.Weight * Hit->second->Level; RefOffset[i] += Pick.Weight * Hit->second->Offset; }
				}
			}
		}
	}
	double Covered = 0;
	for (int e = 0; e < Count; ++e) if (Cover[e] > 0) { RefSlow[e] /= Cover[e]; RefLoud[e] /= Cover[e]; Covered += Events[e].Gap; }
	for (size_t i = 0; i < Notes.size(); ++i) if (RefKnown[i] > 0) { RefWeight[i] /= RefKnown[i]; RefOffset[i] /= RefKnown[i]; }
	Out.ReferenceShare = float(Covered / std::max(1., A.End));
	const auto Follow = [&](int e) { return Cover[e] > 0 ? Part(e, Reference) : 0.f; };
	for (int e = 0; e < Count; ++e)
	{
		FootSure[e] *= std::min(1.f, Part(e, Learned));
		if (FootKnown[e] <= 0) continue;
		const double F = std::min(1.f, Follow(e));
		Foot[e] += (RefFoot[e] / FootKnown[e] - Foot[e]) * F;
		FootSure[e] = std::max(FootSure[e], F);
	}

	// --- Time -------------------------------------------------------------------------------------------------------------
	const int Grid = int(std::ceil((A.End + 4) * Steps)) + 1;
	std::vector<double> Plain(Grid), Curve(Grid, 0), Extra(Grid, 0), Bound(Grid, 0);
	for (int i = 0; i < Grid; ++i) Plain[i] = A.Seconds(double(i + 1) / Steps) - A.Seconds(double(i) / Steps);
	const auto Cell = [&](double Beat) { return std::clamp(int(std::floor(Beat * Steps + 1e-6)), 0, Grid - 1); };
	std::vector<int> EventAt(Grid, 0);
	for (int e = 0, i = 0; i < Grid; ++i) { while (e + 1 < Count && Events[e+1].Beat <= (i + .5) / Steps) ++e; EventAt[i] = e; }
	for (int i = 0; i < Grid; ++i)
	{
		const auto& R = Regions[Where[EventAt[i]]];
		if (R.BPM > 0) { const int From = Cell(std::max(0., R.Start)); Plain[i] *= (60 / R.BPM) / std::max(1e-6, (A.Seconds((From + 1.) / Steps) - A.Seconds(double(From) / Steps)) * Steps); }
	}

	// The learned curve, one value for each attack, split into beat, bar and phrase.
	if (bModel)
	{
		std::vector<double> Raw(Grid);
		for (int i = 0; i < Grid; ++i) Raw[i] = Slow[EventAt[i]];
		for (size_t p = 0; p + 1 < A.Pieces.size(); ++p)
		{
			// Each piece is shaped around its own pulse, and none hears its neighbour.
			const int From = Cell(A.Pieces[p]), To = p + 2 < A.Pieces.size() ? Cell(A.Pieces[p+1]) : Grid;
			if (To <= From) continue;
			std::vector<double> Fine(Raw.begin() + From, Raw.begin() + To), Middle, Wide;
			Smooth(Fine, .22 * Steps);
			Middle = Fine; Smooth(Middle, 1.1 * Steps);
			Wide = Fine; Smooth(Wide, 4.5 * Steps);
			double Mean = 0;
			for (double V : Wide) Mean += V;
			Mean /= Wide.size();
			for (int i = From; i < To; ++i)
			{
				const int e = EventAt[i], k = i - From;
				const double Span = Knob(e, RubatoScale) / 100., Share = std::min(1.5f, Part(e, Learned));
				Curve[i] += Share * Free(e, Rubato) * ((Fine[k] - Middle[k]) * std::pow(3., -Span) + (Middle[k] - Wide[k]) + (Wide[k] - Mean) * std::pow(2.4, Span));
			}
		}
	}
	for (const auto& P : A.Phrases)
	{
		const double Span = P.End - P.Start, Size = Clip(Span / 12, .25, 1.);
		const int From = Cell(P.Start), To = Cell(P.End);
		for (int i = From; i < To; ++i)
		{
			const int e = EventAt[i];
			const double B = (i + .5) / Steps;
			const double X = B < P.Peak ? (P.Peak - B) / std::max(Hair, P.Peak - P.Start) : (B - P.Peak) / std::max(Hair, P.End - P.Peak);
			const double Rule = bModel ? std::max(.35, 1. - .65 * Part(e, Learned)) : 1.;
			Curve[i] += Rule * Free(e, Rubato) * std::pow(2., Knob(e, RubatoScale) / 100.) * .11 * Size * (X * X - .34) * (.6 + .4 * Part(e, Structure));
			// Forward motion leans on the way up. What it gains is given back after the high point.
			const double Rise = B < P.Peak ? std::sin(Pi * (1 - X)) : -.55 * std::sin(Pi * X);
			Curve[i] -= Free(e, Momentum) * .042 * Size * Rise + .02 * (Part(e, Momentum) - 1) * Part(e, Strength);
		}
	}
	for (size_t s = 0; s + 1 < A.Sections.size(); ++s)
	{
		const double Start = A.Sections[s], End = A.Sections[s+1], Span = End - Start;
		if (Span < 16) continue;
		for (int i = Cell(Start); i < Cell(End); ++i)
		{
			const double X = ((i + .5) / Steps - Start) / Span * 2 - 1;
			Curve[i] += Free(EventAt[i], Structure) * Free(EventAt[i], Rubato) * .035 * (X * X - .34);
		}
	}
	// Broader towards a cadence, and back to the pulse once it has arrived.
	const auto& Plan = *A.Harmony;
	const auto Hear = [&](int e, EKnob K) { return Free(e, HarmonicPhrasing) * Part(e, K); };
	std::vector<double> Slowed(Count, 0);
	for (const auto& B : Plan.Broad)
		for (int i = Cell(B.Start); i < Cell(B.End); ++i)
		{
			const double X = ((i + .5) / Steps - B.Start) / std::max(Hair, B.End - B.Start), V = Hear(EventAt[i], CadenceEmphasis) * B.Most * X * X;
			Curve[i] += V; Slowed[EventAt[i]] += V;
		}
	for (int i = 0; i < Grid; ++i)
	{
		const int e = EventAt[i];
		const float F = Free(e, Freedom) * std::min(1.f, Loose(e));
		if (F <= 0) continue;
		const uint32_t Own = Seed, Base = 1;
		const double B = double(i) / Steps, V = Part(e, Variation) * Pi / 2;
		const auto Wave = [&](uint32_t Salt, double Period) { return Drift(Own, Salt, B, Period) * std::sin(V) + Drift(Base, Salt, B, Period) * std::cos(V); };
		Curve[i] += F * (.075 * Wave(11, 9.3) + .03 * Wave(12, 2.1));
	}
	// Average out what the shapes above add, so that rubato borrows time and does not change the tempo.
	{
		for (size_t p = 0; p + 1 < A.Pieces.size(); ++p)
		{
			const int From = Cell(A.Pieces[p]), To = p + 2 < A.Pieces.size() ? Cell(A.Pieces[p+1]) : Cell(A.End);
			double Sum = 0, Time = 0;
			for (int i = From; i < To; ++i) { Sum += Curve[i] * Plain[i]; Time += Plain[i]; }
			if (Time > 0) for (int i = From; i < To; ++i) Curve[i] -= Sum / Time;
		}
	}
	for (int i = 0; i < Grid; ++i)
	{
		const double M = .3 * Part(EventAt[i], Elasticity);
		Curve[i] = M > 1e-6 ? M * std::tanh(Curve[i] / M) : 0;
	}
	// Written ritardandi, then cadences, breaths and holds. These really take time.
	std::vector<double> Ramped(Grid, 0);
	for (const auto& R : A.Text.Score.Ramps)
		for (int i = Cell(R.Start); i < Cell(R.End); ++i)
		{
			const double X = ((i + .5) / Steps - R.Start) / std::max(Hair, R.End - R.Start), V = -std::log(R.Ratio) * X * Part(EventAt[i], Markings);
			if (std::abs(V) > std::abs(Ramped[i])) Ramped[i] = V;
		}
	const auto ShapeEnding = [&](double End, double Length, double Ratio, EKnob K)
	{
		for (int i = Cell(std::max(0., End - Length)); i < std::min(Grid, Cell(End)); ++i)
		{
			const double X = 1 - (End - (i + .5) / Steps) / Length;
			// The pace of a runner coming to a stop, which is how listeners expect music to end.
			const double V = std::pow(1 + (std::pow(Ratio, 2.) - 1) * X, .5);
			Curve[i] += -std::log(std::max(.2, V)) * Free(EventAt[i], K) * (1 - .8 * std::min(1., std::abs(Ramped[i]) * 5));
		}
	};
	const auto BarLength = [&](double Beat) { const auto& B = A.Text.Score.Bars; return B.empty() ? 4. : std::max(1., B[A.BarAt(std::max(0., Beat - Hair))].Length); };
	if (A.Grid > .5)
	{
		for (size_t p = 1; p < A.Pieces.size(); ++p) ShapeEnding(A.Pieces[p], std::min(1.75 * BarLength(A.Pieces[p]), (A.Pieces[p] - A.Pieces[p-1]) * .25), .56, Cadence);
		for (size_t s = 1; s + 1 < A.Sections.size(); ++s)
			if (std::none_of(A.Pieces.begin(), A.Pieces.end(), [&](double P) { return std::abs(P - A.Sections[s]) < .1; }))
				ShapeEnding(A.Sections[s], std::min(BarLength(A.Sections[s]), (A.Sections[s] - A.Sections[s-1]) * .3), 1 - .17 * std::min(1.f, .5f + .5f * Regions[RegionAt(A.Sections[s] - .1)].Style[Structure] / 100), Cadence);
		for (size_t k = 1; k < A.Phrases.size(); ++k) ShapeEnding(A.Phrases[k].Start, std::min(1.5, (A.Phrases[k-1].End - A.Phrases[k-1].Start) * .3), bModel ? .95 : .9, Cadence);
	}
	for (size_t k = 1; k < A.Phrases.size(); ++k)
	{
		const int i = std::max(0, Cell(A.Phrases[k].Start) - 1), e = EventAt[i];
		Extra[i] += Free(e, Breath) * (.028 + .03 * Clip(A.Phrases[k].Strength / 2, 0, 1.5)) * A.Grid;
	}
	for (int e = 0; e < Count; ++e)
	{
		const auto& E = Events[e];
		bool bHold = false;
		double Longest = 0;
		for (int i = E.First; i < E.First + E.Count; ++i) { bHold |= (Notes[i].Marks & Fermata) != 0; Longest = std::max(Longest, Notes[i].Length); }
		const int Last = std::max(0, Cell(E.Beat + E.Gap) - 1);
		if (bHold)
		{
			const double Written = A.Seconds(E.Beat + std::min(Longest, E.Gap)) - A.Seconds(E.Beat);
			Extra[Last] += Clip(Written * .8, .45, 1.9) * Part(e, Hold);
		}
		if (E.bSilentAfter && e + 1 < Count)
		{
			const double Rest = A.Seconds(Events[e+1].Beat) - A.Seconds(std::min(Events[e+1].Beat, E.Beat + Longest));
			Extra[Last] += (Part(e, Pause) - 1) * std::min(Rest, 2.5) * .8;
		}
	}
	for (int e = 1; e < Count; ++e) if (Plan.Delay[e] > 0) Extra[std::max(0, Cell(Events[e].Beat) - 1)] += Plan.Delay[e] * Hear(e, CadenceEmphasis);
	std::vector<FGraceGroup> Small;
	std::vector<double> Runs;                      // where each long row of small notes begins, or -1
	{
		std::vector<FGraceNote> Graces;
		for (const auto& G : A.Graces) Graces.push_back({G.Part, G.Voice, G.Hand, G.GraceOrder, A.bPlayed ? 0 : A.Text.Score.Notes[G.Id].Bar, G.Beat, G.bGraceShared});
		Small = GroupGraces(Graces);
		// A long row is played in the time of its own bar. Where that is too short for fingers, the bar waits for it.
		for (const auto& G : Small)
		{
			Runs.push_back(A.bPlayed ? -1 : RunStart(A.Text.Score, Small, G));
			if (Runs.back() < 0) continue;
			const int From = Cell(Runs.back()), To = std::max(From + 1, Cell(G.Beat));
			const double Least = .048 / (Knob(EventAt[From], OrnamentSpeed) / 100), Short = G.Many() * Least - (A.Seconds(G.Beat) - A.Seconds(Runs.back()));
			if (Short > 0) for (int i = From; i < To; ++i) Extra[i] += Short / (To - From);
		}
		// Time that the score puts in for small notes stands just before their beat.
		for (const auto& G : Small) for (const auto& Place : G.Places)
			if (const float Beats = A.bPlayed ? 0 : A.Text.Score.Notes[A.Graces[Place[0]].Id].MakeTime; Beats > 0 && G.Beat > Hair)
				Extra[std::max(0, Cell(G.Beat) - 1)] += Beats * (A.Seconds(G.Beat) - A.Seconds(std::max(0., G.Beat - .5))) / std::min(.5, G.Beat);
	}
	for (size_t p = 1; p + 1 < A.Pieces.size(); ++p)
	{
		// One piece ends, the hall falls silent, the next begins.
		const int i = std::max(0, Cell(A.Pieces[p]) - 1);
		Extra[i] = 2.2 * Part(EventAt[i], Pause);
		Bound[i] = 1;
	}
	std::vector<double> Clock(Grid + 1, 0);
	for (int i = 0; i < Grid; ++i)
	{
		const int e = EventAt[i];
		double Time = Plain[i] * std::exp(Clip((Curve[i] + Ramped[i]) * (.35 + .65 * A.Grid), -.9, 1.5));
		double More = std::max(Extra[i], -.8 * Time);
		if (const float F = Follow(e); F > 0)
		{
			// The recording knows its own pauses and ritardandi.
			Time = std::exp(std::log(Time) * (1 - F) + (RefSlow[e] - std::log(double(Steps))) * F);
			More *= Bound[i] > 0 ? 1 : 1 - F;
		}
		Clock[i+1] = Clock[i] + std::max(1e-7, Time + More);
	}
	const auto At = [&](double Beat)
	{
		const double X = Clip(Beat * Steps, 0, Grid - 1e-6);
		const int i = int(X);
		// Inside a cell, follow the written clock, so that a tempo change between grid lines stays where it is.
		const double From = A.Seconds(double(i) / Steps), Full = A.Seconds(double(i + 1) / Steps) - From;
		return Clock[i] + (Clock[i+1] - Clock[i]) * (Full > 0 ? (A.Seconds(X / Steps) - From) / Full : X - i);
	};

	// Hands and feet leave the keyboard for most of the silence between two pieces.
	const auto Quit = [&](int e)
	{
		const size_t p = size_t(std::max(0, Events[e].Piece)) + 1;
		if (p + 1 >= A.Pieces.size()) return 1e18;
		return At(A.Pieces[p]) - .04 - .6 * std::max(0., Extra[std::max(0, Cell(A.Pieces[p]) - 1)]);
	};

	// --- Levels ------------------------------------------------------------------------------------------------------------
	const auto& Written = *A.Levels;
	std::vector<double> Center(Regions.size(), 4);
	for (size_t r = 0; r < Regions.size(); ++r)
	{
		std::vector<float> All;
		for (int e = 0; e < Count; ++e) if (Where[e] == int(r)) All.push_back(Events[e].Written);
		if (All.empty()) continue;
		std::nth_element(All.begin(), All.begin() + All.size() / 2, All.end());
		Center[r] = Clip(All[All.size() / 2], 2.5, 5.);
	}
	std::vector<double> Calm = Loud;
	if (bModel)
	{
		for (size_t p = 0; p + 1 < A.Pieces.size(); ++p)
		{
			int From = 0; while (From < Count && Events[From].Piece < int(p)) ++From;
			int To = From; double Sum = 0, Beats = 0;
			while (To < Count && Events[To].Piece == int(p)) { Sum += Loud[To] * Events[To].Gap; Beats += Events[To].Gap; ++To; }
			for (int e = From; e < To; ++e) Loud[e] = (Loud[e] - Sum / std::max(Hair, Beats)) / 13.4;
			std::vector<double> Slice(Loud.begin() + From, Loud.begin() + To);
			Smooth(Slice, std::max(1., 4. * (To - From) / std::max(1., Beats)));
			std::copy(Slice.begin(), Slice.end(), Calm.begin() + From);
		}
	}
	struct FPlay { double On = 0, Off = 0; float Level = 4; };
	std::vector<FPlay> Plays(Notes.size());
	std::vector<double> Heard(Count, 0);            // overall level of each attack, for the pedals
	int Seen = 0;
	std::map<uint32_t, int> Times;
	for (int e = 0; e < Count; ++e)
	{
		const auto& E = Events[e];
		const FStyle& S = Regions[Where[e]].Style;
		const float Expr = Part(e, Strength), Share = bModel ? std::min(1.5f, Part(e, Learned)) : 0.f, Ref = Follow(e), Rule = std::max(0.f, 1 - Share);
		const auto& P = A.Phrases[E.Phrase];
		const FBar Bar = A.Text.Score.Bars.empty() ? FBar{std::floor(E.Beat / 4 + Hair) * 4} : A.Text.Score.Bars[A.BarAt(E.Beat)];
		if (e == 0 || E.Content != Events[e-1].Content) Seen = Times[E.Content]++;
		const double Room = (E.Gap > 0 ? At(E.Beat + E.Gap) - At(E.Beat) : .5), Behind = e ? At(E.Beat) - At(Events[e-1].Beat) : 1.;
		const double Size = Clip((P.End - P.Start) / 10, .35, 1.);
		const double In = E.Beat - Bar.Beat, Unit = 4. / std::max(1, Bar.BeatType);
		const float Beat = In < Hair ? .17f : std::abs(std::remainder(In, Unit)) < Hair ? .02f : -.07f;
		const double Most = std::min(.05, .3 * std::min(Room, Behind));

		// Both hands move together, then each a little on its own.
		const float Common = Chance(e, 0, 21) * .006f * Loose(e) * Expr;
		float Hand[2] = {0, 0};
		const float Float = Free(e, Hands);
		Hand[0] = Float * (.009f * Drift(Seed, 31, E.Beat, 5.3) * Loose(e) + .012f * Drift(1, 32, E.Beat, 9.1));
		Hand[1] = Float * .006f * Drift(Seed, 33, E.Beat, 4.1) * Loose(e);

		for (int i = E.First; i < E.First + E.Count; ++i)
		{
			const auto& N = Notes[i];
			const bool bSolo = E.Count == 1;
			// Level: the page, the phrase, the voice, the finger.
			double Macro = A.bPlayed ? (N.Velocity - 22) / 13.4 : Written.At(N.Hand, E.Beat, S[Crescendo] / 100);
			const double Middle = A.bPlayed ? 4 : Center[Where[e]];
			const double Page = std::min(1.f, Part(e, Markings));
			if (!A.bPlayed)
			{
				// Pianists take printed dynamics as advice: on works the model had not heard, a printed step was worth about a
				// third of a learned one. Where the page says little, the learned loud and soft passages speak for it.
				const double Trust = Written.bAny ? .56 : .78;
				Macro = Middle + (Macro - Middle) * Page * (Part(e, Markings) > 1 ? Part(e, Markings) : 1) * (1 - Trust * std::min(1.f, Share)) + Calm[e] * Trust * 1.1 * Share * Expr;
				Macro = Middle + (Macro - Middle) * S[Range] / 100;
			}
			else Macro = Middle + (Macro - Middle) * S[Range] / 100;
			double Shape = 0;
			Shape += Part(e, PhraseShape) * (.62 * Size * (E.Arch - .45) * (.45 + .55 * Rule) * (.7 + .3 * Part(e, Structure)) + (bModel ? .3 * Share * Calm[e] : 0));
			Shape += Part(e, Contrast) * (Beat * Part(e, Accents) + (bModel ? .95 * Share * (Loud[e] - Calm[e]) : 0));
			Shape += Part(e, Freedom) * .22 * Drift(Seed, 41, E.Beat, 6.7) * std::min(1.f, Loose(e));
			// Balance between voices.
			const int Mates = std::min(N.Together - 1, 4);
			double Voice = bSolo && !N.bMelody ? -.1 : N.bMelody ? .32 + .05 * Mates : N.bBass ? .02 : -.34 - .06 * Mates;
			if (bModel) Voice = Voice * (.35 + .65 * Rule) + Share * Clip(Weight[i] / 13.4, -1.6, 1.6);
			if (N.bMelody) Voice += .85 * (Part(e, Melody) - 1);
			else
			{
				if (N.bBass) Voice += .95 * (Part(e, Bass) - 1);
				else Voice += .85 * (Part(e, Inner) - 1);
				Voice -= .75 * (Part(e, Softness) - 1);
			}
			if (N.Together > 1) Voice += (N.Rank - .5) * (.18 + .55 * (Part(e, Voicing) - 1));
			if (N.bRepeat) Voice += Part(e, Repeats) * (-.08 + .13 * ((int(std::lround(E.Beat * 4)) & 1) ? -1 : 1));
			if (Seen > 0) Voice += Part(e, Repeats) * ((Seen & 1) ? -.12 : .06);
			// Written signs. Under a slur an accent leans instead of striking.
			double Mark = 0;
			const double Lean = N.Slur >= 0 && !N.bSlurEnd ? .65 : 1.;
			if (N.Marks & Accent) Mark = std::max(Mark, 1.05 * Lean);
			if (N.Marks & Marcato) Mark = std::max(Mark, 1.35 * Lean);
			if (N.Marks & Sforzando) Mark = std::max(Mark, 1.5);
			if (N.Marks & Tenuto) Mark = std::max(Mark, .25);
			Mark *= Part(e, Accents) * Part(e, Markings) * (N.bMelody ? 1 : .8);
			double Finger = Part(e, Touch) * .11 * Chance(e, uint32_t(N.Pitch), 51) * std::min(1.6f, Loose(e) + .15f);
			double Level = Macro + Expr * (Clip(Shape, -2.2, 2.2) + Clip(Voice, -2.6, 2.6)) * (A.bPlayed ? .35 + .65 * A.Grid : 1) + Mark + Expr * Finger;
			if (Ref > 0)
			{
				const double Theirs = Middle + (RefLoud[e] + (RefKnown[i] > 0 ? RefWeight[i] : Weight[i])) / 13.4;
				Level += (Theirs * (S[Range] / 100) + Middle * (1 - S[Range] / 100) - Level) * Ref;
			}
			if (const float H = Free(e, HarmonicPhrasing); H > 0)
			{
				// Eight steps of velocity at most, and less where a recording is being followed.
				const double Tension_ = Plan.Pull[e] * Hear(e, TensionShape), Cadence_ = Plan.Gesture[e] * Hear(e, CadenceEmphasis), Voice_ = Plan.Lean[i] * Hear(e, HarmonicVoicing);
				const double Sum = Tension_ + Cadence_ + Voice_, More = Clip(Sum, -.6, .6) * (1 - std::min(1.f, Ref));
				const double Share_ = std::abs(Sum) > 1e-9 ? More / Sum * 13.4 : 0;
				Level += More;
				Out.Reasons.push_back({N.Id, e, float(Tension_ * Share_), float(Cadence_ * Share_), float(Voice_ * Share_), float(Level), float(At(E.Beat)), float(Slowed[e] / std::max(1., E.Gap * Steps))});
			}
			Plays[i].Level = float(Level);
			Heard[e] = std::max(Heard[e], Level);

			// Time within the moment.
			double Shift = Common + Hand[N.Hand];
			if (bModel && !A.bPlayed) Shift += Free(e, Micro) * Share * std::min(1.f, Loose(e)) * Clip(Offset[i], -.03, .03);
			Shift += Free(e, Micro) * .0022 * Chance(e, uint32_t(N.Pitch), 61) * Loose(e);
			if (!bSolo)
			{
				if (N.bMelody) Shift -= Knob(e, MelodyLead) / 1000 * Expr * A.Grid;
				const double Up = double(i - E.First) / (E.Count - 1);
				Shift += Knob(e, ChordSpread) / 1000 * std::min(1.f, Expr) * (Up - .5) * A.Grid;
			}
			if (Ref > 0) Shift = Shift * (1 - Ref) + (RefKnown[i] > 0 ? Clip(RefOffset[i], -.045, .045) : 0) * Ref;
			Plays[i].On = At(A.bPlayed ? N.Beat : E.Beat) + Clip(Shift, -Most, Most);

			// Length. The written note is a slot. How much of it sounds depends on touch.
			const double Whole = At(E.Beat + N.Length) - At(E.Beat);
			const bool bShort = (N.Marks & (Staccato | Staccatissimo)) != 0, bUnder = N.Slur >= 0 && !N.bSlurEnd;
			const double Join = Part(e, Legato);
			double Sound;
			if (A.bPlayed)
			{
				Sound = Whole * (1 + .28 * (Join - 1));
			}
			else if (bShort)
			{
				const double Base = N.Marks & Tenuto ? .74 : N.Slur >= 0 ? .66 : N.Marks & Staccatissimo ? .32 : .48;
				const double T = Part(e, Shortness);
				const double Ratio = T <= 1 ? 1 + (Base - 1) * T * std::min(1., Page + .2) : Base * std::pow(.45, T - 1);
				Sound = Clip(Whole * Ratio, std::min(.05, Whole), T < 1 ? 9. : N.Marks & Tenuto ? 1.2 : .42);
			}
			else
			{
				double Ratio = bUnder ? 1. : N.bSlurEnd ? .87 : .9;
				if (N.Marks & Tenuto) Ratio = std::max(Ratio, .98);
				if (N.Marks & Marcato) Ratio = std::min(Ratio, .82);
				Ratio = Join <= 1 ? Ratio * (.45 + .55 * Join) : Ratio + (1.02 - Ratio) * (Join - 1);
				Sound = Whole * Ratio;
				if (Join >= .95) Sound = std::max(Sound, Whole - .11);
				if (bUnder || Join > 1.3) Sound += Knob(e, Overlap) / 1000 * std::min(1., Join);
			}
			Sound = Sound * (1 + Knob(e, NoteLength) / 100) + Knob(e, Release) / 1000;
			Sound += .012 * Chance(e, uint32_t(N.Pitch), 71) * Loose(e) * Expr * (A.bPlayed ? 0 : 1);
			// A breath is also heard as silence before the next phrase.
			if (E.Phrase + 1 < int(A.Phrases.size()) && E.Beat + N.Length > P.End - .1 && E.Beat + N.Length < P.End + .1)
				Sound = std::min(Sound, std::max(Whole * .4, Whole - Knob(e, PhraseGap) / 1000));
			Plays[i].Off = Plays[i].On + std::max(.03, Sound);
			Plays[i].Off = std::max(Plays[i].On + .05, std::min(Plays[i].Off, Quit(e)));
		}
	}

	// --- Rolled chords ------------------------------------------------------------------------------------------------------
	for (int e = 0; e < Count; ++e)
	{
		const auto& E = Events[e];
		if (E.Count < 2 || A.bPlayed) continue;
		std::vector<int> Roll;
		bool bDown = false, bAsked = false;
		for (int i = E.First; i < E.First + E.Count; ++i) if (Notes[i].Marks & (Arpeggio | ArpeggioDown)) { Roll.push_back(i); bAsked = true; bDown |= (Notes[i].Marks & ArpeggioDown) != 0; }
		const double Room = At(E.Beat + E.Gap) - At(E.Beat);
		if (!bAsked && Knob(e, Rolling) > 0 && Room > .28)
		{
			// Wide chords, long chords and beginnings of phrases ask for it most.
			for (int H = 0; H < 2; ++H)
			{
				int Low = -1, High = -1, Mine = 0;
				for (int i = E.First; i < E.First + E.Count; ++i) if (Notes[i].Hand == H) { if (Low < 0) Low = i; High = i; ++Mine; }
				if (Mine < 3 && (Mine < 2 || Notes[High].Pitch - Notes[Low].Pitch < 13)) continue;
				const double Want = .35 + .05 * (Notes[High].Pitch - Notes[Low].Pitch - 9) + .5 * Clip(Room - .4, 0, 1) + (std::abs(E.Beat - A.Phrases[E.Phrase].Start) < .1 ? .35 : 0) - (Notes[Low].Marks & (Staccato | Staccatissimo | Marcato) ? 1 : 0);
				if (Uni(Hash(Part(e, Variation) > .5 ? Seed : 1, uint32_t(E.Beat * 480), 81 + H)) < Part(e, Rolling) * Part(e, Strength) * Clip(Want, 0, 1.6))
					for (int i = Low; i <= High; ++i) if (Notes[i].Hand == H) Roll.push_back(i);
			}
		}
		if (Roll.size() < 2) continue;
		++Out.Rolls;
		std::sort(Roll.begin(), Roll.end(), [&](int X, int Y) { return bDown ? Notes[X].Pitch > Notes[Y].Pitch : Notes[X].Pitch < Notes[Y].Pitch; });
		const double Step = std::min(.043 / (Knob(e, OrnamentSpeed) / 100), Room * .5 / Roll.size());
		double T = At(E.Beat) - Step * (Roll.size() - 1) * .4;
		if (e) T = std::max(T, std::min(At(E.Beat), At(Events[e-1].Beat) + .06));
		for (size_t k = 0; k < Roll.size(); ++k)
		{
			Plays[Roll[k]].On = T;
			Plays[Roll[k]].Off = std::max(Plays[Roll[k]].Off, T + .06);
			Plays[Roll[k]].Level += .3f * k / (Roll.size() - 1) - .15f;
			T += Step * (1.12 - .24 * k / Roll.size());
		}
	}

	// --- Ornaments -------------------------------------------------------------------------------------------------------------
	std::vector<FStroke> Strokes;
	Strokes.reserve(Notes.size() + 64);
	const auto ChannelOf = [&](int Part) { return A.bPlayed ? Part : ChannelFor(Part); };
	std::vector<double> Slot(Notes.size());         // where each note would stand without expression
	for (size_t i = 0; i < Notes.size(); ++i) Slot[i] = At(Notes[i].Beat);
	struct FDoor { int Part, Voice; double Beat, Time; };
	std::vector<FDoor> Doors;                       // where small notes begin. What sounds before them has to be over
	for (const auto& G : Small)
	{
		const auto& Lead = A.Graces[G.Places[0][0]];
		const auto It = std::lower_bound(Events.begin(), Events.end(), G.Beat - Hair, [](const FEventInfo& X, double B) { return X.Beat < B; });
		const int e = It == Events.end() ? Count - 1 : int(It - Events.begin());
		const bool bHere = std::abs(Events[e].Beat - G.Beat) < 2 * Hair;
		const double Moment = At(G.Beat);
		// The main note is in their own voice. Where a page names voices differently, any note of that hand stands in for it.
		const auto Voice = [&](int i) { return Notes[i].Part == G.Part && Notes[i].Voice == Lead.Voice; };
		const auto Hand = [&](int i) { return Notes[i].Part == G.Part && Notes[i].Hand == G.Hand; };
		const auto Find = [&](int k, const auto& Mine) { std::vector<int> Out_; for (int i = Events[k].First; i < Events[k].First + Events[k].Count; ++i) if (Mine(i)) Out_.push_back(i); return Out_; };
		std::vector<int> Mains, Last;
		if (bHere) { Mains = Find(e, Voice); if (Mains.empty()) Mains = Find(e, Hand); }
		const int Back = Events[e].Beat < G.Beat - Hair ? e : e - 1;
		for (int k = Back; k >= 0 && k > Back - 12 && Last.empty(); --k) Last = Find(k, Voice);
		for (int k = Back; k >= 0 && k > Back - 12 && Last.empty(); --k) Last = Find(k, Hand);
		FGraceRoom Room;
		Room.Usual = .072 / (Knob(e, OrnamentSpeed) / 100);
		Room.Late = Mains.empty() ? 0 : Part(e, GraceTime);
		if (!Last.empty()) Room.Before = std::max(.01, Moment - Slot[Last[0]]);
		float Level = Mains.empty() ? (Last.empty() ? 4.f : Plays[Last[0]].Level) : Plays[Mains.back()].Level;
		double Base = Moment;
		if (!Mains.empty())
		{
			double Next = At(Notes[Mains[0]].Beat + Notes[Mains[0]].Length);
			for (int k = e + 1; k < Count && At(Events[k].Beat) < Next; ++k) if (!Find(k, Voice).empty()) Next = At(Events[k].Beat);
			Room.After = Next - Moment;
			double Sooner = 1e9;
			for (int i : Mains) Sooner = std::min(Sooner, Plays[i].On);
			Base = Sooner;
		}
		else if (e + 1 <= Count) Room.After = std::max(.02, At(Events[e].Beat + Events[e].Gap) - Moment);
		if (!A.bPlayed)
		{
			const auto& Page = A.Text.Score.Notes;
			double Early = -1, Later = -1;
			for (const auto& Place : G.Places)
			{
				const FNote& N = Page[A.Graces[Place[0]].Id];
				if (N.StealBefore >= 0 && !Last.empty()) Early = std::max(0., Early) + N.StealBefore * (At(Notes[Last[0]].Beat + Notes[Last[0]].Length) - Slot[Last[0]]);
				if (N.StealAfter >= 0 && !Mains.empty()) Later = std::max(0., Later) + N.StealAfter * (At(G.Beat + Notes[Mains[0]].Length) - Moment);
				if (N.MakeTime > 0) Early = std::max(0., Early) + N.MakeTime * (A.Seconds(G.Beat + .5) - A.Seconds(std::max(0., G.Beat - .5))) / (.5 + std::min(.5, G.Beat));
			}
			Room.Previous = Early; Room.Following = Later;
			if (Early < 0 && Later < 0 && G.Many() == 1 && G.Places[0].size() == 1 && Mains.size() == 1)
				if (const double Beats = LongAppoggiatura(Page[Lead.Id], Page[Notes[Mains[0]].Id]) * Part(e, Appoggiatura); Beats > 0)
					Room.Lean = std::max(0., At(G.Beat + Beats) - Moment);
			if (Room.Lean <= Room.Usual) Room.Lean = 0;
		}
		FGraceTiming T = FitGraces(Room, G.Many());
		const double Run = Room.Previous < 0 && Room.Following < 0 ? Runs[&G - Small.data()] : -1;
		if (Run >= 0)
		{
			T.Each = std::min(1.6 * Room.Usual, (Moment - At(Run)) / G.Many());
			T.First = Moment - T.Each * G.Many() - Base;
			T.Main = 0;
		}
		// The note before may come late by expression, or wait for small notes of its own.
		if (!Last.empty())
		{
			double Later = 0;
			for (int i : Last) Later = std::max(Later, Plays[i].On);
			if (Run < 0) HoldBack(T, Later + .25 * Room.Before - Base, Room.After, G.Many());
			if (Later + .02 < Base + T.First) for (int i : Last) Plays[i].Off = std::max(Plays[i].On + .02, std::min(Plays[i].Off, Base + T.First + .03));
		}
		Doors.push_back({G.Part, Lead.Voice, G.Beat, Base + T.First});
		for (int k = 0; k < G.Many(); ++k)
			for (const int g : G.Places[k])
			{
				const double On = Base + T.First + k * T.Each;
				Strokes.push_back({On, On + T.Each * (Room.Lean > 0 ? 1.02 : 1.05), A.Graces[g].Pitch, Level + (Room.Lean > 0 ? .1f : -.5f) + Knob(e, OrnamentLevel) / 100, ChannelOf(G.Part), A.Graces[g].Id, e, Moment + T.First + k * T.Each});
			}
		// On the beat, the main note waits until its grace notes are over.
		if (T.Main > 0) for (int i : Mains)
		{
			Plays[i].On += T.Main; Slot[i] += T.Main;
			Plays[i].Off = std::max(Plays[i].Off, Plays[i].On + .05);
			if (Room.Lean > 0) Plays[i].Level -= .35f;
		}
	}
	for (int i = 0; i < int(Notes.size()); ++i)
	{
		const auto& N = Notes[i];
		FPlay Play = Plays[i];
		const bool bSign = (N.Marks & (Trill | Mordent | InvertedMordent | Turn)) != 0;
		// An ornament stays inside its own note, or its last stroke would take the key from the next one.
		double End = At(N.Beat + N.Length);
		if (bSign || N.Tremolo > 0)
		{
			End -= std::min(.045, .15 * (End - Slot[i]));
			for (const auto& D : Doors) if (D.Part == N.Part && D.Voice == N.Voice && D.Beat > N.Beat + Hair && D.Beat < N.Beat + N.Length + Hair) End = std::min(End, D.Time);
			Play.Off = std::max(Play.On + .05, std::min(Play.Off, End));
		}
		const int e = N.Event, Fifths = A.Text.Score.Bars.empty() ? 0 : A.Text.Score.Bars[A.BarAt(N.Beat)].Fifths;
		const double Length = Play.Off - Play.On, Speed = Knob(e, OrnamentSpeed) / 100;
		const float Extra_ = Knob(e, OrnamentLevel) / 100;
		bool bFirst = true;
		const auto Put = [&](double On, double Off, int Pitch, float Level)
		{
			Strokes.push_back({On, Off, Pitch, Level, ChannelOf(N.Part), N.Id, e, Slot[i] + On - Play.On, bFirst && Pitch == N.Pitch ? N.Beat : -1.});
			bFirst = false;
		};
		const int Above = Neighbour(N.Pitch, Fifths, 1), Below = Neighbour(N.Pitch, Fifths, -1);
		bool bDone = false;
		if ((N.Marks & Trill) && Length > .18)
		{
			double T = Play.On, Step = .098 / Speed;
			std::vector<double> Starts;
			while (T < Play.Off - .05) { Starts.push_back(T); T += Step * (1 + .06 * Bell(Seed, uint32_t(N.Id), uint32_t(Starts.size())) * Loose(e)); Step = std::max(.071 / Speed, Step * .93); }
			if (Starts.size() % 2 == 0 && Starts.size() > 1) Starts.pop_back();
			bDone = Starts.size() > 2;
			if (bDone) for (size_t k = 0; k < Starts.size(); ++k)
				Put(Starts[k], k + 1 < Starts.size() ? Starts[k+1] : Play.Off, k % 2 ? Above : N.Pitch, Play.Level - (k ? .45f - Extra_ : 0) + .3f * k / Starts.size());
		}
		else if (!(N.Marks & Trill) && (N.Marks & (Mordent | InvertedMordent)) && Length > .15)
		{
			const double Step = std::min(.068 / Speed, Length / 4);
			Put(Play.On, Play.On + Step, N.Pitch, Play.Level + Extra_ * .5f);
			Put(Play.On + Step, Play.On + 2 * Step, N.Marks & Mordent ? Below : Above, Play.Level - .35f + Extra_);
			Put(Play.On + 2 * Step, Play.Off, N.Pitch, Play.Level - .05f);
			bDone = true;
		}
		else if (!(N.Marks & (Trill | Mordent | InvertedMordent)) && (N.Marks & Turn) && Length > .24)
		{
			// Printed after its note, the turn leads into the next one.
			const bool bLate = (N.Marks & DelayedTurn) != 0, bBelow = (N.Marks & InvertedTurn) != 0;
			const double Step = std::min(.085 / Speed, Length / (bLate ? 8 : 5)), From = bLate ? Play.Off - 4 * Step : Play.On;
			const int Order[4] = {bBelow ? Below : Above, N.Pitch, bBelow ? Above : Below, N.Pitch};
			if (bLate) Put(Play.On, From, N.Pitch, Play.Level);
			for (int k = 0; k < 4; ++k) Put(From + k * Step, k == 3 ? Play.Off : From + (k + 1) * Step, Order[k], Play.Level - (k || bLate ? .25f : 0) + Extra_ * .6f);
			bDone = true;
		}
		else if (!bSign && N.Tremolo > 0)
		{
			const double Whole = End - Play.On;
			const int Many = TremoloCount(N.Tremolo, N.Length, (At(N.Beat + N.Length) - At(N.Beat)) / N.Length);
			if (Whole > Many * .02) for (int k = 0; k < Many; ++k) { Put(Play.On + k * Whole / Many, Play.On + (k + .85) * Whole / Many, N.Pitch, Play.Level - (k % 2 ? .22f : .05f)); bDone = true; }
		}
		// Too short for its usual speed, the sign takes the whole written note. A dot shortens the last stroke only.
		if (!bDone && bSign)
		{
			FNote Sign;
			Sign.Pitch = N.Pitch; Sign.Marks = N.Marks;
			const auto Signs = Squeeze(Sign, Play.On, End - Play.On, Above, Below);
			for (const auto& S : Signs) Put(S.On, S.Off, S.Pitch, Play.Level + (S.Index ? Extra_ - .25f : Extra_ * .5f));
			bDone = !Signs.empty();
			if (!bDone) Out.Plain.push_back(N.Id);
		}
		if (!bDone) Put(Play.On, Play.Off, N.Pitch, Play.Level);
	}

	// A key must come up before it can be struck again.
	Out.Same = A.Same;
	Strokes = Separate(std::move(Strokes), [&](const FStroke& Now, double Gap)
	{
		// A MIDI file brings its own lengths, and without expression it keeps them.
		const double Air = std::min<double>(Knob(Now.Event, RepeatGap) / 1000, Gap * (.1 + .24 * Knob(Now.Event, RepeatGap) / 90));
		return Air * (A.bPlayed ? std::min(1.f, Part(Now.Event, Strength)) : 1.f);
	}, A.bPlayed, &Out.Same);

	// --- Pedal ------------------------------------------------------------------------------------------------------------------
	std::vector<FEvent> Control;
	std::vector<int> Channels;
	for (const auto& S : Strokes) if (std::find(Channels.begin(), Channels.end(), S.Channel) == Channels.end()) Channels.push_back(S.Channel);
	const auto Send = [&](double T, int CC, int Value, int Only = -1) { for (int C : Channels) if (Only < 0 || C == Only) Control.push_back({T, uint8_t(0xB0 | C), uint8_t(CC), uint8_t(std::clamp(Value, 0, 127)), -1}); };
	const bool bOwnPedal = std::any_of(A.Controllers.begin(), A.Controllers.end(), [](const FEvent& E) { return (E.Status & 0xf0) == 0xb0 && E.Data1 == 64 && E.Data2 > 0; });
	if (!bOwnPedal && (!A.bPlayed || A.Grid > .75f))
	{
		std::vector<double> Asked;
		for (const auto& P : A.Text.Score.Pedals) if (P.bDown) Asked.push_back(P.Beat);
		std::sort(Asked.begin(), Asked.end());
		struct FFoot { double On, Off; int Event; float Depth; bool bJoin; double Next; };
		std::vector<FFoot> Feet;
		int First = 0, Bass = 999, LastBar = -1;
		const auto Finish = [&](int From, int To)
		{
			const double Length = Knob(From, PedalLength) / 100., Deep = Knob(From, PedalDepth) / 100. * std::min(1.f, .3f + .7f * Part(From, Strength));
			if (Length < .03 || Deep < .05) return;
			int Dots = 0, All = 0, Fast = 0;
			double Last = 0, Long = 0;
			for (int k = From; k < To; ++k) for (int i = Events[k].First; i < Events[k].First + Events[k].Count; ++i)
			{
				++All; Dots += (Notes[i].Marks & (Staccato | Staccatissimo)) && Notes[i].Slur < 0;
				Last = std::max(Last, Notes[i].Beat + Notes[i].Length); Fast += Notes[i].Pitch < 52 && Notes[i].Length < .3; Long = std::max(Long, Notes[i].Length);
			}
			const bool bAsked = std::any_of(Asked.begin(), Asked.end(), [&](double B) { return B > Events[From].Beat - .3 && B < Events[To-1].Beat + .3; }) && Knob(From, Markings) > 20;
			// What is heard in a recording that is being followed comes before the signs on the page.
			double Heard = 0;
			for (int k = From; k < To; ++k) Heard += FootKnown[k] > 0 ? std::min(1.f, Follow(k)) / (To - From) : 0;
			if (Heard < .5 && !bAsked && Dots * 5 > All * 3) return;
			const double Next = To < Count ? Events[To].Beat : A.End, End = std::min(Next, std::max(Last, Events[From].Beat + .25));
			const double Thick = double(Fast) / All + .1 * std::max(0., All / std::max(.25, Next - Events[From].Beat) - 8);
			// How long pianists keep the foot down here, as heard in recordings with the room taken out. Without a model the harmony decides alone.
			// The judge of those recordings never quite reaches either end: no pedal at all is heard as an eighth.
			const auto Span = [&](int a, int b) { return At(b < To ? Events[b].Beat : std::max(End, Events[a].Beat + .1)) - At(Events[a].Beat); };
			const double Whole = Span(From, To);
			double Share = 0;
			for (int k = From; k < To; ++k) Share += Span(k, k + 1) * (1 + (Clip((Foot[k] - .12) / .74, 0, 1) - 1) * FootSure[k]) / std::max(1e-6, Whole);
			if (bAsked && Heard < .5) Share = 1;
			Share = Length > .92 ? Share + (1 - Share) * (Length - .92) / .08 : Share * Length / .92;
			std::vector<char> Pressed(To - From, Share > .88);
			if (Share <= .88 && Whole >= .12)
			{
				// The moments that ask for it most come first, and the beginning of a harmony before the rest of it.
				std::vector<int> Order(To - From);
				std::iota(Order.begin(), Order.end(), From);
				const auto Asks = [&](int k) { return Foot[k] * FootSure[k] + .15 * (1 - double(k - From) / (To - From)); };
				std::stable_sort(Order.begin(), Order.end(), [&](int X, int Y) { return Asks(X) > Asks(Y); });
				double Left = Share * Whole;
				for (int k : Order) { const double D = Span(k, k + 1); if (Left < .5 * D) break; Pressed[k - From] = 1; Left -= D; }
				// A foot has its own speed: neither a lift nor a touch shorter than a moment.
				for (const char Kind : {char(0), char(1)})
					for (int a = 0, n = To - From; a < n;)
					{
						int b = a + 1;
						while (b < n && Pressed[b] == Pressed[a]) ++b;
						if (Pressed[a] == Kind && b - a < n && Span(From + a, From + b) < .16) std::fill(Pressed.begin() + a, Pressed.begin() + b, char(!Kind));
						a = b;
					}
				// One long sound: down with it, up before it is over.
				if (std::none_of(Pressed.begin(), Pressed.end(), [](char P) { return P != 0; }) && Share * Whole > .2 && Span(From, From + 1) > .35) Pressed[0] = 2;
			}
			for (int a = From; a < To;)
			{
				if (!Pressed[a - From]) { ++a; continue; }
				int b = a + 1;
				while (b < To && Pressed[b - From] == Pressed[a - From]) ++b;
				const double On = At(Events[a].Beat), Long_ = Pressed[a - From] == 2 ? std::max(.15, Share * Whole) : Span(a, b);
				const bool bReach = b == To && Pressed[a - From] == 1 && To < Count && Next - End < .3 && Events[To].Piece == Events[From].Piece;
				if (Long_ >= .12)
				{
					float Depth = float(Deep);
					if (Uni(Hash(1, uint32_t(Events[a].Beat * 480), 91)) < Part(From, HalfPedal) * Clip(.35 + Thick, 0, 1)) Depth *= .5f;
					Feet.push_back({On, std::max(On + .06, std::min(On + Long_, Quit(From))), From, Depth, bReach, bReach ? At(Next) : 0.});
				}
				a = b;
			}
		};
		for (int e = 0; e < Count; ++e)
		{
			const int Bar = A.BarAt(Events[e].Beat);
			int Low = 999;
			for (int i = Events[e].First; i < Events[e].First + Events[e].Count; ++i) if (Notes[i].bBass) Low = Notes[i].Pitch;
			const double Since = Events[e].Beat - Events[First].Beat, Limit = .82 - .7 * Knob(e, Harmony) / 100;
			// Where the chords are clear they decide instead of the sum of the notes. A figure that goes round in one chord is one sound.
			const double Clear = std::min(1., double(Hear(e, HarmonicPedal) * Plan.Sure[e])), Change = Events[e].Change * (1 - Clear) + Plan.Foot[e] * Clear;
			const auto Written_ = std::lower_bound(Asked.begin(), Asked.end(), Events[e].Beat - .13);
			const bool bWritten = Written_ != Asked.end() && *Written_ < Events[e].Beat + .13 && Knob(e, Markings) > 20;
			const bool bNew = Low != 999 && Bass != 999 && Low != Bass && Change > Limit;
			const bool bTurn = Change > Limit + .18;
			const double Seconds = At(Events[e].Beat) - At(Events[First].Beat);
			if (e && (Events[e].Piece != Events[e-1].Piece || Events[e-1].bSilentAfter || (Seconds > .2 && (bWritten || ((bNew || bTurn) && Seconds > .3)))
				|| (Bar != LastBar && Since > .4 && (Change > Limit * .6 || Seconds > 3.5)) || Seconds > 7)) { Finish(First, e); First = e; Bass = 999; }
			if (Low != 999 && Bass == 999) Bass = Low;
			LastBar = Bar;
		}
		Finish(First, Count);
		// From one harmony straight into the next the pedal changes after the new attack. Otherwise it comes up when the sound should end.
		for (size_t k = 0; k < Feet.size(); ++k)
		{
			Feet[k].bJoin = Feet[k].bJoin && k + 1 < Feet.size() && Feet[k+1].On < Feet[k].Next + .02;
			if (Feet[k].bJoin) Feet[k].Off = Feet[k].Next;
		}
		double Up = -1;
		for (size_t k = 0; k < Feet.size(); ++k)
		{
			const auto& F = Feet[k];
			const double Lag = Knob(F.Event, PedalTiming) / 1000, Clear = Knob(F.Event, PedalClear) / 1000, Whole = F.Off - F.On;
			const bool bFrom = k && Feet[k-1].bJoin;
			const double Press = bFrom ? std::max(Up + .012, F.On + std::min(Lag + Clear, Whole * .45)) : std::max(Up + .012, F.On + .02);
			const int Depth = int(std::lround(127 * F.Depth));
			Send(Press, 64, Depth);
			Up = F.bJoin ? F.Off + Lag : F.Off;
			Up = std::max(Up, Press + .04);
			// Blur leaves the dampers brushing the strings.
			Send(Up, 64, F.bJoin ? int(std::lround(Depth * .62 * Knob(F.Event, Blur) / 100)) : 0);
			++Out.Pedals;
		}
	}
	for (const auto& E : A.Controllers)
	{
		auto C = E;
		C.Time = At(E.Time);                           // kept in beats until now
		if ((C.Status & 0xf0) == 0xb0 && C.Data1 == 64) { C.Data2 = uint8_t(std::lround(C.Data2 * Knob(EventAt[Cell(E.Time)], PedalDepth) / 100)); ++Out.Pedals; }
		Control.push_back(C);
	}
	// Una corda where it is written, and in passages that stay very soft.
	{
		int Now = 0;
		const auto& Marked = A.Text.SoftPedal;
		for (int e = 0; e < Count; ++e)
		{
			const float S = Part(e, SoftPedal);
			const bool bWritten = std::any_of(Marked.begin(), Marked.end(), [&](const std::pair<double, double>& M) { return Events[e].Beat > M.first - .1 && Events[e].Beat < M.second - .1; });
			const bool bQuiet = Events[e].Written < .55 + 1.7 * S && Written.bAny;
			const int Want = (bWritten || bQuiet) && S > 0 ? int(std::lround(127 * std::min(1.f, S * 1.35f))) : 0;
			if (Want == Now || (e && Want < Now && Events[e].Phrase == Events[e-1].Phrase && !bWritten && Events[e].Written < 2.2)) continue;
			Send(At(Events[e].Beat) - .03, 67, Want); Now = Want;
		}
		if (Now) Send(At(A.End), 67, 0);
	}
	// The instrument itself.
	{
		std::array<int, 128> Set; Set.fill(-1);
		int Last = -1;
		for (int e = 0; e < Count; ++e)
		{
			if (Where[e] == Last) continue;
			Last = Where[e];
			for (int k = 0; k < KnobCount; ++k) if (const int CC = Knobs[k].Controller)
			{
				const int Rest = ToneValue(k, 0), Value = ToneValue(k, Regions[Last].Style.V[k]);
				if (Set[CC] != Value && (Value != Rest || Set[CC] >= 0)) Send(std::max(0., At(Events[e].Beat) - .05), CC, Set[CC] = Value);
			}
		}
	}

	// --- Together ----------------------------------------------------------------------------------------------------------------
	double Lead = 0;
	for (const auto& S : Strokes) Lead = std::max(Lead, -S.On);
	std::map<int, int> Programs;
	for (const auto& S : Strokes) Programs.emplace(S.Channel, 0);
	if (!A.bPlayed)
	{
		for (const auto& N : A.Notes) Programs[ChannelOf(N.Part)] = N.Part < int(A.Text.Score.Programs.size()) ? A.Text.Score.Programs[N.Part] : 0;
		for (const auto& [C, P] : Programs) Out.Events.push_back({0, uint8_t(0xC0 | C), uint8_t(P), 0, -1});
	}
	for (const auto& S : Strokes)
	{
		if (S.Pitch < 0 || S.Pitch > 127) continue;
		const int V = std::clamp(int(std::lround(ToVelocity(S.Level))), 6, 127);
		Out.Events.push_back({S.On + Lead, uint8_t(0x90 | S.Channel), uint8_t(S.Pitch), uint8_t(V), S.Note});
		Out.Events.push_back({S.Off + Lead, uint8_t(0x80 | S.Channel), uint8_t(S.Pitch), 0, S.Note});
	}
	for (auto& C : Control) { C.Time = std::max(0., C.Time + Lead); Out.Events.push_back(C); }
	std::stable_sort(Out.Events.begin(), Out.Events.end(), [](const FEvent& X, const FEvent& Y)
	{
		if (X.Time != Y.Time) return X.Time < Y.Time;
		const auto Order = [](const FEvent& E) { const int K = E.Status & 0xf0; return K == 0xC0 ? 0 : K == 0x80 ? 1 : K == 0xB0 ? 2 : 3; };
		return Order(X) < Order(Y);
	});
	for (int i = 0; i <= Grid; ++i)
	{
		const double B = double(i) / Steps;
		if (i < 2 || i == Grid || std::abs((Clock[i+1] - Clock[i]) - (Clock[i] - Clock[i-1])) > 1e-9) Out.Clock.push_back({Clock[i] + Lead, B});
	}
	for (const auto& P : A.Nominal)               // tempo changes that fall between grid lines
		if (std::abs(P.Beat * Steps - std::round(P.Beat * Steps)) > 1e-6 && P.Beat > 0 && P.Beat < A.End) Out.Clock.push_back({At(P.Beat) + Lead, P.Beat});
	std::sort(Out.Clock.begin(), Out.Clock.end(), [](const FBeatPoint& X, const FBeatPoint& Y) { return X.Beat < Y.Beat; });
	return Out;
}
}
