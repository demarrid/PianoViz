#include "UI/MainMenuWidget.h"

#include "Async/Async.h"
#include "Components/TextBlock.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "Framework/Application/SlateApplication.h"
#include "GameFramework/PlayerController.h"
#include "MediaPlayer.h"
#include "MediaSoundComponent.h"
#include "MediaTexture.h"
#include "Subsystems/NoteManagerSubsystem.h"
#include "UI/RecitalSections.h"
#include "UI/RecitalInterpretation.h"
#include "UI/PdfReaderCard.h"
#include "UI/RecitalSettings.h"
#include "UI/SheetMusicWidget.h"

#if PLATFORM_WINDOWS
#include "Windows/AllowWindowsPlatformTypes.h"
#include <commdlg.h>
#include "Windows/HideWindowsPlatformTypes.h"
#endif

// Keep key actors and the transport ticking without rendering the hidden
// practice world. Restore only a viewport we disabled ourselves.
void UMainMenuWidget::SuppressPracticeView(bool bSuppress)
{
	if (!bSuppress)
	{
		if (auto* View = SuppressedViewport.Get()) View->bDisableWorldRendering = false;
		SuppressedViewport.Reset();
	}
	else if (!SuppressedViewport.IsValid() && GetWorld())
	{
		if (auto* View = GetWorld()->GetGameViewport(); View && !View->bDisableWorldRendering)
		{
			SuppressedViewport = View;
			View->bDisableWorldRendering = true;
		}
	}
}

void UMainMenuWidget::NativeDestruct()
{
	SuppressPracticeView(false);
	CancelImport();
	if (MovieSound)
	{
		MovieSound->DestroyComponent();
		MovieSound = nullptr;
	}
	StopHearing();
	if (ReferenceSound)
	{
		ReferenceSound->DestroyComponent();
		ReferenceSound = nullptr;
	}
	++MediaJob;
	if (Movie) Movie->Close();
	if (auto* NM = GetNoteManager()) NM->bMatching = false;
	if (bCursorHidden && GetOwningPlayer()) GetOwningPlayer()->CurrentMouseCursor = EMouseCursor::Default;
	Super::NativeDestruct();
}

void UMainMenuWidget::OnCinemaClicked() { ToggleCinema(); }
void UMainMenuWidget::OnInterpretationClicked() { ShowInterpretation(!Interpretation->IsVisible()); }

void UMainMenuWidget::ShowInterpretation(bool bShow, int32 Tab)
{
	if (bShow)
	{
		if (Preferences->IsVisible()) ToggleSettings();
		if (Sections->IsVisible()) ShowSections(false);
		if (Tab >= 0) Interpretation->Tab = Tab;
		Interpretation->SetVisibility(ESlateVisibility::Visible);
		Interpretation->Refresh();
	}
	else if (Interpretation->IsVisible())
	{
		Interpretation->SetVisibility(ESlateVisibility::Collapsed);
		if (auto* NM = GetNoteManager()) NM->bTyping = bWasTyping = false;
		FSlateApplication::Get().SetAllUserFocusToGameViewport();
	}
	LastMotion = FPlatformTime::Seconds();
}
void UMainMenuWidget::OnSettingsClicked() { ToggleSettings(); }

void UMainMenuWidget::ToggleSettings()
{
	if (Preferences->IsVisible())
	{
		Preferences->SetVisibility(ESlateVisibility::Collapsed);
		if (auto* NM = GetNoteManager()) { NM->bTyping = false; NM->SaveStudio(); }
		FSlateApplication::Get().SetAllUserFocusToGameViewport();
	}
	else
	{
		ShowSections(false);
		Preferences->SetVisibility(ESlateVisibility::Visible);
		Preferences->Refresh();
	}
	LastMotion = FPlatformTime::Seconds();
}

void UMainMenuWidget::ToggleCinema()
{
	auto* NM = GetNoteManager();
	if (!NM || NM->IsRecording()) return;
	NM->bCinema = !NM->bCinema;
	if (NM->bCinema && NM->HasPerformance() && NM->GetMode() != EPianoVizMode::Playback) NM->Seek(0);
	LastMotion = FPlatformTime::Seconds();
}

void UMainMenuWidget::UpdateCinema(UNoteManagerSubsystem& NM, const FGeometry& Geometry)
{
	auto* Player = GetOwningPlayer();
	if (!Player) return;
	// The reader card covers everything else until it is answered.
	const bool bAsking = ReaderCard->IsAsking() || bImporting;
	const auto Pressed = [Player, bAsking](const FKey& Key) { return !bAsking && Player->WasInputKeyJustPressed(Key); };
	if (bAsking)
	{
		LastMotion = FPlatformTime::Seconds();
		if (bImporting)
		{
			if (Player->WasInputKeyJustPressed(EKeys::Escape)) CancelImport();
		}
		else if (Player->WasInputKeyJustPressed(EKeys::Enter)) ReaderCard->Confirm();
		else if (Player->WasInputKeyJustPressed(EKeys::Escape)) ReaderCard->Close();
	}
	const bool Ctrl = Player->IsInputKeyDown(EKeys::LeftControl) || Player->IsInputKeyDown(EKeys::RightControl);
	if (Pressed(EKeys::F1)) OnShortcutsClicked();
	if (Pressed(EKeys::F5)) OnPresetsClicked();
	if (Interpretation->IsVisible() && !Preferences->IsVisible() && !Sections->IsVisible())
	{
		Interpretation->Update();
		NM.bTyping = Interpretation->IsTyping();
		if (bWasTyping && !NM.bTyping) FSlateApplication::Get().SetAllUserFocusToGameViewport();
		bWasTyping = NM.bTyping;
	}
	if (!NM.bTyping && !Sections->IsVisible())
	{
		if (Pressed(EKeys::I) && !NM.IsRecording()) OnInterpretationClicked();
		if (Pressed(EKeys::C) && !NM.IsRecording() && NM.HasPerformance())
		{
			NM.Interpreter.SwapSides();
			if (Interpretation->IsVisible()) Interpretation->Refresh();
		}
		if (NM.Interpreter.bMap && NM.HasPerformance() && !NM.IsRecording() && (Pressed(EKeys::PageUp) || Pressed(EKeys::PageDown)))
		{
			// Back goes to the beginning of this piece first.
			const auto& Mind = NM.Interpreter;
			const int32 At = NM.GetSourceBar(), Piece = FMath::Max(0, Mind.Map.PieceAt(At));
			const int32 To = Pressed(EKeys::PageDown) ? Piece + 1 : At > FMath::Max(Mind.Map.Pieces[Piece].Bar, Mind.FirstBar) ? Piece : Piece - 1;
			if (Mind.Pieces().Contains(To)) NM.SeekSourceBar(FMath::Max(Mind.FirstBar, Mind.Map.Pieces[To].Bar));
		}
		if (Ctrl && Pressed(EKeys::S) && !bImporting) OnSaveClicked();
		if (!Preferences->IsVisible())
		{
			if (!bImporting && !NM.IsRecording() && (Pressed(EKeys::F2) || (Ctrl && Pressed(EKeys::O)))) OnImportScoreClicked();
			if (!bImporting && !NM.IsRecording() && Pressed(EKeys::F3)) OnSectionsClicked();
			if (!bImporting && Pressed(EKeys::F4) && !Player->IsInputKeyDown(EKeys::LeftAlt) && !Player->IsInputKeyDown(EKeys::RightAlt))
			{
				if (NM.IsRecording()) OnStopRecordClicked();
				else if (!NM.bMatching) OnStartRecordClicked();
			}
			if (Pressed(EKeys::BackSpace) && !NM.IsRecording()) OnLiveModeClicked();
		}
	}
	if (Pressed(EKeys::F8)) ToggleSettings();
	if (Pressed(EKeys::F9)) ToggleCinema();
	if (Pressed(EKeys::Escape))
	{
		if (Sections->IsVisible()) ShowSections(false);
		else if (Preferences->IsVisible()) ToggleSettings();
		else if (Interpretation->IsVisible()) ShowInterpretation(false);
		else if (NM.bCinema) ToggleCinema();
	}
	BtnCinema->SetIsEnabled(!NM.IsRecording());
	const double Now = FPlatformTime::Seconds();
	const FVector2D Mouse = Geometry.AbsoluteToLocal(FSlateApplication::Get().GetCursorPos());
	if (!LastMouse.Equals(Mouse, 2.) || bGrabbed || Preferences->IsVisible() || Sections->IsVisible() || Interpretation->IsVisible())
	{
		LastMouse = Mouse;
		LastMotion = Now;
	}
	const bool Hide = NM.bCinema && !NM.IsWaiting() && (NM.HasPerformance() || NM.InRenderedScene()) && (Now - LastMotion > NM.Look.HideDelay ||
		(FParse::Param(FCommandLine::Get(), TEXT("RenderOffscreen")) && !Preferences->IsVisible() && !Sections->IsVisible() && !Interpretation->IsVisible()));
	const auto StripVisibility = Hide ? ESlateVisibility::Collapsed : ESlateVisibility::Visible;
	Header->SetVisibility(StripVisibility);
	Transport->SetVisibility(StripVisibility);
	if (Hide != bCursorHidden)
	{
		Player->CurrentMouseCursor = Hide ? EMouseCursor::None : EMouseCursor::Default;
		bCursorHidden = Hide;
	}
	SuppressPracticeView(NM.InRenderedScene());
	SheetMusic->UpdateScene(NM);
	SyncRecording(NM);
	SyncMovie(NM);
}

void UMainMenuWidget::HearRecording(const FString& Id)
{
	auto* NM = GetNoteManager();
	if (!NM || NM->IsRecording() || !GetOwningPlayer()) return;
	const bool bSame = Hearing == Id;
	NM->FollowRecording(false);
	StopHearing();
	if (bSame) return;
	const auto* Recording = NM->Interpreter.Find(Id);
	if (!Recording || !Recording->Profile || Recording->Profile->Sound.empty()) return;
	if (!Reference)
	{
		Reference = NewObject<UMediaPlayer>(this);
		Reference->PlayOnOpen = false;
		ReferenceSound = NewObject<UMediaSoundComponent>(GetOwningPlayer());
		ReferenceSound->SetAutoActivate(false);
		ReferenceSound->SetMediaPlayer(Reference);
		ReferenceSound->RegisterComponent();
		if (FParse::Param(FCommandLine::Get(), TEXT("RenderOffscreen"))) ReferenceSound->SetVolumeMultiplier(0);      // a test that nobody has to hear
	}
	if (!FPaths::FileExists(Recording->File) || !Reference->OpenFile(Recording->File))
	{
		NM->Interpreter.Problem = TEXT("This recording cannot be opened any more.");
		return;
	}
	NM->FollowRecording(true);
	if (!NM->IsFollowing()) { StopHearing(); return; }
	Hearing = Id;
	HearFrom = 0;
	HearSince = FPlatformTime::Seconds();
	ReferenceSound->Start();
}

void UMainMenuWidget::StopHearing()
{
	Hearing.Reset();
	HearFrom = -1;
	if (ReferenceSound) ReferenceSound->Stop();
	if (Reference) Reference->Close();
}

void UMainMenuWidget::SyncRecording(UNoteManagerSubsystem& NM)
{
	if (Hearing.IsEmpty()) return;
	const auto* Recording = NM.Interpreter.Find(Hearing);
	if (!NM.IsFollowing() || !Recording || !Recording->Profile || Reference->HasError() || FPlatformTime::Seconds() - HearSince > 20 && !Reference->IsReady())
	{
		NM.FollowRecording(false);
		StopHearing();
		return;
	}
	if (!Reference->IsReady()) return;
	const auto& Sound = Recording->Profile->Sound;
	const auto Beat = [&](const auto& Place) { return NM.SourceBeat(Place.Bar) + Place.Beat; };
	if (HearFrom == 0 || NM.TakeFollowSeek())
	{
		// The same place in the sound, or the beginning when the pianist did not play this part.
		const double Now = NM.TimeToBeat(NM.GetPosition());
		HearFrom = Sound.front().Time;
		for (size_t i = 0; i + 1 < Sound.size(); ++i)
		{
			const double A = Beat(Sound[i]), B = Beat(Sound[i+1]);
			if (B > A && Now >= A - .01 && Now < B) { HearFrom = Sound[i].Time + (Now - A) / (B - A) * (Sound[i+1].Time - Sound[i].Time); break; }
		}
		HearFrom = FMath::Max(.001, HearFrom);
		Reference->Seek(FTimespan::FromSeconds(HearFrom));
		Reference->SetRate(1.f);
		HearSince = FPlatformTime::Seconds();
		return;
	}
	const double T = Reference->GetTime().GetTotalSeconds();
	// The decoder reports the old place for a moment after a jump.
	if (HearFrom > 0 && FMath::Abs(T - HearFrom) > 1 && FPlatformTime::Seconds() - HearSince < 2) return;
	HearFrom = -1;
	if (T > Sound.back().Time + .5 || (!Reference->IsPlaying() && FPlatformTime::Seconds() - HearSince > 2))
	{
		NM.FollowRecording(false);
		StopHearing();
		return;
	}
	auto After = std::upper_bound(Sound.begin(), Sound.end(), float(T), [](float Time, const auto& Place) { return Time < Place.Time; });
	if (After == Sound.begin()) return;
	const auto& Last = *(After - 1);
	double At = Beat(Last);
	if (After != Sound.end() && Beat(*After) > At && After->Time > Last.Time) At += (Beat(*After) - At) * (T - Last.Time) / (After->Time - Last.Time);
	NM.FollowTo(NM.BeatToTime(At));
}

void UMainMenuWidget::PauseForPicker()
{
	if (auto* NM = GetNoteManager()) NM->PausePlayback();
	if (MovieSound) MovieSound->Stop();
	if (Movie && Movie->IsPlaying()) Movie->Pause();
}

void UMainMenuWidget::ChooseMedia(bool bMatch)
{
#if PLATFORM_WINDOWS
	PauseForPicker();
	OPENFILENAMEW Dialog{};
	Dialog.hwndOwner = static_cast<HWND>(const_cast<void*>(FSlateApplication::Get().FindBestParentWindowHandleForDialogs(nullptr)));
	wchar_t FilePath[4096] = {};
	Dialog.lStructSize = sizeof(Dialog);
	Dialog.lpstrFilter = bMatch
		? L"Performance (video or audio)\0*.mp4;*.mov;*.m4v;*.avi;*.wmv;*.wav;*.flac;*.m4a;*.mp3;*.ogg;*.aac\0"
		: L"Background video\0*.mp4;*.mov;*.m4v;*.avi;*.wmv\0";
	Dialog.lpstrFile = FilePath;
	Dialog.nMaxFile = UE_ARRAY_COUNT(FilePath);
	Dialog.Flags = OFN_PATHMUSTEXIST | OFN_FILEMUSTEXIST | OFN_NOCHANGEDIR;
	if (GetOpenFileNameW(&Dialog)) OpenMedia(FilePath, bMatch);
#endif
}

void UMainMenuWidget::RemoveMedia()
{
	++MediaJob;
	if (auto* NM = GetNoteManager())
	{
		NM->bMatching = false;
		NM->ClearMatch();
	}
	ShowMovie(FString(), false);
	MediaStatus.Reset();
}

void UMainMenuWidget::OpenMedia(const FString& Path, bool bMatch)
{
	auto* NM = GetNoteManager();
	if (!NM || NM->IsRecording()) return;
	if (!bMatch)
	{
		if (!NM->bCinema) ToggleCinema();
		NM->Look.Scene = 0;
		NM->QueueSave();
		ShowMovie(Path, false);
		return;
	}
	if (!NM->HasPerformance())
	{
		MediaStatus = TEXT("Import the matching score or record a take first.");
		return;
	}
	const int32 Job = ++MediaJob;
	const int32 Revision = NM->GetSheetRevision();
	NM->bMatching = true;
	MediaStatus = TEXT("Matching pitch and timing locally...");
	Async(EAsyncExecution::Thread, [Weak = TWeakObjectPtr<UMainMenuWidget>(this), Job, Revision, Path, Input = NM->MatchInput()]()
	{
		auto Match = FPerformanceMatch::Analyse(Path, Input);
		AsyncTask(ENamedThreads::GameThread, [Weak, Job, Revision, Path, Result = MoveTemp(Match)]()
		{
			auto* Menu = Weak.Get();
			if (!Menu || Menu->MediaJob != Job) return;
			auto* Manager = Menu->GetNoteManager();
			if (!Manager) return;
			Manager->bMatching = false;
			if (Manager->GetSheetRevision() != Revision || Manager->IsRecording())
			{
				Menu->MediaStatus = TEXT("The take changed. Match again when ready.");
				return;
			}
			if (!Result.Error.IsEmpty())
			{
				Menu->MediaStatus = Result.Error;
				return;
			}
			Manager->ApplyMatch(Result);
			if (!Manager->bCinema) Menu->ToggleCinema();
			const FString Ext = FPaths::GetExtension(Path).ToLower();
			if (Ext == TEXT("mp4") || Ext == TEXT("mov") || Ext == TEXT("m4v") || Ext == TEXT("avi") || Ext == TEXT("wmv"))
				Menu->ShowMovie(Path, true);
			else if (Menu->bPerformanceMovie) Menu->ShowMovie(FString(), false);
			if (!Menu->bPerformanceMovie || Menu->HasMedia())
				Menu->MediaStatus = FString::Printf(TEXT("%d attacks matched  /  %s"), Result.Points.Num(), *FPaths::GetCleanFilename(Path).Left(40));
			Menu->ImportStatus->SetVisibility(ESlateVisibility::Collapsed);
#if !UE_BUILD_SHIPPING
			if (FParse::Param(FCommandLine::Get(), TEXT("RenderOffscreen")) && FParse::Param(FCommandLine::Get(), TEXT("ProbePlayback")))
				Manager->StartPlayback();
#endif
		});
	});
}

void UMainMenuWidget::ShowMovie(const FString& Path, bool bMatched)
{
	if (MovieSound) MovieSound->Stop();
	if (Movie) Movie->Close();
	SheetMusic->bShowFilm = false;
	LastSeek = LastVideoTime = -1.;
	VideoOffset = 0;
	MediaPath = Path;
	bPerformanceMovie = bMatched;
	if (Path.IsEmpty()) return;
	if (!Movie)
	{
		Movie = NewObject<UMediaPlayer>(this);
		Movie->PlayOnOpen = false;
		Frames = NewObject<UMediaTexture>(this);
		Frames->NewStyleOutput = true;
		Frames->AutoClear = true;
		Frames->SetMediaPlayer(Movie);
		Frames->UpdateResource();
		SheetMusic->Film.SetResourceObject(Frames);
		SheetMusic->Film.DrawAs = ESlateBrushDrawType::Image;
	}
	MediaStatus = FPaths::GetCleanFilename(Path).Left(48);
	if (!Movie->OpenFile(Path))
	{
		MediaStatus = TEXT("Cannot open video. Try an H.264 MP4.");
		MediaPath.Reset();
	}
}

void UMainMenuWidget::SyncMovie(UNoteManagerSubsystem& NM)
{
	if (!Movie || MediaPath.IsEmpty()) return;
	if (Movie->HasError() || (Movie->IsReady() && Movie->GetNumTracks(EMediaPlayerTrack::Video) == 0))
	{
		MediaStatus = NM.IsMatched() ? TEXT("Timing matched. Could not display video. Try H.264 MP4.") : TEXT("Video failed. Try H.264 MP4.");
		ShowMovie(FString(), false);
		return;
	}
	if (!Movie->IsReady() || !NM.bCinema || NM.InRenderedScene())
		if (MovieSound && MovieSound->IsPlaying()) MovieSound->Stop();
	if (!Movie->IsReady()) return;
	if (!NM.bCinema || NM.InRenderedScene())
	{
		if (Movie->IsPlaying()) Movie->Pause();
		return;
	}
	const double Length = Movie->GetDuration().GetTotalSeconds();
	if (Length <= .01) return;
	const float Aspect = Movie->GetVideoTrackAspectRatio(INDEX_NONE, INDEX_NONE);
	SheetMusic->FilmAspect = Aspect > 0 ? Aspect : 16.f/9.f;
	SheetMusic->bShowFilm = true;
	const double T = NM.GetPosition() + VideoOffset;
	const double Target = bPerformanceMovie ? FMath::Clamp(T, 0., Length - .01) : FMath::Fmod(FMath::Max(T, 0.), Length);
	const bool Run = NM.IsPlayingBack() && !NM.IsWaiting() && T >= 0 && (!bPerformanceMovie || T < Length);
	const float Rate = NM.GetPlaybackRate();
	const bool Supported = Movie->SupportsRate(Rate, false) || Movie->SupportsRate(Rate, true);
	const double Now = FPlatformTime::Seconds();
	const double Drift = FMath::Abs(Movie->GetTime().GetTotalSeconds() - Target);
	const bool Jumped = LastVideoTime >= 0 && FMath::Abs(Target - LastVideoTime) > .25;
	// Follow the instrument clock. Seek only on jumps, drift or an unsupported rate.
	const bool Changed = FMath::Abs(LastVideoTime - Target) > .005;
	const bool Audible = bVideoAudio && Run && Supported && Movie->GetNumTracks(EMediaPlayerTrack::Audio) > 0;
	if (Audible && !MovieSound && GetOwningPlayer())
	{
		MovieSound = NewObject<UMediaSoundComponent>(GetOwningPlayer());
		MovieSound->SetAutoActivate(false);
		MovieSound->SetMediaPlayer(Movie);
		MovieSound->RegisterComponent();
	}
	if (MovieSound && Audible != MovieSound->IsPlaying())
	{
		if (Audible) MovieSound->Start();
		else MovieSound->Stop();
	}
	const bool Loop = !bPerformanceMovie;
	if (Movie->IsLooping() != Loop) Movie->SetLooping(Loop);
	if (Run && Supported)
	{
		if (!FMath::IsNearlyEqual(Movie->GetRate(), Rate)) Movie->SetRate(Rate);
	}
	else if (Movie->IsPlaying()) Movie->Pause();
	if ((LastVideoTime < 0 || (!Run && Changed) || Drift > (Run && Supported ? .095 : .033)) &&
		Now - LastSeek > (Run && Supported && !Jumped ? .45 : .055))
	{
		if (Movie->Seek(FTimespan::FromSeconds(Target))) LastVideoTime = Target;
		LastSeek = Now;
	}
	if (Run && Supported) LastVideoTime = Target;
}
