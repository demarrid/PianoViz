#pragma once

#include "Framework/Application/SlateApplication.h"
#include "UI/RecitalTooltips.h"
#include "UI/RecitalWidgets.h"
#include "Widgets/Input/SEditableTextBox.h"
#include "Widgets/Input/SSlider.h"
#include "Widgets/SBoxPanel.h"
#include <string>

/** Slate pieces shared by the panels at the side: interpretation and sound. */
namespace RecitalPanel
{
using namespace Recital;

inline FString Wide(const std::string& Text) { return FString(UTF8_TO_TCHAR(Text.c_str())); }
inline FText Say(const FString& Value) { return FText::FromString(Value); }

inline const FEditableTextBoxStyle& FieldStyle()
{
	static const FEditableTextBoxStyle Style = []()
	{
		FEditableTextBoxStyle S = FCoreStyle::Get().GetWidgetStyle<FEditableTextBoxStyle>("NormalEditableTextBox");
		S.SetBackgroundImageNormal(FSlateRoundedBoxBrush(Panel, 5.f, Line, 1.f));
		S.SetBackgroundImageHovered(FSlateRoundedBoxBrush(Panel, 5.f, Mist, 1.f));
		S.SetBackgroundImageFocused(FSlateRoundedBoxBrush(Panel, 5.f, Brass, 1.f));
		S.SetBackgroundColor(FLinearColor::White);
		S.SetForegroundColor(Ivory);
		S.SetFocusedForegroundColor(Ivory);
		S.SetPadding(FMargin(12, 8));
		return S;
	}();
	return Style;
}

inline const FSliderStyle& TrackStyle()
{
	static const FSliderStyle Style = []()
	{
		FSliderStyle S;
		S.SetBarThickness(4.f);
		S.SetNormalBarImage(FSlateRoundedBoxBrush(Line, 2.f));
		S.SetHoveredBarImage(FSlateRoundedBoxBrush(Mist, 2.f));
		S.SetNormalThumbImage(FSlateRoundedBoxBrush(Brass, 7.f, FVector2f(14)));
		S.SetHoveredThumbImage(FSlateRoundedBoxBrush(Ivory, 8.f, FVector2f(16)));
		return S;
	}();
	return Style;
}

inline TSharedRef<SWidget> Track(float Low, float High, TFunction<float()> Read, TFunction<void(float)> Write, float Size = 176)
{
	return SNew(SBox).WidthOverride(Size)
		[SNew(SSlider).Style(&TrackStyle()).IsFocusable(false).MinValue(Low).MaxValue(High).Value_Lambda([Read]() { return Read(); }).OnValueChanged_Lambda([Write](float V) { Write(V); })];
}

/** A symbol that can be pressed. */
inline TSharedRef<SButton> Tool(const TCHAR* Symbol, const FString& Tip, FAction Click, TFunction<FLinearColor()> Tint = {}, float Size = 13)
{
	return SNew(SButton).ButtonStyle(FCoreStyle::Get(), "NoBorder").IsFocusable(false).ContentPadding(FMargin(6, 5)).ToolTip(Recital::Tip(Say(Tip)))
		.OnClicked_Lambda([Click]() { Click(); return FReply::Handled(); })
		[SNew(STextBlock).Font(Icon(Size)).Text(Say(Symbol)).ColorAndOpacity_Lambda([Tint]() -> FSlateColor { return Tint ? Tint() : Mist; })];
}

inline TSharedRef<SWidget> Caption(const FString& Name) { return TextLabel(Name.ToUpper(), 9, Mist, true, 160); }

inline const FButtonStyle& CardStyle()
{
	static const FButtonStyle Style = []()
	{
		FButtonStyle S;
		S.Normal = FSlateRoundedBoxBrush(FLinearColor::White, FVector4(2, 12, 2, 12));
		S.Hovered = FSlateRoundedBoxBrush(FLinearColor::White, FVector4(2, 12, 2, 12), Brass, 1.f);
		S.Pressed = FSlateRoundedBoxBrush(FLinearColor::White, FVector4(2, 12, 2, 12), Ivory, 1.5f);
		S.NormalPadding = S.PressedPadding = FMargin(0.f);
		return S;
	}();
	return Style;
}

inline TSharedRef<SWidget> Bar(TFunction<float()> Share)
{
	static const FSlateRoundedBoxBrush Trough(Line, 3.f), Fill(Brass, 3.f);
	return SNew(SBox).HeightOverride(6)
		[SNew(SBorder).BorderImage(&Trough).Padding(0)
			[SNew(SHorizontalBox)
				+SHorizontalBox::Slot().FillWidth(TAttribute<float>::CreateLambda([Share]() { return FMath::Max(.001f, Share()); }))[SNew(SBorder).BorderImage(&Fill)]
				+SHorizontalBox::Slot().FillWidth(TAttribute<float>::CreateLambda([Share]() { return FMath::Max(.001f, 1 - Share()); }))[SNew(SBox)]]];
}
}
