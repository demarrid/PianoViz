#include "UI/MainMenuWidget.h"

#include "Async/Async.h"
#include "Components/TextBlock.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "Framework/Application/SlateApplication.h"
#include "GameFramework/PlayerController.h"
#include "MediaPlayer.h"
#include "MediaTexture.h"
#include "Subsystems/NoteManagerSubsystem.h"
#include "UI/RecitalSections.h"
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
	++MediaJob;
	if (Movie) Movie->Close();
	if (auto* NM = GetNoteManager()) NM->bMatching = false;
	if (bCursorHidden && GetOwningPlayer()) GetOwningPlayer()->CurrentMouseCursor = EMouseCursor::Default;
	Super::NativeDestruct();
}

void UMainMenuWidget::OnCinemaClicked() { ToggleCinema(); }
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
	const auto Pressed = [Player](const FKey& Key) { return Player->WasInputKeyJustPressed(Key); };
	const bool Ctrl = Player->IsInputKeyDown(EKeys::LeftControl) || Player->IsInputKeyDown(EKeys::RightControl);
	if (Pressed(EKeys::F1)) OnShortcutsClicked();
	if (Pressed(EKeys::F5)) OnPresetsClicked();
	if (!NM.bTyping && !Sections->IsVisible())
	{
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
	if (Player->WasInputKeyJustPressed(EKeys::F8)) ToggleSettings();
	if (Player->WasInputKeyJustPressed(EKeys::F9)) ToggleCinema();
	if (Player->WasInputKeyJustPressed(EKeys::Escape))
	{
		if (Sections->IsVisible()) ShowSections(false);
		else if (Preferences->IsVisible()) ToggleSettings();
		else if (NM.bCinema) ToggleCinema();
	}
	BtnCinema->SetIsEnabled(!NM.IsRecording());
	const double Now = FPlatformTime::Seconds();
	const FVector2D Mouse = Geometry.AbsoluteToLocal(FSlateApplication::Get().GetCursorPos());
	if (!LastMouse.Equals(Mouse, 2.) || bGrabbed || Preferences->IsVisible() || Sections->IsVisible())
	{
		LastMouse = Mouse;
		LastMotion = Now;
	}
	const bool Hide = NM.bCinema && !NM.IsWaiting() && (NM.HasPerformance() || NM.InRenderedScene()) && (Now - LastMotion > NM.Look.HideDelay ||
		(FParse::Param(FCommandLine::Get(), TEXT("RenderOffscreen")) && !Preferences->IsVisible() && !Sections->IsVisible()));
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
	SyncMovie(NM);
}

void UMainMenuWidget::ChooseMedia(bool bMatch)
{
#if PLATFORM_WINDOWS
	OPENFILENAMEW Dialog{};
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
