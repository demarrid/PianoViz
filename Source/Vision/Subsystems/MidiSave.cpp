#include "Subsystems/NoteManagerSubsystem.h"
#include "Misc/FileHelper.h"

namespace
{
// Format 0, 960 ticks per quarter. Interleave tempo changes with the actual events.
struct FTakeWriter
{
	TArray<uint8> Bytes;
	int32 Tick = 0;
	void Big(int32 Value, int32 Count)
	{
		while (Count--) Bytes.Add(uint8(Value >> (Count*8)));
	}
	void Delta(double Beat)
	{
		const int32 Next = FMath::Max(Tick,FMath::RoundToInt32(Beat * 960.));
		const int32 D = Next - Tick;
		for (int32 Shift : {21,14,7}) if (D >> Shift) Bytes.Add(uint8((D >> Shift) | 128));
		Bytes.Add(D & 127);
		Tick = Next;
	}
	void Tempo(double Beat, double SecondsPerBeat)
	{
		Delta(Beat);
		Big(0xff5103,3);
		Big(FMath::Clamp(FMath::RoundToInt32(1.e6 * SecondsPerBeat),1,0xffffff),3);
	}
	void Build(const TArray<FRecordedEvent>& Events, const FRollClock& Map, double End, int32 Meter)
	{
		Big(0x4d546864,4); Big(6,4); Big(0,2); Big(1,2); Big(960,2);
		Big(0x4d54726b,4); Big(0,4);
		const int32 Head = Bytes.Num();
		if (Meter > 0)
		{
			Delta(0);
			Big(0xff5804,3); Big(Meter,1); Big(0x021808,3);
		}
		TMap<int32,int32> Down;
		TSet<int32> Pedals;
		int32 Index = 0;
		for (const auto& E : Events)
		{
			while (Index < Map.Points.Num() && Map.Points[Index].From <= E.TimestampSeconds)
			{
				const auto& P = Map.Points[Index++];
				Tempo(P.To,1./P.Rate);
			}
			const auto& P = Map.Points[FMath::Max(0,Index-1)];
			const int32 Status = E.Status ? E.Status : E.bIsNoteOn && E.Velocity > 0 ? 0x90 : 0x80;
			if (Status < 0x80 || Status > 0xe0) continue;
			Delta(P.To + (E.TimestampSeconds - P.From) * P.Rate);
			Bytes.Add(Status | (E.Channel & 15));
			Bytes.Add(E.MidiNote & 127);
			if (Status != 0xc0 && Status != 0xd0) Bytes.Add(E.Velocity & 127);
			const int32 Key = (E.Channel << 8) | E.MidiNote;
			if (Status == 0x90) ++Down.FindOrAdd(Key);
			else if (Status == 0x80 && --Down.FindOrAdd(Key) <= 0) Down.Remove(Key);
			else if (Status == 0xb0 && (E.MidiNote == 64 || E.MidiNote == 66 || E.MidiNote == 67))
			{
				if (E.Velocity > 0) Pedals.Add(Key);
				else Pedals.Remove(Key);
			}
		}
		// Terminate held keys in a checkpoint without touching the active recording.
		Delta(Map.At(End));
		const auto Release = [this](int32 Key, uint8 Code)
		{
			Bytes.Add(Code | (Key >> 8)); Bytes.Add(Key & 127); Bytes.Add(0); Bytes.Add(0);
		};
		for (const auto& Pair : Down) for (int32 I=0; I<Pair.Value; ++I) Release(Pair.Key,0x80);
		for (int32 Key : Pedals) Release(Key,0xb0);
		Big(0xff2f00,3);
		for (int32 I=0; I<4; ++I) Bytes[Head-4+I] = uint8((Bytes.Num()-Head) >> (24-I*8));
	}
};
}

bool UNoteManagerSubsystem::SaveMidi(bool bRecordingSnapshot)
{
	const bool Take = bRecordingSnapshot || bIsRecording;
	const auto& Events = Take ? RecordingBuffer : ActivePlan.Events;
	if (Events.IsEmpty())
	{
		MidiStatus = TEXT("No notes to save yet");
		return false;
	}
	FRollClock Clock;
	Clock.Reset(0,0,FMath::Max(20.f,BPM)/60.);
	if (Take) Clock = LiveClock;
	else
	{
		const auto& Points = ActivePlan.Clock;
		for (size_t I=1; I<Points.size(); ++I)
		{
			const double DT = Points[I].Time-Points[I-1].Time;
			const double DB = Points[I].Beat-Points[I-1].Beat;
			if (DT <= 0 || DB <= 0) continue;
			const double T = FMath::Max(0.,Points[I-1].Time);
			const double Rate = FMath::Clamp(DB/DT,.061,100.);
			if (T == 0) Clock.Reset(0,0,Rate);
			else if (FMath::Abs(Clock.Points.Last().Rate - Rate) > .000001)
				Clock.Points.Add({T,Clock.At(T),Rate});
		}
	}
	FTakeWriter Writer;
	Writer.Build(Events,Clock,bIsRecording ? LiveTime() : Events.Last().TimestampSeconds,Take ? LiveBeatsPerMeasure : 0);
	const FString Folder = FPianoStudio::Directory() / TEXT("Takes");
	FString Path = Take ? TakePath : FString();
	if (Path.IsEmpty())
	{
		const FString Stem = (Take ? FString(TEXT("Take ")) : FString(TEXT("Performance "))) + FDateTime::Now().ToString(TEXT("%Y-%m-%d %H-%M-%S"));
		Path = Folder / (Stem + TEXT(".mid"));
		for (int32 N=2; FPaths::FileExists(Path); ++N) Path = Folder / (Stem + FString::Printf(TEXT(" (%d).mid"),N));
		if (Take) TakePath = Path;
	}
	auto& Files = IFileManager::Get();
	const bool Saved = Files.MakeDirectory(*Folder,true) && FFileHelper::SaveArrayToFile(Writer.Bytes,*(Path+TEXT(".tmp"))) &&
		Files.Move(*Path,*(Path+TEXT(".tmp")),true);
	MidiStatus = Saved ? TEXT("Saved ") + FPaths::GetCleanFilename(Path) : TEXT("Could not save the MIDI file. Check that the Takes folder can be written.");
	UE_LOG(LogTemp,Display,TEXT("[Vision] %s"),*MidiStatus);
	return Saved;
}
