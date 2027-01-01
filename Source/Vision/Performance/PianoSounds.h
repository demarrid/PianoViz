#pragma once

#include "CoreMinimal.h"
#include "Performance/Interpretation.h"
#include "PianoSounds.generated.h"

/** How the piano sounds in one place: where it started from, what is mixed in, and what was changed by hand. */
USTRUCT()
struct FSoundChoice
{
	GENERATED_BODY()

	/** Empty while nothing was chosen. The style of playing may colour the tone then, as it always did. */
	UPROPERTY() FString Id;
	UPROPERTY() FString Second;
	UPROPERTY() float Mix = 0.f;
	/** The whole sound, once a control was moved by hand. */
	UPROPERTY() FString Own;

	bool IsChosen() const { return !Id.IsEmpty() || !Own.IsEmpty(); }
};

USTRUCT()
struct FNamedSound
{
	GENERATED_BODY()
	UPROPERTY() FString Name;
	UPROPERTY() FString Sound;
};

/** Everything about sound that is kept between sessions. */
USTRUCT()
struct FSoundBook
{
	GENERATED_BODY()

	UPROPERTY() int32 Version = 1;
	UPROPERTY() FSoundChoice Everywhere;
	/** Pieces with a sound of their own, by where they begin. */
	UPROPERTY() TMap<FString, FSoundChoice> Pieces;
	UPROPERTY() TArray<FNamedSound> Mine;
	UPROPERTY() bool bFollowRoom = false;
	UPROPERTY() bool bDetails = false;
	/** How much quieter than Neutral a sound has to be played to be as loud, so that it is measured only once. */
	UPROPERTY() TMap<FString, float> Trims;
};

/** A sound to choose from. The text is the one of Instrument/Sound.h. */
struct FPianoSound
{
	FString Id, Name, Note, Text, Recording, Guessed;
	bool bMine = false, bPlace = false;
	int32 Order = 0;
	/** Loudness of the recording, and of Felt playing the same notes. */
	float RecordingLoudness = 0, FeltLoudness = 0;
};

/** The sound of the piano, apart from how it is played. Lives on the game thread and never touches a note. */
class FPianoSounds
{
public:
	FSoundBook Book;
	double SaveAt = 0;

	void Load();
	bool Save();
	/** What the player should know about the sounds that were just loaded, once. */
	FString Notice;
	/** Called every frame: what is on the stand, and which room is on the screen (0 for none). */
	void Place(const FString& InPiece, int32 InRoom) { Piece = InPiece; Room = InRoom; if (Piece.IsEmpty()) bPieceOnly = false; }
	/** The tone of the playing style, heard as long as nothing was chosen, and the place to start from. */
	void Suggest(const Interpretation::FStyle& Style);
	/** What the instrument has to be told, or empty when it knows already. */
	FString Tell();
	/** Nothing was chosen, so the tone of the playing style is heard. */
	bool IsOpen() const { return !bNeutral && !Heard().IsChosen(); }

	// What the panel shows and changes -----------------------------------------------------------------------------
	bool bPieceOnly = false;
	const FString& PieceKey() const { return Piece; }
	bool IsWeighing() const { return bWeighing; }
	bool HasPiece() const { return !Piece.IsEmpty(); }
	bool HasOwn() const { return Book.Pieces.Contains(Piece); }
	const FSoundChoice& Current() const;
	FString Text(const FSoundChoice& Choice, bool bByHand = true) const;
	void Choose(const FString& Id);
	void Blend(const FString& Second, float Mix);
	float Get(int32 Param) const;
	/** The value before anything was changed by hand. */
	float Origin(int32 Param) const;
	void Set(int32 Param, float Value);
	void Undo();
	void Undo(int32 Param) { Set(Param, Origin(Param)); }
	void DropOwn();
	void Touch();

	// The sounds ----------------------------------------------------------------------------------------------------
	const TArray<FPianoSound>& List() const { return All; }
	const FPianoSound* Find(const FString& Id) const { return All.FindByPredicate([&](const auto& S) { return S.Id == Id; }); }
	const FPianoSound* OfRecording(const FString& File) const;
	FString NameOf(const FSoundChoice& Choice) const;
	bool SaveAs(const FString& Name);
	bool Rename(const FString& Id, const FString& Name);
	void Remove(const FString& Id);
	/** The name of the sound that goes with the room on the screen. */
	FString RoomSound() const;

	/** One side of a comparison. It is never saved. */
	bool bNeutral = false;
private:
	const FSoundChoice& Heard() const;
	FSoundChoice& Write();
	void Collect();
	void Weigh(const FString& Sound);
	/** What the panel shows: the chosen sound, or what the style suggests. */
	FString Shown(const FSoundChoice& Choice, bool bByHand = true) const { return Choice.IsChosen() ? Text(Choice, bByHand) : Suggestion; }
	TArray<FPianoSound> Factory, All;
	FString Piece, Told = TEXT("1"), Last, Suggestion = TEXT("1");
	Interpretation::FStyle Suggested;
	int32 Room = 0;
	float LastTrim = 0;
	double ChangedAt = 0;
	TSharedPtr<bool> Alive = MakeShared<bool>(true);
	bool bWeighing = false;
	mutable FSoundChoice RoomChoice;
};
