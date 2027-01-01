#include "VisionDialogs.h"

#include "Framework/Application/SlateApplication.h"
#include "HAL/PlatformProcess.h"
#include "Misc/Paths.h"

#if PLATFORM_WINDOWS
#include "Windows/AllowWindowsPlatformTypes.h"
#include <shobjidl.h>
#include "Windows/HideWindowsPlatformTypes.h"
#endif

#if !PLATFORM_WINDOWS
namespace
{
/** Words that go between quotes on a command line. */
FString VisionPlain(FString Text)
{
	for (const TCHAR* Bad : {TEXT("\""), TEXT("\\"), TEXT("'"), TEXT("`"), TEXT("$"), TEXT("\n")}) Text.ReplaceInline(Bad, TEXT(""));
	return Text;
}

/** Kinds is "*.mid;*.xml", or nothing for a folder. */
FString VisionChoose(const FString& Kinds, bool bSave, const FString& Name, const FString& StartIn, const FString& Title)
{
	FString Program, Words;
#if PLATFORM_MAC
	Program = TEXT("/usr/bin/osascript");
	FString Types, Ask;
	TArray<FString> List;
	Kinds.ParseIntoArray(List, TEXT(";"));
	for (const FString& Kind : List)
		if (!Kind.EndsWith(TEXT("*"))) Types += (Types.IsEmpty() ? TEXT("") : TEXT(", ")) + FString::Printf(TEXT("\\\"%s\\\""), *VisionPlain(Kind.RightChop(2)));
	const FString From = StartIn.IsEmpty() ? FString() : FString::Printf(TEXT(" default location (POSIX file \\\"%s\\\")"), *VisionPlain(StartIn));
	if (Kinds.IsEmpty()) Ask = TEXT("choose folder");
	else if (bSave) Ask = FString::Printf(TEXT("choose file name default name \\\"%s\\\""), *VisionPlain(Name));
	else Ask = TEXT("choose file") + (Types.IsEmpty() ? FString() : TEXT(" of type {") + Types + TEXT("}"));
	Words = FString::Printf(TEXT("-e \"POSIX path of (%s with prompt \\\"%s\\\"%s)\""), *Ask, *VisionPlain(Title), *From);
#else
	for (const TCHAR* Path : {TEXT("/usr/bin/zenity"), TEXT("/usr/bin/kdialog")}) if (Program.IsEmpty() && FPaths::FileExists(Path)) Program = Path;
	if (Program.IsEmpty())
	{
		UE_LOG(LogTemp, Warning, TEXT("[Vision] Install zenity or kdialog to choose files."));
		return FString();
	}
	const FString Start = VisionPlain(StartIn.IsEmpty() ? FString(FPlatformProcess::UserDir()) : StartIn) / VisionPlain(Name);
	const FString Masks = VisionPlain(Kinds.Replace(TEXT(";"), TEXT(" ")));
	if (Program.EndsWith(TEXT("zenity")))
		Words = FString::Printf(TEXT("--file-selection --title=\"%s\" --filename=\"%s\" %s"), *VisionPlain(Title), *Start,
			Kinds.IsEmpty() ? TEXT("--directory") : bSave ? TEXT("--save --confirm-overwrite") : *FString::Printf(TEXT("--file-filter=\"%s\""), *Masks));
	else Words = FString::Printf(TEXT("--title \"%s\" %s \"%s\" \"%s\""), *VisionPlain(Title),
		Kinds.IsEmpty() ? TEXT("--getexistingdirectory") : bSave ? TEXT("--getsavefilename") : TEXT("--getopenfilename"), *Start, *Masks);
#endif
	int32 Code = -1;
	FString Said;
	if (!FPlatformProcess::ExecProcess(*Program, *Words, &Code, &Said, nullptr) || Code != 0) return FString();
	return Said.TrimStartAndEnd();
}
}
#endif

FString VisionDialogs::Folder(const FString& Title)
{
	FString Chosen;
#if PLATFORM_WINDOWS
	IFileOpenDialog* Dialog = nullptr;
	if (FAILED(CoCreateInstance(CLSID_FileOpenDialog, nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&Dialog)))) return Chosen;
	DWORD Options = 0;
	Dialog->GetOptions(&Options);
	Dialog->SetOptions(Options | FOS_PICKFOLDERS | FOS_FORCEFILESYSTEM | FOS_PATHMUSTEXIST | FOS_NOCHANGEDIR);
	Dialog->SetTitle(*Title);
	const HWND Owner = static_cast<HWND>(const_cast<void*>(FSlateApplication::Get().FindBestParentWindowHandleForDialogs(nullptr)));
	IShellItem* Item = nullptr;
	if (SUCCEEDED(Dialog->Show(Owner)) && SUCCEEDED(Dialog->GetResult(&Item)))
	{
		PWSTR Path = nullptr;
		if (SUCCEEDED(Item->GetDisplayName(SIGDN_FILESYSPATH, &Path))) { Chosen = Path; CoTaskMemFree(Path); }
		Item->Release();
	}
	Dialog->Release();
#else
	Chosen = VisionChoose(FString(), false, FString(), FString(), Title);
#endif
	return Chosen;
}

#if !PLATFORM_WINDOWS
FString VisionDialogs::File(const TCHAR* Filter, bool bSave, const FString& Name, const FString& StartIn)
{
	// Only the first line of the filter, which is the one for everything Vision can use.
	const FString Label(Filter);
	return VisionChoose(FString(Filter + Label.Len() + 1), bSave, Name, StartIn, Label);
}
#endif
