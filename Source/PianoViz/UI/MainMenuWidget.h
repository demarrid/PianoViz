#pragma once

#include "CoreMinimal.h"
#include "Blueprint/UserWidget.h"
#include "Components/Button.h"
#include "Components/ComboBoxString.h"
#include "Components/Slider.h"
#include "Parsing/ScoreSection.h"
#include "PianoVizTypes.h"
#include "MainMenuWidget.generated.h"

class UTextBlock;
class USheetMusicWidget;
class UNoteManagerSubsystem;
class URecitalSettings;
class URecitalSections;
class UMediaPlayer;
class UMediaTexture;

UCLASS()
class UPianoDevicePicker : public UComboBoxString
{
	GENERATED_BODY()
public:
	explicit UPianoDevicePicker(const FObjectInitializer& Initializer);
};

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
	virtual void NativeDestruct() override;
	void ChooseMedia(bool bMatch);
	void RemoveMedia();
	void OpenMedia(const FString& Path, bool bMatch);
	void ToggleCinema();
	void ToggleSettings();
	/** Who plays in ML mode, and how. The music goes on while it is open. */
	void ShowInterpretation(bool bShow, int32 Tab = -1);
	/** Play the original recording at this place in the music, with the score following it. Again to stop. */
	void HearRecording(const FString& Id);
	bool IsHearing(const FString& Id) const { return Hearing == Id; }
	/** Show the panel that marks off virtual sheets and lists the saved ones. */
	void ShowSections(bool bShow, bool bUseLoaded = true);
	/** Pick a file. A long PDF goes to the sections panel, or any file when bSections is set. */
	void ChooseScore(bool bSections, bool bTakes=false);
	/** Open a score. A PDF first asks which reader to use. */
	void ImportSection(const FScoreSection& Section);
	void CancelImport();
	void StartImport(const FScoreSection& Section);
	bool IsImporting() const { return bImporting; }
	/** What is open now, the bars its file has, and how many of them come before it. */
	FScoreSection Loaded;
	int32 LoadedBars = 0, LoadedCut = 0, LoadedNumber = 1;
	FString MediaStatus;
	bool bVideoAudio = false;
	float VideoOffset = 0.f;
	bool HasMedia() const { return !MediaPath.IsEmpty(); }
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
	TObjectPtr<UButton> BtnStraight;

	UPROPERTY(Transient)
	TObjectPtr<UButton> BtnML;

	UPROPERTY(Transient)
	TObjectPtr<UButton> BtnSheet;

	UPROPERTY(Transient)
	TObjectPtr<UTextBlock> TxtSheet;

	UPROPERTY(Transient)
	TObjectPtr<UButton> BtnReveal;

	UPROPERTY(Transient)
	TObjectPtr<UTextBlock> TxtReveal;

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
	void OnStraightClicked();

	UFUNCTION()
	void OnMLClicked();

	UFUNCTION()
	void OnSheetClicked();

	UFUNCTION()
	void OnRevealClicked();

	UFUNCTION()
	void OnImportScoreClicked();
	void ImportScore(const FString& Path);
	UFUNCTION() void OnSectionsClicked();

private:
	UFUNCTION() void OnCinemaClicked();
	UFUNCTION() void OnSaveClicked();
	UFUNCTION() void OnPresetsClicked();
	UFUNCTION() void OnShortcutsClicked();
	UFUNCTION() void OnLoopClicked();
	void OpenPage(int32 Index);
#if !UE_BUILD_SHIPPING
	void ProbeControls();
	/** Writes every line of the sheet as the game draws it to -ProbeSheet=folder, then quits. */
	void ProbeSheet(const FString& Folder);
	void ProbeSwitching();
	void ProbeBook();
#endif
	UPROPERTY(Transient) TObjectPtr<UButton> BtnSave;
	UPROPERTY(Transient) TObjectPtr<UButton> BtnPresets;
	UPROPERTY(Transient) TObjectPtr<UButton> BtnKeys;
	UPROPERTY(Transient) TObjectPtr<UButton> BtnLoop;
	UPROPERTY(Transient) TObjectPtr<UTextBlock> TxtLoop;
	UPROPERTY(Transient) TObjectPtr<UTextBlock> TxtPiece;
	double SavedUntil = 0.;
	UFUNCTION() void OnSettingsClicked();
	void ShowMovie(const FString& Path, bool bMatched);
	void SyncMovie(UNoteManagerSubsystem& NM);
	void UpdateCinema(UNoteManagerSubsystem& NM, const FGeometry& Geometry);

	UPROPERTY(Transient) TObjectPtr<UWidget> Header;
	UPROPERTY(Transient) TObjectPtr<UWidget> Transport;
	UPROPERTY(Transient) TObjectPtr<UButton> BtnCinema;
	UPROPERTY(Transient) TObjectPtr<UButton> BtnSettings;
	UPROPERTY(Transient) TObjectPtr<UTextBlock> TxtCinema;
	UPROPERTY(Transient) TObjectPtr<URecitalSettings> Preferences;
	UPROPERTY(Transient) TObjectPtr<URecitalSections> Sections;
	UPROPERTY(Transient) TObjectPtr<class UPdfReaderCard> ReaderCard;
	UPROPERTY(Transient) TObjectPtr<UButton> BtnSections;
	UFUNCTION() void OnInterpretationClicked();
	void SyncRecording(UNoteManagerSubsystem& NM);
	void StopHearing();
	UPROPERTY(Transient) TObjectPtr<UButton> BtnInterpretation;
	UPROPERTY(Transient) TObjectPtr<class URecitalInterpretation> Interpretation;
	UPROPERTY(Transient) TObjectPtr<UMediaPlayer> Reference;
	UPROPERTY(Transient) TObjectPtr<class UMediaSoundComponent> ReferenceSound;
	FString Hearing;
	double HearFrom = -1., HearSince = 0.;
	bool bWasTyping = false;
	bool bImporting = false;
	TSharedPtr<TAtomic<bool>> ImportCancel;
	void PauseForPicker();
	UPROPERTY(Transient) TObjectPtr<class UMediaSoundComponent> MovieSound;
	UPROPERTY(Transient) TObjectPtr<UMediaPlayer> Movie;
	UPROPERTY(Transient) TObjectPtr<UMediaTexture> Frames;
	FVector2D LastMouse = FVector2D::ZeroVector;
	double LastMotion = 0., LastSeek = -1., LastVideoTime = -1.;
	bool bPerformanceMovie = false;
	bool bCursorHidden = false;
	TWeakObjectPtr<class UGameViewportClient> SuppressedViewport;
	void SuppressPracticeView(bool bSuppress);
	FString MediaPath;
	int32 MediaJob = 0;
	/** Builds the whole HUD widget tree in C++. */
	void BuildUI();
	void UpdateTransport(UNoteManagerSubsystem& NM);
	/** True while the user holds the timeline, so that updates do not fight the mouse. */
	bool bGrabbed = false;
	bool bWasPlaying = false;
	int32 SelectedPerformance = -1;
	/** Creates a styled button with a text label and returns it. */
	UButton* MakeButton(const FString& Label, UTextBlock** OutLabel = nullptr);

	void PopulateDeviceList();
	UNoteManagerSubsystem* GetNoteManager() const;
	class UMidiInputComponent* GetMidiComponent() const;
};
