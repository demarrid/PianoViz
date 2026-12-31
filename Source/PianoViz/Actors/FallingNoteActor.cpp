#include "Actors/FallingNoteActor.h"

#include "Actors/PianoKeyActor.h"
#include "Components/StaticMeshComponent.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Engine/StaticMesh.h"
#include "UObject/ConstructorHelpers.h"

AFallingNoteActor::AFallingNoteActor()
{
	PrimaryActorTick.bCanEverTick = false;

	BarMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("BarMesh"));
	RootComponent = BarMesh;
	BarMesh->SetCastShadow(false);
	BarMesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);

	// Default 100x100x100 cm cube — scale is set per note in Init*
	static ConstructorHelpers::FObjectFinder<UStaticMesh> CubeMesh(
		TEXT("/Engine/BasicShapes/Cube.Cube"));
	if (CubeMesh.Succeeded())
	{
		BarMesh->SetStaticMesh(CubeMesh.Object);
		Bounce = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("DiffuseRibbon"));
		Bounce->SetupAttachment(BarMesh);
		Bounce->SetAbsolute(true,true,true);
		Bounce->SetStaticMesh(CubeMesh.Object);
		Bounce->SetCastShadow(false);
		Bounce->SetVisibleInRayTracing(false);
		Bounce->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Bounce->SetVisibility(false);
		Strike = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Strike"));
		Strike->SetupAttachment(BarMesh);
		Strike->SetAbsolute(true,true,true);
		Strike->SetStaticMesh(CubeMesh.Object);
		Strike->SetCastShadow(false);
		Strike->SetVisibleInRayTracing(false);
		Strike->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Strike->SetVisibility(false);
	}
}

void AFallingNoteActor::Assign(int32 InMidiNote, float InKeyboardZ, float InKeyX, float InKeyWidth,
                               const FLinearColor& InColor, UMaterialInterface* InMaterial)
{
	MidiNote = InMidiNote;
	KeyX     = InKeyX;
	KeyWidth = InKeyWidth;

	if (!BarMID)
	{
		if (InMaterial && InMaterial->GetName() == TEXT("M_LightRibbon"))
			InMaterial = LoadObject<UMaterialInterface>(nullptr,TEXT("/Game/PianoRender/M_Note.M_Note"));
		if (!InMaterial) InMaterial = BarMesh->GetMaterial(0);
		if (InMaterial)
		{
			BarMID = UMaterialInstanceDynamic::Create(InMaterial, this);
			BarMesh->SetMaterial(0, BarMID);
		}
		if (auto* Mat = LoadObject<UMaterialInterface>(nullptr,TEXT("/Game/PianoRender/M_Strike.M_Strike")))
			StrikeMID = Strike->CreateDynamicMaterialInstance(0, Mat);
		if (Bounce && !FParse::Param(FCommandLine::Get(),TEXT("NoRibbonBounce")))
			if (auto* Mat = LoadObject<UMaterialInterface>(nullptr,TEXT("/Game/PianoRender/M_RibbonBounce.M_RibbonBounce")))
				BounceMID = Bounce->CreateDynamicMaterialInstance(0, Mat);
	}
	if (BarMID)
	{
		BarMID->SetVectorParameterValue(TEXT("Tint"), InColor);
		BarMID->SetVectorParameterValue(TEXT("Color"), InColor);
		BarMID->SetVectorParameterValue(TEXT("EmissiveColor"), InColor);
		BarMID->SetScalarParameterValue(TEXT("EmissiveIntensity"), 4.f);
		BarMID->SetScalarParameterValue(TEXT("Opacity"), .84f);
		BarMID->SetScalarParameterValue(TEXT("Strength"), 1.f);
	}
	if (StrikeMID)
	{
		Strike->SetWorldLocation(FVector(KeyX,25.f,InKeyboardZ+90.f));
		Strike->SetWorldScale3D(FVector(1.8f,.001f,1.8f));
		StrikeMID->SetVectorParameterValue(TEXT("Layout"),FLinearColor(KeyX,InKeyboardZ,MidiNote));
		StrikeMID->SetVectorParameterValue(TEXT("Tint"), InColor);
	}
	if (BounceMID)
	{
		BounceMID->SetVectorParameterValue(TEXT("Radiance"), InColor * .12f);
		BounceMID->SetScalarParameterValue(TEXT("RibbonWidth"), KeyWidth * .85f);
		BounceMID->SetScalarParameterValue(TEXT("Opacity"), 1.f);
	}
	SetActorHiddenInGame(false);
}

void AFallingNoteActor::Place(float BottomZ, float TopZ, float Struck, float Released, bool bSparks, bool bBounce, bool bRibbon, float SparkLevel, float Tail, float Entrance)
{
	const float Height = TopZ - BottomZ;
	const bool bBar = bRibbon && Height > .5f;
	BarMesh->SetVisibility(bBar);
	if (Bounce) Bounce->SetVisibility(bBounce && bBar && BounceMID != nullptr);
	if (bBar)
	{
		// The bar is a little narrower than its key. Pitch sets the depth so neighbours never fight.
		SetActorLocation(FVector(KeyX, MidiNote * .1f, (BottomZ + TopZ) * .5f));
		const float Open = Entrance * FMath::SmoothStep(0.f, KeyWidth * .65f, Height);
		if (BarMID) BarMID->SetScalarParameterValue(TEXT("Strength"), Open);
		if (BounceMID) BounceMID->SetScalarParameterValue(TEXT("Opacity"), Open);
		SetActorScale3D(FVector(KeyWidth * .85f * (.62f + .38f*Open) / 100.f, BarDepth / 100.f, Height / 100.f));
		SyncBounce();
	}

	// Sparks belong to the strike. They end shortly after the key comes up.
	const float Glow = !bSparks || Struck < 0.f ? 0.f : 1.f - FMath::Max(Released, 0.f) / Tail;
	Strike->SetVisibility(StrikeMID && Glow > 0.f);
	if (StrikeMID && Glow > 0.f)
	{
		StrikeMID->SetScalarParameterValue(TEXT("Phase"), Struck);
		StrikeMID->SetScalarParameterValue(TEXT("Strength"), FMath::Min(Glow, 1.f) * SparkLevel);
	}
}

void AFallingNoteActor::Retire()
{
	SetActorHiddenInGame(true);
}

void AFallingNoteActor::SyncBounce()
{
	const FVector P = GetActorLocation();
	const float Height = GetActorScale3D().Z * 100.f;
	if (BarMID)
	{
		BarMID->SetVectorParameterValue(TEXT("Layout"),FLinearColor(KeyX,P.Z,Height*.5f));
		BarMID->SetScalarParameterValue(TEXT("Phase"),GetActorScale3D().X*50.f);
	}
	if (!BounceMID) return;
	// The receiver sits just in front of the backing board and behind the grid.
	Bounce->SetWorldLocation(FVector(P.X,-62.f,P.Z));
	Bounce->SetWorldScale3D(FVector((KeyWidth+300.f)/100.f,.001f,(Height+300.f)/100.f));
	BounceMID->SetVectorParameterValue(TEXT("SourceData"), FLinearColor(P.X,P.Z,.5f*Height));
}
