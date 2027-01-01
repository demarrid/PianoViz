#pragma once
// Repairs the rhythm of a score that was read from a page image.
// Plain C++ with no engine types. See RhythmRepair.cpp for the method.
#include <vector>

namespace Rhythm
{
/** Notes that share a stem, or a rest. Beats are quarter notes from the bar line. */
struct FChord
{
	double X = 0;          // position on the page, in tenths of a staff space
	double Onset = 0;      // as read, and corrected in place
	double Length = 1;
	int Voice = 0, Staff = 0;
	int Beam = -1;         // chords under one beam share an id
	bool bRest = false;
	bool bTuplet = false;  // the page prints a tuplet number
	bool bFollows = false; // starts where the previous chord of its voice ends

	// Only for the decoder in RhythmDecoder.h.
	bool bPlaced = true;   // the page gives its position
	bool bWhole = false;   // a rest for the whole bar
	double Type = 0;       // printed value without dots, 0 if none
	int Dots = 0, Pitches = 0;
	double MeanPitch = 60;
};

struct FBar
{
	std::vector<FChord> Chords;
	double Meter = 0;      // length from the time signature, 0 if none was read
	double Length = 0;     // as read, and corrected in place
	double Printed = 0;    // length of the time signature printed in this bar, 0 if none
};

void Repair(std::vector<FBar>& Bars);
}
