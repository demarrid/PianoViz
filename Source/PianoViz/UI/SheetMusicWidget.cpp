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
		if (Print.System >= 0) break;
		float Most = Engraver::Height;
		for (const Engraver::FSystem& System : Systems) Most = FMath::Max(Most, System.Bottom - System.Top + 1.f);
		Most = FMath::Min(Most, Engraver::Height * 1.5f);
		if (Most <= Tall + .01f) break;
		Tall = Most;
	}
	UE_LOG(LogTemp, Log, TEXT("[PianoViz] Sheet: %d notes and rests, %d bars, %d lines, %.1f px a space, %.1f ms"), (int32)Notes.GetSheet().size(),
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
		return Print.System < int32(Systems.size()) ? DrawSystem(*Notes, Systems[Print.System], AllottedGeometry, Out, LayerId, 0.f, 0.f, Size.Y) : LayerId;
	}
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
		LayerId = DrawSystem(*Notes, Systems[First+Row], AllottedGeometry, Out, LayerId, Offset, Inset, RowHeight);
	}
	return LayerId;
}

int32 USheetMusicWidget::DrawSystem(const UNoteManagerSubsystem& Manager, const Engraver::FSystem& Line,
	const FGeometry& AllottedGeometry, FSlateWindowElementList& Out, int32 LayerId, float Offset, float Inset, float RowHeight) const
{
	const auto* Notes = &Manager;
	const auto* System = &Line;
	const FVector2f Size = AllottedGeometry.GetLocalSize();
	const double Position = Notes->GetPosition(), Beat = Notes->GetSheetPlace(Position).Beat;
	const bool bPrint = Print.System >= 0;
	const bool Dark = !bPrint && (Notes->bCinema || Notes->Look.bDarkSheet);
	const float Top = TopOf(Line, RowHeight);
	static const FSlateColorBrush Solid(FLinearColor::White);
	const int32 Lines = ++LayerId, Heads = ++LayerId, Front = ++LayerId;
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
	const FSlateFontInfo Small = Recital::Font(10, true);

	const bool bReveal = !bPrint && Notes->RevealNotes();
	const auto& Sheet = Notes->GetSheet();
	for (const Engraver::FItem& Item : System->Items)
	{
		const bool bNote = Item.Note >= 0;
		const float Age = bNote ? float(Position - Notes->GetSheetOn(Item.Note)) : 0.f;
		// Practice groups attacks within 45 ms. Show the whole chord while waiting,
		// including an opening chord at time zero.
		if (bNote && bReveal && (Notes->IsWaiting() ? Age < -.045f : Position <= 0. || Age < 0.f)) continue;
		FLinearColor Color = bPrint ? FLinearColor::Black : Dark ? Recital::Ivory : Ink;
		if (Dark && !bNote && Item.Kind == Engraver::FItem::Line) Color.A = .48f;
		const bool Sounding = !bPrint && bNote && Item.bHead && Notes->Look.bHighlight &&
			Age >= 0.f && Position < Notes->GetSheetOff(Item.Note);
		if (Sounding)
			Color = Dark ? Recital::Brass : SoundingInk(Sheet[Item.Note].Hand);
		// Score time keeps the bloom still on pause and repeatable after a seek.
		const bool Appearing = bNote && bReveal && Age >= 0.f && Age < .55f;
		if (Appearing && Notes->IsPlayingBack() && !Notes->IsWaiting()) Color.A *= .34f + .66f * FMath::SmoothStep(0.f, .13f, Age);
		const FVector2f A = Place(Item.X, Item.Y), B = Place(Item.X2, Item.Y2);
		switch (Item.Kind)
		{
		case Engraver::FItem::Glyph:
		{
			const auto& Font = FontFor(Item.Size);
			const FString Text = FString::Chr(TCHAR(Item.Code));
			if (Item.bHead && (Appearing || (Sounding && Dark)))
			{
				static const FSlateRoundedBoxBrush Halo(FLinearColor::White, 100.f);
				const FVector2f Center = A + FVector2f(.6f*Space,0);
				const float Pulse = Appearing ? 1.f - FMath::SmoothStep(0.f,.55f,Age) : 0.f;
				auto Light = [&](FVector2f At, FVector2f Radius, FLinearColor Tint, float Alpha)
				{
					Tint.A = Alpha;
					FSlateDrawElement::MakeBox(Out, Lines, AllottedGeometry.ToPaintGeometry(Radius*2.f,
						FSlateLayoutTransform(At - Radius)), &Halo, ESlateDrawEffect::None, Tint);
				};
				const auto Tint = Dark ? Recital::Brass : SoundingInk(Sheet[Item.Note].Hand);
				for (int32 I = 1; I <= 7; ++I)
				{
					const float R = (.46f + .28f*I + .65f*Pulse) * Space;
					Light(Center, FVector2f(R*1.15f,R), Tint, ((Sounding && Dark ? .056f : 0.f) + .11f*Pulse)*(1.f-I*.115f));
				}
				if (Appearing)
				{
					Light(Center, FVector2f(Space*(3.f-Pulse), .065f*Space), Tint, .68f*Pulse);
					for (int32 I=0; I<4; ++I)
					{
						const float Angle = Item.Note * 2.4f + I * 1.57f;
						const FVector2f Ray(FMath::Cos(Angle), FMath::Sin(Angle));
						const auto At = Center + Space * (Ray*(.65f+Age*3.f) - FVector2f(0,Age*2.f));
						Light(At, FVector2f(Space*.115f*Pulse), Tint, .85f*Pulse);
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
			const float Lift = Engraver::LiftOf(Item);
			Arc(A, B, .25f, Lift, Lift, .11f, Color);
			break;
		}
		case Engraver::FItem::Slur:
		{
			Arc(A, B, Engraver::SlurLean, Item.Size, Item.Size2, .13f, Color);
			break;
		}
		case Engraver::FItem::Wave:
		{
			TArray<FVector2f> Points;
			for (float Y = FMath::Min(A.Y, B.Y); Y <= FMath::Max(A.Y, B.Y); Y += .125f * Space)
				Points.Emplace(A.X + .22f * Space * FMath::Sin(2.f * PI * (Y - A.Y) / Space), Y);
			FSlateDrawElement::MakeLines(Out, Lines, AllottedGeometry.ToPaintGeometry(), Points, ESlateDrawEffect::None, Color, true, Space * .17f);
			break;
		}
		case Engraver::FItem::Words:
		{
			static const TSharedPtr<const FCompositeFont> Faces[] = {Recital::Face(TEXT("times.ttf")), Recital::Face(TEXT("timesi.ttf")), Recital::Face(TEXT("timesbd.ttf"))};
			const auto& Face = Faces[Item.Style];
			const float Points = Space * Item.Size * .75f;
			const FSlateFontInfo Font = Face ? FSlateFontInfo(Face.ToSharedRef(), Points) : FCoreStyle::GetDefaultFontStyle(Item.Style == Engraver::FItem::Italic ? "Italic" : "Regular", Points);
			const float Zoom = AllottedGeometry.Scale;
			const float Drop = (Measure->GetMaxCharacterHeight(Font, Zoom) + Measure->GetBaseline(Font, Zoom)) / Zoom;
			const FString Text = UTF8_TO_TCHAR(System->Words[Item.Code].c_str());
			FSlateDrawElement::MakeText(Out, Heads, AllottedGeometry.ToPaintGeometry(FVector2f(Space * Item.Size * Text.Len() + 8.f, Space * Item.Size * 1.5f),
				FSlateLayoutTransform(A - FVector2f(0.f, Drop))), Text, Font, ESlateDrawEffect::None, Color);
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

	if (!bReveal && !bPrint && Beat >= System->Start - 1e-3 && Beat <= System->End + 1e-3)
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
	Notes->SeekSheet(Systems[Index].BeatAt(X));
	return FReply::Handled();
}
