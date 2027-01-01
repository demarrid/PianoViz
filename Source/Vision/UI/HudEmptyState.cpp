#include "UI/MainMenuWidget.h"
#include "UI/Kit/Tokens.h"
#include "UI/RecitalTooltips.h"

#include "Actors/PianoKeyActor.h"
#include "Blueprint/WidgetTree.h"
#include "Blueprint/WidgetLayoutLibrary.h"
#include "Brushes/SlateRoundedBoxBrush.h"
#include "Components/Border.h"
#include "Components/CanvasPanel.h"
#include "Components/CanvasPanelSlot.h"
#include "Components/HorizontalBox.h"
#include "Components/HorizontalBoxSlot.h"
#include "Components/MidiInputComponent.h"
#include "Components/Overlay.h"
#include "Components/OverlaySlot.h"
#include "Components/SizeBox.h"
#include "Components/TextBlock.h"
#include "Components/VerticalBox.h"
#include "Components/VerticalBoxSlot.h"
#include "Subsystems/NoteManagerSubsystem.h"
#include "UI/PdfReaderCard.h"
#include "UI/RecitalStyle.h"

void UMainMenuWidget::BuildEmptyState(UCanvasPanel* Root)
{
	auto* Card = WidgetTree->ConstructWidget<UBorder>();
	const Lacquer::FTheme P;
    Card->SetBrush(bLacquer?FSlateRoundedBoxBrush(P.Base,Lacquer::T::PanelRadius,P.Edge,Lacquer::T::Hair):FSlateRoundedBoxBrush(Recital::Ink.CopyWithNewOpacity(.92f), 16.f, Recital::Line, 1.f));
	Card->SetPadding(FMargin(26.f, 20.f));
	auto* Column = WidgetTree->ConstructWidget<UVerticalBox>();
	Card->AddChild(Column);
	const auto Text = [this](const FString& Words, float Size, FLinearColor Tint, bool bBold = false)
	{
		auto* Block = WidgetTree->ConstructWidget<UTextBlock>();
		Block->SetText(FText::FromString(Words));
		Block->SetFont(Size >= 20 ? Recital::Font(Size) : Recital::UI(Size, bBold));
		if(bLacquer){const Lacquer::FTheme Theme;Block->SetFont(Size>=20?Lacquer::Font(Lacquer::T::Section):Lacquer::SettingsControlFont());
            if(Tint==Recital::Ivory)Tint=Theme.Ivory;else if(Tint==Recital::Mist)Tint=Theme.Ash;else if(Tint==Recital::Brass)Tint=Theme.Copper;}
        Block->SetColorAndOpacity(FSlateColor(Tint));
		return Block;
	};
	const auto AddLine = [&](UWidget* Widget, float Above)
	{
		Column->AddChildToVerticalBox(Widget)->SetPadding(FMargin(0.f, Above, 0.f, 0.f));
	};
	AddLine(Text(TEXT("Three ways to start"), 24, Recital::Ivory), 0.f);

	// 1. A piano. The words follow the MIDI state, with a way to look again.
	auto* PianoRow = WidgetTree->ConstructWidget<UHorizontalBox>();
	PianoRow->AddChildToHorizontalBox(Text(TEXT("1"), 14, Recital::Brass, true))->SetPadding(FMargin(0.f, 0.f, 12.f, 0.f));
	TxtEmptyPiano = Text(TEXT(""), 14, Recital::Ivory);
	PianoRow->AddChildToHorizontalBox(TxtEmptyPiano)->SetVerticalAlignment(VAlign_Center);
	AddLine(PianoRow, 14.f);

	// 2. A score.
	auto* OpenRow = WidgetTree->ConstructWidget<UHorizontalBox>();
	OpenRow->AddChildToHorizontalBox(Text(TEXT("2"), 14, Recital::Brass, true))->SetPadding(FMargin(0.f, 0.f, 12.f, 0.f));
	BtnEmptyOpen = MakeButton(Vision::Hint(TEXT("Open a score"), Vision::EAction::Open));
	OpenRow->AddChildToHorizontalBox(BtnEmptyOpen)->SetVerticalAlignment(VAlign_Center);
	auto* OpenNote = Text(TEXT("PDF, MIDI or MusicXML"), 12, Recital::Mist);
	auto* OpenNoteSlot = OpenRow->AddChildToHorizontalBox(OpenNote);
	OpenNoteSlot->SetVerticalAlignment(VAlign_Center);
	OpenNoteSlot->SetPadding(FMargin(12.f, 0.f, 0.f, 0.f));
	AddLine(OpenRow, 10.f);

	// 3. The computer keys, with a picture of where the notes are.
	auto* KeysRow = WidgetTree->ConstructWidget<UHorizontalBox>();
	KeysRow->AddChildToHorizontalBox(Text(TEXT("3"), 14, Recital::Brass, true))->SetPadding(FMargin(0.f, 0.f, 12.f, 0.f));
	BtnEmptyKeys = MakeButton(TEXT("Play with the computer keys"));
	KeysRow->AddChildToHorizontalBox(BtnEmptyKeys)->SetVerticalAlignment(VAlign_Center);
	AddLine(KeysRow, 10.f);

	// White keys in a row, black keys over the gaps between them, as on a piano.
	constexpr float White = 30.f, Gap = 2.f, Black = 20.f;
	auto* Keys = WidgetTree->ConstructWidget<UOverlay>();
	auto* WhiteRow = WidgetTree->ConstructWidget<UHorizontalBox>();
	auto* BlackRow = WidgetTree->ConstructWidget<UHorizontalBox>();
	const auto Key = [&](UHorizontalBox* Row, const TCHAR* Letter, bool bBlack, float LeftGap)
	{
		auto* Box = WidgetTree->ConstructWidget<USizeBox>();
		Box->SetWidthOverride(bBlack ? Black : White);
		Box->SetHeightOverride(bBlack ? 30.f : 46.f);
		auto* KeyFace = WidgetTree->ConstructWidget<UBorder>();
		KeyFace->SetBrush(FSlateRoundedBoxBrush(bBlack ? Recital::Ink : Recital::Ivory, 3.f, Recital::Line, 1.f));
		KeyFace->SetHorizontalAlignment(HAlign_Center);
		KeyFace->SetVerticalAlignment(VAlign_Bottom);
		KeyFace->SetPadding(FMargin(0.f, 0.f, 0.f, 3.f));
		KeyFace->AddChild(Text(Letter, 12, bBlack ? Recital::Ivory : Recital::Ink, true));
		Box->AddChild(KeyFace);
		Row->AddChildToHorizontalBox(Box)->SetPadding(FMargin(LeftGap, 0.f, 0.f, 0.f));
	};
	bool bFirst = true;
	for (const TCHAR* Letter : {TEXT("A"), TEXT("S"), TEXT("D"), TEXT("F"), TEXT("G"), TEXT("H"), TEXT("J"), TEXT("K"), TEXT("L")})
	{
		Key(WhiteRow, Letter, false, bFirst ? 0.f : Gap);
		bFirst = false;
	}
	// A black key sits over the line between two white keys: after A, S, F, G, H and K.
	float Edge = 0.f;
	for (const TPair<int32, const TCHAR*>& Sharp : {TPair<int32, const TCHAR*>(1, TEXT("W")), TPair<int32, const TCHAR*>(2, TEXT("E")),
		TPair<int32, const TCHAR*>(4, TEXT("T")), TPair<int32, const TCHAR*>(5, TEXT("Y")), TPair<int32, const TCHAR*>(6, TEXT("U")), TPair<int32, const TCHAR*>(8, TEXT("O"))})
	{
		const float Left = Sharp.Key * (White + Gap) - Gap * .5f - Black * .5f;
		Key(BlackRow, Sharp.Value, true, Left - Edge);
		Edge = Left + Black;
	}
	Keys->AddChildToOverlay(WhiteRow);
	Keys->AddChildToOverlay(BlackRow)->SetVerticalAlignment(VAlign_Top);
	KeyMap = Keys;
	auto* MapRow = WidgetTree->ConstructWidget<UHorizontalBox>();
	MapRow->AddChildToHorizontalBox(Keys)->SetPadding(FMargin(26.f, 0.f, 0.f, 0.f));
	auto* MapNote = Text(FString::Printf(TEXT("%s and %s move the octave"), *Vision::KeyText(Vision::EAction::OctaveDown), *Vision::KeyText(Vision::EAction::OctaveUp)), 12, Recital::Mist);
	auto* MapNoteSlot = MapRow->AddChildToHorizontalBox(MapNote);
	MapNoteSlot->SetVerticalAlignment(VAlign_Bottom);
	MapNoteSlot->SetPadding(FMargin(16.f, 0.f, 0.f, 2.f));
	KeyMapRow = MapRow;
	AddLine(MapRow, 10.f);

	EmptyCard = Card;
	Card->SetVisibility(ESlateVisibility::Collapsed);
	auto* Place = Root->AddChildToCanvas(Card);
	Place->SetAutoSize(true);
	Place->SetAnchors(FAnchors(.5f, 0.f));
	Place->SetAlignment(FVector2D(.5f, 0.f));
	Place->SetPosition(FVector2D(0.f, BarHeight()+32.f));
	Place->SetZOrder(1);
}

void UMainMenuWidget::UpdateEmptyState(UNoteManagerSubsystem& NM)
{
	if (!EmptyCard) return;
	// Once something has been played or opened the card has done its work for this session.
	if (!bPlayedLive && NM.GetMode() == EVisionMode::Live)
		for (int32 Key = 21; Key <= 108; ++Key)
			if (const auto* Actor = NM.GetKeyActor(Key); Actor && Actor->GetPressFraction() > .5f) { bPlayedLive = true; break; }
	const bool bShow = !bPlayedLive && NM.GetMode() == EVisionMode::Live && !NM.HasPerformance() && Loaded.Source.IsEmpty() && !NM.bCinema
		&& OpenPanels() == Vision::EPanel::None && !IsReaderBusy() && !FParse::Param(FCommandLine::Get(), TEXT("RenderOffscreen"));
	EmptyCard->SetVisibility(bShow || bProbeEmpty ? ESlateVisibility::SelfHitTestInvisible : ESlateVisibility::Collapsed);
	if (!(bShow || bProbeEmpty)) return;
    if(bLacquer){
        const float Scale=1.f/FMath::Max(.2f,UWidgetLayoutLibrary::GetViewportScale(this));
        EmptyCard->SetRenderTransformPivot(FVector2D(.5,0));EmptyCard->SetRenderScale(FVector2D(Scale));
        if(auto* Place=Cast<UCanvasPanelSlot>(EmptyCard->Slot))Place->SetPosition(FVector2D(0,BarHeight()+32.f*Scale));
    }
	FString Piano = TEXT("Connect a MIDI piano with USB and turn it on.");
	if (const UMidiInputComponent* Midi = GetMidiComponent(); Midi && Midi->IsDeviceOpen())
		Piano = FString::Printf(TEXT("Piano connected: %s. Play a note."), *Midi->GetActiveDeviceName());
	else if (Midi && !Midi->GetAvailableDeviceNames().IsEmpty())
		Piano = bLacquer?TEXT("Choose your piano from the More menu."):TEXT("Choose your piano in the list at the top right.");
	if (TxtEmptyPiano->GetText().ToString() != Piano) TxtEmptyPiano->SetText(FText::FromString(Piano));
	const FString Keys = NM.Look.bKeys ? TEXT("Computer keys are on: play the letters below") : TEXT("Play with the computer keys");
	auto* KeysText = CastChecked<UTextBlock>(BtnEmptyKeys->GetChildAt(0));
	if (KeysText->GetText().ToString() != Keys) KeysText->SetText(FText::FromString(Keys));
	Recital::SetTip(BtnEmptyKeys, FText::FromString(NM.Look.bKeys ? TEXT("Click to turn the computer piano off") : TEXT("Click to play notes with the letters of your keyboard")));
	KeyMapRow->SetVisibility(NM.Look.bKeys ? ESlateVisibility::SelfHitTestInvisible : ESlateVisibility::Collapsed);
}

bool UMainMenuWidget::IsReaderBusy() const
{
	return bImporting || (ReaderCard && ReaderCard->IsAsking());
}

void UMainMenuWidget::OnEmptyKeysClicked()
{
	if (auto* NM = GetNoteManager())
	{
		NM->Look.bKeys = !NM->Look.bKeys;
		NM->ApplyPreferences();
		Toast(NM->Look.bKeys ? TEXT("Computer keys on. A S D F G H J K L are the white keys.") : TEXT("Computer keys off"), EVisionToast::Info, FString(), TEXT("Keys"));
	}
}
