#include "Actors/PianoManager.h"
#include "PianoProfile.h"

#include "Actors/FallingNoteActor.h"
#include "Actors/PianoKeyActor.h"
#include "Camera/CameraComponent.h"
#include "Camera/CameraTypes.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/MidiInputComponent.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "Components/SkyAtmosphereComponent.h"
#include "Components/VolumetricCloudComponent.h"
#include "Engine/Engine.h"
#include "RenderUtils.h"
#include "UnrealClient.h"
#include "Components/SkyLightComponent.h"
#include "Engine/DirectionalLight.h"
#include "Engine/SkyLight.h"
#include "Components/SceneComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/PlayerController.h"
#include "InputCoreTypes.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialInterface.h"
#include "Misc/Crc.h"
#include "VisionSettings.h"
#include "Subsystems/NoteManagerSubsystem.h"
#include "UObject/ConstructorHelpers.h"

// MIDI range of a standard 88-key piano
static constexpr int32 FirstMidi = 21;  // A0
static constexpr int32 LastMidi  = 108; // C8

APianoManager::APianoManager()
{
	// Tick so camera framing can be tuned live during Play.
	PrimaryActorTick.bCanEverTick = true;

	Camera = CreateDefaultSubobject<UCameraComponent>(TEXT("Camera"));
	RootComponent = Camera;

	MidiInput = CreateDefaultSubobject<UMidiInputComponent>(TEXT("MidiInput"));

	// Default to AFallingNoteActor
	FallingNoteClass = AFallingNoteActor::StaticClass();
}

void APianoManager::BeginPlay()
{
	Super::BeginPlay();

	ApplySettings();
	const TCHAR* Args = FCommandLine::Get();
	bCascadeShadows = FParse::Param(Args,TEXT("PianoCSM"));
	if (bCascadeShadows)
		IConsoleManager::Get().FindConsoleVariable(TEXT("r.Shadow.Virtual.Enable"))->Set(0,ECVF_SetByCode);

	FString Mode;
	FParse::Value(Args,TEXT("PianoRender="),Mode);
	auto* Session = GetNoteManager();
	if (Mode.IsEmpty() && Session && Session->Studio.Lighting >= 0) SetRenderMode(Session->Studio.Lighting);
	else SetRenderMode(Mode.Equals(TEXT("ReSTIR"),ESearchCase::IgnoreCase) ? Reservoirs :
		Mode.Equals(TEXT("SSGI"),ESearchCase::IgnoreCase) ? ScreenGI :
		Mode.Equals(TEXT("SSAO"),ESearchCase::IgnoreCase) ? ScreenAO : Studio);
	bSkyView = FParse::Param(Args,TEXT("PianoSky")) || (Session && Session->Studio.Sky>=0 ? Session->Studio.Sky==1 : !bClean2DBackground);
#if !UE_BUILD_SHIPPING
	if (FParse::Param(Args,TEXT("RenderOffscreen")) && FParse::Param(Args,TEXT("PianoDiagnostic"))) DiagnosticFrame = 0;
	if (FParse::Param(Args,TEXT("RenderOffscreen")) && FParse::Param(Args,TEXT("PianoTour"))) TourFrame = 0;
#endif
	if (!NoteBarMaterial || NoteBarMaterial->GetPathName().StartsWith(TEXT("/Game/M_FallingNote.")))
		NoteBarMaterial = LoadObject<UMaterialInterface>(nullptr,TEXT("/Game/PianoRender/M_LightRibbon.M_LightRibbon"));
	RebuildKeyboard();   // spawns keys + lighting + background
	SetupCamera();

	// Tell the note manager about our assets
	if (UNoteManagerSubsystem* NM = GetNoteManager())
	{
		if (!FallingNoteClass) FallingNoteClass = AFallingNoteActor::StaticClass();
		UE_LOG(LogTemp,Log,TEXT("[Vision] Notes %s / %s"),*GetNameSafe(FallingNoteClass.Get()),*GetNameSafe(NoteBarMaterial));
		NM->SetNoteBarMaterial(NoteBarMaterial);
		NM->SetFallingNoteClass(FallingNoteClass);
		NM->SetLiveTempo(FreePlayBPM, BeatsPerMeasure);
		SyncRollView();
	}
}

// ---------------------------------------------------------------------------
// Settings asset → members
// ---------------------------------------------------------------------------

void APianoManager::ApplySettings()
{
	if (!Settings) return;

	bUseOrthographicView = Settings->bUseOrthographicView;
	ViewWidthCm          = Settings->ViewWidthCm;
	CameraHeightCm       = Settings->CameraHeightCm;
	CameraTiltDeg        = Settings->CameraTiltDeg;
	CameraDistanceCm     = Settings->CameraDistanceCm;
	PerspectiveFOV       = Settings->PerspectiveFOV;

	KeyboardOriginX      = Settings->KeyboardOriginX;
	WhiteKeyWidth        = Settings->WhiteKeyWidth;
	KeyGap               = Settings->KeyGap;
	WhiteKeyHeight       = Settings->WhiteKeyHeight;
	WhiteKeyDepth        = Settings->WhiteKeyDepth;
	BlackKeyWidth        = Settings->BlackKeyWidth;
	BlackKeyDepth        = Settings->BlackKeyDepth;
	BlackKeyHeightFrac   = Settings->BlackKeyHeightFrac;

	bSpawnDefaultLighting = Settings->bSpawnDefaultLighting;
	bClean2DBackground    = Settings->bClean2DBackground;
	KeyLightIntensity     = Settings->KeyLightIntensity;
	FillLightIntensity    = Settings->FillLightIntensity;

	WhiteKeyRestEmissive = Settings->WhiteKeyRestEmissive;
	BlackKeyRestEmissive = Settings->BlackKeyRestEmissive;
	PressEmissive        = Settings->PressEmissive;
	MaxPressDipCm        = Settings->MaxPressDipCm;
	bForceOpaqueKeyBody  = Settings->bForceOpaqueKeyBody;

	bEnableKeyboardInput = Settings->bEnableKeyboardInput;

	bShowTempoGrid       = Settings->bShowTempoGrid;
	BeatsPerMeasure      = Settings->BeatsPerMeasure;
	FreePlayBPM          = Settings->FreePlayBPM;
}

uint32 APianoManager::ComputeLayoutHash() const
{
	// Hash everything that requires a rebuild when changed (NOT the camera —
	// that is applied live every frame). FCrc on the raw float bits is fine.
	const float Vals[] = {
		KeyboardOriginX, WhiteKeyWidth, KeyGap, WhiteKeyHeight, WhiteKeyDepth,
		BlackKeyWidth, BlackKeyDepth, BlackKeyHeightFrac,
		bSpawnDefaultLighting ? 1.f : 0.f, bClean2DBackground ? 1.f : 0.f,
		KeyLightIntensity, FillLightIntensity,
		WhiteKeyRestEmissive, BlackKeyRestEmissive, PressEmissive, MaxPressDipCm,
		bForceOpaqueKeyBody ? 1.f : 0.f,
		bShowTempoGrid ? 1.f : 0.f, (float)BeatsPerMeasure, FreePlayBPM,
	};
	return FCrc::MemCrc32(Vals, sizeof(Vals));
}

void APianoManager::RebuildKeyboard()
{
	// Clear anything we previously spawned.
	for (APianoKeyActor* K : SpawnedKeys)
	{
		if (K) K->Destroy();
	}
	SpawnedKeys.Reset();

	for (AActor* L : SpawnedLights)
	{
		if (L) L->Destroy();
	}
	SpawnedLights.Reset();

	for (UStaticMeshComponent* G : GridLines)
	{
		if (G) G->DestroyComponent();
	}
	GridLines.Reset();

	SpawnPianoKeys();
	SetupEnvironment();
	EnsureSceneLighting();
	BuildTempoGrid();
	SetSkyView(bSkyView);

	bLayoutHashValid = true;
	LastLayoutHash   = ComputeLayoutHash();
}

void APianoManager::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);

	// Pull the latest values from the settings asset so live edits (made while
	// playing) take effect this frame.
	ApplySettings();

	// If any layout/lighting/visual value changed, rebuild the scene.
	const uint32 Hash = ComputeLayoutHash();
	if (!bLayoutHashValid || Hash != LastLayoutHash)
	{
		RebuildKeyboard();
	}

	// Computer-keyboard testing input.
	if (bEnableKeyboardInput)
	{
		PollKeyboardInput();
	}

	UpdateRendering();

	// Notes and beat lines read the same clock, once, right here.
	if (UNoteManagerSubsystem* NM = GetNoteManager())
	{
		SyncRollView();
		NM->UpdateRoll();
	}
	UpdateTempoGrid();

	if (bUseOrthographicView || bLiveCameraTuning || bSkyView) SetupCamera();
}

// ---------------------------------------------------------------------------
// Key spawning
// ---------------------------------------------------------------------------

bool APianoManager::IsBlackKeyMidi(int32 MidiNote)
{
	static const bool Black[12] =
		{ false,true,false,true,false,false,true,false,true,false,true,false };
	return Black[((MidiNote % 12) + 12) % 12];
}

int32 APianoManager::CountWhiteKeysBefore(int32 MidiNote)
{
	int32 Count = 0;
	for (int32 n = FirstMidi; n < MidiNote; ++n)
	{
		if (!IsBlackKeyMidi(n)) ++Count;
	}
	return Count;
}

void APianoManager::SpawnPianoKeys()
{
	UWorld* World = GetWorld();
	if (!World) return;

	UNoteManagerSubsystem* NM = GetNoteManager();

	// Tilt the whole key bed around X. A common playing plane keeps raised
	// accidentals aligned with the cutouts throughout their travel.
	const float Pitch = WhiteKeyWidth + KeyGap;
	
	const float WH = WhiteKeyHeight * 1.22f;
	const float WD = WhiteKeyDepth;
	const float BD = BlackKeyDepth;
	const float BW = BlackKeyWidth;
	const float BH = WH * BlackKeyHeightFrac;
	const FQuat Bed(FVector::ForwardVector, FMath::DegreesToRadians(21.f));
	const float Travel = FMath::Min(MaxPressDipCm, 5.f);
	const float BlackFront = (WD + BD) * .5f - 1.f;
	const float BackZ = WH - (BD - 1.f) * FMath::Tan(FMath::DegreesToRadians(21.f));

	const int32 TotalWhite = CountWhiteKeysBefore(LastMidi + 1); // 52
	const float HalfWidth  = TotalWhite * Pitch * 0.5f;

	// A continuous dark lining below full travel keeps the bright lane
	// guides from appearing between naturals and through the rear slots.
	if (KeyBed) KeyBed->DestroyComponent();
	KeyBed = NewObject<UStaticMeshComponent>(this);
	KeyBed->SetStaticMesh(LoadObject<UStaticMesh>(nullptr,TEXT("/Engine/BasicShapes/Cube.Cube")));
	KeyBed->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	KeyBed->SetCastShadow(false);
	KeyBed->SetReceivesDecals(false);
	KeyBed->RegisterComponent();
	const float LiningDepth = WD + Travel + 2.f;
	const float LiningEnd = WH + (LiningDepth-.5f)*FMath::Tan(FMath::DegreesToRadians(21.f));
	KeyBed->SetWorldScale3D(FVector((2*HalfWidth-KeyGap)/100.f,.01f,LiningEnd/100.f));
	KeyBed->SetWorldLocationAndRotation(Bed.RotateVector(FVector(
		KeyboardOriginX-KeyGap*.5f,WD-LiningDepth,LiningEnd*.5f)),Bed);
	if (auto* Mat = KeyBed->CreateDynamicMaterialInstance(0))
		Mat->SetVectorParameterValue(TEXT("Color"),FLinearColor(.006f,.004f,.003f));

	int32 WhiteIndex   = 0;
	int32 SpawnedCount = 0;
	float LastWhiteX   = KeyboardOriginX - HalfWidth;

	for (int32 Note = FirstMidi; Note <= LastMidi; ++Note)
	{
		const bool bBlack = IsBlackKeyMidi(Note);

		FVector Location;
		FVector Scale;

		if (!bBlack)
		{
			const float X = (KeyboardOriginX - HalfWidth)
			                + WhiteIndex * Pitch + WhiteKeyWidth * 0.5f;
			Location = FVector(X, 0.f, WH * 0.5f);
			Scale    = FVector(WhiteKeyWidth / 100.f, WD / 100.f, WH / 100.f);
			LastWhiteX = X;
			++WhiteIndex;
		}
		else
		{
			const float X = LastWhiteX + Pitch * (.5f + PianoProfile::Offset(Note)/PianoProfile::Pitch);
			Location = FVector(X, BlackFront, BackZ - BH * 0.5f);
			Scale    = FVector(BW / 100.f, BD / 100.f, BH / 100.f);
		}

		Location = Bed.RotateVector(Location + FVector(0, WD * .5f, 0));
		FTransform SpawnTransform(Bed, Location, Scale);
		APianoKeyActor* Key = World->SpawnActorDeferred<APianoKeyActor>(
			APianoKeyActor::StaticClass(), SpawnTransform);

		if (Key)
		{
			
			Key->ConfigureVisuals(
				0.f, 0.f,
				PressEmissive, Travel);

			// Force the opaque built-in material for the body unless the user
			// explicitly opts into their own (opaque) key materials.
			UMaterialInterface* BodyMat = bForceOpaqueKeyBody
				? nullptr
				: (bBlack ? BlackKeyMaterial : WhiteKeyMaterial);

			Key->InitializeKey(
				Note,
				bBlack,
				BodyMat,
				NoteBarMaterial,   // emissive material for the top glow strip
				nullptr); // The note actor renders the strike at the key surface.

			Key->FinishSpawning(SpawnTransform);

			if (NM) NM->RegisterKeyActor(Note, Key);
			SpawnedKeys.Add(Key);
			++SpawnedCount;
		}
	}

	UE_LOG(LogTemp, Log,
	       TEXT("[Vision] Spawned %d keys (tilted). Width X[%.0f..%.0f], top at Z=%.0f."),
	       SpawnedCount, KeyboardOriginX - HalfWidth, KeyboardOriginX + HalfWidth, WH);
}

// ---------------------------------------------------------------------------
// Camera
// ---------------------------------------------------------------------------

FVector2f APianoManager::Framing() const
{
	const float Full = CountWhiteKeysBefore(LastMidi + 1) * (WhiteKeyWidth + KeyGap) - KeyGap;
	const float Center = KeyboardOriginX - KeyGap*.5f;
	const auto* NM = GetNoteManager();
	if (!NM || bSkyView || !bUseOrthographicView || !NM->Look.Zoom) return {Center, Full};
	const bool Fit = NM->Look.Zoom == 1;
	if (Fit && (NM->GetMode() != EVisionMode::Playback || NM->Highest < NM->Lowest)) return {Center,Full};
	const auto* Low = NM->GetKeyActor(Fit ? NM->Lowest : 48);
	const auto* High = NM->GetKeyActor(Fit ? NM->Highest : 83);
	if (!Low || !High) return {Center,Full};
	const float A = Low->GetActorLocation().X, B = High->GetActorLocation().X;
	const float Width = FMath::Clamp(B-A+WhiteKeyWidth*5.f,.58f*Full,Full);
	const float Pan = .5f*(Full-Width);
	return {FMath::Clamp((A+B)*.5f,Center-Pan,Center+Pan),Width};
}

void APianoManager::SetupCamera()
{
	APlayerController* PC = GetWorld()->GetFirstPlayerController();
	if (!PC) return;
	int32 W = 0, H = 0;
	PC->GetViewportSize(W, H);
	if (W <= 0 || H <= 0) return;

	// Fit the outer edges of A0 and C8 and pin Z=0 to the bottom pixel.
	const FVector2f Frame = Framing();
	const float Width = Frame.Y;
	const float Center = Frame.X;
	const float Height = bUseOrthographicView ? .5f * Width * H / W : CameraHeightCm;
	const float EyeHeight = bSkyView ? WhiteKeyHeight * .45f : Height;
	const FVector CamPos(Center, CameraDistanceCm, EyeHeight);
	Camera->SetWorldLocationAndRotation(CamPos, FRotator((bUseOrthographicView || bSkyView) ? 0.f : -CameraTiltDeg, -90.f, 0.f));
	Camera->bConstrainAspectRatio = false;
	Camera->bOverrideAspectRatioAxisConstraint = true;
	Camera->AspectRatioAxisConstraint = EAspectRatioAxisConstraint::AspectRatio_MaintainXFOV;
	auto& PP = Camera->PostProcessSettings;
	PP.bOverride_AutoExposureMethod = PP.bOverride_AutoExposureBias = true;
	PP.AutoExposureMethod = AEM_Manual;
	PP.AutoExposureBias = 0.f;
	PP.bOverride_AutoExposureApplyPhysicalCameraExposure = true;
	PP.AutoExposureApplyPhysicalCameraExposure = false;
	PP.bOverride_VignetteIntensity = true;
	PP.VignetteIntensity = 0.f;
	PP.bOverride_MotionBlurAmount = true;
	PP.MotionBlurAmount = 0.f;
	PP.bOverride_DynamicGlobalIlluminationMethod = true;
	PP.DynamicGlobalIlluminationMethod = RenderMode == ScreenGI ? EDynamicGlobalIlluminationMethod::ScreenSpace :
		RenderMode == ScreenAO ? EDynamicGlobalIlluminationMethod::None : EDynamicGlobalIlluminationMethod::Lumen;
	PP.bOverride_ReflectionMethod = true;
	PP.ReflectionMethod = RenderMode >= ScreenGI ? EReflectionMethod::ScreenSpace : EReflectionMethod::Lumen;
	PP.bOverride_LumenRayLightingMode = true;
	PP.LumenRayLightingMode = ELumenRayLightingModeOverride::HitLightingForReflections;
	PP.bOverride_AmbientOcclusionIntensity = PP.bOverride_AmbientOcclusionRadius = true;
	PP.AmbientOcclusionIntensity = .85f;
	PP.AmbientOcclusionRadius = 28.f;
	PP.bOverride_ScreenSpaceReflectionQuality = true;
	PP.ScreenSpaceReflectionQuality = 80.f;
	PP.bOverride_BloomIntensity = true;
	const auto* NM = GetNoteManager();
	PP.BloomIntensity = NM ? NM->Look.Bloom : .23f;

	if (bSkyView)
	{
		// Shift the lens, keeping vertical note lanes parallel and the horizon below the keys.
		const float Distance = FMath::Max(1.f,CameraDistanceCm-WhiteKeyDepth*.5f);
		LensShift = 1.f - 2.f*EyeHeight*W/(Width*H);
		Camera->SetProjectionMode(ECameraProjectionMode::Perspective);
		Camera->SetFieldOfView(2.f*FMath::RadiansToDegrees(FMath::Atan(.5f*Width/Distance)));
	}
	else if (bUseOrthographicView)
	{
		Camera->SetProjectionMode(ECameraProjectionMode::Orthographic);
		Camera->SetOrthoWidth(Width);
		Camera->SetOrthoNearClipPlane(-2000.f);
		Camera->SetOrthoFarClipPlane(5000.f);
	}
	else
	{
		Camera->SetProjectionMode(ECameraProjectionMode::Perspective);
		Camera->SetFieldOfView(PerspectiveFOV);
	}

	if (PC->GetViewTarget() != this) PC->SetViewTargetWithBlend(this, 0.f);
}

// ---------------------------------------------------------------------------
// Lighting
// ---------------------------------------------------------------------------

void APianoManager::EnsureSceneLighting()
{
	if (!bSpawnDefaultLighting) return;

	UWorld* World = GetWorld();
	if (!World) return;

	// Key light aimed at the camera-facing (+Y) side of the keys, slightly from
	// above, so the upright key faces read clearly in the flat 2D view.
	if (ADirectionalLight* KeyLight = World->SpawnActor<ADirectionalLight>(
			FVector(0.f, 0.f, 800.f), FRotator(-28.f, -82.f, 0.f)))
	{
		KeyLight->SetMobility(EComponentMobility::Movable);
		if (UDirectionalLightComponent* C = Cast<UDirectionalLightComponent>(KeyLight->GetLightComponent()))
		{
			C->SetIntensity(KeyLightIntensity * .54f);
			C->SetLightColor(FLinearColor(1.f, 0.99f, 0.97f));
			C->SetCastShadows(true);
			C->SetLightSourceAngle(7.f);
			C->SetAtmosphereSunLight(true);
			C->SetDynamicShadowCascades(4);
			C->SetCastRaytracedShadows(!bCascadeShadows && RenderMode < ScreenGI && IsRayTracingEnabled()
				? ECastRayTracedShadow::Enabled : ECastRayTracedShadow::Disabled);
			C->SetSamplesPerPixel(5);
			C->SetDynamicShadowDistanceMovableLight(4000.f);
			C->SetShadowBias(.38f);
			// Unique, highest priority so it wins the forward-shading slot
			// outright (silences the "competing directional lights" warning).
			C->ForwardShadingPriority = 100;
			C->MarkRenderStateDirty();
		}
		SpawnedLights.Add(KeyLight);
	}

	// Soft fill from the other side so nothing reads as flat/translucent.
	if (ADirectionalLight* Fill = World->SpawnActor<ADirectionalLight>(
			FVector(0.f, 0.f, 800.f), FRotator(42.f, -112.f, 0.f)))
	{
		Fill->SetMobility(EComponentMobility::Movable);
		if (UDirectionalLightComponent* C = Cast<UDirectionalLightComponent>(Fill->GetLightComponent()))
		{
			C->SetIntensity(FillLightIntensity * 1.12f);
			C->SetLightColor(FLinearColor(0.8f, 0.85f, 1.f));
			C->SetCastShadows(true);
			C->SetLightSourceAngle(21.f);
			C->SetAtmosphereSunLight(false);
			C->SetCastRaytracedShadows(ECastRayTracedShadow::Disabled);
			C->SetDynamicShadowDistanceMovableLight(4000.f);
			C->SetDynamicShadowCascades(4);
			C->ForwardShadingPriority = 50; // distinct, below the key light
			C->MarkRenderStateDirty();
		}
		SpawnedLights.Add(Fill);
	}

	UE_LOG(LogTemp, Log, TEXT("[Vision] Spawned key and fill lights."));
}

// ---------------------------------------------------------------------------
// Render paths share the keyboard and MIDI state. Only the main light uses
// traced shadows. The opposing light keeps its virtual (or cascaded) map.
// ---------------------------------------------------------------------------

void APianoManager::SetRenderMode(int32 Requested)
{
	const bool RayTracing = IsRayTracingEnabled();
	RenderMode = Requested == Reservoirs && !RayTracing ? ScreenGI : Requested;
	auto* Gather = IConsoleManager::Get().FindConsoleVariable(TEXT("r.Lumen.FinalGatherMethod"));
	if (Gather) Gather->Set(RenderMode == Reservoirs ? 2 : 1, ECVF_SetByCode);
	for (AActor* Light : SpawnedLights)
	{
		if (auto* Sun = Light->FindComponentByClass<UDirectionalLightComponent>())
			if (Sun->ForwardShadingPriority == 100)
				Sun->SetCastRaytracedShadows(!bCascadeShadows && RenderMode < ScreenGI && RayTracing
					? ECastRayTracedShadow::Enabled : ECastRayTracedShadow::Disabled);
	}
	const TCHAR* Names[] = {TEXT("Lumen"), TEXT("Lumen ReSTIR"), TEXT("SSGI + SSR"), TEXT("SSAO + SSR")};
	const FString Label = FString::Printf(TEXT("%s  /  %s"),Names[RenderMode],bCascadeShadows ? TEXT("CSM") : TEXT("VSM"));
	UE_LOG(LogTemp,Log,TEXT("[Vision] %s, hardware RT available=%d, gather=%d"),*Label,RayTracing,Gather ? Gather->GetInt() : -1);
	if (GEngine && SpawnedLights.Num()) GEngine->AddOnScreenDebugMessage(7788,2.f,FColor::White,Label);
}

void APianoManager::SetupEnvironment()
{
	if (!bSpawnDefaultLighting) return;
	// Use the authored environment for real-time sky reflections. Replace only
	// the level sun, otherwise it would double the keyboard's directional light.
	for (TActorIterator<ADirectionalLight> It(GetWorld()); It; ++It)
		It->SetActorHiddenInGame(true);

	for (TActorIterator<AActor> It(GetWorld()); It; ++It)
	{
		if (auto* Fog = It->FindComponentByClass<UExponentialHeightFogComponent>())
		{
			Fog->SetFogDensity(.006f);
			Fog->SetVolumetricFog(true);
			Fog->SetVolumetricFogDistance(12000.f);
			Fog->SetVolumetricFogStartDistance(1700.f);
		}
		if (auto* Sky = It->FindComponentByClass<USkyLightComponent>())
		{
			Sky->SetMobility(EComponentMobility::Movable);
			Sky->SetIntensity(.45f);
			Sky->SetRealTimeCapture(true);
		}
	}
}

void APianoManager::SetSkyView(bool Enabled)
{
	bSkyView = Enabled;
	if (Backdrop) Backdrop->SetVisibility(!Enabled);
	SetupCamera();
}

void APianoManager::CalcCamera(float DeltaTime, FMinimalViewInfo& OutResult)
{
	Super::CalcCamera(DeltaTime,OutResult);
	if (bSkyView) OutResult.OffCenterProjectionOffset.Y = LensShift;
}

void APianoManager::ChangeLighting(int32 Mode)
{
	SetRenderMode(Mode);
	SetupCamera();
	if (auto* NM = GetNoteManager()) { NM->Studio.Lighting = RenderMode; NM->QueueSave(); }
}

void APianoManager::ToggleSky()
{
	SetSkyView(!bSkyView);
	if (auto* NM = GetNoteManager()) { NM->Studio.Sky = int32(bSkyView); NM->QueueSave(); }
}

void APianoManager::UpdateRendering()
{
	if (auto* PC = GetWorld()->GetFirstPlayerController())
	{
		if (PC->WasInputKeyJustPressed(EKeys::F6))
		{
			ChangeLighting((RenderMode+1)%NumModes);
		}
		if (PC->WasInputKeyJustPressed(EKeys::F7)) ToggleSky();
		PollTransportKeys(PC);
	}
#if !UE_BUILD_SHIPPING
	if (TourFrame >= 0) UpdateTour();
	// Offscreen regression run only. Exercise both overlapping bars and releases
	// using the normal event path without a MIDI file or external MIDI output.
	if (DiagnosticFrame < 0) return;
	++DiagnosticFrame;
	auto* Notes = GetNoteManager();
	if (!Notes) return;
	if (DiagnosticFrame == 60)
		for (int Note : {39,55,60,61,76}) Notes->HandleNoteOn(Note,80);
	if (DiagnosticFrame == 86) Notes->HandleNoteOff(61);
	if (DiagnosticFrame == 92) Notes->HandleNoteOn(61,95);
	if (DiagnosticFrame == 105 && GEngine && !Notes->InRenderedScene())
	{
		GEngine->Exec(GetWorld(), TEXT("r.ProfileGPU.ShowUI 0"));
		GEngine->Exec(GetWorld(), TEXT("ProfileGPU"));
	}
	if (DiagnosticFrame == 118)
	{
		for (TActorIterator<AFallingNoteActor> It(GetWorld()); It; ++It)
			if (!It->IsHidden()) UE_LOG(LogTemp,Log,TEXT("[Vision] Ribbon %d %s"),It->GetMidiNote(),*It->GetActorTransform().ToString());
	}
	if (DiagnosticFrame == 130)
		for (int Note : {39,55,60,61,76}) Notes->HandleNoteOff(Note);
	if (DiagnosticFrame == 190) SetSkyView(!bSkyView);
	if (DiagnosticFrame == 45 || DiagnosticFrame == 118 || DiagnosticFrame == 240)
	{
		const FString Name = FString::Printf(TEXT("Piano_%d_%s_%d.png"),RenderMode,
			bCascadeShadows ? TEXT("CSM") : TEXT("VSM"),DiagnosticFrame);
		if (Notes->InRenderedScene())
			FScreenshotRequest::RequestScreenshot(FString::Printf(TEXT("Recital_%d_%d.png"), Notes->Look.Scene, DiagnosticFrame),true,false);
		else FScreenshotRequest::RequestScreenshot(Name,false,false);
	}
	if (DiagnosticFrame == 255) FPlatformMisc::RequestExit(false);
#endif
}

// ---------------------------------------------------------------------------
// Tempo grid — horizontal beat/measure lines that scroll with the notes
// ---------------------------------------------------------------------------

void APianoManager::BuildTempoGrid()
{
	

	UWorld* World = GetWorld();
	if (!World) return;

	UStaticMesh* Cube = LoadObject<UStaticMesh>(
		nullptr, TEXT("/Engine/BasicShapes/Cube.Cube"));
	if (!Cube) return;

	UMaterialInterface* GridMat = LoadObject<UMaterialInterface>(
		nullptr, TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));

	const float ViewHeight = CountWhiteKeysBefore(LastMidi + 1) * (WhiteKeyWidth + KeyGap) * 2.f;

	GridBottomZ = SpawnedKeys.IsEmpty() ? WhiteKeyHeight : SpawnedKeys[0]->GetKeyTopCenter().Z;

	const float KeyboardWidth = CountWhiteKeysBefore(109) * (WhiteKeyWidth + KeyGap);
	const float GridY = -60.f; // sit behind the notes (which are at Y≈0)

	// The backing panel stays fixed while the beat lines move in front of it.
	if (Backdrop) Backdrop->DestroyComponent();
	Backdrop = NewObject<UStaticMeshComponent>(this);
	Backdrop->SetStaticMesh(Cube);
	Backdrop->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Backdrop->SetCastShadow(false);
	Backdrop->RegisterComponent();
	Backdrop->SetWorldScale3D(FVector(KeyboardWidth / 90.f, .02f, ViewHeight / 90.f));
	Backdrop->SetWorldLocation(FVector(KeyboardOriginX, GridY - 5.f, ViewHeight * .5f));
	if (auto* Roll = LoadObject<UMaterialInterface>(nullptr,TEXT("/Game/PianoRender/M_Roll.M_Roll")))
	{
		auto* Mat = Backdrop->CreateDynamicMaterialInstance(0, Roll);
		Mat->SetVectorParameterValue(TEXT("Layout"), FLinearColor(KeyboardOriginX - KeyboardWidth*.5f - KeyGap*.5f,
			GridBottomZ, WhiteKeyWidth + KeyGap));
		Mat->SetScalarParameterValue(TEXT("Strength"), bShowTempoGrid ? 1.f : 0.f);
		bGridVisible = bShowTempoGrid;
	}

	GridRoles.Reset();
	if (!bShowTempoGrid) return;

	// Enough for every beat on screen in any sensible tempo. UpdateTempoGrid places them.
	for (int32 i = 0; i < 64; ++i)
	{
		UStaticMeshComponent* Line = NewObject<UStaticMeshComponent>(this);
		if (!Line) continue;
		Line->SetupAttachment(RootComponent);
		// Absolute transform so the lines stay in world space and don't follow
		// the camera (which is the root component).
		Line->SetUsingAbsoluteLocation(true);
		Line->SetUsingAbsoluteRotation(true);
		Line->SetUsingAbsoluteScale(true);
		Line->RegisterComponent();
		Line->SetStaticMesh(Cube);
		Line->SetCastShadow(false);
		Line->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Line->SetReceivesDecals(false);

		Line->SetWorldLocation(FVector(KeyboardOriginX, GridY, GridBottomZ));
		Line->SetVisibility(false);

		if (GridMat)
		{
			UMaterialInstanceDynamic* MID = UMaterialInstanceDynamic::Create(GridMat, this);
			Line->SetMaterial(0, MID);
		}

		GridLines.Add(Line);
		GridRoles.Add(0);
	}

	UE_LOG(LogTemp, Log, TEXT("[Vision] Tempo grid: %d lines."), GridLines.Num());
}

void APianoManager::SyncRollView()
{
	UNoteManagerSubsystem* NM = GetNoteManager();
	int32 W = 0, H = 0;
	if (APlayerController* PC = GetWorld()->GetFirstPlayerController()) PC->GetViewportSize(W, H);
	const FVector2f Frame = Framing();
	const float Width = Frame.Y;
	// SetupCamera fits the keyboard to the width, so the aspect ratio gives the height.
	const float Top = W > 0 && H > 0 ? Width * H / W : Width;
	if (NM) NM->SetRollView(GridBottomZ, FMath::Max(Top, GridBottomZ + 100.f) + 10.f, Frame.X - Width * .5f);
}

void APianoManager::UpdateTempoGrid()
{
	const UNoteManagerSubsystem* NM = GetNoteManager();
	if (GridLines.IsEmpty() || !NM) return;
	if (Backdrop && bGridVisible != NM->Look.bGrid)
	{
		bGridVisible = NM->Look.bGrid;
		if (auto* Mat = Cast<UMaterialInstanceDynamic>(Backdrop->GetMaterial(0)))
			Mat->SetScalarParameterValue(TEXT("Strength"), bGridVisible ? 1.f : 0.f);
	}

	const float KeyboardWidth = CountWhiteKeysBefore(109) * (WhiteKeyWidth + KeyGap);
	TArray<UNoteManagerSubsystem::FRollLine> Lines;
	if (!bSkyView) NM->GetRollLines(Lines);
	for (int32 i = 0; i < GridLines.Num(); ++i)
	{
		UStaticMeshComponent* Line = GridLines[i];
		if (!Line) continue;
		const uint8 Kind = !Lines.IsValidIndex(i) ? 0 : Lines[i].bBar ? 2 : 1;
		if (Kind != GridRoles[i])
		{
			GridRoles[i] = Kind;
			Line->SetVisibility(Kind != 0);
			if (Kind)
			{
				Line->SetWorldScale3D(FVector(KeyboardWidth / 100.f, 2.f / 100.f, (Kind == 2 ? 2.f : 1.25f) / 100.f));
				if (auto* MID = Cast<UMaterialInstanceDynamic>(Line->GetMaterial(0)))
					MID->SetVectorParameterValue(TEXT("Color"), Kind == 2 ? FLinearColor(.085f, .106f, .142f) : FLinearColor(.026f, .036f, .055f));
			}
		}
		if (Kind) Line->SetWorldLocation(FVector(KeyboardOriginX, -60.f, NM->GetRollPoint(Lines[i].Seconds).Z));
	}
}

// ---------------------------------------------------------------------------
// Transport keys
// ---------------------------------------------------------------------------

void APianoManager::PollTransportKeys(APlayerController* PC)
{
	UNoteManagerSubsystem* NM = GetNoteManager();
	if (!NM || NM->IsRecording() || NM->bTyping) return;
	const auto Pressed = [PC](const FKey& Key) { return PC->WasInputKeyJustPressed(Key); };
	if (Pressed(EKeys::SpaceBar)) NM->TogglePlayback();
	if (Pressed(EKeys::Up)) NM->StepTempo(1);
	if (Pressed(EKeys::Down)) NM->StepTempo(-1);
	if (Pressed(EKeys::N) && !NM->InRenderedScene())
	{
		bool& Shown = NM->bCinema ? NM->Look.bScoreLine : NM->Look.bSheet;
		Shown = !Shown;
		NM->QueueSave();
	}
	if (Pressed(EKeys::LeftBracket)) NM->SetLoopPoint(false);
	if (Pressed(EKeys::RightBracket)) NM->SetLoopPoint(true);
	if (Pressed(EKeys::R)) NM->ToggleLoop();
	if (Pressed(EKeys::P)) { NM->Look.Practice = NM->Look.Practice ? 0 : 1; NM->ApplyPreferences(); }
	if (Pressed(EKeys::H) && (NM->bCinema ? NM->Look.bScoreLine : NM->Look.bSheet)) { NM->Look.Analysis = (NM->Look.Analysis + 1) % 4; NM->QueueSave(); }
	if (Pressed(EKeys::Backslash)) NM->ClearLoop();
	if (Pressed(EKeys::Z) || Pressed(EKeys::X))
	{
		NM->Look.Octave = FMath::Clamp(NM->Look.Octave + (Pressed(EKeys::X) ? 1.f : -1.f),1.f,6.f);
		NM->QueueSave();
	}
	const FKey Presets[] = {EKeys::One, EKeys::Two, EKeys::Three, EKeys::Four, EKeys::Five, EKeys::Six};
	for (int32 I=0; I<UE_ARRAY_COUNT(Presets); ++I) if (Pressed(Presets[I]))
	{
		NM->Look = FPianoPreferences::Factory(I);
		NM->ApplyPreferences();
	}
	if (Pressed(EKeys::B)) NM->SetMLPlayback(!NM->UsesML());
	if (Pressed(EKeys::M) && !NM->InRenderedScene()) NM->CycleNoteView();
	// Only playback has a timeline to move along.
	if (NM->GetMode() != EVisionMode::Playback) return;
	if (Pressed(EKeys::Left)) NM->Seek(NM->GetPosition() - 5.);
	if (Pressed(EKeys::Right)) NM->Seek(NM->GetPosition() + 5.);
	if (Pressed(EKeys::Home)) NM->Seek(0.);
}

#if !UE_BUILD_SHIPPING
void APianoManager::UpdateTour()
{
	UNoteManagerSubsystem* NM = GetNoteManager();
	// Wait for -ProbeScore to finish loading.
	if (!NM || !NM->HasPerformance()) return;
	static TArray<FString> Times;
	if (TourFrame == 0)
	{
		FString List;
		FParse::Value(FCommandLine::Get(), TEXT("TourTimes="), List, false);
		List.ParseIntoArray(Times, TEXT(","));
	}
	constexpr int32 Warm = 60, Each = 90;
	const int32 Step = (TourFrame - Warm) / Each, Frame = (TourFrame - Warm) % Each;
	++TourFrame;
	if (TourFrame <= Warm) return;
	const auto Shot = [](const FString& Name) { FScreenshotRequest::RequestScreenshot(Name, true, false); };
	const auto Report = [&](const TCHAR* What)
	{
		TArray<UNoteManagerSubsystem::FRollLine> Lines;
		NM->GetRollLines(Lines);
		UE_LOG(LogTemp, Log, TEXT("[PianoTour] %s at %.4f of %.4f, beat %.4f, rate %.2f, playing %d, lines %d, first %.4f, ML %d, sheet %d"),
			What, NM->GetPosition(), NM->GetDuration(), NM->GetCurrentBeat(), NM->GetPlaybackRate(), NM->IsPlayingBack(), Lines.Num(), Lines.IsEmpty() ? -1.f : Lines[0].Seconds, NM->UsesML(), int32(NM->GetSheet().size()));
		for (TActorIterator<AFallingNoteActor> It(GetWorld()); It; ++It)
			if (!It->IsHidden() && Lines.Num()) UE_LOG(LogTemp, Verbose, TEXT("[PianoTour] bar %d %s"), It->GetMidiNote(), *It->GetActorLocation().ToString());
	};
	if (Step >= Times.Num())
	{
		FPlatformMisc::RequestExit(false);
		return;
	}
	const FString& Item = Times[Step];
	if (Frame == 1)
	{
		// "12.5" seeks, "r12.5" shows notes as played, "p12.5" keeps playing, "s0.5" changes speed on the way.
		const TCHAR Kind = Item[0];
		const bool bPlain = FChar::IsDigit(Kind);
		const double Value = FCString::Atod(bPlain ? *Item : *Item + 1);
		if (Kind == 'l')
		{
			NM->StopPlayback();
			for (int32 Note : {48, 60, 64}) NM->HandleNoteOn(Note, 90);
		}
		else if (Kind == 'x')
		{
			const bool bBefore = NM->UsesML();
			const bool bPaused = !NM->IsPlayingBack();
			const float Beat = NM->GetCurrentBeat();
			NM->SetMLPlayback(!bBefore);
			ensureAlways(NM->UsesML() != bBefore);
			if (bPaused && NM->GetMode() == EVisionMode::Playback && NM->GetPosition() > 0 && NM->GetPosition() < NM->GetDuration())
				ensureAlways(!NM->IsPlayingBack() && FMath::IsNearlyEqual(Beat, NM->GetCurrentBeat(), .0001f));
		}
		else if (Kind == 't')
		{
			// Exercise a real recorder take, including the playback-to-record transition.
			NM->StartRecording();
			const bool bBefore = NM->UsesML();
			NM->SetMLPlayback(!bBefore);
			ensureAlways(!NM->IsPlayingBack() && NM->UsesML() == bBefore);
			for (int32 Note : {48, 60, 64}) NM->HandleNoteOn(Note, 90);
		}
		else if (Kind == 's') NM->StepTempo(FMath::RoundToInt32((Value - NM->GetPlaybackRate()) * 20));
		else
		{
			if (Kind != 'p') NM->PausePlayback();
			NM->Look.bReveal = Kind == 'r';
			NM->Seek(Value);
			if (Kind == 'p') NM->StartPlayback();
		}
		Report(*Item);
	}
	if (Item[0] == 't' && Frame == 55)
	{
		for (int32 Note : {48, 60, 64}) NM->HandleNoteOff(Note);
		NM->StopRecording();
		NM->LoadLastRecording();
		ensureAlways(NM->GetRecordingBuffer().Num() == 6);
		NM->Seek(.25);
	}
	if (Item[0] == 'l' && Frame == 30) for (int32 Note : {48, 60, 64}) NM->HandleNoteOff(Note);
	if (Frame == 70)
	{
		Report(TEXT("shot"));
		const bool bModes = Times.Contains(TEXT("x"));
		Shot(FString::Printf(TEXT("%s_%d.png"), bModes ? TEXT("PlaybackModes") : TEXT("Tour"), Step));
	}
}
#endif

// ---------------------------------------------------------------------------
// Computer-keyboard testing input
// ---------------------------------------------------------------------------

void APianoManager::PollKeyboardInput()
{
	APlayerController* PC = GetWorld() ? GetWorld()->GetFirstPlayerController() : nullptr;
	UNoteManagerSubsystem* NM = GetNoteManager();
	if (!PC || !NM) return;

	// One octave laid out like a virtual piano, starting at middle C (60).
	struct FKeyNote { FKey Key; int32 Offset; };
	static const FKeyNote Map[] = {
		{ EKeys::A, 0 },  { EKeys::W, 1 },  { EKeys::S, 2 },  { EKeys::E, 3 },
		{ EKeys::D, 4 },  { EKeys::F, 5 },  { EKeys::T, 6 },  { EKeys::G, 7 },
		{ EKeys::Y, 8 },  { EKeys::H, 9 },  { EKeys::U, 10 }, { EKeys::J, 11 },
		{ EKeys::K, 12 }, { EKeys::O, 13 }, { EKeys::L, 14 },
	};
	const int32 BaseNote = 12*(1+FMath::RoundToInt(NM->Look.Octave));
	const bool Blocked = NM->bTyping || !NM->Look.bKeys || PC->IsInputKeyDown(EKeys::LeftControl) ||
		PC->IsInputKeyDown(EKeys::RightControl) || PC->IsInputKeyDown(EKeys::LeftAlt) || PC->IsInputKeyDown(EKeys::RightAlt);

	for (const FKeyNote& KN : Map)
	{
		const int32 Note = BaseNote + KN.Offset;
		// H belongs to the visible score except during recording.
		const bool bAnalysisKey = KN.Key == EKeys::H && !NM->IsRecording() && (NM->bCinema ? NM->Look.bScoreLine : NM->Look.bSheet);
		if (!Blocked && !bAnalysisKey && PC->WasInputKeyJustPressed(KN.Key) && !KeyboardHeldNotes.Contains(KN.Offset))
		{
			KeyboardHeldNotes.Add(KN.Offset,Note);
			UE_LOG(LogTemp, Log, TEXT("[Vision] Keyboard on %d"),Note);
			NM->HandleNoteOn(Note, FMath::RoundToInt(NM->Look.TypingTouch));
		}
		else if ((Blocked || !PC->IsInputKeyDown(KN.Key)) && KeyboardHeldNotes.Contains(KN.Offset))
		{
			const int32 Released = KeyboardHeldNotes.FindAndRemoveChecked(KN.Offset);
			UE_LOG(LogTemp, Log, TEXT("[Vision] Keyboard off %d"),Released);
			NM->HandleNoteOff(Released);
		}
	}
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

UNoteManagerSubsystem* APianoManager::GetNoteManager() const
{
	if (const UWorld* W = GetWorld())
	{
		if (const UGameInstance* GI = W->GetGameInstance())
		{
			return GI->GetSubsystem<UNoteManagerSubsystem>();
		}
	}
	return nullptr;
}


