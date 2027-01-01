// Writes the PDF that the game exports: score_pdf_test in.sheet out.pdf folder-of-fonts [title]
#include "Notation/ScorePdf.h"
#include "Notation/ScoreText.h"

#include <fstream>
#include <iterator>

static std::string Bytes(const std::string& Path)
{
	std::ifstream In(Path, std::ios::binary);
	return {std::istreambuf_iterator<char>(In), {}};
}

int main(int Count, char** Args)
{
	if (Count < 4) return 1;
	std::ifstream In(Args[1]);
	const std::string Folder = std::string(Args[3]) + "/";
	ScorePdf::FFonts Fonts;
	Fonts.Music = Bytes(Folder + "Bravura.otf");
	const char* Names[] = {"Tinos-Regular.ttf", "Tinos-Italic.ttf", "Tinos-Bold.ttf", "SourceSerif4-Regular.ttf", "SourceSerif4-Semibold.ttf"};
	for (int i = 0; i < 5; ++i) Fonts.Faces[i] = Bytes(Folder + Names[i]);
	ScorePdf::FOptions Options;
	if (Count > 4) Options.Title = Args[4];
	const std::string Out = ScorePdf::Write(Engraver::Layout(ScoreText::Read(In), 126.f), Fonts, Options);
	std::ofstream(Args[2], std::ios::binary) << Out;
	return Out.empty() ? 2 : 0;
}
