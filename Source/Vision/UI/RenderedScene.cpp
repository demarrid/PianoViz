#include "UI/SheetMusicWidget.h"

#include "Actors/PianoKeyActor.h"
#include "Async/Async.h"
#include "Engine/Texture2D.h"
#include "Engine/World.h"
#include "Framework/Application/SlateApplication.h"
#include "RHITypes.h"
#include "Misc/Compression.h"
#include "Misc/FileHelper.h"
#include "Rendering/DrawElements.h"
#include "Serialization/MemoryReader.h"
#include "Subsystems/NoteManagerSubsystem.h"
#include "VisionPaths.h"

// The Cycles bake stores two signed RGB difference images per pitch. The
// projected bounds include key sides and the shadows cast on adjacent keys.
struct FRecitalScene
{
	struct FKeyPose
	{
		FIntRect Bounds;
		TArray<int16> RGB;
		float Travel = 0;
	};

	int32 Width = 0, Height = 0;
	TArray<uint8> Rest;
	FKeyPose Keys[88];

	bool Load(const FString& Path)
	{
		TArray<uint8> File, Bytes;
		if (!FFileHelper::LoadFileToArray(File, *Path) || File.Num() <= 8 ||
			FMemory::Memcmp(File.GetData(), "PV01", 4)) return false;
		int32 Size;
		FMemory::Memcpy(&Size, File.GetData()+4, 4);
		if (Size < 8 || Size > 128*1024*1024) return false;
		Bytes.SetNumUninitialized(Size);
		if (!FCompression::UncompressMemory(NAME_Zlib, Bytes.GetData(), Size, File.GetData()+8, File.Num()-8)) return false;
		FMemoryReader Reader(Bytes);
		Reader << Width << Height;
		if (Width < 1 || Width > 4096 || Height < 1 || Height > 2304 || Width*9 != Height*16) return false;
		Rest.SetNumUninitialized(Width*Height*4);
		Reader.Serialize(Rest.GetData(), Rest.Num());
		for (auto& Key : Keys)
		{
			int32 X=0, Y=0, W=0, H=0;
			Reader << X << Y << W << H;
			if (Reader.IsError() || W < 1 || H < 1 || X < 0 || Y < 0 || X > Width-W || Y > Height-H) return false;
			Key.Bounds = FIntRect(X,Y,X+W,Y+H);
			Key.RGB.SetNumUninitialized(W*H*6);
			Reader.Serialize(Key.RGB.GetData(), Key.RGB.Num()*sizeof(int16));
		}
		return !Reader.IsError() && Reader.AtEnd();
	}

	void Animate(const UNoteManagerSubsystem& Notes, UTexture2D& Texture)
	{
		FIntRect Dirty(Width,Height,0,0);
		for (int32 I=0; I<88; ++I)
		{
			auto& Key = Keys[I];
			const auto* Actor = Notes.GetKeyActor(I+21);
			const float Travel = Actor ? Actor->GetPressFraction() : 0.f;
			if (Travel == Key.Travel) continue;
			Key.Travel = Travel;
			Dirty.Min = Dirty.Min.ComponentMin(Key.Bounds.Min);
			Dirty.Max = Dirty.Max.ComponentMax(Key.Bounds.Max);
		}
		if (Dirty.Width() <= 0) return;

		// Rebuild from rest on every change, including held neighbours. Never
		// accumulate roundoff across repeated releases, seeks or pedal changes.
		const int32 Stride = Dirty.Width()*4;
		auto* Pixels = new uint8[Stride*Dirty.Height()];
		for (int32 Y=Dirty.Min.Y; Y<Dirty.Max.Y; ++Y)
			FMemory::Memcpy(Pixels+(Y-Dirty.Min.Y)*Stride, Rest.GetData()+(Y*Width+Dirty.Min.X)*4, Stride);
		for (const auto& Key : Keys)
		{
			if (Key.Travel <= 0 || !Dirty.Intersect(Key.Bounds)) continue;
			FIntRect Area = Key.Bounds;
			Area.Clip(Dirty);
			const float Half = 1.f - FMath::Abs(Key.Travel*2.f-1.f);
			const float Down = FMath::Max(0.f, Key.Travel*2.f-1.f);
			for (int32 Y=Area.Min.Y; Y<Area.Max.Y; ++Y)
			{
				for (int32 X=Area.Min.X; X<Area.Max.X; ++X)
				{
					const int32 I = ((Y-Key.Bounds.Min.Y)*Key.Bounds.Width()+X-Key.Bounds.Min.X)*3;
					const int16* A = Key.RGB.GetData()+I;
					const int16* B = A+Key.Bounds.Area()*3;
					uint8* Pixel = Pixels+(Y-Dirty.Min.Y)*Stride+(X-Dirty.Min.X)*4;
					const uint8* Original = Rest.GetData()+(Y*Width+X)*4;
					// Shared edges use the stronger pose to avoid double-darkening.
					for (int32 C=0; C<3; ++C)
					{
						const int32 Delta = FMath::RoundToInt(A[2-C]*Half+B[2-C]*Down);
						if (FMath::Abs(Delta) > FMath::Abs(Pixel[C]-Original[C]))
							Pixel[C] = uint8(FMath::Clamp(Original[C]+Delta,0,255));
					}
				}
			}
		}
		auto* Region = new FUpdateTextureRegion2D(Dirty.Min.X,Dirty.Min.Y,0,0,Dirty.Width(),Dirty.Height());
		Texture.UpdateTextureRegions(0,1,Region,Stride,4,Pixels,
			[](uint8* Data, const FUpdateTextureRegion2D* Rect) { delete[] Data; delete Rect; });
	}
};

void USheetMusicWidget::UpdateScene(const UNoteManagerSubsystem& Notes)
{
	const int32 Index = Notes.InRenderedScene() ? Notes.Look.Scene : Notes.bCinema ? Notes.Look.Room : 0;
	if (Index != SceneIndex)
	{
		SceneIndex = Index;
		Scene.Reset();
		Backdrop.SetResourceObject(nullptr);
		static const TCHAR* Names[] = {TEXT(""), TEXT("StageGrand"), TEXT("HomeGrand"), TEXT("HomeUpright"), TEXT("GrandLibrary")};
		if (Index <= 0 || Index >= int32(UE_ARRAY_COUNT(Names))) return;
		const FString Path = VisionPaths::Content(TEXT("RecitalScenes"))/(FString(Names[Index])+TEXT(".pvrender"));
		const TWeakObjectPtr<USheetMusicWidget> Weak(this);
		Async(EAsyncExecution::ThreadPool, [Weak,Index,Path]()
		{
			auto Data = MakeShared<FRecitalScene>();
			const bool Loaded = Data->Load(Path);
			AsyncTask(ENamedThreads::GameThread, [Weak,Index,Data,Loaded]()
			{
				auto* Page = Weak.Get();
				if (!Page || Page->SceneIndex != Index || !FSlateApplication::IsInitialized()) return;
				UTexture2D* Image = Loaded ? UTexture2D::CreateTransient(Data->Width, Data->Height,
					PF_B8G8R8A8, NAME_None, MakeArrayView(Data->Rest)) : nullptr;
				if (!Image)
				{
					UE_LOG(LogTemp, Warning, TEXT("Could not load recital scene %d"), Index);
					if (auto* NM = Page->GetNoteManager())
					{
						if (NM->Look.Scene == Index) NM->Look.Scene = 0;
						if (NM->Look.Room == Index) NM->Look.Room = 0;
					}
					return;
				}
				Image->SRGB = true;
				Image->Filter = TF_Bilinear;
				Image->UpdateResource();
				Page->Backdrop.SetResourceObject(Image);
				Page->Backdrop.DrawAs = ESlateBrushDrawType::Image;
				Page->Scene = Data;
				Page->SceneSince = FSlateApplication::Get().GetCurrentTime();
			});
		});
	}
	if (Scene) Scene->Animate(Notes, *CastChecked<UTexture2D>(Backdrop.GetResourceObject()));
}

int32 USheetMusicWidget::PaintScene(const UNoteManagerSubsystem& Notes, const FGeometry& Geometry,
	FSlateWindowElementList& Out, int32 Layer, float Alpha, float Light, bool bFill) const
{
	static const FSlateColorBrush Black(FLinearColor::Black);
	if (!bFill) FSlateDrawElement::MakeBox(Out, ++Layer, Geometry.ToPaintGeometry(), &Black);
	if (!Scene) return Layer;
	const FVector2f Size = Geometry.GetLocalSize();
	const FVector2f Frame(16,9);
	const FVector2f Fit = Frame * (bFill ? FMath::Max(Size.X/16.f, Size.Y/9.f) : FMath::Min(Size.X/16.f, Size.Y/9.f));
	// A closed Catmull-Rom path in image space. The performance clock makes
	// pause, scrubbing and loops deterministic. All pitches stay in frame.
	FVector3f Pose(0.5f,0.5f,1.f);
	if (Notes.Look.bSceneMotion)
	{
		static const FVector3f Stops[] = {
			{.50f,.50f,1.f}, {.46f,.55f,1.28f}, {.50f,.585f,1.49f}, {.55f,.54f,1.28f}
		};
		const double Seconds = Notes.GetMode()==EVisionMode::Playback ? Notes.GetPosition() : GetWorld()->GetTimeSeconds();
		const float T = FMath::Fmod(FMath::Max(0.,Seconds)/12.,4.);
		const int32 I = FMath::FloorToInt(T)%4;
		const float U = T-I;
		Pose = FMath::CubicInterp(Stops[I], .5f*(Stops[(I+1)%4]-Stops[(I+3)%4]),
			Stops[(I+1)%4], .5f*(Stops[(I+2)%4]-Stops[I]), U);
		// The window-side grand sits right of centre in the wider room.
		if (SceneIndex == 2) Pose.X += .26f*(Pose.Z-1.f);
	}
	const FVector2f Extent = Fit*Pose.Z;
	// Clamp near the wide stop where spline tangents can expose the edges.
	const FVector2f Margin = (Size-Fit)*.5f;
	const FVector2f At = Size*.5f - Extent*FVector2f(Pose.X,Pose.Y);
	const FVector2f Offset(FMath::Clamp(At.X,Margin.X+Fit.X-Extent.X,Margin.X),
		FMath::Clamp(At.Y,Margin.Y+Fit.Y-Extent.Y,Margin.Y));
	Out.PushClip(FSlateClippingZone(Geometry.ToPaintGeometry(Fit,FSlateLayoutTransform(Margin))));
	FSlateDrawElement::MakeBox(Out, ++Layer, Geometry.ToPaintGeometry(Extent,FSlateLayoutTransform(Offset)), &Backdrop,
		ESlateDrawEffect::None, FLinearColor(Light, Light, Light, Alpha));
	Out.PopClip();
	return Layer;
}
