#pragma once

#include "CoreMinimal.h"
#include "PianoPreferences.generated.h"

/** User choices for this machine. Media paths and score-specific timing stay in the session. */
USTRUCT()
struct FPianoPreferences
{
	GENERATED_BODY()

	UPROPERTY() int32 Palette = 0;
	UPROPERTY() float Width = .85f;
	UPROPERTY() float Speed = 260.f;
	UPROPERTY() bool bSparks = true;
	UPROPERTY() bool bBounce = true;
	UPROPERTY() bool bGrid = true;
	UPROPERTY() bool bNumbers = true;
	UPROPERTY() bool bRise = false;
	UPROPERTY() bool bSheet = true;
	// Legacy strip preferences are read for migration, and mirrored on saving.
	UPROPERTY() bool bReveal = true;
	UPROPERTY() bool bDarkSheet = false;
	UPROPERTY() bool bHighlight = true;
	UPROPERTY() float SheetScale = 1.f;
	UPROPERTY() bool bTwoSystems = true; // cinematic
	UPROPERTY() bool bTwoMainSystems = false;
	// Zero fits naturally; a positive cap is measures per system, independently by view.
	UPROPERTY() int32 MainMeasures = 0;
	UPROPERTY() int32 CinemaMeasures = 0;
	UPROPERTY() bool bTitle = true;
	// Zero keeps the score and optional film. 1..4 select a rendered piano.
	UPROPERTY() int32 Scene = 0;
	UPROPERTY() bool bSceneMotion = false;
	// Behind the score view: zero is the dark stage or a video, 1..4 one of the rendered rooms.
	UPROPERTY() int32 Room = 0;
	// Shared notation in both views: 0 appear on attack, 1 wait faded then stay lit, 2 always shown.
	UPROPERTY() int32 ScoreNotes = 0;
	UPROPERTY() bool bScoreLine = false;
	// Legacy strip setting; use ScoreNotes for both views.
	UPROPERTY() bool bFaded = false;
	UPROPERTY() float FadedInk = .26f;
	// 0 follows each view's original paper/overlay, 1 parchment in both, 2 midnight in both.
	UPROPERTY() int32 SheetTheme = 0;
	// 0 original contrast-aware tones, 1 piano palette, 2 one custom colour.
	UPROPERTY() int32 PlayedInk = 0;
	UPROPERTY() float PlayedHue = 30.f;
	UPROPERTY() float PlayedSaturation = .88f;
	UPROPERTY() float PlayedBrightness = .8f;
	// Light around a struck note, and around everything on the page when the attack is very loud.
	UPROPERTY() float NoteGlow = 1.f;
	UPROPERTY() bool bFullGlow = false;
	UPROPERTY() float FullGlow = 1.f;
	UPROPERTY() float VideoLight = .35f;
	UPROPERTY() bool bLead = true;
	UPROPERTY() float Expression = 1.f;
	UPROPERTY() float Humanize = 1.f;

	UPROPERTY() int32 KeyLabels = 0;
	UPROPERTY() int32 RollLabels = 0;
	UPROPERTY() int32 Zoom = 0;
	UPROPERTY() int32 Practice = 0;
	// Music theory flags: 1 numerals and cadences, 2 chord symbols, 4 rhythm and hemiolas.
	UPROPERTY() int32 Analysis = 0;
	UPROPERTY() float LeftHue = 203.f;
	UPROPERTY() float RightHue = 339.f;
	UPROPERTY() float Split = 60.f;
	UPROPERTY() float Glow = 1.f;
	UPROPERTY() float Bloom = .23f;
	UPROPERTY() float SparkLevel = 1.f;
	UPROPERTY() float SparkTail = .6f;
	UPROPERTY() bool bPedal = false;
	UPROPERTY() bool bPulse = false;
	UPROPERTY() bool bKeys = true;
	UPROPERTY() bool bRoll = true;
	UPROPERTY() float LeadSeconds = 1.2f;
	UPROPERTY() float LiveTouch = 1.f;
	UPROPERTY() float LeftTouch = 1.f;
	UPROPERTY() float RightTouch = 1.f;
	UPROPERTY() float TypingTouch = 100.f;
	UPROPERTY() float Octave = 4.f;
	UPROPERTY() float HideDelay = 2.5f;

	void Validate();
	void MigrateSheetAppearance();
	void MigrateTheorySelection();
	int32 MeasuresPerSystem(bool bCinema) const { return bCinema ? CinemaMeasures : MainMeasures; }
	// In faded mode, only fully lit notes may participate in full-page glow.
	float SheetItemSurge(float Surge, bool bNote, float Kept) const { return ScoreNotes == 1 && bNote && Kept < 1.f ? 0.f : Surge; }
	void SetScoreNotes(int32 Mode);
	bool DarkNotation(bool bCinema) const { return SheetTheme == 2 || (SheetTheme == 0 && bCinema); }
	float SheetNoteOpacity(float Kept) const { return ScoreNotes == 1 ? FMath::Lerp(FadedInk, 1.f, FMath::Clamp(Kept, 0.f, 1.f)) : 1.f; }
	FLinearColor CustomPlayedInk() const;
	FLinearColor SheetPlayedInk(int32 Pitch, int32 Hand, bool bDark) const;
	FLinearColor Color(int32 Pitch, int32 Hand) const;
	static FPianoPreferences Factory(int32 Index);
	static FString FactoryName(int32 Index);
	static constexpr int32 NumFactory = 6;
};

USTRUCT()
struct FPianoPreset
{
	GENERATED_BODY()
	UPROPERTY() FString Name;
	UPROPERTY() FPianoPreferences Settings;
};

/** The current workspace is independent of the saved snapshots. */
USTRUCT()
struct FPianoStudio
{
	GENERATED_BODY()
	UPROPERTY() int32 Version = 3; // v3 separates measure limits and stores independent theory flags.
	UPROPERTY() FPianoPreferences Current;
	UPROPERTY() TArray<FPianoPreset> Presets;
	UPROPERTY() bool bSaveTakes = true;
	UPROPERTY() int32 Lighting = -1;
	UPROPERTY() int32 Sky = -1;
	UPROPERTY() FString Input;
	UPROPERTY() float LiveTempo = 0.f;
	UPROPERTY() float Rate = 1.f;
	/** Panels, buttons and pages move instead of switching. */
	UPROPERTY() bool bMotion = true;
	/** Size of all text and controls, from .8 to 1.5. Files from before it have none and read as 1. */
	UPROPERTY() bool bHasPlayed = false;
	UPROPERTY() float MasterVolume = .25f;
	UPROPERTY() float UIScale = 1.f;

	/** Look for a new version when Vision starts, at most once a day. */
	UPROPERTY() bool bCheckUpdates = true;
	/** Also offer versions that are still being tried out. */
	UPROPERTY() bool bPreviews = false;
	/** When that last happened, in seconds since 1970. */
	UPROPERTY() int64 LastCheck = 0;

	static FString Directory();
	bool Save() const;
	void UpgradeSheetAppearance();
	void Load();
};
