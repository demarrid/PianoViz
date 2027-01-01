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
	/** 0 piano roll, 1 sheet music, 2 playback, 3 cinematic, 4 presets, 5 keyboard, 6 light, 7 hands and takes, 8 shortcuts. Opens on Playback. */
	int32 Page = 2;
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
	/** The preset whose name is being edited, and the name as typed. */
	int32 Renaming = -1;
	FString NewName;
	bool bRestore = false;
	/** The page last built, so that only a new one moves in. */
	int32 ShownPage = -1;
public:
	void Arrive() { ShownPage = -1; }
private:
	TSharedRef<SWidget> PresetBrowser(class UNoteManagerSubsystem* NM);
	void SavePreset(class UNoteManagerSubsystem* NM);
};
