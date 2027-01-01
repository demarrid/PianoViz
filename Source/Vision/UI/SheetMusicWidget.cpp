#include "UI/SheetMusicWidget.h"
#include "UI/RecitalStyle.h"
#include "Notation/Harmony.h"

#include "Brushes/SlateRoundedBoxBrush.h"
#include "Engine/GameInstance.h"
#include "Engine/Texture2D.h"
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
const FLinearColor PrintInk(.012f, .012f, .018f);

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
	// The sheet can be clicked to move playback, so it looks like it.
	SetCursor(EMouseCursor::Hand);
	SetToolTipText(FText::FromString(TEXT("Click the sheet music to move playback to that place")));
	if (!Spot.GetResourceObject())
	{
		constexpr int32 Side = 32;
		TArray<uint8> Pixels;
		for (int32 Y = 0; Y < Side; ++Y)
			for (int32 X = 0; X < Side; ++X)
			{
				const float R = FVector2f((X + .5f) / Side * 2.f - 1.f, (Y + .5f) / Side * 2.f - 1.f).Size();
				const float Edge = FMath::Max(0.f, 1.f - R * R);
				Pixels.Append({255, 255, 255, uint8(FMath::RoundToInt32(255.f * Edge * Edge * FMath::Exp(-1.6f * R * R)))});
			}
		if (auto* Image = UTexture2D::CreateTransient(Side, Side, PF_B8G8R8A8, NAME_None, MakeArrayView(Pixels)))
		{
			Image->Filter = TF_Bilinear;
			Image->AddressX = Image->AddressY = TA_Clamp;
			Image->UpdateResource();
			for (auto* Brush : {&Spot, &Beam}) { Brush->SetResourceObject(Image); Brush->ImageSize = FVector2f(Side); }
			Spot.DrawAs = ESlateBrushDrawType::Image;
			Beam.DrawAs = ESlateBrushDrawType::Box;
			Beam.Margin = FMargin(.5f);
		}
	}
	return Super::Initialize();
}

void USheetMusicWidget::Refresh(const UNoteManagerSubsystem& Notes, const FVector2f& Size) const
{
	if (Revision == Notes.GetSheetRevision() && LaidOutSize.Equals(Size, .1f) && LaidOutAnalysis == Notes.Look.Analysis) return;
	if (Revision != Notes.GetSheetRevision()) Analysis.Reset();
	Revision = Notes.GetSheetRevision();
	LaidOutSize = Size;
	LaidOutAnalysis = Notes.Look.Analysis;
	const double Before = FPlatformTime::Seconds();
	const Performer::FScore* Page = Notes.GetPrinted();
	Engraver::FSetting Setting;
	Setting.bSourceLines = Print.System >= 0 && Print.bSourceLines;
	Setting.bNumbers = Print.System < 0;
	// Music that reaches far off the staves gets a smaller staff, down to two thirds.
	float Tall = Engraver::Height;
	for (int32 Pass = 0; Pass < 3; ++Pass)
	{
		Space = Print.System >= 0 ? Print.Space : Size.Y / Tall;
		const float Width = (Size.X - 2 * Margin) / Space;
		Systems = Page ? Engraver::Layout(*Page, Width, Setting) : Engraver::Layout(Notes.GetSheet(), Notes.GetBars(), Width);
		// Keys, chords and the rhythmic habits of the piece, written under and above its lines (Notation/Harmony.cpp).
		static const int Shows[] = {0, Harmony::Numerals, Harmony::Numerals | Harmony::Symbols, Harmony::Numerals | Harmony::Symbols | Harmony::Rhythm};
		if (Notes.Look.Analysis > 0 && Print.System < 0)
		{
			if (!Analysis) Analysis = MakeShared<Harmony::FAnalysis>(Page ? Harmony::Analyse(Page->Sheet, Page->Bars) : Harmony::Analyse(Notes.GetSheet(), Notes.GetBars()));
			Harmony::Annotate(Systems, *Analysis, Shows[FMath::Clamp(Notes.Look.Analysis, 0, 3)]);
		}
		if (Print.System >= 0) break;
		float Most = Engraver::Height;
		for (const Engraver::FSystem& System : Systems) Most = FMath::Max(Most, System.Bottom - System.Top + 1.f);
		Most = FMath::Min(Most, Engraver::Height * 1.5f);
		if (Most <= Tall + .01f) break;
		Tall = Most;
	}
	UE_LOG(LogTemp, Log, TEXT("[Vision] Sheet: %d notes and rests, %d bars, %d lines, %.1f px a space, %.1f ms"), (int32)Notes.GetSheet().size(),
		(int32)Notes.GetBars().size(), (int32)Systems.size(), Space, (FPlatformTime::Seconds() - Before) * 1000.);
}

float USheetMusicWidget::LeftEdge() const { return Margin; }

float USheetMusicWidget::TopOf(const Engraver::FSystem& System, float Height) const
{
	// The staves stay in the middle unless their music needs the room.
	const float Room = Height / Space, Middle = (System.Treble + System.Bass) * .5f;
	float Up = Room * .5f - Middle;
	if (System.Bottom - System.Top + 1.f > Room) Up = Room * .5f - (System.Top + System.Bottom) * .5f;
	else Up = FMath::Clamp(Up, .5f - System.Top, Room - .5f - System.Bottom);
	return Up * Space;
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
	const auto Place = Notes.GetSheetPlace(Notes.GetPosition());
	const auto* System = SystemAt(Notes.GetBars().empty() ? Place.Beat : Notes.GetBars()[Place.Bar].Beat);
	if (!System) return -1;
	const int32 Index = int32(System - Systems.data());
	return Index - Index % Rows;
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

	if (Print.System >= 0)
	{
		static const FSlateColorBrush White(FLinearColor::White);
		FSlateDrawElement::MakeBox(Out, ++LayerId, AllottedGeometry.ToPaintGeometry(), &White, ESlateDrawEffect::None, FLinearColor::White);
		Refresh(*Notes, Size);
		return Print.System < int32(Systems.size()) ? DrawSystem(*Notes, Systems[Print.System], AllottedGeometry, Out, LayerId, 0.f, 0.f, Size.Y, 1.f) : LayerId;
	}
	const double Clock = FSlateApplication::Get().GetCurrentTime();
	const float Alpha = InWidgetStyle.GetColorAndOpacityTint().A;
	const auto Since = [this, Clock](double From, float Length) { return bMotion ? FMath::SmoothStep(0.f, Length, float(Clock - From)) : 1.f; };
	const float Arrived = Since(SceneSince, .6f);
	if (Notes->InRenderedScene()) return PaintScene(*Notes, AllottedGeometry, Out, LayerId, Alpha * Arrived);
	const float Surge = Notes->GetSurge() * Notes->Look.FullGlow;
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
		const auto Stop = [&Stops, Alpha](float Y, const TCHAR* Hex) { auto Tint = Recital::Color(Hex); Tint.A = Alpha; Stops.Emplace(FVector2f(0, Y), Tint); };
		Stop(0.f, TEXT("080B14"));
		Stop(Size.Y*.47f, TEXT("192534"));
		Stop(Size.Y, TEXT("0A0C14"));
		FSlateDrawElement::MakeGradient(Out, Back, AllottedGeometry.ToPaintGeometry(), Stops, Orient_Horizontal, ESlateDrawEffect::None);
		const bool bRoom = Notes->Look.Room > 0;
		if (bRoom && Scene) LayerId = PaintScene(*Notes, AllottedGeometry, Out, LayerId, Alpha * Arrived, FMath::Square(Notes->Look.VideoLight), true);
		else if (!bRoom && bShowFilm && Film.GetResourceObject())
		{
			const float Width = FMath::Max(Size.X, Size.Y * FilmAspect);
			const FVector2f Extent(Width, Width / FilmAspect);
			const float Gain = FMath::Square(Notes->Look.VideoLight);
			FSlateDrawElement::MakeBox(Out, ++LayerId, AllottedGeometry.ToPaintGeometry(Extent, FSlateLayoutTransform((Size - Extent)*.5f)),
				&Film, ESlateDrawEffect::None, FLinearColor(Gain, Gain, Gain, Alpha));
		}
		const int32 Detail = ++LayerId;
		if (bRoom ? !Scene : !bShowFilm)
		{
			FRandomStream Dust(271);
			for (int i = 0; i < 160; ++i)
			{
				const float X = Dust.FRand() * Size.X, Y = Dust.FRand() * Size.Y;
				const float Radius = Dust.FRandRange(.8f, 2.5f);
				const float Shine = (.12f + .09f * FMath::Sin(float(Notes->GetPosition()) * .8f + i)) * (1.f + 2.f * FMath::Min(Surge, 1.f)) * Alpha;
				FSlateDrawElement::MakeBox(Out, Detail, AllottedGeometry.ToPaintGeometry(FVector2f(Radius), FSlateLayoutTransform(FVector2f(X,Y))),
					&Solid, ESlateDrawEffect::None, FLinearColor(1.f,.75f,.4f,Shine));
			}
		}
		if (Notes->Look.bTitle && !Notes->GetSheet().empty())
		{
			auto Font = Recital::Font(FMath::Clamp(Size.Y*.032f, 16.f, 40.f));
			FString Caption = Title.IsEmpty() ? TEXT("Vision") : Title;
			const auto Measure = FSlateApplication::Get().GetRenderer()->GetFontMeasureService();
			if (Caption.Len() > 60) Caption = Caption.Left(57) + TEXT("...");
			FVector2f Extent = Measure->Measure(Caption, Font);
			if (Extent.X > Size.X * .78f)
			{
				Font.Size *= Size.X * .78f / Extent.X;
				Extent = Measure->Measure(Caption, Font);
			}
			const float X = .5f * (Size.X - Extent.X), Y = .068f * Size.Y;
			if (Surge > 0.f)
			{
				const FVector2f Reach(Extent.X * .5f + 130.f, Extent.Y * 1.5f);
				FSlateDrawElement::MakeBox(Out, Detail, AllottedGeometry.ToPaintGeometry(Reach * 2.f, FSlateLayoutTransform(FVector2f(.5f * Size.X, Y) - Reach)),
					&Spot, ESlateDrawEffect::None, FLinearColor(1.f, .55f, .24f, FMath::Min(1.f, .55f * Surge) * Alpha));
			}
			const auto Shade = [Alpha](FLinearColor Tint) { Tint.A *= Alpha; return Tint; };
			FSlateDrawElement::MakeText(Out, Detail, AllottedGeometry.ToPaintGeometry(Extent, FSlateLayoutTransform(FVector2f(X,Y-.5f*Extent.Y))),
				Caption, Font, ESlateDrawEffect::None, Shade(Recital::Ivory));
			for (float At : {X-100.f, X+Extent.X+20.f})
				FSlateDrawElement::MakeBox(Out, Detail, AllottedGeometry.ToPaintGeometry(FVector2f(80.f,1.f), FSlateLayoutTransform(FVector2f(At,Y))),
					&Solid, ESlateDrawEffect::None, Shade(Recital::Brass));
		}
	}
	else FSlateDrawElement::MakeBox(Out, Back, AllottedGeometry.ToPaintGeometry(), &Solid, ESlateDrawEffect::None,
		(Notes->Look.bDarkSheet ? Recital::Ink : Paper).CopyWithNewOpacity(Alpha));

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
	if (First != ShownPage)
	{
		ShownPage = First;
		PageSince = Clock;
	}
	const float Turned = .3f + .7f * Since(PageSince, .26f);
	for (int32 Row = 0; Row < Count; ++Row)
	{
		const float Offset = .5f * (Size.Y - Count * RowHeight - (Count-1)*Gap) + Row * (RowHeight+Gap);
		if (Cinema && Notes->Look.Room > 0)
		{
			// Staves stay readable in front of a bright wall.
			const FVector2f Reach(Size.X * .56f, RowHeight * .72f);
			FSlateDrawElement::MakeBox(Out, ++LayerId, AllottedGeometry.ToPaintGeometry(Reach * 2.f, FSlateLayoutTransform(FVector2f(Size.X * .5f, Offset + RowHeight * .5f) - Reach)),
				&Spot, ESlateDrawEffect::None, FLinearColor(.004f, .004f, .008f, .6f * Alpha));
		}
		LayerId = DrawSystem(*Notes, Systems[First+Row], AllottedGeometry, Out, LayerId, Offset, Inset, RowHeight, Turned * Alpha);
	}
	if (HoverX >= 0.f && HoverX <= Size.X)
		FSlateDrawElement::MakeBox(Out, ++LayerId, AllottedGeometry.ToPaintGeometry(FVector2f(2.f, Size.Y - 10.f), FSlateLayoutTransform(FVector2f(HoverX - 1.f, 5.f))),
			FCoreStyle::Get().GetBrush("WhiteBrush"), ESlateDrawEffect::None, Recital::Brass.CopyWithNewOpacity(.35f * Alpha));
	return LayerId;
}

int32 USheetMusicWidget::DrawSystem(const UNoteManagerSubsystem& Manager, const Engraver::FSystem& Row,
	const FGeometry& AllottedGeometry, FSlateWindowElementList& Out, int32 LayerId, float Offset, float Inset, float RowHeight, float Alpha) const
{
	const auto* Notes = &Manager;
	const auto* System = &Row;
	const FVector2f Size = AllottedGeometry.GetLocalSize();
	const double Position = Notes->GetPosition(), Beat = Notes->GetSheetPlace(Position).Beat;
	const bool bPrint = Print.System >= 0;
	const bool Dark = !bPrint && (Notes->bCinema || Notes->Look.bDarkSheet);
	const float Top = TopOf(Row, RowHeight);
	static const FSlateColorBrush Solid(FLinearColor::White);
	const int32 Glows = ++LayerId, Lines = ++LayerId, Heads = ++LayerId, Front = ++LayerId;
	const auto Place = [this, Inset, Offset, Top](float X, float Y) { return FVector2f(Inset + Margin + X * Space, Offset + Top + Y * Space); };
	const auto Box = [&](FVector2f At, FVector2f Extent, int32 Layer, const FLinearColor& Color)
	{
		FSlateDrawElement::MakeBox(Out, Layer, AllottedGeometry.ToPaintGeometry(Extent, FSlateLayoutTransform(At)), &Solid, ESlateDrawEffect::None, Color);
	};

	// Strokes that meet at both ends and part toward the middle make a curve that swells.
	const auto Arc = [&](FVector2f A, FVector2f B, float Lean, float Lift, float Other, float Half, const FLinearColor& Color)
	{
		const float Thick = FMath::Max(1.f, Space * .07f), Reach = Half * Space;
		const int32 Strokes = 1 + 2 * FMath::CeilToInt32(Reach / (Thick * .7f));
		for (int32 i = 0; i < Strokes; ++i)
		{
			const float More = Strokes > 1 ? FMath::Lerp(-Reach, Reach, float(i) / (Strokes - 1)) * 1.33f : 0.f, Across = (B.X - A.X) * Lean;
			FSlateDrawElement::MakeCubicBezierSpline(Out, Lines, AllottedGeometry.ToPaintGeometry(), A,
				FVector2f(A.X + Across, FMath::Lerp(A.Y, B.Y, Lean) + Lift * Space + More), FVector2f(B.X - Across, FMath::Lerp(B.Y, A.Y, Lean) + Other * Space + More), B, Thick, ESlateDrawEffect::None, Color);
		}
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
	static const TSharedRef<const FCompositeFont> Serif = MakeShared<FStandaloneCompositeFont>(NAME_None,
		FPaths::ConvertRelativePathToFull(FPaths::ProjectContentDir() / TEXT("Fonts/SourceSerif4-Regular.ttf")), EFontHinting::None, EFontLoadingPolicy::LazyLoad);
	static const TSharedRef<const FCompositeFont> Semi = MakeShared<FStandaloneCompositeFont>(NAME_None,
		FPaths::ConvertRelativePathToFull(FPaths::ProjectContentDir() / TEXT("Fonts/SourceSerif4-Semibold.ttf")), EFontHinting::None, EFontLoadingPolicy::LazyLoad);
	const FSlateFontInfo Small(Serif, Space * .91f);

	// Light on the page. It is soft at the edge, so one piece serves a point, a line or a whole word.
	const float Glow = bPrint ? 0.f : Notes->Look.NoteGlow;
	const float Surge = bPrint ? 0.f : Notes->GetSurge() * Notes->Look.FullGlow;
	const FLinearColor Hot = Dark ? FLinearColor(1.f, .5f, .2f) : FLinearColor(1.f, .3f, .04f);
	const auto Light = [&](FVector2f Center, FVector2f Reach, FLinearColor Tint, float Strength, bool bLong = false)
	{
		Tint.A = FMath::Clamp(Strength, 0.f, 1.f) * Alpha;
		if (Tint.A > .004f) FSlateDrawElement::MakeBox(Out, Glows, AllottedGeometry.ToPaintGeometry(Reach * 2.f, FSlateLayoutTransform(Center - Reach)),
			bLong ? &Beam : &Spot, ESlateDrawEffect::None, Tint);
	};

	const auto Halo = [&](FVector2f A, FVector2f B, float Lean, float Lift, float Other)
	{
		if (Surge <= 0.f) return;
		const float Across = (B.X - A.X) * Lean;
		FSlateDrawElement::MakeCubicBezierSpline(Out, Glows, AllottedGeometry.ToPaintGeometry(), A,
			FVector2f(A.X + Across, FMath::Lerp(A.Y, B.Y, Lean) + Lift * Space), FVector2f(B.X - Across, FMath::Lerp(B.Y, A.Y, Lean) + Other * Space), B,
			.8f * Space, ESlateDrawEffect::None, Hot.CopyWithNewOpacity(FMath::Min(.28f * Surge, 1.f) * Alpha));
	};

	const int32 View = bPrint ? int32(UNoteManagerSubsystem::Printed) : Notes->NoteView();
	const bool bHidden = View == UNoteManagerSubsystem::Hidden, bFaded = View == UNoteManagerSubsystem::Faded;
	// In the score view a note that was played stays lit.
	const bool bKeep = bFaded && Notes->bCinema;
	const auto& Sheet = Notes->GetSheet();
	for (const Engraver::FItem& Item : System->Items)
	{
		const bool bNote = Item.Note >= 0;
		const float Age = bNote ? float(Position - Notes->GetSheetOn(Item.Note)) : 0.f;
		// Practice groups attacks within 45 ms. Show the whole chord while waiting,
		// including an opening chord at time zero.
		const bool bAhead = bNote && (Notes->IsWaiting() ? Age < -.045f : Position <= 0. || Age < 0.f);
		if (bHidden && bAhead) continue;
		FLinearColor Color = bPrint ? FLinearColor::Black : Dark ? Recital::Ivory : PrintInk;
		if (Dark && !bNote && Item.Kind == Engraver::FItem::Line) Color.A = .48f;
		const double Off = bNote ? Notes->GetSheetOff(Item.Note) : 0.;
		const float Kept = bKeep && bNote && !bAhead ? FMath::Max(Notes->GetSheetKept(Item.Note), Age < 0.f ? 1.f : 0.f) : 0.f;
		if (bKeep && bNote) Color.A *= FMath::Lerp(Notes->Look.FadedInk, 1.f, Kept);
		else if (bFaded && bNote)
		{
			// A short note stays lit long enough to be seen, and every note goes back slowly.
			const float Over = float(Position - FMath::Max(Off, Position - Age + .16));
			const float Lit = bAhead ? 0.f : 1.f - FMath::SmoothStep(0.f, .7f, Over);
			Color.A *= FMath::Lerp(Notes->Look.FadedInk, 1.f, Lit);
		}
		const bool Sounding = !bPrint && bNote && Item.bHead && (Notes->Look.bHighlight || bFaded) && !bAhead &&
			Age >= 0.f && Position < Off && (!bKeep || Kept >= 1.f);
		if (Sounding)
			Color = Dark ? Recital::Brass : SoundingInk(Sheet[Item.Note].Hand);
		else if (Kept > 0.f && Item.bHead) Color = FMath::Lerp(Color, Recital::Brass.CopyWithNewOpacity(Color.A), Kept);
		// Score time keeps the bloom still on pause and repeatable after a seek.
		const bool Appearing = bNote && !bPrint && !bAhead && Age >= 0.f && Age < .55f;
		if (Appearing && bHidden && Notes->IsPlayingBack() && !Notes->IsWaiting()) Color.A *= .34f + .66f * FMath::SmoothStep(0.f, .13f, Age);
		if (Surge > 0.f)
		{
			const float Keep = FMath::Max(Color.A, .55f * FMath::Min(Surge, 1.f));
			Color = FMath::Lerp(Color, Dark ? FLinearColor(1.f, .86f, .62f) : Hot, FMath::Min(.65f * Surge, .8f));
			Color.A = Keep;
		}
		Color.A *= Alpha;
		const FVector2f A = Place(Item.X, Item.Y), B = Place(Item.X2, Item.Y2);
		switch (Item.Kind)
		{
		case Engraver::FItem::Glyph:
		{
			const auto& Font = FontFor(Item.Size);
			const FString Text = FString::Chr(TCHAR(Item.Code));
			if (Surge > 0.f)
			{
				// Clefs and the brace stand taller than any other sign. The brace is drawn upward from its foot.
				const bool Clef = Item.Code >= 0xE050 && Item.Code < 0xE080;
				if (Item.Code == 0xE000) Light(A + FVector2f(.4f, -2.f * Item.Size) * Space, FVector2f(1.6f, 2.3f * Item.Size) * Space, Hot, .8f * Surge);
				else Light(A + FVector2f(Clef ? 1.3f : .6f, 0.f) * Space * Item.Size, (Clef ? FVector2f(3.f, 4.6f) : FVector2f(2.2f)) * Space * Item.Size, Hot, .8f * Surge);
			}
			if (Item.bHead && Glow > 0.f && (Appearing || Sounding || Kept > 0.f))
			{
				// A loud attack throws its light further. The second half of a tie is not struck.
				const float Force = Glow * FMath::Lerp(.45f, 1.4f, FMath::Square(Notes->GetSheetVelocity(Item.Note) / 127.f));
				const float Pulse = Appearing && !Sheet[Item.Note].bContinued ? 1.f - FMath::SmoothStep(0.f, .55f, Age) : 0.f;
				const FVector2f Center = A + FVector2f(.6f*Space, 0.f);
				const auto Tint = Dark ? Recital::Brass : SoundingInk(Sheet[Item.Note].Hand);
				const float Reach = (1.9f + 2.6f * Pulse * FMath::Sqrt(Force)) * Space;
				// After the key is let go, a played note settles to a low, even light.
				constexpr float Rest = .16f;
				const float Ring = (Dark ? .45f : .2f) * FMath::Min(Force, 1.f);
				const float Held = bKeep ? Kept * FMath::Lerp(FMath::Max(Ring, Rest * Glow), Rest * Glow, FMath::SmoothStep(0.f, .5f, float(Position - Off))) : Sounding ? Ring : 0.f;
				Light(Center, FVector2f(Reach*1.15f, Reach), Tint, Held + (Dark ? .8f : .5f) * Pulse * Force);
				if (Pulse > 0.f)
				{
					// White hot at first, so that the head stands out from its own light.
					if (Dark) Color = FMath::Lerp(Color, FLinearColor(1.f, .97f, .88f, Color.A), Pulse);
					Light(Center, FVector2f(Space*(4.f-Pulse)*FMath::Sqrt(Force), .16f*Space), Tint, Pulse * Force);
					for (int32 I=0; I<4; ++I)
					{
						const float Angle = Item.Note * 2.4f + I * 1.57f;
						const FVector2f Ray(FMath::Cos(Angle), FMath::Sin(Angle));
						const auto At = Center + Space * FMath::Sqrt(Force) * (Ray*(.65f+Age*3.f) - FVector2f(0,Age*2.f));
						Light(At, FVector2f(Space*.24f*Pulse), Tint, 1.2f * Pulse * FMath::Min(Force, 1.f));
					}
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
			if (Surge > 0.f)
			{
				const bool Across = FMath::Abs(B.X - A.X) > FMath::Abs(B.Y - A.Y);
				const float Long = .5f * FMath::Max(FMath::Abs(B.X - A.X), FMath::Abs(B.Y - A.Y)) + .5f * Space, Wide = .8f * Space;
				Light((A + B) * .5f, Across ? FVector2f(Long, Wide) : FVector2f(Wide, Long), Hot, .8f * Surge, true);
			}
			if (FMath::Abs(B.X - A.X) > FMath::Abs(B.Y - A.Y))
				Box(FVector2f(FMath::Min(A.X, B.X), A.Y - Thick * .5f), FVector2f(FMath::Abs(B.X - A.X), Thick), Lines, Color);
			else Box(FVector2f(A.X - Thick * .5f, FMath::Min(A.Y, B.Y)), FVector2f(Thick, FMath::Abs(B.Y - A.Y)), Lines, Color);
			break;
		}
		case Engraver::FItem::Beam:
			if (Surge > 0.f)
			{
				const FVector2f Along = B - A, Reach(.5f * Along.Size() + .4f * Space, (.5f * Item.Size + .8f) * Space);
				FSlateDrawElement::MakeRotatedBox(Out, Glows, AllottedGeometry.ToPaintGeometry(Reach * 2.f, FSlateLayoutTransform((A + B) * .5f - Reach)), &Beam,
					ESlateDrawEffect::None, FMath::Atan2(Along.Y, Along.X), Reach, FSlateDrawElement::RelativeToElement, Hot.CopyWithNewOpacity(FMath::Min(.9f * Surge, 1.f) * Alpha));
			}
			FSlateDrawElement::MakeLines(Out, Lines, AllottedGeometry.ToPaintGeometry(), TArray<FVector2f>{A, B},
				ESlateDrawEffect::None, Color, true, Item.Size * Space);
			break;
		case Engraver::FItem::Tie:
		{
			const float Lift = Engraver::LiftOf(Item);
			Halo(A, B, .25f, Lift, Lift);
			Arc(A, B, .25f, Lift, Lift, .11f, Color);
			break;
		}
		case Engraver::FItem::Slur:
		{
			Halo(A, B, Engraver::SlurLean, Item.Size, Item.Size2);
			Arc(A, B, Engraver::SlurLean, Item.Size, Item.Size2, .13f, Color);
			break;
		}
		case Engraver::FItem::Wave:
		{
			// Tapered, overlapping curls with a heavier downstroke.
			const int32 Count = FMath::Max(1, FMath::RoundToInt((B.Y - A.Y) / (.98f * Space)));
			const float H = (B.Y - A.Y) / Count;
			for (int32 K = 0; K < Count; ++K)
			{
				const FVector2f P(A.X - .14f * Space, A.Y + K * H);
				for (float Weight : {-.09f, 0.f, .09f})
					FSlateDrawElement::MakeCubicBezierSpline(Out, Lines, AllottedGeometry.ToPaintGeometry(), P,
						P + FVector2f((.84f + Weight) * Space, .34f * H), P + FVector2f((-.41f + Weight) * Space, .58f * H),
						P + FVector2f(0, H), FMath::Max(1.f, Space * .115f), ESlateDrawEffect::None, Color);
			}
			break;
		}
		case Engraver::FItem::Words:
		{
			static const TSharedPtr<const FCompositeFont> Faces[] = {Recital::Face(TEXT("times.ttf")), Recital::Face(TEXT("timesi.ttf")), Recital::Face(TEXT("timesbd.ttf")), Serif, Semi};
			const auto& Face = Faces[Item.Style];
			const float Points = Space * Item.Size * .75f;
			const FSlateFontInfo Font = Face ? FSlateFontInfo(Face.ToSharedRef(), Points) : FCoreStyle::GetDefaultFontStyle(Item.Style == Engraver::FItem::Italic ? "Italic" : "Regular", Points);
			const float Zoom = AllottedGeometry.Scale;
			const float Drop = (Measure->GetMaxCharacterHeight(Font, Zoom) + Measure->GetBaseline(Font, Zoom)) / Zoom;
			const FString Text = UTF8_TO_TCHAR(System->Words[Item.Code].c_str());
			if (Surge > 0.f)
			{
				const FVector2f Reach(Space * Item.Size * (.25f * Text.Len() + .7f), Space * Item.Size);
				Light(A + FVector2f(Reach.X - .7f * Space * Item.Size, -.3f * Space * Item.Size), Reach, Hot, .45f * Surge, true);
			}
			FSlateDrawElement::MakeText(Out, Heads, AllottedGeometry.ToPaintGeometry(FVector2f(Space * Item.Size * Text.Len() + 8.f, Space * Item.Size * 1.5f),
				FSlateLayoutTransform(A - FVector2f(0.f, Drop))), Text, Font, ESlateDrawEffect::None, Color);
			break;
		}
		case Engraver::FItem::Dash:
			for (float X = A.X; X < B.X; X += Space) Box(FVector2f(X, A.Y), FVector2f(FMath::Min(Space * .55f, B.X - X), 1.2f), Lines, Color);
			break;
		case Engraver::FItem::Text:
			FSlateDrawElement::MakeText(Out, Heads, AllottedGeometry.ToPaintGeometry(FVector2f(60.f, 16.f), FSlateLayoutTransform(A - FVector2f(0.f, Space * .22f))),
				FString::FromInt(int32(Item.Code)), Small, ESlateDrawEffect::None, (Dark ? Recital::Mist : FLinearColor(.16f, .15f, .15f)).CopyWithNewOpacity(Alpha));
			break;
		}
	}

	if (!bPrint && Notes->ShowLine() && Beat >= System->Start - 1e-3 && Beat <= System->End + 1e-3)
	{
		// In the score view the line belongs to its own row. In the strip it takes the whole height.
		const float X = Place(System->XAt(Beat), 0.f).X;
		const float From = Notes->bCinema ? Place(0.f, Row.Treble - 5.f).Y : 5.f, To = Notes->bCinema ? Place(0.f, Row.Bass + 5.f).Y : Size.Y - 5.f;
		const FLinearColor Tint = Dark ? Recital::Brass : FLinearColor(.02f, .42f, .33f);
		Light(FVector2f(X, (From + To) * .5f), FVector2f(Space * 1.5f, (To - From) * .5f), Dark ? Tint : FLinearColor(.10f, .55f, .45f), (Dark ? .38f : .3f) + .4f * Surge, true);
		Box(FVector2f(X - 1.f, From), FVector2f(2.f, To - From), Front, Tint.CopyWithNewOpacity(.92f * Alpha));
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
	Notes->SeekSheet(Systems[Index].BeatAt(X));
	if (!bSeekExplained)
	{
		bSeekExplained = true;
		SetToolTipText(FText::GetEmpty());
	}
	return FReply::Handled();
}

FReply USheetMusicWidget::NativeOnMouseMove(const FGeometry& Geometry, const FPointerEvent& Event)
{
	const UNoteManagerSubsystem* Notes = GetNoteManager();
	HoverX = Notes && !Notes->InRenderedScene() && !Systems.empty() ? Geometry.AbsoluteToLocal(Event.GetScreenSpacePosition()).X : -1.f;
	return Super::NativeOnMouseMove(Geometry, Event);
}

void USheetMusicWidget::NativeOnMouseLeave(const FPointerEvent& Event)
{
	HoverX = -1.f;
	Super::NativeOnMouseLeave(Event);
}
