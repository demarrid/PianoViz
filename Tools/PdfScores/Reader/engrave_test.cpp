// Lays out a score written by the importer's -Sheet diagnostic: engrave_test in.sheet out.items width [source] [plain]
// With played the notes are written down afresh, as the game does with a performance, and out is a score again.
#include "Notation/Engraver.h"
#include "Notation/ScoreText.h"

#include <cmath>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <map>

int main(int Count, char** Args)
{
	if (Count < 4) return 1;
	std::ifstream In(Args[1]);
	const Performer::FScore Score = ScoreText::Read(In);
	if (Count > 4 && !std::strcmp(Args[4], "played"))
	{
		std::vector<Engraver::FPlayed> Notes;
		std::map<int, size_t> Held;                     // by pitch, where a tie goes on
		for (const auto& Note : Score.Sheet)
		{
			if (Note.bRest || Note.bGrace) continue;
			const auto From = Held.find(Note.Pitch);
			if (Note.bContinued && From != Held.end() && std::abs(Notes[From->second].Beat + Notes[From->second].Length - Note.Beat) < .01) Notes[From->second].Length += Note.Length;
			else { Held[Note.Pitch] = Notes.size(); Notes.push_back({Note.Pitch, Note.Beat, Note.Length, Note.Staff, Note.Hand}); }
		}
		Performer::FScore Written;
		Written.Bars = Score.Bars;
		Written.Sheet = Engraver::Transcribe(Notes, Written.Bars);
		std::ofstream(Args[2]) << ScoreText::Write(Written);
		return 0;
	}
	Engraver::FSetting Setting;
	for (int i = 4; i < Count; ++i)
	{
		if (!std::strcmp(Args[i], "source")) Setting.bSourceLines = true;
		if (!std::strcmp(Args[i], "plain")) Setting.bNumbers = false;
	}
	std::ofstream(Args[2]) << ScoreText::Items(Engraver::Layout(Score, float(std::atof(Args[3])), Setting));
	return 0;
}
