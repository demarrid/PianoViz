#include "UI/RollNumbersWidget.h"

#include "Blueprint/WidgetLayoutLibrary.h"
#include "Actors/PianoKeyActor.h"
#include "UI/RecitalStyle.h"
#include "Fonts/FontMeasure.h"
#include "Framework/Application/SlateApplication.h"
#include "Engine/GameInstance.h"
#include "GameFramework/PlayerController.h"
#include "Rendering/DrawElements.h"
#include "Styling/CoreStyle.h"
#include "Subsystems/NoteManagerSubsystem.h"

static FString Caption(int32 Pitch,int32 Mode,int32 Octave)
{
	static const TCHAR* Names[] = {TEXT("C"),TEXT("C#"),TEXT("D"),TEXT("D#"),TEXT("E"),TEXT("F"),
		TEXT("F#"),TEXT("G"),TEXT("G#"),TEXT("A"),TEXT("A#"),TEXT("B")};
	static const TCHAR* Sol[] = {TEXT("Do"),TEXT("Di"),TEXT("Re"),TEXT("Ri"),TEXT("Mi"),TEXT("Fa"),
		TEXT("Fi"),TEXT("Sol"),TEXT("Si"),TEXT("La"),TEXT("Li"),TEXT("Ti")};
	const int32 Index = Pitch%12;
	if (Mode == 5)
	{
		const int32 Key = Pitch - (Octave+1)*12;
		return Key>=0 && Key<15 ? FString::Chr(TEXT("AWSEDFTGYHUJKOL")[Key]) : FString();
	}
	if (Mode == 4) return Sol[Index];
	if (Mode == 2) return Names[Index];
	if (Mode == 3 || (Mode == 1 && !Index)) return Names[Index] + FString::FromInt(Pitch/12-1);
	return FString();
}

int32 URollNumbersWidget::NativePaint(
	const FPaintArgs& Args,
	const FGeometry& AllottedGeometry,
	const FSlateRect& MyCullingRect,
	FSlateWindowElementList& Out,
	int32 LayerId,
	const FWidgetStyle& InWidgetStyle,
	bool bParentEnabled) const
{
	LayerId = Super::NativePaint(Args, AllottedGeometry, MyCullingRect, Out, LayerId, InWidgetStyle, bParentEnabled);
	const UGameInstance* Game = GetGameInstance();
	const UNoteManagerSubsystem* Notes = Game ? Game->GetSubsystem<UNoteManagerSubsystem>() : nullptr;
	APlayerController* Player = GetOwningPlayer();
	if (!Notes || !Player || Notes->bCinema) return LayerId;
	const auto& P = Notes->Look;
	const auto View = AllottedGeometry.GetLocalSize();
	const auto Measure = FSlateApplication::Get().GetRenderer()->GetFontMeasureService();
	const auto Draw = [&](FString Text, FVector2f Center, int32 Size, FLinearColor Tint, bool Back=false)
	{
		if (Text.IsEmpty() || Center.X<0 || Center.X>View.X || Center.Y<0 || Center.Y>View.Y) return;
		auto Face = Recital::UIAt(Size,true);
		const FVector2f Extent(Measure->Measure(Text,Face));
		const FVector2f Corner = Center-Extent*.5f;
		if (Back)
			FSlateDrawElement::MakeBox(Out,LayerId+1,AllottedGeometry.ToPaintGeometry(Extent+FVector2f(7,3),
				FSlateLayoutTransform(Corner-FVector2f(3.5f,1.5f))),FCoreStyle::Get().GetBrush("WhiteBrush"),
				ESlateDrawEffect::None,FLinearColor(.004f,.008f,.015f,.78f));
		FSlateDrawElement::MakeText(Out,LayerId+2,AllottedGeometry.ToPaintGeometry(Extent,FSlateLayoutTransform(Corner)),
			Text,Face,ESlateDrawEffect::None,Tint);
	};
	if (P.KeyLabels)
	{
		for (int32 I=21; I<=108; ++I)
		{
			auto* Key = Notes->GetKeyActor(I);
			if (!Key) continue;
			const auto Label = Caption(I,P.KeyLabels,int32(P.Octave));
			if (Label.IsEmpty()) continue;
			FVector2D At;
			if (!UWidgetLayoutLibrary::ProjectWorldLocationToWidgetPosition(Player, Key->GetKeyTopCenter(),At,false)) continue;
			const bool Black = Key->GetIsBlackKey();
			const float Height = View.Y - float(At.Y);
			const float Y = View.Y - Height * (Black ? .46f : .15f);
			Draw(Label,{float(At.X),Y},Black && Label.Len()>2 ? 9 : 11,Black ? Recital::Ivory : Recital::Ink);
		}
	}
	if (P.RollLabels && P.bRoll)
	{
		TArray<UNoteManagerSubsystem::FCaption> Labels;
		Notes->GetRollLabels(Labels);
		for (const auto& Item : Labels)
		{
			FVector2D At;
			if (UWidgetLayoutLibrary::ProjectWorldLocationToWidgetPosition(Player, Item.Center,At,false))
				Draw(Caption(Item.Pitch,P.RollLabels,int32(P.Octave)),FVector2f(At),10,Recital::Ivory,true);
		}
	}
	if (P.bPedal || P.bPulse || Notes->IsWaiting())
	{
		FVector2D At;
		if (UWidgetLayoutLibrary::ProjectWorldLocationToWidgetPosition(Player, Notes->GetRollPoint(0), At,false))
		{
			const float Y = float(At.Y)-25;
			if (Notes->IsWaiting()) Draw(Notes->PracticePrompt(),{View.X*.5f,Y-9},16,Recital::Brass,true);
			if (P.bPedal) Draw(TEXT("PED"),{View.X-42,Y},12,Notes->SustainDown()?Recital::Jade:Recital::Mist,true);
			if (P.bPulse)
			{
				const double Beat = Notes->PulseBeat();
				const float Hit = FMath::Exp(-6.f * float(Beat-FMath::FloorToDouble(Beat)));
				Draw(TEXT("BEAT"),{View.X-(P.bPedal ? 109.f : 47.f),Y},12,FMath::Lerp(Recital::Mist,Recital::Brass,Hit),true);
				FSlateDrawElement::MakeBox(Out,LayerId+2,AllottedGeometry.ToPaintGeometry(FVector2f(View.X,3),
					FSlateLayoutTransform(FVector2f(0,float(At.Y)-2))),FCoreStyle::Get().GetBrush("WhiteBrush"),
					ESlateDrawEffect::None,FLinearColor(.95f,.69f,.31f,Hit));
			}
		}
	}
	LayerId+=2;
	if (!P.bNumbers) return LayerId;

	TArray<UNoteManagerSubsystem::FRollLine> Lines;
	Notes->GetRollLines(Lines);
	const FSlateFontInfo Font = FCoreStyle::GetDefaultFontStyle("Bold", 15);
	++LayerId;
	for (const auto& RollLine : Lines)
	{
		if (!RollLine.bBar || RollLine.Number <= 0) continue;
		FVector2D At;
		if (!UWidgetLayoutLibrary::ProjectWorldLocationToWidgetPosition(Player, Notes->GetRollPoint(RollLine.Seconds), At, false)) continue;
		const FVector2f Corner(float(At.X) + 9.f, float(At.Y) - 25.f);
		const FString Text = FString::FromInt(RollLine.Number);
		// The shadow keeps a number readable where a low note passes behind it.
		for (int32 Pass = 0; Pass < 2; ++Pass)
			FSlateDrawElement::MakeText(Out, LayerId + Pass, AllottedGeometry.ToPaintGeometry(FVector2f(80.f, 24.f),
				FSlateLayoutTransform(Corner + FVector2f(Pass ? 0.f : 1.5f))), Text, Font, ESlateDrawEffect::None,
				Pass ? FLinearColor(.52f, .62f, .74f, .95f) : FLinearColor(0.f, 0.f, 0.f, .85f));
	}
	return LayerId + 1;
}
