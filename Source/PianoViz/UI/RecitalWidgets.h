#pragma once

#include "Brushes/SlateRoundedBoxBrush.h"
#include "UI/RecitalStyle.h"
#include "Widgets/Input/SButton.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/Text/STextBlock.h"

/** Slate pieces shared by the settings and sections panels. */
namespace Recital
{
using FAction = TFunction<void()>;
using FTest = TFunction<bool()>;

inline TSharedRef<STextBlock> Label(const FString& Value, float Size, FLinearColor Tint, bool Italic = false, int32 Tracking = 0)
{
	return SNew(STextBlock).Font(Font(Size, Italic, Tracking)).ColorAndOpacity(Tint).Text(FText::FromString(Value));
}

inline TSharedRef<STextBlock> TextLabel(const FString& Value, float Size=13, FLinearColor Tint=Ivory, bool Bold=false, int32 Tracking=0)
{
	return SNew(STextBlock).Font(UI(Size,Bold,Tracking)).ColorAndOpacity(Tint).Text(FText::FromString(Value));
}

inline TSharedRef<STextBlock> Glyph(const FString& Symbol, float Size=15, FLinearColor Tint=Mist)
{
	return SNew(STextBlock).Font(Icon(Size)).ColorAndOpacity(Tint).Text(FText::FromString(Symbol));
}

inline TSharedRef<SWidget> Rule()
{
	return SNew(SBox).HeightOverride(1.f)[SNew(SBorder).BorderImage(FCoreStyle::Get().GetBrush("WhiteBrush")).BorderBackgroundColor(Line)];
}

inline TSharedRef<SButton> Button(const FString& Name, FAction Click, FTest Selected = {}, bool Strong = false)
{
	static const FButtonStyle Style = []()
	{
		FButtonStyle S;
		S.Normal = FSlateRoundedBoxBrush(FLinearColor::White, FVector4(2,16,2,16));
		S.Hovered = FSlateRoundedBoxBrush(FLinearColor::White, FVector4(2,16,2,16), Brass, 1.f);
		S.Pressed = FSlateRoundedBoxBrush(FLinearColor::White, FVector4(2,16,2,16), Ivory, 1.5f);
		S.NormalPadding = S.PressedPadding = FMargin(0.f);
		return S;
	}();
	return SNew(SButton).ButtonStyle(&Style).IsFocusable(false)
		.ContentPadding(FMargin(13, 9)).HAlign(HAlign_Center).VAlign(VAlign_Center)
		.ButtonColorAndOpacity_Lambda([Selected, Strong]()
		{
			return Strong ? Brass : Selected && Selected() ? Color(TEXT("673948")) : Color(TEXT("473447"));
		})
		.OnClicked_Lambda([Click](){ Click(); return FReply::Handled(); })
		[
			SNew(STextBlock).Text(FText::FromString(Name)).Font(UI(12))
			.ColorAndOpacity_Lambda([Selected, Strong]() -> FSlateColor
			{ return Strong ? Ink : Selected && Selected() ? Brass : Ivory; })
		];
}
}
