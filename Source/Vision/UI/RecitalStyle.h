#pragma once

#include "CoreMinimal.h"
#include "Fonts/CompositeFont.h"
#include "Fonts/SlateFontInfo.h"
#include "Styling/CoreStyle.h"

namespace Recital
{
inline FLinearColor Color(const TCHAR* Hex) { return FLinearColor::FromSRGBColor(FColor::FromHex(Hex)); }
inline const FLinearColor Ink = Color(TEXT("211923"));
inline const FLinearColor Panel = Color(TEXT("362938"));
inline const FLinearColor Line = Color(TEXT("625063"));
inline const FLinearColor Ivory = Color(TEXT("FFF3D8"));
inline const FLinearColor Brass = Color(TEXT("FFB37E"));
inline const FLinearColor Mist = Color(TEXT("D1BCC8"));
inline const FLinearColor Jade = Color(TEXT("C7DE99"));
/**
 * Behind a control under the mouse. Line (625063) is too light for Mist or Brass text on it (4.1 to 1),
 * so hovered faces use this, which keeps every text colour above 5 to 1.
 * Checked pairs, at 4.5 to 1 or more: Ivory, Brass, Mist, Jade and Coral (FF948B) on Ink, Panel, the
 * button faces 473447 and 673948, the transport 2B202E and HoverFace; Ink on Ivory, Brass and Jade.
 * Line is for strokes and edges only, never for text.
 */
inline const FLinearColor HoverFace = Color(TEXT("54414F"));

inline bool HasFont(const TCHAR* Name)
{
	return FPaths::FileExists(FPlatformMisc::GetEnvironmentVariable(TEXT("WINDIR")) / TEXT("Fonts") / Name);
}

/** A face from the Windows font folder, or the one after it when the first is missing. */
inline TSharedPtr<const FCompositeFont> Face(const TCHAR* Name, const TCHAR* Fallback = nullptr)
{
	for (const TCHAR* File : {Name, Fallback})
	{
		if (!File) continue;
		const FString Path = FPlatformMisc::GetEnvironmentVariable(TEXT("WINDIR")) / TEXT("Fonts") / File;
		if (FPaths::FileExists(Path)) return MakeShared<FStandaloneCompositeFont>(NAME_None, Path, EFontHinting::Auto, EFontLoadingPolicy::LazyLoad);
	}
	return nullptr;
}

/** No text is smaller than this at 100% size. The Text and UI size setting scales it with everything else. */
inline constexpr float SmallestText = 12.f;

/**
 * The serif of titles and names. Goudy Old Style comes with Office. Without it, Georgia, which comes
 * with Windows, keeps a book face of about the same width, so the layout holds.
 */
inline FSlateFontInfo FontAt(float Size, bool bItalic = false, int32 Tracking = 0)
{
	static const auto Roman = Face(TEXT("GOUDOS.TTF"), TEXT("georgia.ttf"));
	static const auto Italic = Face(TEXT("GOUDOSI.TTF"), TEXT("georgiai.ttf"));
	static const auto Display = Face(TEXT("GOUDOSB.TTF"), TEXT("georgiab.ttf"));
	// Georgia sets larger than Goudy at the same size.
	static const float Scale = HasFont(TEXT("GOUDOS.TTF")) ? 1.f : .9f;
	const auto& Family = bItalic ? Italic : Size >= 21 && Display ? Display : Roman;
	auto Info = Family ? FSlateFontInfo(Family.ToSharedRef(), Size * Scale) : FCoreStyle::GetDefaultFontStyle("Regular", Size);
	Info.LetterSpacing = Tracking;
	return Info;
}

/** Interface text, never below SmallestText. FontAt is for text drawn into the music itself, which has its own sizes. */
inline FSlateFontInfo Font(float Size, bool bItalic = false, int32 Tracking = 0)
{
	return FontAt(FMath::Max(Size, SmallestText), bItalic, Tracking);
}

/**
 * The sans of controls. Tw Cen MT comes with Office. Without it, Segoe UI, which comes with Windows, is
 * used a little smaller, because it is wider, so that labels keep their room.
 */
inline FSlateFontInfo UIAt(float Size, bool Bold = false, int32 Tracking = 0)
{
	static const auto Book = Face(TEXT("TCM_____.TTF"), TEXT("segoeui.ttf"));
	static const auto Heavy = Face(TEXT("TCB_____.TTF"), TEXT("seguisb.ttf"));
	static const bool bTwCen = HasFont(TEXT("TCM_____.TTF"));
	const auto& Family = Bold ? Heavy : Book;
	auto Info = Family ? FSlateFontInfo(Family.ToSharedRef(), bTwCen ? Size + 1.f : Size * .92f) : FCoreStyle::GetDefaultFontStyle(Bold ? "Bold" : "Regular", Size);
	Info.LetterSpacing = Tracking;
	return Info;
}

/** Interface text, never below SmallestText. UIAt is for labels drawn over the roll, which follow the ribbons. */
inline FSlateFontInfo UI(float Size, bool Bold = false, int32 Tracking = 0)
{
	return UIAt(FMath::Max(Size, SmallestText), Bold, Tracking);
}

inline FSlateFontInfo Icon(float Size)
{
	static const auto Symbols = []()
	{
		const FString Fonts = FPlatformMisc::GetEnvironmentVariable(TEXT("WINDIR")) / TEXT("Fonts");
		const FString Path = Fonts / (FPaths::FileExists(Fonts / TEXT("SegoeIcons.ttf")) ? TEXT("SegoeIcons.ttf") : TEXT("segmdl2.ttf"));
		return MakeShared<FStandaloneCompositeFont>(NAME_None, Path, EFontHinting::Auto, EFontLoadingPolicy::LazyLoad);
	}();
	return FSlateFontInfo(Symbols, Size);
}
}
