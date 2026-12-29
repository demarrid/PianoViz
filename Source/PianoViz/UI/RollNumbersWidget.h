#pragma once

#include "CoreMinimal.h"
#include "Blueprint/UserWidget.h"
#include "RollNumbersWidget.generated.h"

/** Measure numbers that travel with the bar lines of the note roll. */
UCLASS()
class PIANOVIZ_API URollNumbersWidget : public UUserWidget
{
	GENERATED_BODY()

protected:
	virtual int32 NativePaint(const FPaintArgs& Args,
		const FGeometry& AllottedGeometry,
		const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements,
		int32 LayerId,
		const FWidgetStyle& InWidgetStyle,
		bool bParentEnabled) const override;
};
