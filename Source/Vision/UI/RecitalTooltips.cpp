#include "UI/RecitalTooltips.h"
#include "UI/Kit/Tokens.h"

#include "Brushes/SlateRoundedBoxBrush.h"
#include "Components/Border.h"
#include "Components/TextBlock.h"
#include "UI/RecitalStyle.h"
#include "Widgets/SToolTip.h"
#include "Widgets/Text/STextBlock.h"

#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"
#include "UObject/StrongObjectPtr.h"
#endif

namespace Recital
{
namespace
{
// Both widget frameworks use the same typography and card. These are local
// brushes, not changes to the engine's default editor tooltip styles.
constexpr float WrapWidth = 340.f;
const FMargin TipPadding(13.f, 9.f);
constexpr float TipFontSize = 14.f;

const FSlateRoundedBoxBrush& TipBrush()
{
	static const FSlateRoundedBoxBrush Brush(Ink, 8.f, Line, 1.f);
	static const Lacquer::FTheme P;
    static const FSlateRoundedBoxBrush NewBrush(P.Base,Lacquer::T::PanelRadius,P.Edge,Lacquer::T::Hair);
    return FParse::Param(FCommandLine::Get(),TEXT("OldInterface"))?Brush:NewBrush;
}

class SRecitalTip : public SToolTip
{
public:
	SLATE_BEGIN_ARGS(SRecitalTip) {}
		SLATE_ATTRIBUTE(FText, Text)
	SLATE_END_ARGS()

	void Construct(const FArguments& Args)
	{
		// SToolTip creates and positions its native popup, but its text-only
		// appearance is hardcoded to a bright background and black text.
		// Give it explicit content so it uses our colours and margins instead.
		SToolTip::Construct(SToolTip::FArguments()
			.Text(Args._Text)
			.TextMargin(TipPadding)
			.BorderImage(&TipBrush())
			.IsInteractive(false)
			[
				SNew(STextBlock)
				.Text(Args._Text)
				.Font(FParse::Param(FCommandLine::Get(),TEXT("OldInterface"))?UI(TipFontSize):Lacquer::SettingsControlFont())
				.ColorAndOpacity(FParse::Param(FCommandLine::Get(),TEXT("OldInterface"))?Ivory:Lacquer::FTheme().Ivory)
				.WrapTextAt(WrapWidth)
				.WrappingPolicy(ETextWrappingPolicy::AllowPerCharacterWrapping)
			]);
		SetVisibility(EVisibility::HitTestInvisible);
	}

	// SToolTip treats custom content as always present. Respect an empty
	// bound value, so sliders without a hint do not open empty popups.
	virtual bool IsEmpty() const override
	{
		return GetTextTooltip().IsEmptyOrWhitespace();
	}
};
}

TSharedPtr<IToolTip> Tip(const TAttribute<FText>& Text)
{
	if (!Text.IsSet() || (!Text.IsBound() && Text.Get().IsEmptyOrWhitespace()))
		return nullptr;
	return SNew(SRecitalTip).Text(Text);
}

void SetTip(UWidget* Widget, const FText& Text)
{
	if (!Widget) return;
	if (Text.IsEmptyOrWhitespace())
	{
		// Clearing also dismisses the normal sheet navigation tip once used.
		if (Widget->GetToolTip()) Widget->SetToolTip(nullptr);
		return;
	}

	// Avoid reconstructing a Slate popup whenever a device state, tempo or
	// piece name is refreshed. The widget owns the border and its text.
	if (UBorder* Existing = Cast<UBorder>(Widget->GetToolTip()))
	{
		if (Existing->GetName().StartsWith(TEXT("VisionTooltip")))
		{
			if (UTextBlock* Label = Cast<UTextBlock>(Existing->GetContent()))
			{
				if (!Label->GetText().EqualTo(Text)) Label->SetText(Text);
				return;
			}
		}
	}

	UBorder* Card = NewObject<UBorder>(Widget, MakeUniqueObjectName(Widget, UBorder::StaticClass(), TEXT("VisionTooltip")));
	Card->SetBrush(TipBrush());
	Card->SetBrushColor(FLinearColor::White);
	Card->SetContentColorAndOpacity(FLinearColor::White);
	Card->SetPadding(TipPadding);
	Card->SetVisibility(ESlateVisibility::HitTestInvisible);

	UTextBlock* Label = NewObject<UTextBlock>(Card);
	Label->SetText(Text);
	const bool bOld=FParse::Param(FCommandLine::Get(),TEXT("OldInterface"));
    Label->SetFont(bOld?UI(TipFontSize):Lacquer::SettingsControlFont());
    Label->SetColorAndOpacity(FSlateColor(bOld?Ivory:Lacquer::FTheme().Ivory));
	Label->SetWrapTextAt(WrapWidth);
	Label->SetWrappingPolicy(ETextWrappingPolicy::AllowPerCharacterWrapping);
	Label->SetVisibility(ESlateVisibility::HitTestInvisible);
	Card->SetContent(Label);
	Widget->SetToolTip(Card);
}
}

#if WITH_DEV_AUTOMATION_TESTS
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FVisionTooltipTest, "Vision.UI.Tooltips.ContentAndLifetime",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FVisionTooltipTest::RunTest(const FString& Parameters)
{
	const FText First = FText::FromString(TEXT("Open a file (F2)"));
	const FText Second = FText::FromString(TEXT("Listening to your piano"));
	const auto StaticTip = Recital::Tip(First);
	TestTrue(TEXT("Text-only native popup exists"), StaticTip.IsValid() && !StaticTip->IsEmpty());
	TestFalse(TEXT("Popup never becomes interactive"), StaticTip.IsValid() && StaticTip->IsInteractive());
	TestFalse(TEXT("No popup for a missing hint"), Recital::Tip(FText::GetEmpty()).IsValid());

	FText Current = FText::GetEmpty();
	const auto BoundTip = Recital::Tip(TAttribute<FText>::CreateLambda([&Current]() { return Current; }));
	if (!TestTrue(TEXT("Bound tooltip exists"), BoundTip.IsValid())) return false;
	TestTrue(TEXT("Empty bound hint is suppressed"), BoundTip->IsEmpty());
	Current = First;
	TestFalse(TEXT("Bound hint appears when text becomes available"), BoundTip->IsEmpty());
	Current = FText::GetEmpty();
	TestTrue(TEXT("Bound hint hides when cleared"), BoundTip->IsEmpty());

	TStrongObjectPtr<UTextBlock> Owner(NewObject<UTextBlock>());
	Recital::SetTip(Owner.Get(), First);
	UBorder* Card = Cast<UBorder>(Owner->GetToolTip());
	if (!TestNotNull(TEXT("UMG tooltip card exists"), Card)) return false;
	UTextBlock* Label = Cast<UTextBlock>(Card->GetContent());
	if (!TestNotNull(TEXT("Card has text content"), Label)) return false;
	TestTrue(TEXT("UMG tooltip contains original text"), Label->GetText().EqualTo(First));
	Recital::SetTip(Owner.Get(), Second);
	TestTrue(TEXT("Refreshing a HUD hint reuses its object"), Owner->GetToolTip() == Card);
	TestTrue(TEXT("Updated HUD hint retains the full text"), Label->GetText().EqualTo(Second));
	Recital::SetTip(Owner.Get(), FText::GetEmpty());
	TestNull(TEXT("Clearing a UMG hint dismisses it"), Owner->GetToolTip());
	return true;
}
#endif
