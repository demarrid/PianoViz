#pragma once

#include "CoreMinimal.h"
#include "Blueprint/UserWidget.h"
#include "Components/Button.h"
#include "Components/Slider.h"
#include "PianoVizTypes.h"
#include "MainMenuWidget.generated.h"

class UTextBlock;
class UButton;
class UComboBoxString;
class USheetMusicWidget;
class UNoteManagerSubsystem;

class UButton;
class UComboBoxString;
class UTextBlock;
class UPanelWidget;

/** Buttons that leave the keyboard alone, so Space always means play or pause. */
UCLASS()
class UPianoButton : public UButton
{
	GENERATED_BODY()
public:
	UPianoButton() { InitIsFocusable(false); }
};

UCLASS()
class UPianoSlider : public USlider
{
	GENERATED_BODY()
public:
	UPianoSlider() { IsFocusable = false; }
};

/**
 * Overlay HUD widget. The entire UI is built in C++ (see RebuildWidget /
 * BuildUI) so it does NOT depend on any Blueprint widget tree or named slots.
 * It can be instantiated directly from UMainMenuWidget::StaticClass().
 *
 * The top row holds the mode, recording, import and MIDI device. The transport under it
 * has play and pause, the timeline, tempo and the sheet music switches.
 */
UCLASS()
class PIANOVIZ_API UMainMenuWidget : public UUserWidget
{
	GENERATED_BODY()

public:
	virtual void NativeConstruct() override;
	virtual void NativeTick(const FGeometry& MyGeometry, float DeltaTime) override;
	virtual TSharedRef<SWidget> RebuildWidget() override;

protected:
	// -----------------------------------------------------------------------
	// Widgets (constructed in C++, not bound from a Blueprint)
	// -----------------------------------------------------------------------

	UPROPERTY(Transient)
	TObjectPtr<UComboBoxString> DeviceComboBox;

	UPROPERTY(Transient)
	TObjectPtr<UButton> BtnLiveMode;

	UPROPERTY(Transient)
	TObjectPtr<UButton> BtnStartRecord;

	UPROPERTY(Transient)
	TObjectPtr<UButton> BtnStopRecord;

	UPROPERTY(Transient)
	TObjectPtr<UButton> BtnRestart;

	UPROPERTY(Transient)
	TObjectPtr<UButton> BtnPlayPause;

	UPROPERTY(Transient)
	TObjectPtr<UTextBlock> TxtPlayPause;

	UPROPERTY(Transient)
	TObjectPtr<USlider> Timeline;

	UPROPERTY(Transient)
	TObjectPtr<UTextBlock> TxtTime;

	UPROPERTY(Transient)
	TObjectPtr<UTextBlock> TxtBar;

	UPROPERTY(Transient)
	TObjectPtr<UButton> BtnSlower;

	UPROPERTY(Transient)
	TObjectPtr<UButton> BtnTempo;

	UPROPERTY(Transient)
	TObjectPtr<UTextBlock> TxtTempo;

	UPROPERTY(Transient)
	TObjectPtr<UButton> BtnFaster;

	UPROPERTY(Transient)
	TObjectPtr<UButton> BtnSheet;

	UPROPERTY(Transient)
	TObjectPtr<UTextBlock> TxtSheet;

	UPROPERTY(Transient)
	TObjectPtr<UButton> BtnReveal;

	UPROPERTY(Transient)
	TObjectPtr<UTextBlock> TxtReveal;

	UPROPERTY(Transient)
	TObjectPtr<UButton> BtnStopPlayback;

	UPROPERTY(Transient)
	TObjectPtr<UButton> BtnImportScore;

	UPROPERTY(Transient)
	TObjectPtr<UTextBlock> ImportStatus;

	UPROPERTY(Transient)
	TObjectPtr<UTextBlock> TxtCurrentBeat;

	UPROPERTY(Transient)
	TObjectPtr<UTextBlock> TxtMode;

	UPROPERTY(Transient)
	TObjectPtr<UTextBlock> TxtDeviceStatus;

	/** Under the transport while a piece is up. */
	UPROPERTY(Transient)
	TObjectPtr<USheetMusicWidget> SheetMusic;

	// -----------------------------------------------------------------------
	// Button handlers
	// -----------------------------------------------------------------------

	UFUNCTION()
	void OnDeviceSelectionChanged(FString SelectedItem, ESelectInfo::Type SelectionType);

	UFUNCTION()
	void OnLiveModeClicked();

	UFUNCTION()
	void OnStartRecordClicked();

	UFUNCTION()
	void OnStopRecordClicked();

	UFUNCTION()
	void OnPlayPauseClicked();

	UFUNCTION()
	void OnRestartClicked();

	UFUNCTION()
	void OnTimelineGrabbed();

	UFUNCTION()
	void OnTimelineReleased();

	UFUNCTION()
	void OnTimelineMoved(float Value);

	UFUNCTION()
	void OnSlowerClicked();

	UFUNCTION()
	void OnTempoClicked();

	UFUNCTION()
	void OnFasterClicked();

	UFUNCTION()
	void OnSheetClicked();

	UFUNCTION()
	void OnRevealClicked();

	UFUNCTION()
	void OnStopPlaybackClicked();

	UFUNCTION()
	void OnImportScoreClicked();
	void ImportScore(const FString& Path);

private:
	/** Builds the whole HUD widget tree in C++. */
	void BuildUI();
	void UpdateTransport(UNoteManagerSubsystem& NM);
	/** True while the user holds the timeline, so that updates do not fight the mouse. */
	bool bGrabbed = false;
	bool bWasPlaying = false;
	/** Creates a styled button with a text label and returns it. */
	UButton* MakeButton(const FString& Label, UTextBlock** OutLabel = nullptr);

	void PopulateDeviceList();
	UNoteManagerSubsystem* GetNoteManager() const;
	class UMidiInputComponent* GetMidiComponent() const;
};
