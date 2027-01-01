#pragma once
// Turns a written score into a performance: timed MIDI for the instrument.
// Plain C++ with no engine types. See ScorePerformer.cpp for the interpretation.
#include <cstdint>
#include <string>
#include <utility>
#include <vector>

namespace Performer
{
enum Mark : uint32_t
{
	Staccato = 1, Staccatissimo = 2, Tenuto = 4, Accent = 8, Marcato = 16, Fermata = 32,
	Trill = 64, Mordent = 128, InvertedMordent = 256, Turn = 512, Arpeggio = 1024, ArpeggioDown = 2048,
	Grace = 4096, Sforzando = 8192,
	InvertedTurn = 16384, DelayedTurn = 32768,      // set beside Turn
};

struct FNote
{
	int Pitch = 60;
	double Beat = 0, Length = 1;
	int Staff = 0, Voice = 1, Part = 0;
	uint32_t Marks = 0;
	int Slur = -1;         // notes under one slur share an id
	int Tremolo = 0;       // strokes through the stem
	int GraceOrder = 0;    // 1 is closest to the main note
	bool bGraceShared = false; // the hands share one row of small notes, and GraceOrder counts through both
	int Hand = -1;         // 0 right, 1 left, -1 when the source does not say
	int Id = -1;           // place in FScore::Notes, filled in by Perform
	int Shake = 0;         // 1 and 2 are the two chords of a tremolo between chords. Tremolo counts its strokes
	int Bar = -1;          // printed bar, -1 follows from Beat
	bool bTieIn = false;   // a tie leads into it that no earlier printed note answers, as after a first ending
	bool bTieOut = false;  // and one that leaves it for a note elsewhere on the page
	int Written = -1;      // in an unfolded score: the printed note this plays
	int Visit = -1;        // and the time through its bar
	// What the source says about a grace note. Unknown where a scanned page was read.
	int8_t Slash = -1;     // 1 with a stroke through the stem, 0 without, -1 unknown
	float GraceValue = 0;  // printed length in beats, 0 unknown
	float StealBefore = -1, StealAfter = -1;   // share of the note before, and of the main note, that it takes. -1 is not said
	float MakeTime = 0;    // beats put in for it
};

// Levels: 0 ppp, 1 pp, 2 p, 3 mp, 4 mf, 5 f, 6 ff, 7 fff.
struct FDynamic { double Beat = 0; int Part = 0, Staff = 0; float Level = 4; bool bAbove = false; };
struct FHairpin { double Start = 0, End = 0; int Part = 0; bool bGrow = true; };
struct FPedal { double Beat = 0; int Part = 0; bool bDown = true; };
// Control -1 selects a different patch, e.g. pizzicato or arco.
struct FTechnique { double Beat; int Part, Control, Value; };
struct FTempo { double Beat = 0; float BPM = 120; };
struct FTempoRamp { double Start = 0, End = 0; float Ratio = 1; };   // rit. and accel.
// Meter is the time signature in quarter notes, 0 if none was written. A pickup bar is shorter.
struct FBar
{
	double Beat = 0, Length = 4;
	int BeatType = 4;
	int Fifths = 0;
	double Meter = 0;
	enum ELine : uint8_t { Plain, Double, Final, Dashed, Dotted, None, Heavy };   // Heavy: two thick strokes, as old editions close a section
	bool bRepeatStart = false, bRepeatEnd = false;
	int Times = 2;                                  // passes asked for by a repeat end. 1 never goes back
	uint32_t Ending = 0;                            // bit k: played on pass k + 1. 0 is always played
	bool bEndingStart = false, bEndingStop = false; // ends of the bracket
	bool bEndingOpen = false;                       // the bracket has no hook at its right end
	enum EJump : uint8_t { DaCapo = 1, DalSegno = 2, Fine = 4, ToCoda = 8, Segno = 16, Coda = 32 };
	uint8_t Jump = 0;
	ELine Line = Plain;                             // at the right edge
	bool bSystem = false;                           // a printed line of music starts here
	enum ESign : uint8_t { NoSign, Figures, Common, Cut };
	ESign Sign = NoSign;                            // the time signature as printed at this bar
	float Width = 0;                                // printed width in staff spaces, 0 if unknown
	uint8_t Blank = 0;                              // bit k: the page leaves staff k empty, without even a rest
	int Written = -1, Pass = 1;                     // in an unfolded score: the printed bar
};

// One notehead or rest as engraved. Tied notes stay separate here, unlike in FScore::Notes.
struct FSheetNote
{
	double Beat = 0, Length = 1;
	int Pitch = 60;
	int Step = -1, Octave = 4, Alter = 0;    // Step 0 is C. -1 leaves the spelling to the engraver
	int Staff = 0, Voice = 1, Hand = -1;
	int Type = -1, Dots = 0;                 // 0 whole, 1 half, 2 quarter. -1 follows from Length
	int Actual = 1, Normal = 1;              // tuplet ratio
	bool bRest = false, bGrace = false, bWholeBar = false;
	bool bTie = false, bContinued = false;   // tied to the next note, or from the one before
	int Source = -1;                         // the note in FScore::Notes that sounds
	int Stroke = -1;                         // corresponding performed attack, including ornaments
	double At = -1, AtEnd = -1;              // beats actually played, for a quantized performance
	int Bar = -1;                            // printed bar, -1 follows from Beat
	// What the source shows. Nothing here is needed to engrave a score that has no page behind it.
	int Stem = 0;                            // 1 up, -1 down, 0 leaves it to the engraver
	int Beam = -1;                           // notes under one beam share a number
	int BeamLeft = 0, BeamRight = 0;         // strokes reaching each way
	uint32_t Marks = 0;                      // signs of the chord, as in FNote
	int MarksAbove = 0;                      // 1 above, -1 below, 0 leaves it to the engraver
	int Tremolo = 0, Shake = 0;              // as in FNote
	bool bPrinted = false;                   // an accidental is drawn even where the bar already implies it
	bool bSlash = false;                     // through the stem of a grace note
	int Shift = 0;                           // octaves it sounds above the place it is drawn, under an octave line
	int Order = 0;                           // of a grace note, as in FNote
	float Place = 99;                        // of a rest: staff spaces above where it usually stands, 99 if unknown
	enum : uint8_t { TupletStart = 1, TupletStop = 2, TupletBracket = 4, TupletHidden = 8 };
	uint8_t Tuplet = 0;
	int RollNumber = 0;                  // shared MusicXML arpeggio across staves
};

struct FSheetSlur { int First = -1, Last = -1; int Above = 0; };   // sheet notes at both ends
struct FSheetClef { double Beat = 0; int Bar = 0, Staff = 0, Clef = 0; };   // 0 G2, 1 F4, 2 C3, 3 C4

/** Something printed beside the notes that belongs to a moment instead of a note. */
struct FSheetSign
{
	enum EKind : uint8_t { Dynamic, Grow, Fade, Pedal, PedalUp, Words, Fermata, Segno, Coda };
	EKind Kind = Dynamic;
	double Beat = 0, End = 0;
	int Bar = 0, Staff = 0;
	bool bAbove = false;
	float Height = 0;                        // staff spaces above the middle line of its staff, 0 leaves it to the engraver
	std::string Text;
	// How the page prints its words.
	enum EStyle : uint8_t { Plain, Italic = 1, Bold = 2, Unknown = 4 };
	uint8_t Style = Unknown;
	float Size = 0, Shift = 0;               // staff spaces, Shift is from the first note they stand at
};

// Linear segments for the visual playhead. Audio and notation use the same clock.
struct FBeatPoint { double Time, Beat; };

struct FScore
{
	std::vector<FNote> Notes;
	std::vector<FDynamic> Dynamics;
	std::vector<FHairpin> Hairpins;
	std::vector<FPedal> Pedals;
	std::vector<FTechnique> Techniques;
	std::vector<FTempo> Tempos;
	std::vector<FTempoRamp> Ramps;
	std::vector<FBar> Bars;
	std::vector<int> Programs;   // General MIDI, one per part
	std::vector<FSheetNote> Sheet;
	std::vector<FSheetSlur> SheetSlurs;
	std::vector<FSheetClef> SheetClefs;
	std::vector<FSheetSign> SheetSigns;
	bool bPage = false;          // clefs, beams, stems, octave lines and tuplet numbers are the source's own
};

/** One printed bar being played. */
struct FVisit { int Bar = 0, Pass = 1; double Beat = 0, Length = 0; };

/** The order in which the printed bars are played. Malformed signs never lose a bar or run in a circle. */
std::vector<FVisit> Route(const std::vector<FBar>& Bars);
/** For every repeat end the bar it goes back to, -1 elsewhere. */
std::vector<int> RepeatTargets(const std::vector<FBar>& Bars);
/** The score as it is heard: repeats played out and tremolos between chords written as strokes. No sheet. */
FScore Unfold(const FScore& Written, const std::vector<FVisit>& Visits);
/** The written level at a beat, hairpins included. */
float LevelAt(const FScore& Score, int Part, int Staff, double Beat);
/** Whether playing in this order is simply reading the page once. */
bool IsPlain(const std::vector<FVisit>& Visits);

struct FOptions
{
	float Humanize = 1;          // 0 plays the written rhythm exactly
	float Expression = 1;        // 0 keeps only the written dynamics
	uint32_t Seed = 1;
};

struct FEvent
{
	double Time = 0;             // seconds
	uint8_t Status = 0, Data1 = 0, Data2 = 0;
	int Note = -1;               // the written note it plays
	bool IsOn() const { return (Status & 0xf0) == 0x90 && Data2; }
	bool IsOff() const { return (Status & 0xf0) == 0x80; }
};

struct FPerformanceCounts
{
    int Written = 0;
    int Unisons = 0;
    int Strokes = 0;
    int CloseStrikes = 0;
    std::vector<std::pair<int, int>> Same;       // unisons: a note that is not struck, and the one that sounds for it
    std::vector<int> Plain;                      // ornamented notes with no room for their ornament
};

/** Literal beat lengths and explicit tempo, dynamics, programs and controllers. */
std::vector<FEvent> Straight(const FScore& Score, std::vector<FBeatPoint>& Clock, FPerformanceCounts* Counts = nullptr);
std::vector<FEvent> Perform(const FScore& Score, const FOptions& Options, std::vector<FBeatPoint>* ClockPoints = nullptr, FPerformanceCounts* Counts = nullptr);

/** The channel a part plays on. The first is left free for the live player. */
int ChannelFor(int Part);
bool IsKeyboard(int Program);
}
