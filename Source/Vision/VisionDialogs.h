#pragma once

#include "CoreMinimal.h"

/** The system's own windows for choosing files. */
namespace VisionDialogs
{
	/** The folder the player chose, or nothing. */
	FString Folder(const FString& Title);

#if !PLATFORM_WINDOWS
	/**
	 * A file to open, or a name to save under. The filter is written as Windows wants it: a label, a null, "*.a;*.b", a null.
	 * Windows keeps its own code where it is used. Here the system's own small programs show the window.
	 */
	FString File(const TCHAR* Filter, bool bSave = false, const FString& Name = FString(), const FString& StartIn = FString());
#endif
}
