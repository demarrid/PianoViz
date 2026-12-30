#include "UI/SheetMusicWidget.h"
#include "UI/RecitalStyle.h"

#include "Brushes/SlateRoundedBoxBrush.h"
#include "Engine/GameInstance.h"
#include "Fonts/CompositeFont.h"
#include "Fonts/FontMeasure.h"
#include "Framework/Application/SlateApplication.h"
#include "Misc/Paths.h"
#include "Rendering/DrawElements.h"
#include "Styling/CoreStyle.h"
#include "Subsystems/NoteManagerSubsystem.h"

namespace
{
constexpr float Margin = 14.f;
const FLinearColor Paper(.86f, .835f, .775f);
const FLinearColor Ink(.012f, .012f, .018f);

FLinearColor SoundingInk(int32 Hand)
{
	return Hand == 0 ? FLinearColor(0.f, .34f, .07f) : Hand == 1 ? FLinearColor(.01f, .12f, .85f) : FLinearColor(.62f, .05f, .32f);
}
}

UNoteManagerSubsystem* USheetMusicWidget::GetNoteManager() const
{
	const UGameInstance* Game = GetGameInstance();
	return Game ? Game->GetSubsystem<UNoteManagerSubsystem>() : nullptr;
}

bool USheetMusicWidget::Initialize()
{
	SetClipping(EWidgetClipping::ClipToBounds);
	return Super::Initialize();
}

void USheetMusicWidget::Refresh(const UNoteManagerSubsystem& Notes, const FVector2f& Size) const
{
	if (Revision == Notes.GetSheetRevision() && LaidOutSize.Equals(Size, .1f)) return;
	Revision = Notes.GetSheetRevision();
	LaidOutSize = Size;
	const double Before = FPlatformTime::Seconds();
	float Upper = 0.f, Lower = Engraver::Height;
	// Music that reaches far off the staves gets a smaller staff, down to three quarters.
	for (int32 Pass = 0; Pass < 3; ++Pass)
	{
		Space = Size.Y / (Lower - Upper);
		Top = -Upper * Space;
		Systems = Engraver::Layout(Notes.GetSheet(), Notes.GetBars(), (Size.X - 2 * Margin) / Space);
		float High = 0.f, Low = Engraver::Height;
		for (const Engraver::FSystem& System : Systems)
			for (const Engraver::FItem& Item : System.Items)
			{
				const bool bSpan = Item.Kind != Engraver::FItem::Glyph && Item.Kind != Engraver::FItem::Text;
				High = FMath::Min(High, (bSpan ? FMath::Min(Item.Y, Item.Y2) : Item.Y) - .8f);
				Low = FMath::Max(Low, (bSpan ? FMath::Max(Item.Y, Item.Y2) : Item.Y) + .8f);
			}
		if (High >= Upper && Low <= Lower) break;
		Upper = FMath::Min(Upper, High);
		Lower = FMath::Max(Lower, Low);
		constexpr float Most = Engraver::Height / .75f;
		if (const float Excess = Lower - Upper - Most; Excess > 0.f)
		{
			const float Above = -Upper, Below = Lower - Engraver::Height;
			Upper += Excess * Above / (Above + Below);
			Lower -= Excess * Below / (Above + Below);
		}
	}
	UE_LOG(LogTemp, Log, TEXT("[PianoViz] Sheet: %d notes and rests, %d bars, %d lines, %.1f px a space, %.1f ms"), (int32)Notes.GetSheet().size(),
		(int32)Notes.GetBars().size(), (int32)Systems.size(), Space, (FPlatformTime::Seconds() - Before) * 1000.);
}

const Engraver::FSystem* USheetMusicWidget::SystemAt(double Beat) const
{
	const Engraver::FSystem* Found = nullptr;
	for (const Engraver::FSystem& System : Systems)
	{
		if (Found && System.Start > Beat + 1e-3) break;
		Found = &System;
	}
	return Found;
}

int32 USheetMusicWidget::PageIndex(const UNoteManagerSubsystem& Notes, int32 Rows) const
{
	const auto* System = SystemAt(FMath::Max(0., Notes.TimeToBeat(Notes.GetPosition())));
	if (!System) return -1;
	const int32 Index = int32(System - Systems.data());
	const int32 First = Index - Index % Rows;
	// An expressive attack may precede the notated downbeat.
	if (Notes.RevealNotes() && First + Rows < int32(Systems.size()))
		for (const auto& Item : Systems[First + Rows].Items)
			if (Item.bHead && Item.Note >= 0 && Notes.GetSheetOn(Item.Note) <= Notes.GetPosition())
				return First + Rows;
	return First;
}

int32 USheetMusicWidget::NativePaint(
	const FPaintArgs& Args,
	const FGeometry& AllottedGeometry,
	const FSlateRect& MyCullingRect,
	FSlateWindowElementList& Out,
	int32 LayerId,
	const FWidgetStyle& InWidgetStyle,
	bool bParentEnabled) const
{
	LayerId = Super::NativePaint(Args, AllottedGeometry, MyCullingRect, Out, LayerId, InWidgetStyle, bParentEnabled);
	const UNoteManagerSubsystem* Notes = GetNoteManager();
	const FVector2f Size = AllottedGeometry.GetLocalSize();
	if (!Notes || Size.X < 100.f || Size.Y < 50.f) return LayerId;

	if (Notes->InRenderedScene()) return PaintScene(*Notes, AllottedGeometry, Out, LayerId);
	const bool Cinema = Notes->bCinema;
	const int32 Rows = Cinema && Notes->Look.bTwoSystems ? 2 : 1;
	const float Inset = Cinema ? Size.X * .046f : 0.f;
	const float RowHeight = Cinema ? FMath::Min(Size.Y * .342f, Size.X * .225f) : Size.Y;
	const float Gap = Cinema ? Size.Y * .033f : 0.f;
	static const FSlateColorBrush Solid(FLinearColor::White);
	const int32 Back = ++LayerId;
	if (Cinema)
	{
		// A dark stage remains behind the film if it has no usable video track.
		TArray<FSlateGradientStop> Stops;
		Stops.Emplace(FVector2f(0, 0), Recital::Color(TEXT("080B14")));
		Stops.Emplace(FVector2f(0, Size.Y*.47f), Recital::Color(TEXT("192534")));
		Stops.Emplace(FVector2f(0, Size.Y), Recital::Color(TEXT("0A0C14")));
		FSlateDrawElement::MakeGradient(Out, Back, AllottedGeometry.ToPaintGeometry(), Stops, Orient_Horizontal, ESlateDrawEffect::None);
		if (bShowFilm && Film.GetResourceObject())
		{
			const float Width = FMath::Max(Size.X, Size.Y * FilmAspect);
			const FVector2f Extent(Width, Width / FilmAspect);
			const float Gain = FMath::Square(Notes->Look.VideoLight);
			FSlateDrawElement::MakeBox(Out, ++LayerId, AllottedGeometry.ToPaintGeometry(Extent, FSlateLayoutTransform((Size - Extent)*.5f)),
				&Film, ESlateDrawEffect::None, FLinearColor(Gain, Gain, Gain));
		}
		const int32 Detail = ++LayerId;
		if (!bShowFilm)
		{
			FRandomStream Dust(271);
			for (int i = 0; i < 160; ++i)
			{
				const float X = Dust.FRand() * Size.X, Y = Dust.FRand() * Size.Y;
				const float Radius = Dust.FRandRange(.8f, 2.5f);
				const float Alpha = .12f + .09f * FMath::Sin(float(Notes->GetPosition()) * .8f + i);
				FSlateDrawElement::MakeBox(Out, Detail, AllottedGeometry.ToPaintGeometry(FVector2f(Radius), FSlateLayoutTransform(FVector2f(X,Y))),
					&Solid, ESlateDrawEffect::None, FLinearColor(1.f,.75f,.4f,Alpha));
			}
		}
		if (Notes->Look.bTitle && !Notes->GetSheet().empty())
		{
			auto Font = Recital::Font(FMath::Clamp(Size.Y*.032f, 16.f, 40.f));
			FString Caption = Title.IsEmpty() ? TEXT("PianoViz") : Title;
			const auto Measure = FSlateApplication::Get().GetRenderer()->GetFontMeasureService();
			if (Caption.Len() > 60) Caption = Caption.Left(57) + TEXT("...");
			FVector2f Extent = Measure->Measure(Caption, Font);
			if (Extent.X > Size.X * .78f)
			{
				Font.Size *= Size.X * .78f / Extent.X;
				Extent = Measure->Measure(Caption, Font);
			}
			const float X = .5f * (Size.X - Extent.X), Y = .068f * Size.Y;
			FSlateDrawElement::MakeText(Out, Detail, AllottedGeometry.ToPaintGeometry(Extent, FSlateLayoutTransform(FVector2f(X,Y-.5f*Extent.Y))),
				Caption, Font, ESlateDrawEffect::None, Recital::Ivory);
			for (float At : {X-100.f, X+Extent.X+20.f})
				FSlateDrawElement::MakeBox(Out, Detail, AllottedGeometry.ToPaintGeometry(FVector2f(80.f,1.f), FSlateLayoutTransform(FVector2f(At,Y))),
					&Solid, ESlateDrawEffect::None, Recital::Brass);
		}
	}
	else FSlateDrawElement::MakeBox(Out, Back, AllottedGeometry.ToPaintGeometry(), &Solid, ESlateDrawEffect::None,
		Notes->Look.bDarkSheet ? Recital::Ink : Paper);

	if (Cinema && Notes->GetSheet().empty())
	{
		const auto Font = Recital::Font(21, true);
		const FString Prompt = TEXT("Import a score to begin");
		const FVector2f Extent = FSlateApplication::Get().GetRenderer()->GetFontMeasureService()->Measure(Prompt, Font);
		FSlateDrawElement::MakeText(Out, ++LayerId, AllottedGeometry.ToPaintGeometry(Extent, FSlateLayoutTransform((Size-Extent)*.5f)),
			Prompt, Font, ESlateDrawEffect::None, Recital::Ivory);
		return LayerId;
	}
	Refresh(*Notes, FVector2f(Size.X - 2*Inset, RowHeight));
	const int32 First = PageIndex(*Notes, Rows);
	if (First < 0) return LayerId;
	const int32 Count = FMath::Min(Rows, int32(Systems.size()) - First);
	for (int32 Row = 0; Row < Count; ++Row)
	{
		const float Offset = .5f * (Size.Y - Count * RowHeight - (Count-1)*Gap) + Row * (RowHeight+Gap);
		LayerId = DrawSystem(*Notes, Systems[First+Row], AllottedGeometry, Out, LayerId, Offset, Inset);
	}
	return LayerId;
}

int32 USheetMusicWidget::DrawSystem(const UNoteManagerSubsystem& Manager, const Engraver::FSystem& Line,
	const FGeometry& AllottedGeometry, FSlateWindowElementList& Out, int32 LayerId, float Offset, float Inset) const
{
	const auto* Notes = &Manager;
	const auto* System = &Line;
	const FVector2f Size = AllottedGeometry.GetLocalSize();
	const double Position = Notes->GetPosition(), Beat = FMath::Max(0., Notes->TimeToBeat(Position));
	const bool Dark = Notes->bCinema || Notes->Look.bDarkSheet;
	static const FSlateColorBrush Solid(FLinearColor::White);
	const int32 Lines = ++LayerId, Heads = ++LayerId, Front = ++LayerId;
	const auto Place = [this, Inset, Offset](float X, float Y) { return FVector2f(Inset + Margin + X * Space, Offset + Top + Y * Space); };
	const auto Box = [&](FVector2f At, FVector2f Extent, int32 Layer, const FLinearColor& Color)
	{
		FSlateDrawElement::MakeBox(Out, Layer, AllottedGeometry.ToPaintGeometry(Extent, FSlateLayoutTransform(At)), &Solid, ESlateDrawEffect::None, Color);
	};

	// SMuFL fonts make four staff spaces one em. Slate sizes are points at 96 dpi.
	static const TSharedRef<const FCompositeFont> Bravura = MakeShared<FStandaloneCompositeFont>(NAME_None,
		FPaths::ConvertRelativePathToFull(FPaths::ProjectContentDir() / TEXT("Fonts/Bravura.otf")), EFontHinting::None, EFontLoadingPolicy::LazyLoad);
	const TSharedRef<FSlateFontMeasure> Measure = FSlateApplication::Get().GetRenderer()->GetFontMeasureService();
	TMap<int32, TPair<FSlateFontInfo, float>> Fonts;      // by scale, with the drop to the baseline
	const auto FontFor = [&](float Scale) -> const TPair<FSlateFontInfo, float>&
	{
		const int32 Key = FMath::RoundToInt32(Scale * 1000.f);
		if (const auto* Found = Fonts.Find(Key)) return *Found;
		const FSlateFontInfo Font(Bravura, Space * 4.f * .75f * Scale);
		const float Zoom = AllottedGeometry.Scale;
		const float Drop = (Measure->GetMaxCharacterHeight(Font, Zoom) + Measure->GetBaseline(Font, Zoom)) / Zoom;
		return Fonts.Add(Key, {Font, Drop});
	};
	const FSlateFontInfo Small = Recital::Font(10, true);

	const bool bReveal = Notes->RevealNotes();
	const auto& Sheet = Notes->GetSheet();
	for (const Engraver::FItem& Item : System->Items)
	{
		const bool bNote = Item.Note >= 0;
		if (bNote && bReveal && (Position <= 0. || Notes->GetSheetOn(Item.Note) > Position)) continue;
		FLinearColor Color = Dark ? Recital::Ivory : Ink;
		if (Dark && !bNote && Item.Kind == Engraver::FItem::Line) Color.A = .48f;
		const bool Sounding = bNote && Item.bHead && Notes->Look.bHighlight &&
			Position >= Notes->GetSheetOn(Item.Note) && Position < Notes->GetSheetOff(Item.Note);
		if (Sounding)
			Color = Dark ? Recital::Brass : SoundingInk(Sheet[Item.Note].Hand);
		const FVector2f A = Place(Item.X, Item.Y), B = Place(Item.X2, Item.Y2);
		switch (Item.Kind)
		{
		case Engraver::FItem::Glyph:
		{
			const auto& Font = FontFor(Item.Size);
			const FString Text = FString::Chr(TCHAR(Item.Code));
			if (Sounding && Dark)
			{
				static const FSlateRoundedBoxBrush Halo(FLinearColor::White, 100.f);
				for (float R : {1.2f, 1.8f, 2.4f})
				{
					const FVector2f Radius(R*Space);
					FSlateDrawElement::MakeBox(Out, Lines, AllottedGeometry.ToPaintGeometry(Radius*2.f,
						FSlateLayoutTransform(A + FVector2f(.6f*Space,0) - Radius)), &Halo, ESlateDrawEffect::None, FLinearColor(1,.56f,.18f,.065f));
				}
			}
			FSlateDrawElement::MakeText(Out, Heads, AllottedGeometry.ToPaintGeometry(FVector2f(Space * 8.f * Item.Size, Space * 4.f),
				FSlateLayoutTransform(A - FVector2f(0.f, Font.Value))), Text, Font.Key, ESlateDrawEffect::None, Color);
			break;
		}
		case Engraver::FItem::Line:
		{
			// Boxes keep horizontal and vertical lines crisp. One pixel is the least that shows.
			const float Thick = FMath::Max(Item.Size * Space, 1.f / AllottedGeometry.Scale);
			if (FMath::Abs(B.X - A.X) > FMath::Abs(B.Y - A.Y))
				Box(FVector2f(FMath::Min(A.X, B.X), A.Y - Thick * .5f), FVector2f(FMath::Abs(B.X - A.X), Thick), Lines, Color);
			else Box(FVector2f(A.X - Thick * .5f, FMath::Min(A.Y, B.Y)), FVector2f(Thick, FMath::Abs(B.Y - A.Y)), Lines, Color);
			break;
		}
		case Engraver::FItem::Beam:
			FSlateDrawElement::MakeLines(Out, Lines, AllottedGeometry.ToPaintGeometry(), TArray<FVector2f>{A, B},
				ESlateDrawEffect::None, Color, true, Item.Size * Space);
			break;
		case Engraver::FItem::Tie:
		{
			const float Lift = Item.Size * Space * FMath::Clamp((B.X - A.X) / Space * .12f, .8f, 1.7f);
			const float Across = (B.X - A.X) * .25f;
			FSlateDrawElement::MakeCubicBezierSpline(Out, Lines, AllottedGeometry.ToPaintGeometry(), A,
				FVector2f(A.X + Across, A.Y + Lift), FVector2f(B.X - Across, B.Y + Lift), B, FMath::Max(1.2f, Space * .16f), ESlateDrawEffect::None, Color);
			break;
		}
		case Engraver::FItem::Dash:
			for (float X = A.X; X < B.X; X += Space) Box(FVector2f(X, A.Y), FVector2f(FMath::Min(Space * .55f, B.X - X), 1.2f), Lines, Color);
			break;
		case Engraver::FItem::Text:
			FSlateDrawElement::MakeText(Out, Heads, AllottedGeometry.ToPaintGeometry(FVector2f(60.f, 16.f), FSlateLayoutTransform(A - FVector2f(0.f, 3.f))),
				FString::FromInt(int32(Item.Code)), Small, ESlateDrawEffect::None, Dark ? Recital::Mist : FLinearColor(.16f, .15f, .15f));
			break;
		}
	}

	if (!bReveal)
	{
		const FVector2f At = Place(System->XAt(Beat), 0.f);
		Box(FVector2f(At.X - Space * .9f, 5.f), FVector2f(Space * 1.8f, Size.Y - 10.f), Lines, FLinearColor(.10f, .55f, .45f, .16f));
		Box(FVector2f(At.X - 1.f, 5.f), FVector2f(2.f, Size.Y - 10.f), Front, FLinearColor(.02f, .42f, .33f));
	}
	return Front;
}

FReply USheetMusicWidget::NativeOnMouseButtonDown(const FGeometry& Geometry, const FPointerEvent& Event)
{
	UNoteManagerSubsystem* Notes = GetNoteManager();
	if (!Notes || Notes->InRenderedScene() || Systems.empty() || Event.GetEffectingButton() != EKeys::LeftMouseButton) return FReply::Unhandled();
	const auto Point = Geometry.AbsoluteToLocal(Event.GetScreenSpacePosition());
	const auto Size = Geometry.GetLocalSize();
	const int32 Rows = Notes->bCinema && Notes->Look.bTwoSystems ? 2 : 1;
	int32 Index = PageIndex(*Notes, Rows);
	if (Index < 0) return FReply::Unhandled();
	if (Rows == 2 && Index+1 < int32(Systems.size()) && Point.Y > .5f * Size.Y) ++Index;
	const float X = (Point.X - Margin - (Notes->bCinema ? Size.X*.046f : 0.f)) / Space;
	Notes->Seek(Notes->BeatToTime(Systems[Index].BeatAt(X)));
	return FReply::Handled();
}
