#include "UI/MainMenuWidget.h"
#include "UI/RecitalSections.h"
#include "UI/RecitalInterpretation.h"
#include "UI/RecitalSound.h"
#include "UI/PdfReaderCard.h"
#include "UI/RecitalSettings.h"
#include "UI/RecitalStyle.h"
#include "GameFramework/PlayerController.h"
#include "MediaPlayer.h"
#include "MediaTexture.h"

#include "Async/Async.h"
#include "Blueprint/WidgetTree.h"
#include "Components/MidiInputComponent.h"
#include "Components/Button.h"
#include "Components/Border.h"
#include "Components/CanvasPanel.h"
#include "Components/CanvasPanelSlot.h"
#include "Components/HorizontalBox.h"
#include "Components/HorizontalBoxSlot.h"
#include "Components/ScaleBox.h"
#include "Components/SizeBox.h"
#include "Brushes/SlateRoundedBoxBrush.h"
#include "Components/VerticalBoxSlot.h"
#include "EngineUtils.h"
#include "Components/ComboBoxString.h"
#include "Components/TextBlock.h"
#include "MIDIDeviceManager.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Parsing/SheetMusicParser.h"
#include "Subsystems/NoteManagerSubsystem.h"
#include "UI/RollNumbersWidget.h"
#include "UI/SheetMusicWidget.h"

// ---------------------------------------------------------------------------
// C++ UI construction (no Blueprint dependency)
// ---------------------------------------------------------------------------

UPianoDevicePicker::UPianoDevicePicker(const FObjectInitializer& Initializer) : Super(Initializer)
{
	InitFont(Recital::UI(13,true));
	InitForegroundColor(Recital::Ink);
	InitIsFocusable(false);
}

TSharedRef<SWidget> UMainMenuWidget::RebuildWidget()
{
	if (WidgetTree && !WidgetTree->RootWidget)
	{
		BuildUI();
	}
	return Super::RebuildWidget();
}

UButton* UMainMenuWidget::MakeButton(const FString& Label, UTextBlock** OutLabel)
{
	UButton* Btn = WidgetTree->ConstructWidget<UPianoButton>();

	UTextBlock* Txt = WidgetTree->ConstructWidget<UTextBlock>(UTextBlock::StaticClass());
	Txt->SetText(FText::FromString(Label));
	const bool Symbol = Label.Len() == 1 && Label[0] >= 0xE000;
	const bool Record = Label == TEXT("\uE7C8") || Label == TEXT("\uE71A");
	const bool Primary = Label == TEXT("\uE768");
	Txt->SetFont(Symbol ? Recital::Icon(Primary ? 17.f : 16.f) : Recital::UI(12,true));
	Txt->SetColorAndOpacity(FSlateColor(Primary ? Recital::Ink : Record ? Recital::Color(TEXT("FF948B")) : Recital::Ivory));
	FButtonStyle Style = Btn->GetStyle();
	const FLinearColor Base = Record ? Recital::Color(TEXT("37232C")) : Recital::Panel;
	const FVector4 Shape = Primary ? FVector4(16,16,3,16) : Record ? FVector4(22) : FVector4(3,18,3,18);
	Style.Normal = FSlateRoundedBoxBrush(Primary ? Recital::Brass : Base, Shape, Primary ? Recital::Brass : Recital::Line, 1.f);
	Style.Hovered = FSlateRoundedBoxBrush(Primary ? Recital::Ivory : Recital::Line, Shape, Recital::Brass, 1.f);
	Style.Pressed = FSlateRoundedBoxBrush(Primary ? Recital::Jade : Recital::Ink, Shape);
	Style.NormalPadding = Style.PressedPadding = FMargin(13.f,12.f);
	Btn->SetStyle(Style);
	Btn->AddChild(Txt);

	if (OutLabel) *OutLabel = Txt;
	return Btn;
}

void UMainMenuWidget::BuildUI()
{
	UCanvasPanel* Root = WidgetTree->ConstructWidget<UCanvasPanel>(
		UCanvasPanel::StaticClass(), TEXT("RootCanvas"));
	WidgetTree->RootWidget = Root;

	// Behind everything else, over the scene.
	auto* Numbers = WidgetTree->ConstructWidget<URollNumbersWidget>();
	Numbers->SetVisibility(ESlateVisibility::HitTestInvisible);
	auto* NumbersSlot = Root->AddChildToCanvas(Numbers);
	NumbersSlot->SetAnchors(FAnchors(0.f,0.f,1.f,1.f));
	NumbersSlot->SetOffsets(FMargin(0.f));

	auto* Panel = WidgetTree->ConstructWidget<UBorder>();
	Header = Panel;
	Panel->SetBrushColor(Recital::Ink);
	Panel->SetPadding(FMargin(20.f, 9.f));
	auto* Dock = Root->AddChildToCanvas(Panel);
	Dock->SetAnchors(FAnchors(0.f,0.f,1.f,0.f));
	Dock->SetOffsets(FMargin(0.f,0.f,0.f,86.f));
	auto* Fit = WidgetTree->ConstructWidget<UScaleBox>();
	Fit->SetStretch(EStretch::ScaleToFit);
	Fit->SetStretchDirection(EStretchDirection::DownOnly);
	Panel->AddChild(Fit);
	auto* Row = WidgetTree->ConstructWidget<UHorizontalBox>();
	Fit->AddChild(Row);
	auto AddBtn = [&](UWidget* Widget, float Gap = 6.f)
	{
		auto* Cell = Row->AddChildToHorizontalBox(Widget);
		Cell->SetVerticalAlignment(VAlign_Center);
		Cell->SetPadding(FMargin(0.f,0.f,Gap,0.f));
	};
	auto Label = [&](const TCHAR* Text, int32 Size, FLinearColor Color)
	{
		auto* T = WidgetTree->ConstructWidget<UTextBlock>();
		T->SetText(FText::FromString(Text));
		T->SetFont(Size >= 21 ? Recital::Font(Size) : Recital::UI(Size, Size<=11, Size<=11 ? 70 : 0));
		T->SetColorAndOpacity(FSlateColor(Color));
		return T;
	};
	const FLinearColor Mint = Recital::Brass, Muted = Recital::Mist;
	// A small fan of organ pipes beside the engraved wordmark.
	for (int32 H : {15, 27, 40, 31, 21})
	{
		auto* Box = WidgetTree->ConstructWidget<USizeBox>();
		Box->SetWidthOverride(4.f);
		Box->SetHeightOverride(H);
		auto* Pipe = WidgetTree->ConstructWidget<UBorder>();
		Pipe->SetBrush(FSlateRoundedBoxBrush(H > 25 ? Mint : Recital::Ivory, 2.f));
		Box->AddChild(Pipe);
		Box->SetRenderTransformPivot(FVector2D(.5, 1.));
		Pipes.Add(Box);
		AddBtn(Box, H == 21 ? 11.f : 3.f);
	}
	AddBtn(Label(TEXT("Vision"), 28, Recital::Ivory), 18.f);
	TxtMode = Label(TEXT("LIVE"), 10, Recital::Jade);
	TxtMode->SetMinDesiredWidth(99.f);
	AddBtn(TxtMode, 25.f);
	auto Action = [&](const TCHAR* Glyph, const FString& Tip, float Gap = 6.f, UTextBlock** Out = nullptr)
	{
		auto* Btn = MakeButton(Glyph,Out);
		Btn->SetToolTipText(FText::FromString(Tip));
		AddBtn(Btn,Gap);
		return Btn;
	};
	BtnLiveMode = Action(TEXT("\uE80F"),Vision::Hint(Vision::EAction::Live));
	BtnStartRecord = Action(TEXT("\uE7C8"),Vision::Hint(TEXT("Record a take"), Vision::EAction::Record));
	BtnStopRecord = Action(TEXT("\uE71A"),Vision::Hint(TEXT("Finish recording"), Vision::EAction::Record));
	BtnImportScore = Action(TEXT("\uE8B7"),Vision::Hint(TEXT("Open a PDF, MIDI or MusicXML file"), Vision::EAction::Open));
	BtnSections = Action(TEXT("\uE8F1"),Vision::Hint(Vision::EAction::Sheets));
	BtnSave = Action(TEXT("\uE74E"),Vision::Hint(Vision::EAction::Save),23.f);
	auto* Modes = WidgetTree->ConstructWidget<UBorder>();
	Modes->SetBrush(FSlateRoundedBoxBrush(Recital::Panel, FVector4(2,19,2,19)));
	Modes->SetPadding(FMargin(3.f));
	auto* Choices = WidgetTree->ConstructWidget<UHorizontalBox>();
	Modes->AddChild(Choices);
	BtnStraight = MakeButton(TEXT("Straight"));
	BtnML = MakeButton(TEXT("ML"));
	BtnStraight->SetToolTipText(FText::FromString(Vision::Hint(TEXT("Play original MIDI timing and touch, or the written rhythm, through Felt"), Vision::EAction::Style)));
	BtnML->SetToolTipText(FText::FromString(Vision::Hint(TEXT("Play and show an interpretation learned from pianists"), Vision::EAction::Style)));
	Choices->AddChildToHorizontalBox(BtnStraight);
	Choices->AddChildToHorizontalBox(BtnML);
	AddBtn(Modes);
	BtnInterpretation = Action(TEXT("\uE9E9"),Vision::Hint(TEXT("Interpretation: styles, controls, recordings and pieces"), Vision::EAction::Interpretation));
	BtnSound = Action(TEXT("\uE767"),Vision::Hint(TEXT("Sound: piano, lid, room, distance and recording"), Vision::EAction::Sound) + TEXT("\n") + Vision::Hint(Vision::EAction::CompareSound),26.f);
	SelectedPerformance = -1;
	TxtPiece = Label(TEXT(""),13,Recital::Ivory);
	TxtPiece->SetFont(Recital::Font(16,true));
	TxtPiece->SetMinDesiredWidth(266.f);
	AddBtn(TxtPiece,30.f);
	UTextBlock* CinemaLabel = nullptr;
	BtnCinema = Action(TEXT("\uE714"),Vision::Hint(Vision::EAction::Cinema),6.f,&CinemaLabel);
	TxtCinema = CinemaLabel;
	BtnPresets = Action(TEXT("\uE790"),Vision::Hint(Vision::EAction::Presets));
	BtnKeys = Action(TEXT("\uE765"),Vision::Hint(Vision::EAction::Help));
	BtnSettings = Action(TEXT("\uE713"),Vision::Hint(Vision::EAction::Settings),24.f);
	// What just happened, below the transport.
	BuildToasts(Root);

	TxtCurrentBeat = Label(TEXT("Beat 1"), 10, Muted);
	TxtCurrentBeat->SetMinDesiredWidth(116.f);
	TxtCurrentBeat->SetColorAndOpacity(FSlateColor(Recital::Brass));
	AddBtn(TxtCurrentBeat, 20.f);
	TxtDeviceStatus = Label(TEXT("MIDI"), 10, Muted);
	TxtDeviceStatus->SetMinDesiredWidth(80.f);
	AddBtn(TxtDeviceStatus, 6.f);
	DeviceComboBox = WidgetTree->ConstructWidget<UPianoDevicePicker>();
	auto Combo = DeviceComboBox->GetWidgetStyle();
	auto& Button = Combo.ComboButtonStyle.ButtonStyle;
	Button.Normal = FSlateRoundedBoxBrush(Recital::Ivory, FVector4(18,2,18,2));
	Button.Hovered = FSlateRoundedBoxBrush(Recital::Jade, FVector4(18,2,18,2));
	Button.Pressed = Button.Hovered;
	Button.NormalPadding = Button.PressedPadding = FMargin(14.f, 7.f);
	Combo.ComboButtonStyle.MenuBorderBrush = FSlateRoundedBoxBrush(Recital::Ivory, FVector4(2,16,2,16), Recital::Brass, 1.f);
	Combo.ComboButtonStyle.MenuBorderPadding = FMargin(6);
	Combo.ComboButtonStyle.DownArrowImage.TintColor = Recital::Ink;
	DeviceComboBox->SetWidgetStyle(Combo);
	auto Items = DeviceComboBox->GetItemStyle();
	Items.EvenRowBackgroundBrush = Items.OddRowBackgroundBrush = FSlateRoundedBoxBrush(Recital::Ivory, 0.f);
	Items.EvenRowBackgroundHoveredBrush = Items.OddRowBackgroundHoveredBrush = FSlateRoundedBoxBrush(Recital::Jade, FVector4(2,12,2,12));
	Items.ActiveBrush = Items.InactiveBrush = Items.ActiveHoveredBrush = Items.InactiveHoveredBrush = FSlateRoundedBoxBrush(Recital::Brass, FVector4(2,12,2,12));
	Items.TextColor = Items.SelectedTextColor = Recital::Ink;
	DeviceComboBox->SetItemStyle(Items);
	auto* DeviceWidth = WidgetTree->ConstructWidget<USizeBox>();
	DeviceWidth->SetWidthOverride(248.f);
	DeviceWidth->AddChild(DeviceComboBox);
	AddBtn(DeviceWidth, 0.f);

	// --- Transport -----------------------------------------------------------
	auto* Strip = WidgetTree->ConstructWidget<UBorder>();
	Transport = Strip;
	Strip->SetBrushColor(Recital::Color(TEXT("2B202E")));
	Strip->SetPadding(FMargin(20.f, 4.f));
	Strip->SetVerticalAlignment(VAlign_Center);
	auto* StripSlot = Root->AddChildToCanvas(Strip);
	StripSlot->SetAnchors(FAnchors(0.f,0.f,1.f,0.f));
	StripSlot->SetOffsets(FMargin(0.f,86.f,0.f,52.f));
	auto* Bar = WidgetTree->ConstructWidget<UHorizontalBox>();
	Strip->AddChild(Bar);
	const auto Add = [&](UWidget* Widget, float Gap = 6.f)
	{
		auto* Cell = Bar->AddChildToHorizontalBox(Widget);
		Cell->SetVerticalAlignment(VAlign_Center);
		Cell->SetPadding(FMargin(0.f,0.f,Gap,0.f));
		return Cell;
	};
	const auto Small = [&](const TCHAR* Text, const FString& Tip, UTextBlock** OutLabel = nullptr)
	{
		UButton* Button = MakeButton(Text, OutLabel);
		FButtonStyle Style = Button->GetStyle();
		Style.NormalPadding = Style.PressedPadding = FMargin(12.f,7.f);
		Button->SetStyle(Style);
		Button->SetToolTipText(FText::FromString(Tip));
		return Button;
	};
	const auto Fixed = [&](UTextBlock* Text, float Width)
	{
		Text->SetMinDesiredWidth(Width);
		Text->SetJustification(ETextJustify::Center);
		return Text;
	};
	UTextBlock* Text = nullptr;
	BtnPlayPause = Small(TEXT("\uE768"), Vision::Hint(Vision::EAction::PlayPause), &Text);
	TxtPlayPause = Fixed(Text, 21.f);
	Add(BtnPlayPause, 15.f);
	TxtTime = Fixed(Label(TEXT("0:00 / 0:00"), 13, FLinearColor(.8f,.86f,.92f)), 104.f);
	Add(TxtTime, 10.f);

	Timeline = WidgetTree->ConstructWidget<UPianoSlider>();
	FSliderStyle Rail = Timeline->GetWidgetStyle();
	Rail.SetBarThickness(4.f);
	Rail.SetNormalBarImage(FSlateRoundedBoxBrush(FLinearColor(.09f,.12f,.17f), 3.f));
	Rail.SetHoveredBarImage(FSlateRoundedBoxBrush(FLinearColor(.13f,.18f,.24f), 3.f));
	Rail.SetDisabledBarImage(FSlateRoundedBoxBrush(FLinearColor(.035f,.045f,.06f), 3.f));
	Rail.SetNormalThumbImage(FSlateRoundedBoxBrush(Mint, FVector4(2,8,2,8), FVector2f(16.f)));
	Rail.SetHoveredThumbImage(FSlateRoundedBoxBrush(Recital::Jade, FVector4(2,9,2,9), FVector2f(18.f)));
	Rail.SetDisabledThumbImage(FSlateRoundedBoxBrush(FLinearColor(.07f,.09f,.11f), 6.f, FVector2f(12.f)));
	Timeline->SetWidgetStyle(Rail);
	Timeline->SetToolTipText(FText::FromString(TEXT("Drag to any point. ") + Vision::Hint(Vision::EAction::Back) + TEXT(", ") + Vision::Hint(Vision::EAction::Forward)));
	Add(Timeline, 10.f)->SetSize(FSlateChildSize(ESlateSizeRule::Fill));

	TxtBar = Fixed(Label(TEXT(""), 13, Muted), 104.f);
	Add(TxtBar, 16.f);
	BtnSlower = Small(TEXT("\uE738"), Vision::Hint(Vision::EAction::Slower));
	BtnTempo = Small(TEXT("120 BPM"), FString(TEXT("Tempo. Click to reset")), &Text);
	TxtTempo = Fixed(Text, 142.f);
	BtnFaster = Small(TEXT("\uE710"), Vision::Hint(Vision::EAction::Faster));
	Add(BtnSlower, 3.f);
	Add(BtnTempo, 3.f);
	Add(BtnFaster, 16.f);
	BtnLoop = Small(TEXT("\uE8EE"),Vision::Hint(Vision::EAction::LoopToggle) + TEXT("\n") + Vision::Hint(Vision::EAction::LoopStart) + TEXT("\n") + Vision::Hint(Vision::EAction::LoopEnd),&Text);
	TxtLoop = Text;
	Add(BtnLoop);
	BtnSheet = Small(TEXT("\uE8A5"), Vision::Hint(Vision::EAction::ToggleSheet) + TEXT("\n") + Vision::Hint(Vision::EAction::ToggleLine), &Text);
	TxtSheet = Text;
	BtnReveal = Small(TEXT("\uE7B3"), Vision::Hint(Vision::EAction::NoteDisplay), &Text);
	TxtReveal = Text;
	Add(BtnSheet);
	Add(BtnReveal, 0.f);

	SheetMusic = WidgetTree->ConstructWidget<USheetMusicWidget>();
	auto* SheetSlot = Root->AddChildToCanvas(SheetMusic);
	SheetSlot->SetAnchors(FAnchors(0.f,0.f,1.f,0.f));
	SheetSlot->SetOffsets(FMargin(0.f,138.f,0.f,USheetMusicWidget::PanelHeight));
	Dock->SetZOrder(2);
	StripSlot->SetZOrder(2);

	Preferences = WidgetTree->ConstructWidget<URecitalSettings>();
	Preferences->Menu = this;
	auto* SettingsSlot = Root->AddChildToCanvas(Preferences);
	SettingsSlot->SetAnchors(FAnchors(0,0,1,1));
	SettingsSlot->SetOffsets(FMargin(0));
	SettingsSlot->SetZOrder(5);

	Sections = WidgetTree->ConstructWidget<URecitalSections>();
	Sections->Menu = this;
	auto* SectionsSlot = Root->AddChildToCanvas(Sections);
	SectionsSlot->SetAnchors(FAnchors(0,0,1,1));
	SectionsSlot->SetOffsets(FMargin(0));
	SectionsSlot->SetZOrder(5);

	Interpretation = WidgetTree->ConstructWidget<URecitalInterpretation>();
	Interpretation->Menu = this;
	auto* MindSlot = Root->AddChildToCanvas(Interpretation);
	MindSlot->SetAnchors(FAnchors(1,0,1,1));
	MindSlot->SetOffsets(FMargin(-URecitalInterpretation::Width,138.f,URecitalInterpretation::Width,0));
	MindSlot->SetZOrder(4);

	SoundPanel = WidgetTree->ConstructWidget<URecitalSound>();
	SoundPanel->Menu = this;
	auto* SoundSlot = Root->AddChildToCanvas(SoundPanel);
	SoundSlot->SetAnchors(FAnchors(1,0,1,1));
	SoundSlot->SetOffsets(FMargin(-URecitalInterpretation::Width,138.f,URecitalInterpretation::Width,0));
	SoundSlot->SetZOrder(4);

	ReaderCard = WidgetTree->ConstructWidget<UPdfReaderCard>();
	ReaderCard->Menu = this;
	ReaderCard->SetVisibility(ESlateVisibility::Collapsed);
	auto* ReaderSlot = Root->AddChildToCanvas(ReaderCard);
	ReaderSlot->SetAnchors(FAnchors(0,0,1,1));
	ReaderSlot->SetOffsets(FMargin(0));
	ReaderSlot->SetZOrder(6);

	// The bars leave upward together and the score comes out from under them.
	AddPart(Header, FVector2D(0., -138.), true);
	AddPart(Transport, FVector2D(0., -138.), true);
	AddPart(SheetMusic, FVector2D(0., -USheetMusicWidget::PanelHeight), false);
	AddPart(Preferences, FVector2D::ZeroVector, false);
	AddPart(Sections, FVector2D::ZeroVector, false);
	AddPart(Interpretation, FVector2D(180., 0.), false);
	AddPart(SoundPanel, FVector2D(180., 0.), false);
	WidgetTree->ForEachWidget([this](UWidget* Widget) { if (auto* Button = Cast<UPianoButton>(Widget)) Lively.Add({Button}); });
}

// Platform-specific file dialog
#if PLATFORM_WINDOWS
#include "Windows/AllowWindowsPlatformTypes.h"
#include <commdlg.h>
#include "Windows/HideWindowsPlatformTypes.h"
#endif

// ---------------------------------------------------------------------------
// Lifecycle
// ---------------------------------------------------------------------------

void UMainMenuWidget::NativeConstruct()
{
	Super::NativeConstruct();

	BtnCinema->OnClicked.AddDynamic(this, &UMainMenuWidget::OnCinemaClicked);
	BtnSettings->OnClicked.AddDynamic(this, &UMainMenuWidget::OnSettingsClicked);
	BtnSections->OnClicked.AddDynamic(this, &UMainMenuWidget::OnSectionsClicked);
	BtnInterpretation->OnClicked.AddDynamic(this, &UMainMenuWidget::OnInterpretationClicked);
	BtnSound->OnClicked.AddDynamic(this, &UMainMenuWidget::OnSoundClicked);
	// Bind buttons
	if (BtnLiveMode)
		BtnLiveMode->OnClicked.AddDynamic(this, &UMainMenuWidget::OnLiveModeClicked);
	if (BtnStartRecord)
		BtnStartRecord->OnClicked.AddDynamic(this, &UMainMenuWidget::OnStartRecordClicked);
	if (BtnStopRecord)
		BtnStopRecord->OnClicked.AddDynamic(this, &UMainMenuWidget::OnStopRecordClicked);
	BtnLoop->OnClicked.AddDynamic(this, &UMainMenuWidget::OnLoopClicked);
	BtnSave->OnClicked.AddDynamic(this, &UMainMenuWidget::OnSaveClicked);
	BtnPresets->OnClicked.AddDynamic(this, &UMainMenuWidget::OnPresetsClicked);
	BtnKeys->OnClicked.AddDynamic(this, &UMainMenuWidget::OnShortcutsClicked);
	BtnPlayPause->OnClicked.AddDynamic(this, &UMainMenuWidget::OnPlayPauseClicked);
	ToastRows[0]->OnClicked.AddDynamic(this, &UMainMenuWidget::OnToast0Clicked);
	ToastRows[1]->OnClicked.AddDynamic(this, &UMainMenuWidget::OnToast1Clicked);
	ToastRows[2]->OnClicked.AddDynamic(this, &UMainMenuWidget::OnToast2Clicked);
	BtnSlower->OnClicked.AddDynamic(this, &UMainMenuWidget::OnSlowerClicked);
	BtnTempo->OnClicked.AddDynamic(this, &UMainMenuWidget::OnTempoClicked);
	BtnFaster->OnClicked.AddDynamic(this, &UMainMenuWidget::OnFasterClicked);
	BtnStraight->OnClicked.AddDynamic(this, &UMainMenuWidget::OnStraightClicked);
	BtnML->OnClicked.AddDynamic(this, &UMainMenuWidget::OnMLClicked);
	BtnSheet->OnClicked.AddDynamic(this, &UMainMenuWidget::OnSheetClicked);
	BtnReveal->OnClicked.AddDynamic(this, &UMainMenuWidget::OnRevealClicked);
	Timeline->OnMouseCaptureBegin.AddDynamic(this, &UMainMenuWidget::OnTimelineGrabbed);
	Timeline->OnMouseCaptureEnd.AddDynamic(this, &UMainMenuWidget::OnTimelineReleased);
	Timeline->OnValueChanged.AddDynamic(this, &UMainMenuWidget::OnTimelineMoved);
	if (BtnImportScore)
		BtnImportScore->OnClicked.AddDynamic(this, &UMainMenuWidget::OnImportScoreClicked);
	if (DeviceComboBox)
		DeviceComboBox->OnSelectionChanged.AddDynamic(
			this, &UMainMenuWidget::OnDeviceSelectionChanged);

	PopulateDeviceList();
#if !UE_BUILD_SHIPPING
	// No two actions on one key where both could act, and no command on a letter of the computer piano.
	{
		const TArray<FString> Problems = Vision::Check();
		for (const FString& Problem : Problems) UE_LOG(LogTemp, Error, TEXT("[Vision] Action table: %s"), *Problem);
		UE_LOG(LogTemp, Display, TEXT("[Vision] Action table check %s: %d actions"), Problems.IsEmpty() ? TEXT("passed") : TEXT("failed"), Vision::Actions().Num());
		if (FParse::Param(FCommandLine::Get(), TEXT("ProbeActions"))) FPlatformMisc::RequestExit(false);
	}
	if (FParse::Param(FCommandLine::Get(), TEXT("RenderOffscreen")))
	{
		if (FParse::Param(FCommandLine::Get(), TEXT("ProbeCinema"))) ToggleCinema();
		if (auto* NM = GetNoteManager())
		{
			int32 Scene = 0;
			if (FParse::Value(FCommandLine::Get(), TEXT("ProbeScene="), Scene))
			{
				NM->Look.Scene = FMath::Clamp(Scene,0,4);
				NM->Look.bSceneMotion = FParse::Param(FCommandLine::Get(), TEXT("ProbeMotion"));
				if (!NM->bCinema) ToggleCinema();
			}
			int32 Preset = 0;
			if (FParse::Value(FCommandLine::Get(),TEXT("ProbePreset="),Preset))
			{
				NM->Look = FPianoPreferences::Factory(Preset);
				NM->ApplyPreferences();
			}
			// Any preferences, such as -ProbeLook="(Room=1,ScoreNotes=1,bScoreLine=True)".
			FString Fields;
			if (FParse::Value(FCommandLine::Get(), TEXT("ProbeLook="), Fields, false))
			{
				FPianoPreferences::StaticStruct()->ImportText(*Fields, &NM->Look, nullptr, PPF_None, GWarn, TEXT("ProbeLook"));
				NM->ApplyPreferences();
			}
			if (FParse::Param(FCommandLine::Get(),TEXT("ProbeSaveStudio")))
			{
				auto& Saved = NM->Studio.Presets.AddDefaulted_GetRef();
				Saved.Name=TEXT("Night study");
				Saved.Settings=FPianoPreferences::Factory(2);
				NM->Look.Width=.65f;
				NM->ApplyPreferences();
			}
			if (FParse::Param(FCommandLine::Get(),TEXT("ProbeLoadStudio")))
			{
				const bool Good = NM->Studio.Presets.Num()==1 && NM->Studio.Presets[0].Name==TEXT("Night study") &&
					NM->Studio.Presets[0].Settings.Palette==2 && NM->Look.Width==.65f;
				UE_LOG(LogTemp, Display,TEXT("[Vision] Studio restart %s"),Good ? TEXT("passed") : TEXT("failed"));
			}
		}
		if (FParse::Param(FCommandLine::Get(),TEXT("ProbeControls"))) ProbeControls();
		int32 Tab = 0;
		if (FParse::Value(FCommandLine::Get(), TEXT("ProbeSettings="), Tab))
		{
			Preferences->Page = FMath::Clamp(Tab, 0, 8);
			ToggleSettings();
		}
		// The interpretation panel, with -ProbeAdvanced for every control.
		if (FParse::Value(FCommandLine::Get(), TEXT("ProbeInterpretation="), Tab))
		{
			if (auto* NM = GetNoteManager()) NM->Interpreter.Book.bAdvanced = FParse::Param(FCommandLine::Get(), TEXT("ProbeAdvanced"));
			ShowInterpretation(true, FMath::Clamp(Tab, 0, 3));
		}
		if (FParse::Param(FCommandLine::Get(), TEXT("ProbeSoundPanel")))
		{
			if (auto* NM = GetNoteManager()) NM->Sounds.Book.bDetails = FParse::Param(FCommandLine::Get(), TEXT("ProbeAdvanced"));
			ShowSound(true);
		}
		if (FParse::Param(FCommandLine::Get(), TEXT("ProbeSounds"))) ProbeSounds();
		int32 Mode = 0;
		if (FParse::Value(FCommandLine::Get(), TEXT("ProbeUseML="), Mode)) if (auto* NM = GetNoteManager()) NM->SetMLPlayback(Mode > 0);
		// Any sound, such as -ProbeSound="1 age=0.5", or the name of one in Content/Performance/Sounds.
		FString Voice;
		if (FParse::Value(FCommandLine::Get(), TEXT("ProbeSound="), Voice, false))
			if (auto* NM = GetNoteManager())
			{
				if (NM->Sounds.Find(Voice)) NM->Sounds.Choose(Voice);
				else { NM->Sounds.Book.Everywhere.Id = TEXT("neutral"); NM->Sounds.Book.Everywhere.Own = Voice; }
			}
		// The sections panel on a file, with -ProbePages=29-39 marked and opened by -ProbeOpen.
		FScoreSection Marked;
		if (FParse::Value(FCommandLine::Get(), TEXT("ProbeSections="), Marked.Source))
		{
			FString Range, From, To;
			FParse::Value(FCommandLine::Get(), TEXT("ProbeTitle="), Marked.Title);
			ShowSections(true, false);
			Sections->Edit(Marked);
			if (FParse::Value(FCommandLine::Get(), TEXT("ProbePages="), Range) && Range.Split(TEXT("-"), &From, &To))
			{
				Sections->PickPage(FCString::Atoi(*From));
				Sections->PickPage(FCString::Atoi(*To));
			}
			if (FParse::Param(FCommandLine::Get(), TEXT("ProbeOpen"))) Sections->SaveAndOpen();
		}
	}
	FString Probe;
	if (FParse::Param(FCommandLine::Get(), TEXT("RenderOffscreen")) &&
		FParse::Value(FCommandLine::Get(), TEXT("ProbeScore="), Probe))
	{
		ImportScore(Probe);
		// -ProbeReader shows the reader card, and -ProbeReaderOpen also answers it.
		if (FParse::Param(FCommandLine::Get(), TEXT("ProbeReaderOpen"))) ReaderCard->Confirm();
		// -ProbeSheet=folder writes the engraved lines there and quits.
		FString Folder;
		if (FParse::Value(FCommandLine::Get(), TEXT("ProbeSheet="), Folder)) ProbeSheet(Folder);
	}
#endif
}

void UMainMenuWidget::NativeTick(const FGeometry& MyGeometry, float DeltaTime)
{
	Super::NativeTick(MyGeometry, DeltaTime);

	// Live MIDI connection status (updates as the piano is plugged in/out)
	if (TxtDeviceStatus)
	{
		if (UMidiInputComponent* Midi = GetMidiComponent())
		{
			DeviceComboBox->GetParent()->SetVisibility(Midi->GetAvailableDeviceNames().IsEmpty()
				? ESlateVisibility::Collapsed : ESlateVisibility::Visible);
			TxtDeviceStatus->SetToolTipText(FText::FromString(Midi->GetStatusText()));
			const bool Hit = FPlatformTime::Seconds() - Midi->LastNoteTime < .28;
			const bool Open = Midi->IsDeviceOpen();
			TxtDeviceStatus->SetText(FText::FromString(!Open ? TEXT("NO INPUT") : Hit ? TEXT("NOTE IN") : TEXT("MIDI IN")));
			TxtDeviceStatus->SetColorAndOpacity(FSlateColor(Hit ? FLinearColor(.22f,1.f,.62f) : FLinearColor(.58f,.61f,.69f)));
			if (DeviceComboBox->GetOptionCount() != Midi->GetAvailableDeviceNames().Num() ||
				(Open && Midi->GetActiveDeviceName() != DeviceComboBox->GetSelectedOption()))
			{
				DeviceComboBox->ClearOptions();
				PopulateDeviceList();
			}
		}
	}

	if (UNoteManagerSubsystem* NM = GetNoteManager())
	{
		const bool Recording = NM->GetMode() == EVisionMode::Recording;
		const bool Playing = NM->GetMode() == EVisionMode::Playback;
		BtnLiveMode->SetVisibility(Playing ? ESlateVisibility::Visible : ESlateVisibility::Collapsed);
		BtnImportScore->SetVisibility(Recording ? ESlateVisibility::Collapsed : ESlateVisibility::Visible);
		BtnSections->SetVisibility(Recording ? ESlateVisibility::Collapsed : ESlateVisibility::Visible);
		BtnStartRecord->SetVisibility(Recording ? ESlateVisibility::Collapsed : ESlateVisibility::Visible);
		BtnStopRecord->SetVisibility(Recording ? ESlateVisibility::Visible : ESlateVisibility::Collapsed);
		UpdateCinema(*NM, MyGeometry);
		UpdateTransport(*NM);
		Animate(*NM, DeltaTime);
		if (TxtMode)
		{
			static const TMap<EVisionMode, FString> ModeNames =
			{
				{ EVisionMode::Live,      TEXT("LIVE") },
				{ EVisionMode::Playback,  TEXT("PLAYBACK") },
				{ EVisionMode::Recording, TEXT("RECORDING") },
			};
			const FString* Name = ModeNames.Find(NM->GetMode());
			TxtMode->SetText(FText::FromString(Playing && NM->Look.Practice ? TEXT("PRACTICE") : Name ? *Name : TEXT("")));
		}

	}
}

void UMainMenuWidget::OnStraightClicked()
{
	if (auto* NM = GetNoteManager(); NM && NM->UsesML()) RunAction(Vision::EAction::Style);
}

void UMainMenuWidget::OnMLClicked()
{
	if (auto* NM = GetNoteManager(); NM && !NM->UsesML()) RunAction(Vision::EAction::Style);
}

void UMainMenuWidget::UpdateTransport(UNoteManagerSubsystem& NM)
{
	BtnStraight->SetIsEnabled(!NM.IsRecording() && !NM.bMatching && !NM.IsMatched());
	BtnML->SetIsEnabled(!NM.IsRecording() && !NM.bMatching && !NM.IsMatched());
	if (SelectedPerformance != int32(NM.UsesML()))
	{
		SelectedPerformance = int32(NM.UsesML());
		const auto Select = [](UButton* Button, bool bActive)
		{
			auto Style = Button->GetStyle();
			const FLinearColor Mint = Recital::Jade;
			Style.Normal = FSlateRoundedBoxBrush(bActive ? Mint : FLinearColor::Transparent, FVector4(2,16,2,16));
			Style.Hovered = FSlateRoundedBoxBrush(bActive ? Recital::Ivory : Recital::Line, FVector4(2,16,2,16));
			Style.Pressed = FSlateRoundedBoxBrush(bActive ? Recital::Brass : Recital::Ink, FVector4(2,16,2,16));
			Style.NormalPadding = Style.PressedPadding = FMargin(17.f, 8.f);
			Button->SetStyle(Style);
			auto* Label = CastChecked<UTextBlock>(Button->GetChildAt(0));
			Label->SetColorAndOpacity(FSlateColor(bActive ? FLinearColor(.005f,.028f,.027f) : FLinearColor(.68f,.74f,.82f)));
		};
		Select(BtnStraight, !NM.UsesML());
		Select(BtnML, NM.UsesML());
	}
	const bool Playback = NM.GetMode() == EVisionMode::Playback;
	const bool Ready = NM.HasPerformance() && !NM.IsRecording();
	const auto SetText = [](UTextBlock* Text, const FString& Value)
	{
		if (Text->GetText().ToString() != Value) Text->SetText(FText::FromString(Value));
	};
	const auto Clock = [](double Seconds)
	{
		const int32 Whole = FMath::Max(0, FMath::FloorToInt32(Seconds));
		return FString::Printf(TEXT("%d:%02d"), Whole / 60, Whole % 60);
	};
	BtnPlayPause->SetIsEnabled(Ready);
	BtnLoop->SetIsEnabled(Ready);
	TxtLoop->SetColorAndOpacity(FSlateColor(NM.bLoop ? Recital::Jade : Recital::Mist));
	BtnSave->SetIsEnabled(!bImporting);
	FString Piece = !Loaded.Source.IsEmpty() ? Loaded.GetName() : Ready ? TEXT("Recorded performance") : TEXT("");
	if (NM.bLoop) Piece = FString::Printf(TEXT("Loop   %.1fs   \u2013   %.1fs"),NM.LoopStart(),NM.LoopEnd());
	if (Playback && NM.Look.Practice) Piece = NM.IsWaiting() ? NM.PracticePrompt() : FString(TEXT("Guided practice"));
	if (NM.IsRecording()) Piece = TEXT("Recording");
	SetText(TxtPiece, Piece.Len() > 26 ? Piece.Left(25)+TEXT("\u2026") : Piece);
	TxtPiece->SetToolTipText(FText::FromString(Piece));
	Timeline->SetIsEnabled(Ready);
	SetText(TxtPlayPause, NM.IsPlayingBack() || (bGrabbed && NM.WillResume()) ? TEXT("\uE769") : TEXT("\uE768"));

	// Keep a clean frame during playback, including after a paused seek.
	if (NM.IsPlayingBack() && !bWasPlaying && BtnImportScore->GetIsEnabled()) ClearPassingToasts();
	bWasPlaying = NM.IsPlayingBack();

	const double Length = NM.GetDuration(), At = FMath::Clamp(NM.GetPosition(), 0., Length);
	SetText(TxtTime, Clock(At) + TEXT(" / ") + Clock(Length));
	if (!bGrabbed) Timeline->SetValue(Length > 0 ? float(At / Length) : 0.f);
	const auto& Bars = NM.GetBars();
	SetText(TxtBar, Ready && !Bars.empty() ? FString::Printf(TEXT("Bar %d / %d"),
		Engraver::BarNumber(Bars, NM.GetBarAt(NM.TimeToBeat(At))), Engraver::BarNumber(Bars, (int32)Bars.size() - 1)) : TEXT(""));
	SetText(TxtTempo, Playback
		? FString::Printf(TEXT("%.0f BPM  %.0f%%"), NM.GetCurrentTempo(), NM.GetPlaybackRate() * 100.f)
		: FString::Printf(TEXT("%.0f BPM"), NM.GetCurrentTempo()));

	const bool Sheet = NM.bCinema || (Playback && NM.ShowSheet() && !NM.GetSheet().empty());
	auto* Page = CastChecked<UCanvasPanelSlot>(SheetMusic->Slot);
	Page->SetAnchors(FAnchors(0,0,1,NM.bCinema ? 1.f : 0.f));
	Page->SetOffsets(NM.bCinema ? FMargin(0) : FMargin(0,138,IsOpen(Interpretation) || IsOpen(SoundPanel) ? URecitalInterpretation::Width : 0,USheetMusicWidget::PanelHeight * NM.Look.SheetScale));
	SetOpen(SheetMusic, Sheet);
	const bool bStrip = !NM.bCinema;
	TxtSheet->SetColorAndOpacity(FSlateColor((bStrip ? NM.Look.bSheet : NM.Look.bScoreLine) ? Recital::Jade : Recital::Mist));
	TxtReveal->SetColorAndOpacity(FSlateColor(NM.NoteView() == UNoteManagerSubsystem::Printed ? Recital::Mist : NM.NoteView() == UNoteManagerSubsystem::Faded ? Recital::Brass : Recital::Jade));
	BtnReveal->SetIsEnabled(NM.bCinema || NM.Look.bSheet);
	BtnSheet->SetVisibility(NM.InRenderedScene() ? ESlateVisibility::Collapsed : ESlateVisibility::Visible);
	BtnReveal->SetVisibility(NM.InRenderedScene() ? ESlateVisibility::Collapsed : ESlateVisibility::Visible);
	TxtCinema->SetColorAndOpacity(FSlateColor(NM.bCinema ? Recital::Brass : Recital::Ivory));
	SetText(TxtCurrentBeat, NM.bMatching ? TEXT("  MATCHING") : NM.IsMatched() ? TEXT("  MATCHED") :
		NM.HasMediaSound() ? TEXT("  MEDIA SOUND") : NM.HasInstrument() ? TEXT("  FELT   /   VST3") : TEXT("  AUDIO OFF"));
	UpdateToasts(NM);
}

// ---------------------------------------------------------------------------
// MIDI device list
// ---------------------------------------------------------------------------

void UMainMenuWidget::PopulateDeviceList()
{
	if (!DeviceComboBox) return;

	if (auto* Midi = GetMidiComponent())
	{
		for (auto& Name : Midi->GetAvailableDeviceNames())
			DeviceComboBox->AddOption(Name);
		DeviceComboBox->SetSelectedOption(Midi->GetActiveDeviceName());
	}
}

UMidiInputComponent* UMainMenuWidget::GetMidiComponent() const
{
	if (UWorld* World = GetWorld())
	{
		for (TActorIterator<AActor> It(World); It; ++It)
		{
			if (UMidiInputComponent* Comp =
			    It->FindComponentByClass<UMidiInputComponent>())
			{
				return Comp;
			}
		}
	}
	return nullptr;
}

void UMainMenuWidget::OnDeviceSelectionChanged(FString SelectedItem,
                                                ESelectInfo::Type SelectionType)
{
	if (SelectionType == ESelectInfo::Direct || SelectedItem.IsEmpty()) return;
	// Find the PianoManager's MIDI component and switch device
	if (UWorld* World = GetWorld())
	{
		for (TActorIterator<AActor> It(World); It; ++It)
		{
			if (UMidiInputComponent* Comp =
			    It->FindComponentByClass<UMidiInputComponent>())
			{
				Comp->OpenDeviceByName(SelectedItem);
				break;
			}
		}
	}
}

// ---------------------------------------------------------------------------
// Mode buttons
// ---------------------------------------------------------------------------

void UMainMenuWidget::OnLiveModeClicked()
{
	if (UNoteManagerSubsystem* NM = GetNoteManager())
	{
		if (NM->bCinema) ToggleCinema();
		if (NM->IsRecording()) { OnStopRecordClicked(); return; }
		NM->StopPlayback();
		NM->SetMode(EVisionMode::Live);
	}
}

void UMainMenuWidget::OnStartRecordClicked()
{
	if (UNoteManagerSubsystem* NM = GetNoteManager())
	{
		if (NM->bCinema) ToggleCinema();
		if (BtnImportScore->GetIsEnabled()) ClearPassingToasts();
		NM->StartRecording();
		Toast(TEXT("Recording. Play on your piano."), EVisionToast::Info, Vision::Hint(TEXT("Finish"), Vision::EAction::Record), TEXT("Record"));
	}
}

void UMainMenuWidget::OnStopRecordClicked()
{
	if (UNoteManagerSubsystem* NM = GetNoteManager())
	{
		NM->StopRecording();
		RemoveMedia();
		if (NM->MidiStatus.StartsWith(TEXT("Saved"))) Toast(TEXT("Take finished. ") + NM->MidiStatus, EVisionToast::Success, FString(), TEXT("Record"));
		else if (!NM->MidiStatus.IsEmpty()) Toast(TEXT("Take finished. ") + NM->MidiStatus, EVisionToast::Warning, FString(), TEXT("Record"));
		else Toast(TEXT("Take finished."), EVisionToast::Info, FString(), TEXT("Record"));
		NM->LoadLastRecording();
		SheetMusic->Title = TEXT("Recorded performance");
		Loaded = FScoreSection();
		NM->SetMode(EVisionMode::Live);
	}
}

void UMainMenuWidget::OnPlayPauseClicked()
{
	if (UNoteManagerSubsystem* NM = GetNoteManager())
	{
		NM->TogglePlayback();
	}
}

void UMainMenuWidget::OnLoopClicked()
{
	RunAction(Vision::EAction::LoopToggle);
}

void UMainMenuWidget::OnSaveClicked()
{
	if (auto* NM = GetNoteManager())
	{
		NM->MidiStatus.Reset();
		const bool bTake = NM->IsRecording() || NM->HasPerformance();
		const bool bMidi = bTake && NM->SaveMidi();
		const bool bSettings = NM->SaveStudio();
		if (bTake && !bMidi) Toast(NM->MidiStatus, EVisionToast::Error);
		else if (!bSettings) Toast(TEXT("Could not save settings. ") + NM->SaveStatus, EVisionToast::Error);
		else Toast(bMidi ? NM->MidiStatus + TEXT(" and the settings") : FString(TEXT("Settings saved")), EVisionToast::Success, FString(), TEXT("Save"));
	}
}

void UMainMenuWidget::OpenPage(int32 Index)
{
	Preferences->Page = Index;
	if (!IsOpen(Preferences)) ToggleSettings();
	else Preferences->Refresh();
}

void UMainMenuWidget::OnPresetsClicked() { OpenPage(4); }
void UMainMenuWidget::OnShortcutsClicked() { OpenPage(8); }

void UMainMenuWidget::OnTimelineGrabbed()
{
	bGrabbed = true;
	if (UNoteManagerSubsystem* NM = GetNoteManager()) NM->BeginScrub();
}

void UMainMenuWidget::OnTimelineMoved(float Value)
{
	// The slider also reports the values we set while playing.
	if (!bGrabbed) return;
	if (UNoteManagerSubsystem* NM = GetNoteManager()) NM->Seek(Value * NM->GetDuration());
}

void UMainMenuWidget::OnTimelineReleased()
{
	bGrabbed = false;
	if (UNoteManagerSubsystem* NM = GetNoteManager()) NM->EndScrub();
}

void UMainMenuWidget::OnSlowerClicked()
{
	RunAction(Vision::EAction::Slower);
}

void UMainMenuWidget::OnTempoClicked()
{
	if (UNoteManagerSubsystem* NM = GetNoteManager())
	{
		NM->ResetTempo();
		Toast(NM->GetMode() == EVisionMode::Playback ? FString(TEXT("Speed back to 100%")) : FString::Printf(TEXT("Grid tempo back to %.0f"), NM->GetCurrentTempo()),
			EVisionToast::Info, FString(), TEXT("Tempo"));
	}
}

void UMainMenuWidget::OnFasterClicked()
{
	RunAction(Vision::EAction::Faster);
}

void UMainMenuWidget::OnSheetClicked()
{
	if (UNoteManagerSubsystem* NM = GetNoteManager()) RunAction(NM->bCinema ? Vision::EAction::ToggleLine : Vision::EAction::ToggleSheet);
}

void UMainMenuWidget::OnRevealClicked()
{
	RunAction(Vision::EAction::NoteDisplay);
}

// ---------------------------------------------------------------------------
// Score import (Windows file dialog)
// ---------------------------------------------------------------------------

void UMainMenuWidget::OnImportScoreClicked()
{
	ChooseScore(false);
}

void UMainMenuWidget::OnSectionsClicked()
{
	ShowSections(!IsOpen(Sections));
}

void UMainMenuWidget::ShowSections(bool bShow, bool bUseLoaded)
{
	if (bShow && IsOpen(Preferences)) ToggleSettings();
	const bool bWasShown = IsOpen(Sections);
	SetOpen(Sections, bShow);
	// Letters typed into a name must not play notes or start the piece.
	if (UNoteManagerSubsystem* NM = GetNoteManager()) NM->bTyping = bShow;
	if (bShow && !bWasShown && bUseLoaded) Sections->Edit(Loaded);
	if (!bShow && bWasShown) FSlateApplication::Get().SetAllUserFocusToGameViewport();
	LastMotion = FPlatformTime::Seconds();
}

void UMainMenuWidget::ChooseScore(bool bSections, bool bTakes)
{
#if PLATFORM_WINDOWS
	if (bImporting) return;
	PauseForPicker();
	OPENFILENAMEW Ofn;
	wchar_t FilePath[4096] = { 0 };
	ZeroMemory(&Ofn, sizeof(Ofn));
	Ofn.lStructSize = sizeof(Ofn);
	Ofn.hwndOwner = static_cast<HWND>(const_cast<void*>(FSlateApplication::Get().FindBestParentWindowHandleForDialogs(nullptr)));
	Ofn.lpstrFilter = L"Sheet music (PDF, MIDI, MusicXML)\0*.pdf;*.mid;*.midi;*.xml;*.musicxml\0Sheet music PDF\0*.pdf\0All Files\0*.*\0";
	FString Folder;
	if (bTakes)
	{
		Folder=FPaths::ConvertRelativePathToFull(FPianoStudio::Directory()/TEXT("Takes"));
		IFileManager::Get().MakeDirectory(*Folder,true);
		FPaths::MakePlatformFilename(Folder);
		Ofn.lpstrInitialDir=*Folder;
		Ofn.lpstrFilter=L"Vision takes\0*.mid;*.midi\0";
	}
	Ofn.lpstrFile   = FilePath;
	Ofn.nMaxFile    = UE_ARRAY_COUNT(FilePath);
	Ofn.Flags       = OFN_PATHMUSTEXIST | OFN_FILEMUSTEXIST | OFN_NOCHANGEDIR;

	if (GetOpenFileNameW(&Ofn))
	{
		const FString Path(FilePath);
		if (bSections)
		{
			FScoreSection Whole;
			Whole.Source = Path;
			ShowSections(true, false);
			Sections->Edit(Whole);
		}
		else if (FPaths::GetExtension(Path).Equals(TEXT("pdf"), ESearchCase::IgnoreCase)) Sections->Offer(Path);
		else ImportScore(Path);
	}
#else
	UE_LOG(LogTemp, Warning,
	       TEXT("[Vision] File dialog only implemented on Windows."));
#endif
}

void UMainMenuWidget::ImportScore(const FString& Path)
{
	FScoreSection Whole;
	Whole.Source = Path;
	ImportSection(Whole);
}

void UMainMenuWidget::ImportSection(const FScoreSection& Section)
{
	if (bImporting) return;
	// Renders without a player open the score at once, unless they are there to check the card.
	const bool bNoPlayer = FParse::Param(FCommandLine::Get(), TEXT("RenderOffscreen")) && !FParse::Param(FCommandLine::Get(), TEXT("ProbeReader")) && !FParse::Param(FCommandLine::Get(), TEXT("ProbeReaderOpen"));
	if (Section.IsPdf() && !bNoPlayer) ReaderCard->Ask(Section);
	else StartImport(Section);
}

void UMainMenuWidget::CancelImport()
{
	if (!ImportCancel) return;
	ImportCancel->Store(true);
	ImportCancel.Reset();
	bImporting = false;
	BtnImportScore->SetIsEnabled(true);
	BtnStartRecord->SetIsEnabled(true);
	ReaderCard->Close();
	Toast(TEXT("Reading cancelled. Nothing was opened."), EVisionToast::Info, FString(), TEXT("Import"));
}

void UMainMenuWidget::StartImport(const FScoreSection& Section)
{
	if (bImporting) return;
	PauseForPicker();
	bImporting = true;
	const auto Token = MakeShared<TAtomic<bool>>(false);
	ImportCancel = Token;
	const bool bPdf = Section.IsPdf();
	BtnImportScore->SetIsEnabled(false);
	BtnStartRecord->SetIsEnabled(false);
	ClearPassingToasts();
	ReaderCard->Show(Section);
	Async(EAsyncExecution::Thread, [Weak = TWeakObjectPtr<UMainMenuWidget>(this), Section, bPdf, Token]()
	{
		FParsedScore Parsed = USheetMusicParser::ParseSection(Section, [Weak, Token](const FString& Step, float Share)
		{
			AsyncTask(ENamedThreads::GameThread, [Weak, Token, Step, Share]()
			{
				if (UMainMenuWidget* Menu = Weak.Get(); Menu && !Token->Load()) Menu->ReaderCard->Update(Step, Share);
			});
		}, &Token.Get());
		AsyncTask(ENamedThreads::GameThread, [Weak, Section, bPdf, Token, Score = MoveTemp(Parsed)]()
		{
			UMainMenuWidget* Menu = Weak.Get();
			if (!Menu || Token->Load()) return;
			Menu->ImportCancel.Reset();
			Menu->bImporting = false;
			Menu->BtnImportScore->SetIsEnabled(true);
			Menu->BtnStartRecord->SetIsEnabled(true);
			Menu->ReaderCard->Close();
			if (Score.bClockFailed)
			{
				Menu->ReaderCard->Fail(Section, Score.ErrorMessage);
				UE_LOG(LogTemp, Warning, TEXT("[Vision] Clock: %s"), *Score.ErrorMessage);
				return;
			}
			if (!Score.bSuccess)
			{
				Menu->Toast(FString::Printf(TEXT("Could not open %s. %s"), *Section.GetName(), *Score.ErrorMessage), EVisionToast::Error);
				UE_LOG(LogTemp, Warning, TEXT("[Vision] Score parse error: %s"), *Score.ErrorMessage);
				return;
			}
			if (UNoteManagerSubsystem* NM = Menu->GetNoteManager())
			{
				if (NM->IsRecording()) NM->StopRecording();
				// A backdrop may be chosen before the score. Only timing is piece-specific.
				++Menu->MediaJob;
				NM->bMatching = false;
				for (auto* Clip : {&Menu->Film, &Menu->Track}) if (Clip->bMatched) Menu->OpenClip(*Clip, FString(), false);
				Menu->MediaStatus = Menu->MediaName();
				NM->SetSource(Section.Source, Section.FirstPage, Score.CutBars, bPdf && Section.Reader == 0);
				NM->LoadParsedScore(Score);
				Menu->SheetMusic->Title = Section.GetName();
				Menu->Loaded = Section;
				Menu->LoadedBars = Score.SourceBars;
				Menu->LoadedCut = Score.CutBars;
				Menu->LoadedNumber = Score.FirstNumber;
				// Show the first page and the first notes, ready to fall.
				NM->Seek(0.);
				UE_LOG(LogTemp, Display, TEXT("Score loaded: %d notes, %.1f BPM"), Score.Notes.Num(), Score.BPM);
#if !UE_BUILD_SHIPPING
				if (FParse::Param(FCommandLine::Get(),TEXT("RenderOffscreen")))
				{
					if (FParse::Param(FCommandLine::Get(),TEXT("ProbeSaveStudio"))) NM->SaveMidi();
					if (FParse::Param(FCommandLine::Get(),TEXT("ProbeSwitching"))) Menu->ProbeSwitching();
					if (FParse::Param(FCommandLine::Get(),TEXT("ProbeBook"))) Menu->ProbeBook();
					if (FParse::Param(FCommandLine::Get(),TEXT("ProbeGuided"))) { NM->Look.Practice=1; NM->ApplyPreferences(); }
					if (FParse::Param(FCommandLine::Get(),TEXT("ProbeLoop")))
					{
						NM->Seek(.25); NM->SetLoopPoint(false);
						NM->Seek(1.75); NM->SetLoopPoint(true);
						NM->Seek(.25);
					}
				}
				FString Clip;
				if (FParse::Param(FCommandLine::Get(), TEXT("RenderOffscreen")) && FParse::Value(FCommandLine::Get(), TEXT("ProbeMedia="), Clip))
					Menu->OpenMedia(Clip, FParse::Param(FCommandLine::Get(), TEXT("ProbeMatch")));
				if (FParse::Param(FCommandLine::Get(), TEXT("RenderOffscreen")) &&
					!NM->bMatching && FParse::Param(FCommandLine::Get(), TEXT("ProbePlayback"))) NM->StartPlayback();
#endif
				Menu->Toast(FString::Printf(TEXT("Opened %s: %d notes."), *Section.GetName(), Score.Notes.Num()), EVisionToast::Success,
					Vision::Hint(TEXT("Play"), Vision::EAction::PlayPause), TEXT("Import"));
				if (!Score.Warning.IsEmpty()) Menu->Toast(Score.Warning, EVisionToast::Warning);
				else if (bPdf) Menu->Toast(TEXT("The notes were read from a picture of the page, so a few may be wrong."), EVisionToast::Warning);
			}
		});
	});
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

UNoteManagerSubsystem* UMainMenuWidget::GetNoteManager() const
{
	if (const UWorld* W = GetWorld())
	{
		if (const UGameInstance* GI = W->GetGameInstance())
		{
			return GI->GetSubsystem<UNoteManagerSubsystem>();
		}
	}
	return nullptr;
}
