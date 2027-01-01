#pragma once

#include "Performance/PlaybackPlan.h"

class AFallingNoteActor;

/** One note on the roll. Times are seconds, End is negative while a live key is held. */
struct FRollNote
{
	double Start = 0, End = -1;
	int32 Pitch = 60, Hand = -1, Staff = -1, Source = -1, Velocity = 80;
	int32 Key = -1;                          // the written note and which of its strokes, the same in every interpretation
	TWeakObjectPtr<AFallingNoteActor> Bar;
};

/**
 * The notation of a performance, with its ornaments written out. Notes point at strokes by what was written,
 * so the same page serves every interpretation that plays the same ornaments.
 */
struct FPerformedSheet
{
	std::vector<Performer::FSheetNote> Notes;
	TArray<int32> Strokes;
	TArray<int32> Counts;                    // strokes of every written note, then of every key without one
};

/** A printed score, and what is heard of it when its repeats and the tremolos between its chords are played out. */
struct FPlayedPage
{
	Performer::FScore Written, Played;
	std::vector<Performer::FVisit> Visits;   // the printed bars in the order they are played
	bool bPrinted = false;                   // false when the sheet was written down from a performance
	void Follow() { Visits = Performer::Route(Written.Bars); Played = Performer::Unfold(Written, Visits); }
};

/** One time a printed note sounds. */
struct FSheetSpan
{
	double On = 0, Off = 0;
	int32 Velocity = 80;
	double From = 0;                         // when playback turned back toward this time, and the light of the last one ends
};

/** Marked notes struck together, and how brightly they light the whole page, 0 to 1. */
struct FPageBurst { double Time = 0; float Force = 0; };


/** A performance with everything the picture needs. It can be made on any thread and put on in one step. */
struct FPreparedPlayback
{
	FPlaybackPlan Plan;
	TArray<FRollNote> Roll;                  // by start
	TArray<double> RollEnds;                 // latest end up to each note
	TMap<int32, int32> Strokes;              // key to roll note
	TSharedPtr<const FPerformedSheet> Sheet; // null shows the written notation
	TArray<FSheetSpan> SheetSpans;           // of every note on the sheet in turn, by time
	TArray<int32> SheetFirst;                // where the spans of a note begin, with the end of the last
	TArray<double> VisitOn;                  // first attack of each visit
	TArray<FPageBurst> Bursts;               // by time
	double Duration = 0;
	int32 Lowest = 108, Highest = 21;
	bool bReady = false;

	static FPreparedPlayback Make(FPlaybackPlan&& Plan, const FPlayedPage& Page, bool bPerformedSheet, TSharedPtr<const FPerformedSheet> Like);
	static int32 StrokeKey(int32 Source, int32 Pitch, int32 Order) { return Source >= 0 && Source < 1 << 21 ? FMath::Min(Order, 1023) << 21 | Source : -2 - (Pitch << 20 | Order); }
};
