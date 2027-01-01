#include "Release/VisionRelease.h"

#include "Misc/FileHelper.h"
#include "HAL/PlatformMisc.h"
#include "HAL/FileManager.h"
#include "Misc/Paths.h"
#include "VisionPaths.h"

FVisionRelease& FVisionRelease::Get()
{
	static FVisionRelease Only;
	return Only;
}

bool FVisionRelease::Start(FRun& Run, const FString& Arguments)
{
	Close(Run, true);
	const FString Exe = VisionPaths::Launcher();
	if (!FPaths::FileExists(Exe) || !FPlatformProcess::CreatePipe(Run.Read, Run.Write)) return false;
	Run.Process = FPlatformProcess::CreateProc(*Exe, *Arguments, false, true, true, nullptr, -1, nullptr, Run.Write);
	if (Run.Process.IsValid()) return true;
	Close(Run, false);
	return false;
}

TArray<FString> FVisionRelease::Lines(FRun& Run, bool& bEnded)
{
	// Asked before reading, so that what it wrote last is still read.
	bEnded = !FPlatformProcess::IsProcRunning(Run.Process);
	TArray<uint8> Bytes;
	for (TArray<uint8> Part; FPlatformProcess::ReadPipeToArray(Run.Read, Part) && !Part.IsEmpty(); Part.Reset()) Bytes.Append(Part);
	if (!Bytes.IsEmpty())
	{
		Bytes.Add(0);
		Run.Held += UTF8_TO_TCHAR(reinterpret_cast<const char*>(Bytes.GetData()));
	}
	TArray<FString> Out;
	int32 End = INDEX_NONE;
	while (Run.Held.FindChar(TEXT('\n'), End))
	{
		Out.Add(Run.Held.Left(End).TrimEnd());
		Run.Held.RightChopInline(End + 1);
	}
	return Out;
}

void FVisionRelease::Close(FRun& Run, bool bStop)
{
	if (Run.Process.IsValid())
	{
		if (bStop && FPlatformProcess::IsProcRunning(Run.Process)) FPlatformProcess::TerminateProc(Run.Process, true);
		FPlatformProcess::CloseProc(Run.Process);
	}
	if (Run.Read || Run.Write) FPlatformProcess::ClosePipe(Run.Read, Run.Write);
	Run = FRun();
}

void FVisionRelease::Shutdown()
{
	Close(Updating, true);
	Close(Fetching, true);
	Working.Reset();
}

FString FVisionRelease::LocalPreference()
{
#if PLATFORM_WINDOWS
	const FString Home = FPlatformMisc::GetEnvironmentVariable(TEXT("LOCALAPPDATA"));
	return Home.IsEmpty() ? FString() : Home / TEXT("Vision/Launcher/local-build.txt");
#else
	const FString Home = FPlatformMisc::GetEnvironmentVariable(TEXT("HOME"));
#if PLATFORM_MAC
	return Home.IsEmpty() ? FString() : Home / TEXT("Library/Application Support/Epic/Vision/Launcher/local-build.txt");
#else
	return Home.IsEmpty() ? FString() : Home / TEXT(".config/Epic/Vision/Launcher/local-build.txt");
#endif
#endif
}

bool FVisionRelease::HasLocalSelection() const
{
	const FString Path = LocalPreference();
	return !Path.IsEmpty() && (FPaths::FileExists(Path) || FPaths::DirectoryExists(Path));
}
bool FVisionRelease::IsLocalSession() const
{
	return FPlatformMisc::GetEnvironmentVariable(TEXT("VISION_LOCAL_BUILD")) == TEXT("1");
}
FString FVisionRelease::ControlLauncher()
{
	// A local project can be running from a different directory than the installed launcher which opened it.
	if (FPlatformMisc::GetEnvironmentVariable(TEXT("VISION_LOCAL_BUILD")) == TEXT("1"))
	{
		const FString Path = FPlatformMisc::GetEnvironmentVariable(TEXT("VISION_LOCAL_LAUNCHER"));
		const TCHAR* Name = PLATFORM_WINDOWS ? TEXT("Vision.exe") : TEXT("VisionStart");
		const bool bName = FPaths::GetCleanFilename(Path) == Name
#if PLATFORM_LINUX
			|| Path.EndsWith(TEXT(".AppImage"))
#endif
			;
		if (!FPaths::IsRelative(Path) && bName && FPaths::FileExists(Path))
			return Path;
	}
	return VisionPaths::Launcher();
}
bool FVisionRelease::CanChooseLocal() const
{
	const FString Launcher = ControlLauncher();
#if PLATFORM_LINUX
	// For a local session the new launcher itself provided the path to the outer AppImage. Its executable is compressed.
	if (IsLocalSession() && Launcher.EndsWith(TEXT(".AppImage"))) return FPaths::FileExists(Launcher);
#endif
	// An old launcher treats unknown flags as game arguments. Never probe it by executing a new command.
	static FString Checked;
	static FDateTime Modified;
	static bool bSupported = false;
	const FDateTime Stamp = IFileManager::Get().GetTimeStamp(*Launcher);
	if (Checked == Launcher && Modified == Stamp) return bSupported;
	Checked = Launcher;
	Modified = Stamp;
	bSupported = false;
	const int64 Bytes = IFileManager::Get().FileSize(*Launcher);
	if (Bytes <= 0 || Bytes > 128 * 1024 * 1024) return false;
	TArray<uint8> Binary;
	if (!FFileHelper::LoadFileToArray(Binary, *Launcher)) return false;
	constexpr ANSICHAR Marker[] = "VisionLocal1";
	for (int32 i = 0; i + int32(sizeof(Marker)) <= Binary.Num(); ++i)
		if (Binary[i] == Marker[0] && FMemory::Memcmp(Binary.GetData() + i, Marker, sizeof(Marker)) == 0)
		{
			bSupported = true;
			break;
		}
	return bSupported;
}

FString FVisionRelease::LocalSelection() const
{
	TArray<FString> Rows;
	const FString Path = LocalPreference();
	if (!HasLocalSelection()) return FString();
	TArray<uint8> Bytes;
	const int64 Size = IFileManager::Get().FileSize(*Path);
	if (Size > 0 && Size <= 262144 && FFileHelper::LoadFileToArray(Bytes, *Path))
	{
		Bytes.Add(0);
		FString(UTF8_TO_TCHAR(reinterpret_cast<const char*>(Bytes.GetData()))).ParseIntoArrayLines(Rows);
	}
	if (Rows.Num() >= 3 && Rows[0] == TEXT("VisionLocal1"))
	{
		if (Rows[1] == TEXT("package")) return TEXT("Packaged build: ") + Rows[2];
		if (Rows[1] == TEXT("project") && Rows.Num() >= 4) return TEXT("Source project: ") + Rows[2] + TEXT("\nUnreal: ") + Rows[3];
	}
	return TEXT("The local preference cannot be read. Choose a replacement or return to release mode.");
}

namespace
{
/** A directory from the native picker is one argument. Normalize the Windows separator before quoting.
 * Avoid shell metacharacter handling: ExecProcess starts the exact launcher executable, without a shell. */
FString LocalArgument(FString Folder)
{
	FPaths::NormalizeDirectoryName(Folder);
	if (Folder.IsEmpty() || FPaths::IsRelative(Folder) || Folder.Contains(TEXT("\"")) || Folder.Contains(TEXT("\r")) || Folder.Contains(TEXT("\n"))) return FString();
	return TEXT("\"") + Folder + TEXT("\"");
}
}

bool FVisionRelease::LocalCommand(const FString& Arguments)
{
	LocalProblem.Reset();
	int32 Code = -1;
	FString Said, Error;
	const FString Launcher = ControlLauncher();
	if (!CanChooseLocal() || !FPlatformProcess::ExecProcess(*Launcher, *Arguments, &Code, &Said, &Error) || Code)
	{
		TArray<FString> Rows;
		Said.ParseIntoArrayLines(Rows);
		for (const FString& Row : Rows) if (Row.StartsWith(TEXT("error "))) LocalProblem = Row.Mid(6);
		if (LocalProblem.IsEmpty()) LocalProblem = TEXT("The launcher could not change the launch source. Build or install the latest launcher first.");
		return false;
	}
	return true;
}

bool FVisionRelease::ChooseLocal(const FString& Arguments)
{
	if (!LocalCommand(Arguments)) return false;
	// The change is intentional. Stop any release download so it can never offer an install in local mode.
	Close(Updating, true);
	State = EState::Idle;
	Next.Reset();
	Notes.Reset();
	Problem.Reset();
	bRestartWhenReady = false;
	return true;
}
bool FVisionRelease::ChooseLocalPackage(const FString& Folder)
{
	const FString Words = LocalArgument(Folder);
	if (Words.IsEmpty()) { LocalProblem = TEXT("Choose an absolute local build folder without quotation marks or line breaks."); return false; }
	return ChooseLocal(TEXT("--local-package ") + Words);
}
bool FVisionRelease::ChooseLocalProject(const FString& Folder, const FString& Engine)
{
	const FString First = LocalArgument(Folder), Second = LocalArgument(Engine);
	if (First.IsEmpty() || Second.IsEmpty()) { LocalProblem = TEXT("Choose absolute project and engine folders without quotation marks or line breaks."); return false; }
	return ChooseLocal(TEXT("--local-project ") + First + TEXT(" ") + Second);
}
bool FVisionRelease::ClearLocal() { return ChooseLocal(TEXT("--local-clear")); }
bool FVisionRelease::RestartLocal(bool bInstalled)
{
	if (!LocalCommand(bInstalled ? TEXT("--installed-status") : TEXT("--local-validate"))) return false;
	const FString Arguments = FString::Printf(TEXT("%s %u"), bInstalled ? TEXT("--installed-restart") : TEXT("--local-restart"), FPlatformProcess::GetCurrentProcessId());
	FProcHandle Launcher = FPlatformProcess::CreateProc(*ControlLauncher(), *Arguments, true, false, false, nullptr, 0, nullptr, nullptr);
	if (!Launcher.IsValid()) { LocalProblem = TEXT("The launcher could not restart Vision. Your current version keeps working."); return false; }
	FPlatformProcess::CloseProc(Launcher);
	return true;
}

bool FVisionRelease::CanUpdate() const { return !HasLocalSelection() && !IsLocalSession() && VisionPaths::IsInstalled() && FPaths::FileExists(VisionPaths::Launcher()); }

bool FVisionRelease::IsCheckDue(int64 LastCheck) const
{
	const int64 Passed = FDateTime::UtcNow().ToUnixTimestamp() - LastCheck;
	// A clock that was set back must not stop the checks for good.
	return CanUpdate() && !bCheckedNow && (Passed < 0 || Passed >= 24 * 3600);
}

void FVisionRelease::Check(bool bPreview, bool bInAsked)
{
	if (Updating.IsOpen() || State == EState::Ready) return;
	bCheckedNow = true;
	bPreviews = bPreview;
	bAsked = bInAsked;
	bHeard = bRestartWhenReady = false;
	Next.Reset(); Notes.Reset(); Problem.Reset();
	State = EState::Checking;
	if (!CanUpdate() || !Start(Updating, FString::Printf(TEXT("--check %s"), Channel())))
	{
		State = EState::Failed;
		Problem = VisionPaths::IsInstalled() ? TEXT("A part of Vision is missing. Install it again over this one. Your saved work stays.")
			: TEXT("This Vision runs from its source code. Use git pull to update it.");
	}
}

void FVisionRelease::Download()
{
	if (!CanUpdate() || Updating.IsOpen() || (State != EState::Available && State != EState::Failed)) return;
	bHeard = false;
	Share = 0;
	Problem.Reset();
	Notes.Reset();
	State = EState::Downloading;
	if (!Start(Updating, FString::Printf(TEXT("--download %s"), Channel())))
	{
		State = EState::Failed;
		Problem = TEXT("The update could not be started. This version keeps working.");
	}
}

bool FVisionRelease::Restart()
{
	if (!CanUpdate() || State != EState::Ready) return false;
	const FString Arguments = FString::Printf(TEXT("--apply %s %u"), Channel(), FPlatformProcess::GetCurrentProcessId());
	FProcHandle Launcher = FPlatformProcess::CreateProc(*VisionPaths::Launcher(), *Arguments, true, false, false, nullptr, 0, nullptr, nullptr);
	if (!Launcher.IsValid())
	{
		State = EState::Failed;
		Problem = TEXT("The update could not be started. This version keeps working.");
		return false;
	}
	FPlatformProcess::CloseProc(Launcher);
	return true;
}

bool FVisionRelease::Tick()
{
	bool bChanged = false;
	if (Updating.IsOpen())
	{
		bool bEnded = false;
		for (const FString& Line : Lines(Updating, bEnded))
		{
			FString Kind, Rest;
			if (!Line.Split(TEXT(" "), &Kind, &Rest)) Kind = Line;
			bChanged = true;
			if (Kind == TEXT("update")) { Next = Rest; Notes.Reset(); bHeard = true; if (State == EState::Checking) State = EState::Available; }
			else if (Kind == TEXT("note")) Notes.Add(Rest);
			else if (Kind == TEXT("current")) { State = EState::Current; bHeard = true; }
			else if (Kind == TEXT("progress")) Share = FMath::Clamp(FCString::Atoi(*Rest), 0, 100);
			else if (Kind == TEXT("ready")) { Next = Rest; State = EState::Ready; bHeard = true; }
			else if (Kind == TEXT("error")) { Problem = Rest; State = EState::Failed; bHeard = true; }
			else if (Kind == TEXT("detail")) UE_LOG(LogTemp, Warning, TEXT("[Vision] Update: %s"), *Rest);
		}
		if (bEnded)
		{
			Close(Updating, false);
			if (!bHeard || State == EState::Checking || State == EState::Downloading)
			{
				State = EState::Failed;
				Problem = TEXT("The update stopped early. This version keeps working. Try again later.");
			}
			bChanged = true;
		}
	}
	if (Fetching.IsOpen())
	{
		bool bEnded = false, bDone = false;
		for (const FString& Line : Lines(Fetching, bEnded))
		{
			bChanged = true;
			FString Kind, Rest, Number;
			if (!Line.Split(TEXT(" "), &Kind, &Rest)) Kind = Line;
			if (Kind == TEXT("progress") && Rest.Split(TEXT(" "), &Number, &WorkWords)) WorkShare = FMath::Clamp(FCString::Atoi(*Number), 0, 100);
			else if (Kind == TEXT("done")) bDone = true;
			else if (Kind == TEXT("error")) { ExtraProblem = Rest; ProblemWith = Working; }
		}
		if (bEnded || bDone)
		{
			if (!bDone && ExtraProblem.IsEmpty()) { ExtraProblem = TEXT("It stopped early. Try again, and it carries on where it was."); ProblemWith = Working; }
			if (bDone && !bRemoving) Finished = Working;
			Close(Fetching, false);
			Working.Reset();
			VisionPaths::TellScripts();
			bChanged = true;
		}
	}
	return bChanged;
}

const TArray<FVisionRelease::FExtra>& FVisionRelease::GetExtras()
{
	if (bRead) return Extras;
	bRead = true;
#if PLATFORM_WINDOWS    // the list names Windows files
	TArray<FString> Rows;
	FFileHelper::LoadFileToStringArray(Rows, *VisionPaths::App(TEXT("Launcher/Extras.txt")));
	TArray<FString> Left;      // extras whose lock file is not part of this build
	for (const FString& Row : Rows)
	{
		FString Kind, Rest;
		if (Row.StartsWith(TEXT("#")) || !Row.Split(TEXT(" "), &Kind, &Rest)) continue;
		if (Kind == TEXT("extra")) { Extras.AddDefaulted_GetRef().Id = Rest; continue; }
		if (Extras.IsEmpty()) continue;
		FExtra& One = Extras.Last();
		TArray<FString> Words;
		Rest.ParseIntoArrayWS(Words);
		if (Kind == TEXT("name")) One.Name = Rest;
		else if (Kind == TEXT("for")) One.About = Rest;
		else if (Kind == TEXT("from")) One.Source = Rest;
		else if (Kind == TEXT("needs")) One.bNvidia = Rest == TEXT("nvidia");
		else if (Kind == TEXT("get") && Words.Num() == 4) One.Bytes += FCString::Atoi64(*Words[1]);
		else if (Kind == TEXT("pip") && Words.Num() == 2)
		{
			FString Lock;
			if (!FFileHelper::LoadFileToString(Lock, *VisionPaths::App(*Words[1].Replace(TEXT("{app}/"), TEXT(""))))) { Left.Add(One.Id); continue; }
			const int32 At = Lock.Find(TEXT("# bytes "));
			if (At != INDEX_NONE) One.Bytes += FCString::Atoi64(*Lock.Mid(At + 8, 20));
		}
	}
	Extras.RemoveAll([&Left](const FExtra& One) { return Left.Contains(One.Id); });
#endif
	return Extras;
}

bool FVisionRelease::Has(const FString& Id) const
{
	if (Id == TEXT("basic-pdf")) return !VisionPaths::Audiveris().IsEmpty();
	if (Id == TEXT("accurate-pdf")) return !VisionPaths::ReaderPython().IsEmpty();
	if (Id == TEXT("matcher")) return !VisionPaths::MatcherPython().IsEmpty() && !VisionPaths::FFmpeg().IsEmpty();
	return false;
}

void FVisionRelease::Extra(const TCHAR* Verb, const FString& Id)
{
	if (IsBusy()) return;
	ExtraProblem.Reset(); ProblemWith.Reset(); Finished.Reset();
	WorkWords = TEXT("Starting");
	WorkShare = 0;
	// A folder at the end of an argument must not end in a backslash, or it eats the quote.
	const auto Folder = [](const FString& Path) { return FPaths::GetPath(Path); };
	const FString Arguments = FString::Printf(TEXT("--extra %s %s \"%s\" \"%s\" \"%s\" \"%s\""), Verb, *Id, *VisionPaths::App(TEXT("Launcher/Extras.txt")),
		*Folder(VisionPaths::Extras(TEXT("any"))), *Folder(Folder(VisionPaths::Data(TEXT("any")))), *Folder(VisionPaths::App(TEXT("any"))));
	if (Start(Fetching, Arguments)) Working = Id;
	else
	{
		ProblemWith = Id;
		ExtraProblem = VisionPaths::IsInstalled() ? TEXT("A part of Vision is missing. Install it again over this one. Your saved work stays.")
			: TEXT("Build the launcher first: Launcher/Build.ps1.");
	}
}

void FVisionRelease::Fetch(const FString& Id) { bRemoving = false; Extra(TEXT("get"), Id); }
void FVisionRelease::Remove(const FString& Id) { bRemoving = true; Extra(TEXT("remove"), Id); }

void FVisionRelease::Cancel()
{
	if (bRemoving) return;
	Close(Fetching, true);
	Working.Reset();
}
