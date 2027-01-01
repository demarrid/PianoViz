#pragma once

#include "CoreMinimal.h"
#include "Misc/Attribute.h"

class IToolTip;
class UWidget;

namespace Recital
{
/** Native, non-interactive Slate tooltip with Vision's style and bounded, wrapping text. */
TSharedPtr<IToolTip> Tip(const TAttribute<FText>& Text);

/** UMG counterpart. Reuses the same tooltip widget when its text changes (including every-frame HUD updates). */
void SetTip(UWidget* Widget, const FText& Text);
}
