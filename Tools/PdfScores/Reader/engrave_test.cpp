// Lays out a score written by the importer's -Sheet diagnostic: engrave_test in.sheet out.items width [source] [plain]
#include "Notation/Engraver.h"
#include "Notation/ScoreText.h"

#include <cstring>
#include <fstream>

int main(int Count, char** Args)
{
	if (Count < 4) return 1;
	std::ifstream In(Args[1]);
	const Performer::FScore Score = ScoreText::Read(In);
	Engraver::FSetting Setting;
	for (int i = 4; i < Count; ++i)
	{
		if (!std::strcmp(Args[i], "source")) Setting.bSourceLines = true;
		if (!std::strcmp(Args[i], "plain")) Setting.bNumbers = false;
	}
	std::ofstream(Args[2]) << ScoreText::Items(Engraver::Layout(Score, float(std::atof(Args[3])), Setting));
	return 0;
}
