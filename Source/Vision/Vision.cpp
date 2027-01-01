#include "Vision.h"
#include "Modules/ModuleManager.h"
#include "MoviePlayer.h"
#include "Framework/Application/SlateApplication.h"
#include "Styling/CoreStyle.h"
#include "Widgets/Images/SThrobber.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/Layout/SScaleBox.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/SOverlay.h"
#include "Widgets/Text/STextBlock.h"
#include "UI/RecitalStyle.h"

namespace
{
// Pure Slate: the movie player renders this while the game thread loads the
// world. No actors, UMG, textures, timers or mutable game state are required.
TSharedRef<SWidget> MakeStartupScreen()
{
    const FSlateBrush* White = FCoreStyle::Get().GetBrush("WhiteBrush");
    return SNew(SBorder)
        .BorderImage(White)
        .BorderBackgroundColor(Recital::Color(TEXT("171018")))
        .Padding(24.f)
        [
            SNew(SOverlay)
            + SOverlay::Slot()
            .HAlign(HAlign_Center).VAlign(VAlign_Center)
            [
                SNew(SScaleBox)
                .Stretch(EStretch::ScaleToFit)
                .StretchDirection(EStretchDirection::DownOnly)
                [
                    SNew(SVerticalBox)
                    + SVerticalBox::Slot().AutoHeight().HAlign(HAlign_Center).Padding(0, 0, 0, 6)
                    [
                        SNew(STextBlock)
                        .Font(Recital::UI(14.f, true, 180))
                        .ColorAndOpacity(Recital::Brass)
                        .Text(NSLOCTEXT("VisionStartup", "Studio", "PIANO STUDIO"))
                    ]
                    + SVerticalBox::Slot().AutoHeight().HAlign(HAlign_Center)
                    [
                        SNew(STextBlock)
                        .Font(Recital::Font(64.f))
                        .ColorAndOpacity(Recital::Ivory)
                        .Text(NSLOCTEXT("VisionStartup", "Name", "Vision"))
                    ]
                    + SVerticalBox::Slot().AutoHeight().HAlign(HAlign_Center).Padding(0, 8, 0, 26)
                    [
                        SNew(SBox).WidthOverride(72.f).HeightOverride(1.f)
                        [
                            SNew(SBorder).BorderImage(White).BorderBackgroundColor(Recital::Brass).Padding(0.f)
                        ]
                    ]
                    + SVerticalBox::Slot().AutoHeight().HAlign(HAlign_Center)
                    [
                        SNew(SHorizontalBox)
                        + SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center).Padding(0, 0, 12, 0)
                        [
                            SNew(SCircularThrobber)
                            .Radius(9.f).NumPieces(7).Period(1.1f)
                            .ColorAndOpacity(Recital::Brass)
                        ]
                        + SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center)
                        [
                            SNew(STextBlock)
                            .Font(Recital::UI(19.f, true))
                            .ColorAndOpacity(Recital::Ivory)
                            .Text(NSLOCTEXT("VisionStartup", "Loading", "Preparing your studio"))
                        ]
                    ]
                    + SVerticalBox::Slot().AutoHeight().HAlign(HAlign_Center).Padding(0, 10, 0, 0)
                    [
                        SNew(STextBlock)
                        .Font(Recital::UI(15.f))
                        .ColorAndOpacity(Recital::Mist)
                        .Justification(ETextJustify::Center)
                        .Text(NSLOCTEXT("VisionStartup", "LoadingDetail", "Loading the piano and interface..."))
                    ]
                ]
            ]
        ];
}
}

class FVisionModule : public FDefaultGameModuleImpl
{
public:
    virtual void StartupModule() override
    {
        FDefaultGameModuleImpl::StartupModule();

        // MoviePlayer is set up by the engine before game modules load. The
        // on-demand hook runs before blocking map loads, after Slate exists.
        // It also respects -NoLoadingScreen, editor/PIE and headless sessions.
        if (IsMoviePlayerEnabled() && FSlateApplication::IsInitialized())
        {
            if (IGameMoviePlayer* Player = GetMoviePlayer())
                PrepareHandle = Player->OnPrepareLoadingScreen().AddRaw(this, &FVisionModule::PrepareStartupScreen);
        }
    }

    virtual void ShutdownModule() override
    {
        if (PrepareHandle.IsValid())
            if (IGameMoviePlayer* Player = GetMoviePlayer())
                Player->OnPrepareLoadingScreen().Remove(PrepareHandle);
        FDefaultGameModuleImpl::ShutdownModule();
    }

private:
    void PrepareStartupScreen()
    {
        if (bPrepared || !FSlateApplication::IsInitialized())
            return;
        IGameMoviePlayer* Player = GetMoviePlayer();
        if (!Player || !Player->IsInitialized())
            return;

        bPrepared = true;
        FLoadingScreenAttributes Screen;
        Screen.WidgetLoadingScreen = MakeStartupScreen();
        // Indeterminate progress: no fabricated percentages or blocking
        // acknowledgement. A short floor avoids a flash on fast startup.
        Screen.MinimumLoadingScreenDisplayTime = 0.65f;
        Screen.bAutoCompleteWhenLoadingCompletes = true;
        Screen.bWaitForManualStop = false;
        Screen.bMoviesAreSkippable = false;
        Screen.bAllowEngineTick = false;
        Player->SetupLoadingScreen(Screen);
        UE_LOG(LogTemp, Log, TEXT("[Vision] Startup loading screen prepared."));
    }

    FDelegateHandle PrepareHandle;
    bool bPrepared = false;
};

IMPLEMENT_PRIMARY_GAME_MODULE(FVisionModule, Vision, "Vision");
