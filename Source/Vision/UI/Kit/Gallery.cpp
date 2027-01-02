#include "UI/Kit/Kit.h"
#include "Framework/Application/SlateApplication.h"
#include "Rendering/DrawElements.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/Layout/SWrapBox.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/Text/STextBlock.h"
#include "Widgets/Views/STableRow.h"
#include "Widgets/Input/SNumericEntryBox.h"
#include "Widgets/Input/SMenuAnchor.h"

namespace Lacquer
{
namespace
{
const FSlateColorBrush GallerySolid(FLinearColor::White);
const FSlateRoundedBoxBrush Rounded(FLinearColor::White,T::CardRadius);
void PaintBox(FSlateWindowElementList& Out,int Layer,const FGeometry& G,FVector2f At,FVector2f Size,FLinearColor Color,const FSlateBrush& Brush=GallerySolid)
{
	FSlateDrawElement::MakeBox(Out,Layer,G.ToPaintGeometry(Size,FSlateLayoutTransform(At)),&Brush,ESlateDrawEffect::None,Color);
}
void PaintLine(FSlateWindowElementList& Out,int Layer,const FGeometry& G,TArray<FVector2f> Path,FLinearColor Color,float Thickness=T::Hair)
{
	FSlateDrawElement::MakeLines(Out,Layer,G.ToPaintGeometry(),Path,ESlateDrawEffect::None,Color,true,Thickness);
}

/** The room is a diagram, not an imported picture, with keyboard and pointer input. */
class SRoom : public SLeafWidget
{
public:
	SLATE_BEGIN_ARGS(SRoom) : _Options(MakeShared<FKitOptions>()),_Side(0.f),_Distance(.5f) {}
		SLATE_ARGUMENT(FOptions,Options)
		SLATE_ATTRIBUTE(float,Side)
		SLATE_ATTRIBUTE(float,Distance)
		SLATE_ARGUMENT(TFunction<void(float,float)>,Change)
	SLATE_END_ARGS()
	void Construct(const FArguments& A)
	{
		O=A._Options;Side=A._Side;Distance=A._Distance;Change=A._Change;
#if WITH_ACCESSIBILITY
		SetAccessibleBehavior(EAccessibleBehavior::Custom,FText::FromString(TEXT("Room plan, listener position")));
#endif
	}
	virtual FVector2D ComputeDesiredSize(float) const override {return FVector2D(T::Drawer*.75f,T::Drawer*.45f);}
	virtual bool SupportsKeyboardFocus() const override{return true;}
	virtual int32 OnPaint(const FPaintArgs&,const FGeometry& G,const FSlateRect&,FSlateWindowElementList& Out,int32 Layer,const FWidgetStyle&,bool) const override
	{
		const auto& P=O->Theme;const FVector2f S=G.GetLocalSize();
		PaintBox(Out,Layer,G,{0,0},S,P.Well,Rounded);
		for(int I=1;I<8;++I)PaintLine(Out,Layer+1,G,{{S.X*I/8,0},{S.X*I/8,S.Y}},P.Hairline);
		const float X=S.X*.5f,Y=S.Y*.25f,W=S.X*.27f,H=S.Y*.21f;
		PaintBox(Out,Layer+2,G,{X-W*.5f,Y}, {W,H},P.Raised,Rounded);
		PaintLine(Out,Layer+3,G,{{X-W*.5f,Y+H},{X-W*.5f,Y+T::S8},{X-W*.32f,Y},{X+W*.18f,Y},{X+W*.5f,Y+H*.8f},{X+W*.5f,Y+H},{X-W*.5f,Y+H}},P.Edge,T::Focus);
		for(int I=0;I<12;++I)PaintBox(Out,Layer+4,G,{X-W*.46f+W*.92f*I/12,Y+H*.8f},{W*.92f/13,T::S8},P.Ivory);
		const FVector2f Listener(FMath::Lerp(T::S16,S.X-T::S16,(Side.Get()+1)*.5f),FMath::Lerp(S.Y*.58f,S.Y-T::S16,Distance.Get()));
		PaintLine(Out,Layer+4,G,{{X,Y+H},{Listener.X,Listener.Y}},P.Copper);
		PaintBox(Out,Layer+5,G,Listener-FVector2f(T::StringBead),FVector2f(2*T::StringBead),P.Copper,Rounded);
		if(HasKeyboardFocus())PaintLine(Out,Layer+6,G,{{T::FocusGap,T::FocusGap},{S.X-T::FocusGap,T::FocusGap},{S.X-T::FocusGap,S.Y-T::FocusGap},{T::FocusGap,S.Y-T::FocusGap},{T::FocusGap,T::FocusGap}},P.Copper,T::Focus);
		return Layer+6;
	}
	virtual FReply OnMouseButtonDown(const FGeometry& G,const FPointerEvent& E) override
	{if(E.GetEffectingButton()!=EKeys::LeftMouseButton)return FReply::Unhandled();At(G,E);return FReply::Handled().SetUserFocus(SharedThis(this)).CaptureMouse(SharedThis(this));}
	virtual FReply OnMouseButtonUp(const FGeometry& G,const FPointerEvent& E) override
	{if(!HasMouseCapture())return FReply::Unhandled();At(G,E);return FReply::Handled().ReleaseMouseCapture();}
	virtual FReply OnMouseMove(const FGeometry& G,const FPointerEvent& E) override
	{if(!HasMouseCapture())return FReply::Unhandled();At(G,E);return FReply::Handled();}
	virtual FReply OnKeyDown(const FGeometry&,const FKeyEvent& E) override
	{
		float X=Side.Get(),Y=Distance.Get();const float Step=E.IsShiftDown()?.005f:.05f;
		if(E.GetKey()==EKeys::Left)X-=Step;else if(E.GetKey()==EKeys::Right)X+=Step;else if(E.GetKey()==EKeys::Up)Y-=Step;else if(E.GetKey()==EKeys::Down)Y+=Step;else return FReply::Unhandled();
		Set(X,Y);return FReply::Handled();
	}
private:
	void Set(float X,float Y){if(Change)Change(FMath::Clamp(X,-1.f,1.f),FMath::Clamp(Y,0.f,1.f));Invalidate(EInvalidateWidgetReason::Paint);}
	void At(const FGeometry& G,const FPointerEvent& E){const auto P=G.AbsoluteToLocal(E.GetScreenSpacePosition());const auto S=G.GetLocalSize();Set(float(P.X-T::S16)/FMath::Max(1.f,float(S.X)-2*T::S16)*2-1,float(P.Y-S.Y*.58f)/FMath::Max(1.f,float(S.Y*.42f)-T::S16));}
	TSharedPtr<FKitOptions> O;
	TAttribute<float> Side,Distance;
	TFunction<void(float,float)> Change;
};

// A synthetic drawing in this gallery only. Stages 3/4 will supply actual note/tempo/room data.
class SPreviewDrawing : public SLeafWidget
{
public:
    SLATE_BEGIN_ARGS(SPreviewDrawing) : _Options(MakeShared<FKitOptions>()),_Seed(1){}
        SLATE_ARGUMENT(FOptions,Options)
        SLATE_ARGUMENT(uint32,Seed)
    SLATE_END_ARGS()
    void Construct(const FArguments& A){O=A._Options;Seed=A._Seed;}
    virtual FVector2D ComputeDesiredSize(float)const override{return FVector2D(T::S32*2,T::S32);}
    virtual int32 OnPaint(const FPaintArgs&,const FGeometry& G,const FSlateRect&,FSlateWindowElementList& Out,int32 Layer,const FWidgetStyle&,bool)const override
    {
        const FVector2f S=G.GetLocalSize();const auto& P=O->Theme;
        PaintBox(Out,Layer,G,{0,0},S,P.Well,Rounded);
        for(int I=1;I<=3;++I)PaintLine(Out,Layer+1,G,{{S.X*.25f*I,T::S4},{S.X*.25f*I,S.Y-T::S4}},P.Hairline);
        uint32 Bits=Seed;
        for(int I=0;I<9;++I){Bits=Bits*1664525u+1013904223u;const float X=T::S4+(S.X-3*T::S4)*I/9.f,Y=T::S4+(S.Y-3*T::S4)*float((Bits>>16)%7)/7;PaintBox(Out,Layer+2,G,{X,Y},{FMath::Max(T::Hair,S.X*.13f),T::S4},I%3?P.Copper:P.Ash,GallerySolid);}
        return Layer+2;
    }
private:TSharedPtr<FKitOptions> O;uint32 Seed=1;
};
struct FGalleryValues
{
	bool bToggle=true,bPanel=true;
	int32 Segment=1;
	float Level=.62f,Side=.24f,Distance=.44f,Timeline=.43f;
	FText Search=FText::FromString(TEXT("Nocturne"));
};
class SGallery : public SCompoundWidget
{
public:
	SLATE_BEGIN_ARGS(SGallery) : _Options(MakeShared<FKitOptions>()){}
		SLATE_ARGUMENT(FOptions,Options)
	SLATE_END_ARGS()
	void Construct(const FArguments& A)
	{
		O=MakeShared<FKitOptions>(*A._Options); O->bSettingsControls=true; V=MakeShared<FGalleryValues>();
		for(const TCHAR* Item:{TEXT("Evening study"),TEXT("Concert grand"),TEXT("Romantic"),TEXT("Practice take"),TEXT("Quiet room"),TEXT("Ivory and copper"),TEXT("New score")})
			Items.Add(MakeShared<FString>(Item));
		auto ScrollView=Scroll(O.ToSharedRef());
		auto Stack=SNew(SVerticalBox);
		const auto Sub=[this](const FString& S){return Text(O.ToSharedRef(),S,T::Section,true);};
		auto Header=SNew(SHorizontalBox)
			+SHorizontalBox::Slot().FillWidth(1)
			[SNew(SVerticalBox)+SVerticalBox::Slot().AutoHeight()[Text(O.ToSharedRef(),TEXT("Lacquer"),T::Heading,false,false)]
				+SVerticalBox::Slot().AutoHeight()[Text(O.ToSharedRef(),TEXT("Vision · interface kit / Stage 1"),T::Body,false,false,true)]]
			+SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center)
			[Button(O.ToSharedRef(),TEXT("High contrast"),[this]{O->Theme.Contrast(!O->Theme.bHighContrast);Invalidate(EInvalidateWidgetReason::Paint);},
				TAttribute<bool>::CreateLambda([this]{return O->Theme.bHighContrast;}))]
			+SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center).Padding(T::S8,0,0,0)
			[Popover(O.ToSharedRef(),TEXT("Motion"),Segments(O.ToSharedRef(),{TEXT("Full"),TEXT("Reduced"),TEXT("Off")},
				TAttribute<int32>::CreateLambda([this]{return int32(O->Motion);}),[this](int32 X){O->Motion=EMotion(X);}))];
		Stack->AddSlot().AutoHeight().Padding(0,0,0,T::S8)[Header];
        Stack->AddSlot().AutoHeight().Padding(0,0,0,T::S16)[SNew(SHorizontalBox)+SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center).Padding(0,0,T::S8,0)[Text(O.ToSharedRef(),TEXT("Interface Feedback"),T::Body,true)]+SHorizontalBox::Slot().AutoWidth()[Segments(O.ToSharedRef(),{TEXT("Off"),TEXT("Quiet"),TEXT("Full")},TAttribute<int32>::CreateLambda([this]{return int32(O->Feedback);}),[this](int32 X){O->Feedback=EFeedback(X);})]];

		auto States=SNew(SWrapBox).UseAllottedSize(true).InnerSlotPadding(FVector2D(T::S8,T::S8));
		const TArray<TPair<FString,EState>> Specs={{TEXT("Rest"),EState::Rest},{TEXT("Hover"),EState::Hover},{TEXT("Pressed"),EState::Press},{TEXT("Focus"),EState::Focus},{TEXT("Chosen"),EState::Chosen},{TEXT("Unavailable"),EState::Disabled},{TEXT("Busy"),EState::Busy}};
		for(const auto& S:Specs)
			States->AddSlot()[Button(O.ToSharedRef(),S.Key,{},false,false,S.Value)];
		States->AddSlot()[Button(O.ToSharedRef(),TEXT("Play"),[]{},false,true,EState::Rest,TEXT("\uE768"),FText::FromString(TEXT("Play · Space")),true)];
		Stack->AddSlot().AutoHeight().Padding(0,0,0,T::S16)
		[Surface(O.ToSharedRef(),SNew(SVerticalBox)+SVerticalBox::Slot().AutoHeight().Padding(0,0,0,T::S8)[Sub(TEXT("Controls / State Swatches"))]+SVerticalBox::Slot().AutoHeight()[States])];

		auto Controls=SNew(SVerticalBox);
		Controls->AddSlot().AutoHeight().Padding(0,0,0,T::S8)[Sub(TEXT("Touch and Selection"))];
		Controls->AddSlot().AutoHeight().Padding(0,0,0,T::S8)[Toggle(O.ToSharedRef(),TEXT("Wait for me"),TAttribute<bool>::CreateLambda([S=V]{return S->bToggle;}),[S=V]{S->bToggle=!S->bToggle;})];
		Controls->AddSlot().AutoHeight().Padding(0,0,0,T::S8)[Segments(O.ToSharedRef(),{TEXT("As written"),TEXT("Expressive"),TEXT("Practice")},TAttribute<int32>::CreateLambda([S=V]{return S->Segment;}),[S=V](int32 I){S->Segment=I;})];
		Controls->AddSlot().AutoHeight()[Text(O.ToSharedRef(),TEXT("Expression"),T::Name,true)];
		Controls->AddSlot().AutoHeight().Padding(0,0,0,T::S8)
		[SNew(SHorizontalBox)+SHorizontalBox::Slot().FillWidth(1)[SNew(SStringSlider).Options(O.ToSharedRef()).AccessibleLabel(FText::FromString(TEXT("Expression"))).Value_Lambda([S=V]{return S->Level;}).Default(.5f).Changed([S=V](float X){S->Level=X;})]
			+SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center)
			[SNew(SBox).WidthOverride(T::S32*2)[SNew(SNumericEntryBox<float>).Font(Font()).AllowSpin(false).MinValue(0).MaxValue(100).Value_Lambda([S=V]()->TOptional<float>{return S->Level*100;}).OnValueCommitted_Lambda([S=V](float X,ETextCommit::Type){S->Level=FMath::Clamp(X/100.f,0.f,1.f);})]]];
		Controls->AddSlot().AutoHeight().Padding(0,T::S4,0,T::S8)[Field(O.ToSharedRef(),FText::FromString(TEXT("Search all music")),TAttribute<FText>::CreateLambda([S=V]{return S->Search;}),FOnTextChanged::CreateLambda([S=V](const FText& X){S->Search=X;}),FText::FromString(TEXT("Search music")))];
		Controls->AddSlot().AutoHeight()[SNew(SHorizontalBox)+SHorizontalBox::Slot().AutoWidth()[Chip(O.ToSharedRef(),TEXT("PDF"),[]{})]+SHorizontalBox::Slot().AutoWidth().Padding(T::S8,0,0,0)[Chip(O.ToSharedRef(),TEXT("Favourite"),[]{})]+SHorizontalBox::Slot().AutoWidth().Padding(T::S8,0,0,0)[Button(O.ToSharedRef(),TEXT(""),[]{},false,false,EState::Rest,TEXT("\uE734"),FText::FromString(TEXT("Favourite")))]];
		auto Cards=SNew(SVerticalBox);
		Cards->AddSlot().AutoHeight().Padding(0,0,0,T::S8)[Sub(TEXT("Room and Cards"))];
		Cards->AddSlot().AutoHeight().Padding(0,0,0,T::S8)[RoomPlan(O.ToSharedRef(),TAttribute<float>::CreateLambda([S=V]{return S->Side;}),TAttribute<float>::CreateLambda([S=V]{return S->Distance;}),[S=V](float X,float Y){S->Side=X;S->Distance=Y;})];
		Cards->AddSlot().AutoHeight()[Card(O.ToSharedRef(),TEXT("Evening studio"),TEXT("Piano · intimate room"),[]{})];
		Stack->AddSlot().AutoHeight().Padding(0,0,0,T::S16)
			[SNew(SHorizontalBox)+SHorizontalBox::Slot().FillWidth(1).Padding(0,0,T::S8,0)[Surface(O.ToSharedRef(),Controls)]+SHorizontalBox::Slot().FillWidth(1).Padding(T::S8,0,0,0)[Surface(O.ToSharedRef(),Cards)]];

		auto List=SNew(SVerticalBox);
		List->AddSlot().AutoHeight().Padding(0,0,0,T::S8)[Sub(TEXT("Library Rows"))];
		List->AddSlot().AutoHeight()[SNew(SBox).HeightOverride(T::RowHeight*3)[SNew(SListView<TSharedPtr<FString>>).ListItemsSource(&Items).EnableAnimatedScrolling(true).SelectionMode(ESelectionMode::Single).OnGenerateRow(this,&SGallery::Row)]];
		auto Tiles=SNew(SVerticalBox);
		Tiles->AddSlot().AutoHeight().Padding(0,0,0,T::S8)[Sub(TEXT("Library Tiles"))];
		Tiles->AddSlot().AutoHeight()[SNew(SBox).HeightOverride(T::RowHeight*3)[SNew(STileView<TSharedPtr<FString>>).ListItemsSource(&Items).ItemWidth(T::TileWidth).ItemHeight(T::RowHeight*2).EnableAnimatedScrolling(true).OnGenerateTile(this,&SGallery::Tile)]];
		Stack->AddSlot().AutoHeight().Padding(0,0,0,T::S16)
			[SNew(SHorizontalBox)+SHorizontalBox::Slot().FillWidth(1).Padding(0,0,T::S8,0)[Surface(O.ToSharedRef(),List)]+SHorizontalBox::Slot().FillWidth(1).Padding(T::S8,0,0,0)[Surface(O.ToSharedRef(),Tiles)]];
		auto Notify=SNew(SVerticalBox);
		Notify->AddSlot().AutoHeight().Padding(0,0,0,T::S8)[Sub(TEXT("Messages and Popovers"))];
		Notify->AddSlot().AutoHeight().Padding(0,0,0,T::S8)[Message(O.ToSharedRef(),TEXT("Saved Evening study"),ESound::Done)];
		Notify->AddSlot().AutoHeight().Padding(0,0,0,T::S8)[Message(O.ToSharedRef(),TEXT("Reader needs attention"),ESound::Press)];
		Notify->AddSlot().AutoHeight().Padding(0,0,0,T::S8)[Message(O.ToSharedRef(),TEXT("Could not open this file"),ESound::Error)];
		Notify->AddSlot().AutoHeight()[Popover(O.ToSharedRef(),TEXT("Speed"),Text(O.ToSharedRef(),TEXT("90%  ·  Restore 100%")))];
		auto Drawer=SNew(SVerticalBox);
		Drawer->AddSlot().AutoHeight()[Sub(TEXT("Drawer / Reveal"))];
		Drawer->AddSlot().AutoHeight().Padding(0,T::S8,0,T::S8)[Button(O.ToSharedRef(),TEXT("Open / close"),[this]{V->bPanel=!V->bPanel;if(Reveal)Reveal->SetOpen(V->bPanel);})];
		Drawer->AddSlot().AutoHeight()[SAssignNew(Reveal,SKitReveal).Options(O.ToSharedRef()).Drawer(true)
			[Surface(O.ToSharedRef(),SNew(SVerticalBox)+SVerticalBox::Slot().AutoHeight()[Sub(TEXT("Style"))]+SVerticalBox::Slot().AutoHeight().Padding(0,T::S8,0,T::S8)[Text(O.ToSharedRef(),TEXT("Romantic"),T::Name,false,true)]+SVerticalBox::Slot().AutoHeight()[Button(O.ToSharedRef(),TEXT("All controls"),[]{})],true)]];
		Stack->AddSlot().AutoHeight()[SNew(SHorizontalBox)+SHorizontalBox::Slot().FillWidth(1).Padding(0,0,T::S8,0)[Surface(O.ToSharedRef(),Notify)]+SHorizontalBox::Slot().FillWidth(1).Padding(T::S8,0,0,0)[Surface(O.ToSharedRef(),Drawer)]];
		Stack->AddSlot().AutoHeight().Padding(0,T::S16,0,T::S8)[Text(O.ToSharedRef(),TEXT("The Timeline String"),T::Name,true)];
		Stack->AddSlot().AutoHeight()[SNew(SStringSlider).Options(O.ToSharedRef()).Timeline(true).AccessibleLabel(FText::FromString(TEXT("Timeline"))).Value_Lambda([S=V]{return S->Timeline;}).LoopFrom(.3f).LoopTo(.58f).Changed([S=V](float X){S->Timeline=X;})];
		ScrollView->AddSlot()[Stack];
        if(FParse::Param(FCommandLine::Get(),TEXT("ProbeKitBottom")))ScrollView->ScrollToEnd();
		ChildSlot[Surface(O.ToSharedRef(),ScrollView,true)];
	}
private:
	TSharedRef<ITableRow> Row(TSharedPtr<FString> Item,const TSharedRef<STableViewBase>& Owner)
	{
		return SNew(STableRow<TSharedPtr<FString>>,Owner).Padding(FMargin(0,T::S4))[SNew(SHorizontalBox)+SHorizontalBox::Slot().AutoWidth().Padding(T::S4)[SNew(SBox).WidthOverride(T::S32*2)[SNew(SPreviewDrawing).Options(O.ToSharedRef()).Seed(GetTypeHash(*Item))]]+SHorizontalBox::Slot().FillWidth(1).VAlign(VAlign_Center)[SNew(SKitButton).Options(O.ToSharedRef()).Label(FText::FromString(*Item)).AccessibleLabel(FText::FromString(*Item)).Quiet(true).MusicLabel(true).Align(HAlign_Left).Action([]{})]];
	}
	TSharedRef<ITableRow> Tile(TSharedPtr<FString> Item,const TSharedRef<STableViewBase>& Owner)
	{
		return SNew(STableRow<TSharedPtr<FString>>,Owner).Padding(T::S4)[Surface(O.ToSharedRef(),SNew(SVerticalBox)+SVerticalBox::Slot().FillHeight(1)[SNew(SPreviewDrawing).Options(O.ToSharedRef()).Seed(GetTypeHash(*Item))]+SVerticalBox::Slot().AutoHeight().Padding(0,T::S4,0,0)[Text(O.ToSharedRef(),*Item,T::Name,false,true)])];
	}
	TSharedPtr<FKitOptions> O;TSharedPtr<FGalleryValues> V;TArray<TSharedPtr<FString>> Items;TSharedPtr<SKitReveal> Reveal;
};
}
TSharedRef<SWidget> RoomPlan(const FOptions& O,TAttribute<float> Side,TAttribute<float> Distance,TFunction<void(float,float)> Change)
{
	return SNew(SRoom).Options(O).Side(Side).Distance(Distance).Change(MoveTemp(Change));
}
TSharedRef<SWidget> MakeGallery(const FOptions& O) {return SNew(SGallery).Options(O);}
namespace
{
// A compact command menu: one top-level label (or glyph), never a row of
// outlined action buttons. Preview actions dismiss the menu; Stage 2 wires them.
TSharedRef<SWidget> WorkMenu(const FOptions& O,const FString& Label,const FString& AccessibleName,
	const TArray<FString>& Entries,const FString& Glyph=FString())
{
	auto Anchor=SNew(SMenuAnchor).Placement(MenuPlacement_BelowAnchor)
		.Method(EPopupMethod::UseCurrentWindow).FitInWindow(true).ShowMenuBackground(false);
	const TWeakPtr<SMenuAnchor> Weak=Anchor;
	auto Rows=SNew(SVerticalBox);
	Rows->AddSlot().AutoHeight().Padding(T::S8,T::S4,T::S8,T::S8)
		[Text(O,AccessibleName,T::Name,false,true,true)];
	for(const FString& Entry:Entries)
	{
        FString Title=Entry,Detail;Entry.Split(TEXT("      "),&Title,&Detail);
        Rows->AddSlot().AutoHeight()
        [SNew(SKitButton).Options(O).Label(FText::FromString(Title)).AccessibleLabel(FText::FromString(Entry)).Detail(FText::FromString(Detail)).Align(HAlign_Left)
            .Quiet(true).Action([Weak]{if(auto A=Weak.Pin())A->SetIsOpen(false);})];
	}
	const auto MenuBody=Surface(O,SNew(SBox).WidthOverride(T::MenuWidth)[Rows],true);
	Anchor->SetMenuContent(MenuBody);
	Anchor->SetContent(SNew(SKitButton).Options(O)
		.Label(FText::FromString(Label)).AccessibleLabel(FText::FromString(AccessibleName))
		.IconGlyph(Glyph).TrailingGlyph(Label.IsEmpty()?FString():FString(TEXT("\uE70D")))
		.Quiet(true).Chosen_Lambda([Weak]{auto A=Weak.Pin();return A&&A->IsOpen();})
		.Hint(FText::FromString(AccessibleName))
		.Action([Weak]{if(auto A=Weak.Pin())A->SetIsOpen(!A->IsOpen(),true);}));
#if !UE_BUILD_SHIPPING
	FString Probe;
	if(FParse::Value(FCommandLine::Get(),TEXT("ProbeKitMenu="),Probe)&&Probe==AccessibleName)
	{
		Anchor->RegisterActiveTimer(.25f,FWidgetActiveTimerDelegate::CreateLambda([Weak](double,float)
		{
			if(auto A=Weak.Pin()) A->SetIsOpen(true,false);
			return EActiveTimerReturnType::Stop;
		}));
	}
#endif
	return Anchor;
}
TSharedRef<SWidget> BarSeparator(const FOptions& O)
{
	return SNew(SBox).WidthOverride(T::Hair).HeightOverride(T::S24)
		[SNew(SBorder).BorderImage(&GallerySolid).BorderBackgroundColor(O->Theme.Hairline)];
}
}
TSharedRef<SWidget> MakeBar(const FOptions& O,float Width)
{
	const auto Position=MakeShared<float>(.36f);
	const bool bCompact=Width<T::Compact;
	auto Left=SNew(SHorizontalBox);
	Left->AddSlot().AutoWidth().VAlign(VAlign_Center)
		[WorkMenu(O,TEXT(""),TEXT("Library"),{TEXT("Open score…"),TEXT("Browse library"),TEXT("Recent scores"),TEXT("Search music  Ctrl+K")},TEXT("\uE8F1"))];
	Left->AddSlot().AutoWidth().VAlign(VAlign_Center).Padding(T::S8,0,T::S12,0)[BarSeparator(O)];
	Left->AddSlot().FillWidth(1).VAlign(VAlign_Center)
		[SNew(SVerticalBox)+SVerticalBox::Slot().AutoHeight()[Text(O,TEXT("Evening study"),T::Section,false,true)]
			+SVerticalBox::Slot().AutoHeight()[Text(O,TEXT("Andante     4/4"),T::Body,false,true,true)]];
	auto Play=SNew(SHorizontalBox);
	Play->AddSlot().AutoWidth().VAlign(VAlign_Center)
		[Button(O,TEXT(""),[]{},false,true,EState::Rest,TEXT("\uE768"),FText::FromString(TEXT("Play or pause · Space")),true,true)];
	Play->AddSlot().AutoWidth().VAlign(VAlign_Center)
		[Button(O,TEXT(""),[]{},false,false,EState::Rest,TEXT("\uE7C8"),FText::FromString(TEXT("Record a take")),true,true)];
	Play->AddSlot().AutoWidth().VAlign(VAlign_Center).Padding(T::S8,0,T::S8,0)[BarSeparator(O)];
	Play->AddSlot().AutoWidth().VAlign(VAlign_Center)
		[WorkMenu(O,TEXT("72 bpm"),TEXT("Tempo"),{TEXT("Written tempo 80 bpm"),TEXT("Playback speed 90%"),TEXT("Slower"),TEXT("Faster"),TEXT("Reset to written tempo")})];
	auto Menus=SNew(SHorizontalBox);
	const auto Add=[&](const TSharedRef<SWidget>& Content){Menus->AddSlot().AutoWidth().VAlign(VAlign_Center).Padding(T::S4,0,0,0)[Content];};
	if(!bCompact)
	{
		Add(WorkMenu(O,TEXT("Practice"),TEXT("Practice"),{TEXT("Loop passage"),TEXT("Wait for me"),TEXT("Hands and split"),TEXT("Count-in"),TEXT("Metronome")}));
		Add(WorkMenu(O,TEXT("Performance"),TEXT("Performance"),{TEXT("Style      Romantic"),TEXT("Sound      Recital hall"),TEXT("Mode      Expressive"),TEXT("Interpretation controls"),TEXT("Compare A / B")}));
		Add(WorkMenu(O,TEXT("View"),TEXT("View"),{TEXT("Sheet music"),TEXT("Falling notes and appearance"),TEXT("Cinematic rooms"),TEXT("Appearance controls")}));
	}
	Add(WorkMenu(O,TEXT(""),TEXT("More commands"),bCompact?TArray<FString>{TEXT("Practice"),TEXT("Performance"),TEXT("View"),TEXT("Settings"),TEXT("Shortcuts"),TEXT("Quit Vision")}:TArray<FString>{TEXT("Search commands  Ctrl+K"),TEXT("Settings"),TEXT("Shortcuts"),TEXT("Undo"),TEXT("Quit Vision")},TEXT("\uE713")));
	auto PositionRow=SNew(SHorizontalBox);
	PositionRow->AddSlot().AutoWidth().VAlign(VAlign_Center).Padding(0,0,T::S8,0)
		[SNew(STextBlock).Text_Lambda([Position]{return FText::FromString(FString::Printf(TEXT("Bar %d / 36"),FMath::Clamp(1+FMath::FloorToInt(*Position*35),1,36)));})
			.Font(Font(T::Body)).ColorAndOpacity(O->Theme.Ash)];
	PositionRow->AddSlot().FillWidth(1).VAlign(VAlign_Center)
		[SNew(SStringSlider).Options(O).Timeline(true).LoopFrom(.25f).LoopTo(.56f)
			.AccessibleLabel(FText::FromString(TEXT("Score bar position"))).Value_Lambda([Position]{return *Position;}).Changed([Position](float X){*Position=X;})];
	return SNew(SBorder).BorderImage(&GallerySolid).BorderBackgroundColor(O->Theme.Base).Padding(FMargin(T::S16,T::S4))
		[SNew(SVerticalBox)
			+SVerticalBox::Slot().AutoHeight()[SNew(SBox).HeightOverride(T::QuietBar)
				[SNew(SHorizontalBox)+SHorizontalBox::Slot().FillWidth(1).VAlign(VAlign_Center)[Left]
					+SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center)[Play]
					+SHorizontalBox::Slot().FillWidth(1).HAlign(HAlign_Right).VAlign(VAlign_Center)[Menus]]]
			+SVerticalBox::Slot().AutoHeight()[PositionRow]];
}
}
