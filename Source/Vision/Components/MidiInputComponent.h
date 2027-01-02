#pragma once

#include "CoreMinimal.h"
#include "Containers/Ticker.h"
#include "Components/ActorComponent.h"
#include "MidiInputComponent.generated.h"

class UMIDIDeviceInputController;
class UNoteManagerSubsystem;

/** High-level connection state, surfaced to the UI. */
UENUM(BlueprintType)
enum class EMidiConnectionStatus : uint8
{
	/** Actively scanning, no device found yet. */
	Searching   UMETA(DisplayName = "Searching"),
	/** A device was found and the input stream is open. */
	Connected   UMETA(DisplayName = "Connected"),
	/** A device was found but the stream failed to open. */
	Error       UMETA(DisplayName = "Error"),
};

/** Fired whenever the connection status or active device changes. */
DECLARE_DYNAMIC_MULTICAST_DELEGATE_TwoParams(
	FOnMidiStatusChanged, EMidiConnectionStatus, Status, const FString&, DeviceName);

/**
 * Wraps the UE5 MIDIDevice plugin.
 * Attach to APianoManager.
 *
 * Unlike a one-shot startup probe, this component keeps polling for MIDI
 * input devices on a timer, so you can connect your piano AFTER pressing
 * Play and it will auto-connect within a couple of seconds. It also exposes
 * a status (Searching / Connected / Error) and a delegate so the HUD can
 * show whether the piano is recognized.
 */
UCLASS(ClassGroup = "Vision", meta = (BlueprintSpawnableComponent))
class VISION_API UMidiInputComponent : public UActorComponent
{
	GENERATED_BODY()

public:
	double LastNoteTime = -10.;
	UMidiInputComponent();

	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;

	/**
	 * If non-empty, the component will prefer the device whose name contains
	 * this substring (case-insensitive). Otherwise it uses the system default
	 * or the first available input device.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Vision|MIDI")
	FString PreferredDeviceName;

	/** Size of the PortMidi event ring-buffer. Increase if events are dropped. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Vision|MIDI",
		meta = (ClampMin = "64", ClampMax = "4096"))
	int32 MIDIBufferSize = 512;

	/** How often (seconds) to rescan for devices while not connected. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Vision|MIDI",
		meta = (ClampMin = "0.5", ClampMax = "10.0"))
	float DeviceScanInterval = 2.0f;

	/** Broadcast when the status or active device changes (for HUD binding). */
	UPROPERTY(BlueprintAssignable, Category = "Vision|MIDI")
	FOnMidiStatusChanged OnStatusChanged;

	/** All MIDI input device names found by the most recent scan. */
	UFUNCTION(BlueprintPure, Category = "Vision|MIDI")
	const TArray<FString>& GetAvailableDeviceNames() const { return AvailableDeviceNames; }

	/** Force an immediate rescan (e.g. from a "Refresh" button). */
	UFUNCTION(BlueprintCallable, Category = "Vision|MIDI")
	void RescanDevices();

	/** Attempt to switch to a different device at runtime by name. */
	UFUNCTION(BlueprintCallable, Category = "Vision|MIDI")
	void OpenDeviceByName(const FString& DeviceName);

	UFUNCTION(BlueprintPure, Category = "Vision|MIDI")
	bool IsDeviceOpen() const { return Direct.IsValid() || MIDIInputController != nullptr; }

	UFUNCTION(BlueprintPure, Category = "Vision|MIDI")
	EMidiConnectionStatus GetStatus() const { return Status; }

	/** Human-readable one-liner for the HUD, e.g. "Connected: Digital Piano". */
	UFUNCTION(BlueprintPure, Category = "Vision|MIDI")
	FString GetStatusText() const;

	UFUNCTION(BlueprintPure, Category = "Vision|MIDI")
	FString GetActiveDeviceName() const { return ActiveDeviceName; }

private:
	UFUNCTION()
	void OnMIDINoteOn(UMIDIDeviceInputController* Controller, int32 Timestamp,
	                  int32 Channel, int32 Note, int32 Velocity);

	UFUNCTION()
	void OnMIDINoteOff(UMIDIDeviceInputController* Controller, int32 Timestamp,
	                   int32 Channel, int32 Note, int32 Velocity);

	UFUNCTION()
	void OnMIDIControl(UMIDIDeviceInputController* Controller,
	                   int32 Timestamp, int32 Channel, int32 Type, int32 Value);

	// Only the Windows implementation opens a dedicated monitor thread.
	struct FDirectInput;
	TSharedPtr<FDirectInput> Direct;
	void DrainInput();
	FTSTicker::FDelegateHandle InputTick;

	/** Timer callback: rescans for devices and auto-connects if one appears. */
	void PollForDevices();

	bool TryOpenDevice(int32 DeviceID, const FString& DeviceName);
	void CloseCurrentDevice();

	void SetStatus(EMidiConnectionStatus NewStatus, const FString& DeviceName);

	UNoteManagerSubsystem* GetNoteManager() const;

	UPROPERTY()
	TObjectPtr<UMIDIDeviceInputController> MIDIInputController;

	TArray<FString> AvailableDeviceNames;

	EMidiConnectionStatus Status = EMidiConnectionStatus::Searching;
	FString ActiveDeviceName;

	FTimerHandle ScanTimerHandle;
};
