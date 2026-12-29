#pragma once

#include "CoreMinimal.h"
#include "Engine/DataAsset.h"
#include "PianoVizSettings.generated.h"

/**
 * All visual/tuning parameters for the piano visualizer, stored as an
 * editor-managed asset (a file in the Content Browser).
 *
 * Workflow:
 *   1. Content Browser → Add → Miscellaneous → Data Asset → PianoVizSettings,
 *      name it e.g. "DA_PianoViz".
 *   2. Assign it to the PianoManager actor's "Settings" slot.
 *   3. Double-click the asset to edit values. Because the asset is shared
 *      content (not duplicated for Play-in-Editor), editing it WHILE PLAYING
 *      updates the view live — camera reframes instantly and the keyboard
 *      rebuilds when you change layout/visual values.
 */
UCLASS(BlueprintType)
class PIANOVIZ_API UPianoVizSettings : public UDataAsset
{
	GENERATED_BODY()

public:
	// --- Camera --------------------------------------------------------------

	/** Flat orthographic ("2D") projection. Turn off for perspective. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Camera")
	bool bUseOrthographicView = true;

	/** Horizontal world span the camera frames (cm). Smaller = piano bigger. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Camera", meta = (ClampMin = "100"))
	float ViewWidthCm = 1210.f;

	/** Camera height above the floor (cm). Higher = keyboard lower in frame. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Camera")
	float CameraHeightCm = 330.f;

	/** Downward tilt (deg). A little tilt reveals the keys' 3D extrusion. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Camera", meta = (ClampMin = "0", ClampMax = "80"))
	float CameraTiltDeg = 12.f;

	/** How far in front of the keyboard the camera sits (cm). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Camera")
	float CameraDistanceCm = 1500.f;

	/** Field of view used when orthographic is off. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Camera", meta = (ClampMin = "10", ClampMax = "120"))
	float PerspectiveFOV = 55.f;

	// --- Layout --------------------------------------------------------------

	/** World-space X of the keyboard centre. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Layout")
	float KeyboardOriginX = 0.f;

	/** White key width (cm). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Layout", meta = (ClampMin = "1"))
	float WhiteKeyWidth = 22.1f;

	/** Gap between white keys (cm). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Layout", meta = (ClampMin = "0"))
	float KeyGap = 1.4f;

	/** White key height / Z extent (cm). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Layout", meta = (ClampMin = "1"))
	float WhiteKeyHeight = 90.f;

	/** White key depth / Y extent (cm). Bigger = chunkier 3D extrusion. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Layout", meta = (ClampMin = "1"))
	float WhiteKeyDepth = 28.f;

	/** Black key width (cm). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Layout", meta = (ClampMin = "1"))
	float BlackKeyWidth = 10.25f;

	/** Black key depth / Y extent (cm). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Layout", meta = (ClampMin = "1"))
	float BlackKeyDepth = 14.f;

	/** Black key height as a fraction of the white key height (0–1). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Layout", meta = (ClampMin = "0.1", ClampMax = "1"))
	float BlackKeyHeightFrac = 0.65f;

	// --- Lighting / background ----------------------------------------------

	/** Spawn the dedicated 2D key/fill lighting. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Lighting")
	bool bSpawnDefaultLighting = true;

	/** Hide the level's sky/fog for a clean app-like backdrop. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Lighting")
	bool bClean2DBackground = true;

	/** Intensity of the main key light. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Lighting", meta = (ClampMin = "0"))
	float KeyLightIntensity = 7.f;

	/** Intensity of the fill light. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Lighting", meta = (ClampMin = "0"))
	float FillLightIntensity = 2.f;

	// --- Key visuals ---------------------------------------------------------

	/** Resting self-illumination of white keys (always-visible glow). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Key Visuals", meta = (ClampMin = "0"))
	float WhiteKeyRestEmissive = 0.55f;

	/** Resting self-illumination of black keys. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Key Visuals", meta = (ClampMin = "0"))
	float BlackKeyRestEmissive = 0.35f;

	/** Base emissive intensity when a key is pressed (velocity adds on top). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Key Visuals", meta = (ClampMin = "0"))
	float PressEmissive = 4.f;

	/** How far a key dips down (cm) when pressed. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Key Visuals", meta = (ClampMin = "0"))
	float MaxPressDipCm = 7.f;

	/**
	 * Force the key body to use the built-in opaque material. Turn OFF only if
	 * you have assigned your own OPAQUE key materials — leaving it on avoids the
	 * "see-through" look you get from a translucent material.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Key Visuals")
	bool bForceOpaqueKeyBody = true;

	// --- Input ---------------------------------------------------------------

	/** Let the computer keyboard play notes (A W S E D F T G Y H U J K row). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Input")
	bool bEnableKeyboardInput = true;

	// --- Tempo grid ----------------------------------------------------------

	/** Draw horizontal beat/measure grid lines that scroll with the notes. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Tempo Grid")
	bool bShowTempoGrid = true;

	/** Beats per measure (every Nth line is drawn brighter as a bar line). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Tempo Grid", meta = (ClampMin = "1", ClampMax = "16"))
	int32 BeatsPerMeasure = 4;

	/** Tempo (BPM) used for the grid spacing during free play. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Tempo Grid", meta = (ClampMin = "20", ClampMax = "300"))
	float FreePlayBPM = 120.f;
};
