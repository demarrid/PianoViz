#include "UI/Kit/Kit.h"
#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FVisionLacquerTokens,"Vision.Interface.Kit.Tokens",EAutomationTestFlags::EditorContext|EAutomationTestFlags::EngineFilter)
bool FVisionLacquerTokens::RunTest(const FString&)
{
	using namespace Lacquer;
	for(bool bHigh:{false,true})
	{
		FTheme P;P.Contrast(bHigh);
		for(const FLinearColor& Background:{P.Well,P.Base,P.Raised,P.Hover})
		{
			for(const FLinearColor& Ink:{P.Ivory,P.Ash,P.Copper,P.Jade,P.Amber,P.Coral})
				TestTrue(TEXT("Readable foreground"),Contrast(Ink,Background)>=(bHigh?7.f:4.5f));
			TestTrue(TEXT("Visible control border"),Contrast(P.Edge,Background)>=3.f);
		}
		TestTrue(TEXT("Primary button text"),Contrast(P.Base,P.Copper)>=4.5f);
	}
	TestTrue(TEXT("Clickable target"),T::Control>=T::Target&&T::Primary>=T::Target);
	TestTrue(TEXT("No text below 18 pixels"),T::Body>=18.f);
	TestFalse(TEXT("Off feedback"),SoundAllowed(EFeedback::Off,false,false,100.));
	TestFalse(TEXT("Playback feedback silent"),SoundAllowed(EFeedback::Full,true,false,100.));
	TestFalse(TEXT("Take feedback silent"),SoundAllowed(EFeedback::Full,false,true,100.));
	TestFalse(TEXT("Quiet feedback suppressed after note"),SoundAllowed(EFeedback::Quiet,false,false,1.99));
	TestTrue(TEXT("Quiet after silence"),SoundAllowed(EFeedback::Quiet,false,false,2.));
	TestTrue(TEXT("Full in pause"),SoundAllowed(EFeedback::Full,false,false,.0));
	return true;
}
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FVisionLacquerWidgets,"Vision.Interface.Kit.Widgets",EAutomationTestFlags::EditorContext|EAutomationTestFlags::EngineFilter)
bool FVisionLacquerWidgets::RunTest(const FString&)
{
	using namespace Lacquer;
	auto O=MakeShared<FKitOptions>();
	auto B=Button(O,TEXT("Test"),[]{});
	TestTrue(TEXT("Focusable button"),B->NativeButton()->SupportsKeyboardFocus());
    TestTrue(TEXT("Settings control has a separate sans face"),SettingsControlFont().GetCompositeFont()!=Font().GetCompositeFont());
    O->bSettingsControls=true;
    auto Seg=Segments(O,{TEXT("Off"),TEXT("Quiet"),TEXT("Full")},1,[](int32){});
    Seg->SlatePrepass(1.f);
    const auto* Cells=Seg->GetChildren();
    float Widest=0;
    for(int32 I=0;I<Cells->Num();++I)Widest=FMath::Max(Widest,float(Cells->GetChildAt(I)->GetDesiredSize().X));
    TestTrue(TEXT("All feedback choices have room for widest label"),Seg->GetDesiredSize().X>=3*Widest);
    O->bSettingsControls=false;
	auto S=SNew(SStringSlider).Options(O).AccessibleLabel(FText::FromString(TEXT("Strength")));
	TestTrue(TEXT("Focusable string slider"),S->SupportsKeyboardFocus());
	auto P=SNew(SKitReveal).Options(O).Open(true).Drawer(true)[B];
	P->SetOpen(false);P->SetOpen(true);
	TestEqual(TEXT("Same persistent child"),P->GetChildren()->Num(),1);
	auto G=MakeGallery(O);
	TestTrue(TEXT("Gallery constructed"),G->GetChildren()->Num()>0);
    for(float W:{1920.f,1280.f,900.f,720.f}) {auto Bar=MakeBar(O,W);TestTrue(TEXT("Instrument toolbar constructed"),Bar->GetChildren()->Num()>0);}
	return true;
}
#endif
