// The "Updates & extras" page of Settings, and what the HUD says about a new version.
#include "Release/VisionRelease.h"
#include "Subsystems/NoteManagerSubsystem.h"
#include "UI/MainMenuWidget.h"
#include "UI/RecitalSettings.h"
#include "UI/RecitalStyle.h"
#include "UI/RecitalWidgets.h"
#include "VisionDialogs.h"
#include "VisionPaths.h"

#include "Kismet/KismetSystemLibrary.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/Text/STextBlock.h"

using namespace Recital;

namespace
{
FString VisionSize(int64 Bytes)
{
	return Bytes >= 1000000000 ? FString::Printf(TEXT("%.1f GB"), Bytes / 1e9) : FString::Printf(TEXT("%lld MB"), FMath::Max<int64>(1, Bytes / 1000000));
}

/** "1.1" for 1.1.0, as a person says it. */
FString VisionShort(const FString& Version) { return Version.EndsWith(TEXT(".0")) && !Version.Contains(TEXT("-")) ? Version.LeftChop(2) : Version; }

TSharedRef<STextBlock> VisionWords(const FString& Value, FLinearColor Tint = Mist, float Size = 12)
{
	return SNew(STextBlock).Font(Recital::UI(Size)).ColorAndOpacity(Tint).AutoWrapText(true).Text(FText::FromString(Value));
}
}

TSharedRef<SWidget> URecitalSettings::ReleasePage(UNoteManagerSubsystem* NM)
{
	auto& Release = FVisionRelease::Get();
	using EState = FVisionRelease::EState;
	const TSharedRef<SVerticalBox> Body = SNew(SVerticalBox);
	const auto Add = [&Body](const TSharedRef<SWidget>& Widget, float Above = 0.f) { Body->AddSlot().AutoHeight().Padding(0, Above, 0, 0)[Widget]; };
	/** Words on the left, buttons on the right. */
	const auto Beside = [&Add](const TSharedRef<SWidget>& Words, std::initializer_list<TSharedRef<SWidget>> Buttons, float Above)
	{
		const TSharedRef<SHorizontalBox> Row = SNew(SHorizontalBox) +SHorizontalBox::Slot().FillWidth(1).VAlign(VAlign_Center).Padding(0, 0, 16, 0)[Words];
		for (const TSharedRef<SWidget>& One : Buttons) Row->AddSlot().AutoWidth().VAlign(VAlign_Center).Padding(7, 0, 0, 0)[One];
		Add(Row, Above);
	};
	const auto Check = [this, NM]() { NM->Studio.LastCheck = FDateTime::UtcNow().ToUnixTimestamp(); NM->QueueSave(); FVisionRelease::Get().Check(NM->Studio.bPreviews, true); Refresh(); };

	// The version, and a newer one.
	Add(Label(TEXT("Vision ") + VisionPaths::Version(), 20, Brass), 6);
	const bool bLocalSelected = Release.HasLocalSelection();
	const bool bLocalSession = Release.IsLocalSession();
	if (!Release.CanUpdate())
	{
		Add(VisionWords(bLocalSession ? TEXT("Running a local developer build. GitHub release updates are paused.")
			: bLocalSelected ? TEXT("The next launch uses your selected local build. GitHub release updates are paused.")
			: TEXT("This Vision runs from source or an unpackaged build. Build it locally to update it."), Jade, 14), 8);
	}
	else
	{
		const FString New = TEXT("Vision ") + VisionShort(Release.Next);
		switch (Release.State)
		{
		case EState::Available:
		case EState::Ready:
		{
			const auto Later = Button(TEXT("Later"), [HUD = Menu]() { if (HUD.IsValid()) HUD->ToggleSettings(); });
			const auto Now = Button(TEXT("Update and restart"), [HUD = Menu]() { if (HUD.IsValid()) HUD->UpdateAndRestart(); }, {}, true);
			Beside(VisionWords(New + TEXT(" is ready."), Ivory, 14), {Later, Now}, 8);
			break;
		}
		case EState::Downloading:
			Beside(VisionWords(FString::Printf(TEXT("Downloading %s, %d%%. You can keep playing."), *New, Release.Share), Ivory, 14), {}, 8);
			break;
		case EState::Checking: Beside(VisionWords(TEXT("Looking for a newer version.")), {}, 8); break;
		case EState::Current: Beside(VisionWords(TEXT("This is the newest version."), Jade), {Button(TEXT("Check for updates"), Check)}, 8); break;
		case EState::Failed: Beside(VisionWords(Release.Problem, Color(TEXT("FF948B"))), {Button(TEXT("Try again"), Check)}, 8); break;
		default: Beside(VisionWords(TEXT("Vision can look for a newer version.")),
			{Button(TEXT("Check for updates"), Check)}, 8); break;
		}
		for (const FString& Note : Release.Notes)
		{
			FString Words = Note.TrimStartAndEnd();
			if (Words.RemoveFromStart(TEXT("* ")) || Words.RemoveFromStart(TEXT("- "))) Words = TEXT("\u2022  ") + Words;
			while (Words.RemoveFromStart(TEXT("#"))) {}
			Add(VisionWords(Words.TrimStart()), 5);
		}
		Beside(TextLabel(TEXT("Check for updates when Vision starts, once a day")), {Button(TEXT("Off"), [NM, this]() { NM->Studio.bCheckUpdates = false; NM->QueueSave(); Refresh(); }, [NM]() { return !NM->Studio.bCheckUpdates; }),
			Button(TEXT("On"), [NM, this]() { NM->Studio.bCheckUpdates = true; NM->QueueSave(); Refresh(); }, [NM]() { return NM->Studio.bCheckUpdates; })}, 14);
		Beside(TextLabel(TEXT("Versions to offer")), {Button(TEXT("Finished"), [NM, this]() { NM->Studio.bPreviews = false; NM->QueueSave(); Refresh(); }, [NM]() { return !NM->Studio.bPreviews; }),
			Button(TEXT("Also previews"), [NM, this]() { NM->Studio.bPreviews = true; NM->QueueSave(); Refresh(); }, [NM]() { return NM->Studio.bPreviews; })}, 9);
		Add(VisionWords(TEXT("A check asks GitHub for the list of versions. Nothing about you or your music is sent.")), 10);
	}

	Add(Rule(), 16);
	Add(Label(TEXT("Launch source (Developer)"), 19, Brass), 14);
		if (VisionPaths::bExperiments)
			Add(VisionWords(TEXT("Developer mode is on. Expressive playback, private sounds and recording references are available on this PC.")), 7);
	Add(VisionWords(bLocalSelected ? Release.LocalSelection() : TEXT("Installed release (default)."), Ivory, 14), 6);
	Add(VisionWords(TEXT("Choose an existing local build or source project once. The launcher uses its latest compiled files on every start instead of downloading a release. Your saved work and build folders stay where they are; the launcher never copies over them.")), 7);
	if (Release.CanChooseLocal())
	{
		const auto Package = Button(TEXT("Choose packaged build"), [this]()
		{
			const FString Folder = VisionDialogs::Folder(TEXT("Choose the local folder containing the packaged Vision game"));
			if (!Folder.IsEmpty()) { FVisionRelease::Get().ChooseLocalPackage(Folder); Refresh(); }
		});
		Beside(VisionWords(TEXT("A packaged Windows, Mac or Linux build. Choose the package root.")), {Package}, 12);
#if PLATFORM_WINDOWS
		const auto Project = Button(TEXT("Choose source project"), [this]()
		{
			const FString Folder = VisionDialogs::Folder(TEXT("Choose the folder containing Vision.uproject"));
			if (Folder.IsEmpty()) return;
			const FString Engine = VisionDialogs::Folder(TEXT("Choose your Unreal Engine installation folder"));
			if (Engine.IsEmpty()) return;
			FVisionRelease::Get().ChooseLocalProject(Folder, Engine);
			Refresh();
		});
		Beside(VisionWords(TEXT("A Windows source checkout and installed Unreal Engine. Compile the editor target before launching.")), {Project}, 10);
#endif
		const auto Restart = [this, NM](bool bInstalled)
		{
			auto* HUD = Menu.Get();
			if (!HUD) return;
			if (NM->IsRecording() || HUD->IsImporting())
			{
				HUD->Toast(TEXT("Finish the take or score import before restarting."), EVisionToast::Warning);
				return;
			}
			NM->Studio.Current = NM->Look;
			if (!NM->Studio.Save())
			{
				HUD->Toast(TEXT("Your settings could not be saved, so Vision was not closed."), EVisionToast::Error);
				return;
			}
			if (FVisionRelease::Get().RestartLocal(bInstalled))
				UKismetSystemLibrary::QuitGame(HUD, HUD->GetOwningPlayer(), EQuitPreference::Quit, false);
			else Refresh();
		};
		if (bLocalSelected)
			Beside(VisionWords(TEXT("Switch to the selected local build now, or return to release mode on the next launcher start.")),
				{Button(TEXT("Restart local build"), [Restart]() { Restart(false); }, {}, true),
				Button(TEXT("Use release mode"), [this]() { FVisionRelease::Get().ClearLocal(); Refresh(); })}, 10);
		else if (bLocalSession)
			Beside(VisionWords(TEXT("Release mode selected. This local session keeps running until you close or restart it.")),
				{Button(TEXT("Restart installed release"), [Restart]() { Restart(true); })}, 10);
	}
	else Add(VisionWords(TEXT("Build the current launcher or install the latest launcher to change the launch source.")), 8);
	if (!Release.LocalProblem.IsEmpty()) Add(VisionWords(Release.LocalProblem, Color(TEXT("FF948B"))), 7);
	Add(Rule(), 16);

	// The optional downloads.
	Add(Label(TEXT("Extras"), 20, Brass), 14);
	if (Release.GetExtras().IsEmpty()) Add(VisionWords(TEXT("There are no extras for this computer yet. Vision plays MIDI and MusicXML files without any.")), 6);
	for (const FVisionRelease::FExtra& One : Release.GetExtras())
	{
		const FString Id = One.Id;
		const bool bHere = Release.Has(Id), bNow = Release.Working == Id, bProblem = Release.ProblemWith == Id;
		const TSharedRef<SVerticalBox> Words = SNew(SVerticalBox)
			+SVerticalBox::Slot().AutoHeight()[TextLabel(One.Name, 14, Ivory, true)]
			+SVerticalBox::Slot().AutoHeight().Padding(0, 3, 0, 0)[VisionWords(One.About)]
			+SVerticalBox::Slot().AutoHeight().Padding(0, 3, 0, 0)[VisionWords(FString::Printf(TEXT("%s to download. %s."), *VisionSize(One.Bytes), *One.Source))];
		if (bNow) Words->AddSlot().AutoHeight().Padding(0, 4, 0, 0)[VisionWords(FString::Printf(TEXT("%s, %d%%"), *Release.WorkWords, Release.WorkShare), Jade)];
		else if (bHere) Words->AddSlot().AutoHeight().Padding(0, 4, 0, 0)[VisionWords(TEXT("Installed"), Jade)];
		if (bProblem) Words->AddSlot().AutoHeight().Padding(0, 4, 0, 0)[VisionWords(Release.ExtraProblem, Color(TEXT("FF948B")))];
		if (bNow) Beside(Words, {Button(TEXT("Cancel"), [this]() { FVisionRelease::Get().Cancel(); Refresh(); })}, 14);
		else if (Release.IsBusy()) Beside(Words, {}, 14);
		else if (bHere)
		{
			const bool bSure = PendingRemoval == Id;
			Beside(Words, {Button(bSure ? TEXT("Remove? Press again") : TEXT("Remove"), [this, Id, bSure]()
			{
				PendingRemoval = bSure ? FString() : Id;
				if (bSure) FVisionRelease::Get().Remove(Id);
				Refresh();
			})}, 14);
		}
		else Beside(Words, {Button(bProblem ? TEXT("Try again") : TEXT("Get"), [this, Id]() { PendingRemoval.Reset(); FVisionRelease::Get().Fetch(Id); Refresh(); }, {}, true)}, 14);
	}

#if PLATFORM_WINDOWS
	// Work from a developer's folder. It is copied once, and never moved.
	if (VisionPaths::IsInstalled())
	{
		Add(Rule(), 16);
		Add(Label(TEXT("Your saved work"), 20, Brass), 14);
		Beside(VisionWords(ImportStatus.IsEmpty() ? TEXT("If you ran Vision from its source code before, copy your takes, sheets and presets from its Saved folder. Nothing there is changed.") : ImportStatus),
			{Button(TEXT("Choose the Saved folder"), [this]()
			{
				const FString Folder = VisionDialogs::Folder(TEXT("Choose the Saved folder inside the Vision project"));
				if (Folder.IsEmpty()) return;
				const int32 Count = VisionPaths::ImportDeveloperData(Folder);
				ImportStatus = Count < 0 ? FString(TEXT("That folder holds no saved work of Vision. Choose the one called Saved."))
					: FString::Printf(TEXT("Copied %d files. Restart Vision to see them."), Count);
				Refresh();
			})}, 8);
	}
#endif
	return Body;
}

void UMainMenuWidget::UpdateRelease(UNoteManagerSubsystem& NM)
{
	auto& Release = FVisionRelease::Get();
	using EState = FVisionRelease::EState;
	// Said once, when there is something on the screen to say it on.
	for (FString* Notice : {&NM.Interpreter.Notice, &NM.Sounds.Notice})
		if (!Notice->IsEmpty()) { Toast(*Notice, EVisionToast::Warning); Notice->Reset(); }

	const bool bOccupied = NM.IsPlayingBack() || NM.IsRecording() || IsImporting();
	if (NM.Studio.bCheckUpdates && !bOccupied && Release.IsCheckDue(NM.Studio.LastCheck) && GetWorld() && GetWorld()->GetTimeSeconds() > 10.)
	{
		NM.Studio.LastCheck = FDateTime::UtcNow().ToUnixTimestamp();
		NM.QueueSave();
		Release.Check(NM.Studio.bPreviews, false);
	}

	const EState Before = Release.State;
	if (Release.Tick())
	{
		const bool bTurned = Release.State != Before;
		if (bTurned && Release.State == EState::Ready && Release.bRestartWhenReady)
		{
			if (!bOccupied) { UpdateAndRestart(); return; }
			// The player went on playing while it came down, so nothing closes until they say so again.
			Release.bRestartWhenReady = false;
		}
		if (bTurned && !Release.bAsked && Release.State == EState::Failed && Release.Next.IsEmpty()) Release.State = EState::Idle;    // the daily check says nothing when offline
		// Progress is drawn four times a second, a change at once.
		const double Now = FPlatformTime::Seconds();
		if (Preferences && Preferences->Page == 9 && IsOpen(Preferences) && (bTurned || !Release.IsBusy() || Now - ReleaseDrawn > .25))
		{
			ReleaseDrawn = Now;
			Preferences->Refresh();
		}
	}
	// Waits for a pause: nothing appears over a piece, a take or a reading.
	static FString Told;
	if (Release.CanUpdate() && !bOccupied && !NM.bCinema && (Release.State == EState::Available || Release.State == EState::Ready) && Told != Release.Next)
	{
		Told = Release.Next;
		if (!(Preferences && Preferences->Page == 9 && IsOpen(Preferences)))
			Toast(FString::Printf(TEXT("Vision %s is ready."), *VisionShort(Release.Next)), EVisionToast::Info, TEXT("Click to see what is new"), TEXT("Update"));
	}
	if (!Release.Finished.IsEmpty())
	{
		for (const auto& One : Release.GetExtras()) if (One.Id == Release.Finished) Toast(One.Name + TEXT(" is installed"), EVisionToast::Success);
		Release.Finished.Reset();
	}
}

void UMainMenuWidget::UpdateAndRestart()
{
	auto* NM = GetNoteManager();
	auto& Release = FVisionRelease::Get();
	if (!NM) return;
	if (!Release.CanUpdate()) { Toast(TEXT("GitHub release updates are unavailable in local build mode."), EVisionToast::Warning); return; }
	if (NM->IsRecording() || IsImporting())
	{
		Toast(NM->IsRecording() ? TEXT("Finish the take first, then update.") : TEXT("Wait until the score is read, then update."), EVisionToast::Warning, FString(), TEXT("UpdateWait"));
		return;
	}
	if (Release.State == FVisionRelease::EState::Available)
	{
		Release.bRestartWhenReady = true;
		Release.Download();
	}
	else if (Release.State == FVisionRelease::EState::Ready)
	{
		// Saved before the launcher is told, so a failure here leaves everything as it was.
		NM->Studio.Current = NM->Look;
		if (!NM->Studio.Save()) { Toast(TEXT("Your settings could not be saved, so Vision was not closed."), EVisionToast::Error); return; }
		if (Release.Restart()) UKismetSystemLibrary::QuitGame(this, GetOwningPlayer(), EQuitPreference::Quit, false);
	}
	Preferences->Refresh();
}
