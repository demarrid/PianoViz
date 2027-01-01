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
	/** G7/B, Dm, F#dim7 */
	std::string Symbol() const;
	/** V65/V, I64, vii°7 */
	std::string Numeral() const;
};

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

enum EShow : int { Numerals = 1, Symbols = 2, Rhythm = 4 };

/** Write the analysis under and above the engraved lines of music: numerals below the bass staff, with the key at
    every change and cadences under them; chord symbols above the treble staff; the rhythmic habit of each section
    and hemiola brackets above everything. The lines grow to hold them. */
void Annotate(std::vector<Engraver::FSystem>& Systems, const FAnalysis& Analysis, int Show);
}
