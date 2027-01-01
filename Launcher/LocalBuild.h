#pragma once
#include "System.h"

/** Opt-in developer launch target. Only known Vision package layouts and the Windows Vision editor target are accepted.
 * The launcher reads this preference on every start, so rebuilding in the chosen folder is enough to update locally.
 * A broken or malformed choice is never silently replaced by the installed release. */
namespace LocalBuild
{
enum class EKind { Release, Package, Project, Invalid };
struct FTarget
{
	EKind Kind = EKind::Release;
	System::fs::path Folder, Engine, Program, WorkingDirectory;
	std::vector<std::string> Arguments;
	std::string Error;
	bool IsLocal() const { return Kind != EKind::Release; }
	bool IsValid() const { return Kind != EKind::Invalid && Error.empty(); }
};

System::fs::path PlayerFolder();
System::fs::path Preference();
FTarget Read();
FTarget Resolve(EKind Kind, const System::fs::path& Folder, const System::fs::path& Engine = {});
int Select(EKind Kind, const std::string& Folder, const std::string& Engine = {});
int Clear();
int Status(bool bRequireLocal = false);
/** Identify the calling launcher to the local game (which may be in a completely different directory). */
void MarkSession(bool bLocal);
}
