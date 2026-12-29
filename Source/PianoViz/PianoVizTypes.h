#pragma once

#include "CoreMinimal.h"
#include "PianoVizTypes.generated.h"

UENUM(BlueprintType)
enum class EPianoVizMode : uint8
{
	Live      UMETA(DisplayName = "Live"),
	Playback  UMETA(DisplayName = "Playback"),
	Recording UMETA(DisplayName = "Recording"),
};

/** One note event parsed from a MIDI or MusicXML score file. */
USTRUCT(BlueprintType)
struct FNoteEvent
{
	GENERATED_BODY()

	/** MIDI pitch (0-127) */
	UPROPERTY(BlueprintReadOnly, Category = "PianoViz")
	int32 MidiNote = 0;

	/** Start position in beats from the beginning of the piece */
	UPROPERTY(BlueprintReadOnly, Category = "PianoViz")
	float StartBeat = 0.f;

	/** Duration in beats */
	UPROPERTY(BlueprintReadOnly, Category = "PianoViz")
	float DurationBeats = 0.f;

	/** 0 = treble (right hand), 1 = bass (left hand) */
	UPROPERTY(BlueprintReadOnly, Category = "PianoViz")
	int32 Staff = 0;

	UPROPERTY(BlueprintReadOnly, Category = "PianoViz")
	int32 MeasureIndex = 0;

	/** 0 = right, 1 = left, -1 when the file does not say. Staff may be a guess, this never is. */
	int32 Hand = -1;
};

/** One note event captured during live recording. */
USTRUCT(BlueprintType)
struct FRecordedEvent
{
	GENERATED_BODY()

	UPROPERTY(BlueprintReadOnly, Category = "PianoViz")
	int32 MidiNote = 0;

	UPROPERTY(BlueprintReadOnly, Category = "PianoViz")
	int32 Velocity = 0;

	/** Seconds since recording started */
	UPROPERTY(BlueprintReadOnly, Category = "PianoViz")
	double TimestampSeconds = 0.;

	UPROPERTY(BlueprintReadOnly, Category = "PianoViz")
	bool bIsNoteOn = true;

	/** MIDI channel, 0-15. The live player uses 0. */
	int32 Channel = 0;

	/** Nonzero for anything but a note, such as a pedal: the MIDI status without
	    its channel. MidiNote and Velocity then hold the two data bytes. */
	int32 Status = 0;

	/** 0 = right, 1 = left, -1 when unknown. */
	int32 Hand = -1;

	/** The written note this plays, or -1. */
	int32 Source = -1;
};

/** Delegates broadcast by UNoteManagerSubsystem for any subscriber. */
DECLARE_DYNAMIC_MULTICAST_DELEGATE_TwoParams(FOnNoteOnDelegate,  int32, MidiNote, int32, Velocity);
DECLARE_DYNAMIC_MULTICAST_DELEGATE_OneParam(FOnNoteOffDelegate,  int32, MidiNote);
DECLARE_DYNAMIC_MULTICAST_DELEGATE_TwoParams(FOnScoreNoteMatchedDelegate, int32, MidiNote, bool, bCorrect);
