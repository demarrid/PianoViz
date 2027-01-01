// Vision.exe, the small program in front of the game. Unreal knows nothing of installing or updating, so this does both.
//
//   Vision                                   starts the game, and first does what Velopack asks while it installs, updates or removes
//   Vision --check stable|preview            says "update <version>" and its notes, or "current", or "error <words>"
//   Vision --download stable|preview         the same, then "progress <percent> Downloading" and "ready <version>"
//   Vision --apply stable|preview <process>  waits for the game to close, puts the downloaded version in place and starts it
//   Vision --local-package <folder>         choose a local packaged build instead of releases
//   Vision --local-project <folder> <engine> choose a local Windows source project and Unreal installation
//   Vision --local-status | --local-clear    inspect or return to the installed release
//   Vision --local-restart <process>         wait for the game to save and close, then launch the selected build
//   Vision --installed [game arguments]     explicitly launch the installed release once
//   Vision --extra get|remove <id> <list> <folder of extras> <folder that holds Saved> <app folder>
//
// The game starts the last four and reads their lines from a pipe. Nothing here runs unless the player or the daily check asks.
#include "Extras.h"
#include "LocalBuild.h"
#include "System.h"
#include "Updates.h"

#include <cstdlib>
#include <charconv>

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

/** Runs from a copy outside the program folder, because that folder is being removed. */
int Goodbye()
{
	const fs::path Folder = LocalBuild::PlayerFolder();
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

int Play(const std::vector<std::string>& Words, bool bInstalled = false, bool bRequireLocal = false)
{
	const LocalBuild::FTarget Local = bInstalled ? LocalBuild::FTarget{} : LocalBuild::Read();
	if (bRequireLocal && !Local.IsLocal())
	{
		Tell("Vision local build", "The local launch choice was cleared. No other build was started.");
		return 1;
	}
	if (!Local.IsValid())
	{
#ifndef VISION_TEST
		if (!bRequireLocal && Ask("Vision local build", Local.Error + "\n\nOpen the installed release this time instead? No build files or preferences will change.", false))
			return Play(Words, true);
#endif
		// Developers can recover without interacting with a dialog.
		Say("error " + Local.Error);
		return 1;
	}
#ifndef VISION_TEST    // the computers of GitHub have no graphics card, and nobody to answer
	if (const std::string Lacks = Missing(); !Lacks.empty() &&
		!Ask("Vision", "This PC may not be able to run Vision. It looks like it needs " + Lacks + ".\n\nTry to start it anyway?", false)) return 1;
#endif
	LocalBuild::MarkSession(Local.IsLocal());
	std::vector<std::string> Arguments = Local.Arguments;
	if (Local.Kind != LocalBuild::EKind::Project) Arguments.insert(Arguments.end(), Words.begin(), Words.end());
	// A source project always receives exactly its own project path and known game flags.
	// The packaged game receives the normal launcher arguments, including file associations.
	if (!Become(Local.IsLocal() ? Local.Program : Game(), Arguments, Local.IsLocal() ? Local.WorkingDirectory : Here()))
	{
		Tell("Vision", Local.IsLocal() ? "The selected local Vision build could not start. Check or rebuild its files and try again. No release or local files were changed." : "Vision could not start. Some of its files are missing. Install it again over this one. Your saved work stays.");
		return 1;
	}
	return 0;
}

int Restart(const std::string& Process, bool bInstalled)
{
	unsigned long Id = 0;
	const auto Converted = std::from_chars(Process.data(), Process.data() + Process.size(), Id);
	if (!Id || Converted.ec != std::errc() || Converted.ptr != Process.data() + Process.size()) return 1;
	if (!WaitFor(Id, 60)) { Tell("Vision", "Vision is still open; the local build was not restarted."); return 1; }
	return Play({}, bInstalled, !bInstalled);
}

int Main(const std::vector<std::string>& Words)
{
	if (!Words.empty())
	{
		if (Words[0] == "--local-package" && Words.size() == 2) return LocalBuild::Select(LocalBuild::EKind::Package, Words[1]);
		if (Words[0] == "--local-project" && Words.size() == 3) return LocalBuild::Select(LocalBuild::EKind::Project, Words[1], Words[2]);
		if (Words[0] == "--local-clear" && Words.size() == 1) return LocalBuild::Clear();
		if (Words[0] == "--local-status" && Words.size() == 1) return LocalBuild::Status();
		if (Words[0] == "--local-validate" && Words.size() == 1) return LocalBuild::Status(true);
		if (Words[0] == "--local-restart" && Words.size() == 2) return Restart(Words[1], false);
		if (Words[0] == "--installed-restart" && Words.size() == 2) return Restart(Words[1], true);
		if (Words[0] == "--installed-status" && Words.size() == 1)
		{
			std::error_code Bad;
			if (fs::is_regular_file(Game(), Bad) && !Bad) { Say("done"); return 0; }
			Say("error The installed Vision executable is unavailable."); return 1;
		}
		if (Words[0] == "--installed") return Play(std::vector<std::string>(Words.begin() + 1, Words.end()), true);
		if (Words[0].starts_with("--local-") || Words[0].starts_with("--installed-"))
		{
			Say("error Invalid launch preference command."); return 1;
		}
	}
	if (!Words.empty() && Words[0] == "--goodbye") return Goodbye();
	if (!Words.empty() && (Words[0] == "--check" || Words[0] == "--download" || Words[0] == "--apply") && LocalBuild::Read().IsLocal())
	{
		Say("error Local build mode is selected. Return to the installed release before using GitHub updates.");
		return 1;
	}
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
