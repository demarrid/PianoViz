#include "PianoPreferences.h"
#include "Actors/PianoKeyActor.h"
#include "JsonObjectConverter.h"
#include "Misc/ConfigCacheIni.h"
#include "Misc/FileHelper.h"
#include "VisionPaths.h"

void FPianoPreferences::Validate()
{
	Palette = FMath::Clamp(Palette, 0, 5);
	Width = FMath::Clamp(Width, .35f, 1.f);
	Speed = FMath::Clamp(Speed, 100.f, 500.f);
	SheetScale = FMath::Clamp(SheetScale, .65f, 1.35f);
	Scene = FMath::Clamp(Scene,0,4);
	Room = FMath::Clamp(Room,0,4);
	SetScoreNotes(ScoreNotes);
	SheetTheme = FMath::Clamp(SheetTheme, 0, 2);
	bDarkSheet = SheetTheme == 2;
	PlayedInk = FMath::Clamp(PlayedInk, 0, 3);
	PlayedHue = FMath::IsFinite(PlayedHue) ? FMath::Clamp(PlayedHue, 0.f, 360.f) : 30.f;
	PlayedSaturation = FMath::IsFinite(PlayedSaturation) ? FMath::Clamp(PlayedSaturation, 0.f, 1.f) : .88f;
	PlayedBrightness = FMath::IsFinite(PlayedBrightness) ? FMath::Clamp(PlayedBrightness, 0.f, 1.f) : .8f;
	FadedInk = FMath::Clamp(FadedInk,.08f,.7f);
	NoteGlow = FMath::Clamp(NoteGlow,0.f,2.f);
	FullGlow = FMath::Clamp(FullGlow,.2f,2.f);
	VideoLight = FMath::Clamp(VideoLight, .05f, .9f);
	Expression = FMath::Clamp(Expression, 0.f, 2.f);
	Humanize = FMath::Clamp(Humanize, 0.f, 1.f);
	KeyLabels = FMath::Clamp(KeyLabels, 0, 5);
	RollLabels = FMath::Clamp(RollLabels, 0, 5);
	Zoom = FMath::Clamp(Zoom, 0, 2);
	Practice = FMath::Clamp(Practice,0,3);
	Analysis = FMath::Clamp(Analysis,0,7);
	MainMeasures = FMath::Clamp(MainMeasures,0,8);
	CinemaMeasures = FMath::Clamp(CinemaMeasures,0,8);
	LeftHue = FMath::Clamp(LeftHue, 0.f, 360.f);
	RightHue = FMath::Clamp(RightHue, 0.f, 360.f);
	Split = FMath::Clamp(Split, 21.f, 108.f);
	Glow = FMath::Clamp(Glow,.2f,2.f);
	Bloom = FMath::Clamp(Bloom,0.f,1.5f);
	SparkLevel = FMath::Clamp(SparkLevel,.1f,2.f);
	SparkTail = FMath::Clamp(SparkTail,.1f,2.f);
	LeadSeconds = FMath::Clamp(LeadSeconds,.5f,5.f);
	LiveTouch = FMath::Clamp(LiveTouch,0.f,1.5f);
	LeftTouch = FMath::Clamp(LeftTouch,0.f,1.5f);
	RightTouch = FMath::Clamp(RightTouch,0.f,1.5f);
	TypingTouch = FMath::Clamp(TypingTouch,1.f,127.f);
	Octave = FMath::Clamp(Octave,1.f,6.f);
	HideDelay = FMath::Clamp(HideDelay,1.f,10.f);
}

void FPianoPreferences::SetScoreNotes(int32 Mode)
{
	ScoreNotes = FMath::Clamp(Mode, 0, 2);
	// Keep old versions able to open our saved strip settings.
	bReveal = ScoreNotes != 2;
	bFaded = ScoreNotes == 1;
}

void FPianoPreferences::MigrateSheetAppearance()
{
	// A non-default cinematic preference wins when the old views disagreed. If cinema
	// still had its factory value, keep the main strip's choice. The moving line in the
	// old printed strip was implicit; preserve that when the printed mode survives.
	const int32 StripMode = !bReveal ? 2 : bFaded ? 1 : 0;
	const int32 SharedMode = ScoreNotes != 0 ? ScoreNotes : StripMode;
	if (SharedMode == 2 && StripMode == 2) bScoreLine = true;
	SetScoreNotes(SharedMode);
	SheetTheme = bDarkSheet ? 2 : 0;
}

void FPianoPreferences::MigrateTheorySelection()
{
	// Previous values were cumulative tiers, not independent flags.
	static constexpr int32 Flags[] = {0, 1, 3, 7};
	Analysis = Flags[FMath::Clamp(Analysis, 0, 3)];
}

FLinearColor FPianoPreferences::CustomPlayedInk() const
{
	return FLinearColor(FMath::Fmod(PlayedHue, 360.f), PlayedSaturation, PlayedBrightness).HSVToLinearRGB();
}

FLinearColor FPianoPreferences::SheetPlayedInk(int32 Pitch, int32 Hand, bool bDark) const
{
	if (PlayedInk == 1) return Color(Pitch, Hand);
	if (PlayedInk == 2) return CustomPlayedInk();
	// Preserve the original view's contrast-aware default. Explicit choices above are
	// identical in the strip and cinema, regardless of paper or background.
	if (bDark) return FLinearColor::FromSRGBColor(FColor::FromHex(TEXT("FFB37E")));
	return Hand == 0 ? FLinearColor(0.f, .34f, .07f) : Hand == 1 ? FLinearColor(.01f, .12f, .85f) : FLinearColor(.62f, .05f, .32f);
}

FLinearColor FPianoPreferences::Color(int32 Pitch, int32 Hand) const
{
	const bool Left = Hand == 1 || (Hand < 0 && Pitch < Split);
	switch (Palette)
	{
	case 1: return Left ? FLinearColor(.16f,.62f,.88f) : FLinearColor(1.f,.55f,.16f);
	case 2: return FLinearColor(1.f,.74f,.4f);
	case 3: return APianoKeyActor::GetNoteColor(Pitch);
	case 4: case 5:
	{
		const float Hue = Palette == 4 ? (Left ? LeftHue : RightHue) :
			FMath::Lerp(LeftHue, RightHue, FMath::Clamp((Pitch-21.f)/87.f,0.f,1.f));
		return FLinearColor(FMath::Fmod(Hue,360.f),.9f,1.f).HSVToLinearRGB();
	}
	default: return Left ? FLinearColor(.05f,.36f,1.f) : FLinearColor(.05f,1.f,.26f);
	}
}

FString FPianoPreferences::FactoryName(int32 Index)
{
	static const TCHAR* Names[] = {TEXT("Studio"),TEXT("Afterglow"),TEXT("Nocturne"),TEXT("Prism"),TEXT("Duet"),TEXT("Sight reading")};
	return Names[FMath::Clamp(Index,0,NumFactory-1)];
}

FPianoPreferences FPianoPreferences::Factory(int32 Index)
{
	FPianoPreferences P;
	switch (Index)
	{
	case 1:
		P.Palette=1; P.bRise=true; P.bSheet=false; P.bGrid=false; P.Speed=180; P.Bloom=.55f;
		P.SparkTail=1.5f; P.Width=.7f; P.bNumbers=false; break;
	case 2:
		P.Palette=2; P.SheetTheme=2; P.bSparks=false; P.Glow=.65f; P.Width=.55f;
		P.bNumbers=false; P.bGrid=false; P.Speed=200; break;
	case 3:
		P.Palette=5; P.RightHue=15; P.LeftHue=320; P.SparkLevel=1.7f; P.Speed=310;
		P.Bloom=.7f; P.bSheet=false; P.Width=.95f; P.bGrid=false; break;
	case 4:
		P.Palette=4; P.SheetTheme=2; P.Zoom=1; P.KeyLabels=1; P.bPedal=true;
		P.Width=.75f; P.bSparks=false; P.SetScoreNotes(2); P.bScoreLine=true; break;
	case 5:
		P.Palette=1; P.Zoom=1; P.bSparks=false; P.bBounce=false; P.Speed=150; P.LeadSeconds=3;
		P.SetScoreNotes(2); P.bScoreLine=true; P.RollLabels=2; P.KeyLabels=2; P.bPulse=true; P.bPedal=true; break;
	}
	P.Validate();
	return P;
}

FString FPianoStudio::Directory()
{
	return VisionPaths::Data(FParse::Param(FCommandLine::Get(), TEXT("RenderOffscreen")) ? TEXT("Tests/VisionStudio") : TEXT("Vision"));
}

bool FPianoStudio::Save() const
{
	if (FParse::Param(FCommandLine::Get(),TEXT("RenderOffscreen")) &&
		!FParse::Param(FCommandLine::Get(),TEXT("ProbeSaveStudio"))) return true;
	const FString Path = Directory() / TEXT("Studio.json");
	FString Data;
	auto& Files = IFileManager::Get();
	if (!FJsonObjectConverter::UStructToJsonObjectString(*this, Data) ||
		!Files.MakeDirectory(*Directory(),true) ||
		!FFileHelper::SaveStringToFile(Data, *(Path+TEXT(".tmp")), FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM)) return false;
	if (Files.FileExists(*Path))
	{
		FString Old;
		FPianoStudio Check;
		if (FFileHelper::LoadFileToString(Old,*Path) && FJsonObjectConverter::JsonObjectStringToUStruct(Old,&Check))
			Files.Copy(*(Path+TEXT(".bak")),*Path);
	}
	return Files.Move(*Path,*(Path+TEXT(".tmp")),true);
}

void FPianoStudio::UpgradeSheetAppearance()
{
	if (Version < 2)
	{
		Current.MigrateSheetAppearance();
		for (auto& Preset : Presets) Preset.Settings.MigrateSheetAppearance();
	}
	if (Version < 3)
	{
		Current.MigrateTheorySelection();
		for (auto& Preset : Presets) Preset.Settings.MigrateTheorySelection();
		Version = 3;
	}
}

void FPianoStudio::Load()
{
	if (FParse::Param(FCommandLine::Get(),TEXT("RenderOffscreen")) &&
		!FParse::Param(FCommandLine::Get(),TEXT("ProbeLoadStudio"))) return;
	FString Data;
	for (const auto* File : {TEXT("Studio.json"),TEXT("Studio.json.bak")})
	{
		FPianoStudio Read;
		// Missing Version is also a legacy studio, not a new v2 studio.
		Read.Version = 1;
		if (!FFileHelper::LoadFileToString(Data, *(Directory()/File)) ||
			!FJsonObjectConverter::JsonObjectStringToUStruct(Data,&Read)) continue;
		// Existing studios predate the first-play flag.
		if (!Data.Contains(TEXT("bHasPlayed"))) Read.bHasPlayed = true;
		*this = MoveTemp(Read);
		UpgradeSheetAppearance();
		Current.Validate();
		for (auto& Preset : Presets) Preset.Settings.Validate();
		Lighting = FMath::Clamp(Lighting,-1,3);
		Sky = FMath::Clamp(Sky,-1,1);
		Rate = FMath::Clamp(Rate,.25f,2.f);
		LiveTempo = FMath::Clamp(LiveTempo,0.f,300.f);
		UIScale = FMath::IsFinite(UIScale) ? FMath::Clamp(UIScale,.8f,1.5f) : 1.f;
		return;
	}
	if (GConfig && GConfig->GetString(TEXT("Vision"), TEXT("Preferences"), Data, GGameUserSettingsIni))
	{
		FPianoPreferences::StaticStruct()->ImportText(*Data,&Current,nullptr,PPF_None,GWarn,TEXT("Preferences"));
		Current.MigrateSheetAppearance();
		Current.MigrateTheorySelection();
	}
	Current.Validate();
}
