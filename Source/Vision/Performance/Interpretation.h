#pragma once
// A learned, adjustable interpretation of a score. Plain C++ with no engine types, shared by the game, the offline
// renderer and the training tools, so that all three hear the same musician. See Interpretation.cpp for the method.
#include <array>
#include <memory>

#include "Performance/ScoreMap.h"

namespace Interpretation
{
constexpr int StyleVersion = 1;

enum class EGroup : uint8_t { Timing, Dynamics, Articulation, Pedal, Character, Instrument, Count };
extern const char* const GroupNames[];

enum EKnob : int
{
	Strength, Rubato, RubatoScale, Breath, Elasticity, Cadence, Momentum, Micro, Precision, Hands, MelodyLead, ChordSpread, Rolling, Pause, Hold,
	Range, Contrast, PhraseShape, Crescendo, Accents, Melody, Bass, Softness, Inner, Voicing, Repeats, Touch,
	Legato, Shortness, NoteLength, Overlap, Release, PhraseGap, RepeatGap, OrnamentSpeed, OrnamentLevel, GraceTime, Appoggiatura,
	PedalDepth, PedalLength, PedalTiming, PedalClear, HalfPedal, Harmony, Blur, SoftPedal,
	Learned, Reference, Markings, Structure, Freedom, Consistency, Variation,
	HarmonicPhrasing, CadenceEmphasis, TensionShape, HarmonicVoicing, HarmonicPedal,
	Brightness, Hammer, Resonance, Sympathy, Damper, Noise, Width, Ambience, Reverb, Distance,
	KnobCount
};

struct FKnob
{
	const char* Id;              // stays the same across versions, used in saved presets
	const char* Name;
	EGroup Group;
	float Min, Max, Default, Step;
	const char* Unit;
	bool bSimple;                // shown in the simple view
	const char* Tip;
	int Controller = 0;          // MIDI controller for instrument settings
};
extern const FKnob Knobs[KnobCount];
/** What an instrument setting sends to its MIDI controller. */
int ToneValue(int Knob, float Value);
int FindKnob(const std::string& Id);

struct FStyle
{
	std::array<float, KnobCount> V;
	FStyle();
	float& operator[](EKnob K) { return V[K]; }
	float operator[](EKnob K) const { return V[K]; }
	bool operator==(const FStyle&) const = default;
	void Tidy();                 // into range
};
FStyle Blend(const FStyle& A, const FStyle& B, float Share);

struct FPreset { const char* Id; const char* Name; const char* Note; FStyle Style; };
const std::vector<FPreset>& Factory();
const FPreset* FindPreset(const std::string& Id);

constexpr int Traits = 12;        // numbers that tell one learned player from another

/** One recording, measured: how its tempo and touch moved through the score. */
struct FProfile
{
	std::string Id, Name, Score, Reading;                  // Reading: the release of the reading whose bars it counts
	std::array<float, Traits> Trait{};
	double BPM = 0;
	float Confidence = 1;
	struct FPoint { int Bar; float Beat, Slow, Level; };
	struct FTouch { int Bar; float Beat; int Pitch; float Level, Offset; };
	struct FPlace { float Time; int Bar; float Beat; };     // where the sound of the recording is in the music
	std::vector<FPoint> Curve;
	std::vector<FTouch> Notes;
	struct FFoot { int Bar; float Beat, Down; };           // share of the time until the next attack with the pedal down
	std::vector<FFoot> Feet;
	std::vector<FPlace> Sound;
	int FirstBar() const { return Curve.empty() ? 0 : Curve.front().Bar; }
	int LastBar() const { return Curve.empty() ? -1 : Curve.back().Bar; }
	bool Read(const std::string& Text);
};
using FProfilePtr = std::shared_ptr<const FProfile>;

/** Weights trained offline by Tools/Performance/learn.py. */
struct FModel
{
	struct FLayer { int In = 0, Out = 0; std::vector<float> W, B; std::vector<std::pair<int, int>> Span; };   // Span: outputs that each input reaches
	int EventInputs = 0, NoteInputs = 0, Width = 0, Blocks = 0;
	std::vector<float> EventMean, EventScale, NoteMean, NoteScale, TargetScale;
	FLayer Enter, EventOut, NoteHidden, NoteOut;
	std::vector<FLayer> Conv, Film, Mix;       // Conv has In = Width * 3
	std::array<float, Traits> Average{};
	std::string Release;
	bool bPedal = false;                       // knows the foot from the room. Models before version 2 did not
	bool Read(const std::vector<uint8_t>& Bytes);
	bool Ready() const { return Width > 0; }
};
using FModelPtr = std::shared_ptr<const FModel>;

constexpr int EventFeatures = 48, NoteFeatures = 28;

struct FNoteInfo
{
	int Id = -1, Event = 0, Pitch = 60, Hand = 0, Voice = 1, Part = 0, Slur = -1, GraceOrder = 0, Tremolo = 0;
	bool bGraceShared = false;
	uint32_t Marks = 0;
	double Beat = 0, Length = 1;
	float Velocity = -1;                       // already performed, from a MIDI file
	bool bMelody = false, bBass = false, bSlurEnd = false, bRepeat = false;
	float Rank = 0;                            // 0 lowest to 1 highest among the notes struck together by one hand
	int Next = -1, Before = -1;                // neighbour in the same voice
	int Together = 1;
};

struct FEventInfo { double Beat = 0, Gap = 1; int First = 0, Count = 0, Phrase = 0, Piece = 0; float Change = 0, Arch = 0, Written = 4; uint32_t Content = 0; bool bSilentAfter = false; };
struct FPhrase { double Start, End, Peak; float Strength; };

/** Everything about a score that does not depend on how it is played. Built once, then shared between threads. */
struct FAnalysis
{
	ScoreMap::FEnriched Text;
	std::vector<Performer::FBeatPoint> Nominal;
	std::vector<Performer::FEvent> Controllers;  // from a MIDI file
	std::vector<FNoteInfo> Notes;                // sorted by event, then pitch. Grace notes follow in Graces
	std::vector<FNoteInfo> Graces;
	std::vector<FEventInfo> Events;
	std::vector<FPhrase> Phrases;
	std::vector<double> Pieces, Sections;        // beats where they begin, with the end of the score last
	std::vector<float> EventX, NoteX;            // features for the model
	int FirstBar = 0;
	double End = 0;
	float Grid = 1;                              // 1 for notation, less for a MIDI file that was really played
	bool bPlayed = false;
	std::vector<std::pair<int, int>> Same;       // unisons between voices: the silent note and the one that sounds for it
	std::shared_ptr<const struct FLevels> Levels;
	std::shared_ptr<const struct FHarmonicPlan> Harmony; // see InterpretationHarmony.cpp
	std::shared_ptr<struct FForesight> Foresight; // the model's predictions, kept between changes of the settings
	double Seconds(double Beat) const;
	int BarAt(double Beat) const;                 // as played: a repeated bar counts again
	int VisitOf(int Printed) const;               // where a printed bar is played first, -1 past the end
};
using FAnalysisPtr = std::shared_ptr<const FAnalysis>;

FAnalysisPtr Analyse(const Performer::FScore& Score, const ScoreMap::FMap* Map, int FirstBar);
/** A MIDI file: events with seconds, and the beats of its tempo map. */
FAnalysisPtr Analyse(const std::vector<Performer::FEvent>& Midi, const std::vector<Performer::FBeatPoint>& Clock, const Performer::FScore* Score);

struct FPick { FProfilePtr Profile; float Weight = 1; };

/** A stretch of the score with its own settings. Later regions win where they overlap. */
struct FRegion
{
	double Start = 0, End = 1e18;
	FStyle Style;
	std::vector<FPick> Profiles;
	double BPM = 0;                              // 0 leaves the written tempo
};

/** Why a note sounds as it does, as far as the harmony has a say in it. Steps of velocity, and the share by which the time is wider. */
struct FReason { int Note = -1, Event = 0; float Tension = 0, Cadence = 0, Voice = 0, Level = 0, Time = 0, Slow = 0; };

struct FPerformance
{
	std::vector<Performer::FEvent> Events;
	std::vector<Performer::FBeatPoint> Clock;
	int Pedals = 0, Rolls = 0;
	std::vector<std::pair<int, int>> Same;       // unisons: a note that is not struck, and the one that sounds for it
	std::vector<int> Plain;                      // ornamented notes with no room for their ornament
	std::vector<FReason> Reasons;                // one a note, only where the harmony is asked for
	float ReferenceShare = 0;                    // how much of the music a chosen recording covers
};

FPerformance Perform(const FAnalysis& Score, const std::vector<FRegion>& Regions, const FModel* Model, uint32_t Seed);

/** One line a note, with a heading: bar, visit, key, chord, cadence, certainty, and what each of them did to the note. */
std::string Explain(const FAnalysis& Score, const FPerformance& Performance);

/** Predictions of the model, one row per event (slow, level, ring) and note (level, offset, ring). For tests and training. */
void Predict(const FAnalysis& Score, const FModel& Model, const std::array<float, Traits>& Trait, std::vector<float>& Events, std::vector<float>& Notes);
}
