#pragma once
// What the music does, for the player to read under the sheet: local keys, chords with their Roman numerals
// (secondary dominants, sevenths, extensions, inversions), cadences, the rhythmic habit of each section and
// hemiolas. Plain C++ with no engine types, like the engraver it writes into.
//
// A port of Tools/PdfScores/Reader/theory.py, which the PDF reader uses as a prior. test_theory.py checks that
// both give the same labels. See Tools/PdfScores/Reader/THEORY.md.
#include "Notation/Engraver.h"
#include "Performance/ScorePerformer.h"

#include <string>
#include <vector>

namespace Harmony
{
struct FKey { int Tonic = 0; bool bMinor = false; bool operator==(const FKey& O) const { return Tonic == O.Tonic && bMinor == O.bMinor; } };

struct FChord
{
	double Beat = 0, Length = 0;      // quarters, as the sheet counts them
	int Bar = 0;
	int Root = -1, Bass = -1;         // pitch classes, -1 for silence
	int Quality = 0;                  // index into the qualities below
	int Inversion = 0;
	std::vector<std::string> Extensions;   // 9, b13 ...
	FKey Key;
	std::string Roman;                // V, vii°, It+6, N, with /target for a secondary chord
	std::string Figure;               // 6, 64, 7, 65, 43, 42
	std::string Function;             // tonic, predominant, dominant, secondary, chromatic
	std::string Cadence;              // PAC, IAC, HC, DC, PC where a phrase closes
	bool bCadential64 = false;
	int Top = -1;                     // pitch class of the highest note at the start
	bool bFifth = true;               // the fifth above the root sounds
	float Fit = 0;
	float Sure = 0;                   // 0 to 1: how well the notes say this chord and no other
	float Tension = 0;                // 0 at rest on the tonic, 1 where it most wants to go on
	/** G7/B, Dm, F#dim7 */
	std::string Symbol() const;
	/** V65/V, I64, vii°7 */
	std::string Numeral() const;
};

/** Where a phrase closes, or turns away from closing. Judged from the harmony together with what the notes do there:
    a long last note, silence, the bar, the end of a section. A dominant going to its tonic in the middle of things is none. */
struct FClose
{
	enum EKind : uint8_t { Perfect, Imperfect, Half, Deceptive, Plagal, Evaded };
	EKind Kind = Perfect;
	double Beat = 0;                  // of the arrival
	int Chord = 0;                    // the arrival. The next two are where its dominant and its preparation begin
	int Dominant = 0, Prepare = 0;
	float Sure = 0, Weight = 0;       // how certain, and how much hangs on it in the whole section
};
extern const char* const CloseNames[];

/** What a note is to the chord it sounds in, by how it is reached and left. */
enum class ERole : uint8_t { Chord, Extension, Suspension, Retardation, Passing, Neighbor, Appoggiatura, Escape, Anticipation, Incomplete, Unexplained };
extern const char* const RoleNames[];
struct FHeard { double Beat = 0; int Pitch = 60, Staff = 0; ERole Role = ERole::Chord; };

struct FFiguration
{
	int First = 0, Last = 0;          // bars of the section, the last excluded
	int Staff = 0;
	double Beat = 1;
	std::vector<int> Pattern;         // onsets of the usual beat in 48ths of a quarter
	float Share = 0;
	int Texture = 0;                  // notes struck together, usually
	float TextureShare = 0;
	std::string Division, Name;       // triplet or duplet; "triplet eighths"
};

struct FAnalysis
{
	std::vector<FKey> Keys;           // one a bar
	std::vector<float> KeySure;       // 0 to 1, one a bar
	std::vector<FClose> Closes;
	std::vector<FHeard> Heard;        // every sounding note, by staff, beat and pitch
	std::vector<FChord> Chords;
	std::vector<std::pair<int, int>> Sections;
	std::vector<FFiguration> Figurations;
	std::vector<std::pair<int, int>> Hemiolas;   // first and last bar
};

/** The name of a key: C, Eb, f#. */
std::string KeyName(const FKey& Key);
/** SYMBOL of a quality: "", m, dim, +, 7, maj7, m7, m7b5, dim7, sus4. */
const char* QualityName(int Quality);

/** Analyse the written notes of a sheet. Rests, grace notes and tied continuations are left out. */
FAnalysis Analyse(const std::vector<Performer::FSheetNote>& Sheet, const std::vector<Performer::FBar>& Bars);
/** The same for notes in the order in which they are played, so that a bar that comes back is judged by what follows it that time. */
FAnalysis Analyse(const std::vector<Performer::FNote>& Notes, const std::vector<Performer::FBar>& Bars);
/** The chord that sounds at a beat, or -1. */
int ChordAt(const FAnalysis& Analysis, double Beat);

enum EShow : int { Numerals = 1, Symbols = 2, Rhythm = 4 };

/** Write the analysis under and above the engraved lines of music: numerals below the bass staff, with the key at
    every change and cadences under them; chord symbols above the treble staff; the rhythmic habit of each section
    and hemiola brackets above everything. The lines grow to hold them. */
void Annotate(std::vector<Engraver::FSystem>& Systems, const FAnalysis& Analysis, int Show);
}
