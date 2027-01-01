#pragma once
// Finds when each chord of a recognized page is played.
// A small neural network, trained on engraved scores and on scans, reads a whole
// bar and gives the probability of every position and of every step between
// neighbouring chords. Two Viterbi searches turn that into the most probable music:
// one over the bars, for the time signature, and one inside each bar, over position
// and subdivision. Plain C++ with no engine types.
#include <cstddef>
#include <cstdint>
#include <utility>
#include <vector>
#include "Parsing/RhythmRepair.h"

namespace Rhythm
{
class FDecoder
{
public:
	/** How well a bar fits every length it could have, as log probabilities. */
	struct FWeights { std::vector<float> ByLength; float Best = 0.f; bool bEmpty = true; };

	/** Reads the trained weights. False if they are not a model this code knows. */
	bool Load(const void* Data, size_t Size);
	bool IsLoaded() const { return !Layers.empty(); }

	/** The bar lengths to consider: the usual ones and those the score prints. */
	static std::vector<double> Lengths(const std::vector<FBar>& Bars);
	/** Step 1, for each bar on its own. */
	FWeights Weigh(const FBar& Bar, const std::vector<double>& Lengths) const;
	/** Step 2 sets the meter of every bar, from the printed signatures and the notes. */
	static void FindMeters(std::vector<FBar>& Bars, const std::vector<FWeights>& Weights, const std::vector<double>& Lengths);
	/** Step 3, for each bar on its own, corrects onsets and lengths. False leaves the bar as it was. */
	bool Decode(FBar& Bar) const;

private:
	struct FLinear { int In = 0, Out = 0; std::vector<float> Weight, Bias; void Apply(const float* From, float* To) const; };
	struct FNorm { std::vector<float> Scale, Bias; void Apply(const float* From, float* To) const; };
	struct FLayer { FNorm Norm1, Norm2; FLinear Query, Relation, Merge, Widen, Narrow; };
	struct FGrid
	{
		int Parts = 0, Size = 0;
		std::vector<std::pair<int, int>> Moves;          // step class, distance on this grid
		std::vector<float> Best, Following, Place;
		std::vector<std::vector<uint8_t>> Step;          // how each position was reached
		std::vector<std::vector<int8_t>> Source;         // the subdivision it changed from, or -1
	};

	std::vector<float> Read(const std::vector<const FChord*>& Chords, double Meter) const;
	std::vector<FGrid> Search(const std::vector<float>& State, int Count, double Reach, bool bTrace, std::vector<float>& Closing) const;

	int Width = 0, Heads = 0, Steps = 0, Beats = 0, Parts = 0;
	std::vector<int> StepOver, StepUnder;      // the steps between chords, as fractions of a beat
	FLinear Input, StepHead, BeatHead, PartHead;
	FNorm Last;
	std::vector<FLayer> Layers;
};
}
