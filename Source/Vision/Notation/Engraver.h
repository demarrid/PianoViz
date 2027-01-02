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
	enum EKind : uint8_t { Glyph, Line, Beam, Tie, Dash, Text, Slur, Wave, Words };
	enum EStyle : uint8_t { Upright, Italic, Bold, Analysis, AnalysisBold };
	EKind Kind = Glyph;
	EStyle Style = Upright;           // of Words
	bool bHead = false;               // lights up while its note sounds
	int Note = -1;                    // appears with this sheet note, -1 is always there
	uint32_t Code = 0;                // SMuFL code point, the number a Text shows, or the place of Words in the system's list
	float X = 0, Y = 0, X2 = 0, Y2 = 0;
	double RevealBeat = -1;           // attached directions follow their musical beat, even after collision adjustment
	float Size2 = 0;                  // a slur's second control
	float Size = 1;                   // glyph scale, line thickness, letter height, the bulge of a tie, or how far a slur's controls lie off the line between its ends
};

/** How far the controls of a tie lie off the line between its ends. */
float LiftOf(const FItem& Tie);
/** Where the controls of a slur stand along that line, from either end. */
constexpr float SlurLean = .14f;

struct FColumn { double Beat; float X; };

struct FSystem
{
	double Start = 0, End = 0;        // beats
	int First = 0, Last = 0;          // bars, the last one excluded
	float Width = 0;
	float Top = 0, Bottom = Height;   // reach of the ink
	float Treble = TrebleMiddle, Bass = BassMiddle;   // middle lines of the two staves
	std::vector<std::string> Words;
	std::vector<FItem> Items;
	std::vector<FColumn> Columns;     // beat to x, rising in both
	float XAt(double Beat) const;
	double BeatAt(float X) const;
};

struct FSetting
{
	bool bSourceLines = false;        // break lines and share out the bars as the printed page does
	bool bNumbers = true;             // bar numbers
	int MaxBars = 0;                   // optional cap; automatic width breaks may be earlier
};

/** Everything a score shows. A page read from print keeps its own clefs, stems, beams and signs. */
std::vector<FSystem> Layout(const Performer::FScore& Score, float Width, const FSetting& Setting = {});
std::vector<FSystem> Layout(const std::vector<Performer::FSheetNote>& Notes, const std::vector<Performer::FBar>& Bars, float Width, const FSetting& Setting = {});

/** Writes a performance down: nearest simple rhythm, voices, ties over the bar and rests. */
struct FPlayed { int Pitch; double Beat, Length; int Staff, Hand; int Stroke = -1; };
std::vector<Performer::FSheetNote> Transcribe(const std::vector<FPlayed>& Notes, const std::vector<Performer::FBar>& Bars);

/** The key signature that needs the fewest accidentals, in fifths. */
int GuessKey(const std::vector<FPlayed>& Notes);

/** Bars are counted from the first complete one. A pickup is 0. */
int BarNumber(const std::vector<Performer::FBar>& Bars, int Index);
}
