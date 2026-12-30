#include "Parsing/RhythmDecoder.h"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <map>

namespace Rhythm
{
namespace
{
constexpr int Features = 48, Relations = 22;   // must match the training code
constexpr int MostChords = 200;
constexpr float Never = -1e9f;
// Costs, in log probability. A pickup or a cadenza does not fill its time signature.
constexpr float WrongLength = 12.f;
constexpr float IrregularBar = 8.f, UnprintedChange = 40.f, IgnoredSignature = 40.f;
// Half as much again is triplets printed without a number far more often than a new meter.
constexpr float TripletBar = 40.f, TripletChange = 400.f;
// Parts of a beat that can follow each other evenly, and the cost of changing them.
// 24 also holds eighths against triplets, 20 and 28 hold sixteenths against 5 and 7.
constexpr int Subdivisions[] = {32, 24, 20, 28, 36, 22, 26};
constexpr float Change = 1.f;

double Printed(const FChord& Chord) { return Chord.Type * (2. - std::pow(.5, Chord.Dots)); }

void LogSoftmax(float* Values, int Count)
{
	const float Most = *std::max_element(Values, Values + Count);
	double Sum = 0.;
	for (int i = 0; i < Count; ++i) Sum += std::exp(double(Values[i] - Most));
	const float Shift = Most + float(std::log(Sum));
	for (int i = 0; i < Count; ++i) Values[i] -= Shift;
}

/** What the network sees of every chord, in order from left to right. */
std::vector<float> Describe(const std::vector<const FChord*>& Chords, double Meter)
{
	const int Count = (int)Chords.size();
	std::vector<float> All(Count * Features, 0.f);
	const double First = Chords.front()->X, Extent = std::max(20., Chords.back()->X - First);
	std::map<int, int> BeamSize, BeamSeen;
	std::map<int, double> Total, Reached;
	for (const FChord* Chord : Chords)
	{
		++BeamSize[Chord->Beam];
		Total[Chord->Voice] += Chord->bWhole ? Meter : Printed(*Chord);
	}
	double Fullest = 0.;
	for (const auto& Voice : Total) Fullest = std::max(Fullest, Voice.second);
	for (int i = 0; i < Count; ++i)
	{
		const FChord& Chord = *Chords[i];
		float* F = &All[i * Features];
		const double Before = i ? Chord.X - Chords[i - 1]->X : 0., After = i + 1 < Count ? Chords[i + 1]->X - Chord.X : 0.;
		F[0] = float((Chord.X - First) / Extent);
		F[1] = float(std::log1p(std::max(0., Before) / 10));
		F[2] = float(std::log1p(std::max(0., After) / 10));
		F[3] = float(std::log1p(Extent / 10) / 5);
		const int Staff = (Chord.Staff / 10) * 2 + Chord.Staff % 10;
		F[4 + (Staff < 10 ? std::max(0, std::min(2, Staff - 1)) : 2)] = 1;
		for (int k = 0; k < 9; ++k) if (std::abs(Chord.Type - 8. / (1 << k)) < 1e-9) F[7 + k] = 1;
		F[16] = Chord.Dots > 0; F[17] = Chord.Dots > 1; F[18] = Chord.bRest; F[19] = Chord.bWhole; F[20] = Chord.bTuplet;
		if (Chord.Beam >= 0)
		{
			const int Place = BeamSeen[Chord.Beam]++, Size = BeamSize[Chord.Beam];
			F[21] = 1; F[22] = Place == 0; F[23] = Place == Size - 1; F[24] = Place / 8.f; F[25] = Size / 8.f;
			if (Size <= 12) F[26 + Size - 1] = 1;
		}
		F[38] = Chord.Pitches / 4.f;
		F[39] = Chord.Pitches ? float((Chord.MeanPitch - 60) / 24) : 0.f;
		double& At = Reached[Chord.Voice];
		F[40] = float(At / 4); F[41] = float(At - std::floor(At)); At += Printed(Chord);
		F[42] = float(Total[Chord.Voice] / std::max(Meter, 1.) / 2); F[43] = float(Meter / 4); F[44] = float(Fullest / std::max(Meter, 1.) / 2);
		F[45] = Count / 32.f; F[46] = i / 32.f; F[47] = float(Printed(Chord));
	}
	return All;
}

/** Follows the decoded onsets where the print is clear, and the print elsewhere. */
void SetLengths(FBar& Bar, const std::vector<int>& Order)
{
	std::map<int, std::vector<int>> Voices, Beams;
	for (int Index : Order)
	{
		Voices[Bar.Chords[Index].Voice].push_back(Index);
		if (Bar.Chords[Index].Beam >= 0) Beams[Bar.Chords[Index].Beam].push_back(Index);
	}
	std::map<int, double> Pace;                // how fast a beam really goes, against its print
	for (const auto& Beam : Beams)
	{
		std::vector<double> Ratios;
		for (size_t k = 1; k < Beam.second.size(); ++k)
		{
			const FChord& A = Bar.Chords[Beam.second[k - 1]];
			if (Printed(A) > 0.) Ratios.push_back((Bar.Chords[Beam.second[k]].Onset - A.Onset) / Printed(A));
		}
		if (Ratios.empty()) continue;
		std::nth_element(Ratios.begin(), Ratios.begin() + Ratios.size() / 2, Ratios.end());
		const double Middle = Ratios[Ratios.size() / 2];
		if (Middle > .3 && Middle < 1.05) Pace[Beam.first] = Middle;
	}
	for (const auto& Voice : Voices)
	{
		for (size_t k = 0; k < Voice.second.size(); ++k)
		{
			FChord& Chord = Bar.Chords[Voice.second[k]];
			const double Print = Chord.bTuplet || Printed(Chord) <= 0. ? Chord.Length : Printed(Chord);
			double Length = Print;
			const auto Beam = Pace.find(Chord.Beam);
			if (Chord.Beam >= 0 && Beam != Pace.end()) Length = Printed(Chord) * Beam->second;
			if (k + 1 < Voice.second.size())
			{
				const FChord& Next = Bar.Chords[Voice.second[k + 1]];
				const double Gap = Next.Onset - Chord.Onset;
				if (Next.bFollows && Gap > .3 * Print && Gap < 1.05 * Print) Length = Gap;
			}
			if (Chord.Onset < Bar.Length - 1e-6) Length = std::min(Length, Bar.Length - Chord.Onset);
			Chord.Length = std::max(Length, 1. / 32);
		}
	}
}
}

void FDecoder::FLinear::Apply(const float* From, float* To) const
{
	// Column by column, which compilers turn into vector code without loosening the arithmetic.
	std::copy(Bias.begin(), Bias.end(), To);
	for (int i = 0; i < In; ++i)
	{
		const float Value = From[i];
		if (Value == 0.f) continue;
		const float* Column = &Weight[size_t(i) * Out];
		for (int o = 0; o < Out; ++o) To[o] += Column[o] * Value;
	}
}

void FDecoder::FNorm::Apply(const float* From, float* To) const
{
	const size_t Size = Scale.size();
	double Mean = 0., Spread = 0.;
	for (size_t i = 0; i < Size; ++i) Mean += From[i];
	Mean /= Size;
	for (size_t i = 0; i < Size; ++i) Spread += (From[i] - Mean) * (From[i] - Mean);
	const double Inverse = 1. / std::sqrt(Spread / Size + 1e-5);
	for (size_t i = 0; i < Size; ++i) To[i] = float((From[i] - Mean) * Inverse) * Scale[i] + Bias[i];
}

bool FDecoder::Load(const void* Data, size_t Size)
{
	Layers.clear();
	const char* At = static_cast<const char*>(Data);
	const char* const End = At + Size;
	const auto Int = [&At, End]() { int32_t Value = -1; if (End - At >= 4) { std::memcpy(&Value, At, 4); At += 4; } return (int)Value; };
	const auto Floats = [&At, End](std::vector<float>& To, size_t Count)
	{
		if (size_t(End - At) < Count * 4) return false;
		To.resize(Count);
		std::memcpy(To.data(), At, Count * 4);
		At += Count * 4;
		return true;
	};
	const auto Linear = [&Floats](FLinear& To, int In, int Out)
	{
		std::vector<float> Rows;
		To.In = In; To.Out = Out;
		if (!Floats(Rows, size_t(In) * Out) || !Floats(To.Bias, Out)) return false;
		To.Weight.resize(Rows.size());
		for (int o = 0; o < Out; ++o) for (int i = 0; i < In; ++i) To.Weight[size_t(i) * Out + o] = Rows[size_t(o) * In + i];
		return true;
	};
	if (Int() != 0x32525650) return false;     // "PVR2"
	Width = Int(); Heads = Int();
	const int Depth = Int();
	if (Int() != Features || Int() != Relations) return false;
	Steps = Int(); Beats = Int(); Parts = Int();
	if (Width < 8 || Width > 1024 || Heads < 1 || Width % Heads || Depth < 1 || Depth > 16 || Steps < 1 || Steps > 256 || Beats < 1 || Beats > 64 || Parts < 1 || Parts > 96) return false;
	StepOver.clear(); StepUnder.clear();
	for (int i = 0; i < Steps; ++i)
	{
		StepOver.push_back(Int()); StepUnder.push_back(Int());
		if (StepOver.back() < 0 || StepOver.back() > 4096 || StepUnder.back() < 1 || StepUnder.back() > 4096) return false;
	}
	const auto Norm = [&Floats, this](FNorm& To) { return Floats(To.Scale, Width) && Floats(To.Bias, Width); };
	if (!Linear(Input, Features, Width)) return false;
	std::vector<FLayer> Read(Depth);
	for (FLayer& Layer : Read)
		if (!Norm(Layer.Norm1) || !Linear(Layer.Query, Width, 3 * Width) || !Linear(Layer.Relation, Relations, Heads) || !Linear(Layer.Merge, Width, Width)
			|| !Norm(Layer.Norm2) || !Linear(Layer.Widen, Width, 2 * Width) || !Linear(Layer.Narrow, 2 * Width, Width)) return false;
	if (!Norm(Last) || !Linear(StepHead, 2 * Width, Steps) || !Linear(BeatHead, Width, Beats) || !Linear(PartHead, Width, Parts) || At != End) return false;
	Layers = std::move(Read);
	return true;
}

std::vector<float> FDecoder::Read(const std::vector<const FChord*>& Chords, double Meter) const
{
	const int Count = (int)Chords.size(), Size = Width / Heads;
	// The network: attention between the chords of the bar, told how each pair is related.
	const std::vector<float> Seen = Describe(Chords, Meter);
	std::vector<float> State(size_t(Count) * Width), Next(State.size()), Wide(size_t(Count) * 3 * Width), Temp(3 * Width), Mixed(Width);
	for (int i = 0; i < Count; ++i) Input.Apply(&Seen[size_t(i) * Features], &State[size_t(i) * Width]);
	std::vector<float> Pair(size_t(Count) * Count * Relations, 0.f), Bias(size_t(Count) * Count * Heads);
	for (int i = 0; i < Count; ++i)
		for (int j = 0; j < Count; ++j)
		{
			const FChord& A = *Chords[i];
			const FChord& B = *Chords[j];
			float* P = &Pair[(size_t(i) * Count + j) * Relations];
			const double Away = B.X - A.X;
			P[0] = A.Voice == B.Voice; P[1] = i == j || (A.Beam >= 0 && A.Beam == B.Beam); P[2] = A.Staff == B.Staff;
			P[3] = std::abs(Away) < 6; P[4] = std::abs(Away) < 14;
			P[5] = float(std::exp(-std::abs(Away) / 40)); P[6] = float(std::tanh(Away / 100));
			P[7 + std::max(-7, std::min(7, j - i)) + 7] = 1;
		}
	std::vector<float> Weights(Count), Keys(size_t(Width) * Count);
	for (const FLayer& Layer : Layers)
	{
		for (size_t i = 0; i < size_t(Count) * Count; ++i) Layer.Relation.Apply(&Pair[i * Relations], &Bias[i * Heads]);
		for (int i = 0; i < Count; ++i)
		{
			Layer.Norm1.Apply(&State[size_t(i) * Width], Temp.data());
			Layer.Query.Apply(Temp.data(), &Wide[size_t(i) * 3 * Width]);
			for (int k = 0; k < Width; ++k) Keys[size_t(k) * Count + i] = Wide[size_t(i) * 3 * Width + Width + k];
		}
		for (int i = 0; i < Count; ++i)
		{
			std::fill(Mixed.begin(), Mixed.end(), 0.f);
			for (int h = 0; h < Heads; ++h)
			{
				const float* Q = &Wide[size_t(i) * 3 * Width + h * Size];
				float Most = Never;
				const float Scale = 1.f / std::sqrt(float(Size));
				std::fill(Weights.begin(), Weights.end(), 0.f);
				for (int k = 0; k < Size; ++k)
				{
					const float* K = &Keys[size_t(h * Size + k) * Count];
					const float Value = Q[k] * Scale;
					for (int j = 0; j < Count; ++j) Weights[j] += Value * K[j];
				}
				for (int j = 0; j < Count; ++j)
				{
					Weights[j] += Bias[(size_t(i) * Count + j) * Heads + h];
					Most = std::max(Most, Weights[j]);
				}
				float Sum = 0.f;
				for (float& Weight : Weights) { Weight = std::exp(Weight - Most); Sum += Weight; }
				for (int j = 0; j < Count; ++j)
				{
					const float* V = &Wide[size_t(j) * 3 * Width + 2 * Width + h * Size];
					for (int k = 0; k < Size; ++k) Mixed[h * Size + k] += Weights[j] / Sum * V[k];
				}
			}
			Layer.Merge.Apply(Mixed.data(), &Next[size_t(i) * Width]);
		}
		for (int i = 0; i < Count; ++i)
		{
			float* S = &State[size_t(i) * Width];
			for (int k = 0; k < Width; ++k) S[k] += Next[size_t(i) * Width + k];
			Layer.Norm2.Apply(S, Mixed.data());
			std::vector<float>& Hidden = Temp;
			Layer.Widen.Apply(Mixed.data(), Hidden.data());
			for (int k = 0; k < 2 * Width; ++k)
			{
				const float x = Hidden[k];
				Hidden[k] = .5f * x * (1.f + std::tanh(.7978845608f * (x + .044715f * x * x * x)));
			}
			Layer.Narrow.Apply(Hidden.data(), Mixed.data());
			for (int k = 0; k < Width; ++k) S[k] += Mixed[k];
		}
	}
	for (int i = 0; i < Count; ++i) { Last.Apply(&State[size_t(i) * Width], Mixed.data()); std::copy(Mixed.begin(), Mixed.end(), &State[size_t(i) * Width]); }
	return State;
}

std::vector<FDecoder::FGrid> FDecoder::Search(const std::vector<float>& State, int Count, double Reach, bool bTrace, std::vector<float>& Closing) const
{
	// Viterbi over position and subdivision. Within a subdivision every position is
	// exact. Another one can only take over on a beat, as in the music.
	const int Grids = (int)(sizeof(Subdivisions) / sizeof(Subdivisions[0]));
	std::vector<FGrid> Grid(Grids);
	for (int r = 0; r < Grids; ++r)
	{
		FGrid& G = Grid[r];
		G.Parts = Subdivisions[r];
		G.Size = int(Reach * G.Parts + 1e-6) + 1;
		G.Best.assign(G.Size, Never); G.Following.resize(G.Size); G.Place.resize(G.Size);
		for (int k = 0; k < Steps; ++k)
			if (StepOver[k] * G.Parts % StepUnder[k] == 0) G.Moves.push_back({k, StepOver[k] * G.Parts / StepUnder[k]});
	}
	std::vector<float> Step(Steps), Beat(Beats), Part(Parts), Both(2 * Width);
	const auto ReadSteps = [&](int i)
	{
		const float* S = &State[size_t(i) * Width];
		std::copy(S, S + Width, Both.begin());
		if (i + 1 < Count) std::copy(S + Width, S + 2 * Width, Both.begin() + Width);
		else std::fill(Both.begin() + Width, Both.end(), 0.f);
		StepHead.Apply(Both.data(), Step.data()); LogSoftmax(Step.data(), Steps);
	};
	const int BeatCount = int(Reach + 1e-6) + 1;
	for (int i = 0; i < Count; ++i)
	{
		BeatHead.Apply(&State[size_t(i) * Width], Beat.data()); LogSoftmax(Beat.data(), Beats);
		PartHead.Apply(&State[size_t(i) * Width], Part.data()); LogSoftmax(Part.data(), Parts);
		for (FGrid& G : Grid)
			for (int t = 0; t < G.Size; ++t)
			{
				// The network answers in 48ths of a beat. Between two of them take the nearer or likelier.
				const int Whole = t / G.Parts, Scaled = t % G.Parts * Parts, Low = Scaled / G.Parts, Rest = Scaled % G.Parts;
				const float Below = Beat[std::min(Whole, Beats - 1)] + Part[Low];
				if (Rest == 0) { G.Place[t] = Below; continue; }
				const float Above = Beat[std::min(Whole + (Low + 1 == Parts), Beats - 1)] + Part[(Low + 1) % Parts];
				const float Fraction = float(Rest) / G.Parts;
				G.Place[t] = Fraction < .3f ? Below : Fraction > .7f ? Above : std::max(Below, Above);
			}
		if (i == 0)
		{
			for (int r = 0; r < Grids; ++r)
			{
				const int Apart = Grid[r].Parts % 4 ? Grid[r].Parts / 2 : Grid[r].Parts / 4;
				for (int t = 0; t < Grid[r].Size; t += Apart) Grid[r].Best[t] = Grid[r].Place[t] - (r ? Change : 0.f);
			}
			continue;
		}
		for (FGrid& G : Grid) { if (bTrace || G.Step.empty()) { G.Source.emplace_back(); G.Step.emplace_back(); } G.Source.back().assign(G.Size, int8_t(-1)); G.Step.back().assign(G.Size, uint8_t(0)); }
		for (int b = 0; b < BeatCount; ++b)
		{
			int From = 0;
			for (int r = 1; r < Grids; ++r) if (Grid[r].Best[b * Grid[r].Parts] > Grid[From].Best[b * Grid[From].Parts]) From = r;
			const float Offer = Grid[From].Best[b * Grid[From].Parts] - Change;
			if (Offer <= Never / 2) continue;
			for (FGrid& G : Grid)
				if (Offer > G.Best[b * G.Parts]) { G.Best[b * G.Parts] = Offer; G.Source.back()[b * G.Parts] = int8_t(From); }
		}
		ReadSteps(i - 1);
		for (FGrid& G : Grid)
		{
			std::fill(G.Following.begin(), G.Following.end(), Never);
			for (const auto& Move : G.Moves)
			{
				const float Cost = Step[Move.first];
				if (Cost <= -9.f) continue;
				for (int t = Move.second; t < G.Size; ++t)
				{
					const float Score = G.Best[t - Move.second] + Cost;
					if (Score > G.Following[t] && Score > Never / 2) { G.Following[t] = Score; G.Step.back()[t] = uint8_t(Move.first); }
				}
			}
			for (int t = 0; t < G.Size; ++t) G.Best[t] = G.Following[t] + G.Place[t];
		}
	}
	ReadSteps(Count - 1);
	Closing = Step;
	return Grid;
}

/** The chords that have a position on the page, from left to right. */
static std::vector<int> LeftToRight(const FBar& Bar)
{
	std::vector<int> Order;
	for (int i = 0; i < (int)Bar.Chords.size(); ++i) if (Bar.Chords[i].bPlaced) Order.push_back(i);
	std::stable_sort(Order.begin(), Order.end(), [&Bar](int A, int B) { return Bar.Chords[A].X < Bar.Chords[B].X; });
	return Order;
}

std::vector<double> FDecoder::Lengths(const std::vector<FBar>& Bars)
{
	std::vector<double> All = {1., 1.5, 2., 2.25, 2.5, 3., 3.75, 4., 4.5, 5., 6., 7.};
	for (const FBar& Bar : Bars) if (Bar.Printed > 0. && Bar.Printed <= 16.) All.push_back(Bar.Printed);
	std::sort(All.begin(), All.end());
	All.erase(std::unique(All.begin(), All.end()), All.end());
	return All;
}

FDecoder::FWeights FDecoder::Weigh(const FBar& Bar, const std::vector<double>& Lengths) const
{
	FWeights Out;
	const std::vector<int> Order = LeftToRight(Bar);
	if (!IsLoaded() || Order.empty() || Order.size() > MostChords) return Out;
	std::vector<const FChord*> Chords;
	for (int Index : Order) Chords.push_back(&Bar.Chords[Index]);
	std::vector<float> Closing;
	// Read without a signature, so that the notes speak for themselves.
	const std::vector<FGrid> Grid = Search(Read(Chords, 0.), (int)Chords.size(), 8., false, Closing);
	Out.ByLength.assign(Lengths.size(), Never);
	Out.Best = Never;
	for (const FGrid& G : Grid)
		for (const auto& Move : G.Moves)
		{
			const float Cost = Closing[Move.first];
			if (Cost <= -12.f) continue;
			for (int t = 0; t < G.Size; ++t) Out.Best = std::max(Out.Best, G.Best[t] + Cost);
			for (size_t k = 0; k < Lengths.size(); ++k)
			{
				const double At = Lengths[k] * G.Parts - Move.second;
				const int Tick = (int)std::lround(At);
				if (std::abs(At - Tick) < 1e-6 && Tick >= 0 && Tick < G.Size) Out.ByLength[k] = std::max(Out.ByLength[k], G.Best[Tick] + Cost);
			}
		}
	Out.bEmpty = false;
	return Out;
}

void FDecoder::FindMeters(std::vector<FBar>& Bars, const std::vector<FWeights>& Weights, const std::vector<double>& Lengths)
{
	const int Count = (int)Lengths.size();
	std::vector<double> Best(Count, 0.), Next(Count);
	std::vector<std::vector<int>> From;
	bool bKnown = false;       // whether a signature has been read yet
	for (size_t Bar = 0; Bar < Bars.size(); ++Bar)
	{
		const double Printed = Bars[Bar].Printed <= 16. ? Bars[Bar].Printed : 0.;
		if (Printed > 0.) bKnown = true;
		const FWeights& W = Weights[Bar];
		From.emplace_back(Count);
		for (int k = 0; k < Count; ++k)
		{
			// A printed signature is free to enter and dear to ignore.
			Next[k] = 2. * Never;
			for (int Before = 0; Before < Count; ++Before)
			{
				double Cost = 0.;
				if (Printed > 0.) Cost = Lengths[k] == Printed ? 0. : IgnoredSignature;
				else if (Before != k)
				{
					if (Bar == 0) continue;
					Cost = bKnown && std::abs(Lengths[k] / Lengths[Before] - 1.5) < 1e-6 ? TripletChange : UnprintedChange;
				}
				if (Best[Before] - Cost > Next[k]) { Next[k] = Best[Before] - Cost; From.back()[k] = Before; }
			}
			if (!W.bEmpty) Next[k] += std::max(W.ByLength[k], W.Best - IrregularBar) - W.Best;
		}
		Best.swap(Next);
	}
	int At = int(std::max_element(Best.begin(), Best.end()) - Best.begin());
	for (size_t Bar = Bars.size(); Bar-- > 0;)
	{
		Bars[Bar].Meter = Lengths[At];
		At = From[Bar][At];
	}
}

bool FDecoder::Decode(FBar& Bar) const
{
	const std::vector<int> Order = LeftToRight(Bar);
	if (!IsLoaded() || Order.empty() || Order.size() > MostChords) return false;
	std::vector<const FChord*> Chords;
	for (int Index : Order) Chords.push_back(&Bar.Chords[Index]);
	const int Count = (int)Chords.size();
	const double Meter = Bar.Meter > 0. ? Bar.Meter : 4.;
	std::vector<float> Closing;
	const std::vector<FGrid> Grid = Search(Read(Chords, Meter), Count, std::max(2 * Meter, 4.), true, Closing);
	float Top = Never / 2;
	int At = 0, Now = 0;
	double Length = 0.;
	for (int r = 0; r < (int)Grid.size(); ++r)
		for (const auto& Move : Grid[r].Moves)
		{
			if (Closing[Move.first] <= -12.f) continue;
			for (int t = 0; t < Grid[r].Size; ++t)
			{
				const double End = double(t + Move.second) / Grid[r].Parts;
				const float Score = Grid[r].Best[t] + Closing[Move.first] - (std::abs(End - Meter) < 1e-6 ? 0.f : std::abs(End - 1.5 * Meter) < 1e-6 ? TripletBar : WrongLength);
				if (Score > Top) { Top = Score; At = t; Now = r; Length = End; }
			}
		}
	if (Length <= 0.) return false;
	const std::vector<FChord> Old = Bar.Chords;
	for (int i = Count - 1; i >= 0; --i)
	{
		const FGrid& G = Grid[Now];
		Bar.Chords[Order[i]].Onset = double(At) / G.Parts;
		if (i == 0) break;
		const int Class = G.Step[i - 1][At];
		At -= StepOver[Class] * G.Parts / StepUnder[Class];
		const int Before = G.Source[i - 1][At];
		if (Before >= 0) { At = At / G.Parts * Grid[Before].Parts; Now = Before; }
	}
	Bar.Length = Length;

	// Chords without a position, such as hidden rests, stay with their old neighbour.
	for (size_t i = 0; i < Old.size(); ++i)
	{
		if (Old[i].bPlaced) continue;
		double Nearest = 1e9;
		for (int Index : Order)
			if (std::abs(Old[Index].Onset - Old[i].Onset) < Nearest) { Nearest = std::abs(Old[Index].Onset - Old[i].Onset); Bar.Chords[i].Onset = Bar.Chords[Index].Onset; }
		Bar.Chords[i].Length = std::max(1. / 32, std::min(Old[i].Length, Bar.Length - Bar.Chords[i].Onset));
	}
	SetLengths(Bar, Order);
	return true;
}
}
