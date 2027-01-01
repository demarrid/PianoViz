#include "VisionPaths.h"

#include "HAL/FileManager.h"
#include "HAL/PlatformFileManager.h"
#include "HAL/PlatformMisc.h"
#include "HAL/PlatformProcess.h"
#include "Misc/ConfigCacheIni.h"
#include "Misc/Paths.h"

namespace
{
FString VisionAbsolute(const FString& Path)
{
	FString Full = FPaths::ConvertRelativePathToFull(Path);
	FPaths::CollapseRelativeDirectories(Full);
	return Full;
}

/** The first of these files that exists, or nothing. */
FString VisionFirst(std::initializer_list<FString> Paths)
{
	for (const FString& Path : Paths) if (!Path.IsEmpty() && FPaths::FileExists(Path)) return Path;
	return FString();
}

/** The folder that holds Saved. */
FString VisionHome() { return FPaths::GetPath(FPaths::GetPath(VisionPaths::Data(TEXT("any")))); }

/** Where a program stands when it is looked for on PATH, which only a developer run does. */
FString VisionOnPath(const TCHAR* Name)
{
	if (VisionPaths::IsInstalled()) return FString();
	TArray<FString> Folders;
	FPlatformMisc::GetEnvironmentVariable(TEXT("PATH")).ParseIntoArray(Folders, FPlatformMisc::GetPathVarDelimiter());
	for (const FString& Folder : Folders)
	{
		const FString Path = Folder.TrimQuotes() / Name;
		// The stub that Windows puts on PATH opens the Store instead of running Python.
		if (FPaths::FileExists(Path) && !Path.Contains(TEXT("WindowsApps"))) return Path;
	}
	return FString();
}
}

#if PLATFORM_WINDOWS
#define VISION_EXE TEXT(".exe")
#define VISION_PYTHON TEXT("python.exe")
#define VISION_VENV TEXT("Scripts/python.exe")
#else
#define VISION_EXE TEXT("")
#define VISION_PYTHON TEXT("bin/python3")
#define VISION_VENV TEXT("bin/python")
#endif

bool VisionPaths::IsInstalled()
{
#if WITH_EDITOR
	return false;
#else
	return true;
#endif
}

FString VisionPaths::App(const TCHAR* Relative) { return VisionAbsolute(FPaths::ProjectDir() / Relative); }
FString VisionPaths::Content(const TCHAR* Relative) { return VisionAbsolute(FPaths::ProjectContentDir() / Relative); }

FString VisionPaths::Data(const TCHAR* Relative)
{
	// A Shipping build already saves in the user's own folder. A packaged Development build would save inside the program,
	// where the next update removes it, so it is sent to the same place.
#if WITH_EDITOR || UE_BUILD_SHIPPING
	const FString Root = FPaths::ProjectSavedDir();
#else
	const FString Root = FString(FPlatformProcess::UserSettingsDir()) / TEXT("Vision/Saved");
#endif
	return VisionAbsolute(Root / Relative);
}

FString VisionPaths::Extras(const TCHAR* Relative)
{
	// Beside the saved work, not inside it, so that deleting one never deletes the other.
	return IsInstalled() ? VisionAbsolute(VisionHome() / TEXT("Extras") / Relative) : Data(TEXT("Extras")) / Relative;
}

FString VisionPaths::Private(const TCHAR* Relative)
{
#if VISION_PRIVATE
	// Tools/Release/check_package.py looks for these words to tell that a program was built with the experiments.
	static const bool bEnabled = FPaths::FileExists(App(TEXT("Private/ENABLED")));
	const FString Path = App(TEXT("Private")) / Relative;
	if (!bEnabled) return FString();
	if (FPaths::FileExists(Path) || FPaths::DirectoryExists(Path)) return Path;
#endif
	return FString();
}

FString VisionPaths::PianoHost() { return App(TEXT("Instrument/Bin/PianoHost")) + VISION_EXE; }

FString VisionPaths::Launcher()
{
	// The folder of the game beside it is called Vision. Only Windows tells the two apart, by the .exe.
	const FString Name = FString(PLATFORM_WINDOWS ? TEXT("Vision") : TEXT("VisionStart")) + VISION_EXE;
#if PLATFORM_MAC
	// The same folder of the bundle as the game itself.
	if (IsInstalled()) return VisionAbsolute(FPaths::GetPath(FPlatformProcess::ExecutablePath()) / Name);
#endif
	return IsInstalled() ? VisionAbsolute(FPaths::RootDir() / Name) : App(TEXT("Launcher/Bin")) / Name;
}

FString VisionPaths::ReaderPython()
{
	return VisionFirst({IsInstalled() ? FString() : Data(TEXT("Omr/env")) / VISION_VENV, Extras(TEXT("accurate-pdf/python")) / VISION_PYTHON});
}

FString VisionPaths::Audiveris()
{
	return VisionFirst({IsInstalled() ? FString() : App(TEXT("Tools/Audiveris/Audiveris/Audiveris")) + VISION_EXE, Extras(TEXT("basic-pdf/Audiveris/Audiveris")) + VISION_EXE});
}

FString VisionPaths::MatcherPython()
{
	return VisionFirst({Extras(TEXT("matcher/python")) / VISION_PYTHON, VisionOnPath(PLATFORM_WINDOWS ? TEXT("python.exe") : TEXT("python3"))});
}

FString VisionPaths::FFmpeg()
{
	return VisionFirst({Extras(TEXT("matcher/ffmpeg/ffmpeg")) + VISION_EXE, VisionOnPath(PLATFORM_WINDOWS ? TEXT("ffmpeg.exe") : TEXT("ffmpeg"))});
}

void VisionPaths::TellScripts()
{
	// The scripts keep their own names for what is inside Saved, so they are told the folder that holds it.
	FPlatformMisc::SetEnvironmentVar(TEXT("VISION_HOME"), *VisionHome());
	FPlatformMisc::SetEnvironmentVar(TEXT("VISION_APP"), *FPaths::GetPath(App(TEXT("any"))));
	FPlatformMisc::SetEnvironmentVar(TEXT("VISION_FFMPEG"), *FFmpeg());
}

FString VisionPaths::Version()
{
	FString Version;
	GConfig->GetString(TEXT("/Script/EngineSettings.GeneralProjectSettings"), TEXT("ProjectVersion"), Version, GGameIni);
	return Version.IsEmpty() ? FString(TEXT("0.0.0")) : Version;
}

int32 VisionPaths::ImportDeveloperData(const FString& SavedFolder)
{
	IFileManager& Files = IFileManager::Get();
	const FString From = VisionAbsolute(SavedFolder), To = FPaths::GetPath(Data(TEXT("any")));
	if (!Files.DirectoryExists(*(From / TEXT("Vision"))) || FPaths::IsSamePath(From, To)) return -1;
	TArray<FString> Found;
	Files.FindFilesRecursive(Found, *(From / TEXT("Vision")), TEXT("*.*"), true, false);
	if (Files.FileExists(*(From / TEXT("VirtualSheets.json")))) Found.Add(From / TEXT("VirtualSheets.json"));
	int32 Copied = 0;
	for (const FString& File : Found)
	{
		FString Relative = VisionAbsolute(File);
		if (!Relative.RemoveFromStart(From, ESearchCase::IgnoreCase)) continue;
		Relative.RemoveFromStart(TEXT("/"));
		const FString Into = To / Relative;
		// Never over something of the player's, and never moved: the developer folder stays as it is.
		if (Files.FileExists(*Into)) continue;
		if (Files.MakeDirectory(*FPaths::GetPath(Into), true) && Files.Copy(*Into, *File, false) == COPY_OK) ++Copied;
	}
	return Copied;
}

#undef VISION_EXE
#undef VISION_PYTHON
#undef VISION_VENV
