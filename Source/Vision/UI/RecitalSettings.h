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
	FString PdfStatus;
	bool bExporting = false, bLetter = false, bPdfNumbers = true;
	void ExportSheetPDF(class UNoteManagerSubsystem* NM, bool bAnnotated);
	int32 PendingDelete = -1;
	bool bRestore = false;
	/** The page last built, so that only a new one moves in. */
	int32 ShownPage = -1;
public:
	void Arrive() { ShownPage = -1; }
private:
	TSharedRef<SWidget> PresetBrowser(class UNoteManagerSubsystem* NM);
	void SavePreset(class UNoteManagerSubsystem* NM);
};
