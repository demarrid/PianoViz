#include "Parsing/ScoreSection.h"

#if WITH_DEV_AUTOMATION_TESTS
#include "JsonObjectConverter.h"
#include "Misc/AutomationTest.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "HAL/FileManager.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FVisionLibraryFoldersTest, "Vision.Library.VirtualFolders",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FVisionLibraryFoldersTest::RunTest(const FString&)
{
	FString Path;
	TestTrue(TEXT("Normalize nested paths and trim folder names"), FScoreSection::NormalizeFolder(TEXT(" Classical / Solo "), Path));
	TestEqual(TEXT("Display path"), Path, FString(TEXT("Classical/Solo")));
	TestFalse(TEXT("No traversal segments"), FScoreSection::NormalizeFolder(TEXT("Classical/../Other"), Path));
	TestFalse(TEXT("No absolute paths"), FScoreSection::NormalizeFolder(TEXT("/Classical"), Path));
	TestFalse(TEXT("No empty intermediate folders"), FScoreSection::NormalizeFolder(TEXT("Classical//Solo"), Path));
	TArray<FString> Folders;
	TestEqual(TEXT("Create both parents"), FScoreSection::EnsureFolder(Folders, TEXT("Classical/Solo")), FString(TEXT("Classical/Solo")));
	TestEqual(TEXT("Folder count"), Folders.Num(), 2);
	TestEqual(TEXT("Case-insensitive existing path"), FScoreSection::EnsureFolder(Folders, TEXT("classical/solo")), FString(TEXT("Classical/Solo")));
	TestEqual(TEXT("No duplicate case-insensitive paths"), Folders.Num(), 2);
	TestTrue(TEXT("Folder includes child"), FScoreSection::IsInFolder(TEXT("Classical/Solo"), TEXT("classical")));
	TestFalse(TEXT("Path boundary respects same prefix"), FScoreSection::IsInFolder(TEXT("ClassicalOther"), TEXT("Classical")));
	TestTrue(TEXT("Unfiled matches empty"), FScoreSection::IsInFolder(FString(), FString()));
	TestFalse(TEXT("Unfiled does not match a named folder"), FScoreSection::IsInFolder(TEXT("Classical"), FString()));

	// Old library entries have no Folder field, so deserialize as unfiled.
	TArray<FScoreSection> Legacy;
	TestTrue(TEXT("Load legacy JSON array"), FJsonObjectConverter::JsonArrayStringToUStruct(
		TEXT("[{\"title\":\"Sample\",\"source\":\"sample.pdf\",\"firstPage\":1,\"lastPage\":2}]"), &Legacy));
	if (Legacy.Num() == 1)
	{
		TestTrue(TEXT("Legacy folder stays empty"), Legacy[0].Folder.IsEmpty());
		TestEqual(TEXT("Legacy page range preserved"), Legacy[0].LastPage, 2);
	}
	else AddError(TEXT("Expected a single legacy entry"));
	return true;
}
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FVisionLibrarySaveTest, "Vision.Library.SaveImport",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FVisionLibrarySaveTest::RunTest(const FString&)
{
	// Data-free metadata fixture: no music is read or generated, and no real library is touched.
	const FString Base = FPaths::CreateTempFilename(*FPaths::ProjectSavedDir(), TEXT("LibrarySaveFixture"), TEXT(""));
	const FString Source = Base + TEXT(".pdf");
	const FString Library = Base + TEXT(".json");
	const FString Fixture = TEXT("Metadata-only test fixture");
	if (!TestTrue(TEXT("Write temporary source marker"), FFileHelper::SaveStringToFile(Fixture, *Source))) return false;
	TArray<FScoreSection> Saved, Next;
	TArray<FString> Folders = {TEXT("Piano")};
	FScoreSection Draft;
	Draft.Source = Source;
	Draft.Title = TEXT("  Named whole score  ");
	Draft.Folder = TEXT("Piano");
	Draft.FirstPage = 2; Draft.LastPage = 4; Draft.StartAt = .2f;
	Draft.MakeWhole();
	TestEqual(TEXT("Whole range keeps title"), Draft.Title, FString(TEXT("  Named whole score  ")));
	TestEqual(TEXT("Whole range clears cuts"), Draft.StartAt, 0.f);
	int32 Index = INDEX_NONE;
	FString SaveProblem;
	if (TestTrue(TEXT("Prepare named whole score"), FScoreSection::PrepareSave(Draft, INDEX_NONE, 8, Saved, Next, Index, SaveProblem)))
	{
		TestEqual(TEXT("One entry"), Next.Num(), 1);
		TestEqual(TEXT("Saved custom title"), Next[Index].Title, FString(TEXT("Named whole score")));
		TestEqual(TEXT("Whole score starts at file beginning"), Next[Index].FirstPage, 0);
		TestEqual(TEXT("Whole score ends at file end"), Next[Index].LastPage, 0);
		TestTrue(TEXT("Persist before opening"), FScoreSection::SaveLibrary(Next, Folders, Library));
		FScoreSection::LoadScoreLibrary(Saved, Folders, Library);
	}
	if (TestEqual(TEXT("Reload exactly one entry"), Saved.Num(), 1))
	{
		TestEqual(TEXT("Title survives reopening"), Saved[0].Title, FString(TEXT("Named whole score")));
		TestEqual(TEXT("Folder survives reopening"), Saved[0].Folder, FString(TEXT("Piano")));
		TestTrue(TEXT("Repeated save is idempotent"), FScoreSection::PrepareSave(Draft, INDEX_NONE, 8, Saved, Next, Index, SaveProblem));
		TestEqual(TEXT("No duplicate entries"), Next.Num(), 1);
		Draft.FirstPage = 2; Draft.LastPage = 4; Draft.StartAt = .2f; Draft.EndAt = .8f;
		TestFalse(TEXT("Do not overwrite other named score with a different range"), FScoreSection::PrepareSave(Draft, INDEX_NONE, 8, Saved, Next, Index, SaveProblem));
		Draft.Title = TEXT("Named span");
		if (TestTrue(TEXT("Prepare selected span"), FScoreSection::PrepareSave(Draft, INDEX_NONE, 8, Saved, Next, Index, SaveProblem)))
		{
			TestTrue(TEXT("Persist selected span"), FScoreSection::SaveLibrary(Next, Folders, Library));
			FScoreSection::LoadScoreLibrary(Saved, Folders, Library);
		}
		if (TestEqual(TEXT("Both scores persisted"), Saved.Num(), 2))
		{
			TestEqual(TEXT("Span title"), Saved[1].Title, FString(TEXT("Named span")));
			TestEqual(TEXT("First page"), Saved[1].FirstPage, 2);
			TestEqual(TEXT("Last page"), Saved[1].LastPage, 4);
			TestTrue(TEXT("Trim preserved"), FMath::IsNearlyEqual(Saved[1].EndAt, .8f));
			Draft.LastPage = 9;
			TestFalse(TEXT("Reject out-of-bounds range"), FScoreSection::PrepareSave(Draft, 1, 8, Saved, Next, Index, SaveProblem));
			Draft.Source = Base + TEXT("-missing.pdf");
			TestFalse(TEXT("Reject missing source"), FScoreSection::PrepareSave(Draft, 1, 8, Saved, Next, Index, SaveProblem));
			// A file cannot be the parent directory of a library; saving must fail without modifying the source or actual library.
			TestFalse(TEXT("Report write failure"), FScoreSection::SaveLibrary(Saved, Folders, Source / TEXT("cannot-write.json")));
			TArray<FScoreSection> Reload;
			FScoreSection::LoadScoreLibrary(Reload, Folders, Library);
			TestEqual(TEXT("Cancelled/open-only/failed preparation leaves existing entries intact"), Reload.Num(), 2);
		}
	}
	FString Unchanged;
	TestTrue(TEXT("Read original source"), FFileHelper::LoadFileToString(Unchanged, *Source));
	TestEqual(TEXT("Source never modified"), Unchanged, Fixture);
	IFileManager::Get().Delete(*Source);
	IFileManager::Get().Delete(*Library);
	IFileManager::Get().Delete(*(Library + TEXT(".partial")));
	return true;
}
#endif
