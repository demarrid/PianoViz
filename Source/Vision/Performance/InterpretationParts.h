#pragma once
// Shared between the files of the interpreter only.
#include <mutex>
#include <utility>

#include "Notation/Harmony.h"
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

/** What the harmony suggests at full strength. See InterpretationHarmony.cpp. Levels are steps of written dynamics, about 13 of velocity. */
struct FHarmonicPlan
{
	Harmony::FAnalysis Theory;                  // of the music in the order in which it is played
	std::vector<int> Chord, Close;              // for each event the chord it belongs to, and the close that arrives there. -1 for none
	std::vector<float> Sure, Pull, Gesture;     // for each event: certainty, tension against the phrase, cadence
	std::vector<float> Delay, Foot;             // seconds of waiting, and how much the foot wants to change: 0 stay, 1 change
	std::vector<float> Lean;                    // for each note
	std::vector<uint8_t> Role;                  // Harmony::ERole
	struct FBroad { double Start, End; float Most; };
	std::vector<FBroad> Broad;                  // where the time widens, as a share of the tempo at its end
};
std::shared_ptr<const FHarmonicPlan> PlanHarmony(const FAnalysis& Score);

struct FForesight
{
	struct FRow { const void* Model; std::array<float, Traits> Trait; std::shared_ptr<const std::pair<std::vector<float>, std::vector<float>>> Values; };
	std::mutex Guard;
	std::vector<FRow> Rows;
};
}
