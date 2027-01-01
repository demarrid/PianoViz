// Vision.exe, the small program in front of the game. Unreal knows nothing of installing or updating, so this does both.
//
//   Vision                                   starts the game, and first does what Velopack asks while it installs, updates or removes
//   Vision --check stable|preview            says "update <version>" and its notes, or "current", or "error <words>"
//   Vision --download stable|preview         the same, then "progress <percent> Downloading" and "ready <version>"
//   Vision --apply stable|preview <process>  waits for the game to close, puts the downloaded version in place and starts it
//   Vision --extra get|remove <id> <list> <folder of extras> <folder that holds Saved> <app folder>
//
// The game starts the last four and reads their lines from a pipe. Nothing here runs unless the player or the daily check asks.
#include "Extras.h"
#include "System.h"
#include "Updates.h"

#include <cstdlib>

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <shellapi.h>
#endif

using namespace System;

namespace
{
fs::path Game()
{
#ifdef _WIN32
	return Here() / "Vision/Binaries/Win64/Vision-Win64-Shipping.exe";
#elif defined(__APPLE__)
	// Both lie in Vision.app/Contents/MacOS. Tools/Release/package.sh makes this program the one that macOS opens.
	for (const char* Name : {"Vision-Mac-Shipping", "Vision"}) if (fs::exists(Here() / Name)) return Here() / Name;
	return {};
#else
	return Here() / "Vision/Binaries/Linux/Vision-Linux-Shipping";
#endif
}

/** The folder that holds Saved and Extras. The same as VisionPaths::Data and Extras in the game. */
fs::path PlayerFolder()
{
#ifdef _WIN32
	wchar_t Folder[32768];
	const DWORD Size = GetEnvironmentVariableW(L"LOCALAPPDATA", Folder, DWORD(std::size(Folder)));
	return Size && Size < std::size(Folder) ? fs::path(Folder) / "Vision" : fs::path();
#else
	const char* Home = std::getenv("HOME");
#ifdef __APPLE__
	return Home ? fs::path(Home) / "Library/Application Support/Epic/Vision" : fs::path();
#else
	return Home ? fs::path(Home) / ".config/Epic/Vision" : fs::path();
#endif
#endif
}

/** Runs from a copy outside the program folder, because that folder is being removed. */
int Goodbye()
{
	const fs::path Folder = PlayerFolder();
	std::error_code Bad;
	if (Folder.empty() || !fs::exists(Folder, Bad)) return 0;
	// The downloads are not the player's work. Without Vision nothing uses them.
	fs::remove_all(Folder / "Extras", Bad);
	if (!fs::exists(Folder / "Saved", Bad)) return 0;
	if (Ask("Vision is removed", "Also delete your saved work?\n\nThis is your takes, sheets, presets, styles and sounds. Choose No to keep them for the next time you install Vision.", false))
	{
		fs::remove_all(Folder / "Saved", Bad);
		if (Bad) Tell("Vision", "Some files were in use and are still in " + Text(Folder) + ".");
		fs::remove(Folder, Bad);
	}
	return 0;
}

int Play(const std::vector<std::string>& Words)
{
#ifndef VISION_TEST    // the computers of GitHub have no graphics card, and nobody to answer
	if (const std::string Lacks = Missing(); !Lacks.empty() &&
		!Ask("Vision", "This PC may not be able to run Vision. It looks like it needs " + Lacks + ".\n\nTry to start it anyway?", false)) return 1;
#endif
	if (!Become(Game(), Words, Here()))
	{
		Tell("Vision", "Vision could not start. Some of its files are missing. Install it again over this one. Your saved work stays.");
		return 1;
	}
	return 0;
}

int Main(const std::vector<std::string>& Words)
{
	if (!Words.empty() && Words[0] == "--goodbye") return Goodbye();
	// Velopack starts this program for its own steps and may end it here.
	Updates::Hooks();
	if (Words.size() == 2 && Words[0] == "--check") return Updates::Check(Words[1] == "preview");
	if (Words.size() == 2 && Words[0] == "--download") return Updates::Download(Words[1] == "preview");
	if (Words.size() == 3 && Words[0] == "--apply") return Updates::Apply(Words[1] == "preview", std::strtoul(Words[2].c_str(), nullptr, 10));
	if (Words.size() == 7 && Words[0] == "--extra")
	{
		const Extras::FPlaces Places{Words[3], Words[4], Words[5], Words[6]};
		return Words[1] == "remove" ? Extras::Remove(Words[2], Places) : Extras::Get(Words[2], Places);
	}
	return Play(Words);
}
}

#ifdef _WIN32
int WINAPI wWinMain(HINSTANCE, HINSTANCE, PWSTR, int)
{
	int Count = 0;
	wchar_t** Raw = CommandLineToArgvW(GetCommandLineW(), &Count);
	std::vector<std::string> Words;
	for (int i = 1; i < Count; ++i) Words.push_back(Text(fs::path(Raw[i])));
	LocalFree(Raw);
	return Main(Words);
}
#else
int main(int Count, char** Raw) { return Main({Raw + 1, Raw + Count}); }
#endif
