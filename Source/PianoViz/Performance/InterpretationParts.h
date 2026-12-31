#pragma once
// Shared between the files of the interpreter only.
#include <mutex>
#include <utility>

#include "Performance/Interpretation.h"

namespace Interpretation
{
/** Written dynamics as a level at any beat, for each hand. 0 is ppp, 7 is fff. */
struct FLevels
{
	struct FPoint { double Beat; float Level; };
	struct FPin { double Start, End; float From[2], To[2]; };
	std::vector<FPoint> Line[2];
	std::vector<FPin> Pins;
	bool bAny = false;
	explicit FLevels(const ScoreMap::FEnriched& Text);
	float Plain(int Hand, double Beat) const;
	float At(int Hand, double Beat, float Grow) const;
	int Way(double Beat) const;       // 1 inside a crescendo, -1 inside a diminuendo
};

struct FForesight
{
	struct FRow { const void* Model; std::array<float, Traits> Trait; std::shared_ptr<const std::pair<std::vector<float>, std::vector<float>>> Values; };
	std::mutex Guard;
	std::vector<FRow> Rows;
};
}
