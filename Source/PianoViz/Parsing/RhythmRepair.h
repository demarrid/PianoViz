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
};

struct FBar
{
	std::vector<FChord> Chords;
	double Meter = 0;      // length from the time signature, 0 if none was read
	double Length = 0;     // as read, and corrected in place
};

void Repair(std::vector<FBar>& Bars);
}
