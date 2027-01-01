#include "LocalBuild.h"

#include <algorithm>
#include <chrono>
#include <cstdlib>
#include <fstream>
#include <sstream>

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#endif

using namespace System;

namespace
{
constexpr const char* Magic = "VisionLocal1";
bool SafeLine(const std::string& Word)
{
	return !Word.empty() && Word.find_first_of("\r\n") == std::string::npos && Word.find('\0') == std::string::npos;
}
fs::path Directory(const fs::path& Path)
{
	std::error_code Bad;
	if (!Path.is_absolute() || !fs::is_directory(Path, Bad) || Bad) return {};
	const fs::path Full = fs::canonical(Path, Bad);
	return Bad ? fs::path() : Full;
}
bool IsFile(const fs::path& File)
{
	std::error_code Bad;
	return fs::is_regular_file(File, Bad) && !Bad;
}
int Failed(const std::string& Problem) { Say("error " + Problem); return 1; }
bool WriteChoice(const fs::path& File, const std::string& Text)
{
	std::error_code Bad;
	fs::create_directories(File.parent_path(), Bad);
	if (Bad) return false;
	fs::path Temp = File;
	Temp += ".tmp-" + std::to_string(std::chrono::steady_clock::now().time_since_epoch().count());
	{
		std::ofstream Out(Temp, std::ios::binary | std::ios::trunc);
		Out << Text;
		Out.flush();
		if (!Out.good()) { Out.close(); fs::remove(Temp, Bad); return false; }
		Out.close();
		if (Out.fail()) { fs::remove(Temp, Bad); return false; }
	}
#ifdef _WIN32
	if (MoveFileExW(Temp.c_str(), File.c_str(), MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) return true;
#else
	fs::rename(Temp, File, Bad);
	if (!Bad) return true;
#endif
	fs::remove(Temp, Bad);
	return false;
}
}

fs::path LocalBuild::PlayerFolder()
{
#ifdef _WIN32
	wchar_t Folder[32768];
	const DWORD Size = GetEnvironmentVariableW(L"LOCALAPPDATA", Folder, DWORD(std::size(Folder)));
	return Size && Size < std::size(Folder) ? fs::path(Folder) / "Vision" : fs::path();
#else
	const char* Home = std::getenv("HOME");
#ifdef __APPLE__
	return Home && *Home ? fs::path(Home) / "Library/Application Support/Epic/Vision" : fs::path();
#else
	return Home && *Home ? fs::path(Home) / ".config/Epic/Vision" : fs::path();
#endif
#endif
}

fs::path LocalBuild::Preference()
{
	const fs::path Folder = PlayerFolder();
	return Folder.empty() ? Folder : Folder / "Launcher/local-build.txt";
}

LocalBuild::FTarget LocalBuild::Resolve(EKind Kind, const fs::path& Folder, const fs::path& Engine)
{
	FTarget Out;
	Out.Kind = Kind;
	Out.Folder = Folder;
	Out.Engine = Engine;
	const auto Fail = [&](const char* Problem) { Out.Error = Problem; return Out; };
	if (Kind != EKind::Package && Kind != EKind::Project) return Fail("Unknown local build type.");
	if (!SafeLine(Text(Folder)) || (!Engine.empty() && !SafeLine(Text(Engine)))) return Fail("A folder name cannot contain a line break.");
	Out.Folder = Directory(Folder);
	if (Out.Folder.empty()) { Out.Folder = Folder; return Fail("The selected local folder is missing or is not an absolute folder path."); }
	if (!SafeLine(Text(Out.Folder))) return Fail("A resolved folder name cannot contain a line break.");
	if (Kind == EKind::Project)
	{
#ifdef _WIN32
		Out.Engine = Directory(Engine);
		if (Out.Engine.empty()) { Out.Engine = Engine; return Fail("The selected Unreal Engine folder no longer exists."); }
		if (!SafeLine(Text(Out.Engine))) return Fail("A resolved engine folder name cannot contain a line break.");
		const fs::path Project = Out.Folder / "Vision.uproject";
		// Accept the selected Unreal installation root or its Engine subfolder, and never run a script or arbitrary executable.
		for (const fs::path& Candidate : {Out.Engine / "Engine/Binaries/Win64/UnrealEditor.exe", Out.Engine / "Binaries/Win64/UnrealEditor.exe"})
			if (IsFile(Candidate)) { Out.Program = Candidate; break; }
		if (!IsFile(Project)) return Fail("That folder does not contain Vision.uproject.");
		if (!IsFile(Out.Folder / "Binaries/Win64/UnrealEditor-Vision.dll")) return Fail("Compile the VisionEditor development target in this project first.");
		if (Out.Program.empty()) return Fail("That Unreal Engine folder does not contain UnrealEditor.exe.");
		Out.WorkingDirectory = Out.Folder;
		Out.Arguments = {Text(Project), "-game", "-fullscreen", "-UseDesktopResolutionForFullscreen", "-NoSplash"};
#else
		return Fail("Starting a source project through the launcher is currently supported on Windows. Choose a packaged local build instead.");
#endif
	}
	else
	{
#ifdef _WIN32
		const std::vector<fs::path> Roots{Out.Folder / "Vision/Binaries/Win64", Out.Folder / "Binaries/Win64"};
		const std::vector<fs::path> Names{"Vision-Win64-Shipping.exe", "Vision-Win64-Development.exe", "Vision.exe"};
#elif defined(__APPLE__)
		const std::vector<fs::path> Roots{Out.Folder / "Vision.app/Contents/MacOS", Out.Folder / "Contents/MacOS", Out.Folder};
		const std::vector<fs::path> Names{"Vision-Mac-Shipping", "Vision-Mac-Development", "Vision"};
#else
		const std::vector<fs::path> Roots{Out.Folder / "Vision/Binaries/Linux", Out.Folder / "Binaries/Linux"};
		const std::vector<fs::path> Names{"Vision-Linux-Shipping", "Vision-Linux-Development", "Vision"};
#endif
		for (const auto& Root : Roots)
		{
			for (const auto& Name : Names) if (IsFile(Root / Name)) { Out.Program = Root / Name; break; }
			if (!Out.Program.empty()) break;
		}
		if (Out.Program.empty()) return Fail("No packaged Vision executable was found in that folder. Build or package Vision first.");
		#ifdef __APPLE__
		Out.WorkingDirectory = Out.Program.parent_path();
#else
		Out.WorkingDirectory = Out.Program.parent_path().parent_path().parent_path().parent_path();
#endif
	}
	std::error_code Bad;
	const fs::path Launcher = fs::canonical(Here() /
#ifdef _WIN32
		"Vision.exe"
#else
		"VisionStart"
#endif
		, Bad);
	if (!Bad && !Launcher.empty() && fs::equivalent(Launcher, Out.Program, Bad) && !Bad)
		return Fail("Choose the local game build, not this launcher.");
	return Out;
}

LocalBuild::FTarget LocalBuild::Read()
{
	const fs::path File = Preference();
	if (File.empty()) return {};
	std::error_code Bad;
	const bool Exists = fs::exists(File, Bad);
	if (!Exists && !Bad) return {};
	FTarget Invalid;
	Invalid.Kind = EKind::Invalid;
	Invalid.Error = "The local-build preference could not be read. Clear it or choose a new local folder.";
	if (Bad || !fs::is_regular_file(File, Bad) || Bad || fs::file_size(File, Bad) > 262144 || Bad) return Invalid;
	std::ifstream In(File, std::ios::binary);
	std::string Header, Kind, Folder, Engine, Extra;
	if (!std::getline(In, Header) || !std::getline(In, Kind) || !std::getline(In, Folder) || !std::getline(In, Engine) ||
		std::getline(In, Extra) || In.bad() || Header != Magic || !SafeLine(Folder)) return Invalid;
	if (Kind == "package" && Engine.empty()) return Resolve(EKind::Package, Path(Folder));
	if (Kind == "project" && SafeLine(Engine)) return Resolve(EKind::Project, Path(Folder), Path(Engine));
	return Invalid;
}

int LocalBuild::Select(EKind Kind, const std::string& Folder, const std::string& Engine)
{
	const FTarget Target = Resolve(Kind, Path(Folder), Path(Engine));
	if (!Target.IsValid()) return Failed(Target.Error);
	const fs::path Config = Preference();
	if (Config.empty()) return Failed("Could not locate your Vision preferences.");
	const std::string Contents = std::string(Magic) + "\n" + (Kind == EKind::Package ? "package" : "project") + "\n" +
		Text(Target.Folder) + "\n" + Text(Target.Engine) + "\n";
	if (!WriteChoice(Config, Contents)) return Failed("Could not save the local folder. The previous launch choice was kept.");
	Say("done");
	return 0;
}

int LocalBuild::Clear()
{
	const fs::path Config = Preference();
	if (Config.empty()) return Failed("Could not locate your Vision preferences.");
	std::error_code Bad;
	if (fs::is_directory(Config, Bad) && !Bad) return Failed("The preference is a folder, so it was not removed.");
	Bad.clear();
	fs::remove(Config, Bad);
	if (Bad) return Failed("Could not clear the local folder. The previous launch choice was kept.");
	Say("done");
	return 0;
}

int LocalBuild::Status(bool bRequireLocal)
{
	const FTarget Target = Read();
	if (!Target.IsLocal())
	{
		Say("release");
		return bRequireLocal ? Failed("No local build is selected.") : 0;
	}
	Say(std::string("local ") + (Target.Kind == EKind::Package ? "package" : Target.Kind == EKind::Project ? "project" : "invalid"));
	if (!Target.Folder.empty()) Say("folder " + Text(Target.Folder));
	if (!Target.Engine.empty()) Say("engine " + Text(Target.Engine));
	if (!Target.IsValid()) return Failed(Target.Error);
	Say("program " + Text(Target.Program));
	return 0;
}

void LocalBuild::MarkSession(bool bLocal)
{
#ifdef _WIN32
	SetEnvironmentVariableW(L"VISION_LOCAL_BUILD", bLocal ? L"1" : nullptr);
	const fs::path Control = Here() / "Vision.exe";
	SetEnvironmentVariableW(L"VISION_LOCAL_LAUNCHER", bLocal ? Control.c_str() : nullptr);
#else
	if (bLocal)
	{
		setenv("VISION_LOCAL_BUILD", "1", 1);
		fs::path Control = Here() / "VisionStart";
#if defined(__linux__)
		// The outer AppImage survives a restart; a path in its old temporary mount may not.
		if (const char* Image = std::getenv("APPIMAGE"); Image && *Image)
		{
			const fs::path Candidate = Path(Image);
			if (Candidate.is_absolute() && Candidate.extension() == ".AppImage" && IsFile(Candidate)) Control = Candidate;
		}
#endif
		setenv("VISION_LOCAL_LAUNCHER", Text(Control).c_str(), 1);
	}
	else
	{
		unsetenv("VISION_LOCAL_BUILD");
		unsetenv("VISION_LOCAL_LAUNCHER");
	}
#endif
}
