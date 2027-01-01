#pragma once

#include "CoreMinimal.h"

/** The system's own windows for choosing files. */
namespace VisionDialogs
{
	/** The folder the player chose, or nothing. */
	FString Folder(const FString& Title);
}
