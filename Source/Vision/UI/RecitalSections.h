#pragma once

#include "CoreMinimal.h"
#include "Components/Widget.h"
#include "Parsing/PdfPreview.h"
#include "Parsing/ScoreSection.h"
#include "RecitalSections.generated.h"

class UMainMenuWidget;
class UTexture2D;

/**
 * Marks off part of a score as a virtual sheet, and lists the sheets made so far.
 * A PDF is marked on pictures of its pages, a MIDI or MusicXML file by bar number.
 */
UCLASS()
class URecitalSections : public UWidget
{
	GENERATED_BODY()

public:
	TWeakObjectPtr<UMainMenuWidget> Menu;

	/** Mark sections of this file, starting from the given one. */
	void Edit(const FScoreSection& Section);
	/**
	 * Choose what to do with a PDF that was just picked. A book, or a file that already has
	 * sheets, opens here. Anything shorter is imported whole.
	 */
	void Offer(const FString& Path);
	void Refresh();
	void PickPage(int32 Page);
	void SaveAndOpen();
	virtual void ReleaseSlateResources(bool bReleaseChildren) override;

	static constexpr int32 BookPages = 12;

protected:
	virtual TSharedRef<SWidget> RebuildWidget() override;

private:
	void OpenPdf(bool bOffer);
	void ClosePdf();
	void EnlargeEnds();
	/** Bring the first marked page into view the next time the grid is built. */
	bool bReveal = false;
	bool Save();
	void Play(const FScoreSection& Section);
	FScoreSection Named() const;
	TSharedRef<SWidget> Library();
	TSharedRef<SWidget> PageGrid();
	TSharedRef<SWidget> PageEnd(bool bStart);
	TSharedRef<SWidget> BarRange();
	const FSlateBrush* Picture(int32 Page) const;

	TArray<FScoreSection> Sheets;
	FScoreSection Draft;
	/** The first page is picked and the last is not. */
	bool bPicking = false;
	int32 Pages = 0;
	/** The sheet that Save replaces, or none for a new one, and one waiting for a second click on Delete. */
	int32 Editing = INDEX_NONE, Doomed = INDEX_NONE;
	FString Problem;

	TSharedPtr<FPdfPreview, ESPMode::ThreadSafe> Preview;
	FString PreviewPath;
	UPROPERTY(Transient) TArray<TObjectPtr<UTexture2D>> Textures;
	TArray<TSharedPtr<FSlateBrush>> Small;
	TMap<int32, TSharedPtr<FSlateBrush>> Large;

	TSharedPtr<class SBox> Frame;
	TSharedPtr<class SScrollBox> Scroll;
};
