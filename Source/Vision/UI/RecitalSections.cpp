#include "UI/RecitalSections.h"
#include "UI/RecitalTooltips.h"

#include "Engine/GameInstance.h"
#include "Engine/Texture2D.h"
#include "Framework/Application/SlateApplication.h"
#include "ImageUtils.h"
#include "Misc/Paths.h"
#include "Rendering/DrawElements.h"
#include "Subsystems/NoteManagerSubsystem.h"
#include "UI/MainMenuWidget.h"
#include "UI/RecitalWidgets.h"
#include "Widgets/Images/SImage.h"
#include "Widgets/Input/SEditableTextBox.h"
#include "Widgets/Layout/SScaleBox.h"
#include "Widgets/Layout/SScrollBox.h"
#include "Widgets/Layout/SUniformGridPanel.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/SLeafWidget.h"

namespace Recital
{
/** The first or last page of a section. Drag to move the line where the music is cut. */
class SCutPage : public SLeafWidget
{
public:
	SLATE_BEGIN_ARGS(SCutPage) {}
		SLATE_ARGUMENT(bool, Start)
		SLATE_ARGUMENT(TFunction<const FSlateBrush*()>, Picture)
		SLATE_ARGUMENT(TFunction<float()>, Cut)
		SLATE_ARGUMENT(TFunction<void(float)>, Moved)
	SLATE_END_ARGS()

	void Construct(const FArguments& Args)
	{
		bStart = Args._Start;
		Picture = Args._Picture;
		Cut = Args._Cut;
		Moved = Args._Moved;
		SetCursor(EMouseCursor::ResizeUpDown);
	}
	virtual FVector2D ComputeDesiredSize(float) const override { return FVector2D(236, 334); }

	virtual int32 OnPaint(const FPaintArgs&, const FGeometry& Geo, const FSlateRect&, FSlateWindowElementList& Out,
		int32 Layer, const FWidgetStyle&, bool) const override
	{
		const FSlateRect Page = PageRect(Geo);
		const auto Box = [&](float Top, float Bottom, const FSlateBrush* Brush, FLinearColor Tint, int32 Above)
		{
			const FVector2f Size(Page.GetSize2f().X, FMath::Max(0.f, Bottom - Top));
			FSlateDrawElement::MakeBox(Out, Layer + Above, Geo.ToPaintGeometry(Size, FSlateLayoutTransform(FVector2f(Page.Left, Top))),
				Brush, ESlateDrawEffect::None, Tint);
		};
		const FSlateBrush* White = FCoreStyle::Get().GetBrush("WhiteBrush");
		if (const FSlateBrush* Image = Picture()) Box(Page.Top, Page.Bottom, Image, FLinearColor::White, 0);
		else Box(Page.Top, Page.Bottom, White, Panel, 0);
		const float Y = FMath::Lerp(Page.Top, Page.Bottom, Cut());
		FLinearColor Shade = Ink;
		Shade.A = .72f;
		if (bStart) Box(Page.Top, Y, White, Shade, 1);
		else Box(Y, Page.Bottom, White, Shade, 1);
		Box(FMath::Clamp(Y - 1.5f, Page.Top, Page.Bottom - 3.f), FMath::Clamp(Y + 1.5f, Page.Top + 3.f, Page.Bottom), White, Color(TEXT("C9791F")), 2);
		return Layer + 2;
	}
	virtual FReply OnMouseButtonDown(const FGeometry& Geo, const FPointerEvent& Event) override
	{
		if (Event.GetEffectingButton() != EKeys::LeftMouseButton) return FReply::Unhandled();
		Move(Geo, Event);
		return FReply::Handled().CaptureMouse(SharedThis(this));
	}
	virtual FReply OnMouseMove(const FGeometry& Geo, const FPointerEvent& Event) override
	{
		if (!HasMouseCapture()) return FReply::Unhandled();
		Move(Geo, Event);
		return FReply::Handled();
	}
	virtual FReply OnMouseButtonUp(const FGeometry&, const FPointerEvent&) override
	{
		return HasMouseCapture() ? FReply::Handled().ReleaseMouseCapture() : FReply::Unhandled();
	}

private:
	FSlateRect PageRect(const FGeometry& Geo) const
	{
		const FVector2f Size = Geo.GetLocalSize();
		const FSlateBrush* Image = Picture();
		const FVector2f Shape = Image ? FVector2f(Image->ImageSize) : FVector2f(210, 297);
		const FVector2f Fit = Shape * FMath::Min(Size.X / Shape.X, Size.Y / Shape.Y);
		const FVector2f At = (Size - Fit) * .5f;
		return FSlateRect(At.X, At.Y, At.X + Fit.X, At.Y + Fit.Y);
	}
	void Move(const FGeometry& Geo, const FPointerEvent& Event)
	{
		const FSlateRect Page = PageRect(Geo);
		const float Y = Geo.AbsoluteToLocal(Event.GetScreenSpacePosition()).Y;
		Moved(FMath::Clamp((Y - Page.Top) / FMath::Max(1.f, Page.Bottom - Page.Top), 0.f, 1.f));
	}

	bool bStart = true;
	TFunction<const FSlateBrush*()> Picture;
	TFunction<float()> Cut;
	TFunction<void(float)> Moved;
};

static const FEditableTextBoxStyle& TextBoxStyle()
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
}

TSharedRef<SWidget> URecitalSections::RebuildWidget()
{
	return SAssignNew(Frame, SBox);
}

void URecitalSections::ReleaseSlateResources(bool bReleaseChildren)
{
	Super::ReleaseSlateResources(bReleaseChildren);
	ClosePdf();
	Scroll.Reset();
	Frame.Reset();
}

void URecitalSections::ClosePdf()
{
	if (Preview) Preview->Close();
	Preview.Reset();
	PreviewPath.Reset();
	Pages = 0;
	Small.Reset();
	Large.Reset();
	Textures.Reset();
}

void URecitalSections::Edit(const FScoreSection& Section)
{
	Sheets = FScoreSection::LoadAll();
	Draft = Section;
	bPicking = false;
	bReveal = Draft.FirstPage > 0;
	Doomed = INDEX_NONE;
	Problem.Reset();
	Editing = Draft.Title.IsEmpty() ? INDEX_NONE : Sheets.IndexOfByPredicate([this](const FScoreSection& Sheet)
	{
		return Sheet.Source == Draft.Source && Sheet.Title == Draft.Title;
	});
	if (Draft.IsPdf())
	{
		if (PreviewPath != Draft.Source) OpenPdf(false);
		else if (Pages > 0) EnlargeEnds();
		if (Preview) Preview->DrawAll();
	}
	Refresh();
}

void URecitalSections::Offer(const FString& Path)
{
	Sheets = FScoreSection::LoadAll();
	Draft = FScoreSection();
	Draft.Source = Path;
	bReveal = false;
	Editing = Doomed = INDEX_NONE;
	bPicking = false;
	Problem.Reset();
	OpenPdf(true);
}

void URecitalSections::OpenPdf(bool bOffer)
{
	ClosePdf();
	PreviewPath = Draft.Source;
	Preview = FPdfPreview::Open(PreviewPath, [Weak = TWeakObjectPtr<URecitalSections>(this), bOffer](int32 Count)
	{
		URecitalSections* Self = Weak.Get();
		if (!Self || !Self->Preview) return;
		Self->Pages = Count;
		const bool bHasSheets = Self->Sheets.ContainsByPredicate([Self](const FScoreSection& Sheet) { return Sheet.Source == Self->PreviewPath; });
		if (bOffer && Count <= BookPages && !bHasSheets)
		{
			FScoreSection Whole;
			Whole.Source = Self->PreviewPath;
			Self->ClosePdf();
			if (Self->Menu.IsValid()) Self->Menu->ImportSection(Whole);
			return;
		}
		if (Count == 0) Self->Problem = FPaths::FileExists(Self->PreviewPath)
			? TEXT("Windows could not open this PDF.") : TEXT("This file has been moved or renamed. Import it again to make new sheets.");
		for (int32 i = 0; i < Count; ++i) Self->Small.Add(nullptr);
		Self->Preview->DrawAll();
		Self->EnlargeEnds();
		if (bOffer && Self->Menu.IsValid()) Self->Menu->ShowSections(true, false);
		Self->Refresh();
	},
	[Weak = TWeakObjectPtr<URecitalSections>(this)](int32 Page, bool bLarge, const FImage& Image)
	{
		URecitalSections* Self = Weak.Get();
		UTexture2D* Texture = Self ? FImageUtils::CreateTexture2DFromImage(Image) : nullptr;
		if (!Texture) return;
		Self->Textures.Add(Texture);
		const TSharedPtr<FSlateBrush> Brush = MakeShared<FSlateBrush>();
		Brush->SetResourceObject(Texture);
		Brush->ImageSize = FVector2D(Image.SizeX, Image.SizeY);
		if (bLarge) Self->Large.Add(Page, Brush);
		else if (Self->Small.IsValidIndex(Page - 1)) Self->Small[Page - 1] = Brush;
	});
}

const FSlateBrush* URecitalSections::Picture(int32 Page) const
{
	if (const TSharedPtr<FSlateBrush>* Brush = Large.Find(Page); Brush && Brush->IsValid()) return Brush->Get();
	return Small.IsValidIndex(Page - 1) ? Small[Page - 1].Get() : nullptr;
}

void URecitalSections::EnlargeEnds()
{
	if (!Preview || Draft.FirstPage <= 0) return;
	for (const int32 Page : {Draft.FirstPage, Draft.LastPage})
	{
		if (Page <= 0 || Large.Contains(Page)) continue;
		Large.Add(Page, nullptr);
		Preview->Enlarge(Page);
	}
}

void URecitalSections::PickPage(int32 Page)
{
	Problem.Reset();
	if (bPicking && Page >= Draft.FirstPage)
	{
		Draft.LastPage = Page;
		bPicking = false;
	}
	else
	{
		Draft.FirstPage = Draft.LastPage = Page;
		Draft.StartAt = 0.f;
		bPicking = true;
	}
	Draft.EndAt = 1.f;
	EnlargeEnds();
	Refresh();
}

FScoreSection URecitalSections::Named() const
{
	FScoreSection Section = Draft;
	Section.Title.TrimStartAndEndInline();
	if (Section.Title.IsEmpty()) Section.Title = Section.Describe();
	return Section;
}

bool URecitalSections::Save()
{
	const bool bPdf = Draft.IsPdf();
	if (bPdf ? Draft.FirstPage <= 0 : Draft.FirstBar <= 0 && Draft.LastBar <= 0)
		Problem = bPdf ? TEXT("Click the first and last page of the piece.") : TEXT("Enter the first or last bar of the section.");
	else if (!bPdf && Draft.LastBar > 0 && Draft.LastBar < Draft.FirstBar)
		Problem = TEXT("The last bar comes before the first.");
	else
	{
		const FScoreSection Section = Named();
		const int32 Same = Sheets.IndexOfByPredicate([&Section](const FScoreSection& Sheet) { return Sheet.Source == Section.Source && Sheet.Title == Section.Title; });
		TArray<FScoreSection> Next = Sheets;
		if (Next.IsValidIndex(Editing) && (Same == INDEX_NONE || Same == Editing)) Next[Editing] = Section;
		else if (Same != INDEX_NONE) Next[Same] = Section;
		else Next.Add(Section);
		if (FScoreSection::SaveAll(Next))
		{
			Sheets = MoveTemp(Next);
			Problem.Reset();
			return true;
		}
		Problem = TEXT("Could not save the sheet. Check that Saved/VirtualSheets.json can be written.");
	}
	Refresh();
	return false;
}

void URecitalSections::SaveAndOpen()
{
	const FScoreSection Section = Named();
	if (Save()) Play(Section);
}

void URecitalSections::Play(const FScoreSection& Section)
{
	UMainMenuWidget* HUD = Menu.Get();
	if (!HUD) return;
	if (HUD->IsImporting())
	{
		Problem = TEXT("Another score is still being read. Try again when it is done.");
		Refresh();
		return;
	}
	HUD->ShowSections(false);
	HUD->ImportSection(Section);
}

TSharedRef<SWidget> URecitalSections::Library()
{
	using namespace Recital;
	const TSharedRef<SScrollBox> List = SNew(SScrollBox);
	if (Sheets.IsEmpty())
		List->AddSlot()[SNew(STextBlock).Font(Font(13, true)).AutoWrapText(true).ColorAndOpacity(Mist)
			.Text(FText::FromString(TEXT("Sheets you save appear here.")))];
	for (int32 i = 0; i < Sheets.Num(); ++i)
	{
		const FScoreSection& Sheet = Sheets[i];
		auto Open = Button(FString(), [this, i]() { Play(FScoreSection(Sheets[i])); }, [this, i]() { return Editing == i; });
		Open->SetToolTip(Recital::Tip(FText::FromString(TEXT("Open this sheet"))));
		Open->SetHAlign(HAlign_Fill);
		Open->SetContent(SNew(SVerticalBox)
			+SVerticalBox::Slot().AutoHeight()[SNew(STextBlock).Font(Font(15)).ColorAndOpacity(Ivory).AutoWrapText(true).Text(FText::FromString(Sheet.GetName()))]
			+SVerticalBox::Slot().AutoHeight().Padding(0, 3, 0, 0)[SNew(STextBlock).Font(Font(11, true)).ColorAndOpacity(Mist).AutoWrapText(true).Text(FText::FromString(Sheet.Describe()))]);
		List->AddSlot().Padding(0, 0, 8, 3)[Open];
		List->AddSlot().Padding(0, 0, 8, 14).HAlign(HAlign_Right)
		[
			SNew(SHorizontalBox)
			+SHorizontalBox::Slot().AutoWidth()[Button(TEXT("Edit"), [this, i]() { Edit(FScoreSection(Sheets[i])); })]
			+SHorizontalBox::Slot().AutoWidth().Padding(5, 0, 0, 0)[Button(Doomed == i ? TEXT("Delete? Press again") : TEXT("Delete"), [this, i]()
			{
				if (Doomed != i) { Doomed = i; Refresh(); return; }
				TArray<FScoreSection> Next = Sheets;
				Next.RemoveAt(i);
				if (FScoreSection::SaveAll(Next)) Sheets = MoveTemp(Next);
				else Problem = TEXT("Could not delete the sheet.");
				Doomed = Editing = INDEX_NONE;
				Refresh();
			}, [this, i]() { return Doomed == i; })]
		];
	}
	return List;
}

TSharedRef<SWidget> URecitalSections::PageGrid()
{
	using namespace Recital;
	const TSharedRef<SUniformGridPanel> Grid = SNew(SUniformGridPanel).SlotPadding(FMargin(5));
	static const FSlateRoundedBoxBrush Mat(FLinearColor::White, 4.f);
	constexpr int32 Across = 4;
	for (int32 Page = 1; Page <= Pages; ++Page)
	{
		const auto Inside = [this, Page]() { return Draft.FirstPage > 0 && Page >= Draft.FirstPage && Page <= Draft.LastPage; };
		Grid->AddSlot((Page - 1) % Across, (Page - 1) / Across)
		[
			SNew(SButton).ButtonStyle(FCoreStyle::Get(), "NoBorder").IsFocusable(false).ContentPadding(0)
			.OnClicked_Lambda([this, Page]() { PickPage(Page); return FReply::Handled(); })
			[
				SNew(SBorder).BorderImage(&Mat).Padding(FMargin(4, 4, 4, 2)).HAlign(HAlign_Center)
				.BorderBackgroundColor_Lambda([Inside]() { return Inside() ? Brass : Panel; })
				[
					SNew(SVerticalBox)
					+SVerticalBox::Slot().AutoHeight()
					[
						SNew(SBox).WidthOverride(140).HeightOverride(198)
						[
							SNew(SScaleBox).Stretch(EStretch::ScaleToFit)
							[
								SNew(SImage).Image_Lambda([this, Page]() -> const FSlateBrush*
								{
									return Small.IsValidIndex(Page - 1) && Small[Page - 1] ? Small[Page - 1].Get() : FCoreStyle::Get().GetBrush("NoBrush");
								})
							]
						]
					]
					+SVerticalBox::Slot().AutoHeight().HAlign(HAlign_Center).Padding(0, 1)
					[
						SNew(STextBlock).Font(Font(12)).Text(FText::AsNumber(Page))
						.ColorAndOpacity_Lambda([Inside]() -> FSlateColor { return Inside() ? Ink : Mist; })
					]
				]
			]
		];
	}
	constexpr float RowHeight = 233.f;
	float At = Scroll ? Scroll->GetScrollOffset() : 0.f;
	if (bReveal && Pages > 0)
	{
		At = (Draft.FirstPage - 1) / Across * RowHeight;
		bReveal = false;
	}
	SAssignNew(Scroll, SScrollBox) + SScrollBox::Slot()[Grid];
	Scroll->SetScrollOffset(At);
	return Scroll.ToSharedRef();
}

TSharedRef<SWidget> URecitalSections::PageEnd(bool bStart)
{
	using namespace Recital;
	const int32 Page = bStart ? Draft.FirstPage : Draft.LastPage;
	return SNew(SVerticalBox)
		+SVerticalBox::Slot().AutoHeight().Padding(0, 0, 0, 5)
		[
			SNew(STextBlock).Font(Font(12, true)).ColorAndOpacity(Mist).Text_Lambda([this, bStart, Page]()
			{
				const bool bWhole = bStart ? Draft.StartAt <= 0.f : Draft.EndAt >= 1.f;
				return FText::FromString(Page <= 0 ? (bStart ? TEXT("First page") : TEXT("Last page"))
					: FString::Printf(TEXT("%s on page %d%s"), bStart ? TEXT("Starts") : TEXT("Ends"), Page, bWhole ? TEXT("") : TEXT(", at the line")));
			})
		]
		+SVerticalBox::Slot().FillHeight(1)
		[
			SNew(SCutPage).Start(bStart)
			.ToolTip(Recital::Tip(FText::FromString(bStart ? TEXT("Drag down if another piece ends on this page. Whole systems are kept.")
				: TEXT("Drag up if the next piece starts on this page. Whole systems are kept."))))
			.IsEnabled(Page > 0)
			.Picture([this, Page]() { return Picture(Page); })
			.Cut([this, bStart]() { return bStart ? Draft.StartAt : Draft.EndAt; })
			.Moved([this, bStart](float Y)
			{
				// The edge of the page means all of it.
				const bool bSame = Draft.FirstPage == Draft.LastPage;
				if (bStart) Draft.StartAt = Y < .03f ? 0.f : FMath::Min(Y, bSame ? Draft.EndAt - .05f : .97f);
				else Draft.EndAt = Y > .97f ? 1.f : FMath::Max(Y, bSame ? Draft.StartAt + .05f : .03f);
			})
		];
}

TSharedRef<SWidget> URecitalSections::BarRange()
{
	using namespace Recital;
	UMainMenuWidget* HUD = Menu.Get();
	// Typed numbers are the printed ones, where a pickup is bar 0.
	const bool bLoaded = HUD && HUD->Loaded.Source == Draft.Source;
	const int32 Shift = bLoaded ? HUD->LoadedNumber - 1 : 0;
	const auto Row = [this, HUD, bLoaded, Shift](const TCHAR* Caption, int32 FScoreSection::* Bar, const TCHAR* Hint)
	{
		const int32 Value = Draft.*Bar;
		auto Here = Button(TEXT("Use playback position"), [this, HUD, Bar]()
		{
			if (auto* NM = HUD->GetGameInstance()->GetSubsystem<UNoteManagerSubsystem>())
				Draft.*Bar = HUD->LoadedCut + NM->GetBarAt(NM->TimeToBeat(FMath::Max(0., NM->GetPosition()))) + 1;
			Refresh();
		});
		Here->SetEnabled(bLoaded);
		return SNew(SHorizontalBox)
			+SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center)[SNew(SBox).WidthOverride(130)[Label(Caption, 15, Ivory)]]
			+SHorizontalBox::Slot().AutoWidth()[SNew(SBox).WidthOverride(130)
			[
				SNew(SEditableTextBox).Style(&TextBoxStyle()).Font(Font(15)).HintText(FText::FromString(Hint))
				.Text(Value > 0 ? FText::FromString(FString::FromInt(Value + Shift)) : FText())
				.OnTextChanged_Lambda([this, Bar, Shift](const FText& Text)
				{
					const FString Typed = Text.ToString().TrimStartAndEnd();
					Draft.*Bar = Typed.IsEmpty() || !Typed.IsNumeric() ? 0 : FMath::Clamp(FCString::Atoi(*Typed) - Shift, 1, 99999);
				})
			]]
			+SHorizontalBox::Slot().AutoWidth().Padding(12, 0, 0, 0)[Here];
	};
	return SNew(SVerticalBox)
		+SVerticalBox::Slot().AutoHeight().Padding(0, 20, 0, 12)[Row(TEXT("First bar"), &FScoreSection::FirstBar, TEXT("start"))]
		+SVerticalBox::Slot().AutoHeight()[Row(TEXT("Last bar"), &FScoreSection::LastBar, TEXT("end"))]
		+SVerticalBox::Slot().AutoHeight().Padding(0, 20, 0, 0)[Label(bLoaded && HUD->LoadedBars > 0
			? FString::Printf(TEXT("The file has bars %d to %d."), HUD->LoadedNumber, HUD->LoadedNumber + HUD->LoadedBars - 1)
			: FString(TEXT("Open the file to pick bars from the playback position.")), 13, Mist, true)];
}

void URecitalSections::Refresh()
{
	using namespace Recital;
	UMainMenuWidget* HUD = Menu.Get();
	if (!Frame || !HUD) return;
	static const FSlateRoundedBoxBrush Base(Ink, 12.f, Line, 1.f);
	static const FSlateRoundedBoxBrush Left(Panel, FVector4(11, 0, 0, 11));
	static const FSlateColorBrush Scrim(FLinearColor(.001f, .002f, .006f, .62f));
	const bool bSource = !Draft.Source.IsEmpty(), bPdf = Draft.IsPdf();

	const TSharedRef<SVerticalBox> Body = SNew(SVerticalBox);
	auto Another = Button(TEXT("Open file"), [HUD]() { HUD->ChooseScore(true); });
	Another->SetToolTip(Recital::Tip(FText::FromString(TEXT("Make sheets from another PDF, MIDI or MusicXML file"))));
	Body->AddSlot().AutoHeight()
	[
		SNew(SHorizontalBox)
		+SHorizontalBox::Slot().FillWidth(1).VAlign(VAlign_Center)[Label(bSource ? FPaths::GetBaseFilename(Draft.Source) : FString(TEXT("Sheets")), 30, Ivory)]
		+SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center)[Another]
		+SHorizontalBox::Slot().AutoWidth().Padding(6, 0, 0, 0).VAlign(VAlign_Center)[Button(TEXT("Close"), [HUD]() { HUD->ShowSections(false); })]
	];
	const FString Help = !bSource ? TEXT("Open a score to mark off a piece or a passage.")
		: !bPdf ? TEXT("Enter the bars to keep. Leave a field empty to run to that end of the file.")
		: Pages == 0 ? TEXT("Opening the PDF...")
		: Draft.FirstPage <= 0 ? TEXT("Click the first page of the piece, then the last.")
		: bPicking ? TEXT("Now click the last page, or save this page alone.")
		: TEXT("Drag the line on either page if the piece shares it with another. Click a page to start over.");
	Body->AddSlot().AutoHeight().Padding(0, 6, 0, 14)[SNew(STextBlock).Font(Font(13, !Problem.IsEmpty() ? false : true))
		.ColorAndOpacity(Problem.IsEmpty() ? Mist : Color(TEXT("FFB9AA"))).AutoWrapText(true).Text(FText::FromString(Problem.IsEmpty() ? Help : Problem))];
	Body->AddSlot().AutoHeight()[Rule()];

	if (bPdf)
		Body->AddSlot().FillHeight(1).Padding(0, 12)
		[
			SNew(SHorizontalBox)
			+SHorizontalBox::Slot().FillWidth(1)[PageGrid()]
			+SHorizontalBox::Slot().AutoWidth().Padding(20, 0, 0, 0)
			[
				SNew(SBox).WidthOverride(262)
				[
					SNew(SVerticalBox)
					+SVerticalBox::Slot().FillHeight(1).Padding(0, 0, 0, 10)[PageEnd(true)]
					+SVerticalBox::Slot().FillHeight(1)[PageEnd(false)]
				]
			]
		];
	else if (bSource) Body->AddSlot().FillHeight(1)[BarRange()];
	else Body->AddSlot().FillHeight(1)[SNullWidget::NullWidget];

	if (bSource)
	{
		Body->AddSlot().AutoHeight()[Rule()];
		auto Whole = Button(TEXT("Whole score"), [this]()
		{
			FScoreSection All;
			All.Source = Draft.Source;
			Play(All);
		});
		Whole->SetToolTip(Recital::Tip(FText::FromString(TEXT("Import every page or bar"))));
		Body->AddSlot().AutoHeight().Padding(0, 14, 0, 0)
		[
			SNew(SHorizontalBox)
			+SHorizontalBox::Slot().FillWidth(1).VAlign(VAlign_Center)
			[
				SNew(SEditableTextBox).Style(&TextBoxStyle()).Font(Font(15)).HintText(FText::FromString(TEXT("Name, such as Feux follets")))
				.Text(FText::FromString(Draft.Title))
				.OnTextChanged_Lambda([this](const FText& Text) { Draft.Title = Text.ToString(); })
				.ClearKeyboardFocusOnCommit(true)
			]
			+SHorizontalBox::Slot().AutoWidth().Padding(12, 0, 0, 0)[Whole]
			+SHorizontalBox::Slot().AutoWidth().Padding(6, 0, 0, 0)[Button(TEXT("Save"), [this]()
			{
				if (!Save()) return;
				// Ready for the next piece in the same book.
				FScoreSection Next;
				Next.Source = Draft.Source;
				Edit(Next);
			})]
			+SHorizontalBox::Slot().AutoWidth().Padding(6, 0, 0, 0)[Button(TEXT("Save and open"), [this]()
			{
				SaveAndOpen();
			}, {}, true)]
		];
	}

	const TSharedRef<SWidget> Side = SNew(SVerticalBox)
		+SVerticalBox::Slot().AutoHeight()[Label(TEXT("V I S I O N"), 12, Brass, false, 110)]
		+SVerticalBox::Slot().AutoHeight().Padding(0, 8, 0, 18)[Label(TEXT("Sheets"), 31, Ivory)]
		+SVerticalBox::Slot().AutoHeight().Padding(0, 0, 0, 16)[Rule()]
		+SVerticalBox::Slot().FillHeight(1)[Library()];
	Frame->SetContent(SNew(SBorder).BorderImage(&Scrim).Padding(24.f)
		[ SNew(SScaleBox).Stretch(EStretch::ScaleToFit).StretchDirection(EStretchDirection::DownOnly)
			[ SNew(SBox).WidthOverride(1290).HeightOverride(900)
				[ SNew(SBorder).BorderImage(&Base).Padding(1)
					[ SNew(SHorizontalBox)
						+SHorizontalBox::Slot().AutoWidth()[SNew(SBox).WidthOverride(286)[SNew(SBorder).BorderImage(&Left).Padding(22, 30)[Side]]]
						+SHorizontalBox::Slot().FillWidth(1).Padding(32, 28)[Body] ] ] ] ]);
}
