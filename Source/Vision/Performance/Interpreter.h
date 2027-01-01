#pragma once

#include "Performance/Interpretation.h"
#include "Performance/PlaybackPlan.h"
#include "VisionPaths.h"
#include "Interpreter.generated.h"

/** One way of playing: where it started from, what was changed, and which recordings it listens to. */
USTRUCT()
struct FInterpretationChoice
{
	GENERATED_BODY()

	UPROPERTY() FString Preset = TEXT("natural");
	/** A second preset mixed into the first. */
	UPROPERTY() FString Second;
	UPROPERTY() float Mix = 0.f;
	/** By name, so that a file from another version still fits. */
	UPROPERTY() TMap<FString, float> Knobs;
	/** Recording to weight, 0 to 1. */
	UPROPERTY() TMap<FString, float> Recordings;

	Interpretation::FStyle Style;

	void Pack();
	void Unpack();
	bool Same(const FInterpretationChoice& Other) const;
};

USTRUCT()
struct FNamedInterpretation
{
	GENERATED_BODY()
	UPROPERTY() FString Name;
	UPROPERTY() FInterpretationChoice Choice;
};

/** Everything about interpretation that is kept between sessions. */
USTRUCT()
struct FInterpretationBook
{
	GENERATED_BODY()

	UPROPERTY() int32 Version = 1;
	UPROPERTY() FInterpretationChoice Everywhere;
	/** Own settings of a piece or a section, by where it begins. */
	UPROPERTY() TMap<FString, FInterpretationChoice> Places;
	UPROPERTY() TArray<FNamedInterpretation> Mine;
	UPROPERTY() TArray<FString> Favourites;
	UPROPERTY() TArray<FString> Recent;
	/** The other side of the A / B switch. */
	UPROPERTY() FInterpretationChoice Other;
	UPROPERTY() bool bHasOther = false;
	UPROPERTY() bool bOnB = false;
	UPROPERTY() int32 Seed = 1;
	UPROPERTY() bool bLockSeed = false;
	UPROPERTY() bool bAdvanced = false;
	UPROPERTY() TArray<FString> Folded;
	UPROPERTY() FString RecordingFolder;
};

/** A recording that was compared with the score. */
struct FStudiedRecording
{
	FString Id, Name, File, Piece, Reason;
	int32 First = 0, End = 0;                   // bars of the whole reading
	float Confidence = 0;
	bool bConfirmed = false, bHere = false;     // bHere: it is music from this score
	TArray<FString> Others;                     // where else it might belong
	Interpretation::FProfilePtr Profile;        // null until it was studied
	Interpretation::FProfilePtr Manner;         // the same pianist without the note-by-note detail
};

/** Runs one of the Python tools in the background and reports how far it is. Lives on the game thread. */
class FPianoTool : public TSharedFromThis<FPianoTool, ESPMode::ThreadSafe>
{
public:
	using FDone = TFunction<void(bool bGood, const FString& Said)>;
	static TSharedPtr<FPianoTool, ESPMode::ThreadSafe> Start(const FString& Title, const FString& Script, const FString& Arguments, FDone Done);
	static bool IsAvailable();
	void Cancel() { bCancel = true; }
	FString Title, Step;
	float Share = 0.f;
private:
	TAtomic<bool> bCancel{false};
};

/** The musician behind ML playback: the model, the player's settings, the pieces in the score and the recordings of them. */
class FInterpreter
{
public:
	FInterpretationBook Book;

	void Load();
	bool Save();
	/** What the player should know about settings that were just loaded, once. */
	FString Notice;
	/** Settings changed: play accordingly and save soon. */
	TFunction<void(bool bNewScore)> Changed;
	void Touch(bool bNewScore = false);
	double SaveAt = 0;

	// The score on the stand ----------------------------------------------------------------------------------------
	/** Bars counts what is loaded. FirstPage and Cut tell where a section begins in its file. */
	void Open(const FString& Source, int32 FirstPage, int32 Cut, int32 Bars, bool bClock);
	void Close();
	FString Source, Key;
	int32 FirstBar = 0, Bars = 0;
	ScoreMap::FMap Map;                         // with the corrections made
	ScoreMap::FEdits Edits;
	bool bMap = false;
	bool NeedsMap() const { return bWantsMap && !bMap; }
	/** The page signs of this PDF have not been read yet. Reads them in the background. */
	void PrepareMap();
	bool Correct(ScoreMap::FEdit Edit);
	void Undo();
	const Interpretation::FModel* GetModel() const { return Model.get(); }
	Interpretation::FModelPtr Model;

	// Which music the controls change -------------------------------------------------------------------------------
	enum class EScope : uint8 { Everywhere, Piece, Section };
	EScope Scope = EScope::Everywhere;
	int32 Piece = 0, Section = 0;
	/** Pieces that are at least partly loaded. */
	TArray<int32> Pieces() const;
	FString PlaceKey(EScope Where, int32 InPiece, int32 InSection) const;
	bool HasOwn(EScope Where, int32 InPiece, int32 InSection = 0) const { return Book.Places.Contains(PlaceKey(Where, InPiece, InSection)); }
	const FInterpretationChoice& Effective(EScope Where, int32 InPiece, int32 InSection) const;
	const FInterpretationChoice& Current() const { return Effective(Scope, Piece, Section); }
	/** The settings of the chosen scope, made its own if they were not. */
	FInterpretationChoice& Write();
	void DropOwn();

	// Presets --------------------------------------------------------------------------------------------------------
	struct FListed { FString Id, Name, Note; bool bMine = false, bRecording = false; };
	TArray<FListed> Presets() const;
	bool Resolve(const FString& Id, FInterpretationChoice& Out) const;
	FString NameOf(const FString& Id) const;
	/** What the knobs would be without changes made by hand. */
	Interpretation::FStyle Origin(const FInterpretationChoice& Choice) const;
	void Choose(const FString& Id);
	void Blend(const FString& Second, float Mix);
	void Set(int32 Knob, float Value);
	void Reset(int32 Knob);
	void ResetAll();
	void UseRecording(const FString& Id, float Weight);
	void SwapSides();
	void CopyToOther();
	bool SaveAs(const FString& Name);
	bool Rename(const FString& Id, const FString& Name);
	void Remove(const FString& Id);
	void ToggleFavourite(const FString& Id);
	bool Export(const FString& Path) const;
	FString Import(const FString& Path);        // the new preset's id, or empty

	// Recordings ----------------------------------------------------------------------------------------------------
	TArray<FStudiedRecording> Recordings;
	void ListRecordings();
	/** Compare recordings with this score, and study those that belong to it. With a piece, look only there. */
	void Study(const TArray<FString>& Files, int32 InPiece = -1);
	void Confirm(const FString& Id);
	const FStudiedRecording* Find(const FString& Id) const;
	TSharedPtr<FPianoTool, ESPMode::ThreadSafe> Tool;
	FString Problem;

	// Performing ----------------------------------------------------------------------------------------------------
	static Interpretation::FAnalysisPtr Study(const Performer::FScore& Score, const TArray<FRecordedEvent>& Midi, const std::vector<Performer::FBeatPoint>& Clock, double BPM,
		const ScoreMap::FMap* Map, int32 FirstBar);
	std::vector<Interpretation::FRegion> Regions(const Interpretation::FAnalysis& Score) const;
	static FPlaybackPlan Play(const Interpretation::FAnalysis& Analysis, const std::vector<Interpretation::FRegion>& Regions, const Interpretation::FModel* Model, uint32 Seed,
		const Performer::FScore& Score, const TArray<FRecordedEvent>& Midi);
	/** For music the interpreter does not play, such as an orchestral score. */
	Performer::FOptions Simple() const;

	static FString Home() { return VisionPaths::Data(TEXT("Performance")); }
	static FString Own();                       // what the player made, apart from what can be worked out again
private:
	bool bWantsMap = false, bTriedMap = false;
	int32 FirstPage = 0, Cut = 0;
	void ReadMap();
	void Place();
	void SaveEdits() const;
	std::vector<Interpretation::FPick> Picks(const FInterpretationChoice& Choice) const;
	void Remember(const FString& Id);
	/** Settings that followed a recording play the natural style where that recording cannot be used. Returns whether it did. */
	static bool Neutralise(FInterpretationChoice& Choice);
};
