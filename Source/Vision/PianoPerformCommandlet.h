#pragma once

#include "CoreMinimal.h"
#include "Commandlets/Commandlet.h"
#include "PianoPerformCommandlet.generated.h"

/**
 * Writes the performance of a score as text, one "seconds status data1 data2" per
 * line, for Instrument/Bin/PianoHost.exe --render.
 * -run=PianoPerform -Score=<file> -Out=<file> [-ML | -Straight | -Previous] [-Seed=1] [-Humanize=1] [-Expression=1]
 * ML also takes -Preset=romantic, -Second=lyrical -Mix=0.5, -Set=rubato:150,range:80 and -Recordings=<file name>:1 in a build with the experiments.
 * -Clock=<file> writes the beat and second of the tempo curve, and adds the written beat to every event.
 * -Previous is the performer that ML used before the present one.
 */
UCLASS()
class UPianoPerformCommandlet : public UCommandlet
{
	GENERATED_BODY()
public:
	virtual int32 Main(const FString& Params) override;
};
