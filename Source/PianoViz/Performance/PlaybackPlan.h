#pragma once

#include "PianoVizTypes.h"
#include "Performance/ScorePerformer.h"

/** An immutable performance and its corresponding musical time axis. */
struct FPlaybackPlan
{
	TArray<FRecordedEvent> Events;
	std::vector<Performer::FBeatPoint> Clock;
	std::vector<double> Beats;               // written beat of every source note, when a change can be joined on

	double BeatAt(double Time) const;
	double TimeAt(double Beat) const;

	/**
	 * This performance up to a beat, and another one from there. What sounds at the seam rings on, and pedals
	 * go over without a jump. From is the first moment that differs from this performance.
	 */
	FPlaybackPlan Join(const FPlaybackPlan& Next, double Beat, double& From) const;

	static FPlaybackPlan Build(const Performer::FScore& Score, const TArray<FRecordedEvent>& Midi,
		const std::vector<Performer::FBeatPoint>& MidiClock, double BPM, bool bML, const Performer::FOptions& Options);
};
