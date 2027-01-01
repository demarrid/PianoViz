#include "Performance/PianoSounds.h"

#include "Async/Async.h"
#include "Dom/JsonObject.h"
#include "HAL/FileManager.h"
#include "JsonObjectConverter.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "PianoPreferences.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "VisionPaths.h"

THIRD_PARTY_INCLUDES_START
#include "../../../Instrument/Sound.h"
THIRD_PARTY_INCLUDES_END

static felt::Sound Read(const FString& Text)
{
	felt::Sound Sound;
	Sound.parse(std::string(TCHAR_TO_UTF8(*Text)));
	return Sound;
}

static FString Write(const felt::Sound& Sound) { return UTF8_TO_TCHAR(Sound.text().c_str()); }

/** The same sound without its loudness. */
static FString Bare(const FString& Text)
{
	felt::Sound Sound = Read(Text);
	Sound[felt::Trim] = 0;
	return Write(Sound);
}

// --- Files -----------------------------------------------------------------------------------------------------------

void FPianoSounds::Load()
{
	Factory.Reset();
	Factory.Add({TEXT("neutral"), TEXT("Neutral"), TEXT("The piano as it has always sounded here, untouched."), TEXT("1")});
	TArray<FString> Files;
	// The sounds made by hand come with Vision. Those fitted to recordings are for the maintainer alone.
	for (const FString& Folder : {VisionPaths::Content(TEXT("Performance/Sounds")), VisionPaths::Private(TEXT("Content/Performance/Sounds"))})
	{
		TArray<FString> Names;
		if (!Folder.IsEmpty()) IFileManager::Get().FindFiles(Names, *(Folder / TEXT("*.json")), true, false);
		for (const FString& Name : Names) Files.Add(Folder / Name);
	}
	for (const FString& File : Files)
	{
		FString Data;
		TSharedPtr<FJsonObject> J;
		if (!FFileHelper::LoadFileToString(Data, *File) || !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Data), J) || !J) continue;
		FPianoSound S;
		S.Id = FPaths::GetBaseFilename(File);
		if (!J->TryGetStringField(TEXT("name"), S.Name) || !J->TryGetStringField(TEXT("sound"), S.Text)) continue;
		J->TryGetStringField(TEXT("note"), S.Note);
		J->TryGetStringField(TEXT("recording"), S.Recording);
		J->TryGetStringField(TEXT("guessed"), S.Guessed);
		J->TryGetNumberField(TEXT("order"), S.Order);
		J->TryGetNumberField(TEXT("recording_loudness"), S.RecordingLoudness);
		J->TryGetNumberField(TEXT("felt_loudness"), S.FeltLoudness);
		S.bPlace = S.Recording.IsEmpty();
		if (!S.bPlace && !VisionPaths::bExperiments) continue;
		Factory.Add(S);
	}
	Factory.StableSort([](const auto& A, const auto& B) { return A.Order < B.Order; });

	Book = FSoundBook();
	const FString Path = FPianoStudio::Directory() / TEXT("Sounds.json");
	for (const TCHAR* End : {TEXT(""), TEXT(".bak")})
	{
		FString Data;
		FSoundBook Found;
		if (!FFileHelper::LoadFileToString(Data, *(Path + End)) || !FJsonObjectConverter::JsonObjectStringToUStruct(Data, &Found)) continue;
		Book = MoveTemp(Found);
		break;
	}
	for (const auto& S : Factory) Book.Trims.Add(Bare(S.Text), Read(S.Text)[felt::Trim]);
	Collect();
	if (VisionPaths::bExperiments) return;
	// A saved choice may name a sound that this Vision does not have. Neutral takes its place, and what was changed by hand stays.
	bool bLost = false;
	const auto Check = [&](FSoundChoice& C)
	{
		if (!C.Second.IsEmpty() && !Find(C.Second)) { C.Second.Reset(); C.Mix = 0.f; bLost = true; }
		if (!C.Id.IsEmpty() && !Find(C.Id)) { C.Id = TEXT("neutral"); bLost = true; }
	};
	Check(Book.Everywhere);
	for (auto& Pair : Book.Pieces) Check(Pair.Value);
	if (!bLost) return;
	const FString Kept = FPianoStudio::Directory() / TEXT("Sounds.with-recordings.json");
	if (!FPaths::FileExists(Kept)) IFileManager::Get().Copy(*Kept, *Path);
	Notice = TEXT("A saved piano sound is not part of this Vision. Neutral is used instead.");
}

bool FPianoSounds::Save()
{
	SaveAt = 0;
	if (FParse::Param(FCommandLine::Get(), TEXT("RenderOffscreen")) && !FParse::Param(FCommandLine::Get(), TEXT("ProbeSaveStudio"))) return true;
	// Measured loudness is only worth keeping for sounds that can come back.
	TSet<FString> Kept;
	const auto Keep = [&](const FSoundChoice& C) { Kept.Add(Bare(Text(C))); };
	Keep(Book.Everywhere);
	for (const auto& Pair : Book.Pieces) Keep(Pair.Value);
	for (const auto& S : All) Kept.Add(Bare(S.Text));
	FSoundBook Out = Book;
	for (auto It = Out.Trims.CreateIterator(); It; ++It) if (!Kept.Contains(It.Key())) It.RemoveCurrent();
	const FString Path = FPianoStudio::Directory() / TEXT("Sounds.json");
	FString Data;
	auto& Files = IFileManager::Get();
	if (!FJsonObjectConverter::UStructToJsonObjectString(Out, Data) || !Files.MakeDirectory(*FPianoStudio::Directory(), true)
		|| !FFileHelper::SaveStringToFile(Data, *(Path + TEXT(".tmp")), FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM)) return false;
	if (Files.FileExists(*Path)) Files.Copy(*(Path + TEXT(".bak")), *Path);
	return Files.Move(*Path, *(Path + TEXT(".tmp")), true);
}

void FPianoSounds::Touch() { SaveAt = FPlatformTime::Seconds() + .8; }

void FPianoSounds::Collect()
{
	All = Factory;
	for (const auto& M : Book.Mine)
	{
		FPianoSound S{TEXT("mine:") + M.Name, M.Name, TEXT("Your own sound"), M.Sound};
		S.bMine = true;
		All.Add(S);
	}
}

// --- Choosing --------------------------------------------------------------------------------------------------------

/** Stage, Home, Upright, Library. */
static const TCHAR* const RoomIds[] = {TEXT(""), TEXT("recital-hall"), TEXT("living-room"), TEXT("upright-at-home"), TEXT("library")};

FString FPianoSounds::RoomSound() const
{
	const auto* S = Room > 0 && Room < UE_ARRAY_COUNT(RoomIds) ? Find(RoomIds[Room]) : nullptr;
	return S ? S->Name : FString();
}

const FSoundChoice& FPianoSounds::Heard() const
{
	if (const auto* Own = Book.Pieces.Find(Piece)) return *Own;
	if (Book.bFollowRoom && Room > 0 && Room < UE_ARRAY_COUNT(RoomIds) && Find(RoomIds[Room]))
	{
		RoomChoice = FSoundChoice();
		RoomChoice.Id = RoomIds[Room];
		return RoomChoice;
	}
	return Book.Everywhere;
}

const FSoundChoice& FPianoSounds::Current() const
{
	if (bPieceOnly) return Heard();
	return Book.Everywhere;
}

FSoundChoice& FPianoSounds::Write()
{
	bNeutral = false;
	Touch();
	if (!bPieceOnly || Piece.IsEmpty()) return Book.Everywhere;
	if (auto* Own = Book.Pieces.Find(Piece)) return *Own;
	const FSoundChoice Copy = Heard();
	return Book.Pieces.Add(Piece, Copy);
}

FString FPianoSounds::Text(const FSoundChoice& C, bool bByHand) const
{
	if (bByHand && !C.Own.IsEmpty()) return C.Own;
	const auto* A = Find(C.Id);
	const auto* B = Find(C.Second);
	felt::Sound Sound = Read(A ? A->Text : TEXT("1"));
	if (B) Sound = felt::Sound::blend(Sound, Read(B->Text), FMath::Clamp(C.Mix, 0.f, 1.f));
	return ::Write(Sound);
}

FString FPianoSounds::NameOf(const FSoundChoice& C) const
{
	if (!C.IsChosen()) return TEXT("As the style likes");
	const auto* A = Find(C.Id);
	const auto* B = Find(C.Second);
	FString Name = A ? A->Name : FString(TEXT("Neutral"));
	if (B) Name += TEXT(" and ") + B->Name;
	return C.Own.IsEmpty() ? Name : Name + TEXT(", changed");
}

void FPianoSounds::Choose(const FString& Id)
{
	auto& C = Write();
	C.Id = Id;
	C.Own.Reset();
	if (Id.IsEmpty() || C.Second == Id) { C.Second.Reset(); C.Mix = 0; }
}

void FPianoSounds::Blend(const FString& Second, float Mix)
{
	auto& C = Write();
	if (C.Id.IsEmpty()) C.Id = TEXT("neutral");
	C.Second = Second == C.Id ? FString() : Second;
	C.Mix = C.Second.IsEmpty() ? 0.f : Mix;
	C.Own.Reset();
}

float FPianoSounds::Get(int32 Param) const { return Read(Shown(Current()))[Param]; }
float FPianoSounds::Origin(int32 Param) const { return Read(Shown(Current(), false))[Param]; }

void FPianoSounds::Set(int32 Param, float Value)
{
	felt::Sound Sound = Read(Shown(Current()));
	Sound.set(Param, Value);
	Sound[felt::Trim] = 0;
	auto& C = Write();
	if (C.Id.IsEmpty()) C.Id = TEXT("neutral");
	C.Own = ::Write(Sound);
}

void FPianoSounds::Undo() { Write().Own.Reset(); }

void FPianoSounds::DropOwn()
{
	if (Book.Pieces.Remove(Piece)) Touch();
}

void FPianoSounds::Suggest(const Interpretation::FStyle& Style)
{
	using namespace Interpretation;
	if (Style == Suggested) return;
	Suggested = Style;
	felt::Sound Sound;
	const std::pair<const char*, int> Same[] = {{"brightness", felt::Brightness}, {"hammer", felt::Hammers}, {"resonance", felt::Singing}, {"sympathy", felt::Resonance},
		{"damper", felt::Dampers}, {"noise", felt::Action}, {"width", felt::Width}};
	for (const auto& [Name, Param] : Same) Sound.set(Param, Style.V[FindKnob(Name)] / 100.f);
	// The old hall and microphones were levels. These are the nearest places.
	const float Hall = ToneValue(FindKnob("reverb"), Style.V[FindKnob("reverb")]) / 50.f, Far = Style.V[FindKnob("distance")] / 100.f;
	Sound.set(felt::RoomLevel, Hall == 1 ? 0.f : Hall <= 0 ? -36.f : 20 * FMath::LogX(10.f, Hall));
	if (Far != 0) Sound.set(felt::Distance, 4.2f * FMath::Pow(2.f, 1.6f * Far));
	Suggestion = ::Write(Sound);
}

const FPianoSound* FPianoSounds::OfRecording(const FString& File) const
{
	const FString Name = FPaths::GetBaseFilename(File);
	return All.FindByPredicate([&](const auto& S) { return !S.Recording.IsEmpty() && S.Recording.Equals(Name, ESearchCase::IgnoreCase); });
}

bool FPianoSounds::SaveAs(const FString& InName)
{
	const FString Name = InName.TrimStartAndEnd().Left(48);
	if (Name.IsEmpty()) return false;
	const FString Sound = Bare(Shown(Current()));
	if (auto* Old = Book.Mine.FindByPredicate([&](const auto& M) { return M.Name.Equals(Name, ESearchCase::IgnoreCase); })) Old->Sound = Sound;
	else Book.Mine.Add({Name, Sound});
	Collect();
	const auto* Kept = All.FindByPredicate([&](const auto& S) { return S.bMine && S.Name.Equals(Name, ESearchCase::IgnoreCase); });
	const FString Id = Kept->Id;
	Choose(Id);
	auto& C = Write();
	C.Second.Reset(); C.Mix = 0;
	return true;
}

bool FPianoSounds::Rename(const FString& Id, const FString& InName)
{
	const FString Name = InName.TrimStartAndEnd().Left(48), New = TEXT("mine:") + Name;
	auto* Mine = Book.Mine.FindByPredicate([&](const auto& M) { return TEXT("mine:") + M.Name == Id; });
	if (!Mine || Name.IsEmpty()) return false;
	if (Book.Mine.ContainsByPredicate([&](const auto& M) { return &M != Mine && M.Name.Equals(Name, ESearchCase::IgnoreCase); })) return false;
	Mine->Name = Name;
	const auto Move = [&](FSoundChoice& C) { if (C.Id == Id) C.Id = New; if (C.Second == Id) C.Second = New; };
	Move(Book.Everywhere);
	for (auto& Pair : Book.Pieces) Move(Pair.Value);
	Collect();
	Touch();
	return true;
}

void FPianoSounds::Remove(const FString& Id)
{
	// Whoever used it keeps what was heard.
	const auto Keep = [&](FSoundChoice& C)
	{
		if (C.Id != Id && C.Second != Id) return;
		const FString Sound = Bare(Text(C));
		C = FSoundChoice();
		C.Id = TEXT("neutral");
		C.Own = Sound;
	};
	Keep(Book.Everywhere);
	for (auto& Pair : Book.Pieces) Keep(Pair.Value);
	Book.Mine.RemoveAll([&](const auto& M) { return TEXT("mine:") + M.Name == Id; });
	Collect();
	Touch();
}

// --- Telling the instrument ------------------------------------------------------------------------------------------

FString FPianoSounds::Tell()
{
	const double Now = FPlatformTime::Seconds();
	// An open choice leaves the tone to the controllers of the style, as before there were sounds.
	const FString Sound = bNeutral || !Heard().IsChosen() ? FString(TEXT("1")) : Bare(Text(Heard()));
	if (Sound != Last) { Last = Sound; ChangedAt = Now; }
	if (const float* Known = Book.Trims.Find(Sound)) LastTrim = *Known;
	else if (!bWeighing && Now - ChangedAt > .35) Weigh(Sound);
	felt::Sound Full = Read(Sound);
	// Neutral itself is never touched. Everything else is brought to its loudness.
	if (!Full.neutral()) Full.set(felt::Trim, LastTrim);
	const FString Line = ::Write(Full);
	if (Line == Told) return FString();
	Told = Line;
	return TEXT("V ") + Line + TEXT("\n");
}

/** A second instrument plays a few bars that nobody hears, and says how loud they were. */
void FPianoSounds::Weigh(const FString& Sound)
{
	const FString Exe = VisionPaths::PianoHost();
	if (!FPaths::FileExists(Exe)) { Book.Trims.Add(Sound, 0.f); return; }
	bWeighing = true;
	Async(EAsyncExecution::Thread, [this, Exe, Sound, Here = TWeakPtr<bool>(Alive)]()
	{
		int32 Code = -1;
		FString Out, Error;
		FPlatformProcess::ExecProcess(*Exe, *FString::Printf(TEXT("--weigh \"%s\""), *Sound), &Code, &Out, &Error);
		AsyncTask(ENamedThreads::GameThread, [this, Here, Sound, Louder = Code == 0 ? FCString::Atof(*Out) : 0.f]()
		{
			if (!Here.IsValid()) return;
			bWeighing = false;
			Book.Trims.Add(Sound, FMath::Clamp(-Louder, -12.f, 12.f));
		});
	});
}
