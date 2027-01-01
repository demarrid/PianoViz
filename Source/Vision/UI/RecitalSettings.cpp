#include "UI/RecitalSettings.h"
#include "Async/Async.h"
#include "HAL/PlatformProcess.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Notation/Harmony.h"
#include "Notation/ScoreText.h"

#include "Actors/PianoManager.h"
#include "Brushes/SlateRoundedBoxBrush.h"
#include "Engine/GameInstance.h"
#include "EngineUtils.h"
#include "Engine/Texture2D.h"
#include "ImageUtils.h"
#include "Widgets/Images/SImage.h"
#include "Subsystems/NoteManagerSubsystem.h"
#include "UI/MainMenuWidget.h"
#include "UI/RecitalStyle.h"
#include "UI/RecitalWidgets.h"
#include "Widgets/Input/SButton.h"
#include "Widgets/Input/SSlider.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/Layout/SScaleBox.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/Layout/SScrollBox.h"
#include "Widgets/SLeafWidget.h"
#include "Rendering/DrawElements.h"
#include "Widgets/Text/STextBlock.h"

namespace Recital
{
static TSharedRef<SWidget> Switch(FTest Read, FAction Click)
{
	static const FSlateRoundedBoxBrush Pill(FLinearColor::White, FVector4(13,3,13,3));
	static const FSlateRoundedBoxBrush Dot(FLinearColor::White, FVector4(10,2,10,2));
	const auto Slide = MakeShared<FGlide>(), Tint = MakeShared<FGlide>();
	const auto Left = [Read, Slide]() { return FMath::Max(.001f, Slide->To(Read() ? 1.f : 0.f, 18.f)); };
	return SNew(SLiveButton).ButtonStyle(FCoreStyle::Get(), "NoBorder").IsFocusable(false)
		.ContentPadding(1.f).OnClicked_Lambda([Click](){ Click(); return FReply::Handled(); })
		[
			SNew(SBox).WidthOverride(52).HeightOverride(26)
			[
				SNew(SBorder).BorderImage(&Pill).Padding(3.f)
				.BorderBackgroundColor_Lambda([Read,Tint](){ return FMath::Lerp(Line, Brass, Tint->To(Read() ? 1.f : 0.f)); })
				[
					SNew(SHorizontalBox)
					+SHorizontalBox::Slot().FillWidth(TAttribute<float>::CreateLambda(Left))[SNew(SBox)]
					+SHorizontalBox::Slot().AutoWidth()[SNew(SBox).WidthOverride(20)[SNew(SBorder).BorderImage(&Dot).BorderBackgroundColor(Ink)]]
					+SHorizontalBox::Slot().FillWidth(TAttribute<float>::CreateLambda([Slide]() { return FMath::Max(.001f, 1.f - Slide->Value); }))[SNew(SBox)]
				]
			]
		];
}

static TSharedRef<SWidget> Slider(float& Value, float Low, float High, float Step, float Display, FString Unit, FAction Changed)
{
	static const FSliderStyle Style = []()
	{
		FSliderStyle S;
		S.SetBarThickness(4.f);
		S.SetNormalBarImage(FSlateRoundedBoxBrush(Line, 2.f));
		S.SetHoveredBarImage(FSlateRoundedBoxBrush(Mist, 2.f));
		S.SetNormalThumbImage(FSlateRoundedBoxBrush(Brass, 8.f, FVector2f(16)));
		S.SetHoveredThumbImage(FSlateRoundedBoxBrush(Ivory, 9.f, FVector2f(18)));
		return S;
	}();
	return SNew(SHorizontalBox)
		+SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center)
		[
			SNew(SBox).WidthOverride(210)
			[
				SNew(SSlider).Style(&Style).IsFocusable(false).MinValue(Low).MaxValue(High)
				.Value_Lambda([&Value](){ return Value; })
				.OnValueChanged_Lambda([&Value, Low, High, Step, Changed](float V)
				{
					Value = FMath::Clamp(FMath::GridSnap(V, Step), Low, High);
					if (Changed) Changed();
				})
			]
		]
		+SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center)
		[
			SNew(SBox).WidthOverride(90).HAlign(HAlign_Right)
			[
				SNew(STextBlock).Font(Recital::UI(12,true)).ColorAndOpacity(Brass)
				.Text_Lambda([&Value, Display, Unit](){ return FText::FromString(FString::FromInt(FMath::RoundToInt(Value*Display)) + Unit); })
			]
		];
}
}

TSharedRef<SWidget> URecitalSettings::RebuildWidget()
{
	return SAssignNew(Frame, SBox);
}

void URecitalSettings::ReleaseSlateResources(bool bReleaseChildren)
{
	Super::ReleaseSlateResources(bReleaseChildren);
	Frame.Reset();
}

void URecitalSettings::ExportSheetPDF(UNoteManagerSubsystem* NM, bool bAnnotated)
{
	if (bExporting) return;
	if (NM->GetBars().empty() || NM->GetSheet().empty())
	{
		PdfStatus = TEXT("Open a score first.");
		Refresh();
		return;
	}
	const FString Python = FPaths::ConvertRelativePathToFull(FPaths::ProjectSavedDir() / TEXT("Omr/env/Scripts/python.exe"));
	const FString Tool = FPaths::ConvertRelativePathToFull(FPaths::ProjectDir() / TEXT("Tools/PdfScores/Reader/score_pdf.py"));
	if (!FPaths::FileExists(Python) || !FPaths::FileExists(Tool))
	{
		PdfStatus = TEXT("PDF export requires the local Vision PDF reader setup.");
		Refresh();
		return;
	}
	const FString Folder = FPaths::ConvertRelativePathToFull(FPaths::ProjectSavedDir() / TEXT("SheetExports"));
	IFileManager::Get().MakeDirectory(*Folder, true);
	const FString Stem = Folder / (FDateTime::Now().ToString(TEXT("%Y-%m-%d_%H-%M-%S")) +
		(bAnnotated ? TEXT("_analysis_") : TEXT("_score_")) + FGuid::NewGuid().ToString().Left(6));
	const FString Args = FString::Printf(TEXT("\"%s\" \"%s.items\" \"%s.pdf\" --consume --paper %s%s"),
		*Tool, *Stem, *Stem, bLetter ? TEXT("letter") : TEXT("a4"), bPdfNumbers ? TEXT("") : TEXT(" --no-numbers"));
	// Snapshot on the game thread so switching pieces cannot change the export.
	const auto* Printed = NM->GetPrinted();
	Performer::FScore Snapshot;
	if (Printed) Snapshot = *Printed;
	else { Snapshot.Sheet = NM->GetSheet(); Snapshot.Bars = NM->GetBars(); }
	const int32 Detail = bAnnotated ? (NM->Look.Analysis > 0 ? NM->Look.Analysis : 3) : 0;
	bExporting = true;
	PdfStatus = TEXT("Writing PDF...");
	Refresh();
	Async(EAsyncExecution::ThreadPool, [Weak = TWeakObjectPtr<URecitalSettings>(this), Score = MoveTemp(Snapshot), Detail, Python, Stem, Args]()
	{
		auto Systems = Engraver::Layout(Score, 126.f);
		static const int Shows[] = {0, Harmony::Numerals, Harmony::Numerals | Harmony::Symbols, Harmony::Numerals | Harmony::Symbols | Harmony::Rhythm};
		if (Detail) Harmony::Annotate(Systems, Harmony::Analyse(Score.Sheet, Score.Bars), Shows[FMath::Clamp(Detail, 0, 3)]);
		const FString Items = UTF8_TO_TCHAR(ScoreText::Items(Systems).c_str());
		int32 Result = -1;
		FString Errors;
		if (!Items.IsEmpty() && FFileHelper::SaveStringToFile(Items, *(Stem + TEXT(".items")), FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM))
			FPlatformProcess::ExecProcess(*Python, *Args, &Result, nullptr, &Errors);
		const bool bOk = Result == 0 && FPaths::FileExists(Stem + TEXT(".pdf"));
		if (!bOk) UE_LOG(LogTemp, Warning, TEXT("PDF export failed (%d) %s"), Result, *Errors);
		AsyncTask(ENamedThreads::GameThread, [Weak, Stem, bOk]()
		{
			if (auto* Self = Weak.Get())
			{
				Self->bExporting = false;
				Self->PdfStatus = bOk ? TEXT("Saved to Saved/SheetExports/") + FPaths::GetCleanFilename(Stem) + TEXT(".pdf") :
					TEXT("Export failed. Check the Vision log and the local PDF reader setup.");
				Self->Refresh();
			}
		});
	});
}

void URecitalSettings::Refresh()
{
	using namespace Recital;
	auto* HUD = Menu.Get();
	auto* Game = HUD ? HUD->GetGameInstance() : nullptr;
	auto* NM = Game ? Game->GetSubsystem<UNoteManagerSubsystem>() : nullptr;
	if (!Frame || !NM) return;
	FPianoPreferences& Look = NM->Look;
	const auto Apply = [NM](){ NM->ApplyPreferences(); };
	NM->bTyping = Page == 4;
	const auto CloseSettings = [HUD](){ HUD->ToggleSettings(); };

	static const FSlateRoundedBoxBrush Base(Ink, 20.f, Line, 1.f);
	static const FSlateRoundedBoxBrush Left(Panel, FVector4(19,0,0,19));
	static const FSlateColorBrush Scrim(FLinearColor(.001f,.002f,.006f,.62f));
	const TCHAR* Pages[] = { TEXT("Piano roll"), TEXT("Sheet music"), TEXT("Playback"), TEXT("Cinematic"),
		TEXT("Presets"),TEXT("Keyboard"),TEXT("Light & effects"),TEXT("Sound & saving"),TEXT("Shortcuts") };
	const TCHAR* Icons[] = {TEXT("\uE9D2"),TEXT("\uE8A5"),TEXT("\uE768"),TEXT("\uE714"),
		TEXT("\uE790"),TEXT("\uE765"),TEXT("\uE706"),TEXT("\uE767"),TEXT("\uE7C9")};
	const TCHAR* Help[] = {
		TEXT("Shape the ribbons and choose how notes move across the stage."),
		TEXT("The strip above the keyboard and the cinematic score view each show the notes in their own way."),
		TEXT("Mark a passage with [ and ] or repeat the entire piece with R."),
		TEXT("Watch a rendered piano, or the score in front of a room, a video or a recording of your own."),
		TEXT("Choose a starting point or save your own. Use 1 to 6 while playing."),
		TEXT("Label the keys and ribbons independently. Fit follows the range of the current piece."),
		TEXT("Tune the light cast by the notes and the spark at each strike."),
		TEXT("Adjust how hard Felt plays each hand. Set either to zero to practise that part."),
		TEXT("Use these while playing. Press Escape to close a panel or leave cinema.")
	};

	auto Nav = SNew(SVerticalBox);
	Nav->AddSlot().AutoHeight().Padding(13,0,0,4)[TextLabel(TEXT("VISION"),10,Brass,true,180)];
	Nav->AddSlot().AutoHeight().Padding(12,0,0,24)[Label(TEXT("Settings"),31,Ivory)];
	for (int32 Index : {4,0,5,6,1,2,7,3,8})
	{
		const bool Here = Index==Page;
		auto Tab = Button(Pages[Index], [this,Index](){ Page=Index; PendingDelete=-1; bRestore=false; Refresh(); }, [this,Index](){return Page==Index;});
		Tab->SetContent(SNew(SHorizontalBox)
			+SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center)[SNew(SBox).WidthOverride(37)[Glyph(Icons[Index],15,Here ? Brass : Mist)]]
			+SHorizontalBox::Slot().FillWidth(1).VAlign(VAlign_Center)[TextLabel(Pages[Index],13,Here ? Brass : Ivory,Here)]);
		Tab->SetHAlign(HAlign_Fill);
		Tab->SetBorderBackgroundColor(Here ? Color(TEXT("493C31")) : Panel);
		Nav->AddSlot().AutoHeight().Padding(0,2)[SNew(SBox).HeightOverride(48)[Tab]];
	}
	Nav->AddSlot().FillHeight(1)[SNew(SBox)];
	Nav->AddSlot().AutoHeight().Padding(2,8,2,14)[SNew(SHorizontalBox)
		+SHorizontalBox::Slot().AutoWidth().Padding(7,0,10,0)[Glyph(TEXT("\uE73E"),12,Jade)]
		+SHorizontalBox::Slot().FillWidth(1)[SNew(STextBlock).Font(Recital::UI(11)).ColorAndOpacity(Jade)
			.Text_Lambda([NM](){return FText::FromString(NM->bSavePending ? 
				(NM->SaveStatus.Contains(TEXT("failed")) ? NM->SaveStatus : FString(TEXT("Saving..."))) : FString(TEXT("Autosave on")));})]];
	Nav->AddSlot().AutoHeight()[Button(bRestore ? TEXT("Confirm reset") : TEXT("Reset preset settings"), [this,NM,Apply]()
	{
		if (bRestore)
		{
			NM->Look = FPianoPreferences();
			Apply();
		}
		bRestore = !bRestore;
		Refresh();
	})];

	auto Content = SNew(SVerticalBox);
	Content->AddSlot().AutoHeight()[SNew(SHorizontalBox)
		+SHorizontalBox::Slot().FillWidth(1)[Label(Pages[Page],30,Ivory)]
		+SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center)[Button(TEXT("    Done    "),CloseSettings,{},true)]];
	Content->AddSlot().AutoHeight().Padding(0,7,0,19)[TextLabel(Help[Page],12,Mist)];
	Content->AddSlot().AutoHeight()[Rule()];
	auto Body = SNew(SVerticalBox);
	Content->AddSlot().FillHeight(1).Padding(0,12,0,0)[SNew(SScrollBox)
		+SScrollBox::Slot().Padding(0,0,12,3)[Body]];
	// Rows of a page that was just opened come in one after another.
	const bool bArrive = ShownPage != Page;
	ShownPage = Page;
	auto Order = MakeShared<int32>(0);
	const auto Enter = [bArrive, Order](TSharedRef<SWidget> Widget) -> TSharedRef<SWidget>
	{
		if (!bArrive || *Order > 14) return Widget;
		return SNew(SArrive).Delay(.018f * (*Order)++)[Widget];
	};
	auto Row = [Body, Enter](const TCHAR* Caption,TSharedRef<SWidget> Control)
	{
		Body->AddSlot().AutoHeight()[Enter(SNew(SBox).HeightOverride(58)
			[SNew(SHorizontalBox)
				+SHorizontalBox::Slot().FillWidth(1).VAlign(VAlign_Center)[TextLabel(Caption)]
				+SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center)[Control]])];
		Body->AddSlot().AutoHeight()[Rule()];
	};
	auto Hint = [Body, Enter](const TCHAR* Info)
	{
		Body->AddSlot().AutoHeight().Padding(0,13)[Enter(SNew(STextBlock).Font(Recital::UI(11)).ColorAndOpacity(Mist).AutoWrapText(true).Text(FText::FromString(Info)))];
	};
	auto Toggle = [Row, Apply](const TCHAR* Caption, bool& Value)
	{
		Row(Caption, Switch([&Value](){return Value;}, [&Value,Apply](){ Value = !Value; Apply(); }));
	};
	const auto Choices = [](std::initializer_list<const TCHAR*> Names, TFunction<int32()> Get, TFunction<void(int32)> Set)
	{
		auto List = SNew(SHorizontalBox);
		int32 I = 0;
		for (const auto* Name : Names)
		{
			List->AddSlot().AutoWidth().Padding(4,0,0,0)[Button(Name, [Set,I](){Set(I);}, [Get,I](){return Get()==I;})];
			++I;
		}
		return List;
	};

	// What the score view draws. It is the same for the page about notation and the one about cinema.
	const auto Score = [&]()
	{
		const auto Heading = [&](const TCHAR* Name) { Body->AddSlot().AutoHeight().Padding(0,20,0,4)[Enter(Label(Name,20,Brass))]; };
		Heading(TEXT("Cinematic score view"));
		Row(TEXT("Notes     M"), Choices({TEXT("Appear when played"), TEXT("Faded, then lit"), TEXT("Always shown")},
			[&Look](){return Look.ScoreNotes;}, [&Look,Apply](int32 I){Look.ScoreNotes = I; Apply();}));
		Row(TEXT("Moving position line     N"), Switch([&Look](){return Look.bScoreLine;}, [&Look,Apply](){Look.bScoreLine = !Look.bScoreLine; Apply();}));
		Toggle(TEXT("Two systems per page"), Look.bTwoSystems);
		Toggle(TEXT("Show piece title"), Look.bTitle);
		Heading(TEXT("Light on the page"));
		Row(TEXT("Attack glow"), Slider(Look.NoteGlow,0,2,.05f,100,TEXT("%"),Apply));
		Row(TEXT("Faded note strength"), Slider(Look.FadedInk,.08f,.7f,.02f,100,TEXT("%"),Apply));
		Toggle(TEXT("Full glow on marked attacks"), Look.bFullGlow);
		Row(TEXT("Full glow strength"), Slider(Look.FullGlow,.2f,2,.05f,100,TEXT("%"),Apply));
		Hint(TEXT("Faded notes stay lit once played, until a repeat plays them again. Full glow lights the whole page on staccato, sforzando, tremolo and accents, in rising order. It grows with velocity and the number of notes struck."));
	};

	if (Page == 0)
	{
		auto Swatches = SNew(SHorizontalBox);
		static const FSlateRoundedBoxBrush Sample(FLinearColor::White, 3.f);
		const TCHAR* Names[] = {TEXT("Classic"), TEXT("Dusk"), TEXT("Gold"), TEXT("Pitch")};
		const TCHAR* Colors[] = {TEXT("53A7FF"),TEXT("61FC98"),TEXT("65CCED"),TEXT("FFB966"),
			TEXT("FFE1A7"),TEXT("E8B473"),TEXT("F18BBC"),TEXT("977DF8")};
		for (int32 I = 0; I < 4; ++I)
		{
			auto Chip = Button(Names[I], [&Look,Apply,I](){ Look.Palette = I; Apply(); }, [&Look,I](){ return Look.Palette == I; });
			auto Samples = SNew(SHorizontalBox);
			for (int32 K = 0; K < 2; ++K)
				Samples->AddSlot().AutoWidth().VAlign(VAlign_Center).Padding(0,0,2,0)
					[SNew(SBox).WidthOverride(6).HeightOverride(K ? 18 : 12)
					[SNew(SBorder).BorderImage(&Sample).BorderBackgroundColor(Color(Colors[2*I+K]))]];
			Samples->AddSlot().AutoWidth().Padding(6,0,0,0)[TextLabel(Names[I], 12, Ivory)];
			Chip->SetContent(Samples);
			Swatches->AddSlot().AutoWidth().Padding(5,0,0,0)[Chip];
		}
		for (int32 I : {4,5})
			Swatches->AddSlot().AutoWidth().Padding(5,0,0,0)[Button(I==4 ? TEXT("Hands") : TEXT("Gradient"),
				[&Look,Apply,I](){ Look.Palette=I; Apply(); },[&Look,I](){return Look.Palette==I;})];
		Row(TEXT("Palette"), Swatches);
		auto Hue = [&](const TCHAR* Name,float& Value)
		{
			static const FSlateRoundedBoxBrush Patch(FLinearColor::White,10.f);
			Row(Name,SNew(SHorizontalBox)
				+SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center).Padding(0,0,14,0)
				[SNew(SBox).WidthOverride(20).HeightOverride(20)[SNew(SBorder).BorderImage(&Patch)
					.BorderBackgroundColor_Lambda([&Value](){return FLinearColor(FMath::Fmod(Value,360.f),.9f,1.f).HSVToLinearRGB();})]]
				+SHorizontalBox::Slot().AutoWidth()[Slider(Value,0,360,1,1,TEXT("\u00B0"),[&Look,Apply](){if (Look.Palette<4) Look.Palette=4; Apply();})]);
		};
		Hue(TEXT("Left hand  /  low hue"),Look.LeftHue);
		Hue(TEXT("Right hand  /  high hue"),Look.RightHue);
		Toggle(TEXT("Show ribbons"),Look.bRoll);
		Row(TEXT("Playback motion"), Choices({TEXT("Falling"), TEXT("Rise on strike")},
			[&Look](){return int32(Look.bRise);}, [&Look,Apply](int32 I){Look.bRise = I == 1; Apply();}));
		Row(TEXT("Roll speed"), Slider(Look.Speed,100,500,10,1,TEXT(" cm/s"),Apply));
		Row(TEXT("Ribbon width"), Slider(Look.Width,.35f,1,.05f,100,TEXT("%"),Apply));
		Toggle(TEXT("Beat grid"), Look.bGrid);
		Toggle(TEXT("Bar numbers"), Look.bNumbers);
		Hint(TEXT("Drag a hue to use your own colours. Gradient blends them across the keyboard."));
	}
	else if (Page == 1)
	{
		Toggle(TEXT("Show score     N"), Look.bSheet);
		Row(TEXT("Notation     M"), Choices({TEXT("Follow line"), TEXT("Reveal on strike"), TEXT("Faded, then lit")},
			[&Look](){return !Look.bReveal ? 0 : Look.bFaded ? 2 : 1;}, [&Look,Apply](int32 I){Look.bReveal = I > 0; Look.bFaded = I == 2; Apply();}));
		Row(TEXT("Paper"), Choices({TEXT("Parchment"), TEXT("Midnight")},
			[&Look](){return int32(Look.bDarkSheet);}, [&Look,Apply](int32 I){Look.bDarkSheet = I == 1; Apply();}));
		Row(TEXT("Staff size"), Slider(Look.SheetScale,.65f,1.35f,.05f,100,TEXT("%"),Apply));
		Toggle(TEXT("Highlight sounding notes"), Look.bHighlight);
		Row(TEXT("Music theory     H"), Choices({TEXT("Off"), TEXT("Numerals"), TEXT("With chords"), TEXT("With rhythm")},
			[&Look](){return Look.Analysis;}, [&Look,Apply](int32 I){Look.Analysis = I; Apply();}));
		Row(TEXT("PDF paper"), Choices({TEXT("A4"), TEXT("Letter")}, [this](){ return int32(bLetter); }, [this](int32 I){ bLetter = I == 1; }));
		Row(TEXT("PDF measure numbers"), Choices({TEXT("Off"), TEXT("On")}, [this](){ return int32(bPdfNumbers); }, [this](int32 I){ bPdfNumbers = I == 1; }));
		Row(TEXT("Export PDF"), SNew(SHorizontalBox)
			+SHorizontalBox::Slot().AutoWidth()[Button(TEXT("Score only"), [this,NM](){ ExportSheetPDF(NM, false); })]
			+SHorizontalBox::Slot().AutoWidth().Padding(8,0)[Button(TEXT("Annotated"), [this,NM](){ ExportSheetPDF(NM, true); })]
			+SHorizontalBox::Slot().AutoWidth()[Button(TEXT("Folder"), [](){
				const FString Folder = FPaths::ConvertRelativePathToFull(FPaths::ProjectSavedDir() / TEXT("SheetExports"));
				IFileManager::Get().MakeDirectory(*Folder, true);
				FPlatformProcess::ExploreFolder(*Folder);
			})]);
		Hint(PdfStatus.IsEmpty() ? TEXT("Annotated uses the selected theory level, or all annotations when theory is off.") : *PdfStatus);
		Score();
	}
	else if (Page == 2)
	{
		Row(TEXT("Wait for notes     P"),Choices({TEXT("Off"), TEXT("Both hands"),TEXT("Left"),TEXT("Right")},
			[&Look](){return Look.Practice;},[&Look,Apply](int32 I){Look.Practice=I; Apply();}));
		Hint(TEXT("In guided practice, only your keys sound. Play all the indicated notes to continue."));
		Toggle(TEXT("Count-in before falling notes"), Look.bLead);
		Row(TEXT("ML interpretation     I"), Button(TEXT("Open"), [HUD](){ HUD->ShowInterpretation(true); }));
		Row(TEXT("Tempo"), SNew(SHorizontalBox)
			+SHorizontalBox::Slot().AutoWidth()[Button(TEXT("  -  "), [NM](){NM->StepTempo(-1);})]
			+SHorizontalBox::Slot().AutoWidth().Padding(10,0).VAlign(VAlign_Center)
			[SNew(STextBlock).Font(Recital::UI(12,true)).ColorAndOpacity(Brass).Text_Lambda([NM](){return FText::FromString(FString::Printf(TEXT("%.0f BPM"), NM->GetCurrentTempo()));})]
			+SHorizontalBox::Slot().AutoWidth()[Button(TEXT("  +  "), [NM](){NM->StepTempo(1);})]
			+SHorizontalBox::Slot().AutoWidth().Padding(8,0,0,0)[Button(TEXT("Reset"),[NM](){NM->ResetTempo();})]);
		Row(TEXT("Count-in length"),Slider(Look.LeadSeconds,.5f,5,.1f,1000,TEXT(" ms"),Apply));
		Row(TEXT("Repeat     R"),Switch([NM](){return NM->bLoop;},[NM](){NM->ToggleLoop();}));
		Row(TEXT("Loop points"),SNew(SHorizontalBox)
			+SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center).Padding(0,0,18,0)
			[SNew(STextBlock).Font(Recital::UI(12,true)).ColorAndOpacity(Brass).Text_Lambda([NM]()
			{
				return FText::FromString(NM->HasPerformance() ? FString::Printf(TEXT("%.1fs    \u2013    %.1fs"),NM->LoopStart(),NM->LoopEnd()) : FString(TEXT("Load a piece first")));
			})]
			+SHorizontalBox::Slot().AutoWidth()[Button(TEXT("Set A"),[NM](){NM->SetLoopPoint(false);})]
			+SHorizontalBox::Slot().AutoWidth().Padding(6,0)[Button(TEXT("Set B"),[NM](){NM->SetLoopPoint(true);})]
			+SHorizontalBox::Slot().AutoWidth()[Button(TEXT("Clear"),[NM](){NM->ClearLoop();})]);
		Toggle(TEXT("Visual metronome"),Look.bPulse);
		Hint(TEXT("Straight keeps the original timing and touch. ML plays the way you choose under Interpretation."));
	}
	else if (Page==6)
	{
		Row(TEXT("Ribbon brightness"),Slider(Look.Glow,.2f,2,.05f,100,TEXT("%"),Apply));
		Row(TEXT("Bloom"),Slider(Look.Bloom,0,1.5f,.01f,100,TEXT("%"),Apply));
		Toggle(TEXT("Strike sparks"), Look.bSparks);
		Row(TEXT("Spark brightness"),Slider(Look.SparkLevel,.1f,2,.05f,100,TEXT("%"),Apply));
		Row(TEXT("Spark fade"),Slider(Look.SparkTail,.1f,2,.05f,1000,TEXT(" ms"),Apply));
		Toggle(TEXT("Reflected light"), Look.bBounce);
		Row(TEXT("Animated controls"), Switch([NM](){return NM->Studio.bMotion;},[NM](){NM->Studio.bMotion=!NM->Studio.bMotion; NM->QueueSave();}));
		for (TActorIterator<APianoManager> It(GetWorld()); It; ++It)
		{
			TWeakObjectPtr<APianoManager> Stage(*It);
			Row(TEXT("Lighting     F6"), Choices({TEXT("Lumen"), TEXT("ReSTIR"), TEXT("SSGI"), TEXT("SSAO")},
				[Stage](){return Stage.IsValid() ? Stage->LightingMode() : -1;},
				[Stage](int32 I){if (Stage.IsValid()) Stage->ChangeLighting(I);}));
			Row(TEXT("Perspective sky     F7"), Switch([Stage](){return Stage.IsValid() && Stage->IsSkyView();},
				[Stage](){if (Stage.IsValid()) Stage->ToggleSky();}));
			break;
		}
	}
	else if (Page==3)
	{
		Row(TEXT("Cinematic mode     F9"), Switch([NM](){return NM->bCinema;},[HUD](){HUD->ToggleCinema();}));
		auto Select = [NM,HUD](int32 I)
		{
			NM->Look.Scene = I;
			NM->QueueSave();
			if (!NM->bCinema && !NM->IsRecording()) HUD->ToggleCinema();
		};
		const TCHAR* Names[] = {TEXT("Stage Grand"), TEXT("Home Grand"), TEXT("Home Upright"), TEXT("Grand Library")};
		if (Previews.IsEmpty())
		{
			Previews.SetNum(4);
			for (int32 I=0; I<4; ++I)
			{
				const FString File = FString(Names[I]).Replace(TEXT(" "),TEXT("")) + TEXT(".png");
				auto* Photo = FImageUtils::ImportFileAsTexture2D(FPaths::ProjectContentDir()/TEXT("RecitalScenes")/File);
				Previews[I].SetResourceObject(Photo);
				Previews[I].DrawAs = ESlateBrushDrawType::Image;
			}
		}
		auto Rooms = SNew(SHorizontalBox);
		for (int32 I=0; I<4; ++I)
		{
			auto Active = [NM,I](){ return NM->Look.Scene==I+1; };
			auto Card = Button(Names[I],[Select,I](){Select(I+1);},Active);
			Card->SetContentPadding(FMargin(5,5,5,9));
			Card->SetHAlign(HAlign_Fill);
			Card->SetContent(SNew(SVerticalBox)
				+SVerticalBox::Slot().AutoHeight()[SNew(SBox).HeightOverride(96)[SNew(SImage).Image(&Previews[I])]]
				+SVerticalBox::Slot().AutoHeight().Padding(0,8,0,0).HAlign(HAlign_Center)
				[SNew(STextBlock).Font(Recital::UI(12,true)).Text(FText::FromString(Names[I]))
					.ColorAndOpacity_Lambda([Active]()->FSlateColor{return Active() ? Brass : Ivory;})]);
			Rooms->AddSlot().FillWidth(1).Padding(I ? 8.f : 0.f,0,0,0)[Card];
		}
		Body->AddSlot().AutoHeight().Padding(0,14,0,6)[Rooms];
		Row(TEXT("Scene camera"), Choices({TEXT("Fixed"), TEXT("Slow pan and zoom")},
			[NM](){return int32(NM->Look.bSceneMotion);},
			[NM](int32 I){NM->Look.bSceneMotion = I!=0; NM->QueueSave();}));
		Row(TEXT("Sheet music with a background"), Button(TEXT("Score view"), [Select](){Select(0);},
			[NM](){return NM->Look.Scene==0;}));
		Row(TEXT("Behind the score"), Choices({TEXT("Dark stage / video"), TEXT("Stage"), TEXT("Home"), TEXT("Upright"), TEXT("Library")},
			[NM](){return NM->Look.Room;}, [NM,Select](int32 I){NM->Look.Room = I; Select(0);}));
		auto Pick = Button(TEXT("Video or audio"), [HUD](){HUD->ChooseMedia(false);});
		Pick->SetEnabled(TAttribute<bool>::CreateLambda([NM](){return !NM->IsRecording() && !NM->bMatching;}));
		auto Match = Button(TEXT("Match performance"), [HUD](){HUD->ChooseMedia(true);});
		Match->SetEnabled(TAttribute<bool>::CreateLambda([NM](){return NM->HasPerformance() && !NM->bMatching && !NM->IsRecording();}));
		auto Clear = Button(TEXT("Clear"), [HUD](){HUD->RemoveMedia();});
		Clear->SetToolTipText(FText::FromString(TEXT("Remove video and audio, restore the original timing and unlock Straight / ML.")));
		Clear->SetEnabled(TAttribute<bool>::CreateLambda([HUD,NM](){return !NM->IsRecording() && (HUD->HasMedia() || NM->IsMatched() || NM->bMatching);}));
		Row(TEXT("Local media"), SNew(SHorizontalBox)
			+SHorizontalBox::Slot().AutoWidth()[Pick]
			+SHorizontalBox::Slot().AutoWidth().Padding(5,0)[Match]
			+SHorizontalBox::Slot().AutoWidth()[Clear]);
		Body->AddSlot().AutoHeight()[SNew(SBox).HeightOverride(52).VAlign(VAlign_Center)
			[SNew(STextBlock).Font(Font(12,true)).AutoWrapText(true).ColorAndOpacity(Jade).Text_Lambda([HUD,NM]()
			{
				if (!HUD->MediaStatus.IsEmpty()) return FText::FromString(HUD->MediaStatus);
				if (NM->Look.Scene) return FText::FromString(TEXT("Play live or press Space for playback. Score view restores notation and its background."));
				return FText::FromString(NM->HasPerformance() ? TEXT("A file is heard instead of the piano. Use Match performance for a recording of this piece, so that the notes follow it.") :
					TEXT("A file is heard instead of the piano. Import a score first to match a performance."));
			})]];
		Row(TEXT("Sound with a file"), Choices({TEXT("File only"), TEXT("File and piano"), TEXT("Piano only")},
			[HUD](){return HUD->MediaMix;}, [HUD](int32 I){HUD->MediaMix = I;}));
		Row(TEXT("Background brightness"), Slider(Look.VideoLight,.05f,.9f,.05f,100,TEXT("%"),Apply));
		Row(TEXT("Media offset"), Slider(HUD->VideoOffset,-2,2,.01f,1000,TEXT(" ms"),{}));
		Row(TEXT("Hide controls after"),Slider(Look.HideDelay,1,10,.5f,1000,TEXT(" ms"),Apply));
		Score();
	}
	else if (Page==4)
	{
		Body->AddSlot().AutoHeight().Padding(0,5)[PresetBrowser(NM)];
	}
	else if (Page==5)
	{
		auto Labels = [&](const TCHAR* Name,int32& Mode)
		{
			Row(Name,Choices({TEXT("Off"),TEXT("C only"),TEXT("ABC"),TEXT("C4"),TEXT("Do re mi"),TEXT("Typing")},
				[&Mode](){return Mode;},[&Mode,Apply](int32 I){Mode=I; Apply();}));
		};
		Labels(TEXT("Key labels"),Look.KeyLabels);
		Labels(TEXT("Ribbon labels"),Look.RollLabels);
		Row(TEXT("Keyboard framing"),Choices({TEXT("88 keys"),TEXT("Fit piece"),TEXT("Centre")},
			[&Look](){return Look.Zoom;},[&Look,Apply](int32 I){Look.Zoom=I; Apply();}));
		Row(TEXT("Hand split   /   MIDI note"),Slider(Look.Split,21,108,1,1,TEXT(""),Apply));
		Toggle(TEXT("Sustain indicator"),Look.bPedal);
		Toggle(TEXT("Play with computer keys"),Look.bKeys);
		Row(TEXT("Typing octave     Z  /  X"),Slider(Look.Octave,1,6,1,1,TEXT(""),Apply));
		Row(TEXT("Typing velocity"),Slider(Look.TypingTouch,1,127,1,1,TEXT(""),Apply));
		Hint(TEXT("Hand split applies when the file has no hand assignments. Sky view always uses the full keyboard."));
	}
	else if (Page==7)
	{
		Row(TEXT("Left hand velocity"),Slider(Look.LeftTouch,0,1.5f,.05f,100,TEXT("%"),Apply));
		Row(TEXT("Right hand velocity"),Slider(Look.RightTouch,0,1.5f,.05f,100,TEXT("%"),Apply));
		Row(TEXT("Live monitor velocity"),Slider(Look.LiveTouch,0,1.5f,.05f,100,TEXT("%"),Apply));
		Row(TEXT("Practise with"),Choices({TEXT("Both"),TEXT("Left only"),TEXT("Right only"),TEXT("Silent")},
			[&Look](){return (Look.LeftTouch==0 ? 2 : 0) + (Look.RightTouch==0 ? 1 : 0);},
			[&Look,Apply](int32 I){Look.LeftTouch=I&2 ? 0.f : 1.f; Look.RightTouch=I&1 ? 0.f : 1.f; Apply();}));
		Row(TEXT("Autosave recorded takes"),Switch([NM](){return NM->Studio.bSaveTakes;},[NM](){NM->Studio.bSaveTakes=!NM->Studio.bSaveTakes; NM->QueueSave();}));
		auto Browse = Button(TEXT("Open a take"),[HUD](){ HUD->ToggleSettings(); HUD->ChooseScore(false,true); });
		Browse->SetEnabled(TAttribute<bool>::CreateLambda([HUD,NM](){ return !HUD->IsImporting() && !NM->IsRecording(); }));
		Row(TEXT("Performance     Ctrl + S"),SNew(SHorizontalBox)
			+SHorizontalBox::Slot().AutoWidth().Padding(0,0,7,0)[Browse]
			+SHorizontalBox::Slot().AutoWidth()[Button(TEXT("Save MIDI"),[NM](){NM->SaveMidi();})]);
		Body->AddSlot().AutoHeight().Padding(0,13)[SNew(STextBlock).Font(Recital::UI(12)).ColorAndOpacity(Jade)
			.Text_Lambda([NM](){return FText::FromString(NM->MidiStatus.IsEmpty() ? FString(TEXT("Takes update every five seconds and when recording ends.")) : NM->MidiStatus);})];
		Hint(TEXT("Saved in Vision / Takes under the project Saved folder. Reopen MIDI files with F2."));
		Hint(TEXT("Velocity controls affect the monitor. Recordings keep the original touch."));
	}
	else
	{
		auto Group = [&](const TCHAR* Title,std::initializer_list<TPair<const TCHAR*,const TCHAR*>> Items)
		{
			Body->AddSlot().AutoHeight().Padding(0,12,0,12)[Label(Title,20,Brass)];
			TSharedPtr<SHorizontalBox> Pair;
			int I=0;
			for (auto Item : Items)
			{
				if (I++%2==0)
				{
					Pair=SNew(SHorizontalBox);
					Body->AddSlot().AutoHeight().Padding(0,0,0,9)[Pair.ToSharedRef()];
				}
				Pair->AddSlot().FillWidth(1)[SNew(SHorizontalBox)
					+SHorizontalBox::Slot().AutoWidth()[SNew(SBox).WidthOverride(121)[TextLabel(Item.Key,12,Jade,true)]]
					+SHorizontalBox::Slot().FillWidth(1)[TextLabel(Item.Value,12)]];
			}
			Body->AddSlot().AutoHeight().Padding(0,5)[Rule()];
		};
		Group(TEXT("Playback"),{{TEXT("Space"),TEXT("Play / pause")},{TEXT("Home"),TEXT("Beginning")},
			{TEXT("Left / Right"),TEXT("Seek 5 seconds")},{TEXT("Up / Down"),TEXT("Change tempo")},
			{TEXT("[   /   ]"),TEXT("Mark loop A / B")},{TEXT("R   /   \\"),TEXT("Repeat / clear loop")},
			{TEXT("B"),TEXT("Straight / ML")},{TEXT("Backspace"),TEXT("Return to live")}});
		Group(TEXT("Library & studio"),{{TEXT("F1"),TEXT("Shortcuts")},{TEXT("F2   /   Ctrl + O"),TEXT("Open file")},
			{TEXT("F3"),TEXT("Sheets")},{TEXT("F4"),TEXT("Record / finish")},
			{TEXT("Ctrl + S"),TEXT("Save MIDI & settings")},{TEXT("F5   /   1 to 6"),TEXT("Presets / apply")},
			{TEXT("F6   /   F7"),TEXT("Lighting / sky")},{TEXT("F8   /   F9"),TEXT("Settings / cinema")},
			{TEXT("P"),TEXT("Wait for notes")},{TEXT("Esc"),TEXT("Close panel / cinema")},
			{TEXT("I   /   C"),TEXT("Interpretation / compare")},{TEXT("PgUp   /   PgDn"),TEXT("Previous / next piece")},
			{TEXT("V   /   Q"),TEXT("Sound / compare with Neutral")},
			{TEXT("N   /   M"),TEXT("Sheet or line / note display")},{TEXT("Z   /   X"),TEXT("Octave down / up")}});
		Group(TEXT("Computer piano"),{{TEXT("A S D F G H J K L"),TEXT("White keys")},{TEXT("W E T Y U O"),TEXT("Black keys")}});
	}

	Frame->SetContent(SNew(SBorder).BorderImage(&Scrim).Padding(28.f)
		[ SNew(SScaleBox).Stretch(EStretch::ScaleToFit).StretchDirection(EStretchDirection::DownOnly)
			[ SNew(SBox).WidthOverride(1120).HeightOverride(752)
				[ SNew(SBorder).BorderImage(&Base).Padding(1)
					[ SNew(SHorizontalBox)
						+SHorizontalBox::Slot().AutoWidth()[SNew(SBox).WidthOverride(265)[SNew(SBorder).BorderImage(&Left).Padding(24,32)[Nav]]]
						+SHorizontalBox::Slot().FillWidth(1).Padding(36,32)[Content] ] ] ] ]);
}
