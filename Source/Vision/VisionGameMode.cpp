#include "VisionGameMode.h"
#include "InputKeyEventArgs.h"
#include "UnrealClient.h"
#include "TimerManager.h"


#include "Blueprint/UserWidget.h"
#include "GameFramework/PlayerController.h"
#include "UI/MainMenuWidget.h"

void CoverVisionStartup(UWorld* World);

AVisionGameMode::AVisionGameMode()
{
	// No default pawn — the camera lives on APianoManager
	DefaultPawnClass = nullptr;

	// The HUD is built entirely in C++ (UMainMenuWidget::RebuildWidget), so we
	// use the C++ class directly — no Blueprint asset or named widgets needed.
	HUDWidgetClass = UMainMenuWidget::StaticClass();
}

void AVisionGameMode::BeginPlay()
{
	Super::BeginPlay();
	if (FParse::Param(FCommandLine::Get(), TEXT("RenderOffscreen")) && FParse::Param(FCommandLine::Get(), TEXT("PreviewFrame")))
	{
		FTimerHandle Shot, Done;
		if (FParse::Param(FCommandLine::Get(), TEXT("ProbeKey")))
		{
			FTimerHandle Down, Up;
			auto Probe = [this](EInputEvent Event)
			{
				if (auto* Player = GetWorld()->GetFirstPlayerController())
					Player->InputKey(FInputKeyEventArgs(nullptr, FInputDeviceId::CreateFromInternalId(0), EKeys::A, Event,
						Event == IE_Pressed ? 1.f : 0.f, false, FPlatformTime::Cycles64()));
			};
			GetWorldTimerManager().SetTimer(Down, [Probe](){ Probe(IE_Pressed); }, 4.5f, false);
			GetWorldTimerManager().SetTimer(Up, [Probe](){ Probe(IE_Released); }, 5.2f, false);
		}
		float At = 5.f;                      // seconds, or -PreviewAt=
		FParse::Value(FCommandLine::Get(), TEXT("PreviewAt="), At);
		GetWorldTimerManager().SetTimer(Shot, [](){ FScreenshotRequest::RequestScreenshot(true); }, At, false);
		GetWorldTimerManager().SetTimer(Done, [](){ FPlatformMisc::RequestExit(false); }, At + 4.f, false);
	}

	APlayerController* PC = GetWorld()->GetFirstPlayerController();
	if (!PC) return;

	// Always use the C++ widget class — its UI is built entirely in code, so it
	// never depends on a Blueprint asset or named widget bindings.
	TSubclassOf<UMainMenuWidget> ClassToUse = HUDWidgetClass;
	if (!ClassToUse)
	{
		ClassToUse = UMainMenuWidget::StaticClass();
	}

	HUDWidget = CreateWidget<UMainMenuWidget>(PC, ClassToUse);
	if (HUDWidget)
	{
		HUDWidget->AddToViewport(10);
		CoverVisionStartup(GetWorld());
		PC->bShowMouseCursor = true;
		PC->SetInputMode(FInputModeGameAndUI());
		UE_LOG(LogTemp, Log, TEXT("[Vision] HUD widget created and added to viewport."));
	}
	else
	{
		UE_LOG(LogTemp, Warning,
		       TEXT("[Vision] Failed to create HUD widget — is WBP_MainMenu parented "
		            "to UMainMenuWidget?"));
	}
}


