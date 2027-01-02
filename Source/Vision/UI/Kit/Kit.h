#pragma once
#include "UI/Kit/Tokens.h"
#include "Widgets/SCompoundWidget.h"
#include "Widgets/SLeafWidget.h"
#include "Widgets/Layout/SScrollBox.h"
#include "Widgets/Input/SButton.h"
#include "Widgets/Input/SEditableTextBox.h"
#include "Widgets/Views/SListView.h"
#include "Widgets/Views/STileView.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/SToolTip.h"
#include "Widgets/SOverlay.h"
#include "Brushes/SlateRoundedBoxBrush.h"

namespace Lacquer
{
using FAction = TFunction<void()>;
using FChange = TFunction<void(float)>;

TSharedRef<STextBlock> Text(const FOptions& Options,const FString& Label,float Size=T::Body,bool bHeavy=false,bool bMusic=false,bool bSecondary=false);
TSharedRef<SWidget> Surface(const FOptions& Options,const TSharedRef<SWidget>& Content,bool bPanel=false);
TSharedRef<SScrollBox> Scroll(const FOptions& Options);
TSharedRef<IToolTip> Tip(const FOptions& Options,const FText& Caption);

/** A live widget, not a refreshed tree. PreviewState is only the gallery's swatch. */
class SKitButton : public SCompoundWidget
{
public:
	SLATE_BEGIN_ARGS(SKitButton) : _Options(MakeShared<FKitOptions>()), _Chosen(false), _State(EState::Rest), _Strong(false), _Immediate(false), _Quiet(false), _MusicLabel(false), _Align(HAlign_Center) {}
		SLATE_ARGUMENT(FOptions,Options)
		SLATE_ATTRIBUTE(FText,Label)
		SLATE_ARGUMENT(FText, AccessibleLabel)
		SLATE_ATTRIBUTE(bool,Chosen)
		SLATE_ARGUMENT(EState,State)
		SLATE_ARGUMENT(bool,Strong)
		SLATE_ARGUMENT(bool,Immediate)
        SLATE_ARGUMENT(bool,Quiet)
        SLATE_ARGUMENT(bool,MusicLabel)
        SLATE_ARGUMENT(EHorizontalAlignment,Align)
        SLATE_ARGUMENT(FText,Detail)
		SLATE_ARGUMENT(FAction,Action)
		SLATE_ATTRIBUTE(FString,IconGlyph)
        SLATE_ARGUMENT(FString,TrailingGlyph)
		SLATE_ARGUMENT(FText,Hint)
	SLATE_END_ARGS()
	void Construct(const FArguments& Args);
	virtual int32 OnPaint(const FPaintArgs&,const FGeometry&,const FSlateRect&,FSlateWindowElementList&,int32,const FWidgetStyle&,bool) const override;
	TSharedPtr<SButton> NativeButton() const { return Inner; }
private:
	void Hover(bool On);
	void Press(bool Down);
	void Animate();
	EActiveTimerReturnType Advance(double Now,float Delta);
	FLinearColor Fill() const;
	TSharedPtr<FKitOptions> Options;
	TSharedPtr<SButton> Inner;
	TAttribute<bool> Chosen;
	EState State=EState::Rest;
	FAction Action;
	bool bStrong=false,bQuiet=false,bDown=false,bOver=false,bTimer=false;
	float HoverShare=0,DownShare=0;
	double Pulse=-1.;
};

/** A string brushed by a bead. All callbacks are immediate, independent of movement. */
class SStringSlider : public SLeafWidget
{
public:
	SLATE_BEGIN_ARGS(SStringSlider) : _Options(MakeShared<FKitOptions>()), _Value(0.f), _Default(.5f), _Step(.01f), _Timeline(false), _Mix(false), _LoopFrom(-1.f), _LoopTo(-1.f) {}
		SLATE_ARGUMENT(FOptions,Options)
		SLATE_ATTRIBUTE(float,Value)
		SLATE_ARGUMENT(float,Default)
		SLATE_ARGUMENT(float,Step)
		SLATE_ARGUMENT(FChange,Changed)
        SLATE_ARGUMENT(FAction,Grabbed)
        SLATE_ARGUMENT(FAction,Released)
        SLATE_ARGUMENT(TFunction<void(float,float)>,LoopChanged)
        SLATE_ARGUMENT(TFunction<FString(float)>,HoverLabel)
		SLATE_ARGUMENT(FText,AccessibleLabel)
		SLATE_ARGUMENT(bool,Timeline)
        SLATE_ARGUMENT(bool,Mix)
		SLATE_ATTRIBUTE(float,LoopFrom)
		SLATE_ATTRIBUTE(float,LoopTo)
	SLATE_END_ARGS()
	void Construct(const FArguments& Args);
	virtual FVector2D ComputeDesiredSize(float) const override { return FVector2D(T::TileWidth,bTimeline?T::Timeline:T::Control); }
	virtual bool SupportsKeyboardFocus() const override { return true; }
	virtual int32 OnPaint(const FPaintArgs&,const FGeometry&,const FSlateRect&,FSlateWindowElementList&,int32,const FWidgetStyle&,bool) const override;
	virtual FReply OnMouseButtonDown(const FGeometry&,const FPointerEvent&) override;
	virtual FReply OnMouseButtonUp(const FGeometry&,const FPointerEvent&) override;
	virtual FReply OnMouseMove(const FGeometry&,const FPointerEvent&) override;
	virtual FReply OnMouseButtonDoubleClick(const FGeometry&,const FPointerEvent&) override;
	virtual FReply OnMouseWheel(const FGeometry&,const FPointerEvent&) override;
    virtual void OnMouseCaptureLost(const FCaptureLostEvent&) override;
	virtual FReply OnKeyDown(const FGeometry&,const FKeyEvent&) override;
private:
	void Set(float Value);
	void At(const FGeometry&,const FPointerEvent&);
	TSharedPtr<FKitOptions> Options;
	TAttribute<float> Current,LoopA,LoopB;
	FChange Changed;
    FAction Grabbed,Released;
    bool bDragging=false;
    TFunction<void(float,float)> LoopChanged;
    TFunction<FString(float)> HoverLabel;
    float PreviewA=-1,PreviewB=-1,LoopOrigin=-1,HoverValue=0;
    int8 LoopDrag=0;
	float Default=.5f,Step=.01f;
	bool bTimeline=false,bMix=false;
    float LastX=0; int32 LastDetent=-1;
};

TSharedRef<SKitButton> Button(const FOptions& Options,const FString& Label,FAction Action={},TAttribute<bool> Choice=false,
	bool bStrong=false,EState State=EState::Rest,const FString& Glyph=FString(),const FText& Hint=FText(),bool bImmediate=false,bool bQuiet=false);
TSharedRef<SWidget> Toggle(const FOptions& Options,const FString& Label,TAttribute<bool> On,FAction Action);
TSharedRef<SWidget> Segments(const FOptions& Options,const TArray<FString>& Labels,TAttribute<int32> Selected,TFunction<void(int32)> Choose);
TSharedRef<SEditableTextBox> Field(const FOptions&,const FText& Name,TAttribute<FText> Value,FOnTextChanged Change,const FText& Placeholder=FText());
TSharedRef<SWidget> Chip(const FOptions&,const FString& Label,FAction Remove);
TSharedRef<SWidget> Message(const FOptions&,const FString& Label,ESound Kind,FAction Close={});
TSharedRef<SWidget> Card(const FOptions&,const FString& Title,const FString& Detail,FAction Apply);
TSharedRef<SWidget> Popover(const FOptions&,const FString& Label,const TSharedRef<SWidget>& Body);
TSharedRef<SWidget> RoomPlan(const FOptions&,TAttribute<float> Side,TAttribute<float> Distance,TFunction<void(float,float)> Change);
TSharedRef<SWidget> MakeGallery(const FOptions& Options);
TSharedRef<SWidget> MakeBar(const FOptions& Options,float Width);

/** Interruption-safe reveal, one persistent child. Show/Hide changes only paint/visibility. */
class SKitReveal : public SCompoundWidget
{
public:
	SLATE_BEGIN_ARGS(SKitReveal) : _Options(MakeShared<FKitOptions>()), _Open(true), _Drawer(false) {}
		SLATE_ARGUMENT(FOptions,Options)
		SLATE_ARGUMENT(bool,Open)
		SLATE_ARGUMENT(bool,Drawer)
		SLATE_DEFAULT_SLOT(FArguments,Content)
	SLATE_END_ARGS()
	void Construct(const FArguments& Args);
	void SetOpen(bool On);
	float GetShare() const { return Share; }
private:
	EActiveTimerReturnType Advance(double,float);
	TSharedPtr<FKitOptions> Options;
	bool bOpen=true,bDrawer=false,bTimer=false;
	float Share=1.f;
};
}
