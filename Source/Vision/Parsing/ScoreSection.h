#pragma once

#include "CoreMinimal.h"
#include "ScoreSection.generated.h"

struct FParsedScore;

/**
 * A virtual sheet: part of an imported file that opens as a piece of its own, such as one
 * étude from a book. It refers to the file and holds no music itself.
 */
USTRUCT()
struct FScoreSection
{
	GENERATED_BODY()

	UPROPERTY() FString Title;
	UPROPERTY() FString Source;

	/** A virtual folder in the local score library, not a directory on disk. */
	UPROPERTY() FString Folder;

	/** Who reads a PDF: 0 is Clock, 1 is Audiveris. */
	UPROPERTY() int32 Reader = 0;

	/** PDF pages from 1, both included. 0 leaves that end open. */
	UPROPERTY() int32 FirstPage = 0;
	UPROPERTY() int32 LastPage = 0;
	/** Where to start on the first page and stop on the last, as a share of the page height. */
	UPROPERTY() float StartAt = 0.f;
	UPROPERTY() float EndAt = 1.f;

	/** Bars of a MIDI or MusicXML file from 1, both included. 0 leaves that end open. */
	UPROPERTY() int32 FirstBar = 0;
	UPROPERTY() int32 LastBar = 0;

	bool IsPdf() const;
	/** The title, or the file name for a whole score. */
	FString GetName() const;
	/** "s139, pages 29-39" */
	FString Describe() const;
	/** Clear both page and bar cuts, keeping the title, source, folder and reader. */
	void MakeWhole();
	/** Prepare an update without modifying the saved list on validation failure. */
	static bool PrepareSave(const FScoreSection& Draft, int32 Editing, int32 PdfPages,
		const TArray<FScoreSection>& Sheets, TArray<FScoreSection>& Next, int32& SavedIndex, FString& SaveProblem);

	/** Every saved sheet on this machine, in the order they were made. */
	static TArray<FScoreSection> LoadAll();
	static bool SaveAll(const TArray<FScoreSection>& Sheets);

	/** Folders (including empty ones) and sheets share the existing atomic library file. */
	static void LoadScoreLibrary(TArray<FScoreSection>& Sheets, TArray<FString>& Folders, const FString& TestPath = FString());
	static bool SaveLibrary(const TArray<FScoreSection>& Sheets, const TArray<FString>& Folders, const FString& TestPath = FString());
	/** Virtual paths are independent of the file system. Empty is the unfiled collection. */
	static bool NormalizeFolder(const FString& Input, FString& Result);
	static bool IsInFolder(const FString& Folder, const FString& Parent);
	/** Add a folder and every parent, returning the canonical display path. */
	static FString EnsureFolder(TArray<FString>& Folders, const FString& Path);
};

/**
 * Keep the bars from First up to but not including End, and move them to the beginning.
 * Tempo, dynamics, pedals and controllers already in force carry into the first bar.
 */
void CutScore(FParsedScore& Score, int32 First, int32 End);
