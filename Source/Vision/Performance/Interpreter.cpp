#include "Performance/Interpreter.h"

#include "Async/Async.h"
#include "Dom/JsonObject.h"
#include "JsonObjectConverter.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Misc/SecureHash.h"
#include "PianoPreferences.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "VisionPaths.h"

namespace Music = Interpretation;

static std::string Plain(const FString& Text) { return std::string(TCHAR_TO_UTF8(*Text)); }
static FString Wide(const std::string& Text) { return FString(UTF8_TO_TCHAR(Text.c_str())); }

/** Offscreen tests keep to their own folder and see none of the player's settings. */
static bool IsTest() { return FParse::Param(FCommandLine::Get(), TEXT("RenderOffscreen")) || IsRunningCommandlet(); }

FString FInterpreter::Own()
{
	return VisionPaths::Data(IsTest() ? TEXT("Tests/Interpretation") : TEXT("Vision/Interpretation"));
}

/** Written beside the old file first, so that a crash never leaves half of one. */
static bool Store(const FString& Path, const FString& Text)
{
	auto& Files = IFileManager::Get();
	const FString Temp = Path + TEXT(".tmp");
	return Files.MakeDirectory(*FPaths::GetPath(Path), true) && FFileHelper::SaveStringToFile(Text, *Temp, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM)
		&& Files.Move(*Path, *Temp, true);
}

// --- Choices ----------------------------------------------------------------------------------------------------------

void FInterpretationChoice::Pack()
{
	Knobs.Reset();
	for (int32 k = 0; k < Music::KnobCount; ++k) Knobs.Add(UTF8_TO_TCHAR(Music::Knobs[k].Id), Style.V[k]);
}

void FInterpretationChoice::Unpack()
{
	Style = Music::FStyle();
	for (const auto& Pair : Knobs) if (const int k = Music::FindKnob(Plain(Pair.Key)); k >= 0) Style.V[k] = Pair.Value;
	Style.Tidy();
	Mix = FMath::Clamp(Mix, 0.f, 1.f);
	for (auto& Pair : Recordings) Pair.Value = FMath::Clamp(Pair.Value, 0.f, 1.f);
}

bool FInterpretationChoice::Same(const FInterpretationChoice& Other) const
{
	return Style == Other.Style && Recordings.OrderIndependentCompareEqual(Other.Recordings);
}

// --- Tools ------------------------------------------------------------------------------------------------------------

bool FPianoTool::IsAvailable()
{
	return !VisionPaths::ReaderPython().IsEmpty() && FPaths::FileExists(VisionPaths::App(TEXT("Tools/Performance/pages.py")));
}

TSharedPtr<FPianoTool, ESPMode::ThreadSafe> FPianoTool::Start(const FString& Title, const FString& Script, const FString& Arguments, FDone Done)
{
	if (!IsAvailable()) return nullptr;
	auto Tool = MakeShared<FPianoTool, ESPMode::ThreadSafe>();
	Tool->Title = Title;
	Async(EAsyncExecution::Thread, [Tool, Script, Arguments, Done = MoveTemp(Done)]()
	{
		const FString Folder = VisionPaths::App(TEXT("Tools/Performance"));
		void* Read = nullptr;
		void* Write = nullptr;
		int32 Code = -1;
		FString Text, Said;
		if (FPlatformProcess::CreatePipe(Read, Write))
		{
			FProcHandle Process = FPlatformProcess::CreateProc(*VisionPaths::ReaderPython(),
				*FString::Printf(TEXT("-u -X utf8 \"%s\" -progress %s"), *(Folder / Script), *Arguments), false, true, true, nullptr, -1, *Folder, Write);
			const auto Listen = [&]()
			{
				Text += FPlatformProcess::ReadPipe(Read);
				int32 End;
				while (Text.FindChar(TEXT('\n'), End))
				{
					const FString Line = Text.Left(End).TrimStartAndEnd();
					Text.RightChopInline(End + 1);
					FString Share, Step;
					if (Line.StartsWith(TEXT("@")) && Line.Mid(1).Split(TEXT("|"), &Share, &Step))
						AsyncTask(ENamedThreads::GameThread, [Tool, Step, Value = FMath::Clamp(FCString::Atof(*Share), 0.f, 1.f)]() { Tool->Step = Step; Tool->Share = Value; });
					else if (!Line.IsEmpty()) Said = (Said + TEXT("\n") + Line).Right(4000);
				}
			};
			while (Process.IsValid() && FPlatformProcess::IsProcRunning(Process))
			{
				Listen();
				if (IsEngineExitRequested() || Tool->bCancel) FPlatformProcess::TerminateProc(Process, true);
				FPlatformProcess::Sleep(.05f);
			}
			if (Process.IsValid())
			{
				Text += TEXT("\n");
				Listen();
				FPlatformProcess::GetProcReturnCode(Process, &Code);
				FPlatformProcess::CloseProc(Process);
			}
			FPlatformProcess::ClosePipe(Read, Write);
		}
		const bool bGood = Code == 0 && !Tool->bCancel;
		if (!bGood && !Tool->bCancel) UE_LOG(LogTemp, Warning, TEXT("[Vision] %s %s stopped with %d%s"), *Script, *Arguments, Code, *Said);
		AsyncTask(ENamedThreads::GameThread, [Tool, Done, bGood, Said]() { Done(bGood, Said); });
	});
	return Tool;
}

// --- Keeping ----------------------------------------------------------------------------------------------------------

void FInterpreter::Load()
{
	TArray<uint8> Bytes;
	// The trained model learned from recordings of pianists, so it is for the maintainer alone. The rules play without it.
	const FString Path = VisionPaths::Private(TEXT("Content/Performance/Interpretation.model"));
	if (!Path.IsEmpty() && FFileHelper::LoadFileToArray(Bytes, *Path))
	{
		auto Read = std::make_shared<Music::FModel>();
		if (Read->Read(std::vector<uint8_t>(Bytes.GetData(), Bytes.GetData() + Bytes.Num()))) Model = Read;
	}
	if (Model) UE_LOG(LogTemp, Display, TEXT("[Vision] Developer mode: private performance model loaded."));
	if (!Model && VisionPaths::bExperiments) UE_LOG(LogTemp, Warning, TEXT("[Vision] Private/Content/Performance/Interpretation.model is missing or damaged. Expressive playback uses its rules alone."));

	if (IsTest() && !FParse::Param(FCommandLine::Get(), TEXT("ProbeLoadStudio"))) { Book.bLockSeed = true; Book.Everywhere.Pack(); return; }
	for (const TCHAR* Name : {TEXT("Book.json"), TEXT("Book.json.bak")})
	{
		FString Text;
		FInterpretationBook Read;
		if (!FFileHelper::LoadFileToString(Text, *(Own() / Name)) || !FJsonObjectConverter::JsonObjectStringToUStruct(Text, &Read)) continue;
		Book = MoveTemp(Read);
		Book.Everywhere.Unpack();
		Book.Other.Unpack();
		for (auto& Pair : Book.Places) Pair.Value.Unpack();
		for (auto& Item : Book.Mine) Item.Choice.Unpack();
		if (!VisionPaths::bExperiments)
		{
			int32 Changed_ = Neutralise(Book.Everywhere);
			Neutralise(Book.Other);
			for (auto& Pair : Book.Places) Changed_ += Neutralise(Pair.Value);
			for (auto& Item : Book.Mine) Changed_ += Neutralise(Item.Choice);
			const auto Taken = [](const FString& Id) { return Id.StartsWith(TEXT("take:")); };
			Book.Favourites.RemoveAll(Taken);
			Book.Recent.RemoveAll(Taken);
			if (Changed_)
			{
				// The file as it was stays beside the new one, for the build that made it.
				const FString Kept = Own() / TEXT("Book.with-recordings.json");
				if (!FPaths::FileExists(Kept)) IFileManager::Get().Copy(*Kept, *(Own() / Name));
				Notice = TEXT("Some saved styles followed a recording. This Vision plays them in the Natural style.");
			}
		}
		return;
	}
	// The two sliders this replaces.
	FPianoStudio Old;
	Old.Load();
	Book.Everywhere.Style[Music::Strength] = FMath::Clamp(Old.Current.Expression * 100.f, 0.f, 200.f);
	Book.Everywhere.Style[Music::Freedom] = FMath::Clamp(Old.Current.Humanize * Book.Everywhere.Style[Music::Freedom], 0.f, 200.f);
}

bool FInterpreter::Neutralise(FInterpretationChoice& Choice)
{
	const auto Taken = [](const FString& Id) { return Id.StartsWith(TEXT("take:")); };
	if (!Taken(Choice.Preset) && !Taken(Choice.Second) && Choice.Recordings.IsEmpty()) return false;
	if (Taken(Choice.Second)) { Choice.Second.Reset(); Choice.Mix = 0.f; }
	if (Taken(Choice.Preset)) { Choice.Preset = TEXT("natural"); Choice.Second.Reset(); Choice.Mix = 0.f; }
	Choice.Recordings.Reset();
	// The player's own changes to the other controls are kept.
	for (const auto Knob : {Music::Learned, Music::Reference}) Choice.Style.V[Knob] = Music::Knobs[Knob].Default;
	return true;
}

bool FInterpreter::Save()
{
	SaveAt = 0;
	if (IsTest() && !FParse::Param(FCommandLine::Get(), TEXT("ProbeSaveStudio"))) return true;
	Book.Everywhere.Pack();
	Book.Other.Pack();
	for (auto& Pair : Book.Places) Pair.Value.Pack();
	for (auto& Item : Book.Mine) Item.Choice.Pack();
	FString Text, Old;
	if (!FJsonObjectConverter::UStructToJsonObjectString(Book, Text)) return false;
	const FString Path = Own() / TEXT("Book.json");
	FInterpretationBook Check;
	if (FFileHelper::LoadFileToString(Old, *Path) && FJsonObjectConverter::JsonObjectStringToUStruct(Old, &Check)) IFileManager::Get().Copy(*(Path + TEXT(".bak")), *Path);
	return Store(Path, Text);
}

void FInterpreter::Touch(bool bNewScore)
{
	SaveAt = FPlatformTime::Seconds() + .8;
	if (Changed) Changed(bNewScore);
}

// --- Score ------------------------------------------------------------------------------------------------------------

void FInterpreter::Close()
{
	if (Tool) Tool->Cancel();
	Tool.Reset();
	Source.Reset(); Key.Reset(); Problem.Reset();
	Map = {}; Edits = {};
	Recordings.Reset();
	bMap = bWantsMap = bTriedMap = false;
	FirstBar = Bars = FirstPage = Cut = Piece = Section = 0;
	Scope = EScope::Everywhere;
}

void FInterpreter::Open(const FString& InSource, int32 InFirstPage, int32 InCut, int32 InBars, bool bClock)
{
	Close();
	Source = InSource;
	FirstPage = InFirstPage; Cut = InCut; Bars = InBars;
	if (Source.IsEmpty()) return;
	Key = LexToString(FMD5Hash::HashFile(*Source));
	bWantsMap = bClock;
	FirstBar = Cut;
	ReadMap();
	ListRecordings();
}

void FInterpreter::ReadMap()
{
	Map = {}; Edits = {};
	bMap = false;
	if (!bWantsMap) return;
	FString Text, Release;
	const FString Reading = VisionPaths::Data(TEXT("PdfScores")) / Key + TEXT("_clock/release.txt");
	FFileHelper::LoadFileToString(Release, *Reading);
	if (!FFileHelper::LoadFileToString(Text, *(Home() / TEXT("scores") / Key + TEXT(".map"))) || !Map.Read(Plain(Text)) || Wide(Map.Release) != Release.TrimStartAndEnd())
	{
		Map = {};
		return;
	}
	bMap = true;
	Place();
	if (FirstBar + Bars > Map.Bars) { UE_LOG(LogTemp, Warning, TEXT("[Vision] The page signs count %d bars, the score ends at %d"), Map.Bars, FirstBar + Bars); Map = {}; bMap = false; return; }
	if (FFileHelper::LoadFileToString(Text, *(Own() / TEXT("Scores") / Key + TEXT(".edits"))) && Edits.Read(Plain(Text)))
		if (const int Lost = Edits.Apply(Map)) UE_LOG(LogTemp, Warning, TEXT("[Vision] %d corrections no longer fit this score"), Lost);
}

void FInterpreter::Place()
{
	FirstBar = Cut;
	if (FirstPage <= 1) return;
	for (const auto& S : Map.Systems) if (S.Page >= FirstPage) { FirstBar = S.Bar + Cut; return; }
}

void FInterpreter::PrepareMap()
{
	if (!NeedsMap() || bTriedMap || (Tool && Tool.IsValid())) return;
	bTriedMap = true;
	Tool = FPianoTool::Start(TEXT("Reading tempo, dynamics and phrasing"), TEXT("pages.py"), FString::Printf(TEXT("\"%s\""), *FPaths::ConvertRelativePathToFull(Source)),
		[this, For = Key](bool bGood, const FString&)
		{
			if (Key != For) return;
			Tool.Reset();
			if (!bGood) { Problem = TEXT("The markings on these pages could not be read. Playing from the notes alone."); return; }
			ReadMap();
			ListRecordings();
			Touch(true);
		});
}

void FInterpreter::SaveEdits() const
{
	const FString Path = Own() / TEXT("Scores") / Key + TEXT(".edits");
	Store(Path, Wide(Edits.Write()));
}

bool FInterpreter::Correct(ScoreMap::FEdit Edit)
{
	if (!bMap) return false;
	// Own settings are kept by where a piece begins, so they move with it.
	const int At = Map.PieceAt(Edit.Bar);
	const FString Old = At >= 0 ? PlaceKey(EScope::Piece, At, 0) : FString();
	const bool bMove = Edit.Kind == "move";
	const int To = Edit.ToBar;
	if (!Edits.Do(Map, MoveTemp(Edit))) return false;
	if (bMove)
		if (const FInterpretationChoice* Own_ = Book.Places.Find(Old))
		{
			const FInterpretationChoice Copy = *Own_;
			Book.Places.Remove(Old);
			Book.Places.Add(PlaceKey(EScope::Piece, Map.PieceAt(To), 0), Copy);
		}
	Piece = FMath::Clamp(Piece, 0, FMath::Max(0, int32(Map.Pieces.size()) - 1));
	Section = 0;
	SaveEdits();
	Touch(true);
	return true;
}

void FInterpreter::Undo()
{
	if (!bMap || Edits.List.empty()) return;
	auto Kept = Edits;
	Kept.List.pop_back();
	Edits = Kept;
	SaveEdits();
	ReadMap();
	Piece = FMath::Clamp(Piece, 0, FMath::Max(0, int32(Map.Pieces.size()) - 1));
	Section = 0;
	Touch(true);
}

TArray<int32> FInterpreter::Pieces() const
{
	TArray<int32> Out;
	for (int32 i = 0; i < int32(Map.Pieces.size()); ++i) if (Map.Pieces[i].End > FirstBar && Map.Pieces[i].Bar < FirstBar + Bars) Out.Add(i);
	return Out;
}

// --- Places -----------------------------------------------------------------------------------------------------------

FString FInterpreter::PlaceKey(EScope Where, int32 P, int32 S) const
{
	if (Where == EScope::Everywhere || Key.IsEmpty()) return FString();
	if (!bMap || P < 0 || P >= int32(Map.Pieces.size())) return Key;
	const auto& It = Map.Pieces[P];
	if (Where == EScope::Piece || S < 0 || S >= int32(It.Sections.size())) return Key + TEXT("/") + Wide(Map.Place(It.Bar));
	return Key + TEXT("/") + Wide(Map.Place(It.Sections[S].Bar)) + TEXT("/section");
}

const FInterpretationChoice& FInterpreter::Effective(EScope Where, int32 P, int32 S) const
{
	if (Where == EScope::Section) if (const auto* Found = Book.Places.Find(PlaceKey(Where, P, S))) return *Found;
	if (Where != EScope::Everywhere) if (const auto* Found = Book.Places.Find(PlaceKey(EScope::Piece, P, 0))) return *Found;
	return Book.Everywhere;
}

FInterpretationChoice& FInterpreter::Write()
{
	if (Scope == EScope::Everywhere || Key.IsEmpty()) return Book.Everywhere;
	const FString At = PlaceKey(Scope, Piece, Section);
	if (auto* Found = Book.Places.Find(At)) return *Found;
	const FInterpretationChoice Copy = Current();
	return Book.Places.Add(At, Copy);
}

void FInterpreter::DropOwn()
{
	if (Scope == EScope::Everywhere) return;
	if (Book.Places.Remove(PlaceKey(Scope, Piece, Section))) Touch();
}

// --- Presets ----------------------------------------------------------------------------------------------------------

TArray<FInterpreter::FListed> FInterpreter::Presets() const
{
	TArray<FListed> Out;
	for (const auto& P : Music::Factory()) Out.Add({UTF8_TO_TCHAR(P.Id), UTF8_TO_TCHAR(P.Name), UTF8_TO_TCHAR(P.Note)});
	for (const auto& P : Book.Mine) Out.Add({TEXT("mine:") + P.Name, P.Name, TEXT("Yours"), true});
	for (const auto& R : Recordings)
		if (R.Profile) Out.Add({TEXT("take:") + R.Id, TEXT("After ") + R.Name, R.bHere ? R.Piece : TEXT("The manner, from other music"), false, true});
	return Out;
}

FString FInterpreter::NameOf(const FString& Id) const
{
	for (const auto& P : Presets()) if (P.Id == Id) return P.Name;
	return Id.StartsWith(TEXT("take:")) ? TEXT("A recording") : TEXT("Natural");
}

bool FInterpreter::Resolve(const FString& Id, FInterpretationChoice& Out) const
{
	Out = FInterpretationChoice();
	Out.Preset = Id;
	if (Id.StartsWith(TEXT("mine:")))
	{
		for (const auto& P : Book.Mine) if (P.Name == Id.Mid(5)) { Out = P.Choice; Out.Preset = Id; Out.Second.Reset(); Out.Mix = 0; return true; }
		return false;
	}
	if (Id.StartsWith(TEXT("take:")))
	{
		const auto* R = Find(Id.Mid(5));
		if (!R || !R->Profile) return false;
		Out.Recordings.Add(R->Id, 1.f);
		Out.Style[Music::Learned] = 120;
		// Only where this very music was recorded can the detail be followed.
		Out.Style[Music::Reference] = R->bHere ? 75 : 0;
		return true;
	}
	const auto* P = Music::FindPreset(Plain(Id));
	if (P) Out.Style = P->Style;
	return P != nullptr;
}

/** Two choices as one, recordings included. */
static FInterpretationChoice Mixed(const FInterpretationChoice& A, const FInterpretationChoice& B, float Mix)
{
	FInterpretationChoice Out = A;
	Out.Style = Interpretation::Blend(A.Style, B.Style, Mix);
	for (auto& Pair : Out.Recordings) Pair.Value *= 1 - Mix;
	for (const auto& Pair : B.Recordings) Out.Recordings.FindOrAdd(Pair.Key) += Pair.Value * Mix;
	for (auto It = Out.Recordings.CreateIterator(); It; ++It) if (It->Value < .01f) It.RemoveCurrent();
	return Out;
}

Music::FStyle FInterpreter::Origin(const FInterpretationChoice& Choice) const
{
	FInterpretationChoice A, B;
	if (!Resolve(Choice.Preset, A)) return Music::FStyle();
	return Choice.Second.IsEmpty() || !Resolve(Choice.Second, B) ? A.Style : Interpretation::Blend(A.Style, B.Style, Choice.Mix);
}

void FInterpreter::Remember(const FString& Id)
{
	Book.Recent.Remove(Id);
	Book.Recent.Insert(Id, 0);
	Book.Recent.SetNum(FMath::Min(Book.Recent.Num(), 6));
}

void FInterpreter::Choose(const FString& Id)
{
	FInterpretationChoice New;
	if (!Resolve(Id, New)) return;
	Write() = New;
	Remember(Id);
	Touch();
}

void FInterpreter::Blend(const FString& Second, float Mix)
{
	auto& Into = Write();
	FInterpretationChoice A, B;
	if (!Resolve(Into.Preset, A)) { Into.Preset = TEXT("natural"); Resolve(Into.Preset, A); }
	const FString First = Into.Preset;
	if (Second.IsEmpty() || !Resolve(Second, B)) { Into = A; Into.Preset = First; }
	else
	{
		Into = Mixed(A, B, Mix);
		Into.Preset = First; Into.Second = Second; Into.Mix = Mix;
	}
	Touch();
}

void FInterpreter::Set(int32 Knob, float Value)
{
	const auto& K = Music::Knobs[Knob];
	Value = FMath::Clamp(FMath::GridSnap(Value - K.Min, K.Step) + K.Min, K.Min, K.Max);
	if (Current().Style.V[Knob] == Value) return;
	Write().Style.V[Knob] = Value;
	Touch();
}

void FInterpreter::Reset(int32 Knob) { Set(Knob, Origin(Current()).V[Knob]); }

void FInterpreter::ResetAll()
{
	auto& Into = Write();
	Into.Style = Origin(Into);
	Touch();
}

void FInterpreter::UseRecording(const FString& Id, float Weight)
{
	auto& Into = Write();
	const bool bFirst = Into.Recordings.IsEmpty();
	if (Weight <= 0) Into.Recordings.Remove(Id); else Into.Recordings.Add(Id, FMath::Min(Weight, 1.f));
	// Choosing a recording of this very music means wanting to hear it.
	const auto* R = Find(Id);
	if (bFirst && Weight > 0 && R && R->bHere && Into.Style[Music::Reference] < 1) Into.Style[Music::Reference] = 60;
	Touch();
}

void FInterpreter::SwapSides()
{
	auto& Into = Write();
	if (!Book.bHasOther) { Book.Other = Into; Book.bHasOther = true; }
	Swap(Into, Book.Other);
	Book.bOnB = !Book.bOnB;
	Touch();
}

void FInterpreter::CopyToOther()
{
	Book.Other = Current();
	Book.bHasOther = true;
	SaveAt = FPlatformTime::Seconds() + .8;
}

bool FInterpreter::SaveAs(const FString& InName)
{
	const FString Name = InName.TrimStartAndEnd().Left(40);
	if (Name.IsEmpty()) return false;
	FNamedInterpretation* Found = Book.Mine.FindByPredicate([&](const auto& P) { return P.Name.Equals(Name, ESearchCase::IgnoreCase); });
	if (!Found) { Found = &Book.Mine.AddDefaulted_GetRef(); Found->Name = Name; }
	auto& Into = Write();
	Found->Choice = Into;
	Into.Preset = TEXT("mine:") + Found->Name;
	Into.Second.Reset(); Into.Mix = 0;
	Remember(Into.Preset);
	Touch();
	return true;
}

bool FInterpreter::Rename(const FString& Id, const FString& InName)
{
	const FString Name = InName.TrimStartAndEnd().Left(40), Old = Id.Mid(5);
	if (Name.IsEmpty() || Book.Mine.ContainsByPredicate([&](const auto& P) { return P.Name.Equals(Name, ESearchCase::IgnoreCase) && P.Name != Old; })) return false;
	auto* Found = Book.Mine.FindByPredicate([&](const auto& P) { return P.Name == Old; });
	if (!Found) return false;
	Found->Name = Name;
	const FString New = TEXT("mine:") + Name;
	const auto Follow = [&](FString& At) { if (At == Id) At = New; };
	const auto Both = [&](FInterpretationChoice& C) { Follow(C.Preset); Follow(C.Second); };
	Both(Book.Everywhere); Both(Book.Other);
	for (auto& Pair : Book.Places) Both(Pair.Value);
	for (auto& At : Book.Favourites) Follow(At);
	for (auto& At : Book.Recent) Follow(At);
	SaveAt = FPlatformTime::Seconds() + .8;
	return true;
}

void FInterpreter::Remove(const FString& Id)
{
	Book.Mine.RemoveAll([&](const auto& P) { return P.Name == Id.Mid(5); });
	Book.Favourites.Remove(Id);
	Book.Recent.Remove(Id);
	SaveAt = FPlatformTime::Seconds() + .8;
}

void FInterpreter::ToggleFavourite(const FString& Id)
{
	if (!Book.Favourites.Remove(Id)) Book.Favourites.Add(Id);
	SaveAt = FPlatformTime::Seconds() + .8;
}

bool FInterpreter::Export(const FString& Path) const
{
	FNamedInterpretation Item;
	Item.Name = FPaths::GetBaseFilename(Path);
	Item.Choice = Current();
	Item.Choice.Pack();
	FString Text;
	return FJsonObjectConverter::UStructToJsonObjectString(Item, Text) && Store(Path, Text);
}

FString FInterpreter::Import(const FString& Path)
{
	FString Text;
	FNamedInterpretation Item;
	if (!FFileHelper::LoadFileToString(Text, *Path) || !FJsonObjectConverter::JsonObjectStringToUStruct(Text, &Item) || Item.Choice.Knobs.IsEmpty()) return FString();
	int32 Known = 0;
	for (const auto& Pair : Item.Choice.Knobs) Known += Music::FindKnob(Plain(Pair.Key)) >= 0;
	if (!Known) return FString();
	Item.Choice.Unpack();
	Item.Name = (Item.Name.IsEmpty() ? FPaths::GetBaseFilename(Path) : Item.Name).TrimStartAndEnd().Left(40);
	FString Name = Item.Name;
	for (int32 n = 2; Book.Mine.ContainsByPredicate([&](const auto& P) { return P.Name.Equals(Name, ESearchCase::IgnoreCase); }); ++n) Name = FString::Printf(TEXT("%s %d"), *Item.Name, n);
	Item.Name = Name;
	Book.Mine.Add(Item);
	SaveAt = FPlatformTime::Seconds() + .8;
	return TEXT("mine:") + Name;
}

// --- Recordings -------------------------------------------------------------------------------------------------------

const FStudiedRecording* FInterpreter::Find(const FString& Id) const
{
	return Recordings.FindByPredicate([&](const auto& R) { return R.Id == Id; });
}

/** The name at the end of a file such as "op10no4name". */
static FString Pianist(const FString& File)
{
	const FString Name = FPaths::GetBaseFilename(File);
	int32 At = Name.Len();
	while (At > 0 && !FChar::IsDigit(Name[At-1])) --At;
	FString Tail = Name.Mid(At).TrimStartAndEnd().Replace(TEXT("_"), TEXT(" ")).TrimStartAndEnd();
	if (Tail.Len() < 3) Tail = Name;
	return Tail.Left(1).ToUpper() + Tail.Mid(1);
}

void FInterpreter::ListRecordings()
{
	Recordings.Reset();
	if (!VisionPaths::bExperiments) return;
	TMap<FString, Music::FProfilePtr> Studied;
	TArray<FString> Files;
	const FString Profiles = Home() / TEXT("profiles"), Matches = Home() / TEXT("matches");
	IFileManager::Get().FindFiles(Files, *(Profiles / TEXT("*.pvp")), true, false);
	for (const FString& File : Files)
	{
		FString Text;
		auto Read = std::make_shared<Music::FProfile>();
		if (FFileHelper::LoadFileToString(Text, *(Profiles / File)) && Read->Read(Plain(Text)))
		{
			// A score that has been read anew counts its bars differently. The manner stays, the places are out of date until it is heard again.
			FString Release;
			if (!Read->Reading.empty() && FFileHelper::LoadFileToString(Release, *(VisionPaths::Data(TEXT("PdfScores")) / Wide(Read->Score) + TEXT("_clock/release.txt"))) && Release.TrimStartAndEnd() != Wide(Read->Reading))
			{
				Read->Curve.clear(); Read->Notes.clear(); Read->Feet.clear(); Read->Sound.clear();
			}
			// One recording may have been studied against two editions of the same piece.
			auto& Into = Studied.FindOrAdd(Wide(Read->Id));
			if (!Into || Wide(Read->Score) == Key) Into = Read;
		}
	}
	Files.Reset();
	IFileManager::Get().FindFiles(Files, *(Matches / TEXT("*.json")), true, false);
	for (const FString& File : Files)
	{
		FString Text;
		TSharedPtr<FJsonObject> Json;
		if (!FFileHelper::LoadFileToString(Text, *(Matches / File)) || !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Json) || !Json) continue;
		auto& R = Recordings.AddDefaulted_GetRef();
		R.Id = Json->GetStringField(TEXT("id"));
		R.File = Json->GetStringField(TEXT("audio"));
		if (!Json->TryGetStringField(TEXT("who"), R.Name)) R.Name = Pianist(R.File);
		double Sure = 0;
		Json->TryGetNumberField(TEXT("confidence"), Sure);
		Json->TryGetBoolField(TEXT("confirmed"), R.bConfirmed);
		R.Confidence = R.bConfirmed ? 1.f : float(Sure);
		FString Score;
		Json->TryGetStringField(TEXT("score"), Score);
		const TArray<TSharedPtr<FJsonValue>>* List = nullptr;
		if (Json->TryGetArrayField(TEXT("pieces"), List) && List->Num()) R.Piece = (*List)[0]->AsObject()->GetStringField(TEXT("title"));
		if (Json->TryGetArrayField(TEXT("bars"), List) && List->Num() > 1) { R.First = int32((*List)[0]->AsNumber()); R.End = int32((*List)[1]->AsNumber()); }
		if (Json->TryGetArrayField(TEXT("alternatives"), List))
			for (const auto& Value : *List)
			{
				const auto Other = Value->AsObject();
				const TArray<TSharedPtr<FJsonValue>>* Names = nullptr;
				FString Name = Other->GetStringField(TEXT("source"));
				if (Other->TryGetArrayField(TEXT("pieces"), Names) && Names->Num() && (*Names)[0]->Type == EJson::String) Name += TEXT(", ") + (*Names)[0]->AsString();
				R.Others.Add(Name);
			}
		if (const auto* Found = Studied.Find(R.Id))
		{
			R.Profile = *Found;
			auto Bare = std::make_shared<Music::FProfile>(**Found);
			Bare->Curve.clear(); Bare->Notes.clear(); Bare->Feet.clear();
			R.Manner = Bare;
			if (Wide((*Found)->Score) == Key && Score != Key) { Score = Key; R.First = (*Found)->FirstBar(); R.End = (*Found)->LastBar() + 1; }
		}
		R.bHere = Score == Key && (Bars == 0 || (R.End > FirstBar && R.First < FirstBar + Bars));
	}
	Recordings.StableSort([](const auto& A, const auto& B) { return A.bHere != B.bHere ? A.bHere : A.bHere && A.First != B.First ? A.First < B.First : A.Name < B.Name; });
}

void FInterpreter::Study(const TArray<FString>& Files, int32 InPiece)
{
	if (!VisionPaths::bExperiments || Tool || Files.IsEmpty() || Source.IsEmpty() || !bMap) return;
	Problem.Reset();
	FString Arguments = FString::Printf(TEXT("-score=\"%s\""), *FPaths::ConvertRelativePathToFull(Source));
	if (InPiece >= 0 && InPiece < int32(Map.Pieces.size())) Arguments += FString::Printf(TEXT(" -bars=%d-%d"), Map.Pieces[InPiece].Bar, Map.Pieces[InPiece].End);
	for (const FString& File : Files) Arguments += FString::Printf(TEXT(" \"%s\""), *FPaths::ConvertRelativePathToFull(File));
	Tool = FPianoTool::Start(Files.Num() == 1 ? TEXT("Listening to ") + FPaths::GetCleanFilename(Files[0]) : FString::Printf(TEXT("Listening to %d recordings"), Files.Num()),
		TEXT("study.py"), Arguments, [this, For = Key](bool bGood, const FString& Said)
		{
			if (Key != For) return;
			Tool.Reset();
			if (!bGood) Problem = TEXT("The recording could not be studied. Saved/Logs/Vision.log says why.");
			else
			{
				TArray<FString> Lines;
				Said.ParseIntoArrayLines(Lines);
				Problem = Lines.IsEmpty() ? FString() : Lines.Last();
			}
			ListRecordings();
			Touch();
		});
	if (!Tool) Problem = TEXT("The listening tools are not set up on this computer.");
}

void FInterpreter::Confirm(const FString& Id)
{
	const FString Path = Home() / TEXT("matches") / Id + TEXT(".json");
	FString Text;
	TSharedPtr<FJsonObject> Json;
	if (!FFileHelper::LoadFileToString(Text, *Path) || !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Json) || !Json) return;
	Json->SetBoolField(TEXT("confirmed"), true);
	FString Out;
	if (FJsonSerializer::Serialize(Json.ToSharedRef(), TJsonWriterFactory<>::Create(&Out)) && Store(Path, Out))
		for (auto& R : Recordings) if (R.Id == Id) { R.bConfirmed = true; R.Confidence = 1; }
}

// --- Performing -------------------------------------------------------------------------------------------------------

Music::FAnalysisPtr FInterpreter::Study(const Performer::FScore& Score, const TArray<FRecordedEvent>& Midi, const std::vector<Performer::FBeatPoint>& Clock, double BPM,
	const ScoreMap::FMap* InMap, int32 First)
{
	if (Midi.IsEmpty())
	{
		// Bows and breath want another kind of performer.
		for (int Program : Score.Programs) if (!Performer::IsKeyboard(Program)) return nullptr;
		return Score.Notes.empty() ? nullptr : Interpretation::Analyse(Score, InMap, First);
	}
	std::vector<Performer::FEvent> Events;
	Events.reserve(Midi.Num());
	for (int32 i = 0; i < Midi.Num(); ++i)
	{
		const auto& E = Midi[i];
		if (E.Status == 0xC0 && E.Channel != 9 && !Performer::IsKeyboard(E.MidiNote)) return nullptr;
		Performer::FEvent Out;
		Out.Time = E.TimestampSeconds;
		Out.Status = uint8_t((E.Status ? E.Status : E.bIsNoteOn && E.Velocity > 0 ? 0x90 : 0x80) | E.Channel);
		Out.Data1 = uint8_t(E.MidiNote); Out.Data2 = uint8_t(E.Velocity); Out.Note = i;
		Events.push_back(Out);
	}
	return Interpretation::Analyse(Events, Clock.size() > 1 ? Clock : std::vector<Performer::FBeatPoint>{{0, 0}, {60 / FMath::Max(1., BPM), 1}}, &Score);
}

std::vector<Music::FPick> FInterpreter::Picks(const FInterpretationChoice& Choice) const
{
	std::vector<Music::FPick> Out;
	for (const auto& Pair : Choice.Recordings)
		if (const auto* R = Find(Pair.Key); R && R->Profile) Out.push_back({Wide(R->Profile->Score) == Key && bMap ? R->Profile : R->Manner, Pair.Value});
	return Out;
}

std::vector<Music::FRegion> FInterpreter::Regions(const Music::FAnalysis& Score) const
{
	std::vector<Music::FRegion> Out;
	const auto Add = [&](double From, double To, const FInterpretationChoice& Choice)
	{
		Music::FRegion R;
		R.Start = From; R.End = To; R.Style = Choice.Style; R.Profiles = Picks(Choice);
		Out.push_back(std::move(R));
	};
	Add(0, 1e18, !bMap ? Effective(EScope::Piece, 0, 0) : Book.Everywhere);
	const auto& Lines = Score.Text.Score.Bars;
	const auto Beat = [&](int32 Bar) { const int32 i = Bar - FirstBar, At = Score.VisitOf(i); return i <= 0 || Lines.empty() ? 0. : At >= 0 ? Lines[At].Beat : 1e18; };
	for (int32 i : Pieces())
	{
		const auto& P = Map.Pieces[i];
		if (HasOwn(EScope::Piece, i)) Add(Beat(P.Bar), Beat(P.End), Effective(EScope::Piece, i, 0));
		for (int32 s = 0; s < int32(P.Sections.size()); ++s)
			if (P.Sections[s].End > FirstBar && P.Sections[s].Bar < FirstBar + Bars && HasOwn(EScope::Section, i, s)) Add(Beat(P.Sections[s].Bar), Beat(P.Sections[s].End), Effective(EScope::Section, i, s));
	}
	return Out;
}

FPlaybackPlan FInterpreter::Play(const Music::FAnalysis& Analysis, const std::vector<Music::FRegion>& Regions, const Music::FModel* Model, uint32 Seed, const Performer::FScore& Score, const TArray<FRecordedEvent>& Midi)
{
	const Music::FPerformance Played = Interpretation::Perform(Analysis, Regions, Model, Seed);
	FPlaybackPlan Plan;
	Plan.Clock = Played.Clock;
	Plan.Beats.assign(Midi.IsEmpty() ? Score.Notes.size() : size_t(Midi.Num()), 0.);
	const auto Written = [&](const Music::FNoteInfo& N) { if (N.Id >= 0 && N.Id < int(Plan.Beats.size())) Plan.Beats[N.Id] = N.Beat; };
	for (const auto& N : Analysis.Notes) Written(N);
	for (const auto& N : Analysis.Graces) Written(N);
	Plan.Events.Reserve(int32(Played.Events.size()));
	for (const auto& Event : Played.Events)
	{
		auto& E = Plan.Events.AddDefaulted_GetRef();
		E.TimestampSeconds = Event.Time;
		E.MidiNote = Event.Data1;
		E.Velocity = Event.Data2;
		E.bIsNoteOn = Event.IsOn();
		E.Channel = Event.Status & 0x0F;
		E.Status = Event.IsOn() || Event.IsOff() ? 0 : Event.Status & 0xF0;
		E.Source = Event.Note;
		if (Event.Note >= 0) E.Hand = Midi.IsEmpty() ? Score.Notes[Event.Note].Hand : Midi[Event.Note].Hand;
	}
	return Plan;
}

Performer::FOptions FInterpreter::Simple() const
{
	Performer::FOptions Options;
	const auto& Style = Effective(EScope::Piece, 0, 0).Style;
	Options.Expression = FMath::Clamp(Style[Music::Strength] / 100, 0.f, 2.f);
	Options.Humanize = FMath::Clamp(Style[Music::Strength] / 100 * (100 - Style[Music::Precision]) / 40, 0.f, 1.f);
	Options.Seed = uint32(Book.Seed);
	return Options;
}
