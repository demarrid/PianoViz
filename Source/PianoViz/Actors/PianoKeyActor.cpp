#include "Actors/PianoKeyActor.h"
#include "PianoProfile.h"

#include "Components/PointLightComponent.h"
#include "Components/DecalComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialInterface.h"
#include "NiagaraComponent.h"
#include "NiagaraFunctionLibrary.h"
#include "NiagaraSystem.h"
#include "UObject/ConstructorHelpers.h"

// Rainbow palette, one colour per pitch class (C … B)
static const FLinearColor GNoteColors[12] =
{
	FLinearColor(1.00f, 0.18f, 0.18f),  // C  red
	FLinearColor(1.00f, 0.45f, 0.10f),  // C# orange-red
	FLinearColor(1.00f, 0.80f, 0.00f),  // D  amber
	FLinearColor(0.55f, 1.00f, 0.00f),  // D# yellow-green
	FLinearColor(0.00f, 1.00f, 0.22f),  // E  green
	FLinearColor(0.00f, 1.00f, 0.80f),  // F  cyan-green
	FLinearColor(0.00f, 0.65f, 1.00f),  // F# sky
	FLinearColor(0.00f, 0.28f, 1.00f),  // G  blue
	FLinearColor(0.42f, 0.00f, 1.00f),  // G# indigo
	FLinearColor(0.75f, 0.00f, 1.00f),  // A  violet
	FLinearColor(1.00f, 0.00f, 0.82f),  // A# magenta
	FLinearColor(1.00f, 0.00f, 0.38f),  // B  rose
};

static FLinearColor RestKeyColor(bool bBlack)
{
	return bBlack ? FLinearColor(.009f, .010f, .013f) : FLinearColor(.82f, .805f, .76f);
}

APianoKeyActor::APianoKeyActor()
{
	PrimaryActorTick.bCanEverTick = true;

	KeyMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("KeyMesh"));
	RootComponent = KeyMesh;
	KeyMesh->SetCastShadow(true);
	KeyMesh->SetReceivesDecals(true);
	KeyMesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);

	// Give every key a visible mesh by default (the engine's unit cube).
	// A 1x1x1 cube is 100cm; APianoManager scales it to real key dimensions.
	static ConstructorHelpers::FObjectFinder<UStaticMesh> CubeFinder(
		TEXT("/Engine/BasicShapes/Cube.Cube"));
	if (CubeFinder.Succeeded())
	{
		KeyMesh->SetStaticMesh(CubeFinder.Object);
	}

	// Default surface material used when the editor slots are left empty,
	// so the keyboard is always visible without any manual asset setup.
	static ConstructorHelpers::FObjectFinder<UMaterialInterface> MatFinder(
		TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
	if (MatFinder.Succeeded())
	{
		DefaultMaterial = MatFinder.Object;
	}

	// Top-edge glow bar. Uses absolute scale/location so the key's non-uniform
	// actor scale doesn't distort it — we drive its world transform directly.
	TopGlow = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("TopGlow"));
	TopGlow->SetupAttachment(RootComponent);
	TopGlow->SetCastShadow(false);
	TopGlow->SetVisibility(false);
	TopGlow->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	TopGlow->SetReceivesDecals(false);
	TopGlow->SetUsingAbsoluteScale(true);
	TopGlow->SetUsingAbsoluteLocation(true);
	if (CubeFinder.Succeeded())
	{
		TopGlow->SetStaticMesh(CubeFinder.Object);
	}

	PressLight = CreateDefaultSubobject<UPointLightComponent>(TEXT("PressLight"));
	PressLight->SetupAttachment(RootComponent);
	PressLight->SetIntensity(0.f);
	PressLight->SetAttenuationRadius(60.f);
	PressLight->SetCastShadows(false);
	PressLight->SetRelativeLocation(FVector(0.f, 0.f, -8.f));
}

void APianoKeyActor::BeginPlay()
{
	Super::BeginPlay();

	// KeyMesh is the root component, so remember where we were spawned and
	// animate the press dip relative to it (never relative to the world origin).
	InitialLocation = GetActorLocation();

	UpdateTopGlowTransform();
}

void APianoKeyActor::ConfigureVisuals(float InWhiteRestEmissive, float InBlackRestEmissive,
                                     float InPressEmissive, float InMaxPressDipCm)
{
	WhiteRestEmissive = InWhiteRestEmissive;
	BlackRestEmissive = InBlackRestEmissive;
	PressEmissive     = InPressEmissive;
	MaxPressDipCm     = InMaxPressDipCm;
}

void APianoKeyActor::InitializeKey(int32 InMidiNote, bool bInIsBlackKey,
                                   UMaterialInterface* InMaterial,
                                   UMaterialInterface* InGlowMaterial,
                                   UNiagaraSystem* InStrikeEffect)
{
	MidiNote    = InMidiNote;
	bIsBlackKey = bInIsBlackKey;

	StrikeEffectSystem = InStrikeEffect;

	// Keep the 100 cm fallback for projects that have not built the asset pack.
	const int Shape = PianoProfile::Shape(MidiNote);
	const FString MeshName = bIsBlackKey ? TEXT("SM_Sharp") : Shape == 108 ? TEXT("SM_Natural") :
		FString::Printf(TEXT("SM_Natural_%d"),Shape);
	if (auto* Body = LoadObject<UStaticMesh>(nullptr,*FString::Printf(TEXT("/Game/PianoRender/%s.%s"),*MeshName,*MeshName)))
	{
		KeyMesh->bDisallowNanite = FParse::Param(FCommandLine::Get(), TEXT("PianoCSM"));
		KeyMesh->SetStaticMesh(Body);
		if (MidiNote == 60)
			UE_LOG(LogTemp,Log,TEXT("[PianoViz] Key Nanite data=%d, fallback forced=%d"),Body->HasValidNaniteData(),KeyMesh->IsDisallowNanite());
	}
	UMaterialInterface* BaseMat = InMaterial;
	if (!BaseMat)
	{
		BaseMat = LoadObject<UMaterialInterface>(nullptr, bIsBlackKey
			? TEXT("/Game/PianoRender/M_Lacquer.M_Lacquer") : TEXT("/Game/PianoRender/M_Ivory.M_Ivory"));
	}
	if (!BaseMat) BaseMat = DefaultMaterial.Get();
	if (BaseMat)
	{
		KeyMID = UMaterialInstanceDynamic::Create(BaseMat, this);
		KeyMesh->SetMaterial(0, KeyMID);

		const FLinearColor KeyColor = RestKeyColor(bIsBlackKey);
		KeyMID->SetVectorParameterValue(TEXT("Color"), KeyColor);
		KeyMID->SetVectorParameterValue(TEXT("BaseColor"), KeyColor);
	}

	// Resting self-illumination so keys are visible regardless of scene
	// lighting: white keys glow softly white, black keys stay dark but visible.
	BaseEmissiveColor     = bIsBlackKey
		? FLinearColor(0.05f, 0.05f, 0.07f)
		: FLinearColor(0.95f, 0.95f, 0.92f);
	BaseEmissiveIntensity = bIsBlackKey ? BlackRestEmissive : WhiteRestEmissive;
	ApplyEmissive(BaseEmissiveColor, BaseEmissiveIntensity);

	// --- Top glow bar --------------------------------------------------------
	// Emissive material (falls back to the default) so the strip can glow the
	// note colour on press. It sits off (dark) at rest.
	UMaterialInterface* GlowBase = InGlowMaterial ? InGlowMaterial : DefaultMaterial.Get();
	if (GlowBase && TopGlow)
	{
		GlowMID = UMaterialInstanceDynamic::Create(GlowBase, this);
		TopGlow->SetMaterial(0, GlowMID);

		const FLinearColor NoteCol = GNoteColors[MidiNote % 12];
		// Faint resting tint so you can see where each key emits from.
		GlowMID->SetVectorParameterValue(TEXT("EmissiveColor"), NoteCol * 0.15f);
		GlowMID->SetScalarParameterValue(TEXT("EmissiveIntensity"), 0.15f);
		GlowMID->SetScalarParameterValue(TEXT("Opacity"), 1.f);
	}

	// Size the glow bar to the key's world footprint (absolute scale).
	const FVector S = GetActorScale3D();      // cube is 100 cm per unit
	const FVector2D Tail = PianoProfile::Tail(MidiNote);
	const float WidthCm = S.X * 100.f * (bIsBlackKey ? PianoProfile::Crown/PianoProfile::Base :
		(Tail.Y-Tail.X)/(PianoProfile::Pitch-PianoProfile::Gap));

	// A dark key stick under the ebony keeps the roll from showing through
	// the mortise. It follows the sharp instead of either adjacent natural.
	if (bIsBlackKey)
	{
		auto* Stick = NewObject<UStaticMeshComponent>(this);
		Stick->SetupAttachment(KeyMesh);
		Stick->SetStaticMesh(TopGlow->GetStaticMesh());
		Stick->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Stick->SetReceivesDecals(false);
		Stick->SetCastShadow(false);
		Stick->SetRelativeScale3D(FVector((PianoProfile::Socket-.3f)/PianoProfile::Base,1.9,1.018));
		Stick->SetRelativeLocation(FVector(0,-145,-.9));
		auto* Felt = UMaterialInstanceDynamic::Create(BaseMat,this);
		Felt->SetVectorParameterValue(TEXT("Color"), FLinearColor(.002f,.002f,.002f));
		Felt->SetScalarParameterValue(TEXT("Roughness"),.88f);
		Stick->SetMaterial(0,Felt);
		Stick->RegisterComponent();
	}
	
	const float GlowCm   = 3.f;               // thickness of the strip
	TopGlow->SetWorldScale3D(FVector(WidthCm / 100.f,
	                                 .005f,
	                                 GlowCm / 100.f));

	// Colour the press light per pitch class
	PressLight->SetLightColor(GNoteColors[MidiNote % 12]);
	PressLight->SetRelativeLocation(FVector(0.f, 75.f, 43.f));
	PressLight->SetAttenuationRadius(68.f);

	// Small projected inlays on C keys, attached so they travel with the dip.
	if (MidiNote % 12 == 0)
	{
		if (auto* Mat = LoadObject<UMaterialInterface>(nullptr,TEXT("/Game/PianoRender/M_Inlay.M_Inlay")))
		{
			auto* Dot = NewObject<UDecalComponent>(this);
			Dot->SetupAttachment(KeyMesh);
			Dot->SetUsingAbsoluteScale(true);
			Dot->SetRelativeLocation(FVector(0,50,-35));
			Dot->SetRelativeRotation(FRotator(0,-90,0));
			Dot->DecalSize = FVector(2,2,2);
			Dot->SetFadeScreenSize(0);
			Dot->SetDecalMaterial(Mat);
			Dot->RegisterComponent();
		}
	}
}

void APianoKeyActor::UpdateTopGlowTransform()
{
	if (!TopGlow) return;

	// Place the strip on the top edge of the key, following the press dip.
	const FVector Loc    = GetActorLocation();
	const float   HalfH  = GetActorScale3D().Z * 50.f; // cube half-height in cm
	const FVector2D Tail = PianoProfile::Tail(MidiNote);
	const float Center = bIsBlackKey ? 0.f : (Tail.X+Tail.Y)*.5f*GetActorScale3D().X*100.f/(PianoProfile::Pitch-PianoProfile::Gap);
	TopGlow->SetWorldLocationAndRotation(Loc + GetActorQuat().RotateVector(
		FVector(Center, GetActorScale3D().Y * 50.f + .35f, HalfH - 1.5f)), GetActorQuat());
}

void APianoKeyActor::ApplyEmissive(const FLinearColor& Color, float Intensity)
{
	if (!KeyMID) return;
	KeyMID->SetVectorParameterValue(TEXT("EmissiveColor"), Color);
	KeyMID->SetScalarParameterValue(TEXT("EmissiveIntensity"), Intensity);
}

void APianoKeyActor::OnNoteOn(int32 Velocity, const FLinearColor& NoteCol, bool bEffects)
{
	if (!bEffects)
	{
		if (bIsPressed) OnNoteOff();
		bIsPressed = true;
		PressElapsed = 0.f;
		return;
	}
	TopGlow->SetVisibility(true);
	if (KeyMID) KeyMID->SetVectorParameterValue(TEXT("Color"), NoteCol * .4f);
	PressLight->SetLightColor(NoteCol);
	bIsPressed    = true;
	PressElapsed  = 0.f;

	const float NormVel = FMath::Clamp(Velocity / 127.f, 0.1f, 1.f);

	// Glow in the note's colour while pressed. Any brighter and the tone curve turns it white.
	ApplyEmissive(NoteCol, PressEmissive * (.05f + NormVel * .09f));

	// Top strip lights up brightly — this is the note's emission point.
	if (GlowMID)
	{
		GlowMID->SetVectorParameterValue(TEXT("EmissiveColor"), NoteCol);
		GlowMID->SetScalarParameterValue(TEXT("EmissiveIntensity"), 6.f + NormVel * 6.f);
		GlowMID->SetScalarParameterValue(TEXT("Opacity"), 1.f);
	}

	PressLight->SetIntensity(85.f * NormVel);

	// Niagara burst at the key surface. Stop any previous burst on this key
	// first, and keep a handle so we can stop it on note-off (otherwise a
	// looping system would keep spewing particles after the key is released).
	if (StrikeEffectSystem)
	{
		if (IsValid(ActiveStrikeComp))
		{
			ActiveStrikeComp->Deactivate();
			ActiveStrikeComp = nullptr;
		}

		const FVector SpawnLoc  = GetKeyTopCenter();

		// Configure before starting and release the system once its burst expires.
		UNiagaraComponent* NComp = UNiagaraFunctionLibrary::SpawnSystemAtLocation(
			GetWorld(), StrikeEffectSystem, SpawnLoc,
			FRotator::ZeroRotator, FVector(.32f),
			/*bAutoDestroy=*/true, /*bAutoActivate=*/false,
			ENCPoolMethod::None);

		if (NComp)
		{
			NComp->SetColorParameter(TEXT("User.NoteColor"), NoteCol);
			NComp->SetFloatParameter(TEXT("User.Intensity"), NormVel);
			NComp->Activate();
			ActiveStrikeComp = NComp;
		}
	}
}

void APianoKeyActor::OnNoteOff()
{
	TopGlow->SetVisibility(false);
	if (KeyMID) KeyMID->SetVectorParameterValue(TEXT("Color"), RestKeyColor(bIsBlackKey));
	bIsPressed   = false;
	PressElapsed = 0.f;

	// Return to the resting self-illumination (NOT zero) so the key stays
	// visible after release instead of going dark.
	ApplyEmissive(BaseEmissiveColor, BaseEmissiveIntensity);

	// Dim the top strip back to its faint resting glow.
	if (GlowMID)
	{
		const FLinearColor NoteCol = GNoteColors[MidiNote % 12];
		GlowMID->SetVectorParameterValue(TEXT("EmissiveColor"), NoteCol * 0.15f);
		GlowMID->SetScalarParameterValue(TEXT("EmissiveIntensity"), 0.15f);
	}

	PressLight->SetIntensity(0.f);

	// Stop the strike effect so it stops emitting (existing particles fade out).
	if (IsValid(ActiveStrikeComp))
	{
		ActiveStrikeComp->Deactivate();
		ActiveStrikeComp = nullptr;
	}
}

void APianoKeyActor::Tick(float DeltaTime)
{
	Super::Tick(DeltaTime);

	// Animate press/release via target fraction
	const float TargetFraction = bIsPressed ? 1.f : 0.f;
	const float Speed = bIsPressed
		? (1.f / PressAnimDuration)
		: (1.f / ReleaseAnimDuration);

	CurrentPressFraction = FMath::FInterpConstantTo(
		CurrentPressFraction, TargetFraction, DeltaTime, Speed);

	// In the 2D front view a press is a small downward dip of the whole key,
	// applied as a world-location offset from the spawn position.
	const float DipZ = CurrentPressFraction * MaxPressDipCm;
	SetActorLocation(InitialLocation - GetActorRightVector() * DipZ);

	UpdateTopGlowTransform();

	PressElapsed += DeltaTime;
	if (PressElapsed >= .08f && IsValid(ActiveStrikeComp))
	{
		ActiveStrikeComp->Deactivate();
		ActiveStrikeComp = nullptr;
	}
}

FVector APianoKeyActor::GetKeyTopCenter() const
{
	const FBoxSphereBounds Bounds = KeyMesh->CalcBounds(GetActorTransform());
	return FVector(Bounds.Origin.X, Bounds.Origin.Y, Bounds.GetBox().Max.Z);
}

FLinearColor APianoKeyActor::GetNoteColor(int32 MidiNote)
{
	return GNoteColors[MidiNote % 12];
}


