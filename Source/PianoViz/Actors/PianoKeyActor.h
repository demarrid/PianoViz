#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "PianoKeyActor.generated.h"

class UStaticMeshComponent;
class UMaterialInterface;
class UMaterialInstanceDynamic;
class UPointLightComponent;
class UNiagaraSystem;
class UNiagaraComponent;

/**
 * One physical piano key. Spawned procedurally for all 88 keys.
 * Animates a slight rotation at the front edge when pressed, glows
 * with velocity-driven emissive and a point light underneath.
 */
UCLASS()
class PIANOVIZ_API APianoKeyActor : public AActor
{
	GENERATED_BODY()

public:
	APianoKeyActor();

	virtual void Tick(float DeltaTime) override;

	/** Set the tunable visual parameters. Call BEFORE InitializeKey. */
	void ConfigureVisuals(float InWhiteRestEmissive, float InBlackRestEmissive,
	                      float InPressEmissive, float InMaxPressDipCm);

	/** Called by PianoManager after spawning to configure this key. */
	void InitializeKey(int32 InMidiNote, bool bInIsBlackKey,
	                   UMaterialInterface* InMaterial,
	                   UMaterialInterface* InGlowMaterial,
	                   UNiagaraSystem* InStrikeEffect);

	void OnNoteOn(int32 Velocity, const FLinearColor& Color, bool bEffects = true);
	float GetPressFraction() const { return CurrentPressFraction; }
	void OnNoteOff();

	UFUNCTION(BlueprintPure, Category = "PianoViz")
	int32 GetMidiNote() const { return MidiNote; }

	UFUNCTION(BlueprintPure, Category = "PianoViz")
	bool GetIsBlackKey() const { return bIsBlackKey; }

	/** World-space top-center of this key (spawn point for falling notes). */
	FVector GetKeyTopCenter() const;

	/** 12-entry rainbow palette indexed by pitch class (C=0 … B=11). */
	static FLinearColor GetNoteColor(int32 MidiNote);

protected:
	virtual void BeginPlay() override;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "PianoViz")
	TObjectPtr<UStaticMeshComponent> KeyMesh;

	/** Thin bar sitting on the top edge of the key. Lights up (in the note's
	    colour) while pressed — this is where the note bars are emitted from. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "PianoViz")
	TObjectPtr<UStaticMeshComponent> TopGlow;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "PianoViz")
	TObjectPtr<UPointLightComponent> PressLight;

private:
	TObjectPtr<UMaterialInstanceDynamic> KeyMID;
	TObjectPtr<UMaterialInstanceDynamic> GlowMID;
	TObjectPtr<UMaterialInterface>       DefaultMaterial;
	TObjectPtr<UNiagaraSystem>           StrikeEffectSystem;

	/** Updates the absolute world transform of the top-glow bar. */
	void UpdateTopGlowTransform();

	/** The currently-playing strike effect, stopped on note-off so it can't
	    keep emitting forever if the Niagara system loops. */
	UPROPERTY(Transient)
	TObjectPtr<UNiagaraComponent>        ActiveStrikeComp;

	int32 MidiNote    = 60;
	bool  bIsBlackKey = false;

	bool  bIsPressed          = false;
	float PressElapsed        = 0.f;
	float PressAnimDuration   = 0.06f;
	float ReleaseAnimDuration = 0.12f;

	float CurrentPressFraction = 0.f;   // 0 = rest, 1 = fully pressed
	/** How far the key dips downward (−Z) when fully pressed, in cm. */
	float MaxPressDipCm = 7.f;

	/** Tunable visuals, set via ConfigureVisuals before InitializeKey. */
	float WhiteRestEmissive = 0.55f;
	float BlackRestEmissive = 0.35f;
	float PressEmissive     = 4.f;

	/** World location captured at spawn; the dip animates relative to this. */
	FVector InitialLocation = FVector::ZeroVector;

	/** Resting (un-pressed) self-illumination so keys are always visible. */
	FLinearColor BaseEmissiveColor   = FLinearColor::White;
	float        BaseEmissiveIntensity = 0.f;

	void ApplyEmissive(const FLinearColor& Color, float Intensity);
};

