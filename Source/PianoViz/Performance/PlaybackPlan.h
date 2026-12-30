#pragma once

#include "PianoVizTypes.h"
#include "Performance/ScorePerformer.h"

/** An immutable performance and its corresponding musical time axis. */
struct FPlaybackPlan
{
	TArray<FRecordedEvent> Events;
	std::vector<Performer::FBeatPoint> Clock;

	static FPlaybackPlan Build(const Performer::FScore& Score, const TArray<FRecordedEvent>& Midi,
		const std::vector<Performer::FBeatPoint>& MidiClock, double BPM, bool bML, const Performer::FOptions& Options);
};
