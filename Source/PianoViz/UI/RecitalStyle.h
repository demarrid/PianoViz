#pragma once

#include "CoreMinimal.h"
#include "Fonts/CompositeFont.h"
#include "Fonts/SlateFontInfo.h"
#include "Styling/CoreStyle.h"

namespace Recital
{
inline FLinearColor Color(const TCHAR* Hex) { return FLinearColor::FromSRGBColor(FColor::FromHex(Hex)); }
inline const FLinearColor Ink = Color(TEXT("11161F"));
inline const FLinearColor Panel = Color(TEXT("1C2330"));
inline const FLinearColor Line = Color(TEXT("3B4350"));
inline const FLinearColor Ivory = Color(TEXT("FAF2DE"));
inline const FLinearColor Brass = Color(TEXT("EDC38A"));
inline const FLinearColor Mist = Color(TEXT("ACB6C3"));
inline const FLinearColor Jade = Color(TEXT("9ADBCD"));

inline FSlateFontInfo Font(float Size, bool bItalic = false, int32 Tracking = 0)
{
	const auto Face = [](const TCHAR* Name) -> TSharedPtr<const FCompositeFont>
	{
		const FString Path = FPlatformMisc::GetEnvironmentVariable(TEXT("WINDIR")) / TEXT("Fonts") / Name;
		if (!FPaths::FileExists(Path)) return nullptr;
		return MakeShared<FStandaloneCompositeFont>(NAME_None, Path, EFontHinting::Auto, EFontLoadingPolicy::LazyLoad);
	};
	static const auto Roman = Face(TEXT("georgia.ttf"));
	static const auto Italic = Face(TEXT("georgiai.ttf"));
	static const auto Display = Face(TEXT("BASKVILL.TTF"));
	const auto& Family = bItalic ? Italic : Size >= 21 && Display ? Display : Roman;
	auto Info = Family ? FSlateFontInfo(Family.ToSharedRef(), Size) : FCoreStyle::GetDefaultFontStyle("Regular", Size);
	Info.LetterSpacing = Tracking;
	return Info;
}

inline FSlateFontInfo UI(float Size, bool Bold = false, int32 Tracking = 0)
{
	auto Info = FCoreStyle::GetDefaultFontStyle(Bold ? "Bold" : "Regular", Size);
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
