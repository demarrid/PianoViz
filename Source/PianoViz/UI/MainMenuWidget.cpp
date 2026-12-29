#include "UI/MainMenuWidget.h"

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
	FSlateFontInfo Font = Txt->GetFont();
	Font.Size = 13;
	Txt->SetFont(Font);
	Txt->SetColorAndOpacity(FSlateColor(FLinearColor::White));
	FButtonStyle Style = Btn->GetStyle();
	const bool Record = Label == TEXT("Record");
	Style.Normal = FSlateRoundedBoxBrush(Record ? FLinearColor(.32f,.043f,.069f) : FLinearColor(.038f,.043f,.067f), 19.f);
	Style.Hovered = FSlateRoundedBoxBrush(FLinearColor(.09f,.14f,.17f), 19.f);
	Style.Pressed = FSlateRoundedBoxBrush(FLinearColor(.025f,.21f,.19f), 19.f);
	Style.NormalPadding = Style.PressedPadding = FMargin(22.f,11.f);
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
	Panel->SetBrushColor(FLinearColor(.007f,.009f,.015f));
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
		auto Font = T->GetFont();
		Font.Size = Size;
		T->SetFont(Font);
		T->SetColorAndOpacity(FSlateColor(Color));
		return T;
	};
	const FLinearColor Mint(.22f,.84f,.68f);
	const FLinearColor Muted(.49f,.55f,.63f);
	// Five bars echo a chord on the note roll.
	for (int32 H : {16, 28, 39, 25, 18})
	{
		auto* Box = WidgetTree->ConstructWidget<USizeBox>();
		Box->SetWidthOverride(5.f);
		Box->SetHeightOverride(H);
		auto* Bar = WidgetTree->ConstructWidget<UBorder>();
		Bar->SetBrush(FSlateRoundedBoxBrush(H > 25 ? Mint : FLinearColor(.46f,.34f,1.f), 2.5f));
		Box->AddChild(Bar);
		AddBtn(Box, H == 18 ? 14.f : 3.f);
	}
	AddBtn(Label(TEXT("PianoViz"), 22, FLinearColor::White), 18.f);
	TxtMode = Label(TEXT("LIVE"), 11, Mint);
	auto* Badge = WidgetTree->ConstructWidget<UBorder>();
	Badge->SetBrush(FSlateRoundedBoxBrush(FLinearColor(.014f,.075f,.071f), 14.f));
	Badge->SetPadding(FMargin(12.f, 5.f));
	Badge->AddChild(TxtMode);
	AddBtn(Badge, 60.f);
	BtnLiveMode      = MakeButton(TEXT("Live"));
	BtnStartRecord   = MakeButton(TEXT("Record"));
	BtnStopRecord    = MakeButton(TEXT("End recording"));
	BtnImportScore   = MakeButton(TEXT("Import score"));
	AddBtn(BtnLiveMode);
	AddBtn(BtnStartRecord);
	AddBtn(BtnStopRecord);
	AddBtn(BtnImportScore);
	BtnImportScore->SetToolTipText(FText::FromString(TEXT("Open sheet music (PDF), MIDI or MusicXML")));
	ImportStatus = Label(TEXT(""), 13, Mint);
	ImportStatus->SetVisibility(ESlateVisibility::Collapsed);
	ImportStatus->SetShadowOffset(FVector2D(1.f, 1.5f));
	ImportStatus->SetShadowColorAndOpacity(FLinearColor(0.f,0.f,0.f,.9f));
	auto* StatusSlot = Root->AddChildToCanvas(ImportStatus);
	StatusSlot->SetAutoSize(true);
	StatusSlot->SetAnchors(FAnchors(.5f, 0.f));
	StatusSlot->SetAlignment(FVector2D(.5f, 0.f));
	StatusSlot->SetPosition(FVector2D(0.f, 146.f));

	TxtCurrentBeat = Label(TEXT("Beat 1"), 12, Muted);
	TxtCurrentBeat->SetMinDesiredWidth(155.f);
	TxtCurrentBeat->SetColorAndOpacity(FSlateColor(FLinearColor(.66f,.55f,1.f)));
	AddBtn(TxtCurrentBeat, 36.f);
	TxtDeviceStatus = Label(TEXT("MIDI"), 11, Muted);
	TxtDeviceStatus->SetMinDesiredWidth(80.f);
	AddBtn(TxtDeviceStatus, 6.f);
	DeviceComboBox = WidgetTree->ConstructWidget<UComboBoxString>();
	auto Combo = DeviceComboBox->GetWidgetStyle();
	auto& Button = Combo.ComboButtonStyle.ButtonStyle;
	Button.Normal = FSlateRoundedBoxBrush(FLinearColor(.54f,.66f,.72f), 16.f);
	Button.Hovered = FSlateRoundedBoxBrush(FLinearColor(.50f,.67f,.65f), 6.f);
	Button.Pressed = Button.Hovered;
	Button.NormalPadding = Button.PressedPadding = FMargin(14.f, 7.f);
	DeviceComboBox->SetWidgetStyle(Combo);
	AddBtn(DeviceComboBox, 0.f);

	// --- Transport -----------------------------------------------------------
	auto* Strip = WidgetTree->ConstructWidget<UBorder>();
	Strip->SetBrushColor(FLinearColor(.011f,.014f,.022f));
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
	const auto Small = [&](const TCHAR* Text, const TCHAR* Tip, UTextBlock** OutLabel = nullptr)
	{
		UButton* Button = MakeButton(Text, OutLabel);
		FButtonStyle Style = Button->GetStyle();
		Style.NormalPadding = Style.PressedPadding = FMargin(15.f,8.f);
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
	BtnRestart = Small(TEXT("Start"), TEXT("Back to the beginning (Home)"));
	BtnPlayPause = Small(TEXT("Play"), TEXT("Play or pause (Space)"), &Text);
	TxtPlayPause = Fixed(Text, 48.f);
	BtnStopPlayback = Small(TEXT("Stop"), TEXT("Stop and return to live playing"));
	Add(BtnRestart);
	Add(BtnPlayPause);
	Add(BtnStopPlayback, 16.f);
	TxtTime = Fixed(Label(TEXT("0:00 / 0:00"), 13, FLinearColor(.8f,.86f,.92f)), 104.f);
	Add(TxtTime, 10.f);

	Timeline = WidgetTree->ConstructWidget<UPianoSlider>();
	FSliderStyle Track = Timeline->GetWidgetStyle();
	Track.SetBarThickness(6.f);
	Track.SetNormalBarImage(FSlateRoundedBoxBrush(FLinearColor(.09f,.12f,.17f), 3.f));
	Track.SetHoveredBarImage(FSlateRoundedBoxBrush(FLinearColor(.13f,.18f,.24f), 3.f));
	Track.SetDisabledBarImage(FSlateRoundedBoxBrush(FLinearColor(.035f,.045f,.06f), 3.f));
	Track.SetNormalThumbImage(FSlateRoundedBoxBrush(Mint, 8.f, FVector2f(16.f)));
	Track.SetHoveredThumbImage(FSlateRoundedBoxBrush(FLinearColor(.45f,1.f,.85f), 9.f, FVector2f(18.f)));
	Track.SetDisabledThumbImage(FSlateRoundedBoxBrush(FLinearColor(.07f,.09f,.11f), 6.f, FVector2f(12.f)));
	Timeline->SetWidgetStyle(Track);
	Timeline->SetToolTipText(FText::FromString(TEXT("Drag to any point. Left and Right move five seconds")));
	Add(Timeline, 10.f)->SetSize(FSlateChildSize(ESlateSizeRule::Fill));

	TxtBar = Fixed(Label(TEXT(""), 13, Muted), 104.f);
	Add(TxtBar, 16.f);
	BtnSlower = Small(TEXT("-"), TEXT("Slower (Down)"));
	BtnTempo = Small(TEXT("120 BPM"), TEXT("Tempo. Click to reset"), &Text);
	TxtTempo = Fixed(Text, 124.f);
	BtnFaster = Small(TEXT("+"), TEXT("Faster (Up)"));
	Add(BtnSlower, 3.f);
	Add(BtnTempo, 3.f);
	Add(BtnFaster, 16.f);
	BtnSheet = Small(TEXT("Sheet"), TEXT("Show or hide the sheet music (N)"), &Text);
	TxtSheet = Text;
	BtnReveal = Small(TEXT("Follow line"), TEXT("Switch between a moving line and notes that appear as they are played (M)"), &Text);
	TxtReveal = Fixed(Text, 112.f);
	Add(BtnSheet);
	Add(BtnReveal, 0.f);

	SheetMusic = WidgetTree->ConstructWidget<USheetMusicWidget>();
	SheetMusic->SetVisibility(ESlateVisibility::Collapsed);
	auto* SheetSlot = Root->AddChildToCanvas(SheetMusic);
	SheetSlot->SetAnchors(FAnchors(0.f,0.f,1.f,0.f));
	SheetSlot->SetOffsets(FMargin(0.f,138.f,0.f,USheetMusicWidget::PanelHeight));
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

	// Bind buttons
	if (BtnLiveMode)
		BtnLiveMode->OnClicked.AddDynamic(this, &UMainMenuWidget::OnLiveModeClicked);
	if (BtnStartRecord)
		BtnStartRecord->OnClicked.AddDynamic(this, &UMainMenuWidget::OnStartRecordClicked);
	if (BtnStopRecord)
		BtnStopRecord->OnClicked.AddDynamic(this, &UMainMenuWidget::OnStopRecordClicked);
	BtnRestart->OnClicked.AddDynamic(this, &UMainMenuWidget::OnRestartClicked);
	BtnPlayPause->OnClicked.AddDynamic(this, &UMainMenuWidget::OnPlayPauseClicked);
	BtnSlower->OnClicked.AddDynamic(this, &UMainMenuWidget::OnSlowerClicked);
	BtnTempo->OnClicked.AddDynamic(this, &UMainMenuWidget::OnTempoClicked);
	BtnFaster->OnClicked.AddDynamic(this, &UMainMenuWidget::OnFasterClicked);
	BtnSheet->OnClicked.AddDynamic(this, &UMainMenuWidget::OnSheetClicked);
	BtnReveal->OnClicked.AddDynamic(this, &UMainMenuWidget::OnRevealClicked);
	Timeline->OnMouseCaptureBegin.AddDynamic(this, &UMainMenuWidget::OnTimelineGrabbed);
	Timeline->OnMouseCaptureEnd.AddDynamic(this, &UMainMenuWidget::OnTimelineReleased);
	Timeline->OnValueChanged.AddDynamic(this, &UMainMenuWidget::OnTimelineMoved);
	if (BtnStopPlayback)
		BtnStopPlayback->OnClicked.AddDynamic(this, &UMainMenuWidget::OnStopPlaybackClicked);
	if (BtnImportScore)
		BtnImportScore->OnClicked.AddDynamic(this, &UMainMenuWidget::OnImportScoreClicked);
	if (DeviceComboBox)
		DeviceComboBox->OnSelectionChanged.AddDynamic(
			this, &UMainMenuWidget::OnDeviceSelectionChanged);

	PopulateDeviceList();
#if !UE_BUILD_SHIPPING
	FString Probe;
	if (FParse::Param(FCommandLine::Get(), TEXT("RenderOffscreen")) &&
		FParse::Value(FCommandLine::Get(), TEXT("ProbeScore="), Probe))
	{
		ImportScore(Probe);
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
		const bool Recording = NM->GetMode() == EPianoVizMode::Recording;
		const bool Playing = NM->GetMode() == EPianoVizMode::Playback;
		BtnLiveMode->SetVisibility(Recording || Playing ? ESlateVisibility::Visible : ESlateVisibility::Collapsed);
		BtnImportScore->SetVisibility(Recording ? ESlateVisibility::Collapsed : ESlateVisibility::Visible);
		BtnStartRecord->SetVisibility(Recording ? ESlateVisibility::Collapsed : ESlateVisibility::Visible);
		BtnStopRecord->SetVisibility(Recording ? ESlateVisibility::Visible : ESlateVisibility::Collapsed);
		UpdateTransport(*NM);
		if (TxtCurrentBeat)
		{
			TxtCurrentBeat->SetText(
				FText::FromString(NM->HasInstrument() ? TEXT("    FELT   /   VST3") : TEXT("    AUDIO OFF")));
		}

		if (TxtMode)
		{
			static const TMap<EPianoVizMode, FString> ModeNames =
			{
				{ EPianoVizMode::Live,      TEXT("LIVE") },
				{ EPianoVizMode::Playback,  TEXT("PLAYBACK") },
				{ EPianoVizMode::Recording, TEXT("RECORDING") },
			};
			const FString* Name = ModeNames.Find(NM->GetMode());
			TxtMode->SetText(FText::FromString(Name ? *Name : TEXT("")));
		}

	}
}

void UMainMenuWidget::UpdateTransport(UNoteManagerSubsystem& NM)
{
	const bool Playback = NM.GetMode() == EPianoVizMode::Playback;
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
	BtnRestart->SetIsEnabled(Ready && Playback);
	BtnStopPlayback->SetIsEnabled(Playback);
	Timeline->SetIsEnabled(Ready);
	SetText(TxtPlayPause, NM.IsPlayingBack() || (bGrabbed && NM.WillResume()) ? TEXT("Pause") : TEXT("Play"));

	// A finished import's message goes away once the music starts, whichever way it was started.
	if (NM.IsPlayingBack() && !bWasPlaying && BtnImportScore->GetIsEnabled()) ImportStatus->SetVisibility(ESlateVisibility::Collapsed);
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

	const bool Sheet = Playback && NM.bShowSheet && !NM.GetSheet().empty();
	SheetMusic->SetVisibility(Sheet ? ESlateVisibility::Visible : ESlateVisibility::Collapsed);
	SetText(TxtSheet, NM.bShowSheet ? TEXT("Hide sheet") : TEXT("Show sheet"));
	SetText(TxtReveal, NM.bRevealNotes ? TEXT("Notes appear") : TEXT("Follow line"));
	BtnReveal->SetIsEnabled(NM.bShowSheet);
	if (auto* Below = Cast<UCanvasPanelSlot>(ImportStatus->Slot))
		Below->SetPosition(FVector2D(0.f, Sheet ? 150.f + USheetMusicWidget::PanelHeight : 146.f));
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
		NM->StopPlayback();
		NM->StopRecording();
		NM->SetMode(EPianoVizMode::Live);
	}
}

void UMainMenuWidget::OnStartRecordClicked()
{
	if (UNoteManagerSubsystem* NM = GetNoteManager())
	{
		NM->SetMode(EPianoVizMode::Recording);
		if (BtnImportScore->GetIsEnabled()) ImportStatus->SetVisibility(ESlateVisibility::Collapsed);
		NM->StartRecording();
	}
}

void UMainMenuWidget::OnStopRecordClicked()
{
	if (UNoteManagerSubsystem* NM = GetNoteManager())
	{
		NM->StopRecording();
		NM->LoadLastRecording();
		NM->SetMode(EPianoVizMode::Live);
	}
}

void UMainMenuWidget::OnPlayPauseClicked()
{
	if (UNoteManagerSubsystem* NM = GetNoteManager())
	{
		NM->TogglePlayback();
	}
}

void UMainMenuWidget::OnRestartClicked()
{
	if (UNoteManagerSubsystem* NM = GetNoteManager()) NM->Seek(0.);
}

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
	if (UNoteManagerSubsystem* NM = GetNoteManager()) NM->StepTempo(-1);
}

void UMainMenuWidget::OnTempoClicked()
{
	if (UNoteManagerSubsystem* NM = GetNoteManager()) NM->ResetTempo();
}

void UMainMenuWidget::OnFasterClicked()
{
	if (UNoteManagerSubsystem* NM = GetNoteManager()) NM->StepTempo(1);
}

void UMainMenuWidget::OnSheetClicked()
{
	if (UNoteManagerSubsystem* NM = GetNoteManager()) NM->bShowSheet = !NM->bShowSheet;
}

void UMainMenuWidget::OnRevealClicked()
{
	if (UNoteManagerSubsystem* NM = GetNoteManager()) NM->bRevealNotes = !NM->bRevealNotes;
}

void UMainMenuWidget::OnStopPlaybackClicked()
{
	if (UNoteManagerSubsystem* NM = GetNoteManager())
	{
		NM->StopPlayback();
	}
}

// ---------------------------------------------------------------------------
// Score import (Windows file dialog)
// ---------------------------------------------------------------------------

void UMainMenuWidget::OnImportScoreClicked()
{
#if PLATFORM_WINDOWS
	OPENFILENAMEW Ofn;
	wchar_t FilePath[MAX_PATH] = { 0 };
	ZeroMemory(&Ofn, sizeof(Ofn));
	Ofn.lStructSize = sizeof(Ofn);
	Ofn.hwndOwner   = nullptr;
	Ofn.lpstrFilter = L"Sheet music (PDF, MIDI, MusicXML)\0*.pdf;*.mid;*.midi;*.xml;*.musicxml\0Sheet music PDF\0*.pdf\0All Files\0*.*\0";
	Ofn.lpstrFile   = FilePath;
	Ofn.nMaxFile    = MAX_PATH;
	Ofn.Flags       = OFN_PATHMUSTEXIST | OFN_FILEMUSTEXIST | OFN_NOCHANGEDIR;

	if (GetOpenFileNameW(&Ofn))
	{
		ImportScore(FString(FilePath));
	}
#else
	UE_LOG(LogTemp, Warning,
	       TEXT("[PianoViz] File dialog only implemented on Windows."));
#endif
}

void UMainMenuWidget::ImportScore(const FString& Path)
{
	const bool bPdf = FPaths::GetExtension(Path).Equals(TEXT("pdf"), ESearchCase::IgnoreCase);
	BtnImportScore->SetIsEnabled(false);
	BtnStartRecord->SetIsEnabled(false);
	ImportStatus->SetVisibility(ESlateVisibility::HitTestInvisible);
	ImportStatus->SetText(FText::FromString(bPdf
		? TEXT("Reading sheet music locally...")
		: TEXT("Reading score...")));
	Async(EAsyncExecution::Thread, [Weak = TWeakObjectPtr<UMainMenuWidget>(this), Path, bPdf]()
	{
		FParsedScore Parsed = USheetMusicParser::ParseFileWithProgress(Path, [Weak](int32 Done, int32 Total)
		{
			AsyncTask(ENamedThreads::GameThread, [Weak, Done, Total]()
			{
				if (UMainMenuWidget* Menu = Weak.Get()) Menu->ImportStatus->SetText(FText::FromString(
					FString::Printf(TEXT("Reading sheet music locally... %d of %d pages"), Done, Total)));
			});
		});
		AsyncTask(ENamedThreads::GameThread, [Weak, bPdf, Score = MoveTemp(Parsed)]()
		{
			UMainMenuWidget* Menu = Weak.Get();
			if (!Menu) return;
			Menu->BtnImportScore->SetIsEnabled(true);
			Menu->BtnStartRecord->SetIsEnabled(true);
			if (!Score.bSuccess)
			{
				Menu->ImportStatus->SetText(FText::FromString(Score.ErrorMessage));
				UE_LOG(LogTemp, Warning, TEXT("[PianoViz] Score parse error: %s"), *Score.ErrorMessage);
				return;
			}
			if (UNoteManagerSubsystem* NM = Menu->GetNoteManager())
			{
				if (NM->IsRecording()) NM->StopRecording();
				NM->LoadParsedScore(Score);
				// Show the first page and the first notes, ready to fall.
				NM->Seek(0.);
				UE_LOG(LogTemp, Display, TEXT("Score loaded: %d notes, %.1f BPM"), Score.Notes.Num(), Score.BPM);
#if !UE_BUILD_SHIPPING
				if (FParse::Param(FCommandLine::Get(), TEXT("RenderOffscreen")) &&
					FParse::Param(FCommandLine::Get(), TEXT("ProbePlayback"))) NM->StartPlayback();
#endif
				Menu->ImportStatus->SetText(FText::FromString(FString::Printf(
					TEXT("%d notes loaded. Press Play. %s"), Score.Notes.Num(),
					!Score.Warning.IsEmpty() ? *Score.Warning : bPdf ? TEXT("PDF recognition may contain errors.") : TEXT(""))));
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
