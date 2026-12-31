#pragma once
// What a page says beyond its notes: where pieces, movements and sections begin, and the tempo, dynamics, phrasing and pedal
// written around the staves. Tools/Performance/pages.py finds it, the player may correct it, and only ML playback uses it.
// Plain C++ with no engine types.
#include "Performance/ScorePerformer.h"

namespace ScoreMap
{
constexpr int Version = 2;

struct FSpan { std::string Kind, Title; int Bar = 0, End = 0; };

struct FPiece
{
	std::string Id, Kind, Title, TempoText, TempoFrom, Evidence;
	int Number = 0, Bar = 0, End = 0;          // bars of the whole document, End exclusive
	int Page = 1, LastPage = 1;
	double Share = 0;                          // height on the page where it starts, 0 top to 1 bottom
	double Confidence = 1, BPM = 0;            // quarter notes a minute
	int Beats = 4, Unit = 4, Fifths = 0;
	bool bManual = false;
	std::vector<FSpan> Sections;
};

struct FMark
{
	std::string Kind;
	int Bar = 0, LastBar = 0, Staff = -1;
	double Beat = 0, LastBeat = 0, Value = 0, Confidence = 1;
	bool bAbove = false;
};

/** A line of music on its page. Heights run from 0 at the top to 1 at the bottom. */
struct FSystem { int Bar = 0, Page = 1, Index = 1; double Top = 0, Bottom = 1; };

struct FMap
{
	std::string Release, Title, Kind;
	int Bars = 0;
	std::vector<FPiece> Pieces;
	std::vector<FMark> Marks;
	std::vector<FSystem> Systems;              // by first bar

	const FSystem* SystemAt(int Bar) const;
	bool Read(const std::string& Text);
	int PieceAt(int Bar) const;

	// Corrections. Each returns false and changes nothing when it makes no sense.
	bool Split(int Bar, const std::string& Title, double BPM = 0);
	bool Merge(int Piece);                     // with the one before
	bool Move(int Piece, int Bar);             // where it begins
	bool Rename(int Piece, const std::string& Title);
	bool SetTempo(int Piece, double BPM);

	/** A bar as "page system offset", which survives a new reading of the page that counts bars differently. */
	std::string Place(int Bar) const;
	int Find(const std::string& Place) const;  // -1 when there is no such place
	void Settle();                             // pages and heights of every piece, after a change
};

/** What the player corrected, in order. Kept apart from the reading, so that a new reading takes it over. */
struct FEdit { std::string Kind, Place, To, Title; int Bar = 0, ToBar = 0; double BPM = 0; };
struct FEdits
{
	int Bars = 0;                              // of the reading the bar numbers belong to
	std::vector<FEdit> List;
	bool Read(const std::string& Text);
	std::string Write() const;
	/** Carries out one correction and remembers it. */
	bool Do(FMap& Map, FEdit Edit);
	/** Repeats all of them on a fresh map. Returns how many no longer fit. */
	int Apply(FMap& Map) const;
};

/** A phrase mark or long slur, kept whole. FNote::Slur keeps the innermost one. */
struct FArc { double Start, End; int Staff; };

struct FEnriched
{
	Performer::FScore Score;
	std::vector<FArc> Arcs;
	std::vector<std::pair<double, double>> SoftPedal;  // beats played una corda
	std::vector<std::pair<double, float>> Feel;        // beat, level suggested by a word such as dolce
};

/** Adds the map's marks to a score whose first bar is bar `First` of the document. Marks already in the score win. */
FEnriched Enrich(const Performer::FScore& Score, const FMap& Map, int First);
}
