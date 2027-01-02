#include "UI/MainMenuWidget.h"
#include "UI/PdfReaderCard.h"
#include "Subsystems/NoteManagerSubsystem.h"
#include "Framework/Application/IInputProcessor.h"
#include "Framework/Application/SlateApplication.h"
#include "Widgets/SWidget.h"

// One real Slate event path; the old player-controller path remains solely for
// -OldInterface and synthetic diagnostic probes that inject controller events.
class FLacquerInput final : public IInputProcessor
{
    TWeakObjectPtr<UMainMenuWidget> HUD;
    TMap<FKey,int32> Held;
    bool InGame(FSlateApplication& App) const
    {
        if(!HUD.IsValid()||!App.IsActive())return false;
        auto Widget=HUD->GetCachedWidget();
        if(!Widget)return false;
        auto Window=App.FindWidgetWindow(Widget.ToSharedRef());
        return Window&&Window==App.GetActiveTopLevelWindow();
    }
    static bool TextFocus(FSlateApplication& App)
    {
        auto Focus=App.GetKeyboardFocusedWidget();
        return Focus&&Focus->GetTypeAsString().Contains(TEXT("EditableText"));
    }
    UNoteManagerSubsystem* Notes() const {return HUD.IsValid()?HUD->GetNoteManager():nullptr;}
public:
    explicit FLacquerInput(UMainMenuWidget* Owner):HUD(Owner){}
    virtual const TCHAR* GetDebugName()const override{return TEXT("Vision Lacquer actions");}
    void Release()
    {
        if(auto* NM=Notes())for(const auto& Pair:Held)NM->HandleNoteOff(Pair.Value);
        Held.Reset();
    }
    void Tick(const float,FSlateApplication& App,TSharedRef<ICursor>)override
    {
        auto* NM=Notes();
        if(!NM||!InGame(App)||TextFocus(App)||NM->bTyping||(HUD.IsValid()&&(HUD->OpenPanels()&(Vision::EPanel::Settings|Vision::EPanel::Sheets)))||!NM->Look.bKeys)Release();
    }
    bool HandleKeyDownEvent(FSlateApplication& App,const FKeyEvent& Event)override
    {
        if(!InGame(App))return false;
        auto* H=HUD.Get();auto* NM=Notes();if(!H||!NM)return false;
        const FKey Key=Event.GetKey();
        const bool Ctrl=Event.IsControlDown(),Shift=Event.IsShiftDown(),Alt=Event.IsAltDown();
        if(H->IsReaderBusy())
        {
            if(Key==EKeys::Escape){if(!Event.IsRepeat()){if(H->bImporting)H->CancelImport();else H->ReaderCard->Close();}return true;}
            if(Key==EKeys::Enter&&!H->bImporting&&!TextFocus(App)){if(!Event.IsRepeat())H->ReaderCard->Confirm();return true;}
            return false;
        }
        const bool Typing=TextFocus(App);
        if(Key==EKeys::Escape&&App.AnyMenusVisible()){App.DismissAllMenus();return true;}
        if(Typing&&(Key==EKeys::SpaceBar||Key==EKeys::Left||Key==EKeys::Right||Key==EKeys::Up||Key==EKeys::Down||Key==EKeys::Home))return false;
        const auto Focus=App.GetKeyboardFocusedWidget();
        if(Focus&&Focus->GetTypeAsString()!=TEXT("SViewport")&&
            (Key==EKeys::Left||Key==EKeys::Right||Key==EKeys::Up||Key==EKeys::Down)&&!Ctrl&&!Alt)return false;
        const uint32 State=(H->ActionState(*NM)&~Vision::EWhen::Typing)|((Typing||NM->bTyping)&&Key!=EKeys::SpaceBar?Vision::EWhen::Typing:0u);
        for(const auto& Info:Vision::Actions())for(const auto& Chord:Info.Keys)
            if(Chord.Key==Key&&Chord.bCtrl==Ctrl&&Chord.bAlt==Alt&&Chord.bShift==Shift&&Vision::Allowed(Info,State,H->OpenPanels()))
            {
                if(!Event.IsRepeat())H->RunAction(Info.Id);
                return true;
            }
        if(Typing||NM->bTyping||(H->OpenPanels()&(Vision::EPanel::Settings|Vision::EPanel::Sheets))!=0||!NM->Look.bKeys||Ctrl||Alt||Shift)return false;
        for(const auto& Piano:Vision::ComputerPianoKeys())if(Piano.Key==Key)
        {
            if(!Held.Contains(Key)&&!Event.IsRepeat())
            {
                const int32 Note=12*(1+FMath::RoundToInt(NM->Look.Octave))+Piano.Offset;
                Held.Add(Key,Note);NM->HandleNoteOn(Note,FMath::RoundToInt(NM->Look.TypingTouch));
            }
            return true;
        }
        return false;
    }
    bool HandleKeyUpEvent(FSlateApplication&,const FKeyEvent& Event)override
    {
        int32 Note=0;
        if(!Held.RemoveAndCopyValue(Event.GetKey(),Note))return false;
        if(auto* NM=Notes())NM->HandleNoteOff(Note);
        return true;
    }
};
void UMainMenuWidget::InstallLacquerInput()
{
    if(!bLacquer||LacquerInput||!FSlateApplication::IsInitialized()||FParse::Param(FCommandLine::Get(),TEXT("RenderOffscreen")))return;
    LacquerInput=MakeShared<FLacquerInput>(this);
    if(!FSlateApplication::Get().RegisterInputPreProcessor(LacquerInput)){LacquerInput.Reset();return;}
    if(auto* NM=GetNoteManager())NM->bSlateKeyboard=true;
}
void UMainMenuWidget::RemoveLacquerInput()
{
    if(!LacquerInput)return;
    LacquerInput->Release();
    if(FSlateApplication::IsInitialized())FSlateApplication::Get().UnregisterInputPreProcessor(LacquerInput);
    LacquerInput.Reset();
    if(auto* NM=GetNoteManager())NM->bSlateKeyboard=false;
}
