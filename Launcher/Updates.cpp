#include "Updates.h"
#include "LocalBuild.h"
#include "System.h"

#include <Velopack.hpp>

#include <sstream>

using namespace System;

#ifndef VISION_RELEASES
#define VISION_RELEASES "https://github.com/demarrid/Vision"
#endif

namespace
{
/** The channels that Tools/Release/Release.ps1 writes. */
#if defined(_WIN32)
constexpr const char* Stable = "win", *Preview = "win-preview";
#elif defined(__APPLE__)
constexpr const char* Stable = "osx", *Preview = "osx-preview";
#else
constexpr const char* Stable = "linux", *Preview = "linux-preview";
#endif

std::unique_ptr<Velopack::UpdateManager> Manager(bool bPreview)
{
	Velopack::UpdateOptions Options{};
	Options.AllowVersionDowngrade = false;
	Options.ExplicitChannel = bPreview ? Preview : Stable;
	Options.MaximumDeltasBeforeFallback = 10;
	const std::string From = VISION_RELEASES;
	if (From.rfind("https://github.com/", 0) == 0)
		return std::make_unique<Velopack::UpdateManager>(std::make_unique<Velopack::GithubSource>(From, "", bPreview), &Options);
	return std::make_unique<Velopack::UpdateManager>(From, &Options);    // a folder, in the test
}

/** 1.10.0 comes after 1.9.0, and 1.1.0 after 1.1.0-preview.2. */
bool IsNewer(const std::string& A, const std::string& B)
{
	const auto Read = [](const std::string& V)
	{
		std::vector<long> Out;
		const size_t Dash = V.find('-');
		std::istringstream Main(V.substr(0, Dash));
		for (std::string Part; std::getline(Main, Part, '.');) Out.push_back(std::strtol(Part.c_str(), nullptr, 10));
		Out.resize(3);
		Out.push_back(Dash == std::string::npos);
		if (Dash != std::string::npos) if (const size_t Last = V.find_last_of('.'); Last > Dash && Last != std::string::npos) Out.push_back(std::strtol(V.c_str() + Last + 1, nullptr, 10));
		return Out;
	};
	return Read(A) > Read(B);
}

struct FFound { std::unique_ptr<Velopack::UpdateManager> From; std::optional<Velopack::UpdateInfo> What; };

/** The newest one. Someone who takes previews also gets a finished version as soon as it is newer. */
FFound Newest(bool bPreview)
{
	FFound Best;
	for (const bool bEarly : {false, true})
	{
		if (bEarly && !bPreview) break;
		auto From = Manager(bEarly);
		try
		{
			auto What = From->CheckForUpdates();
			if (What && (!Best.What || IsNewer(What->TargetFullRelease.Version, Best.What->TargetFullRelease.Version))) Best = {std::move(From), std::move(What)};
		}
		// A channel without any release yet is an error to Velopack. It is none when the other channel answered.
		catch (const std::exception&) { if (bEarly == bPreview && !Best.What) throw; }
	}
	return Best;
}

void Announce(const Velopack::UpdateInfo& What)
{
	Say("update " + What.TargetFullRelease.Version);
	std::istringstream Notes(What.TargetFullRelease.NotesMarkdown);
	int Count = 0;
	for (std::string Row; Count < 40 && std::getline(Notes, Row);)
	{
		if (!Row.empty() && Row.back() == '\r') Row.pop_back();
		if (!Row.empty()) { Say("note " + Row.substr(0, 400)); ++Count; }
	}
}

int Guard(const std::function<int()>& Do, const char* Words)
{
	try { return Do(); }
	catch (const std::exception& Problem)
	{
		Say(std::string("detail ") + Problem.what());
		Say(std::string("error ") + Words);
		return 1;
	}
}

/** The program folder is being removed, so the question is asked by a copy in the folder for temporary files. */
void BeforeRemoval(void*, const char*)
{
	std::error_code Bad;
	const fs::path Copy = fs::temp_directory_path(Bad) /
#ifdef _WIN32
		"Vision-removed.exe", Self = Here() / "Vision.exe";
#else
		"vision-removed", Self = Here() / "VisionStart";
#endif
	fs::copy_file(Self, Copy, fs::copy_options::overwrite_existing, Bad);
	if (!Bad) Start(Copy, {"--goodbye"}, Copy.parent_path());
}

void BeforeUpdate(void*, const char*) { Close(Here(), "PianoHost.exe", 5); }
}

void Updates::Hooks()
{
	// The player decides when to restart, so a version that was downloaded earlier is not put in place by surprise.
	try { Velopack::VelopackApp::Build().SetAutoApplyOnStartup(false).OnBeforeUninstall(BeforeRemoval).OnBeforeUpdate(BeforeUpdate).Run(); }
	catch (const std::exception&) {}    // not installed, as in a developer's folder
}

int Updates::Check(bool bPreview)
{
	return Guard([&]()
	{
		const FFound Found = Newest(bPreview);
		if (Found.What) Announce(*Found.What);
		else Say("current");
		return 0;
	}, "Could not look for updates. Check your internet connection, then try again.");
}

int Updates::Download(bool bPreview)
{
	return Guard([&]()
	{
		const FFound Found = Newest(bPreview);
		if (!Found.What) { Say("current"); return 0; }
		Found.From->DownloadUpdates(*Found.What, [](void*, size_t Share) { Say("progress " + std::to_string(Share) + " Downloading"); });
		Say("ready " + Found.What->TargetFullRelease.Version);
		return 0;
	}, "The update could not be downloaded. This version keeps working. Check your internet connection, then try again.");
}

int Updates::Apply(bool bPreview, unsigned long Game)
{
	return Guard([&]()
	{
		const auto From = Manager(bPreview);
		const auto Ready = From->UpdatePendingRestart();
		if (!Ready) { Tell("Vision", "The update is not there any more. Open Vision and choose Check for updates."); return 1; }
		// Nothing is ended here: a game that still saves gets its time, and if it stays open the update waits for another day.
		if (!WaitFor(Game, 60)) { Tell("Vision", "Vision is still open, so it was not updated. Close it and try again."); return 1; }
		if (LocalBuild::Read().IsLocal()) { Tell("Vision", "Local build mode was selected, so the downloaded release was not applied."); return 1; }
		Close(Here(), "PianoHost.exe", 10);
		From->WaitExitThenApplyUpdates(*Ready, false, true);
		return 0;
	}, "The update could not be put in place. This version keeps working.");
}
