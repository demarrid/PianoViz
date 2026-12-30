#include "Components/MidiInputComponent.h"

#include "MIDIDeviceInputController.h"
#include "MIDIDeviceManager.h"
#include "Subsystems/NoteManagerSubsystem.h"
#include "TimerManager.h"
#include "Engine/World.h"

UMidiInputComponent::UMidiInputComponent()
{
	PrimaryComponentTick.bCanEverTick = false;
}

void UMidiInputComponent::BeginPlay()
{
	Super::BeginPlay();
	// Synthetic render checks should never open the physical piano.
	if (FParse::Param(FCommandLine::Get(), TEXT("RenderOffscreen")) ||
		FParse::Param(FCommandLine::Get(), TEXT("NoMIDI"))) return;

	if (auto* NM = GetNoteManager(); NM && !NM->Studio.Input.IsEmpty()) PreferredDeviceName = NM->Studio.Input;
	if (PreferredDeviceName.IsEmpty()) PreferredDeviceName = TEXT("Digital Piano");
	SetStatus(EMidiConnectionStatus::Searching, FString());

	// Try once immediately, then keep polling on a timer so a piano plugged
	// in AFTER play begins will still be picked up automatically.
	PollForDevices();

	if (UWorld* World = GetWorld())
	{
		World->GetTimerManager().SetTimer(
			ScanTimerHandle, this, &UMidiInputComponent::PollForDevices,
			DeviceScanInterval, /*bLoop=*/true);
	}
}

void UMidiInputComponent::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	if (UWorld* World = GetWorld())
	{
		World->GetTimerManager().ClearTimer(ScanTimerHandle);
	}
	CloseCurrentDevice();
	Super::EndPlay(EndPlayReason);
}

void UMidiInputComponent::PollForDevices()
{
	// Once connected, stop the timer churn. (Disconnection detection would
	// require the plugin to report a dead stream, which it doesn't expose;
	// the user can hit Refresh / OpenDeviceByName to re-scan.)
	if (MIDIInputController)
	{
		if (UWorld* World = GetWorld())
		{
			World->GetTimerManager().ClearTimer(ScanTimerHandle);
		}
		return;
	}

	RescanDevices();
}

void UMidiInputComponent::RescanDevices()
{
	TArray<FFoundMIDIDevice> AllDevices;
	UMIDIDeviceManager::FindMIDIDevices(AllDevices);

	AvailableDeviceNames.Reset();

	int32 SelectedDeviceID   = INDEX_NONE;
	FString SelectedName;
	int32 DefaultID          = INDEX_NONE;
	FString DefaultName;
	int32 FirstID            = INDEX_NONE;
	FString FirstName;

	for (const FFoundMIDIDevice& Dev : AllDevices)
	{
		if (!Dev.bCanReceiveFrom) continue;

		AvailableDeviceNames.Add(Dev.DeviceName);

		if (FirstID == INDEX_NONE)
		{
			FirstID   = Dev.DeviceID;
			FirstName = Dev.DeviceName;
		}
		if (Dev.bIsDefaultInputDevice)
		{
			DefaultID   = Dev.DeviceID;
			DefaultName = Dev.DeviceName;
		}
		if (!PreferredDeviceName.IsEmpty() &&
		    Dev.DeviceName.Contains(PreferredDeviceName, ESearchCase::IgnoreCase))
		{
			SelectedDeviceID = Dev.DeviceID;
			SelectedName     = Dev.DeviceName;
		}
	}

	if (SelectedDeviceID == INDEX_NONE && DefaultID != INDEX_NONE)
	{
		SelectedDeviceID = DefaultID;
		SelectedName     = DefaultName;
	}
	if (SelectedDeviceID == INDEX_NONE && FirstID != INDEX_NONE)
	{
		SelectedDeviceID = FirstID;
		SelectedName     = FirstName;
	}

	if (SelectedDeviceID != INDEX_NONE)
	{
		// Only (re)open if we aren't already on this device.
		if (!MIDIInputController || ActiveDeviceName != SelectedName)
		{
			TryOpenDevice(SelectedDeviceID, SelectedName);
		}
	}
	else if (!MIDIInputController)
	{
		// Still nothing — remain in Searching (logged at low verbosity to
		// avoid spamming the output log every poll).
		UE_LOG(LogTemp, Verbose,
		       TEXT("[PianoViz] No MIDI input device yet. Still searching..."));
		SetStatus(EMidiConnectionStatus::Searching, FString());
	}
}

bool UMidiInputComponent::TryOpenDevice(int32 DeviceID, const FString& DeviceName)
{
	CloseCurrentDevice();

	MIDIInputController = UMIDIDeviceManager::CreateMIDIDeviceInputController(
		DeviceID, MIDIBufferSize);

	if (MIDIInputController)
	{
		MIDIInputController->OnMIDINoteOn.AddDynamic(
			this, &UMidiInputComponent::OnMIDINoteOn);
		MIDIInputController->OnMIDINoteOff.AddDynamic(
			this, &UMidiInputComponent::OnMIDINoteOff);
		MIDIInputController->OnMIDIControlChange.AddDynamic(
			this, &UMidiInputComponent::OnMIDIControl);

		const FString OpenedName = MIDIInputController->GetDeviceName().IsEmpty()
			? DeviceName : MIDIInputController->GetDeviceName();

		UE_LOG(LogTemp, Log, TEXT("[PianoViz] Connected MIDI device: %s"), *OpenedName);
		SetStatus(EMidiConnectionStatus::Connected, OpenedName);
		return true;
	}

	UE_LOG(LogTemp, Error,
	       TEXT("[PianoViz] Found device '%s' (ID %d) but failed to open it "
	            "(likely already in use by another PianoManager). "
	            "Stopping retries to avoid log spam."),
	       *DeviceName, DeviceID);
	SetStatus(EMidiConnectionStatus::Error, DeviceName);

	// The device exists but can't be opened (in use). Retrying every poll just
	// spams the log forever, so stop the scan timer. Use the device dropdown to
	// retry manually, or remove the duplicate PianoManager.
	if (UWorld* World = GetWorld())
	{
		World->GetTimerManager().ClearTimer(ScanTimerHandle);
	}
	return false;
}

void UMidiInputComponent::CloseCurrentDevice()
{
	if (MIDIInputController)
	{
		MIDIInputController->OnMIDINoteOn.RemoveDynamic(
			this, &UMidiInputComponent::OnMIDINoteOn);
		MIDIInputController->OnMIDINoteOff.RemoveDynamic(
			this, &UMidiInputComponent::OnMIDINoteOff);
		MIDIInputController->OnMIDIControlChange.RemoveDynamic(
			this, &UMidiInputComponent::OnMIDIControl);
		MIDIInputController->ShutdownDevice();
		MIDIInputController = nullptr;
	}
}

void UMidiInputComponent::OpenDeviceByName(const FString& DeviceName)
{
	TArray<FFoundMIDIDevice> AllDevices;
	UMIDIDeviceManager::FindMIDIDevices(AllDevices);

	for (const FFoundMIDIDevice& Dev : AllDevices)
	{
		if (Dev.bCanReceiveFrom &&
		    Dev.DeviceName.Equals(DeviceName, ESearchCase::IgnoreCase))
		{
			if (TryOpenDevice(Dev.DeviceID, Dev.DeviceName))
			{
				PreferredDeviceName = Dev.DeviceName;
				if (auto* NM = GetNoteManager()) { NM->Studio.Input = Dev.DeviceName; NM->QueueSave(); }
			}
			return;
		}
	}

	UE_LOG(LogTemp, Warning,
	       TEXT("[PianoViz] Device containing '%s' not found."), *DeviceName);
	SetStatus(EMidiConnectionStatus::Error, DeviceName);
}

void UMidiInputComponent::SetStatus(EMidiConnectionStatus NewStatus,
                                     const FString& DeviceName)
{
	const bool bChanged = (NewStatus != Status) || (DeviceName != ActiveDeviceName);
	Status          = NewStatus;
	ActiveDeviceName = DeviceName;

	if (bChanged)
	{
		OnStatusChanged.Broadcast(Status, ActiveDeviceName);
	}
}

FString UMidiInputComponent::GetStatusText() const
{
	switch (Status)
	{
	case EMidiConnectionStatus::Connected:
		return FString::Printf(TEXT("Connected: %s"), *ActiveDeviceName);
	case EMidiConnectionStatus::Error:
		return FString::Printf(TEXT("Error opening: %s"), *ActiveDeviceName);
	case EMidiConnectionStatus::Searching:
	default:
		return TEXT("Searching for MIDI device...");
	}
}

void UMidiInputComponent::OnMIDINoteOn(UMIDIDeviceInputController* /*Controller*/,
                                        int32 /*Timestamp*/, int32 /*Channel*/,
                                        int32 Note, int32 Velocity)
{
	LastNoteTime = FPlatformTime::Seconds();
	UE_LOG(LogTemp, Log, TEXT("[PianoViz] MIDI NoteOn  note=%d vel=%d"), Note, Velocity);
	if (UNoteManagerSubsystem* NM = GetNoteManager())
	{
		NM->HandleNoteOn(Note, Velocity);
	}
}

void UMidiInputComponent::OnMIDINoteOff(UMIDIDeviceInputController* /*Controller*/,
                                         int32 /*Timestamp*/, int32 /*Channel*/,
                                         int32 Note, int32 /*Velocity*/)
{
	UE_LOG(LogTemp, Log, TEXT("[PianoViz] MIDI NoteOff note=%d"), Note);
	if (UNoteManagerSubsystem* NM = GetNoteManager())
	{
		NM->HandleNoteOff(Note);
	}
}

void UMidiInputComponent::OnMIDIControl(UMIDIDeviceInputController* /*Controller*/,
                                         int32 /*Timestamp*/, int32 /*Channel*/,
                                         int32 Type, int32 Value)
{
	// The three pedals. Other controllers would fight the instrument's own setup.
	if (Type != 64 && Type != 66 && Type != 67) return;
	if (UNoteManagerSubsystem* NM = GetNoteManager())
	{
		NM->HandlePedal(Type, Value);
	}
}

UNoteManagerSubsystem* UMidiInputComponent::GetNoteManager() const
{
	if (const UWorld* World = GetWorld())
	{
		if (const UGameInstance* GI = World->GetGameInstance())
		{
			return GI->GetSubsystem<UNoteManagerSubsystem>();
		}
	}
	return nullptr;
}

