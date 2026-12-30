#include "UI/MainMenuWidget.h"
#if !UE_BUILD_SHIPPING
#include "GameFramework/PlayerController.h"
#include "InputKeyEventArgs.h"
#include "TimerManager.h"
#include "UI/RecitalSettings.h"
#include "Subsystems/NoteManagerSubsystem.h"
#include "Parsing/SheetMusicParser.h"

// Run only in an offscreen instance without a score. All writes use Saved/Tests.
void UMainMenuWidget::ProbeControls()
{
	auto* NM = GetNoteManager();
	if (!NM || !GetWorld()) return;
	auto Schedule = [this](float At,TFunction<void()> Job)
	{
		FTimerHandle Timer;
		GetWorld()->GetTimerManager().SetTimer(Timer,FTimerDelegate::CreateWeakLambda(this,[Job](){Job();}),At,false);
	};
	auto Press = [this,Schedule](FKey Key,float At,float Length=.09f)
	{
		auto Input = [this,Key](EInputEvent Event)
		{
			if (auto* Player=GetOwningPlayer())
				Player->InputKey(FInputKeyEventArgs(nullptr,FInputDeviceId::CreateFromInternalId(0),Key,Event,
					Event==IE_Pressed ? 1.f : 0.f,false,FPlatformTime::Cycles64()));
		};
		Schedule(At,[Input](){Input(IE_Pressed);});
		Schedule(At+Length,[Input](){Input(IE_Released);});
	};
	Press(EKeys::F4,.55f);
	Press(EKeys::A,.95f,.46f);
	Press(EKeys::LeftControl,1.65f,.36f);
	Press(EKeys::S,1.8f);
	Press(EKeys::F5,2.25f);
	Press(EKeys::D,2.6f);
	Press(EKeys::Escape,2.9f);
	Schedule(3.22f,[NM]()
	{
		UE_LOG(LogTemp,Display,TEXT("Studio input check %s: recording=%d events=%d typing=%d status=%s"),
			NM->IsRecording() && NM->GetRecordingBuffer().Num()==2 && !NM->bTyping && !NM->MidiStatus.IsEmpty() ? TEXT("passed") : TEXT("failed"),
			NM->IsRecording(),NM->GetRecordingBuffer().Num(),NM->bTyping,*NM->MidiStatus);
	});
	Press(EKeys::F4,3.4f);
	Press(EKeys::P,3.8f);
	Schedule(3.95f,[NM](){ NM->Look.bLead=false; });
	Press(EKeys::SpaceBar,4.1f);
	Press(EKeys::D,5.35f);
	Schedule(5.65f,[NM]()
	{
		UE_LOG(LogTemp,Display,TEXT("Studio wrong key check %s: %s"),NM->IsWaiting() ? TEXT("passed") : TEXT("failed"),*NM->PracticePrompt());
	});
	Press(EKeys::A,5.95f,.3f);
	Schedule(6.45f,[NM]()
	{
		UE_LOG(LogTemp,Display,TEXT("Studio right key check %s: %.3f"),!NM->IsWaiting() && NM->GetPosition()>.6 ? TEXT("passed") : TEXT("failed"),NM->GetPosition());
		TArray<FString> Paths;
		const FString Folder=FPianoStudio::Directory()/TEXT("Takes");
		IFileManager::Get().FindFiles(Paths,*(Folder/TEXT("Take *.mid")),true,false);
		Paths.Sort();
		if (Paths.IsEmpty()) return;
		auto Score=USheetMusicParser::ParseFile(FPaths::ConvertRelativePathToFull(Folder/Paths.Last()));
		const auto& Record=NM->GetRecordingBuffer();
		bool Good=Score.bSuccess && Score.Notes.Num()==1 && Score.Performance.Num()==Record.Num() && Record.Num()==2;
		for (int I=0; Good && I<Record.Num(); ++I)
		{
			const auto& Event=Score.Performance[I];
			Good=Event.MidiNote==Record[I].MidiNote && FMath::Abs(Event.TimestampSeconds-Record[I].TimestampSeconds)<.002;
		}
		UE_LOG(LogTemp,Display,TEXT("Studio take reimport %s: %d notes, %d events"),Good ? TEXT("passed") : TEXT("failed"),Score.Notes.Num(),Score.Performance.Num());
	});
}
#endif
