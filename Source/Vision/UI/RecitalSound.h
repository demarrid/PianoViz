#pragma once

#include "CoreMinimal.h"
#include "Components/Widget.h"
#include "RecitalSound.generated.h"

class UMainMenuWidget;
class UNoteManagerSubsystem;
class FPianoSounds;

/** How the piano, the room and the recording sound, for live playing, Straight and ML alike. Music goes on while it is open. */
UCLASS()
class URecitalSound : public UWidget
{
	GENERATED_BODY()

public:
	TWeakObjectPtr<UMainMenuWidget> Menu;
	void Refresh();
	/** The panel opens on the piece when that has a sound of its own. */
	void Arrive();
	/** Once a frame while it is open. */
	void Update();
	bool IsTyping() const;
	virtual void ReleaseSlateResources(bool bReleaseChildren) override;

protected:
	virtual TSharedRef<SWidget> RebuildWidget() override;

private:
	UNoteManagerSubsystem* Manager() const;
	FPianoSounds* Book() const;
	TSharedRef<SWidget> Sides();
	TSharedRef<SWidget> Places();
	TSharedRef<SWidget> Blend();
	TSharedRef<SWidget> Knob(int32 Param);
	TSharedRef<SWidget> Details();
	TSharedRef<SWidget> Cards();
	TSharedRef<SWidget> Card(const struct FPianoSound& Sound);
	TSharedRef<SWidget> Keep();
	void Pick(const FString& Id);

	TSharedPtr<class SBox> Frame;
	TSharedPtr<class SScrollBox> Scroll;
	TArray<TWeakPtr<class SEditableTextBox>> Fields;
	/** 1 while a card fills the second place of a blend. */
	int32 Place = 0;
	FString Doomed, Renaming, NewName, Said, SeenPiece, SeenRoom;
	bool bSeenRecording = false, bShown = false;
};
