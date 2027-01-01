#pragma once

#include "Brushes/SlateRoundedBoxBrush.h"
#include "UI/RecitalStyle.h"
#include "Widgets/Input/SButton.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/Text/STextBlock.h"

/** Slate pieces shared by the settings and sections panels. */
void PlayVisionClick();

namespace Recital
{
using FAction = TFunction<void()>;
using FTest = TFunction<bool()>;

/** Off when the player prefers panels and buttons that stand still. */
inline bool& Motion() { static bool bOn = true; return bOn; }

/** A value on its way to another one. Ask once per frame or as often as you like. */
struct FGlide
{
	float Value = -1.f;
	double At = 0.;
	float To(float Target, float Speed = 14.f)
	{
		const double Now = FPlatformTime::Seconds();
		if (Value < 0.f || !Motion()) Value = Target;
		else Value = FMath::Lerp(Target, Value, FMath::Exp(-Speed * FMath::Min(float(Now - At), .05f)));
		if (FMath::Abs(Value - Target) < .002f) Value = Target;
		At = Now;
		return Value;
	}
};

/** A button that rises under the mouse and gives way when it is pressed. */
class SLiveButton : public SButton
{
public:
	virtual void Press() override { if (!IsPressed()) PlayVisionClick(); SButton::Press(); }
	SLiveButton() { SetCanTick(true); }
	void Construct(const FArguments& Args)
	{
		SButton::Construct(Args);
		SetCanTick(true);
		SetRenderTransformPivot(FVector2D(.5, .5));
	}
	virtual void Tick(const FGeometry& Geometry, const double Time, const float DeltaTime) override
	{
		SButton::Tick(Geometry, Time, DeltaTime);
		const float Lift = Hover.To(IsHovered() && IsEnabled() ? 1.f : 0.f), Give = PressMotion.To(IsPressed() ? 1.f : 0.f, 26.f);
		const float Share = Lift * .75f - Give * 1.5f;
		if (Share == Last) return;
		Last = Share;
		// The same few pixels whatever the size of the button.
		const FVector2f Size = Geometry.GetLocalSize();
		const float Scale = 1.f + Share * FMath::Min(.05f, 5.f / FMath::Max(Size.X, 1.f));
		SetRenderTransform(FSlateRenderTransform(FScale2D(Scale)));
	}
private:
	FGlide Hover, PressMotion;
	float Last = 0.f;
};

/** Brings its content in from a short distance when it is first shown. */
class SArrive : public SCompoundWidget
{
public:
	SLATE_BEGIN_ARGS(SArrive) : _Delay(0.f), _From(FVector2D(0, 14)) {}
		SLATE_ARGUMENT(float, Delay)
		SLATE_ARGUMENT(FVector2D, From)
		SLATE_DEFAULT_SLOT(FArguments, Content)
	SLATE_END_ARGS()
	void Construct(const FArguments& Args)
	{
		From = Args._From;
		Age = -Args._Delay;
		ChildSlot[Args._Content.Widget];
		SetCanTick(Motion());
		if (Motion()) Show(0.f);
	}
	virtual void Tick(const FGeometry&, const double, const float DeltaTime) override
	{
		// A slow first frame must not swallow the movement.
		Age += FMath::Min(DeltaTime, .034f);
		const float Rest = 1.f - FMath::Clamp(Age / .24f, 0.f, 1.f);
		Show(1.f - Rest * Rest * Rest);
		if (Rest <= 0.f) { SetRenderTransform(TOptional<FSlateRenderTransform>()); SetCanTick(false); }
	}
private:
	void Show(float Share)
	{
		SetRenderOpacity(Share);
		SetRenderTransform(FSlateRenderTransform(FVector2f(From * (1.f - Share))));
	}
	FVector2D From;
	float Age = 0.f;
};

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
	const auto Chosen = MakeShared<FGlide>(), Written = MakeShared<FGlide>();
	return SNew(SLiveButton).ButtonStyle(&Style).IsFocusable(false)
		.ContentPadding(FMargin(13, 9)).HAlign(HAlign_Center).VAlign(VAlign_Center)
		.ButtonColorAndOpacity_Lambda([Selected, Strong, Chosen]()
		{
			static const FLinearColor On = Color(TEXT("673948")), Off = Color(TEXT("473447"));
			return Strong ? Brass : FMath::Lerp(Off, On, Chosen->To(Selected && Selected() ? 1.f : 0.f));
		})
		.OnClicked_Lambda([Click](){ Click(); return FReply::Handled(); })
		[
			SNew(STextBlock).Text(FText::FromString(Name)).Font(UI(12))
			.ColorAndOpacity_Lambda([Selected, Strong, Written]() -> FSlateColor
			{ return Strong ? Ink : FMath::Lerp(Ivory, Brass, Written->To(Selected && Selected() ? 1.f : 0.f)); })
		];
}

/**
 * The same actions, in the same order and with the same words, for every list of saved things
 * (presets, interpretation styles, sounds): Apply, Rename, Delete, then Delete? Press again.
 * An empty action leaves its button out.
 */
inline TSharedRef<SWidget> SavedActions(FAction Apply, FAction Rename, FAction Delete, FTest Doomed)
{
	auto Row = SNew(SHorizontalBox);
	if (Apply) Row->AddSlot().AutoWidth().Padding(0, 0, 6, 0)[Button(TEXT("Apply"), Apply, {}, false)];
	if (Rename) Row->AddSlot().AutoWidth().Padding(0, 0, 6, 0)[Button(TEXT("Rename"), Rename, {}, false)];
	if (Delete)
	{
		auto Kill = Button(TEXT("Delete"), Delete, {}, false);
		// The words change on the first press, so the second press is a choice and not an accident.
		Kill->SetContent(SNew(STextBlock).Font(UI(12)).ColorAndOpacity(Ivory)
			.Text_Lambda([Doomed]() { return FText::FromString(Doomed && Doomed() ? TEXT("Delete? Press again") : TEXT("Delete")); }));
		Row->AddSlot().AutoWidth()[Kill];
	}
	return Row;
}
}
