#include "VisionDialogs.h"

#include "Framework/Application/SlateApplication.h"

#if PLATFORM_WINDOWS
#include "Windows/AllowWindowsPlatformTypes.h"
#include <shobjidl.h>
#include "Windows/HideWindowsPlatformTypes.h"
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
	UE_LOG(LogTemp, Warning, TEXT("[Vision] Choosing a folder works only on Windows so far."));
#endif
	return Chosen;
}
