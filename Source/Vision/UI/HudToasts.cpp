#include "UI/MainMenuWidget.h"
#include "UI/Kit/Tokens.h"
#include "UI/RecitalTooltips.h"

#include "Brushes/SlateRoundedBoxBrush.h"
#include "Blueprint/WidgetTree.h"
#include "Blueprint/WidgetLayoutLibrary.h"
#include "Components/CanvasPanel.h"
#include "Components/CanvasPanelSlot.h"
#include "Components/HorizontalBox.h"
#include "Components/HorizontalBoxSlot.h"
#include "Components/TextBlock.h"
#include "Components/VerticalBox.h"
#include "Components/VerticalBoxSlot.h"
#include "Subsystems/NoteManagerSubsystem.h"
#include "UI/RecitalStyle.h"
#include "UI/SheetMusicWidget.h"

namespace
{
constexpr int32 VisionToastRows = 3;

FLinearColor VisionToastTint(EVisionToast Kind)
{
	switch (Kind)
	{
	case EVisionToast::Success: return Recital::Jade;
	case EVisionToast::Warning: return Recital::Brass;
	case EVisionToast::Error: return Recital::Color(TEXT("FF948B"));
	default: return Recital::Mist;
	}
}

const TCHAR* VisionToastGlyph(EVisionToast Kind)
{
	switch (Kind)
	{
	case EVisionToast::Success: return TEXT("\uE73E");   // check mark
	case EVisionToast::Warning: return TEXT("\uE7BA");   // warning
	case EVisionToast::Error: return TEXT("\uEA39");     // error badge
	default: return TEXT("\uE946");                      // info
	}
}

double VisionToastLife(EVisionToast Kind, FName Topic = NAME_None)
{
	// Long enough to be read after the eyes come back from the keys, and it is on the page afterwards.
	if (Topic == TEXT("Update")) return 30.;
	return Kind == EVisionToast::Error ? TNumericLimits<double>::Max() : Kind == EVisionToast::Warning ? 8. : 4.5;
}
}

void UMainMenuWidget::BuildToasts(UCanvasPanel* Root)
{
	ToastList = WidgetTree->ConstructWidget<UVerticalBox>();
	for (int32 Row = 0; Row < VisionToastRows; ++Row)
	{
		UButton* Item = WidgetTree->ConstructWidget<UPianoButton>();
		auto* Words = WidgetTree->ConstructWidget<UHorizontalBox>();
		auto* Mark = WidgetTree->ConstructWidget<UTextBlock>();
		Mark->SetFont(bLacquer?Lacquer::Icon():Recital::Icon(15.f));
		auto* Message = WidgetTree->ConstructWidget<UTextBlock>();
		Message->SetFont(bLacquer?Lacquer::SettingsControlFont():Recital::UI(13));
		Message->SetColorAndOpacity(FSlateColor(bLacquer?Lacquer::FTheme().Ivory:Recital::Ivory));
        if(bLacquer)Message->SetWrapTextAt(Lacquer::T::Column);
		auto* MarkSlot = Words->AddChildToHorizontalBox(Mark);
		MarkSlot->SetVerticalAlignment(VAlign_Center);
		MarkSlot->SetPadding(FMargin(0.f, 0.f, 10.f, 0.f));
		Words->AddChildToHorizontalBox(Message)->SetVerticalAlignment(VAlign_Center);
		Item->AddChild(Words);
		Item->SetVisibility(ESlateVisibility::Collapsed);
		auto* Cell = ToastList->AddChildToVerticalBox(Item);
		Cell->SetHorizontalAlignment(HAlign_Center);
		Cell->SetPadding(FMargin(0.f, 0.f, 0.f, 6.f));
		ToastRows.Add(Item);
		ToastIcons.Add(Mark);
		ToastTexts.Add(Message);
	}
	ToastList->SetVisibility(ESlateVisibility::SelfHitTestInvisible);
	auto* Place = Root->AddChildToCanvas(ToastList);
	Place->SetAutoSize(true);
	Place->SetAnchors(FAnchors(.5f, 0.f));
	Place->SetAlignment(FVector2D(.5f, 0.f));
	Place->SetPosition(FVector2D(0.f, BarHeight()+8.f));
	// Above the panels and the reader card, so that a message about what a panel just did is seen.
	Place->SetZOrder(7);
}

void UMainMenuWidget::Toast(const FString& Message, EVisionToast Kind, const FString& Hint, FName Topic)
{
	if (Message.IsEmpty()) return;
	const double Now = FPlatformTime::Seconds();
	UE_LOG(LogTemp, Display, TEXT("[Vision] Toast %d: %s %s"), int32(Kind), *Message, *Hint);
	if (!Topic.IsNone() && !Toasts.IsEmpty() && Toasts.Last().Topic == Topic) Toasts.Pop();
	Toasts.Add({Message, Kind == EVisionToast::Error && Hint.IsEmpty() ? FString(TEXT("Click to dismiss")) : Hint, Kind, Now, Topic});
	// Only a few are kept. Errors go last, because they wait for the player.
	while (Toasts.Num() > 6)
	{
		const int32 Oldest = Toasts.IndexOfByPredicate([](const FToast& One) { return One.Kind != EVisionToast::Error; });
		Toasts.RemoveAt(Oldest == INDEX_NONE ? 0 : Oldest);
	}
	for (int32& Shown : ToastShown) Shown = FMath::Min(Shown, -2);
}

void UMainMenuWidget::ClearPassingToasts()
{
	const int32 Before = Toasts.Num();
	Toasts.RemoveAll([](const FToast& One) { return One.Kind == EVisionToast::Info || One.Kind == EVisionToast::Success; });
	if (Toasts.Num() != Before) for (int32& Shown : ToastShown) Shown = FMath::Min(Shown, -2);
}

void UMainMenuWidget::DismissToast(int32 Row)
{
	const int32 Index = Toasts.Num() - 1 - Row;
	const bool bUpdate = Toasts.IsValidIndex(Index) && Toasts[Index].Topic == TEXT("Update");
	if (Toasts.IsValidIndex(Index)) Toasts.RemoveAt(Index);
	if (bUpdate) OpenPage(9);
	for (int32& Shown : ToastShown) Shown = FMath::Min(Shown, -2);
}

void UMainMenuWidget::OnToast0Clicked() { DismissToast(0); }
void UMainMenuWidget::OnToast1Clicked() { DismissToast(1); }
void UMainMenuWidget::OnToast2Clicked() { DismissToast(2); }

void UMainMenuWidget::UpdateToasts(const UNoteManagerSubsystem& NM)
{
	if (!ToastList) return;
    if(bLacquer){const float Scale=1.f/FMath::Max(.2f,UWidgetLayoutLibrary::GetViewportScale(this));ToastList->SetRenderTransformPivot(FVector2D(.5,0));ToastList->SetRenderScale(FVector2D(Scale));}
	const double Now = FPlatformTime::Seconds();
	const int32 Before = Toasts.Num();
	Toasts.RemoveAll([Now](const FToast& One) { return Now - One.Born > VisionToastLife(One.Kind, One.Topic); });
	if (Toasts.Num() != Before) for (int32& Shown : ToastShown) Shown = FMath::Min(Shown, -2);
	static const FName CinemaHint(TEXT("CinemaHint"));
	const bool bError = Toasts.ContainsByPredicate([](const FToast& One) { return One.Kind == EVisionToast::Error || One.Topic == CinemaHint; });
	// With the controls hidden in cinematic mode only an error, or the hint about the hidden controls, stays on the picture.
	ToastList->SetVisibility(bCursorHidden && !bError ? ESlateVisibility::Collapsed : ESlateVisibility::SelfHitTestInvisible);
	for (int32 Row = 0; Row < VisionToastRows; ++Row)
	{
		UButton* Item = ToastRows[Row];
		const int32 Index = Toasts.Num() - 1 - Row;
		if (Index < 0)
		{
			if (ToastShown[Row] != -1) Item->SetVisibility(ESlateVisibility::Collapsed);
			ToastShown[Row] = -1;
			continue;
		}
		const FToast& One = Toasts[Index];
		if (ToastShown[Row] < 0 || ToastDrawn[Row] != One.Kind)
		{
			const Lacquer::FTheme P;
            const FLinearColor Tint=bLacquer?(One.Kind==EVisionToast::Error?P.Coral:One.Kind==EVisionToast::Success?P.Jade:One.Kind==EVisionToast::Warning?P.Amber:P.Ash):VisionToastTint(One.Kind);
			const FLinearColor Base = One.Kind == EVisionToast::Error ? Recital::Color(TEXT("3E2229")) : Recital::Panel;
			FButtonStyle Style = Item->GetStyle();
			Style.Normal = FSlateRoundedBoxBrush(Base, 12.f, Tint, 1.f);
			Style.Hovered = FSlateRoundedBoxBrush(Base, 12.f, Recital::Ivory, 1.f);
			Style.Pressed = FSlateRoundedBoxBrush(Recital::Ink, 12.f, Tint, 1.f);
			if(bLacquer){Style.Normal=FSlateRoundedBoxBrush(P.Raised,Lacquer::T::ControlRadius,P.Edge,Lacquer::T::Hair);
                Style.Hovered=FSlateRoundedBoxBrush(P.Hover,Lacquer::T::ControlRadius,P.Copper,Lacquer::T::Hair);
                Style.Pressed=FSlateRoundedBoxBrush(P.Well,Lacquer::T::ControlRadius,P.Copper,Lacquer::T::Hair);}
            Style.NormalPadding = Style.PressedPadding = FMargin(14.f, 8.f);
			Item->SetStyle(Style);
			ToastIcons[Row]->SetText(FText::FromString(VisionToastGlyph(One.Kind)));
			ToastIcons[Row]->SetColorAndOpacity(FSlateColor(Tint));
			Recital::SetTip(Item, FText::FromString(TEXT("Click to dismiss")));
			ToastDrawn[Row] = One.Kind;
		}
		const FString Words = One.Hint.IsEmpty() ? One.Message : One.Message + TEXT("     ") + One.Hint;
		if (ToastShown[Row] != Index || ToastTexts[Row]->GetText().ToString() != Words) ToastTexts[Row]->SetText(FText::FromString(Words));
		if (ToastShown[Row] < 0) Item->SetVisibility(ESlateVisibility::Visible);
		ToastShown[Row] = Index;
		// The last half second fades.
		const double Left = VisionToastLife(One.Kind, One.Topic) - (Now - One.Born);
		Item->SetRenderOpacity(float(FMath::Clamp(Left / .5, 0., 1.)));
	}
	if (auto* Place = Cast<UCanvasPanelSlot>(ToastList->Slot))
	{
		const bool bStrip = IsOpen(SheetMusic) && !NM.bCinema;
		Place->SetPosition(FVector2D(0.f, bStrip ? BarHeight()+12.f + USheetMusicWidget::StripHeight(NM, GetCachedGeometry().GetLocalSize().Y) : BarHeight()+8.f));
	}
}

FString UMainMenuWidget::BarText(const UNoteManagerSubsystem& NM, double Seconds) const
{
	const auto& Bars = NM.GetBars();
	if (Bars.empty()) return FString();
	return FString::Printf(TEXT("bar %d"), Engraver::BarNumber(Bars, NM.GetBarAt(NM.TimeToBeat(Seconds))));
}

FString UMainMenuWidget::NoteViewName(const UNoteManagerSubsystem& NM)
{
	switch (NM.NoteView())
	{
	case UNoteManagerSubsystem::Printed: return TEXT("Always shown");
	case UNoteManagerSubsystem::Faded: return TEXT("Faded, then lit");
	default: return TEXT("Appear when played");
	}
}
