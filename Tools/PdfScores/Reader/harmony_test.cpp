// Analyses a score written by the importer's -Sheet diagnostic, as the game does: harmony_test in.sheet out.txt [items width]
// One chord a line: bar, beat, length, symbol, numeral, key, function, cadence. Then figurations and hemiolas.
// With "items" it also lays the score out with the analysis written in, as engrave_test does.
#include "Notation/Engraver.h"
#include "Notation/Harmony.h"
#include "Notation/ScoreText.h"

#include <cstdio>
#include <cstring>
#include <fstream>

int main(int Count, char** Args)
{
	if (Count < 3) return 1;
	std::ifstream In(Args[1]);
	const Performer::FScore Score = ScoreText::Read(In);
	const Harmony::FAnalysis A = Harmony::Analyse(Score.Sheet, Score.Bars);
	std::ofstream Out(Args[2]);
	char Line[512];
	for (const auto& K : A.Keys) Out << "key " << Harmony::KeyName(K) << '\n';
	for (const auto& C : A.Chords)
	{
		if (C.Root < 0) continue;
		std::snprintf(Line, sizeof(Line), "chord %d %.4f %.4f %s %s %s %s %s\n", C.Bar, C.Beat - Score.Bars[C.Bar].Beat, C.Length, C.Symbol().c_str(),
			C.Numeral().c_str(), Harmony::KeyName(C.Key).c_str(), C.Function.c_str(), C.Cadence.empty() ? "-" : C.Cadence.c_str());
		Out << Line;
	}
	for (const auto& F : A.Figurations)
	{
		Out << "figuration " << F.First << ' ' << F.Last << ' ' << F.Staff;
		for (int P : F.Pattern) Out << ' ' << P;
		std::snprintf(Line, sizeof(Line), " | %.3f %d %.3f %s | %s\n", double(F.Share), F.Texture, double(F.TextureShare), F.Division.c_str(), F.Name.c_str());
		Out << Line;
	}
	for (const auto& H : A.Hemiolas) Out << "hemiola " << H.first << ' ' << H.second << '\n';
	if (Count >= 5 && !std::strcmp(Args[3], "items"))
	{
		auto Systems = Engraver::Layout(Score, float(std::atof(Args[4])));
		Harmony::Annotate(Systems, A, Harmony::Numerals | Harmony::Symbols | Harmony::Rhythm);
		std::ofstream(std::string(Args[2]) + ".items") << ScoreText::Items(Systems);
	}
	return 0;
}
