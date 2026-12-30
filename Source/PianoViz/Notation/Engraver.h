#pragma once
// Lays notes out as a grand staff, one line of music at a time.
// Plain C++ with no engine types. Distances are in staff spaces, y points down.
#include "Performance/ScorePerformer.h"

namespace Engraver
{
constexpr float Height = 25;          // of one system, including room for ledger lines
constexpr float TrebleMiddle = 7, BassMiddle = 18;

struct FItem
{
	enum EKind : uint8_t { Glyph, Line, Beam, Tie, Dash, Text };
	EKind Kind = Glyph;
	bool bHead = false;               // lights up while its note sounds
	int Note = -1;                    // appears with this sheet note, -1 is always there
	uint32_t Code = 0;                // SMuFL code point, or the number a Text shows
	float X = 0, Y = 0, X2 = 0, Y2 = 0;
	float Size = 1;                   // glyph scale, line thickness, or the bulge of a tie
};

struct FColumn { double Beat; float X; };

struct FSystem
{
	double Start = 0, End = 0;        // beats
	float Width = 0;
	std::vector<FItem> Items;
	std::vector<FColumn> Columns;     // beat to x, rising in both
	float XAt(double Beat) const;
	double BeatAt(float X) const;
};

std::vector<FSystem> Layout(const std::vector<Performer::FSheetNote>& Notes, const std::vector<Performer::FBar>& Bars, float Width);

/** Writes a performance down: nearest simple rhythm, voices, ties over the bar and rests. */
struct FPlayed { int Pitch; double Beat, Length; int Staff, Hand; int Stroke = -1; };
std::vector<Performer::FSheetNote> Transcribe(const std::vector<FPlayed>& Notes, const std::vector<Performer::FBar>& Bars);

/** The key signature that needs the fewest accidentals, in fifths. */
int GuessKey(const std::vector<FPlayed>& Notes);

/** Bars are counted from the first complete one. A pickup is 0. */
int BarNumber(const std::vector<Performer::FBar>& Bars, int Index);
}
