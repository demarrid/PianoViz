#pragma once
// Turns a written score into a performance: timed MIDI for the instrument.
// Plain C++ with no engine types. See ScorePerformer.cpp for the interpretation.
#include <cstdint>
#include <string>
#include <vector>

namespace Performer
{
enum Mark : uint32_t
{
	Staccato = 1, Staccatissimo = 2, Tenuto = 4, Accent = 8, Marcato = 16, Fermata = 32,
	Trill = 64, Mordent = 128, InvertedMordent = 256, Turn = 512, Arpeggio = 1024, ArpeggioDown = 2048,
	Grace = 4096, Sforzando = 8192,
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
	int Hand = -1;         // 0 right, 1 left, -1 when the source does not say
	int Id = -1;           // place in FScore::Notes, filled in by Perform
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
struct FBar { double Beat = 0, Length = 4; int BeatType = 4; int Fifths = 0; double Meter = 0; };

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
};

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

/** Literal beat lengths and explicit tempo, dynamics, programs and controllers. */
std::vector<FEvent> Straight(const FScore& Score, std::vector<FBeatPoint>& Clock);

struct FPerformanceCounts
{
    int Written = 0;
    int Unisons = 0;
    int Strokes = 0;
    int CloseStrikes = 0;
};

std::vector<FEvent> Perform(const FScore& Score, const FOptions& Options, std::vector<FBeatPoint>* ClockPoints = nullptr, FPerformanceCounts* Counts = nullptr);

/** The channel a part plays on. The first is left free for the live player. */
int ChannelFor(int Part);
bool IsKeyboard(int Program);
}
