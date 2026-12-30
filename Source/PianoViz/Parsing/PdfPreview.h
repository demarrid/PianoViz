#pragma once

#include "CoreMinimal.h"
#include "Containers/Queue.h"
#include "ImageCore.h"

/**
 * Draws the pages of a PDF on its own thread with the renderer built into Windows.
 * Every page is drawn small, in order. Pages asked for with Enlarge go first.
 */
class FPdfPreview : public TSharedFromThis<FPdfPreview, ESPMode::ThreadSafe>
{
public:
	/** Both are called on the game thread. A count of 0 means that the file could not be opened. */
	using FOnCount = TFunction<void(int32 Pages)>;
	using FOnPage = TFunction<void(int32 Page, bool bLarge, const FImage& Image)>;

	static constexpr int32 SmallWidth = 280, LargeWidth = 480;

	static TSharedRef<FPdfPreview, ESPMode::ThreadSafe> Open(const FString& Path, FOnCount OnCount, FOnPage OnPage);
	/** Draw a page large, counted from 1. */
	void Enlarge(int32 Page) { Large.Enqueue(Page); }
	/** Call from the game thread. No callback follows. */
	void Close() { bClosed = true; }
	/** Draw the small pages too. Until then only the count is read. */
	void DrawAll() { bDraw = true; }

private:
	void Run(const FString& Path);
	void Send(TFunction<void(FPdfPreview&)> Work);

	FOnCount OnCount;
	FOnPage OnPage;
	TQueue<int32> Large;
	std::atomic<bool> bClosed = false, bDraw = false;
};
