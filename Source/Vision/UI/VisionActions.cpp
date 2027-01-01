#include "UI/VisionActions.h"

#include "GameFramework/PlayerController.h"
#include "PianoPreferences.h"

namespace Vision
{
namespace
{
FChord KeyOf(const FKey& Key, bool bCtrl = false, bool bShift = false)
{
	FChord Chord;
	Chord.Key = Key;
	Chord.bCtrl = bCtrl;
	Chord.bShift = bShift;
	return Chord;
}

TArray<FActionInfo> BuildActions()
{
	// Letters are words while a text field has the keys, and nothing acts behind the reader card.
	constexpr uint32 Letter = EWhen::Typing | EWhen::Reader;
	constexpr uint32 Recording = EWhen::Recording;
	TArray<FActionInfo> List;
	const auto Add = [&List](EAction Id, const FString& Name, const TCHAR* Group, FChord First, FChord Second, uint32 Need, uint32 Forbid, uint32 Panels)
	{
		FActionInfo& Info = List.AddDefaulted_GetRef();
		Info.Id = Id;
		Info.Name = Name;
		Info.Group = Group;
		Info.Keys[0] = First;
		Info.Keys[1] = Second;
		Info.Need = Need;
		Info.Forbid = Forbid;
		Info.Panels = Panels;
		return &Info;
	};
	const FChord No;
	const TCHAR* PlayingGroup = TEXT("Playing");
	const TCHAR* RepeatGroup = TEXT("Repeat a passage");
	const TCHAR* LookGroup = TEXT("Look");
	const TCHAR* FilesGroup = TEXT("Files and takes");
	const TCHAR* PanelsGroup = TEXT("Panels and views");
	const TCHAR* CompareGroup = TEXT("Interpretation and sound");

	Add(EAction::Help, TEXT("Keyboard shortcuts"), PanelsGroup, KeyOf(EKeys::F1), No, 0, EWhen::Reader, EPanel::All);
	Add(EAction::Close, TEXT("Close the panel, or leave cinematic mode"), PanelsGroup, KeyOf(EKeys::Escape), No, 0, 0, EPanel::All);
	Add(EAction::PlayPause, TEXT("Play or pause"), PlayingGroup, KeyOf(EKeys::SpaceBar), No, 0, Recording | Letter, EPanel::All);
	Add(EAction::Home, TEXT("Go to the beginning"), PlayingGroup, KeyOf(EKeys::Home), No, EWhen::Playback, Recording | Letter, EPanel::None);
	Add(EAction::Back, TEXT("Back 5 seconds"), PlayingGroup, KeyOf(EKeys::Left), No, EWhen::Playback, Recording | Letter, EPanel::None);
	Add(EAction::Forward, TEXT("Forward 5 seconds"), PlayingGroup, KeyOf(EKeys::Right), No, EWhen::Playback, Recording | Letter, EPanel::None);
	Add(EAction::Slower, TEXT("Slower"), PlayingGroup, KeyOf(EKeys::Down), No, 0, Recording | Letter, EPanel::None);
	Add(EAction::Faster, TEXT("Faster"), PlayingGroup, KeyOf(EKeys::Up), No, 0, Recording | Letter, EPanel::None);

	Add(EAction::LoopStart, TEXT("Mark where the loop starts"), RepeatGroup, KeyOf(EKeys::LeftBracket), No, 0, Recording | Letter, EPanel::None);
	Add(EAction::LoopEnd, TEXT("Mark where the loop ends"), RepeatGroup, KeyOf(EKeys::RightBracket), No, 0, Recording | Letter, EPanel::None);
	Add(EAction::LoopToggle, TEXT("Turn the loop on or off"), RepeatGroup, KeyOf(EKeys::R), No, 0, Recording | Letter, EPanel::None);
	Add(EAction::LoopClear, TEXT("Clear the loop"), RepeatGroup, KeyOf(EKeys::Backslash), No, 0, Recording | Letter, EPanel::None);

	Add(EAction::ToggleSheet, TEXT("Show or hide the sheet music"), LookGroup, KeyOf(EKeys::N), No, 0, EWhen::Cinema | Recording | Letter, EPanel::None);
	Add(EAction::ToggleLine, TEXT("Show or hide the moving line"), LookGroup, KeyOf(EKeys::N), No, EWhen::Cinema, EWhen::Scene | Recording | Letter, EPanel::None);
	Add(EAction::NoteDisplay, TEXT("Change how notes are shown"), LookGroup, KeyOf(EKeys::M), No, 0, EWhen::Scene | Recording | Letter, EPanel::None);
	Add(EAction::Practice, TEXT("Change guided practice (Off, Both hands, Left, Right)"), PlayingGroup, KeyOf(EKeys::P), No, 0, Recording | Letter, EPanel::None);
	Add(EAction::Style, TEXT("Switch between As written and Expressive"), PlayingGroup, KeyOf(EKeys::B), No, 0, Recording | Letter, EPanel::None);
	Add(EAction::OctaveDown, TEXT("Computer piano: octave down"), LookGroup, KeyOf(EKeys::Z), No, 0, Recording | Letter, EPanel::None);
	Add(EAction::OctaveUp, TEXT("Computer piano: octave up"), LookGroup, KeyOf(EKeys::X), No, 0, Recording | Letter, EPanel::None);
	const FKey Numbers[] = {EKeys::One, EKeys::Two, EKeys::Three, EKeys::Four, EKeys::Five, EKeys::Six};
	for (int32 I = 0; I < 6; ++I)
		Add(EAction(int32(EAction::Preset1) + I), TEXT("Apply preset ") + FPianoPreferences::FactoryName(I), LookGroup, KeyOf(Numbers[I]), No, 0, Recording | Letter, EPanel::None);
	Add(EAction::UndoLook, TEXT("Undo the last preset or reset"), LookGroup, KeyOf(EKeys::Z, true), No, 0, Letter, EPanel::Settings);

	Add(EAction::Open, TEXT("Open a file"), FilesGroup, KeyOf(EKeys::F2), KeyOf(EKeys::O, true), 0, Recording | EWhen::Reader, EPanel::None);
	Add(EAction::Sheets, TEXT("Sheets: saved passages"), FilesGroup, KeyOf(EKeys::F3), No, 0, Recording | EWhen::Reader, EPanel::All);
	Add(EAction::Record, TEXT("Record a take, or finish it"), FilesGroup, KeyOf(EKeys::F4), No, 0, EWhen::Reader, EPanel::None);
	Add(EAction::Save, TEXT("Save the take as MIDI and save settings"), FilesGroup, KeyOf(EKeys::S, true), No, 0, Letter, EPanel::All);
	Add(EAction::Live, TEXT("Return to live playing"), FilesGroup, KeyOf(EKeys::BackSpace), No, 0, Recording | Letter, EPanel::None);

	Add(EAction::Presets, TEXT("Presets"), PanelsGroup, KeyOf(EKeys::F5), No, 0, EWhen::Reader, EPanel::All);
	Add(EAction::Lighting, TEXT("Change the lighting"), PanelsGroup, KeyOf(EKeys::F6), No, 0, EWhen::Reader, EPanel::None);
	Add(EAction::Sky, TEXT("Perspective sky view"), PanelsGroup, KeyOf(EKeys::F7), No, 0, EWhen::Reader, EPanel::None);
	Add(EAction::Settings, TEXT("Settings"), PanelsGroup, KeyOf(EKeys::F8), No, 0, EWhen::Reader, EPanel::All);
	Add(EAction::Cinema, TEXT("Cinematic mode"), PanelsGroup, KeyOf(EKeys::F9), No, 0, Recording | EWhen::Reader, EPanel::None);
	Add(EAction::Interpretation, TEXT("Interpretation panel"), CompareGroup, KeyOf(EKeys::I), No, 0, Recording | Letter, EPanel::All);
	Add(EAction::Sound, TEXT("Sound panel"), CompareGroup, KeyOf(EKeys::V), No, 0, Letter, EPanel::All);
	Add(EAction::CompareSound, TEXT("Compare the sound: yours, Neutral, the recording"), CompareGroup, KeyOf(EKeys::Q), No, 0, Recording | Letter, EPanel::Sound);
	Add(EAction::SwapSides, TEXT("Swap the two interpretations being compared"), CompareGroup, KeyOf(EKeys::C), No, EWhen::Score, Recording | Letter, EPanel::Interpretation);
	Add(EAction::PreviousPiece, TEXT("Previous piece"), CompareGroup, KeyOf(EKeys::PageUp), No, EWhen::Score, Recording | Letter, EPanel::Interpretation);
	Add(EAction::NextPiece, TEXT("Next piece"), CompareGroup, KeyOf(EKeys::PageDown), No, EWhen::Score, Recording | Letter, EPanel::Interpretation);
	// H stays a key of the computer piano. The music theory layer wires this entry up.
	Add(EAction::Analysis, TEXT("Change the harmony analysis"), LookGroup, KeyOf(EKeys::H, false, true), No, EWhen::Sheet, Letter, EPanel::None)->bReserved = true;
	return List;
}
}

FString FChord::Describe() const
{
	if (!IsSet()) return FString();
	FString Name;
	if (Key == EKeys::SpaceBar) Name = TEXT("Space");
	else if (Key == EKeys::Escape) Name = TEXT("Esc");
	else if (Key == EKeys::BackSpace) Name = TEXT("Backspace");
	else if (Key == EKeys::LeftBracket) Name = TEXT("[");
	else if (Key == EKeys::RightBracket) Name = TEXT("]");
	else if (Key == EKeys::Backslash) Name = TEXT("\\");
	else if (Key == EKeys::PageUp) Name = TEXT("Page Up");
	else if (Key == EKeys::PageDown) Name = TEXT("Page Down");
	else if (Key == EKeys::Up) Name = TEXT("Up arrow");
	else if (Key == EKeys::Down) Name = TEXT("Down arrow");
	else if (Key == EKeys::Left) Name = TEXT("Left arrow");
	else if (Key == EKeys::Right) Name = TEXT("Right arrow");
	else if (Key == EKeys::One) Name = TEXT("1");
	else if (Key == EKeys::Two) Name = TEXT("2");
	else if (Key == EKeys::Three) Name = TEXT("3");
	else if (Key == EKeys::Four) Name = TEXT("4");
	else if (Key == EKeys::Five) Name = TEXT("5");
	else if (Key == EKeys::Six) Name = TEXT("6");
	else Name = Key.GetDisplayName().ToString();
	FString Out;
	if (bCtrl) Out += TEXT("Ctrl+");
	if (bAlt) Out += TEXT("Alt+");
	if (bShift) Out += TEXT("Shift+");
	return Out + Name;
}

const TArray<FActionInfo>& Actions()
{
	static const TArray<FActionInfo> List = BuildActions();
	return List;
}

const FActionInfo& Find(EAction Id)
{
	static const FActionInfo Missing;
	for (const FActionInfo& Info : Actions()) if (Info.Id == Id) return Info;
	return Missing;
}

FString KeyText(EAction Id)
{
	const FActionInfo& Info = Find(Id);
	FString Out = Info.Keys[0].Describe();
	if (Info.Keys[1].IsSet()) Out += TEXT(" or ") + Info.Keys[1].Describe();
	return Out;
}

FString Hint(const FString& Words, EAction Id)
{
	const FString Keys = KeyText(Id);
	return Keys.IsEmpty() ? Words : FString::Printf(TEXT("%s (%s)"), *Words, *Keys);
}

FString Hint(EAction Id)
{
	return Hint(Find(Id).Name, Id);
}

FString Where(const FActionInfo& Info)
{
	TArray<FString> Parts;
	if (Info.Need & EWhen::Playback) Parts.Add(TEXT("during playback"));
	if (Info.Need & EWhen::Cinema) Parts.Add(TEXT("in cinematic mode"));
	if (Info.Forbid & EWhen::Cinema) Parts.Add(TEXT("outside cinematic mode"));
	if (Info.Need & EWhen::Sheet) Parts.Add(TEXT("while the sheet music is shown"));
	if (Info.Need & EWhen::Score) Parts.Add(TEXT("with a score open"));
	if (Info.Forbid & EWhen::Scene) Parts.Add(TEXT("not over a rendered piano"));
	if (Info.Forbid & EWhen::Recording) Parts.Add(TEXT("not while recording"));
	if (Info.Panels == EPanel::All) Parts.Add(TEXT("also with a panel open"));
	else if (Info.Panels == EPanel::Settings) Parts.Add(TEXT("also in Settings"));
	else if (Info.Panels == EPanel::Sound) Parts.Add(TEXT("also in the Sound panel"));
	else if (Info.Panels == EPanel::Interpretation) Parts.Add(TEXT("also in the Interpretation panel"));
	if (Info.bReserved) Parts.Add(TEXT("needs the music theory layer"));
	if (Parts.IsEmpty()) return TEXT("Anywhere");
	FString Out = FString::Join(Parts, TEXT(", "));
	Out[0] = FChar::ToUpper(Out[0]);
	return Out;
}

bool Allowed(const FActionInfo& Info, uint32 State, uint32 OpenPanels)
{
	if ((State & Info.Need) != Info.Need || (State & Info.Forbid) != 0) return false;
	return OpenPanels == EPanel::None || (OpenPanels & Info.Panels) != 0;
}

bool WasPressed(const FActionInfo& Info, const APlayerController& Player)
{
	const bool bCtrl = Player.IsInputKeyDown(EKeys::LeftControl) || Player.IsInputKeyDown(EKeys::RightControl);
	const bool bShift = Player.IsInputKeyDown(EKeys::LeftShift) || Player.IsInputKeyDown(EKeys::RightShift);
	const bool bAlt = Player.IsInputKeyDown(EKeys::LeftAlt) || Player.IsInputKeyDown(EKeys::RightAlt);
	for (const FChord& Chord : Info.Keys)
		if (Chord.IsSet() && Chord.bCtrl == bCtrl && Chord.bShift == bShift && Chord.bAlt == bAlt && Player.WasInputKeyJustPressed(Chord.Key))
			return true;
	return false;
}

const TArray<FPianoKey>& ComputerPianoKeys()
{
	// One octave and a little more, laid out like a piano: the home row is white, the row above black.
	static const TArray<FPianoKey> Keys = {
		{ EKeys::A, 0 },  { EKeys::W, 1 },  { EKeys::S, 2 },  { EKeys::E, 3 },
		{ EKeys::D, 4 },  { EKeys::F, 5 },  { EKeys::T, 6 },  { EKeys::G, 7 },
		{ EKeys::Y, 8 },  { EKeys::H, 9 },  { EKeys::U, 10 }, { EKeys::J, 11 },
		{ EKeys::K, 12 }, { EKeys::O, 13 }, { EKeys::L, 14 },
	};
	return Keys;
}

TArray<FString> Check()
{
	TArray<FString> Problems;
	const TArray<FActionInfo>& List = Actions();
	for (int32 I = 0; I < int32(EAction::Num); ++I)
		if (Find(EAction(I)).Id != EAction(I)) Problems.Add(FString::Printf(TEXT("Action %d is missing from the table"), I));
	for (int32 A = 0; A < List.Num(); ++A)
	{
		for (const FChord& Chord : List[A].Keys)
		{
			if (!Chord.IsSet()) continue;
			// The piano takes a letter pressed alone, so a command needs Ctrl, Alt or Shift on it.
			if (!Chord.bCtrl && !Chord.bAlt && !Chord.bShift)
				for (const FPianoKey& Piano : ComputerPianoKeys())
					if (Piano.Key == Chord.Key)
						Problems.Add(FString::Printf(TEXT("%s uses %s, a key of the computer piano"), *List[A].Name, *Chord.Describe()));
			for (int32 B = A + 1; B < List.Num(); ++B)
			{
				// Two actions may share a key only where one needs what the other forbids.
				const bool bApart = (List[A].Need & List[B].Forbid) || (List[B].Need & List[A].Forbid);
				if (bApart) continue;
				for (const FChord& Other : List[B].Keys)
					if (Other.IsSet() && Other.SameAs(Chord))
						Problems.Add(FString::Printf(TEXT("%s and %s both use %s"), *List[A].Name, *List[B].Name, *Chord.Describe()));
			}
		}
	}
	return Problems;
}
}
