#pragma once

#include "CoreMinimal.h"
#include "GameFramework/GameModeBase.h"
#include "PianoVizGameMode.generated.h"

class UMainMenuWidget;

/**
 * Minimal GameMode.  Its main job is to create and display the HUD overlay
 * widget (UMainMenuWidget) once the level has begun.
 *
 * Set this as the default GameMode in Project Settings → Maps & Modes,
 * or override per-level in the World Settings.
 */
UCLASS()
class PIANOVIZ_API APianoVizGameMode : public AGameModeBase
{
	GENERATED_BODY()

public:
	APianoVizGameMode();

	virtual void BeginPlay() override;

protected:
	/** Blueprint child of UMainMenuWidget to instantiate as the HUD. */
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "PianoViz|UI")
	TSubclassOf<UMainMenuWidget> HUDWidgetClass;

private:
	UPROPERTY()
	TObjectPtr<UMainMenuWidget> HUDWidget;
};
