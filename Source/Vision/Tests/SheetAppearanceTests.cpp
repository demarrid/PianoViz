#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"
#include "Engine/GameInstance.h"
#include "JsonObjectConverter.h"
#include "PianoPreferences.h"
#include "Subsystems/NoteManagerSubsystem.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FVisionSheetAppearanceMigration, "Vision.SheetAppearance.Migration",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FVisionSheetAppearanceMigration::RunTest(const FString& Parameters)
{
	FPianoStudio Studio;
	TestFalse(TEXT("One main system by default"), Studio.Current.bTwoMainSystems);
	TestTrue(TEXT("Two cinematic systems by default"), Studio.Current.bTwoSystems);
	Studio.bHasPlayed = true;
	Studio.Version = 1;
	Studio.Current.bReveal = true;
	Studio.Current.bFaded = true;
	Studio.Current.bDarkSheet = true;
	Studio.Current.FadedInk = .42f;
	Studio.Current.Analysis = 2;
	// If cinema still had its factory mode, keep the user's regular-sheet choice.
	Studio.Presets.AddDefaulted();
	Studio.Presets[0].Settings.bReveal = false;
	Studio.Presets[0].Settings.ScoreNotes = 1;
	Studio.Presets[0].Settings.Analysis = 3;
	Studio.Presets.AddDefaulted();
	Studio.Presets[1].Settings.bReveal = false;
	Studio.UpgradeSheetAppearance();
	TestEqual(TEXT("Migrated version"), Studio.Version, 3);
	TestEqual(TEXT("Legacy faded strip"), Studio.Current.ScoreNotes, 1);
	TestEqual(TEXT("Legacy chords retains numerals"), Studio.Current.Analysis, 3);
	TestEqual(TEXT("Legacy rhythm retains all layers"), Studio.Presets[0].Settings.Analysis, 7);
	TestEqual(TEXT("Dark sheet retained"), Studio.Current.SheetTheme, 2);
	TestEqual(TEXT("Faded strength retained"), Studio.Current.FadedInk, .42f);
	TestEqual(TEXT("Explicit legacy cinema preference wins"), Studio.Presets[0].Settings.ScoreNotes, 1);
	TestEqual(TEXT("Printed legacy strip"), Studio.Presets[1].Settings.ScoreNotes, 2);
	TestTrue(TEXT("Implicit printed line retained"), Studio.Presets[1].Settings.bScoreLine);
	Studio.Current.SetScoreNotes(0);
	Studio.Current.PlayedInk = 2;
	Studio.Current.PlayedHue = 216.f;
	Studio.Current.Analysis = 4; // rhythm only
	Studio.Current.MainMeasures = 2;
	Studio.Current.CinemaMeasures = 5;
	Studio.UpgradeSheetAppearance();
	TestEqual(TEXT("Upgrade does not repeat"), Studio.Current.ScoreNotes, 0);
	FString Json;
	TestTrue(TEXT("Serializes"), FJsonObjectConverter::UStructToJsonObjectString(Studio, Json));
	FPianoStudio Read;
	TestTrue(TEXT("Restores"), FJsonObjectConverter::JsonObjectStringToUStruct(Json, &Read));
	Read.UpgradeSheetAppearance();
	Read.Current.Validate();
	TestEqual(TEXT("Persisted shared mode"), Read.Current.ScoreNotes, 0);
	TestEqual(TEXT("Persisted colour mode"), Read.Current.PlayedInk, 2);
	TestTrue(TEXT("First play persists"), Read.bHasPlayed);
	Read.Current.PlayedInk = 3;
	Read.Current.Validate();
	TestEqual(TEXT("Match stem is a valid colour mode"), Read.Current.PlayedInk, 3);
	TestEqual(TEXT("Persisted hue"), Read.Current.PlayedHue, 216.f);
	TestEqual(TEXT("Rhythm-only selection survives round trip"), Read.Current.Analysis, 4);
	TestEqual(TEXT("Main cap"), Read.Current.MeasuresPerSystem(false), 2);
	TestEqual(TEXT("Cinema cap"), Read.Current.MeasuresPerSystem(true), 5);
	FPianoStudio OldV2;
	OldV2.Version = 2;
	OldV2.Current.SheetTheme = 1;
	OldV2.Current.Analysis = 3;
	OldV2.UpgradeSheetAppearance();
	TestEqual(TEXT("v2 keeps parchment"), OldV2.Current.SheetTheme, 1);
	TestEqual(TEXT("v2 theory migration"), OldV2.Current.Analysis, 7);
	TestEqual(TEXT("v2 main defaults auto"), OldV2.Current.MainMeasures, 0);
	TestEqual(TEXT("v2 cinema defaults auto"), OldV2.Current.CinemaMeasures, 0);
	TestEqual(TEXT("Persisted preset"), Read.Presets.Num(), 2);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FVisionSheetAppearanceShared, "Vision.SheetAppearance.Shared",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FVisionSheetAppearanceShared::RunTest(const FString& Parameters)
{
	// The subsystem is not initialized and never saves or touches a score. This only
	// checks the same accessors and cycle action that the actual HUD uses.
	auto* Game = NewObject<UGameInstance>();
	auto* Notes = NewObject<UNoteManagerSubsystem>(Game);
	Notes->Look.SetScoreNotes(2);
	Notes->Look.bScoreLine = true;
	for (int32 Mode : {2, 0, 1})
	{
		for (bool Cinema : {false, true})
		{
			Notes->bCinema = Cinema;
			TestEqual(TEXT("Identical note mode in both views"), Notes->NoteView(), Mode);
			TestTrue(TEXT("Identical moving line in both views"), Notes->ShowLine());
			TestEqual(TEXT("Waiting-note opacity"), Notes->Look.SheetNoteOpacity(0.f), Mode == 1 ? Notes->Look.FadedInk : 1.f);
			TestEqual(TEXT("Played notes stay opaque"), Notes->Look.SheetNoteOpacity(1.f), 1.f);
			if (Mode == 1) TestTrue(TEXT("Fade on repeat is monotone"), Notes->Look.SheetNoteOpacity(.5f) > Notes->Look.SheetNoteOpacity(0.f));
		}
		Notes->CycleNoteView();
	}
	Notes->Look.SetScoreNotes(1);
	TestEqual(TEXT("Full glow excludes waiting notes"), Notes->Look.SheetItemSurge(1.5f, true, 0.f), 0.f);
	TestEqual(TEXT("Full glow excludes partially faded repeated notes"), Notes->Look.SheetItemSurge(1.5f, true, .5f), 0.f);
	TestEqual(TEXT("Full glow includes played notes"), Notes->Look.SheetItemSurge(1.5f, true, 1.f), 1.5f);
	TestEqual(TEXT("Full glow includes clefs and staff"), Notes->Look.SheetItemSurge(1.5f, false, 0.f), 1.5f);
	Notes->Look.SetScoreNotes(2);
	TestEqual(TEXT("Printed mode remains full glow"), Notes->Look.SheetItemSurge(1.5f, true, 0.f), 1.5f);
	Notes->Look.bScoreLine = false;
	for (bool Cinema : {false, true})
	{
		Notes->bCinema = Cinema;
		TestFalse(TEXT("Moving line switched off in both views"), Notes->ShowLine());
	}
	Notes->Look.SheetTheme = 0;
	TestFalse(TEXT("Adaptive paper in the strip"), Notes->Look.DarkNotation(false));
	TestTrue(TEXT("Adaptive dark cinematic ink"), Notes->Look.DarkNotation(true));
	Notes->Look.SheetTheme = 1;
	TestFalse(TEXT("Parchment in cinema"), Notes->Look.DarkNotation(true));
	Notes->Look.SheetTheme = 2;
	TestTrue(TEXT("Midnight in the strip"), Notes->Look.DarkNotation(false));
	Notes->Look.PlayedInk = 2;
	Notes->Look.PlayedHue = 195.f;
	TestTrue(TEXT("Custom played ink is view-independent"),
		Notes->Look.SheetPlayedInk(60, 0, false).Equals(Notes->Look.SheetPlayedInk(72, 1, true)));
	Notes->Look.PlayedInk = 1;
	TestTrue(TEXT("Palette played ink matches the piano"),
		Notes->Look.SheetPlayedInk(60, 0, true).Equals(Notes->Look.Color(60, 0)));
	return true;
}
#endif
