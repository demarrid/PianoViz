#pragma once

#include "CoreMinimal.h"
#include "HAL/PlatformProcess.h"

/**
 * New versions of Vision, and the optional downloads. The launcher (Launcher/Vision.cpp) does the work in a process of its own
 * and answers in lines, so nothing here waits and a download that fails or is stopped cannot hurt the game.
 * Used on the game thread only. The HUD ticks it, and the "Updates & extras" page of Settings draws it.
 */
class FVisionRelease
{
public:
	enum class EState : uint8 { Idle, Checking, Current, Available, Downloading, Ready, Failed };

	struct FExtra
	{
		FString Id, Name, About, Source;
		int64 Bytes = 0;
		bool bNvidia = false;
	};

	static FVisionRelease& Get();

	/** Called every frame. Returns true when something on the page changed. */
	bool Tick();
	/** Ends a download that still runs. What arrived is kept, and the next try carries on. */
	void Shutdown();

	// Local developer builds: the launcher persists only a directory choice, not arbitrary commands.
	bool HasLocalSelection() const;
	bool IsLocalSession() const;
	bool CanChooseLocal() const;
	FString LocalSelection() const;
	bool ChooseLocalPackage(const FString& Folder);
	bool ChooseLocalProject(const FString& Folder, const FString& Engine);
	bool ClearLocal();
	bool RestartLocal(bool bInstalled);
	FString LocalProblem;

	// Versions
	/** Only an installed Vision can replace itself. A developer's folder follows Git. */
	bool CanUpdate() const;
	/** Looks for a newer version. bAsked also reports "nothing new" and problems, which the daily check keeps to itself. */
	void Check(bool bPreview, bool bAsked);
	void Download();
	/** Hands over to the launcher, which waits until the game has closed. The caller then closes the game. */
	bool Restart();
	/** True once a day at most, and never twice in a run. */
	bool IsCheckDue(int64 LastCheck) const;

	EState State = EState::Idle;
	FString Next;                 // the version found, "1.1.0"
	TArray<FString> Notes;        // what is new, one line each
	FString Problem;              // in plain words, with what to do
	int32 Share = 0;              // of the download, in percent
	bool bAsked = false;
	/** The player pressed "Update and restart". Without it a finished download waits. */
	bool bRestartWhenReady = false;

	// Extras
	const TArray<FExtra>& GetExtras();
	bool Has(const FString& Id) const;
	void Fetch(const FString& Id);
	void Cancel();
	void Remove(const FString& Id);
	bool IsBusy() const { return !Working.IsEmpty(); }

	FString Working;              // the extra being fetched or removed
	FString WorkWords;            // "Downloading"
	int32 WorkShare = 0;
	FString ExtraProblem, ProblemWith;
	FString Finished;             // the extra that was just installed, until the HUD has said so

private:
	struct FRun
	{
		FProcHandle Process;
		void* Read = nullptr;
		void* Write = nullptr;
		FString Held;
		bool IsOpen() const { return Read != nullptr; }
	};

	static FString ControlLauncher();
	static FString LocalPreference();
	bool LocalCommand(const FString& Arguments);
	bool ChooseLocal(const FString& Arguments);
	static bool Start(FRun& Run, const FString& Arguments);
	/** The whole lines that arrived. bEnded is set once the process is gone and everything was read. */
	static TArray<FString> Lines(FRun& Run, bool& bEnded);
	static void Close(FRun& Run, bool bStop);
	void Extra(const TCHAR* Verb, const FString& Id);
	const TCHAR* Channel() const { return bPreviews ? TEXT("preview") : TEXT("stable"); }

	FRun Updating, Fetching;
	TArray<FExtra> Extras;
	bool bRead = false, bPreviews = false, bRemoving = false, bCheckedNow = false, bHeard = false;
};
