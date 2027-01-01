#pragma once

#include "CoreMinimal.h"
#include "Components/Widget.h"
#include "Parsing/ScoreSection.h"
#include "PdfReaderCard.generated.h"

class UMainMenuWidget;

/** Asks who should read a PDF, then shows how far the reading has come. */
UCLASS()
class UPdfReaderCard : public UWidget
{
	GENERATED_BODY()

public:
	TWeakObjectPtr<UMainMenuWidget> Menu;

	/** Let the player pick the reader for this file. The last choice is already selected. */
	void Ask(const FScoreSection& Section);
	void AskReset(const FScoreSection& Section, bool bReturnToReader = false);
	/** Clock could not read the file. Offer Audiveris. */
	void Fail(const FScoreSection& Section, const FString& Why);
	void Show(const FScoreSection& Section);
	void Update(const FString& Step, float Share);
	void Close();
	void Confirm();

	/** The card waits for an answer and covers the rest of the screen. */
	bool IsAsking() const { return State == EState::Ask || State == EState::Failed || State == EState::ConfirmReset; }

	virtual void ReleaseSlateResources(bool bReleaseChildren) override;

protected:
	virtual TSharedRef<SWidget> RebuildWidget() override;

private:
	enum class EState : uint8 { Closed, Ask, Working, Failed, ConfirmReset };
	void Enter(EState Next);
	void Refresh();
	TSharedRef<SWidget> Choice(int32 Reader, const FString& Name, const FString& About);

	EState State = EState::Closed;
	FScoreSection Pending;
	/** Whether the reader with this number can open the PDF now. */
	bool HasReader(int32 Reader) const;
	void ReadCacheState();
	void BackFromReset();
	void ResetReading();
	bool bReady = false, bHasCache = false, bResetPending = false, bReturnToReader = false;
	FString ResetError;
	int32 LastReader = 0;
	FString Step, Reason;
	float Share = 0.f;
	double Started = 0.;
	TSharedPtr<class SBox> Frame;
};
