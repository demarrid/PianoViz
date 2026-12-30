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
	UPROPERTY() bool bReveal = true;
	UPROPERTY() bool bDarkSheet = false;
	UPROPERTY() bool bHighlight = true;
	UPROPERTY() float SheetScale = 1.f;
	UPROPERTY() bool bTwoSystems = true;
	UPROPERTY() bool bTitle = true;
	// Zero keeps the score and optional film. 1..4 select a rendered piano.
	UPROPERTY() int32 Scene = 0;
	UPROPERTY() bool bSceneMotion = false;
	UPROPERTY() float VideoLight = .35f;
	UPROPERTY() bool bLead = true;
	UPROPERTY() float Expression = 1.f;
	UPROPERTY() float Humanize = 1.f;

	UPROPERTY() int32 KeyLabels = 0;
	UPROPERTY() int32 RollLabels = 0;
	UPROPERTY() int32 Zoom = 0;
	UPROPERTY() int32 Practice = 0;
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
	UPROPERTY() int32 Version = 1;
	UPROPERTY() FPianoPreferences Current;
	UPROPERTY() TArray<FPianoPreset> Presets;
	UPROPERTY() bool bSaveTakes = true;
	UPROPERTY() int32 Lighting = -1;
	UPROPERTY() int32 Sky = -1;
	UPROPERTY() FString Input;
	UPROPERTY() float LiveTempo = 0.f;
	UPROPERTY() float Rate = 1.f;

	static FString Directory();
	bool Save() const;
	void Load();
};
