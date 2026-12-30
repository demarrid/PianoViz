#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "PianoVizTypes.h"
#include "PianoManager.generated.h"

class UCameraComponent;
class UMidiInputComponent;
class UNoteManagerSubsystem;
class APianoKeyActor;
class AFallingNoteActor;
class UNiagaraSystem;
class UPianoVizSettings;

/**
 * The main level actor. Place exactly one in your level.
 *
 * Responsibilities:
 *  – Spawns 88 APianoKeyActor instances in the correct physical layout
 *  – Hosts UMidiInputComponent
 *  – Provides the default camera view
 *  – Exposes assignable material / Niagara / note-bar class slots
 */
UCLASS()
class PIANOVIZ_API APianoManager : public AActor
{
	GENERATED_BODY()

public:
	APianoManager();

	virtual void BeginPlay() override;
	virtual void CalcCamera(float DeltaTime, FMinimalViewInfo& OutResult) override;
	virtual void Tick(float DeltaSeconds) override;

protected:
	// -----------------------------------------------------------------------
	// Components
	// -----------------------------------------------------------------------

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "PianoViz")
	TObjectPtr<UCameraComponent> Camera;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "PianoViz")
	TObjectPtr<UMidiInputComponent> MidiInput;

	/**
	 * Optional settings asset. When assigned, ALL of the tunable values below
	 * are driven by this asset instead of the actor's own defaults. Editing the
	 * asset while playing updates the view live (camera reframes, keyboard
	 * rebuilds). Create one via Content Browser → Add → Data Asset →
	 * PianoVizSettings.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "PianoViz")
	TObjectPtr<UPianoVizSettings> Settings;

	// -----------------------------------------------------------------------
	// Assets — assign in the editor via the Details panel
	// -----------------------------------------------------------------------

	/** PBR ivory material for white keys. Needs EmissiveColor + EmissiveIntensity params. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "PianoViz|Materials")
	TObjectPtr<UMaterialInterface> WhiteKeyMaterial;

	/** PBR ebony material for black keys. Same parameter contract as WhiteKeyMaterial. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "PianoViz|Materials")
	TObjectPtr<UMaterialInterface> BlackKeyMaterial;

	/**
	 * Emissive material for falling note bars.
	 * Needs: EmissiveColor (vec3), EmissiveIntensity (scalar), Opacity (scalar).
	 */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "PianoViz|Materials")
	TObjectPtr<UMaterialInterface> NoteBarMaterial;

	/** Niagara system spawned at the key surface on each note-on. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "PianoViz|Effects")
	TObjectPtr<UNiagaraSystem> KeyStrikeEffect;

	/** The C++ (or Blueprint) class to spawn for note bars. Defaults to AFallingNoteActor. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "PianoViz|Classes")
	TSubclassOf<AFallingNoteActor> FallingNoteClass;

	// -----------------------------------------------------------------------
	// Layout tweaks
	// -----------------------------------------------------------------------

	/** World-space X origin of the leftmost key. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "PianoViz|Layout")
	float KeyboardOriginX = 0.f;

	/** White key width in cm (pitch = KeyWidth + KeyGap). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "PianoViz|Layout")
	float WhiteKeyWidth = 22.1f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "PianoViz|Layout")
	float KeyGap = 1.4f;

	/** Visible height (Z) of a white key in the 2D front view, in cm. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "PianoViz|Layout")
	float WhiteKeyHeight = 90.f;

	/** White key depth (Y) — bigger gives chunkier 3D extrusion. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "PianoViz|Layout")
	float WhiteKeyDepth = 28.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "PianoViz|Layout")
	float BlackKeyWidth = 10.25f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "PianoViz|Layout")
	float BlackKeyDepth = 14.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "PianoViz|Layout")
	float BlackKeyHeightFrac = 0.65f;

	// -----------------------------------------------------------------------
	// Camera — Synthesia-style 2D framing (tweak live in the Details panel)
	// -----------------------------------------------------------------------

	/** Use a flat orthographic ("2D") projection. Turn off for a perspective view. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "PianoViz|Camera")
	bool bUseOrthographicView = true;

	/** Horizontal world span the camera frames, in cm (orthographic width).
	    Smaller = the keyboard fills more of the screen. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "PianoViz|Camera")
	float ViewWidthCm = 1210.f;

	/** Camera height above the floor, in cm. Higher = keyboard sits lower in frame. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "PianoViz|Camera")
	float CameraHeightCm = 330.f;

	/** Downward tilt of the camera, in degrees. A little tilt reveals the 3D
	    extrusion of the keys; 0 = perfectly flat head-on. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "PianoViz|Camera")
	float CameraTiltDeg = 12.f;

	/** How far in front of the keyboard the camera sits, in cm. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "PianoViz|Camera")
	float CameraDistanceCm = 1500.f;

	/** Field of view used when bUseOrthographicView is false. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "PianoViz|Camera")
	float PerspectiveFOV = 55.f;

	/**
	 * When true, the camera framing re-applies every frame from the values
	 * above. This lets you tweak the PianoViz|Camera sliders WHILE PLAYING
	 * (select this actor in the World Outliner during Play) and see the view
	 * update live. Turn off once you're happy with the framing.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "PianoViz|Camera")
	bool bLiveCameraTuning = true;

	/** Spawn dedicated lighting so the front faces of the keys read clearly. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "PianoViz|Lighting")
	bool bSpawnDefaultLighting = true;

	/** Hide the level's sky/fog so the background is a clean, app-like backdrop. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "PianoViz|Lighting")
	bool bClean2DBackground = true;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "PianoViz|Lighting")
	float KeyLightIntensity = 7.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "PianoViz|Lighting")
	float FillLightIntensity = 2.f;

	// -----------------------------------------------------------------------
	// Key visuals
	// -----------------------------------------------------------------------

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "PianoViz|Key Visuals")
	float WhiteKeyRestEmissive = 0.55f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "PianoViz|Key Visuals")
	float BlackKeyRestEmissive = 0.35f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "PianoViz|Key Visuals")
	float PressEmissive = 4.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "PianoViz|Key Visuals")
	float MaxPressDipCm = 7.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "PianoViz|Key Visuals")
	bool bForceOpaqueKeyBody = true;

	// -----------------------------------------------------------------------
	// Input
	// -----------------------------------------------------------------------

	/** Allow the computer keyboard (A W S E D F T G Y H U J K) to play notes. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "PianoViz|Input")
	bool bEnableKeyboardInput = true;

	// -----------------------------------------------------------------------
	// Tempo grid
	// -----------------------------------------------------------------------

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "PianoViz|Tempo Grid")
	bool bShowTempoGrid = true;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "PianoViz|Tempo Grid")
	int32 BeatsPerMeasure = 4;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "PianoViz|Tempo Grid")
	float FreePlayBPM = 120.f;

private:
	/** Copy values from the Settings asset (if assigned) into our members. */
	void ApplySettings();

	/** Destroy any existing key actors and (re)spawn the full keyboard. */
	void RebuildKeyboard();

	/** A fingerprint of the layout/visual values; used to detect live edits. */
	uint32 ComputeLayoutHash() const;

	void SpawnPianoKeys();
	void SetupCamera();
	void EnsureSceneLighting();
	void SetupEnvironment();
	void SetRenderMode(int32 Requested);
	void SetSkyView(bool Enabled);
	void UpdateRendering();
	enum { Studio, Reservoirs, ScreenGI, ScreenAO, NumModes };
	int32 RenderMode = Studio;
	bool bSkyView = false;
	bool bGridVisible = true;
public:
	bool IsSkyView() const { return bSkyView; }
	int32 LightingMode() const { return RenderMode; }
	void ToggleSky();
	void ChangeLighting(int32 Mode);
private:
	bool bCascadeShadows = false;
	float LensShift = 0.f;
#if !UE_BUILD_SHIPPING
	int32 DiagnosticFrame = -1;
	/** Offscreen check of playback. Each step seeks, waits and takes a screenshot. */
	int32 TourFrame = -1;
	void UpdateTour();
#endif
	UNoteManagerSubsystem* GetNoteManager() const;

	// Tempo grid
	void BuildTempoGrid();
	void UpdateTempoGrid();
	void SyncRollView();
	void PollTransportKeys(class APlayerController* PC);

	// Computer-keyboard testing input
	void PollKeyboardInput();

	static bool IsBlackKeyMidi(int32 MidiNote);
	static int32 CountWhiteKeysBefore(int32 MidiNote);

	/** Spawned key actors, tracked so we can rebuild on a live layout change. */
	UPROPERTY(Transient)
	TArray<TObjectPtr<APianoKeyActor>> SpawnedKeys;

	/** Lighting actors we spawned, tracked so a rebuild can clear them. */
	UPROPERTY(Transient)
	TArray<TObjectPtr<AActor>> SpawnedLights;

	/** Horizontal tempo-grid line meshes. */
	UPROPERTY(Transient)
	TArray<TObjectPtr<UStaticMeshComponent>> GridLines;

	/** Z of the strike line, where every note meets the keyboard. */
	float GridBottomZ = 0.f;
	/** What each line currently shows: 0 hidden, 1 beat, 2 bar. */
	TArray<uint8> GridRoles;
	UPROPERTY(Transient)
	TObjectPtr<UStaticMeshComponent> Backdrop;

	UPROPERTY(Transient)
	TObjectPtr<UStaticMeshComponent> KeyBed;

	/** Last layout fingerprint applied; -1 forces an initial build. */
	uint32 LastLayoutHash = 0;
	bool   bLayoutHashValid = false;

	/** Per-key down-state for computer-keyboard polling. */
	TMap<int32,int32> KeyboardHeldNotes;
	FVector2f Framing() const;
};
