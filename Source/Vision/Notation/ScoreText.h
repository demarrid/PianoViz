#pragma once
// A printed score as plain text, one object to a line, and back again.
// The importer's diagnostics write it, and the tools that check the page read it.
#include "Notation/Engraver.h"
#include "Performance/ScorePerformer.h"

#include <cstdio>
#include <sstream>
#include <string>

namespace ScoreText
{
inline std::string Write(const Performer::FScore& Score)
{
	std::string Out;
	char Buffer[512];
	const auto Add = [&](const char* Format, auto... Values) { std::snprintf(Buffer, sizeof(Buffer), Format, Values...); Out += Buffer; Out += '\n'; };
	Add("page %d", int(Score.bPage));
	for (const auto& B : Score.Bars)
		Add("bar %.5f %.5f %d %d %.4f %d %d %d %u %d %d %d %d %d %d %.2f %d %d", B.Beat, B.Length, B.BeatType, B.Fifths, B.Meter, int(B.bRepeatStart), int(B.bRepeatEnd),
			B.Times, B.Ending, int(B.bEndingStart), int(B.bEndingStop), int(B.bEndingOpen), int(B.Jump), int(B.Line), int(B.bSystem), double(B.Width), int(B.Sign), int(B.Blank));
	for (const auto& N : Score.Sheet)
		Add("note %.5f %.5f %d %d %d %d %d %d %d %d %d %d %d %d %d %d %d %d %d %d %d %d %d %d %u %d %d %d %d %d %d %d %d %.1f %d", N.Beat, N.Length, N.Pitch, N.Step, N.Octave, N.Alter,
			N.Staff, N.Voice, N.Hand, N.Type, N.Dots, N.Actual, N.Normal, int(N.bRest), int(N.bGrace), int(N.bWholeBar), int(N.bTie), int(N.bContinued), N.Source,
			N.Bar, N.Stem, N.Beam, N.BeamLeft, N.BeamRight, N.Marks, N.MarksAbove, N.Tremolo, N.Shake, int(N.bPrinted), int(N.bSlash), N.Shift, N.Order, int(N.Tuplet), double(N.Place), N.RollNumber);
	for (const auto& S : Score.SheetSlurs) Add("slur %d %d %d", S.First, S.Last, S.Above);
	for (const auto& C : Score.SheetClefs) Add("clef %.5f %d %d %d", C.Beat, C.Bar, C.Staff, C.Clef);
	for (const auto& S : Score.SheetSigns)
		Add("sign %d %.5f %.5f %d %d %d %.2f %s", int(S.Kind), S.Beat, S.End, S.Bar, S.Staff, int(S.bAbove), double(S.Height), S.Text.substr(0, 200).c_str());
	return Out;
}

inline Performer::FScore Read(std::istream& In)
{
	Performer::FScore Score;
	std::string Row;
	while (std::getline(In, Row))
	{
		std::istringstream Fields(Row);
		std::string Kind;
		Fields >> Kind;
		const auto Flag = [&](bool& Into) { int Value = 0; Fields >> Value; Into = Value != 0; };
		if (Kind == "page") Flag(Score.bPage);
		else if (Kind == "bar")
		{
			auto& B = Score.Bars.emplace_back();
			int Jump = 0, Edge = 0, Sign = 0, Blank = 0;
			Fields >> B.Beat >> B.Length >> B.BeatType >> B.Fifths >> B.Meter;
			Flag(B.bRepeatStart); Flag(B.bRepeatEnd);
			Fields >> B.Times >> B.Ending;
			Flag(B.bEndingStart); Flag(B.bEndingStop); Flag(B.bEndingOpen);
			Fields >> Jump >> Edge;
			Flag(B.bSystem);
			Fields >> B.Width >> Sign >> Blank;
			B.Blank = uint8_t(Blank);
			B.Sign = Performer::FBar::ESign(Sign);
			B.Jump = uint8_t(Jump); B.Line = Performer::FBar::ELine(Edge); B.Written = int(Score.Bars.size()) - 1;
		}
		else if (Kind == "note")
		{
			auto& N = Score.Sheet.emplace_back();
			int Tuplet = 0;
			Fields >> N.Beat >> N.Length >> N.Pitch >> N.Step >> N.Octave >> N.Alter >> N.Staff >> N.Voice >> N.Hand >> N.Type >> N.Dots >> N.Actual >> N.Normal;
			Flag(N.bRest); Flag(N.bGrace); Flag(N.bWholeBar); Flag(N.bTie); Flag(N.bContinued);
			Fields >> N.Source >> N.Bar >> N.Stem >> N.Beam >> N.BeamLeft >> N.BeamRight >> N.Marks >> N.MarksAbove >> N.Tremolo >> N.Shake;
			Flag(N.bPrinted); Flag(N.bSlash);
			Fields >> N.Shift >> N.Order >> Tuplet >> N.Place;
			N.Tuplet = uint8_t(Tuplet);
			Fields >> N.RollNumber;
		}
		else if (Kind == "slur") { auto& S = Score.SheetSlurs.emplace_back(); Fields >> S.First >> S.Last >> S.Above; }
		else if (Kind == "clef") { auto& C = Score.SheetClefs.emplace_back(); Fields >> C.Beat >> C.Bar >> C.Staff >> C.Clef; }
		else if (Kind == "sign")
		{
			auto& S = Score.SheetSigns.emplace_back();
			int Shape = 0;
			Fields >> Shape >> S.Beat >> S.End >> S.Bar >> S.Staff;
			Flag(S.bAbove);
			Fields >> S.Height;
			Fields.ignore(1);
			std::getline(Fields, S.Text);
			S.Kind = Performer::FSheetSign::EKind(Shape);
		}
	}
	return Score;
}

/** What the engraver put on every line of music. */
inline std::string Items(const std::vector<Engraver::FSystem>& Systems)
{
	std::string Out;
	char Buffer[256];
	for (size_t i = 0; i < Systems.size(); ++i)
	{
		const auto& S = Systems[i];
		std::snprintf(Buffer, sizeof(Buffer), "system %d %.4f %.4f %d %d %.3f %.3f %.3f %.3f %.3f\n", int(i), S.Start, S.End, S.First, S.Last, double(S.Width), double(S.Top), double(S.Bottom), double(S.Treble), double(S.Bass));
		Out += Buffer;
		for (const auto& Column : S.Columns) { std::snprintf(Buffer, sizeof(Buffer), "column %.4f %.3f\n", Column.Beat, double(Column.X)); Out += Buffer; }
		for (const auto& I : S.Items)
		{
			std::snprintf(Buffer, sizeof(Buffer), "item %d %d %x %.3f %.3f %.3f %.3f %.3f %.3f %d %d ", int(I.Kind), I.Note, I.Code, double(I.X), double(I.Y), double(I.X2), double(I.Y2), double(I.Size), double(I.Size2), int(I.bHead), int(I.Style));
			Out += Buffer;
			if (I.Kind == Engraver::FItem::Words) Out += S.Words[I.Code];
			Out += '\n';
		}
	}
	return Out;
}
}
