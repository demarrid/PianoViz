#pragma once
// What the launcher needs of the computer. Plain C++20, so the tests build it on any system.
#include <cstdint>
#include <filesystem>
#include <functional>
#include <map>
#include <string>
#include <vector>

namespace System
{
namespace fs = std::filesystem;

/** UTF-8 in and out, whatever the language of the PC. */
fs::path Path(const std::string& Utf8);
std::string Text(const fs::path& Path);

/** The folder of this program. */
fs::path Here();

/** One line to the game, which reads them from a pipe. Nothing is shown when nobody listens. */
void Say(const std::string& Line);

/** Runs a program without a window and waits. Each line it writes goes to Line. Returns its exit code, or -1 when it cannot start. */
int Run(const fs::path& Program, const std::vector<std::string>& Arguments, const std::function<void(const std::string&)>& Line = {},
	const std::map<std::string, std::string>& Environment = {}, const std::function<void()>& Meanwhile = {});

/** Starts a program and does not wait. */
bool Start(const fs::path& Program, const std::vector<std::string>& Arguments, const fs::path& Folder);

/** Starts a program in place of this one. On Linux the package stays open only as long as the first process lives. */
bool Become(const fs::path& Program, const std::vector<std::string>& Arguments, const fs::path& Folder);

/** A program that comes with the system, such as curl or tar. */
fs::path Tool(const char* Name);

/** Returns when the process is gone, or false after this many seconds. */
bool WaitFor(unsigned long Process, int Seconds);

/** Waits for programs in this folder with this name to finish, and ends them when they do not. They hold files that an update replaces. */
void Close(const fs::path& Folder, const char* Name, int Seconds);

/** A yes-or-no question in a window. Escape and closing it mean Otherwise. */
bool Ask(const std::string& Title, const std::string& Words, bool Otherwise);
void Tell(const std::string& Title, const std::string& Words);

/** Nothing when this PC can run Vision, or what it lacks in plain words. */
std::string Missing();
bool HasNvidia();
uint64_t FreeSpace(const fs::path& Folder);

/** Lower-case hex, or nothing when the file cannot be read. */
std::string Sha256(const fs::path& File);
}
