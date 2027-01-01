#pragma once

#include "CoreMinimal.h"
#include "Components/Widget.h"
#include "Performance/Interpreter.h"
#include "RecitalInterpretation.generated.h"

class UMainMenuWidget;
class UNoteManagerSubsystem;

/** Who plays in ML mode: styles, controls, recordings to learn from, and the pieces of the score. Music goes on while it is open. */
UCLASS()
class URecitalInterpretation : public UWidget
{
	GENERATED_BODY()

public:
	enum ETab { Style, Shape, Takes, Contents };
	static constexpr float Width = 620.f;

	TWeakObjectPtr<UMainMenuWidget> Menu;
	int32 Tab = Style;
	void Refresh();
	/** Once a frame while it is open. Follows the music from piece to piece. */
	void Update();
	bool IsTyping() const;
	virtual void ReleaseSlateResources(bool bReleaseChildren) override;

protected:
	virtual TSharedRef<SWidget> RebuildWidget() override;

private:
	UNoteManagerSubsystem* Manager() const;
	FInterpreter* Mind() const;

	TSharedRef<SWidget> Scopes();
	TSharedRef<SWidget> Styles();
	TSharedRef<SWidget> Controls();
	TSharedRef<SWidget> Recordings();
	TSharedRef<SWidget> Pieces();
	TSharedRef<SWidget> Foot();
	TSharedRef<SWidget> Progress();
	TSharedRef<SWidget> Knob(int32 Index);
	TSharedRef<SWidget> Card(const FString& Id, const FString& Name, const FString& Note, bool bMine);
	TSharedRef<SWidget> Take(const FStudiedRecording& Recording);
	TSharedRef<SWidget> Corrections(int32 Piece);
	void Pick(const FString& Id);
	void SetScope(FInterpreter::EScope Scope);
	static FString OpenFile(const TCHAR* Filter, bool bSave, const FString& Name = FString());

	TSharedPtr<class SBox> Frame;
	TSharedPtr<class SScrollBox> Scroll;
	TArray<TWeakPtr<class SEditableTextBox>> Fields;
	float Offsets[4] = {};
	int32 Shown = -1;
	/** 1 while a card fills the second place of a blend. */
	int32 Place = 0;
	bool bCorrect = false;
	FString Doomed, Renaming, NewName, NewTitle, Said;
	int32 SeenPiece = -1, SeenSection = -1;
	bool bSeenTool = false, bSeenML = false;
	FString SeenKey, SeenStep;
};
