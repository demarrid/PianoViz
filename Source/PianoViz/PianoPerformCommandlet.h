#pragma once

#include "CoreMinimal.h"
#include "Commandlets/Commandlet.h"
#include "PianoPerformCommandlet.generated.h"

/**
 * Writes the performance of a score as text, one "seconds status data1 data2" per
 * line, for Instrument/Bin/PianoHost.exe --render.
 * -run=PianoPerform -Score=<file> -Out=<file> [-ML | -Straight] [-Seed=1] [-Humanize=1] [-Expression=1]
 */
UCLASS()
class UPianoPerformCommandlet : public UCommandlet
{
	GENERATED_BODY()
public:
	virtual int32 Main(const FString& Params) override;
};
