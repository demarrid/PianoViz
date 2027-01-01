#pragma once

#include "CoreMinimal.h"

struct FPerformanceMatch
{
	/** (time in the original take, time in the local recording), both in seconds. */
	TArray<FVector2D> Points;
	FString Error;
	/** What to say when the recording matcher is not installed. */
	static const TCHAR* const NeedsMatcher;

	static FPerformanceMatch Analyse(const FString& Media, const FString& Attacks);
	double At(double Original) const;
};
