#pragma once

#include "CoreMinimal.h"
#include "Components/Widget.h"
#include "RecitalSettings.generated.h"

class UMainMenuWidget;

UCLASS()
class URecitalSettings : public UWidget
{
	GENERATED_BODY()

public:
	TWeakObjectPtr<UMainMenuWidget> Menu;
	int32 Page = 0;
	void Refresh();
	virtual void ReleaseSlateResources(bool bReleaseChildren) override;

protected:
	virtual TSharedRef<SWidget> RebuildWidget() override;

private:
	TSharedPtr<class SBox> Frame;
	UPROPERTY(Transient) TArray<FSlateBrush> Previews;
	FString Draft;
	int32 PendingDelete = -1;
	bool bRestore = false;
	TSharedRef<SWidget> PresetBrowser(class UNoteManagerSubsystem* NM);
	void SavePreset(class UNoteManagerSubsystem* NM);
};
