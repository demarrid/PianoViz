#pragma once
// Writes engraved systems as a PDF that any reader can open, with the fonts inside it.
// Plain C++ with no engine types, so Tools/PdfScores/Reader/test_score_pdf.py can build and read it alone.
#include "Notation/Engraver.h"

#include <functional>

namespace ScorePdf
{
/** The bytes of the font files, which the caller reads from Content/Fonts. */
struct FFonts
{
	std::string Music;               // Bravura.otf
	std::string Faces[5];            // in the order of FItem::EStyle: upright, italic, bold, analysis, analysis bold
};

struct FOptions
{
	double Width = 595.28, Height = 841.89;    // A4 in points. Letter is 612 by 792.
	bool bNumbers = true;                      // of bars
	std::string Title;                         // UTF-8, printed above the first line and kept in the file
	/** Packs bytes as zlib does. Without it the file is right, but larger. */
	std::function<std::string(const std::string&)> Deflate;
};

/** The whole file, or nothing when there is no music or a font cannot be read. */
std::string Write(const std::vector<Engraver::FSystem>& Systems, const FFonts& Fonts, const FOptions& Options);
}
