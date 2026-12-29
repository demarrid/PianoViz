#include "UI/RollNumbersWidget.h"

#include "Blueprint/WidgetLayoutLibrary.h"
#include "Engine/GameInstance.h"
#include "GameFramework/PlayerController.h"
#include "Rendering/DrawElements.h"
#include "Styling/CoreStyle.h"
#include "Subsystems/NoteManagerSubsystem.h"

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
	if (!Notes || !Player) return LayerId;

	TArray<UNoteManagerSubsystem::FRollLine> Lines;
	Notes->GetRollLines(Lines);
	const FSlateFontInfo Font = FCoreStyle::GetDefaultFontStyle("Bold", 15);
	++LayerId;
	for (const auto& Line : Lines)
	{
		if (!Line.bBar || Line.Number <= 0) continue;
		FVector2D At;
		if (!UWidgetLayoutLibrary::ProjectWorldLocationToWidgetPosition(Player, Notes->GetRollPoint(Line.Seconds), At, false)) continue;
		const FVector2f Corner(float(At.X) + 9.f, float(At.Y) - 25.f);
		const FString Text = FString::FromInt(Line.Number);
		// The shadow keeps a number readable where a low note passes behind it.
		for (int32 Pass = 0; Pass < 2; ++Pass)
			FSlateDrawElement::MakeText(Out, LayerId + Pass, AllottedGeometry.ToPaintGeometry(FVector2f(80.f, 24.f),
				FSlateLayoutTransform(Corner + FVector2f(Pass ? 0.f : 1.5f))), Text, Font, ESlateDrawEffect::None,
				Pass ? FLinearColor(.52f, .62f, .74f, .95f) : FLinearColor(0.f, 0.f, 0.f, .85f));
	}
	return LayerId + 1;
}
