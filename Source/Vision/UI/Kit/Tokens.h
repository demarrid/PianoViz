#pragma once

#include "CoreMinimal.h"
#include "Fonts/CompositeFont.h"
#include "Fonts/SlateFontInfo.h"
#include "VisionPaths.h"
#include "Styling/CoreStyle.h"

// The Lacquer kit is independent of the old Recital skin until Stage 2.
namespace Lacquer
{
inline FLinearColor Hex(const TCHAR* Value) { return FLinearColor::FromSRGBColor(FColor::FromHex(Value)); }
struct FTheme
{
	FLinearColor Well = Hex(TEXT("0D0E11")), Base = Hex(TEXT("16181D")), Raised = Hex(TEXT("20232A")),
		Hover = Hex(TEXT("2C303A")), Hairline = Hex(TEXT("3A3F4B")), Edge = Hex(TEXT("7D8494")),
		Ivory = Hex(TEXT("F4EFE6")), Ash = Hex(TEXT("B6BAC4")), Copper = Hex(TEXT("E9A377")),
		Jade = Hex(TEXT("93D1AC")), Amber = Hex(TEXT("F0C667")), Coral = Hex(TEXT("FF9C90"));
	bool bHighContrast = false;
	void Contrast(bool bHigh)
	{
		*this = FTheme(); bHighContrast = bHigh;
		if (bHigh) { Base = Well = FLinearColor::Black; Raised = Hex(TEXT("151515")); Hover = Hex(TEXT("202020")); Edge = Ivory = Ash = FLinearColor::White; Hairline = Edge; }
	}
};
enum class EMotion : uint8 { Full, Reduced, Off };
enum class EFeedback : uint8 { Off, Quiet, Full };
enum class ESound : uint8 { Press = 1, On, Off, Done, Error, Detent };
enum class EState : uint8 { Rest, Hover, Press, Focus, Chosen, Disabled, Busy };
struct FKitOptions
{
	FTheme Theme;
	EMotion Motion = EMotion::Full;
	EFeedback Feedback = EFeedback::Quiet;
	TFunction<void(ESound,EFeedback)> Sound;
	void Say(ESound What) const { if (Feedback != EFeedback::Off && Sound) Sound(What,Feedback); }
};
using FOptions = TSharedRef<FKitOptions>;
namespace T
{
inline constexpr float Hair = 1.f, Focus = 2.f, FocusGap = 2.f;
inline constexpr float S4 = 4.f, S8 = 8.f, S12 = 12.f, S16 = 16.f, S24 = 24.f, S32 = 32.f;
inline constexpr float Body = 18.f, Name = 20.f, Section = 26.f, Heading = 34.f;
inline constexpr float Control = 40.f, Primary = 48.f, Target = 32.f, Bar = 64.f, Timeline = 24.f;
inline constexpr float ControlRadius = 6.f, CardRadius = 10.f, PanelRadius = 14.f;
inline constexpr float Drawer = 440.f, Tooltip = 320.f, Column = 720.f;
inline constexpr float HoverIn = .060f, HoverOut = .120f, Release = .120f, PopIn = .140f, PopOut = .090f,
	DrawerIn = .200f, DrawerOut = .150f, PlaceIn = .240f, PlaceOut = .180f, Reduced = .080f,
	StringTime = .260f, StringReach = 3.f, TooltipDelay = .500f, TooltipNeighbor = .300f, WheelTime = .180f;
inline constexpr float WheelPixels = 100.f, WheelSpeed = 22.f, StringBead = 8.f, PressTravel = 1.f;
inline constexpr float GalleryWidth = 1480.f, GalleryHeight = 800.f, TileWidth = 176.f, RowHeight = 48.f;
inline constexpr float Wide = 1700.f, Medium = 1200.f, Compact = 900.f;
}
inline float Points(float Pixels) { return Pixels * .75f; }
inline TSharedRef<const FCompositeFont> Face(const TCHAR* File)
{
	auto Composite = MakeShared<FStandaloneCompositeFont>(NAME_None, VisionPaths::Content(TEXT("Fonts")) / File, EFontHinting::Auto, EFontLoadingPolicy::LazyLoad);
	// The shipped serif has Latin, Greek and Cyrillic. Slate retains its engine culture fallback after this.
	if(const FCompositeFont* Default=FCoreStyle::Get().GetFontStyle(TEXT("NormalFont")).GetCompositeFont()) Composite->FallbackTypeface.Typeface=Default->FallbackTypeface.Typeface;
	return Composite;
}
inline FSlateFontInfo Font(float Px = T::Body, bool bHeavy = false, bool bMusic = false)
{
	static const auto Body = Face(TEXT("HankenGrotesk-Regular.ttf"));
	static const auto Heavy = Face(TEXT("HankenGrotesk-SemiBold.ttf"));
	static const auto Music = Face(TEXT("SourceSerif4-Regular.ttf"));
	static const auto MusicHeavy = Face(TEXT("SourceSerif4-Semibold.ttf"));
	return FSlateFontInfo(bMusic ? (bHeavy ? MusicHeavy : Music) : (bHeavy ? Heavy : Body), Points(FMath::Max(Px,T::Body)));
}
inline FSlateFontInfo Icon(float Px=T::Name)
{
	static const auto Icons=Face(TEXT("VisionIcons.ttf"));
	return FSlateFontInfo(Icons, Points(Px));
}
inline float Contrast(const FLinearColor& A,const FLinearColor& B)
{
	const auto L=[](const FLinearColor& C){ return .2126f*C.R+.7152f*C.G+.0722f*C.B; };
	const float X=L(A), Y=L(B);
	return (FMath::Max(X,Y)+.05f)/(FMath::Min(X,Y)+.05f);
}
inline bool SoundAllowed(EFeedback Mode,bool bPlayback,bool bRecording,double SinceNote)
{
	return Mode != EFeedback::Off && !bRecording && !bPlayback && (Mode == EFeedback::Full || SinceNote >= 2.);
}
}
