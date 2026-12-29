#pragma once

#include "Commandlets/Commandlet.h"
#include "PianoAssetsCommandlet.generated.h"

/** Builds the standalone rendering assets under /Game/PianoRender. */
UCLASS()
class UPianoAssetsCommandlet : public UCommandlet
{
	GENERATED_BODY()
public:
	UPianoAssetsCommandlet();
	virtual int32 Main(const FString& Params) override;
};
