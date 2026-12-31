#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "PianoVizTypes.h"
#include "FallingNoteActor.generated.h"

class UStaticMeshComponent;
class UMaterialInstanceDynamic;

/**
 * A coloured emissive bar representing a single note.
 *
 * The actor only draws. UNoteManagerSubsystem works out where each bar is from the
 * clock it shares with the beat lines: live bars rise from the keyboard, playback
 * bars fall to it. Bars are reused, so a seek does not have to spawn a screenful.
 */
UCLASS()
class PIANOVIZ_API AFallingNoteActor : public AActor
{
	GENERATED_BODY()

public:
	AFallingNoteActor();

	/**
	 * Take over a note.
	 * @param InMidiNote   MIDI pitch
	 * @param InKeyboardZ  World Z of the key surface
	 * @param InKeyX       World X centre of the key
	 * @param InKeyWidth   Key width in cm (drives bar X scale)
	 * @param InColor      Colour of the bar, its light and its sparks
	 * @param InMaterial   Emissive material to instance
	 */
	void Assign(int32 InMidiNote, float InKeyboardZ, float InKeyX, float InKeyWidth,
	            const FLinearColor& InColor, UMaterialInterface* InMaterial);

	/**
	 * Draw the bar between two heights.
	 * @param Struck    Seconds since the key went down, negative before that
	 * @param Released  Seconds since the key came up, negative before that
	 */
	void Place(float BottomZ, float TopZ, float Struck, float Released, bool bSparks, bool bBounce, bool bRibbon, float SparkLevel, float Tail, float Entrance);

	/** Hide until the next Assign. */
	void Retire();

	UFUNCTION(BlueprintPure, Category = "PianoViz")
	int32 GetMidiNote() const { return MidiNote; }

protected:
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "PianoViz")
	TObjectPtr<UStaticMeshComponent> BarMesh;

private:
	void SyncBounce();

	UPROPERTY()
	TObjectPtr<UStaticMeshComponent> Strike;
	UPROPERTY(Transient)
	TObjectPtr<UMaterialInstanceDynamic> StrikeMID;
	UPROPERTY()
	TObjectPtr<UStaticMeshComponent> Bounce;
	UPROPERTY(Transient)
	TObjectPtr<UMaterialInstanceDynamic> BounceMID;
	UPROPERTY(Transient)
	TObjectPtr<UMaterialInstanceDynamic> BarMID;

	int32 MidiNote  = 60;
	float KeyX      = 0.f;
	float KeyWidth  = 22.f; // cm
	float BarDepth  = .1f;  // cm (fixed depth of the bar)
};
