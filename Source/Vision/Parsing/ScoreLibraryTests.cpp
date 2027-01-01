#include "Parsing/ScoreSection.h"

#if WITH_DEV_AUTOMATION_TESTS
#include "JsonObjectConverter.h"
#include "Misc/AutomationTest.h"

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
#endif
