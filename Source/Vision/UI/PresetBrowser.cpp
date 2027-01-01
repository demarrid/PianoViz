#include "UI/RecitalSettings.h"
#include "UI/RecitalTooltips.h"
#include "Subsystems/NoteManagerSubsystem.h"
#include "UI/MainMenuWidget.h"
#include "UI/RecitalWidgets.h"
#include "UI/VisionActions.h"
#include "Widgets/Input/SEditableTextBox.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/SNullWidget.h"
#include "Widgets/SLeafWidget.h"
#include "Rendering/DrawElements.h"

namespace Recital
{
class SLookPreview : public SLeafWidget
{
public:
	SLATE_BEGIN_ARGS(SLookPreview) {}
	SLATE_END_ARGS()
	void Construct(const FArguments&, const FPianoPreferences& Settings)
	{
		P = Settings;
		SetVisibility(EVisibility::HitTestInvisible);
	}
	virtual FVector2D ComputeDesiredSize(float) const override { return FVector2D(180,84); }
	virtual int32 OnPaint(const FPaintArgs&,const FGeometry& Geo,const FSlateRect&,FSlateWindowElementList& Out,
		int32 Layer,const FWidgetStyle& Style,bool) const override
	{
		const auto Size = Geo.GetLocalSize();
		static const FSlateRoundedBoxBrush Round(FLinearColor::White,3.f);
		const float Alpha = Style.GetColorAndOpacityTint().A;
		auto Box = [&](float X,float Y,float W,float H,FLinearColor Tint,int Level=0)
		{
			Tint.A *= Alpha;
			FSlateDrawElement::MakeBox(Out,Layer+Level,Geo.ToPaintGeometry(FVector2f(W,H),FSlateLayoutTransform(FVector2f(X,Y))),
				&Round,ESlateDrawEffect::None,Tint);
		};
		const float Key = Size.X / 18.f;
		const float Base = Size.Y - 18.f;
		Box(0,0,Size.X,Size.Y,Color(TEXT("090F1C")));
		if (P.bGrid) for (int I=1; I<4; ++I) Box(0,Base*I/4.f,Size.X,1,Panel,1);
		const int32 Lanes[] = {1,3,5,6,8,10,12,13,15,16};
		for (int I=0; I<10; ++I)
		{
			const float X = (Lanes[I]+.5f)*Key;
			const float W = Key * P.Width * .88f;
			const float H = 14 + (I*19)%17;
			const bool Hit = I==1 || I==6;
			const float Y = Hit ? Base-H : 3 + ((I*13+int(P.Speed)) % 27);
			auto Tint = P.Color(24+Lanes[I]*4,I<5 ? 1 : 0);
			auto Halo = Tint;
			Halo.A = .16f;
			Box(X-W*.5f-3,Y-2,W+6,H+4,Halo,1);
			Box(X-W*.5f,Y,W,H,Tint,2);
			if (P.bSparks && Hit) for (int J=1; J<11; ++J)
				Box(X+((J*11)%27)-13,Base-((J*7)%19),1.8f,1.8f,Tint,3);
		}
		for (int I=0; I<18; ++I)
		{
			Box(Key*I,Base,Key-1,18,I==3 || I==12 ? P.Color(24+I*4,I==3 ? 1 : 0) : Mist,4);
			if (I%7!=2 && I%7!=6 && I<17) Box(Key*(I+.7f),Base,Key*.55f,11,Ink,5);
		}
		return Layer + 5;
	}
private:
	FPianoPreferences P;
};
}

void URecitalSettings::SavePreset(UNoteManagerSubsystem* NM)
{
	const FString Name = Draft.TrimStartAndEnd();
	if (Name.IsEmpty() || Name.Len()>36) return;
	auto& All = NM->Studio.Presets;
	int32 Index = All.IndexOfByPredicate([&Name](const FPianoPreset& Item){ return Item.Name.Equals(Name,ESearchCase::IgnoreCase); });
	if (Index==INDEX_NONE) Index=All.AddDefaulted();
	All[Index].Name=Name;
	All[Index].Settings=NM->Look;
	NM->SaveStudio();
	Draft.Reset();
	PendingDelete = -1;
	Refresh();
}

TSharedRef<SWidget> URecitalSettings::PresetBrowser(UNoteManagerSubsystem* NM)
{
	using namespace Recital;
	auto Body = SNew(SVerticalBox);
	auto& Look = NM->Look;
	UMainMenuWidget* HUD = Menu.Get();
	// A card, a row and the keys 1 to 6 all apply a preset the same way, with a message and Undo.
	auto Select = [NM,HUD](const FPianoPreferences& P, const FString& Name)
	{
		if (HUD) HUD->ApplyPreset(P, Name);
		else { NM->Look=P; NM->ApplyPreferences(); }
	};
	auto Matches = [&Look](const FPianoPreferences& P){ return FPianoPreferences::StaticStruct()->CompareScriptStruct(&P,&Look,0); };
	for (int32 Row=0; Row<2; ++Row)
	{
		auto Cards = SNew(SHorizontalBox);
		for (int32 Col=0; Col<3; ++Col)
		{
			const int32 I=Row*3+Col;
			const auto P=FPianoPreferences::Factory(I);
			const auto Chosen = [Matches,P](){ return Matches(P); };
			auto Card = Button(TEXT(""),[Select,P,I](){ Select(P, FPianoPreferences::FactoryName(I)); },Chosen);
			Card->SetToolTip(Recital::Tip(FText::FromString(Vision::Hint(TEXT("Apply"), Vision::EAction(int32(Vision::EAction::Preset1) + I)))));
			Card->SetContentPadding(FMargin(9));
			Card->SetHAlign(HAlign_Fill);
			Card->SetContent(SNew(SVerticalBox)
				+SVerticalBox::Slot().AutoHeight()[SNew(SLookPreview,P)]
				+SVerticalBox::Slot().AutoHeight().Padding(3,9,3,1)
				[SNew(SHorizontalBox)
					+SHorizontalBox::Slot().FillWidth(1)[TextLabel(FPianoPreferences::FactoryName(I),13,Ivory,true)]
					+SHorizontalBox::Slot().AutoWidth()[SNew(STextBlock).Font(Recital::UI(12,true)).ColorAndOpacity(Brass)
						.Text_Lambda([Chosen,I](){return FText::FromString(Chosen() ? FString(TEXT("Active")) : FString::FromInt(I+1));})]] );
			Cards->AddSlot().FillWidth(1).Padding(Col ? 10 : 0,0,0,0)[Card];
		}
		Body->AddSlot().AutoHeight().Padding(0,0,0,11)[Cards];
	}
	// Undo changes: back to the preset applied last, once the look has moved away from it.
	if (HUD && !HUD->AppliedPresetName.IsEmpty())
	{
		const FPianoPreferences Applied = HUD->AppliedPreset;
		const FString Name = HUD->AppliedPresetName;
		auto Back = Button(TEXT("Undo changes"), [Select, Applied, Name](){ Select(Applied, Name); });
		Back->SetEnabled(TAttribute<bool>::CreateLambda([Matches, Applied](){ return !Matches(Applied); }));
		Back->SetToolTip(Recital::Tip(FText::FromString(FString::Printf(TEXT("Go back to %s as it was applied"), *Name))));
		Body->AddSlot().AutoHeight().Padding(0,0,0,6)[SNew(SHorizontalBox)
			+SHorizontalBox::Slot().FillWidth(1).VAlign(VAlign_Center)[SNew(STextBlock).Font(Recital::UI(12)).ColorAndOpacity(Mist)
				.Text_Lambda([Matches, Applied, Name](){ return FText::FromString(Matches(Applied) ? FString::Printf(TEXT("%s is applied"), *Name) : FString::Printf(TEXT("Changed since you applied %s"), *Name)); })]
			+SHorizontalBox::Slot().AutoWidth()[Back]];
	}
	Body->AddSlot().AutoHeight().Padding(0,10,0,10)[Label(TEXT("My presets"),21,Ivory)];
	static const FEditableTextBoxStyle Style = []()
	{
		auto S = FCoreStyle::Get().GetWidgetStyle<FEditableTextBoxStyle>("NormalEditableTextBox");
		S.SetBackgroundImageNormal(FSlateRoundedBoxBrush(Panel,8.f,Line,1.f));
		S.SetBackgroundImageHovered(FSlateRoundedBoxBrush(Panel,8.f,Mist,1.f));
		S.SetBackgroundImageFocused(FSlateRoundedBoxBrush(Panel,8.f,Brass,1.f));
		S.SetForegroundColor(Ivory);
		S.SetFocusedForegroundColor(Ivory);
		S.SetBackgroundColor(FLinearColor::White);
		S.SetPadding(FMargin(13,9));
		return S;
	}();
	auto Save = Button(TEXT("Save as"),[this,NM](){ SavePreset(NM); },{},true);
	Save->SetEnabled(TAttribute<bool>::CreateLambda([this](){ return !Draft.TrimStartAndEnd().IsEmpty() && Draft.Len()<=36; }));
	Save->SetContent(SNew(STextBlock).Font(Recital::UI(12,true)).ColorAndOpacity(Ink)
		.Text_Lambda([this,NM]()
		{
			const FString Name = Draft.TrimStartAndEnd();
			const bool Found = NM->Studio.Presets.ContainsByPredicate([&Name](const FPianoPreset& Item){return Item.Name.Equals(Name,ESearchCase::IgnoreCase);});
			return FText::FromString(Found ? TEXT("Save as (replace)") : TEXT("Save as"));
		}));
	Save->SetToolTip(Recital::Tip(FText::FromString(TEXT("Keep the present look under this name. A preset with the same name is replaced."))));
	Body->AddSlot().AutoHeight().Padding(0,0,0,12)
		[SNew(SHorizontalBox)
			+SHorizontalBox::Slot().FillWidth(1).Padding(0,0,10,0)
			[SNew(SEditableTextBox).Style(&Style).Font(Recital::UI(13)).HintText(FText::FromString(TEXT("Name the current settings   /   up to 36 characters")))
				.Text(FText::FromString(Draft))
				.OnTextChanged_Lambda([this](const FText& Value){ Draft=Value.ToString(); })]
			+SHorizontalBox::Slot().AutoWidth()[Save]];
	for (int32 I=0; I<NM->Studio.Presets.Num(); ++I)
	{
		const auto Entry = NM->Studio.Presets[I];
		TSharedRef<SWidget> Name = SNullWidget::NullWidget;
		if (Renaming == I)
		{
			// Enter keeps the new name, Escape or leaving the field keeps the old one.
			Name = SNew(SEditableTextBox).Style(&Style).Font(Recital::UI(13)).Text(FText::FromString(NewName))
				.OnTextChanged_Lambda([this](const FText& Value){ NewName = Value.ToString(); })
				.OnTextCommitted_Lambda([this,NM,I](const FText& Value, ETextCommit::Type How)
				{
					const FString Wanted = Value.ToString().TrimStartAndEnd();
					const bool bTaken = NM->Studio.Presets.ContainsByPredicate([&Wanted](const FPianoPreset& Item){ return Item.Name.Equals(Wanted, ESearchCase::IgnoreCase); });
					if (How == ETextCommit::OnEnter && !Wanted.IsEmpty() && Wanted.Len() <= 36 && !bTaken && NM->Studio.Presets.IsValidIndex(I))
					{
						NM->Studio.Presets[I].Name = Wanted;
						NM->SaveStudio();
					}
					Renaming = -1;
					Refresh();
				});
		}
		else
		{
			auto Load = Button(Entry.Name,[Select,Entry](){ Select(Entry.Settings, Entry.Name); },[Matches,Entry](){ return Matches(Entry.Settings); });
			Load->SetHAlign(HAlign_Left);
			Load->SetToolTip(Recital::Tip(FText::FromString(TEXT("Apply"))));
			Name = Load;
		}
		Body->AddSlot().AutoHeight().Padding(0,0,0,6)[SNew(SHorizontalBox)
			+SHorizontalBox::Slot().FillWidth(1).Padding(0,0,8,0)[Name]
			+SHorizontalBox::Slot().AutoWidth()[SavedActions(
				[Select,Entry](){ Select(Entry.Settings, Entry.Name); },
				[this,I,Entry](){ Renaming = I; NewName = Entry.Name; PendingDelete = -1; Refresh(); },
				[this,NM,I]()
				{
					if (PendingDelete==I && NM->Studio.Presets.IsValidIndex(I))
					{
						NM->Studio.Presets.RemoveAt(I);
						NM->SaveStudio();
						PendingDelete=-1;
					}
					else PendingDelete=I;
					Refresh();
				},
				[this,I](){ return PendingDelete == I; })]];
	}
	Body->AddSlot().AutoHeight().Padding(0,6)[TextLabel(TEXT("Presets include appearance, labels, dynamics and count-in. Your files and devices stay in place."),11,Mist)];
	return Body;
}
