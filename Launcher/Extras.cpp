#include "Extras.h"
#include "System.h"

#include <algorithm>
#include <fstream>
#include <sstream>

using namespace System;

namespace
{
struct FStep { std::string Kind, Rest; };
struct FExtra { std::string Id, Name; bool bNvidia = false; uint64_t Disk = 0; std::vector<FStep> Steps; std::vector<std::string> Also; };

bool Find(const std::string& Id, const fs::path& List, FExtra& Out)
{
	std::ifstream In(List);
	std::string Row;
	bool bHere = false;
	while (std::getline(In, Row))
	{
		if (!Row.empty() && Row.back() == '\r') Row.pop_back();
		if (Row.empty() || Row[0] == '#') continue;
		const size_t Gap = Row.find(' ');
		const std::string Kind = Row.substr(0, Gap), Rest = Gap == std::string::npos ? "" : Row.substr(Gap + 1);
		if (Kind == "extra") { if (bHere) break; bHere = Rest == Id; Out.Id = Rest; }
		else if (!bHere) continue;
		else if (Kind == "name") Out.Name = Rest;
		else if (Kind == "needs") Out.bNvidia = Rest == "nvidia";
		else if (Kind == "disk") Out.Disk = std::stoull(Rest);
		else if (Kind == "also") Out.Also.push_back(Rest);
		else if (Kind == "get" || Kind == "msi" || Kind == "unpack" || Kind == "pip" || Kind == "copy" || Kind == "run") Out.Steps.push_back({Kind, Rest});
	}
	return bHere && Out.Id == Id && !Out.Steps.empty();
}

std::vector<std::string> Split(const std::string& Row)
{
	std::istringstream In(Row);
	std::vector<std::string> Out;
	for (std::string Word; In >> Word;) Out.push_back(Word);
	return Out;
}

/** An id or a place in Extras.txt never leaves its folder. */
bool IsPlain(const std::string& Name)
{
	return !Name.empty() && Name.find("..") == std::string::npos && Name.find_first_of(":\\\"") == std::string::npos && Name[0] != '/';
}

uint64_t LockBytes(const fs::path& Lock)
{
	std::ifstream In(Lock);
	for (std::string Row; std::getline(In, Row);) if (Row.rfind("# bytes ", 0) == 0) return std::stoull(Row.substr(8));
	return 0;
}

int Fail(const std::string& Words) { Say("error " + Words); return 1; }
}

int Extras::Get(const std::string& Id, const FPlaces& Places)
{
	FExtra Extra;
	if (!IsPlain(Id) || !Find(Id, Path(Places.List), Extra)) return Fail("This Vision does not know that extra.");
	if (Extra.bNvidia && !HasNvidia()) return Fail("This needs an NVIDIA graphics card, and none was found.");
	const fs::path Into = Path(Places.Into), Part = Into / Path(Id + ".partial"), Ready = Into / Path(Id);
	std::error_code Bad;
	fs::create_directories(Part, Bad);
	if (Bad) return Fail("Could not write to " + Text(Into) + ".");
	if (const uint64_t Free = FreeSpace(Into); Free && Free < Extra.Disk)
		return Fail("The disk needs " + std::to_string(Extra.Disk / 1000000000 + 1) + " GB free for this.");

	const std::map<std::string, std::string> Environment = {{"VISION_HOME", Places.Home}, {"VISION_APP", Places.App}, {"PYTHONNOUSERSITE", "1"}, {"PYTHONDONTWRITEBYTECODE", "1"},
		{"PYTHONHOME", ""}, {"PYTHONPATH", ""}, {"PIP_DISABLE_PIP_VERSION_CHECK", "1"}};
	std::ofstream Log(Into / Path(Id + ".log"), std::ios::trunc);
	const auto Note = [&Log](const std::string& Line) { Log << Line << std::endl; };
	// A file below the folder being filled, or {app}/... for one that came with Vision.
	const auto Place = [&](const std::string& Name) { return Name.rfind("{app}/", 0) == 0 ? Path(Places.App) / Path(Name.substr(6)) : Part / Path(Name); };

	uint64_t All = 1, Done = 0;
	for (const FStep& Step : Extra.Steps)
	{
		const auto W = Split(Step.Rest);
		if (Step.Kind == "get" && W.size() == 4) All += std::stoull(W[1]);
		if (Step.Kind == "pip" && W.size() == 2) All += LockBytes(Place(W[1]));
		// Every place is checked before anything is fetched.
		for (size_t i = Step.Kind == "get" ? 3 : 0; i < W.size(); ++i)
			if (W[i] != "." && !IsPlain(W[i].rfind("{app}/", 0) == 0 ? W[i].substr(6) : W[i])) return Fail("The list of extras is damaged. Reinstall Vision.");
	}
	int Shown = -1;
	const auto Progress = [&](uint64_t Now, const char* Words)
	{
		const int Share = int(std::min<uint64_t>(99, Now * 97 / All));
		if (Share != Shown) Say("progress " + std::to_string(Shown = Share) + " " + Words);
	};

	for (const FStep& Step : Extra.Steps)
	{
		const auto W = Split(Step.Rest);
		if (Step.Kind == "get")
		{
			if (W.size() != 4) return Fail("The list of extras is damaged. Reinstall Vision.");
			const uint64_t Size = std::stoull(W[1]);
			const fs::path File = Place(W[3]), Half = Path(Text(File) + ".half");
			Progress(Done, "Downloading");
			if (!fs::exists(File))
			{
				// Carries on where a stopped download ended. The sum below is what decides whether the file is good.
				if (fs::exists(Half) && fs::file_size(Half, Bad) >= Size) fs::remove(Half, Bad);
				const int Code = Run(Tool("curl"), {"--fail", "--location", "--silent", "--show-error", "--retry", "3", "--connect-timeout", "20", "--speed-limit", "1000", "--speed-time", "60",
#ifdef VISION_TEST
					"--proto", "=https,file",
#else
					"--proto", "=https",
#endif
					"--continue-at", "-", "--output", Text(Half), W[2]}, Note, {}, [&]()
				{
					std::error_code Quiet;
					const auto Now = fs::file_size(Half, Quiet);
					if (!Quiet) Progress(Done + std::min<uint64_t>(Now, Size), "Downloading");
				});
				if (Code) return Fail("The download stopped. Check your internet connection, then try again. What arrived is kept.");
				if (Sha256(Half) != W[0])
				{
					fs::remove(Half, Bad);
					return Fail("The download was not the file Vision expects, so it was deleted. Try again later.");
				}
				fs::rename(Half, File, Bad);
				if (Bad) return Fail("Could not write to " + Text(Part) + ".");
			}
			// Also when it was there from an earlier try: nothing runs that was not checked now.
			else if (Sha256(File) != W[0]) { fs::remove(File, Bad); return Fail("A file was damaged and is deleted. Try again."); }
			Done += Size;
		}
		else if (Step.Kind == "unpack" || Step.Kind == "msi")
		{
			if (W.size() != 2) return Fail("The list of extras is damaged. Reinstall Vision.");
			Say("progress " + std::to_string(std::max(0, Shown)) + " Unpacking");
			const fs::path To = Place(W[1]);
			fs::create_directories(To, Bad);
			// "msiexec /a" only unpacks. It installs nothing and needs no administrator.
			const int Code = Step.Kind == "msi" ? Run(Tool("msiexec"), {"/a", Text(Place(W[0])), "/qn", "TARGETDIR=" + Text(fs::weakly_canonical(To))}, Note)
				: Run(Tool("tar"), {"-xf", Text(Place(W[0])), "-C", Text(To)}, Note);
			if (Code) return Fail("Could not unpack the download. Try again.");
		}
		else if (Step.Kind == "pip")
		{
			if (W.size() != 2) return Fail("The list of extras is damaged. Reinstall Vision.");
			const fs::path Lock = Place(W[1]);
			const uint64_t Size = LockBytes(Lock);
			uint64_t Files = 0, Now = 0;
			const int Code = Run(Place(W[0]), {"-I", "-m", "pip", "install", "--isolated", "--no-deps", "--only-binary=:all:", "--require-hashes", "--no-warn-script-location",
				"--progress-bar", "raw", "--cache-dir", Text(Part / "cache"), "-r", Text(Lock)}, [&](const std::string& Line)
			{
				uint64_t At = 0, Of = 0;
				std::string First, Middle;
				std::istringstream Read(Line);
				if (Read >> First >> At >> Middle >> Of && First == "Progress" && Middle == "of")
				{
					Now = At;
					Progress(Done + std::min(Size, Files + Now), "Downloading");
					if (At >= Of) { Files += Of; Now = 0; }
				}
				else { Note(Line); if (Line.rfind("Installing", 0) == 0) Say("progress " + std::to_string(std::max(0, Shown)) + " Installing"); }
			}, Environment);
			if (Code) return Fail("The download stopped. Check your internet connection, then try again. What arrived is kept.");
			Done += Size;
		}
		else if (Step.Kind == "copy")
		{
			if (W.size() != 2) return Fail("The list of extras is damaged. Reinstall Vision.");
			fs::create_directories(Place(W[1]).parent_path(), Bad);
			fs::copy_file(Place(W[0]), Place(W[1]), fs::copy_options::overwrite_existing, Bad);
			if (Bad) return Fail("The download was incomplete. Try again.");
		}
		else if (Step.Kind == "run")
		{
			std::vector<std::string> Rest;
			for (size_t i = 1; i < W.size(); ++i) Rest.push_back(W[i].rfind("{app}/", 0) == 0 ? Text(Place(W[i])) : W[i]);
			Say("progress 98 Checking");
			if (Run(Place(W[0]), Rest, Note, Environment)) return Fail("It was downloaded, but does not work on this PC. Details are in " + Text(Into / Path(Id + ".log")) + ".");
		}
	}
	for (const FStep& Step : Extra.Steps) if (Step.Kind == "get") fs::remove(Place(Split(Step.Rest)[3]), Bad);
	fs::remove_all(Part / "cache", Bad);
	fs::remove_all(Ready, Bad);
	fs::rename(Part, Ready, Bad);
	if (Bad) return Fail("Could not finish. Close other programs that use the Vision folder, then try again.");
	Say("done");
	return 0;
}

int Extras::Remove(const std::string& Id, const FPlaces& Places)
{
	FExtra Extra;
	if (!IsPlain(Id) || !Find(Id, Path(Places.List), Extra)) return Fail("This Vision does not know that extra.");
	const fs::path Into = Path(Places.Into);
	std::error_code Bad, Quiet;
	fs::remove_all(Into / Path(Id), Bad);
	fs::remove_all(Into / Path(Id + ".partial"), Quiet);
	fs::remove(Into / Path(Id + ".log"), Quiet);
	// Files that its own setup put beside the readings of PDFs. The readings stay.
	for (const std::string& Name : Extra.Also) if (IsPlain(Name)) fs::remove_all(Path(Places.Home) / Path(Name), Quiet);
	if (Bad) return Fail("Some files are in use. Restart Vision, then remove it again.");
	Say("done");
	return 0;
}
