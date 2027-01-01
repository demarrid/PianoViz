#include "Release/VisionRelease.h"

#include "Misc/FileHelper.h"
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

bool FVisionRelease::CanUpdate() const { return VisionPaths::IsInstalled() && FPaths::FileExists(VisionPaths::Launcher()); }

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
	if (Updating.IsOpen() || (State != EState::Available && State != EState::Failed)) return;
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
	if (State != EState::Ready) return false;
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
