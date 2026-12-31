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

inline TSharedPtr<const FCompositeFont> Face(const TCHAR* Name)
{
		const FString Path = FPlatformMisc::GetEnvironmentVariable(TEXT("WINDIR")) / TEXT("Fonts") / Name;
		if (!FPaths::FileExists(Path)) return nullptr;
		return MakeShared<FStandaloneCompositeFont>(NAME_None, Path, EFontHinting::Auto, EFontLoadingPolicy::LazyLoad);
}

inline FSlateFontInfo Font(float Size, bool bItalic = false, int32 Tracking = 0)
{
	static const auto Roman = Face(TEXT("GOUDOS.TTF"));
	static const auto Italic = Face(TEXT("GOUDOSI.TTF"));
	static const auto Display = Face(TEXT("GOUDOSB.TTF"));
	const auto& Family = bItalic ? Italic : Size >= 21 && Display ? Display : Roman;
	auto Info = Family ? FSlateFontInfo(Family.ToSharedRef(), Size) : FCoreStyle::GetDefaultFontStyle("Regular", Size);
	Info.LetterSpacing = Tracking;
	return Info;
}

inline FSlateFontInfo UI(float Size, bool Bold = false, int32 Tracking = 0)
{
	static const auto Book = Face(TEXT("TCM_____.TTF"));
	static const auto Heavy = Face(TEXT("TCB_____.TTF"));
	const auto& Family = Bold ? Heavy : Book;
	auto Info = Family ? FSlateFontInfo(Family.ToSharedRef(), Size + 1.f) : FCoreStyle::GetDefaultFontStyle(Bold ? "Bold" : "Regular", Size);
	Info.LetterSpacing = Tracking;
	return Info;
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
