#pragma once

#include "CoreMinimal.h"
#include "PianoVizTypes.h"
#include "Parsing/ScoreSection.h"
#include "Performance/ScorePerformer.h"
#include "SheetMusicParser.generated.h"

/**
 * Holds the output of a parsed score plus the tempo used for
 * beat-to-second conversion in UNoteManagerSubsystem.
 */
USTRUCT(BlueprintType)
struct PIANOVIZ_API FParsedScore
{
	GENERATED_BODY()

	UPROPERTY(BlueprintReadOnly, Category = "PianoViz")
	TArray<FNoteEvent> Notes;

	/** Beats per minute extracted from the file (or 120 if not found). */
	UPROPERTY(BlueprintReadOnly, Category = "PianoViz")
	float BPM = 120.f;

	/** True if parsing succeeded. */
	UPROPERTY(BlueprintReadOnly, Category = "PianoViz")
	bool bSuccess = false;

	UPROPERTY(BlueprintReadOnly, Category = "PianoViz")
	FString ErrorMessage;

	/** The Clock reader could not run or finish. Audiveris may still read this PDF. */
	bool bClockFailed = false;

	/** Set when the score was read but parts of it are missing. */
	UPROPERTY(BlueprintReadOnly, Category = "PianoViz")
	FString Warning;

	/** Notation with its markings, for Performer::Perform. A MIDI file fills only the bars. */
	Performer::FScore Written;

	/** A MIDI file is already a performance and is replayed exactly as stored. */
	TArray<FRecordedEvent> Performance;
	std::vector<Performer::FBeatPoint> MidiClock;
	/** False when Written.Bars holds no real key signature. */
	bool bKeyKnown = true;

	/** Bars in the pages or file that were read, and how many of them come before this section. */
	int32 SourceBars = 0;
	int32 CutBars = 0;
	/** The number printed at the first bar that was read. 0 when it is a pickup. */
	int32 FirstNumber = 1;
};

/**
 * Static library.  Parses Standard MIDI Files (.mid) and MusicXML (.xml / .musicxml)
 * into a flat array of FNoteEvent sorted by start beat.
 *
 * Usage:
 *   FParsedScore Score = USheetMusicParser::ParseFile(AbsPath);
 *   if (Score.bSuccess)  NoteManager->LoadParsedScore(Score);
 */
UCLASS()
class PIANOVIZ_API USheetMusicParser : public UObject
{
	GENERATED_BODY()

public:
	/**
	 * PDF recognition blocks until the chosen reader is done. Call on a worker thread.
	 * Auto-detects file type from extension (.mid / .midi → SMF, .xml / .musicxml → MusicXML).
	 * @param AbsoluteFilePath  Full path to the score file.
	 */
	UFUNCTION(BlueprintCallable, Category = "PianoViz|Parsing")
	static FParsedScore ParseFile(const FString& AbsoluteFilePath);

	/** What is being done now, and how much of the whole is finished, 0 to 1. Called on the thread that parses. */
	using FProgress = TFunction<void(const FString& Step, float Share)>;
	static FParsedScore ParseFileWithProgress(const FString& AbsoluteFilePath, const FProgress& Progress);

	/** The Clock reader has already read this PDF. */
	static bool HasClockReading(const FString& Pdf);

	/** Parse part of a file. Only the pages of the section are recognized. */
	static FParsedScore ParseSection(const FScoreSection& Section, const FProgress& Progress, const TAtomic<bool>* Cancel = nullptr);

	/** Parse a Standard MIDI File directly. */
	UFUNCTION(BlueprintCallable, Category = "PianoViz|Parsing")
	static FParsedScore ParseMidiFile(const FString& AbsoluteFilePath);

	/** Parse a MusicXML file directly. */
	UFUNCTION(BlueprintCallable, Category = "PianoViz|Parsing")
	static FParsedScore ParseMusicXml(const FString& AbsoluteFilePath);

	/**
	 * Convert a TArray<FRecordedEvent> (from the recorder) into FNoteEvent
	 * format for use with LoadScore.  BPM is inferred from average note spacing.
	 */
	UFUNCTION(BlueprintCallable, Category = "PianoViz|Parsing")
	static FParsedScore RecordingToScore(const TArray<FRecordedEvent>& Recording,
	                                      float AssumedBPM = 120.f);

private:
	// --- SMF helpers -----------------------------------------------------------
	static uint32 ReadVarLen(const TArray<uint8>& Data, int32& Pos);
	static uint16 ReadU16BE(const TArray<uint8>& Data, int32& Pos);
	static uint32 ReadU32BE(const TArray<uint8>& Data, int32& Pos);

public:
	// --- MusicXML helpers ------------------------------------------------------
	static int32 StepOctaveToMidi(const FString& Step, int32 Octave, int32 Alter);
};
