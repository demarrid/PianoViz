#include "Notation/ScorePdf.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <map>

namespace ScorePdf
{
namespace
{
/** What a PDF needs to know of an OpenType file: which glyph a letter is, and how wide. */
class FFace
{
public:
	bool Open(const std::string& InBytes)
	{
		Bytes = &InBytes;
		if (InBytes.size() < 12) return false;
		const int Count = U16(4);
		for (int i = 0; i < Count; ++i)
		{
			const size_t Row = 12 + size_t(i) * 16;
			if (Row + 16 > InBytes.size()) return false;
			const size_t Start = U32(Row + 8), Length = U32(Row + 12);
			if (Start > InBytes.size() || Length > InBytes.size() - Start) return false;
			Tables[InBytes.substr(Row, 4)] = {Start, Length};
		}
		for (const char* Need : {"head", "hhea", "hmtx", "maxp", "cmap"}) if (!Tables.count(Need)) return false;
		Em = std::max(16, U16(At("head") + 18));
		for (int i = 0; i < 4; ++i) Box[i] = Scaled(S16(At("head") + 36 + size_t(i) * 2));
		Rise = Scaled(S16(At("hhea") + 4));
		Fall = Scaled(S16(At("hhea") + 6));
		Measured = U16(At("hhea") + 34);
		Glyphs = U16(At("maxp") + 4);
		return Measured > 0 && ReadLetters();
	}

	int Glyph(uint32_t Letter) const { const auto It = Letters.find(Letter); return It == Letters.end() ? 0 : It->second; }
	/** In thousandths of the size. */
	int Width(int Glyph) const { return Scaled(U16(At("hmtx") + size_t(std::min(Glyph, Measured - 1)) * 4)); }
	bool IsOutline() const { return Tables.count("CFF ") > 0; }
	/** The part that goes into the file. */
	std::string Program() const
	{
		if (!IsOutline()) return *Bytes;
		const auto& Table = Tables.at("CFF ");
		return Bytes->substr(Table.first, Table.second);
	}

	int Rise = 0, Fall = 0, Box[4] = {};

private:
	size_t At(const char* Name) const { return Tables.at(Name).first; }
	int U8(size_t i) const { return i < Bytes->size() ? uint8_t((*Bytes)[i]) : 0; }
	int U16(size_t i) const { return U8(i) << 8 | U8(i + 1); }
	int S16(size_t i) const { return int16_t(U16(i)); }
	uint32_t U32(size_t i) const { return uint32_t(U16(i)) << 16 | uint32_t(U16(i + 2)); }
	int Scaled(int Value) const { return int(std::lround(Value * 1000. / Em)); }

	bool ReadLetters()
	{
		const size_t Map = At("cmap");
		size_t Best = 0;
		int Kind = 0;
		for (int i = 0, Count = U16(Map + 2); i < Count; ++i)
		{
			const size_t Row = Map + 4 + size_t(i) * 8, Part = Map + U32(Row + 4);
			const int Platform = U16(Row), Format = U16(Part);
			if ((Platform != 0 && Platform != 3) || (Format != 4 && Format != 12) || Format < Kind) continue;
			Best = Part; Kind = Format;
		}
		if (Kind == 12)
		{
			const uint32_t Groups = std::min<uint32_t>(U32(Best + 12), 20000);
			for (uint32_t g = 0; g < Groups; ++g)
			{
				const size_t Row = Best + 16 + size_t(g) * 12;
				const uint32_t First = U32(Row), Last = std::min(U32(Row + 4), First + 65535), Start = U32(Row + 8);
				for (uint32_t c = First; c <= Last; ++c) Add(c, int(Start + c - First));
			}
		}
		else if (Kind == 4)
		{
			const int Twice = U16(Best + 6);
			for (int s = 0; s < Twice; s += 2)
			{
				const size_t Ends = Best + 14 + size_t(s), Starts = Ends + size_t(Twice) + 2, Deltas = Starts + size_t(Twice), Offsets = Deltas + size_t(Twice);
				const int First = U16(Starts), Last = U16(Ends), Delta = U16(Deltas), Offset = U16(Offsets);
				for (int c = First; c <= Last && c < 0xFFFF; ++c)
				{
					int Id = c;
					if (Offset)
					{
						Id = U16(Offsets + size_t(Offset) + size_t(c - First) * 2);
						if (!Id) continue;
					}
					Add(uint32_t(c), (Id + Delta) & 0xFFFF);
				}
			}
		}
		return !Letters.empty();
	}

	void Add(uint32_t Letter, int Glyph) { if (Glyph > 0 && Glyph < Glyphs) Letters.emplace(Letter, Glyph); }

	const std::string* Bytes = nullptr;
	std::map<std::string, std::pair<size_t, size_t>> Tables;
	std::map<uint32_t, int> Letters;
	int Em = 1000, Measured = 0, Glyphs = 0;
};

std::vector<uint32_t> Letters(const std::string& Text)
{
	std::vector<uint32_t> Out;
	for (size_t i = 0; i < Text.size();)
	{
		const uint8_t Lead = uint8_t(Text[i++]);
		const int More = Lead < 0x80 ? 0 : Lead >= 0xF0 ? 3 : Lead >= 0xE0 ? 2 : Lead >= 0xC0 ? 1 : -1;
		if (More < 0) continue;
		uint32_t Letter = More == 0 ? Lead : Lead & (0x3F >> More);
		int Got = 0;
		for (; Got < More && i < Text.size() && (uint8_t(Text[i]) & 0xC0) == 0x80; ++Got) Letter = Letter << 6 | (uint8_t(Text[i++]) & 0x3F);
		if (Got == More) Out.push_back(Letter);
	}
	return Out;
}

void Hex(std::string& Out, uint32_t Value)
{
	char Text[8];
	std::snprintf(Text, sizeof(Text), "%04X", unsigned(Value & 0xFFFF));
	Out += Text;
}

void HexLetter(std::string& Out, uint32_t Letter)
{
	if (Letter < 0x10000) { Hex(Out, Letter); return; }
	Hex(Out, 0xD800 + ((Letter - 0x10000) >> 10));
	Hex(Out, 0xDC00 + ((Letter - 0x10000) & 0x3FF));
}

/** A number the way PDF wants it: a point whatever the language of the PC, and no exponent. */
std::string Number(double Value)
{
	if (!std::isfinite(Value)) Value = 0;
	const long long Parts = std::llround(Value * 1000);
	const long long Size = Parts < 0 ? -Parts : Parts;
	std::string Out = (Parts < 0 ? "-" : "") + std::to_string(Size / 1000);
	if (const int Rest = int(Size % 1000))
	{
		char Tail[8];
		std::snprintf(Tail, sizeof(Tail), ".%03d", Rest);
		Out += Tail;
		while (Out.back() == '0') Out.pop_back();
	}
	return Out;
}

struct FFont
{
	FFace Face;
	const char* Name = "";
	std::map<int, uint32_t> Used;    // glyph to letter
	double Length(const std::string& Text, double Size) const
	{
		double Sum = 0;
		for (uint32_t Letter : Letters(Text)) Sum += Face.Width(Face.Glyph(Letter));
		return Sum * Size / 1000;
	}
};

class FPage
{
public:
	std::string Out;
	void Put(std::initializer_list<double> Values, const char* Verb)
	{
		for (double Value : Values) { Out += Number(Value); Out += ' '; }
		Out += Verb; Out += '\n';
	}
	void Text(FFont& Font, int Index, double X, double Y, double Size, const std::vector<uint32_t>& Words, double Grey = 0)
	{
		if (Words.empty() || Size <= 0) return;
		Put({Grey}, "g");
		Out += "BT /F" + std::to_string(Index) + " " + Number(Size) + " Tf ";
		Put({1, 0, 0, -1, X, Y}, "Tm");
		Out += '<';
		for (uint32_t Letter : Words)
		{
			const int Glyph = Font.Face.Glyph(Letter);
			Font.Used.emplace(Glyph, Letter);
			Hex(Out, uint32_t(Glyph));
		}
		Out += "> Tj ET\n";
	}
};
}

std::string Write(const std::vector<Engraver::FSystem>& Systems, const FFonts& Fonts, const FOptions& Options)
{
	using Engraver::FItem;
	if (Systems.empty()) return {};
	// F0 is the music, F1 to F5 the faces of the words.
	FFont Font[6];
	const char* Names[6] = {"Bravura", "Tinos", "Tinos-Italic", "Tinos-Bold", "SourceSerif4-Regular", "SourceSerif4-Semibold"};
	for (int i = 0; i < 6; ++i)
	{
		Font[i].Name = Names[i];
		if (!Font[i].Face.Open(i ? Fonts.Faces[i - 1] : Fonts.Music)) return {};
	}
	constexpr int Plain = 4, Strong = 5;
	const double Width = Options.Width, Height = Options.Height;
	double Widest = 1;
	for (const auto& S : Systems) Widest = std::max(Widest, double(S.Width));
	const double Usual = (Width - 60) / (Widest + 3);

	std::vector<FPage> Pages;
	double Y = Height;
	for (const auto& S : Systems)
	{
		double Left = -1, Right = S.Width + 2;
		for (const auto& I : S.Items)
		{
			const double Reach = I.Kind == FItem::Words && I.Code < S.Words.size() ? Font[1 + I.Style].Length(S.Words[I.Code], I.Size) : 3;
			Left = std::min(Left, double(I.X) - 1);
			Right = std::max({Right, I.X + Reach, double(I.X2)});
		}
		const double Space = std::min({Usual, (Width - 60) / (Right - Left), (Height - 100) / std::max(1., double(S.Bottom - S.Top))});
		const double Extent = (S.Bottom - S.Top) * Space;
		if (Pages.empty() || Y + Extent > Height - 36)
		{
			FPage& Page = Pages.emplace_back();
			Page.Put({1, 0, 0, -1, 0, Height}, "cm");     // y points down, as on the screen
			Page.Text(Font[Plain], Plain, Width - 40, Height - 18, 9, Letters(std::to_string(Pages.size())));
			Y = 32;
			if (Pages.size() == 1 && !Options.Title.empty())
			{
				const double Size = std::min(17., 17 * (Width - 60) / std::max(1., Font[Strong].Length(Options.Title, 17)));
				Page.Text(Font[Strong], Strong, 30, 36, Size, Letters(Options.Title));
				Y = 57;
			}
		}
		FPage& Page = Pages.back();
		const double X0 = 30 - Left * Space, Y0 = Y - Space * S.Top;
		Page.Put({0}, "g");
		Page.Put({0}, "G");
		for (const auto& I : S.Items)
		{
			double X = X0 + I.X * Space;
			const double Top = Y0 + I.Y * Space, R = X0 + I.X2 * Space, B = Y0 + I.Y2 * Space, Size = I.Size * Space;
			switch (I.Kind)
			{
			case FItem::Glyph: Page.Text(Font[0], 0, X, Top, 4 * Size, {I.Code}); break;
			case FItem::Line:
				Page.Put({Size}, "w"); Page.Put({X, Top}, "m"); Page.Put({R, B}, "l S");
				break;
			case FItem::Beam:
				Page.Put({0}, "g");
				Page.Put({X, Top - Size / 2}, "m"); Page.Put({R, B - Size / 2}, "l"); Page.Put({R, B + Size / 2}, "l"); Page.Put({X, Top + Size / 2}, "l f");
				break;
			case FItem::Tie:
			case FItem::Slur:
			{
				const bool bSlur = I.Kind == FItem::Slur;
				const double Lean = bSlur ? Engraver::SlurLean : .25, Lift = (bSlur ? double(I.Size) : double(Engraver::LiftOf(I))) * Space, Other = bSlur ? I.Size2 * Space : Lift;
				const double Thick = (bSlur ? .145 : .11) * Space;
				const double Ax = X + Lean * (R - X), Ay = Top + Lean * (B - Top) + Lift, Zx = R - Lean * (R - X), Zy = B - Lean * (B - Top) + Other;
				Page.Put({0}, "g");
				Page.Put({X, Top}, "m");
				Page.Put({Ax, Ay - Thick, Zx, Zy - Thick, R, B}, "c");
				Page.Put({Zx, Zy + Thick, Ax, Ay + Thick, X, Top}, "c f");
				break;
			}
			case FItem::Dash:
				Page.Put({Size}, "w");
				for (; X < R; X += Space) { Page.Put({X, Top}, "m"); Page.Put({std::min(X + .55 * Space, R), Top}, "l S"); }
				break;
			case FItem::Text:
				if (Options.bNumbers) Page.Text(Font[Plain], Plain, X, Top + Space, 1.22 * Space, Letters(std::to_string(I.Code)), .28);
				break;
			case FItem::Wave:
			{
				const int Count = std::max(1, int(std::lround((B - Top) / (.98 * Space))));
				const double H = (B - Top) / Count;
				X -= .14 * Space;
				Page.Put({.115 * Space}, "w");
				for (int j = 0; j < Count; ++j)
					for (double Weight : {-.09, 0., .09})
					{
						const double V = Top + j * H;
						Page.Put({X, V}, "m");
						Page.Put({X + (.84 + Weight) * Space, V + .34 * H, X + (-.41 + Weight) * Space, V + .58 * H, X, V + H}, "c S");
					}
				break;
			}
			case FItem::Words:
				if (I.Code < S.Words.size()) Page.Text(Font[1 + I.Style], 1 + I.Style, X, Top, Size, Letters(S.Words[I.Code]));
				break;
			}
		}
		Y += Extent + 4.5 * Space;
	}

	std::string Out = "%PDF-1.7\n%\xE2\xE3\xCF\xD3\n";
	std::vector<size_t> Places(1, 0);
	const auto Object = [&](const std::string& Body) { Places.push_back(Out.size()); Out += std::to_string(Places.size() - 1) + " 0 obj\n" + Body + "\nendobj\n"; return int(Places.size()) - 1; };
	const auto Stream = [&](const std::string& Data, const std::string& Extra = {})
	{
		std::string Packed = Options.Deflate ? Options.Deflate(Data) : std::string();
		const bool bPacked = !Packed.empty() && Packed.size() < Data.size();
		const std::string& Body = bPacked ? Packed : Data;
		return Object("<<" + Extra + (bPacked ? " /Filter /FlateDecode" : "") + " /Length " + std::to_string(Body.size()) + ">>\nstream\n" + Body + "\nendstream");
	};
	const auto Ref = [](int Id) { return std::to_string(Id) + " 0 R"; };

	std::string Resources;
	for (int i = 0; i < 6; ++i)
	{
		FFont& F = Font[i];
		if (F.Used.empty()) continue;
		const bool bOutline = F.Face.IsOutline();
		const std::string Program = F.Face.Program();
		const int File = Stream(Program, bOutline ? " /Subtype /CIDFontType0C" : " /Length1 " + std::to_string(Program.size()));
		const std::string Base = F.Name;
		const int Info = Object("<</Type /FontDescriptor /FontName /" + Base + " /Flags 4 /FontBBox [" + std::to_string(F.Face.Box[0]) + " " + std::to_string(F.Face.Box[1]) + " " +
			std::to_string(F.Face.Box[2]) + " " + std::to_string(F.Face.Box[3]) + "] /ItalicAngle " + (i == 2 ? "-12" : "0") + " /Ascent " + std::to_string(F.Face.Rise) + " /Descent " +
			std::to_string(F.Face.Fall) + " /CapHeight 660 /StemV 80 " + (bOutline ? "/FontFile3 " : "/FontFile2 ") + Ref(File) + ">>");
		std::string Widths, Map;
		for (const auto& [Glyph, Letter] : F.Used)
		{
			Widths += std::to_string(Glyph) + " [" + std::to_string(F.Face.Width(Glyph)) + "] ";
			Map += "1 beginbfchar\n<"; Hex(Map, uint32_t(Glyph)); Map += "> <"; HexLetter(Map, Letter); Map += ">\nendbfchar\n";
		}
		const int Part = Object(std::string("<</Type /Font /Subtype /") + (bOutline ? "CIDFontType0" : "CIDFontType2") + " /BaseFont /" + Base +
			" /CIDSystemInfo <</Registry (Adobe) /Ordering (Identity) /Supplement 0>> /FontDescriptor " + Ref(Info) + " /W [" + Widths + "]" + (bOutline ? "" : " /CIDToGIDMap /Identity") + ">>");
		const int Letters = Stream("/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n/CIDSystemInfo <</Registry (Adobe) /Ordering (UCS) /Supplement 0>> def\n"
			"/CMapName /Adobe-Identity-UCS def\n/CMapType 2 def\n1 begincodespacerange\n<0000> <FFFF>\nendcodespacerange\n" + Map + "endcmap\nCMapName currentdict /CMap defineresource pop\nend\nend\n");
		const int Whole = Object("<</Type /Font /Subtype /Type0 /BaseFont /" + Base + " /Encoding /Identity-H /DescendantFonts [" + Ref(Part) + "] /ToUnicode " + Ref(Letters) + ">>");
		Resources += "/F" + std::to_string(i) + " " + Ref(Whole) + " ";
	}
	// The list of pages comes after them, so its number is known before it is written.
	const int List = int(Places.size()) + int(Pages.size()) * 2;
	std::string Kids;
	for (const FPage& Page : Pages)
	{
		const int Ink = Stream(Page.Out);
		Kids += Ref(Object("<</Type /Page /Parent " + Ref(List) + " /MediaBox [0 0 " + Number(Width) + " " + Number(Height) + "] /Resources <</Font <<" + Resources + ">>>> /Contents " + Ref(Ink) + ">>")) + " ";
	}
	Object("<</Type /Pages /Count " + std::to_string(Pages.size()) + " /Kids [" + Kids + "]>>");
	const int Root = Object("<</Type /Catalog /Pages " + Ref(List) + ">>");
	std::string Title = "FEFF";
	for (uint32_t Letter : Letters(Options.Title)) HexLetter(Title, Letter);
	const int About = Object("<</Title <" + Title + "> /Creator (Vision) /Producer (Vision)>>");

	const size_t Index = Out.size();
	Out += "xref\n0 " + std::to_string(Places.size()) + "\n0000000000 65535 f \n";
	for (size_t i = 1; i < Places.size(); ++i)
	{
		char Row[32];
		std::snprintf(Row, sizeof(Row), "%010u 00000 n \n", unsigned(Places[i]));
		Out += Row;
	}
	Out += "trailer\n<</Size " + std::to_string(Places.size()) + " /Root " + Ref(Root) + " /Info " + Ref(About) + ">>\nstartxref\n" + std::to_string(Index) + "\n%%EOF\n";
	return Out;
}
}
