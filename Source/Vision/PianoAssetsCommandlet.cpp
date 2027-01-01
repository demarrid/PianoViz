#include "PianoAssetsCommandlet.h"
#include "PianoProfile.h"
#include "VisionPaths.h"

UPianoAssetsCommandlet::UPianoAssetsCommandlet()
{
	IsClient = IsServer = false;
	IsEditor = true;
	LogToConsole = true;
}

#if WITH_EDITOR
#include "AssetRegistry/AssetRegistryModule.h"
#include "Engine/StaticMesh.h"
#include "Engine/SubsurfaceProfile.h"
#include "Engine/Texture2D.h"
#include "Materials/Material.h"
#include "Materials/MaterialExpressionAdd.h"
#include "Materials/MaterialExpressionCustom.h"
#include "Materials/MaterialExpressionComponentMask.h"
#include "Materials/MaterialExpressionWorldPosition.h"
#include "Materials/MaterialExpressionMultiply.h"
#include "Materials/MaterialExpressionScalarParameter.h"
#include "Materials/MaterialExpressionTextureSample.h"
#include "Materials/MaterialExpressionVectorParameter.h"
#include "MeshDescriptionBuilder.h"
#include "StaticMeshAttributes.h"
#include "UObject/SavePackage.h"

namespace PianoAssets
{
template<class T> T* Create(const TCHAR* Name)
{
	auto* Package = CreatePackage(*(FString(TEXT("/Game/PianoRender/")) + Name));
	Package->FullyLoad();
	return NewObject<T>(Package, Name, RF_Public | RF_Standalone);
}

bool Save(UObject* Asset)
{
	UPackage* Package = Asset->GetPackage();
	FAssetRegistryModule::AssetCreated(Asset);
	const FString Path = FPackageName::LongPackageNameToFilename(Package->GetName(), FPackageName::GetAssetPackageExtension());
	FSavePackageArgs Args;
	Args.TopLevelFlags = RF_Public | RF_Standalone;
	return UPackage::SavePackage(Package, Asset, *Path, Args);
}

// Project the six faces onto a rounded box. Generate bevels in physical space,
// then normalize to the existing actor's 100 cm cube convention.
UStaticMesh* MakeKey(bool Black, int Note = 108)
{
	const FString Name = Black ? TEXT("SM_Sharp") : Note == 108 ? TEXT("SM_Natural") :
		FString::Printf(TEXT("SM_Natural_%d"), Note);
	auto* Mesh = Create<UStaticMesh>(*Name);
	Mesh->InitResources();
	Mesh->SetLightingGuid();
	Mesh->GetStaticMaterials().Add(FStaticMaterial(nullptr, TEXT("Body"), TEXT("Body")));
	auto& Source = Mesh->AddSourceModel();
	Source.BuildSettings.bRecomputeNormals = false;
	Source.BuildSettings.bGenerateLightmapUVs = false;
	Mesh->GetNaniteSettings().bEnabled = true;
	Mesh->GetNaniteSettings().FallbackRelativeError = 0.f;
	FMeshDescription Desc;
	FStaticMeshAttributes(Desc).Register();
	FMeshDescriptionBuilder Builder;
	Builder.SetMeshDescription(&Desc);
	Builder.SetNumUVLayers(1);
	const auto Group = Builder.AppendPolygonGroup(TEXT("Body"));
	const FVector Extent = Black ? FVector(PianoProfile::Base*.5,7,35.685) : FVector((PianoProfile::Pitch-PianoProfile::Gap)*.5,14,54.9);
	const double Radius = .66;
	const FVector Core = Extent - FVector(Radius);
	constexpr int Steps = 8, N = Steps * 2 + 2;
	// Extrude each white key as a single solid. Inset the two caps and roll
	// their edges into the side walls, including the inside of each notch.
	if (!Black)
	{
		const FVector2D Tail = PianoProfile::Tail(Note);
		const double W = Extent.X, H = Extent.Z, D = Extent.Y;
		const double Cut = H - 2.*H*.65 - PianoProfile::Rise*FMath::Tan(FMath::DegreesToRadians(21.)) - PianoProfile::ShoulderClearance;
		TArray<FVector2D> Outline = {{-W,-H},{W,-H}};
		if (Tail.Y < W-.001) { Outline.Add({W,Cut}); Outline.Add({Tail.Y,Cut}); }
		Outline.Add({Tail.Y,H});
		Outline.Add({Tail.X,H});
		if (Tail.X > -W+.001) { Outline.Add({Tail.X,Cut}); Outline.Add({-W,Cut}); }
		const int Count = Outline.Num();
		auto Vertex = [&](FVector2D P, double Y, FVector Normal)
		{
			auto Id = Builder.AppendInstance(Builder.AppendVertex(FVector(P.X,Y,P.Y)/Extent*50.));
			Builder.SetInstanceNormal(Id,(Normal*Extent).GetSafeNormal());
			Builder.SetInstanceUV(Id,FVector2D(.5+P.X/(2*W),.5-P.Y/(2*H)+Y*.001));
			return Id;
		};
		auto Out = [&](int I)
		{
			const FVector2D Edge = (Outline[(I+1)%Count]-Outline[I]).GetSafeNormal();
			return FVector2D(Edge.Y,-Edge.X);
		};
		auto Corner = [&](int I,double Inset)
		{
			return Outline[I] - Inset*(Out(I)+Out((I+Count-1)%Count));
		};
		const double R = .38;
		for (int I=0; I<Count; ++I)
		{
			const int J = (I+1)%Count;
			const FVector Side(Out(I).X,0,Out(I).Y);
			auto A = Vertex(Outline[I],-D+R,Side);
			auto B = Vertex(Outline[J],-D+R,Side);
			for (int K=0; K<=5; ++K)
			{
				const double Angle = .5*PI*K/5.;
				const double Inset = R*(1.-FMath::Cos(Angle));
				const double Y = D-R+R*FMath::Sin(Angle);
				const FVector Normal = Side*FMath::Cos(Angle)+FVector::RightVector*FMath::Sin(Angle);
				auto C = Vertex(Corner(I,Inset),Y,Normal);
				auto E = Vertex(Corner(J,Inset),Y,Normal);
				Builder.AppendTriangle(A,E,C,Group);
				Builder.AppendTriangle(A,B,E,Group);
				A=C; B=E;
			}
			const FVector2D Pivot((Tail.X+Tail.Y)*.5,Cut-2.);
			Builder.AppendTriangle(Vertex(Pivot,D,FVector::RightVector),A,B,Group);
			const FVector Back = -FVector::RightVector;
			Builder.AppendTriangle(Vertex(Pivot,-D+R,Back),Vertex(Outline[J],-D+R,Back),Vertex(Outline[I],-D+R,Back),Group);
		}
	}
	else
	for (int Axis = 0; Axis < 3; ++Axis)
	for (int Side : {-1,1})
	{
		const int U = (Axis+1)%3, V = (Axis+2)%3;
		auto Coord = [&](int A, int I)
		{
			return I <= Steps ? -Extent[A] + Radius*I/Steps : Extent[A] - Radius*(N-1-I)/Steps;
		};
		FVertexInstanceID Face[N][N];
		for (int I=0; I<N; ++I)
		for (int J=0; J<N; ++J)
		{
			FVector P;
			P[Axis] = Side * Extent[Axis];
			P[U] = Coord(U,I);
			P[V] = Coord(V,J);
			const FVector Center = P.BoundToBox(-Core,Core);
			FVector Normal = (P-Center).GetSafeNormal();
			FVector Point = Center + Radius*Normal;
			if (Black)
			{
				// Local +Y is the playing surface. Narrow the crown and
				// rake the nose back, keeping the rear edge fixed.
				const double T = .5 + Point.Y/(2.*Extent.Y);
				constexpr double Taper = 1. - PianoProfile::Crown/PianoProfile::Base;
				const double Width = 1. - Taper*T;
				const double Length = 1. - .045*T;
				const double DxDy = -Taper*Point.X/(2.*Extent.Y);
				const double DzDy = .045*(Extent.Z-Point.Z)/(2.*Extent.Y);
				Point.X *= Width;
				Point.Z = Extent.Z + Length*(Point.Z-Extent.Z);
				// Inverse transpose of the taper for continuous highlights.
				Normal.X /= Width;
				Normal.Z /= Length;
				Normal.Y -= DxDy*Normal.X + DzDy*Normal.Z;
			}
			const FVector Pos = Point / Extent * 50.;
			auto ID = Builder.AppendInstance(Builder.AppendVertex(Pos));
			Builder.SetInstanceNormal(ID, (Normal*Extent).GetSafeNormal());
			Builder.SetInstanceUV(ID, FVector2D(.5+Pos[U]/100., .5-Pos[V]/100.));
			Face[I][J] = ID;
			if (I && J)
			{
				auto A = Face[I-1][J], B = Face[I][J-1];
				if (Side < 0) Swap(A,B);
				Builder.AppendTriangle(Face[I-1][J-1], A, ID, Group);
				Builder.AppendTriangle(Face[I-1][J-1], ID, B, Group);
			}
		}
	}
	Mesh->CreateMeshDescription(0,MoveTemp(Desc));
	Mesh->CommitMeshDescription(0);
	Mesh->Build(false);
	return Mesh;
}

bool SaveKeys()
{
	for (int Note : {0,2,4,5,7,9,11,21,23,108})
		if (!Save(MakeKey(false,Note))) return false;
	return Save(MakeKey(true));
}

UTexture2D* MakeTexture(bool Dot)
{
	const int Size = Dot ? 64 : 1024;
	auto* T = Create<UTexture2D>(Dot ? TEXT("T_Inlay") : TEXT("VT_Grain"));
	TArray<FColor> Pixels;
	FRandomStream Noise(8304);
	for (int Y=0; Y<Size; ++Y)
	for (int X=0; X<Size; ++X)
	{
		const double U = (X+.5)/Size, V = (Y+.5)/Size;
		const double R = FVector2D(U-.5,V-.5).Size();
		const double Grain = .5 + .21*FMath::Sin(360*U + 3*FMath::Sin(6*V)) + .25*(Noise.FRand()-.5);
		const double Mask = Dot ? FMath::Clamp((.44-R)*Size,0.,1.) : Grain;
		const uint8 Value = FMath::RoundToInt(255*Mask);
		Pixels.Emplace(Value,Value,Value,255);
	}
	T->SRGB = false;
	T->CompressionSettings = TC_Masks;
	T->VirtualTextureStreaming = !Dot;
	T->Source.Init(Size,Size,1,1,TSF_BGRA8,reinterpret_cast<uint8*>(Pixels.GetData()));
	T->PostEditChange();
	return T;
}

struct FGraph
{
	UMaterial* M;
	int Y = -500;
	template<class T> T* Node(int X = -650)
	{
		auto* E = NewObject<T>(M);
		E->MaterialExpressionEditorX = X;
		E->MaterialExpressionEditorY = Y;
		Y += 200;
		M->GetExpressionCollection().AddExpression(E);
		return E;
	}
	auto Color(const TCHAR* Name, FLinearColor Default)
	{
		auto* E = Node<UMaterialExpressionVectorParameter>();
		E->ParameterName = Name;
		E->DefaultValue = Default;
		return E;
	}
	auto Scalar(const TCHAR* Name, float Default)
	{
		auto* E = Node<UMaterialExpressionScalarParameter>();
		E->ParameterName = Name;
		E->DefaultValue = Default;
		return E;
	}
	auto Sample(UTexture2D* T)
	{
		auto* E = Node<UMaterialExpressionTextureSample>();
		E->Texture = T;
		E->SamplerType = T->VirtualTextureStreaming ? SAMPLERTYPE_VirtualMasks : SAMPLERTYPE_Masks;
		return E;
	}
	auto Product(UMaterialExpression* A, UMaterialExpression* B)
	{
		auto* E = Node<UMaterialExpressionMultiply>(-410);
		E->A.Connect(0,A);
		E->B.Connect(0,B);
		return E;
	}
	auto Sum(UMaterialExpression* A, UMaterialExpression* B)
	{
		auto* E = Node<UMaterialExpressionAdd>(-220);
		E->A.Connect(0,A);
		E->B.Connect(0,B);
		return E;
	}
};

UMaterial* MakeBody(bool Black, UTexture2D* Grain, USubsurfaceProfile* Profile)
{
	FGraph G{Create<UMaterial>(Black ? TEXT("M_Lacquer") : TEXT("M_Ivory"))};
	auto* M = G.M;
	M->SetShadingModel(Black ? MSM_ClearCoat : MSM_SubsurfaceProfile);
	auto* D = M->GetEditorOnlyData();
	D->BaseColor.Connect(0,G.Color(TEXT("Color"),Black ? FLinearColor(.009f,.011f,.018f) : FLinearColor(.82f,.8f,.76f)));
	D->Specular.Connect(0,G.Scalar(TEXT("Specular"),.44f));
	if (Black)
	{
		D->ClearCoat.Connect(0,G.Scalar(TEXT("Lacquer"),.78f));
		D->ClearCoatRoughness.Connect(0,G.Scalar(TEXT("Polish"),.16f));
	}
	else
	{
		M->SubsurfaceProfile = Profile;
		D->Opacity.Connect(0,G.Scalar(TEXT("Scatter"),.24f));
	}
	auto* Sample = G.Sample(Grain);
	auto* Variation = G.Node<UMaterialExpressionMultiply>(-410);
	Variation->A.Connect(1,Sample);
	Variation->ConstB = .105f;
	D->Roughness.Connect(0,G.Sum(Variation,G.Scalar(TEXT("Roughness"),Black ? .19f : .29f)));
	auto* Glow = G.Product(G.Color(TEXT("EmissiveColor"),FLinearColor::Black),G.Scalar(TEXT("EmissiveIntensity"),0));
	D->EmissiveColor.Connect(0,G.Sum(Glow,G.Color(TEXT("Bounce"),FLinearColor::Black)));
	M->SetMaterialUsage(MATUSAGE_Nanite);
	M->PostEditChange();
	return M;
}

bool MakeRollMaterial(const TCHAR* Name, EBlendMode Blend)
{
	FString Code;
	if (!FFileHelper::LoadFileToString(Code, *(VisionPaths::App(TEXT("Tools/PianoRender"))/(FString(Name)+TEXT(".hlsl")))))
		return false;
	FGraph G{Create<UMaterial>(Name)};
	G.M->SetShadingModel(MSM_Unlit);
	G.M->BlendMode = Blend;
	if (Blend == BLEND_Additive) G.M->TranslucencyPass = MTP_BeforeDOF;
	auto* Shader = G.Node<UMaterialExpressionCustom>(-380);
	Shader->Code = Code;
	Shader->OutputType = CMOT_Float4;
	Shader->Inputs.Reset();
	auto Input = [&](FName PinName, UMaterialExpression* Expression)
	{
		auto& Pin = Shader->Inputs.AddDefaulted_GetRef();
		Pin.InputName = PinName;
		Pin.Input.Connect(0,Expression);
	};
	Input(TEXT("World"),G.Node<UMaterialExpressionWorldPosition>());
	Input(TEXT("Layout"),G.Color(TEXT("Layout"),FLinearColor(0,0,20)));
	Input(TEXT("Tint"),G.Color(TEXT("Tint"),FLinearColor::White));
	Input(TEXT("Phase"),G.Scalar(TEXT("Phase"),0));
	Input(TEXT("Strength"),G.Scalar(TEXT("Strength"),1));
	auto* D = G.M->GetEditorOnlyData();
	D->EmissiveColor.Connect(0,Shader);
	if (Blend != BLEND_Opaque)
	{
		auto* Alpha = G.Node<UMaterialExpressionComponentMask>(-160);
		Alpha->Input.Connect(0,Shader);
		Alpha->R = Alpha->G = Alpha->B = false;
		Alpha->A = true;
		D->Opacity.Connect(0,Alpha);
	}
	G.M->PostEditChange();
	return Save(G.M);
}

bool MakeBounce()
{
	FString Hlsl;
	if (!FFileHelper::LoadFileToString(Hlsl, *(VisionPaths::App(TEXT("Tools/PianoRender/RibbonLighting.hlsl")))))
	{
		UE_LOG(LogTemp, Error, TEXT("Missing trained ribbon shader."));
		return false;
	}
	FGraph G{Create<UMaterial>(TEXT("M_RibbonBounce"))};
	G.M->SetShadingModel(MSM_Unlit);
	G.M->BlendMode = BLEND_Additive;
	// Additive light sums directly before DOF. Keep coverage-based ribbons in the separate OIT pass.
	G.M->TranslucencyPass = MTP_BeforeDOF;
	auto* Transfer = G.Node<UMaterialExpressionCustom>(-380);
	Transfer->Description = TEXT("Ribbon diffuse transport");
	Transfer->Code = Hlsl;
	Transfer->OutputType = CMOT_Float1;
	Transfer->Inputs.Reset();
	auto Input = [&](FName Name, UMaterialExpression* Expression)
	{
		auto& Pin = Transfer->Inputs.AddDefaulted_GetRef();
		Pin.InputName = Name;
		Pin.Input.Connect(0,Expression);
	};
	Input(TEXT("World"),G.Node<UMaterialExpressionWorldPosition>());
	Input(TEXT("SourceData"),G.Color(TEXT("SourceData"),FLinearColor(0,0,50)));
	Input(TEXT("RibbonWidth"),G.Scalar(TEXT("RibbonWidth"),12.f));
	auto* D = G.M->GetEditorOnlyData();
	D->EmissiveColor.Connect(0,G.Product(G.Color(TEXT("Radiance"),FLinearColor::White),Transfer));
	D->Opacity.Connect(0,G.Scalar(TEXT("Opacity"),1.f));
	G.M->PostEditChange();
	return Save(G.M);
}

UMaterial* MakeOverlay(UTexture2D* Dot)
{
	FGraph G{Create<UMaterial>(Dot ? TEXT("M_Inlay") : TEXT("M_LightRibbon"))};
	auto* M = G.M;
	M->BlendMode = BLEND_Translucent;
	auto* D = M->GetEditorOnlyData();
	if (Dot)
	{
		M->MaterialDomain = MD_DeferredDecal;
		D->BaseColor.Connect(0,G.Color(TEXT("Inlay"),FLinearColor(.085f,.12f,.16f)));
		D->Opacity.Connect(1,G.Sample(Dot));
	}
	else
	{
		M->SetShadingModel(MSM_Unlit);
		D->EmissiveColor.Connect(0,G.Product(G.Color(TEXT("EmissiveColor"),FLinearColor::White),G.Scalar(TEXT("EmissiveIntensity"),1)));
		D->Opacity.Connect(0,G.Scalar(TEXT("Opacity"),.84f));
	}
	M->PostEditChange();
	return M;
}
}
#endif

int32 UPianoAssetsCommandlet::Main(const FString& Params)
{
#if WITH_EDITOR
	using namespace PianoAssets;
	if (FParse::Param(*Params,TEXT("KeysOnly")))
		return SaveKeys() ? 0 : 1;
	if (FParse::Param(*Params,TEXT("KeyUsage")))
	{
		for (const TCHAR* Path : {TEXT("/Game/PianoRender/M_Ivory.M_Ivory"), TEXT("/Game/PianoRender/M_Lacquer.M_Lacquer")})
		{
			UMaterial* M = LoadObject<UMaterial>(nullptr,Path);
			if (!M) return 1;
			M->SetMaterialUsage(MATUSAGE_Nanite);
			if (!M->GetUsageByFlag(MATUSAGE_Nanite) || !Save(M)) return 1;
		}
		return 0;
	}
	if (!FParse::Param(*Params,TEXT("BounceOnly")))
	{
		if (!MakeRollMaterial(TEXT("M_Roll"),BLEND_Opaque) ||
			!MakeRollMaterial(TEXT("M_Note"),BLEND_Translucent) ||
			!MakeRollMaterial(TEXT("M_Strike"),BLEND_Additive)) return 1;
		if (FParse::Param(*Params,TEXT("RollOnly"))) return 0;
	}
	if (!MakeBounce()) return 1;
	if (FParse::Param(*Params,TEXT("BounceOnly"))) return 0;
	auto* Grain = MakeTexture(false);
	auto* Dot = MakeTexture(true);
	auto* Profile = Create<USubsurfaceProfile>(TEXT("SSP_Ivory"));
	if (!Save(Grain) || !Save(Dot) || !Save(Profile)) return 1;
	if (!Save(MakeBody(false,Grain,Profile)) || !Save(MakeBody(true,Grain,nullptr))) return 1;
	if (!Save(MakeOverlay(Dot)) || !Save(MakeOverlay(nullptr))) return 1;
	if (!SaveKeys()) return 1;
	return 0;
#else
	return 1;
#endif
}


