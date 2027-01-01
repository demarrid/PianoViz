#pragma once

#include "CoreMinimal.h"
#include "InputCoreTypes.h"

class APlayerController;

/**
 * Every command the player can give from the keyboard, in one table.
 *
 * The HUD reads keys only through this table, the Shortcuts page and every tooltip take their
 * key text from it, and a check at startup makes sure that no two commands share a key where both
 * could act, and that no command uses a letter of the computer piano.
 */
namespace Vision
{
enum class EAction : uint8
{
	Help, Close, PlayPause, Home, Back, Forward, Slower, Faster,
	LoopStart, LoopEnd, LoopToggle, LoopClear,
	ToggleSheet, ToggleLine, NoteDisplay, Practice, Style, OctaveDown, OctaveUp,
	Preset1, Preset2, Preset3, Preset4, Preset5, Preset6, UndoLook,
	Open, Sheets, Record, Save, Live, Presets, Lighting, Sky, Settings, Cinema,
	Interpretation, Sound, CompareSound, SwapSides, PreviousPiece, NextPiece,
	Analysis, Num
};

/** What is true right now. An action names what must be true (Need) and what must not be (Forbid). */
namespace EWhen
{
	enum : uint32
	{
		Recording = 1 << 0,
		Playback = 1 << 1,
		Cinema = 1 << 2,
		/** A rendered piano fills the screen instead of the score. */
		Scene = 1 << 3,
		/** The sheet strip or the score view is on the screen. */
		Sheet = 1 << 4,
		/** A text field or the sheets panel has the keys, so letters are words, not commands. */
		Typing = 1 << 5,
		/** The PDF reader card waits for an answer, or a score is being read. */
		Reader = 1 << 6,
		Score = 1 << 7,
	};
}

/** The panels an action still works in. With none open every action may act. */
namespace EPanel
{
	enum : uint32
	{
		None = 0,
		Settings = 1 << 0,
		Sheets = 1 << 1,
		Interpretation = 1 << 2,
		Sound = 1 << 3,
		All = Settings | Sheets | Interpretation | Sound,
	};
}

struct FChord
{
	FKey Key;
	bool bCtrl = false, bShift = false, bAlt = false;
	bool IsSet() const { return Key.IsValid(); }
	/** "Ctrl+S", "Space", "[". */
	FString Describe() const;
	bool SameAs(const FChord& Other) const { return Key == Other.Key && bCtrl == Other.bCtrl && bShift == Other.bShift && bAlt == Other.bAlt; }
};

struct FActionInfo
{
	EAction Id = EAction::Num;
	/** What it does, in the words of the player: "Open a file". */
	FString Name;
	/** The heading it goes under on the Shortcuts page. */
	const TCHAR* Group = TEXT("");
	FChord Keys[2];
	uint32 Need = 0, Forbid = 0;
	uint32 Panels = EPanel::None;
	/** Listed and checked, but only acts in a build that has the feature (the harmony analysis). */
	bool bReserved = false;
};

/** The whole table, in the order of the Shortcuts page. */
const TArray<FActionInfo>& Actions();
const FActionInfo& Find(EAction Id);
/** "F2 or Ctrl+O". Empty when the action has no key. */
FString KeyText(EAction Id);
/** "Open a file (F2 or Ctrl+O)", the one format of every tooltip and key hint. */
FString Hint(EAction Id);
/** The same with other words in front: Hint(TEXT("Open a PDF, MIDI or MusicXML file"), EAction::Open). */
FString Hint(const FString& Words, EAction Id);
/** "Playback only, not while recording", for the Shortcuts page. */
FString Where(const FActionInfo& Info);
/** True when the action may act with this state and these panels open. */
bool Allowed(const FActionInfo& Info, uint32 State, uint32 OpenPanels);
/** True when one of the action's keys was pressed this frame, with exactly its modifiers. */
bool WasPressed(const FActionInfo& Info, const APlayerController& Player);

/** The letters of the computer piano, from C up, and the semitone each plays above the typing octave. */
struct FPianoKey { FKey Key; int32 Offset; };
const TArray<FPianoKey>& ComputerPianoKeys();

/** Empty when the table is sound. Otherwise one line per clash. */
TArray<FString> Check();
}
