#include "System.h"

#include <algorithm>
#include <chrono>
#include <cstdio>
#include <thread>

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <d3d12.h>
#include <shellapi.h>
#include <tlhelp32.h>
#else
#include <cerrno>
#include <csignal>
#include <fcntl.h>
#include <poll.h>
#include <sys/wait.h>
#include <unistd.h>
#ifdef __APPLE__
#include <mach-o/dyld.h>
#endif
extern char** environ;
#endif

namespace System
{
namespace
{
/** Hands whole lines on. curl and pip also end a line with a carriage return. */
struct FLines
{
	const std::function<void(const std::string&)>& Line;
	std::string Held;
	void Take(const char* Bytes, size_t Count)
	{
		for (size_t i = 0; i < Count; ++i)
		{
			if (Bytes[i] != '\n' && Bytes[i] != '\r') { Held += Bytes[i]; continue; }
			Flush();
		}
	}
	void Flush() { if (!Held.empty() && Line) Line(Held); Held.clear(); }
};
}

#ifdef _WIN32

namespace
{
std::wstring Wide(const std::string& Utf8)
{
	const int Size = MultiByteToWideChar(CP_UTF8, 0, Utf8.data(), int(Utf8.size()), nullptr, 0);
	std::wstring Out(size_t(Size), 0);
	MultiByteToWideChar(CP_UTF8, 0, Utf8.data(), int(Utf8.size()), Out.data(), Size);
	return Out;
}

std::string Narrow(const std::wstring& Words)
{
	const int Size = WideCharToMultiByte(CP_UTF8, 0, Words.data(), int(Words.size()), nullptr, 0, nullptr, nullptr);
	std::string Out(size_t(Size), 0);
	WideCharToMultiByte(CP_UTF8, 0, Words.data(), int(Words.size()), Out.data(), Size, nullptr, nullptr);
	return Out;
}

/** One argument as CommandLineToArgvW reads it back. */
std::wstring Quoted(const std::wstring& Word)
{
	if (!Word.empty() && Word.find_first_of(L" \t\"") == std::wstring::npos) return Word;
	std::wstring Out = L"\"";
	size_t Slashes = 0;
	for (wchar_t C : Word)
	{
		if (C == L'\\') { ++Slashes; continue; }
		Out.append(C == L'"' ? Slashes * 2 + 1 : Slashes, L'\\');
		Slashes = 0;
		Out += C;
	}
	Out.append(Slashes * 2, L'\\');
	return Out + L'"';
}

std::wstring CommandLine(const fs::path& Program, const std::vector<std::string>& Arguments)
{
	std::wstring Out = Quoted(Program.wstring());
	for (const std::string& Word : Arguments)
	{
		// msiexec reads its own command line and wants the quotes after the equals sign.
		if (Word.rfind("TARGETDIR=", 0) == 0) Out += L" TARGETDIR=\"" + Wide(Word.substr(10)) + L"\"";
		else Out += L" " + Quoted(Wide(Word));
	}
	return Out;
}

struct FHandle
{
	HANDLE Value = nullptr;
	~FHandle() { if (Value && Value != INVALID_HANDLE_VALUE) CloseHandle(Value); }
	operator HANDLE() const { return Value; }
};

/** Programs started by Run end with this one, also when the game stops it to cancel a download. */
HANDLE Together()
{
	static const HANDLE Job = []()
	{
		const HANDLE Made = CreateJobObjectW(nullptr, nullptr);
		JOBOBJECT_EXTENDED_LIMIT_INFORMATION Limits = {};
		Limits.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
		SetInformationJobObject(Made, JobObjectExtendedLimitInformation, &Limits, sizeof(Limits));
		return Made;
	}();
	return Job;
}
}

fs::path Path(const std::string& Utf8) { return fs::path(Wide(Utf8)); }
std::string Text(const fs::path& Path) { return Narrow(Path.wstring()); }

fs::path Here()
{
	std::wstring Name(32768, 0);
	Name.resize(GetModuleFileNameW(nullptr, Name.data(), DWORD(Name.size())));
	return fs::path(Name).parent_path();
}

void Say(const std::string& Line)
{
	const HANDLE Out = GetStdHandle(STD_OUTPUT_HANDLE);
	if (!Out || Out == INVALID_HANDLE_VALUE) return;
	const std::string Row = Line + "\n";
	DWORD Written = 0;
	WriteFile(Out, Row.data(), DWORD(Row.size()), &Written, nullptr);
}

int Run(const fs::path& Program, const std::vector<std::string>& Arguments, const std::function<void(const std::string&)>& Line,
	const std::map<std::string, std::string>& Environment, const std::function<void()>& Meanwhile)
{
	for (const auto& [Name, Value] : Environment) SetEnvironmentVariableW(Wide(Name).c_str(), Value.empty() ? nullptr : Wide(Value).c_str());
	SECURITY_ATTRIBUTES Shared = {sizeof(Shared), nullptr, TRUE};
	FHandle Read, Write, Nothing;
	if (!CreatePipe(&Read.Value, &Write.Value, &Shared, 0)) return -1;
	SetHandleInformation(Read, HANDLE_FLAG_INHERIT, 0);
	Nothing.Value = CreateFileW(L"NUL", GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, &Shared, OPEN_EXISTING, 0, nullptr);
	STARTUPINFOW Begin = {};
	Begin.cb = sizeof(Begin);
	Begin.dwFlags = STARTF_USESTDHANDLES;
	Begin.hStdInput = Nothing; Begin.hStdOutput = Begin.hStdError = Write;
	PROCESS_INFORMATION Child = {};
	std::wstring Command = CommandLine(Program, Arguments);
	if (!CreateProcessW(Program.c_str(), Command.data(), nullptr, nullptr, TRUE, CREATE_NO_WINDOW | CREATE_SUSPENDED, nullptr, nullptr, &Begin, &Child)) return -1;
	FHandle Process{Child.hProcess}, Thread{Child.hThread};
	AssignProcessToJobObject(Together(), Process);
	ResumeThread(Thread);
	CloseHandle(Write.Value);
	Write.Value = nullptr;
	FLines Lines{Line, {}};
	char Part[4096];
	for (;;)
	{
		DWORD Waiting = 0, Got = 0;
		const bool bOpen = PeekNamedPipe(Read, nullptr, 0, nullptr, &Waiting, nullptr) != 0;
		if (Waiting && ReadFile(Read, Part, sizeof(Part), &Got, nullptr) && Got) { Lines.Take(Part, Got); continue; }
		if (Meanwhile) Meanwhile();
		if (!bOpen || WaitForSingleObject(Process, 200) == WAIT_OBJECT_0)
		{
			// What it wrote last may still be in the pipe.
			if (PeekNamedPipe(Read, nullptr, 0, nullptr, &Waiting, nullptr) && Waiting) continue;
			break;
		}
	}
	Lines.Flush();
	WaitForSingleObject(Process, INFINITE);
	DWORD Code = 1;
	GetExitCodeProcess(Process, &Code);
	return int(Code);
}

bool Start(const fs::path& Program, const std::vector<std::string>& Arguments, const fs::path& Folder)
{
	STARTUPINFOW Begin = {};
	Begin.cb = sizeof(Begin);
	PROCESS_INFORMATION Child = {};
	std::wstring Command = CommandLine(Program, Arguments);
	if (!CreateProcessW(Program.c_str(), Command.data(), nullptr, nullptr, FALSE, 0, nullptr, Folder.c_str(), &Begin, &Child)) return false;
	AllowSetForegroundWindow(Child.dwProcessId);
	CloseHandle(Child.hThread);
	CloseHandle(Child.hProcess);
	return true;
}

bool Become(const fs::path& Program, const std::vector<std::string>& Arguments, const fs::path& Folder) { return Start(Program, Arguments, Folder); }

fs::path Tool(const char* Name)
{
	// Only from the system's own folder, never from PATH or the current one.
	wchar_t Folder[MAX_PATH] = {};
	GetSystemDirectoryW(Folder, MAX_PATH);
	return fs::path(Folder) / Path(std::string(Name) + ".exe");
}

bool WaitFor(unsigned long Id, int Seconds)
{
	const FHandle Process{OpenProcess(SYNCHRONIZE, FALSE, Id)};
	return !Process.Value || WaitForSingleObject(Process, DWORD(Seconds) * 1000) == WAIT_OBJECT_0;
}

void Close(const fs::path& Folder, const char* Name, int Seconds)
{
	const FHandle List{CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)};
	PROCESSENTRY32W Entry = {};
	Entry.dwSize = sizeof(Entry);
	for (BOOL bMore = Process32FirstW(List, &Entry); bMore; bMore = Process32NextW(List, &Entry))
	{
		if (_wcsicmp(Entry.szExeFile, Path(Name).c_str()) != 0) continue;
		const FHandle Process{OpenProcess(SYNCHRONIZE | PROCESS_TERMINATE | PROCESS_QUERY_LIMITED_INFORMATION, FALSE, Entry.th32ProcessID)};
		wchar_t Full[32768];
		DWORD Size = DWORD(std::size(Full));
		if (!Process.Value || !QueryFullProcessImageNameW(Process, 0, Full, &Size)) continue;
		// Another copy of Vision, such as a developer's, keeps its own.
		std::error_code Bad;
		const auto Inside = fs::relative(fs::path(Full), Folder, Bad);
		if (Bad || Inside.empty() || *Inside.begin() == "..") continue;
		if (WaitForSingleObject(Process, DWORD(Seconds) * 1000) != WAIT_OBJECT_0) TerminateProcess(Process, 0);
	}
}

bool Ask(const std::string& Title, const std::string& Words, bool Otherwise)
{
	// Closing a yes-or-no box is not possible, so the button that Enter presses is the safe one.
	return MessageBoxW(nullptr, Wide(Words).c_str(), Wide(Title).c_str(), MB_YESNO | MB_ICONQUESTION | MB_SETFOREGROUND | (Otherwise ? MB_DEFBUTTON1 : MB_DEFBUTTON2)) == IDYES;
}

void Tell(const std::string& Title, const std::string& Words)
{
	MessageBoxW(nullptr, Wide(Words).c_str(), Wide(Title).c_str(), MB_OK | MB_ICONINFORMATION | MB_SETFOREGROUND);
}

std::string Missing()
{
	if (!IsProcessorFeaturePresent(40 /* PF_AVX2_INSTRUCTIONS_AVAILABLE */)) return "a newer processor (one with AVX2, made since about 2013)";
	const HMODULE Library = LoadLibraryExW(L"d3d12.dll", nullptr, LOAD_LIBRARY_SEARCH_SYSTEM32);
	const auto Create = Library ? reinterpret_cast<PFN_D3D12_CREATE_DEVICE>(reinterpret_cast<void*>(GetProcAddress(Library, "D3D12CreateDevice"))) : nullptr;
	ID3D12Device* Device = nullptr;
	if (!Create || FAILED(Create(nullptr, D3D_FEATURE_LEVEL_12_0, __uuidof(ID3D12Device), reinterpret_cast<void**>(&Device)))) return "a graphics card with DirectX 12";
	// Unreal's SM6 needs shader model 6.6.
	D3D12_FEATURE_DATA_SHADER_MODEL Model = {static_cast<D3D_SHADER_MODEL>(0x66)};
	const bool bGood = SUCCEEDED(Device->CheckFeatureSupport(D3D12_FEATURE_SHADER_MODEL, &Model, sizeof(Model))) && Model.HighestShaderModel >= 0x66;
	Device->Release();
	return bGood ? "" : "a newer graphics driver, or a graphics card with shader model 6.6";
}

bool HasNvidia() { return LoadLibraryExW(L"nvcuda.dll", nullptr, LOAD_LIBRARY_SEARCH_SYSTEM32) != nullptr; }

#else

fs::path Path(const std::string& Utf8) { return fs::path(Utf8); }
std::string Text(const fs::path& Path) { return Path.string(); }

fs::path Here()
{
#ifdef __APPLE__
	char Name[4096];
	uint32_t Size = sizeof(Name);
	return _NSGetExecutablePath(Name, &Size) ? fs::path() : fs::canonical(Name).parent_path();
#else
	return fs::read_symlink("/proc/self/exe").parent_path();
#endif
}

void Say(const std::string& Line) { std::fputs((Line + "\n").c_str(), stdout); std::fflush(stdout); }

namespace
{
pid_t Spawn(const fs::path& Program, const std::vector<std::string>& Arguments, const std::map<std::string, std::string>& Environment, int Out, const fs::path& Folder)
{
	std::vector<std::string> Words{Program.string()};
	Words.insert(Words.end(), Arguments.begin(), Arguments.end());
	std::vector<char*> List;
	for (std::string& Word : Words) List.push_back(Word.data());
	List.push_back(nullptr);
	const pid_t Child = fork();
	if (Child) return Child;
	for (const auto& [Name, Value] : Environment) if (Value.empty()) unsetenv(Name.c_str()); else setenv(Name.c_str(), Value.c_str(), 1);
	if (!Folder.empty() && chdir(Folder.c_str())) _exit(127);
	if (Out >= 0) { const int Null = open("/dev/null", O_RDONLY); dup2(Null, 0); dup2(Out, 1); dup2(Out, 2); }
	execv(List[0], List.data());
	_exit(127);
}
}

int Run(const fs::path& Program, const std::vector<std::string>& Arguments, const std::function<void(const std::string&)>& Line,
	const std::map<std::string, std::string>& Environment, const std::function<void()>& Meanwhile)
{
	int Ends[2];
	if (pipe(Ends)) return -1;
	fcntl(Ends[0], F_SETFD, FD_CLOEXEC);
	const pid_t Child = Spawn(Program, Arguments, Environment, Ends[1], {});
	close(Ends[1]);
	if (Child < 0) { close(Ends[0]); return -1; }
	FLines Lines{Line, {}};
	char Part[4096];
	for (;;)
	{
		pollfd Wait{Ends[0], POLLIN, 0};
		if (poll(&Wait, 1, 200) > 0)
		{
			const ssize_t Got = read(Ends[0], Part, sizeof(Part));
			if (Got <= 0) break;
			Lines.Take(Part, size_t(Got));
		}
		else if (Meanwhile) Meanwhile();
	}
	close(Ends[0]);
	Lines.Flush();
	int State = 0;
	waitpid(Child, &State, 0);
	const int Code = WIFEXITED(State) ? WEXITSTATUS(State) : -1;
	return Code == 127 ? -1 : Code;
}

bool Start(const fs::path& Program, const std::vector<std::string>& Arguments, const fs::path& Folder) { return fs::exists(Program) && Spawn(Program, Arguments, {}, -1, Folder) > 0; }

bool Become(const fs::path& Program, const std::vector<std::string>& Arguments, const fs::path& Folder)
{
	std::vector<std::string> Words{Program.string()};
	Words.insert(Words.end(), Arguments.begin(), Arguments.end());
	std::vector<char*> List;
	for (std::string& Word : Words) List.push_back(Word.data());
	List.push_back(nullptr);
	if (chdir(Folder.c_str())) return false;
	execv(List[0], List.data());
	return false;
}

fs::path Tool(const char* Name)
{
	for (const char* Folder : {"/usr/bin", "/bin"}) if (fs::exists(fs::path(Folder) / Name)) return fs::path(Folder) / Name;
	return Name;
}

bool WaitFor(unsigned long Id, int Seconds)
{
	for (int i = 0; i < Seconds * 10; ++i)
	{
		if (kill(pid_t(Id), 0) && errno == ESRCH) return true;
		std::this_thread::sleep_for(std::chrono::milliseconds(100));
	}
	return false;
}

// An open file can be replaced here, and the sound program ends with the game.
void Close(const fs::path&, const char*, int) {}
bool Ask(const std::string&, const std::string&, bool Otherwise) { return Otherwise; }
void Tell(const std::string& Title, const std::string& Words) { std::fprintf(stderr, "%s: %s\n", Title.c_str(), Words.c_str()); }
std::string Missing() { return {}; }
bool HasNvidia() { return fs::exists("/proc/driver/nvidia"); }

#endif

uint64_t FreeSpace(const fs::path& Folder)
{
	std::error_code Bad;
	const auto Space = fs::space(Folder, Bad);
	return Bad ? 0 : Space.available;
}
}
