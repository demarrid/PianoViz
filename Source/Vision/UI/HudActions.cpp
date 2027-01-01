#include "UI/MainMenuWidget.h"

#include "Actors/PianoManager.h"
#include "EngineUtils.h"
#include "GameFramework/PlayerController.h"
#include "Subsystems/NoteManagerSubsystem.h"
#include "UI/PdfReaderCard.h"
#include "UI/RecitalInterpretation.h"
#include "UI/RecitalSections.h"
#include "UI/RecitalSettings.h"
#include "UI/RecitalSound.h"
#include "UI/SheetMusicWidget.h"

using Vision::EAction;

uint8 UMainMenuWidget::OpenPanels() const
{
	uint8 Open = Vision::EPanel::None;
	if (IsOpen(Preferences)) Open |= Vision::EPanel::Settings;
	if (IsOpen(Sections)) Open |= Vision::EPanel::Sheets;
	if (IsOpen(Interpretation)) Open |= Vision::EPanel::Interpretation;
	if (IsOpen(SoundPanel)) Open |= Vision::EPanel::Sound;
	return Open;
}

uint16 UMainMenuWidget::ActionState(const UNoteManagerSubsystem& NM) const
{
	using namespace Vision;
	uint16 State = 0;
	if (NM.IsRecording()) State |= EWhen::Recording;
	if (NM.GetMode() == EVisionMode::Playback) State |= EWhen::Playback;
	if (NM.bCinema) State |= EWhen::Cinema;
	if (NM.InRenderedScene()) State |= EWhen::Scene;
	if (IsOpen(SheetMusic)) State |= EWhen::Sheet;
	if (NM.bTyping) State |= EWhen::Typing;
	if (ReaderCard->IsAsking() || bImporting) State |= EWhen::Reader;
	if (NM.HasPerformance()) State |= EWhen::Score;
	return State;
}

APianoManager* UMainMenuWidget::GetStage()
{
	if (!Stage.IsValid() && GetWorld())
		for (TActorIterator<APianoManager> It(GetWorld()); It; ++It) { Stage = *It; break; }
	return Stage.Get();
}

void UMainMenuWidget::PollActions(UNoteManagerSubsystem& NM, const APlayerController& Player)
{
	// The state is read once, so an action cannot hand its key on to another that it just made possible.
	const uint16 State = ActionState(NM);
	const uint8 Panels = OpenPanels();
	for (const Vision::FActionInfo& Info : Vision::Actions())
		if (Vision::Allowed(Info, State, Panels) && Vision::WasPressed(Info, Player))
			RunAction(Info.Id);
}

void UMainMenuWidget::RunAction(EAction Action)
{
	UNoteManagerSubsystem* NM = GetNoteManager();
	if (!NM) return;
	switch (Action)
	{
	case EAction::Help: OnShortcutsClicked(); break;
	case EAction::Close:
		if (IsOpen(Sections)) ShowSections(false);
		else if (IsOpen(Preferences)) ToggleSettings();
		else if (IsOpen(Interpretation)) ShowInterpretation(false);
		else if (IsOpen(SoundPanel)) ShowSound(false);
		else if (NM->bCinema) ToggleCinema();
		break;
	case EAction::PlayPause: NM->TogglePlayback(); break;
	case EAction::Home: NM->Seek(0.); break;
	case EAction::Back: NM->Seek(NM->GetPosition() - 5.); break;
	case EAction::Forward: NM->Seek(NM->GetPosition() + 5.); break;
	case EAction::Slower: NM->StepTempo(-1); break;
	case EAction::Faster: NM->StepTempo(1); break;
	case EAction::LoopStart: NM->SetLoopPoint(false); break;
	case EAction::LoopEnd: NM->SetLoopPoint(true); break;
	case EAction::LoopToggle: NM->ToggleLoop(); break;
	case EAction::LoopClear: NM->ClearLoop(); break;
	case EAction::ToggleSheet: NM->Look.bSheet = !NM->Look.bSheet; NM->QueueSave(); break;
	case EAction::ToggleLine: NM->Look.bScoreLine = !NM->Look.bScoreLine; NM->QueueSave(); break;
	case EAction::NoteDisplay: NM->CycleNoteView(); break;
	case EAction::Practice: NM->Look.Practice = NM->Look.Practice ? 0 : 1; NM->ApplyPreferences(); break;
	case EAction::Style: NM->SetMLPlayback(!NM->UsesML()); break;
	case EAction::OctaveDown:
	case EAction::OctaveUp:
		NM->Look.Octave = FMath::Clamp(NM->Look.Octave + (Action == EAction::OctaveUp ? 1.f : -1.f), 1.f, 6.f);
		NM->QueueSave();
		break;
	case EAction::Preset1: case EAction::Preset2: case EAction::Preset3:
	case EAction::Preset4: case EAction::Preset5: case EAction::Preset6:
		NM->Look = FPianoPreferences::Factory(int32(Action) - int32(EAction::Preset1));
		NM->ApplyPreferences();
		break;
	case EAction::UndoLook: break;
	case EAction::Open: if (!bImporting) OnImportScoreClicked(); break;
	case EAction::Sheets: if (!bImporting) OnSectionsClicked(); break;
	case EAction::Record:
		if (bImporting) break;
		if (NM->IsRecording()) OnStopRecordClicked();
		else if (!NM->bMatching) OnStartRecordClicked();
		break;
	case EAction::Save: if (!bImporting) OnSaveClicked(); break;
	case EAction::Live: OnLiveModeClicked(); break;
	case EAction::Presets: OnPresetsClicked(); break;
	case EAction::Lighting: if (auto* Piano = GetStage()) Piano->CycleLighting(); break;
	case EAction::Sky: if (auto* Piano = GetStage()) Piano->ToggleSky(); break;
	case EAction::Settings: ToggleSettings(); break;
	case EAction::Cinema: ToggleCinema(); break;
	case EAction::Interpretation: OnInterpretationClicked(); break;
	case EAction::Sound: OnSoundClicked(); break;
	case EAction::CompareSound: CompareSound(); break;
	case EAction::SwapSides:
		NM->Interpreter.SwapSides();
		if (IsOpen(Interpretation)) Interpretation->Refresh();
		break;
	case EAction::PreviousPiece:
	case EAction::NextPiece:
		if (NM->Interpreter.bMap)
		{
			// Back goes to the beginning of this piece first.
			const auto& Mind = NM->Interpreter;
			const int32 At = NM->GetSourceBar(), Piece = FMath::Max(0, Mind.Map.PieceAt(At));
			const int32 To = Action == EAction::NextPiece ? Piece + 1 : At > FMath::Max(Mind.Map.Pieces[Piece].Bar, Mind.FirstBar) ? Piece : Piece - 1;
			if (Mind.Pieces().Contains(To)) NM->SeekSourceBar(FMath::Max(Mind.FirstBar, Mind.Map.Pieces[To].Bar));
		}
		break;
	case EAction::Analysis:
		// Wired up by the music theory layer: cycle the analysis and say which one is shown.
		break;
	case EAction::Num: break;
	}
}
