#include "Parsing/ScoreSection.h"

#include "JsonObjectConverter.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "Parsing/SheetMusicParser.h"
#include "VisionPaths.h"

#include <algorithm>
#include <vector>

bool FScoreSection::IsPdf() const
{
	return FPaths::GetExtension(Source).Equals(TEXT("pdf"), ESearchCase::IgnoreCase);
}

FString FScoreSection::GetName() const
{
	return Title.IsEmpty() ? FPaths::GetBaseFilename(Source).Replace(TEXT("_"), TEXT(" ")) : Title;
}

FString FScoreSection::Describe() const
{
	const FString File = FPaths::GetBaseFilename(Source);
	const int32 First = IsPdf() ? FirstPage : FirstBar, Last = IsPdf() ? LastPage : LastBar;
	const TCHAR* Unit = IsPdf() ? TEXT("page") : TEXT("bar");
	if (First <= 0 && Last <= 0) return File;
	if (Last <= 0) return FString::Printf(TEXT("%s, from %s %d"), *File, Unit, First);
	if (FMath::Max(First, 1) == Last) return FString::Printf(TEXT("%s, %s %d"), *File, Unit, Last);
	return FString::Printf(TEXT("%s, %ss %d-%d"), *File, Unit, FMath::Max(First, 1), Last);
}

void FScoreSection::MakeWhole()
{
	FirstPage = LastPage = FirstBar = LastBar = 0;
	StartAt = 0.f;
	EndAt = 1.f;
}

bool FScoreSection::PrepareSave(const FScoreSection& Draft, int32 Editing, int32 PdfPages,
	const TArray<FScoreSection>& Sheets, TArray<FScoreSection>& Next, int32& SavedIndex, FString& SaveProblem)
{
	SaveProblem.Reset();
	SavedIndex = INDEX_NONE;
	FScoreSection Section = Draft;
	Section.Title.TrimStartAndEndInline();
	if (Section.Source.IsEmpty() || !FPaths::FileExists(Section.Source))
		SaveProblem = TEXT("Choose a score file that is available on this computer.");
	else if (Section.IsPdf() && (Section.FirstPage != 0 || Section.LastPage != 0)
		&& (Section.FirstPage <= 0 || Section.LastPage < Section.FirstPage || (PdfPages > 0 && Section.LastPage > PdfPages)))
		SaveProblem = TEXT("Choose a valid first and last page, or choose Whole score.");
	else if (Section.IsPdf() && (!FMath::IsFinite(Section.StartAt) || !FMath::IsFinite(Section.EndAt)
		|| Section.StartAt < 0.f || Section.EndAt > 1.f || (Section.FirstPage == Section.LastPage && Section.StartAt >= Section.EndAt)))
		SaveProblem = TEXT("The start and end cuts must enclose part of the page.");
	else if (!Section.IsPdf() && (Section.FirstBar < 0 || Section.LastBar < 0 || (Section.LastBar > 0 && Section.LastBar < Section.FirstBar)))
		SaveProblem = TEXT("Choose a valid bar range, or choose Whole score.");
	if (!SaveProblem.IsEmpty()) return false;
	if (Section.Title.IsEmpty()) Section.Title = Section.Describe();
	if (Section.FirstPage == 0 && Section.LastPage == 0 && Section.FirstBar == 0 && Section.LastBar == 0) Section.MakeWhole();
	const int32 Same = Sheets.IndexOfByPredicate([&Section](const FScoreSection& Sheet)
	{
		return FPaths::IsSamePath(Sheet.Source, Section.Source) && Sheet.Title.Equals(Section.Title, ESearchCase::IgnoreCase);
	});
	if (Same != INDEX_NONE && Same != Editing)
	{
		const FScoreSection& Existing = Sheets[Same];
		const bool bSameRange = Existing.FirstPage == Section.FirstPage && Existing.LastPage == Section.LastPage
			&& Existing.FirstBar == Section.FirstBar && Existing.LastBar == Section.LastBar
			&& FMath::IsNearlyEqual(Existing.StartAt, Section.StartAt) && FMath::IsNearlyEqual(Existing.EndAt, Section.EndAt);
		if (Sheets.IsValidIndex(Editing) || !bSameRange || !Existing.Folder.Equals(Section.Folder, ESearchCase::IgnoreCase))
		{
			SaveProblem = TEXT("This file already has a saved score with that title. Choose a different title or edit the existing score.");
			return false;
		}
	}
	Next = Sheets;
	if (Next.IsValidIndex(Editing)) SavedIndex = Editing;
	else if (Same != INDEX_NONE) SavedIndex = Same;
	else SavedIndex = Next.AddDefaulted();
	Next[SavedIndex] = MoveTemp(Section);
	return true;
}

static FString LibraryPath()
{
#if !UE_BUILD_SHIPPING
	// Tests keep their own library.
	FString Other;
	if (FParse::Value(FCommandLine::Get(), TEXT("VirtualSheets="), Other)) return Other;
#endif
	return VisionPaths::Data(TEXT("VirtualSheets.json"));
}

bool FScoreSection::NormalizeFolder(const FString& Input, FString& Result)
{
	Result.Reset();
	const FString Path = Input.TrimStartAndEnd().Replace(TEXT("\\"), TEXT("/"));
	if (Path.IsEmpty()) return true;
	if (Path.Len() > 240 || Path.StartsWith(TEXT("/")) || Path.EndsWith(TEXT("/"))) return false;
	TArray<FString> Parts;
	Path.ParseIntoArray(Parts, TEXT("/"), false);
	for (FString Part : Parts)
	{
		Part.TrimStartAndEndInline();
		if (Part.IsEmpty() || Part == TEXT(".") || Part == TEXT("..") || Part.Len() > 64)
		{
			Result.Reset();
			return false;
		}
		for (const TCHAR C : Part)
			if (C < 32 || C == 127)
			{
				Result.Reset();
				return false;
			}
		if (!Result.IsEmpty()) Result += TEXT("/");
		Result += Part;
	}
	return !Result.IsEmpty();
}

bool FScoreSection::IsInFolder(const FString& Folder, const FString& Parent)
{
	if (Parent.IsEmpty()) return Folder.IsEmpty();
	return Folder.Equals(Parent, ESearchCase::IgnoreCase)
		|| Folder.StartsWith(Parent + TEXT("/"), ESearchCase::IgnoreCase);
}

FString FScoreSection::EnsureFolder(TArray<FString>& Folders, const FString& Path)
{
	FString Normal;
	if (!NormalizeFolder(Path, Normal) || Normal.IsEmpty()) return FString();
	TArray<FString> Parts;
	Normal.ParseIntoArray(Parts, TEXT("/"));
	FString Canonical;
	for (const FString& Part : Parts)
	{
		if (!Canonical.IsEmpty()) Canonical += TEXT("/");
		Canonical += Part;
		if (const FString* Existing = Folders.FindByPredicate([&](const FString& Folder)
			{ return Folder.Equals(Canonical, ESearchCase::IgnoreCase); }))
			Canonical = *Existing;
		else Folders.Add(Canonical);
	}
	return Canonical;
}

void FScoreSection::LoadScoreLibrary(TArray<FScoreSection>& Sheets, TArray<FString>& Folders, const FString& TestPath)
{
	const FString Path = TestPath.IsEmpty() ? LibraryPath() : TestPath;
	Sheets.Reset();
	Folders.Reset();
	TArray<FScoreSection> Entries;
	FString Text;
	if (!FFileHelper::LoadFileToString(Text, *Path)) return;
	if (!FJsonObjectConverter::JsonArrayStringToUStruct(Text, &Entries))
	{
		// The next save would replace it, so keep what is there.
		const FString Kept = Path + TEXT(".unreadable");
		IFileManager::Get().Move(*Kept, *Path);
		UE_LOG(LogTemp, Warning, TEXT("Could not read the virtual sheets. The file is now %s"), *Kept);
		return;
	}

	// A folder is represented by a record with no Source. Older library files
	// contain only sheets; the new Folder field defaults to unfiled.
	for (const FScoreSection& Entry : Entries)
		if (Entry.Source.IsEmpty() && !Entry.Folder.IsEmpty()) EnsureFolder(Folders, Entry.Folder);
	for (FScoreSection& Entry : Entries)
	{
		if (Entry.Source.IsEmpty()) continue;
		Entry.Folder = EnsureFolder(Folders, Entry.Folder);
		Sheets.Add(MoveTemp(Entry));
	}
}

TArray<FScoreSection> FScoreSection::LoadAll()
{
	TArray<FScoreSection> Sheets;
	TArray<FString> Folders;
	LoadScoreLibrary(Sheets, Folders);
	return Sheets;
}

bool FScoreSection::SaveAll(const TArray<FScoreSection>& Sheets)
{
	TArray<FScoreSection> Previous;
	TArray<FString> Folders;
	LoadScoreLibrary(Previous, Folders);
	return SaveLibrary(Sheets, Folders);
}

bool FScoreSection::SaveLibrary(const TArray<FScoreSection>& Sheets, const TArray<FString>& Folders, const FString& TestPath)
{
	const FString Path = TestPath.IsEmpty() ? LibraryPath() : TestPath;
	TArray<TSharedPtr<FJsonValue>> Values;
	TArray<FString> AllFolders;
	for (const FString& Folder : Folders) EnsureFolder(AllFolders, Folder);
	const auto Add = [&Values](const FScoreSection& Entry)
	{
		const TSharedPtr<FJsonObject> Object = FJsonObjectConverter::UStructToJsonObject(Entry);
		if (!Object) return false;
		Values.Add(MakeShared<FJsonValueObject>(Object));
		return true;
	};
	for (FScoreSection Sheet : Sheets)
	{
		if (Sheet.Source.IsEmpty()) continue;
		FString Normal;
		if (!NormalizeFolder(Sheet.Folder, Normal)) return false;
		Sheet.Folder = EnsureFolder(AllFolders, Normal);
		if (!Add(Sheet)) return false;
	}
	for (const FString& Folder : AllFolders)
	{
		FScoreSection Marker;
		Marker.Folder = Folder;
		if (!Add(Marker)) return false;
	}
	FString Text;
	const TSharedRef<TJsonWriter<>> Writer = TJsonWriterFactory<>::Create(&Text);
	if (!FJsonSerializer::Serialize(Values, Writer)) return false;
	// Written beside the old file first, so a crash cannot leave half a library.
	const FString Partial = Path + TEXT(".partial");
	return FFileHelper::SaveStringToFile(Text, *Partial, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM)
		&& IFileManager::Get().Move(*Path, *Partial);
}

namespace
{
constexpr double Close = 1e-3;

double TimeAt(const std::vector<Performer::FBeatPoint>& Clock, double Beat)
{
	size_t i = 1;
	while (i + 1 < Clock.size() && Clock[i].Beat <= Beat) ++i;
	const Performer::FBeatPoint& A = Clock[i - 1];
	const Performer::FBeatPoint& B = Clock[i];
	return A.Time + (Beat - A.Beat) * (B.Time - A.Time) / FMath::Max(1e-9, B.Beat - A.Beat);
}

/** Move what lies in the range. What was in force before it starts the section, one per key. */
template <class T, class FKeyOf>
void CutMarks(std::vector<T>& Marks, double Start, double End, FKeyOf KeyOf)
{
	std::vector<T> Before, Kept;
	for (T Mark : Marks)
	{
		if (Mark.Beat >= End - Close) continue;
		if (Mark.Beat > Start + Close)
		{
			Mark.Beat -= Start;
			Kept.push_back(Mark);
			continue;
		}
		Mark.Beat = 0;
		const auto Same = std::find_if(Before.begin(), Before.end(), [&](const T& Other) { return KeyOf(Other) == KeyOf(Mark); });
		if (Same == Before.end()) Before.push_back(Mark);
		else *Same = Mark;
	}
	Marks = MoveTemp(Before);
	Marks.insert(Marks.end(), Kept.begin(), Kept.end());
}

void CutPerformance(FParsedScore& Score, double Start, double End, bool bToTheEnd)
{
	const double From = TimeAt(Score.MidiClock, Start), To = bToTheEnd ? 1e12 : TimeAt(Score.MidiClock, End);
	const auto KeyOf = [](const FRecordedEvent& Ev)
	{
		return (Ev.Channel << 16) | (Ev.Status << 8) | (Ev.Status == 0 || Ev.Status == 0xB0 ? Ev.MidiNote : 0);
	};
	TArray<FRecordedEvent> Setup, Kept;
	TMap<int32, TArray<FRecordedEvent>> Held;
	TMap<int32, FRecordedEvent> Pedals;
	for (FRecordedEvent Ev : Score.Performance)
	{
		if (Ev.TimestampSeconds >= To - 1e-4) break;
		const bool bBefore = Ev.TimestampSeconds < From - 1e-4;
		Ev.TimestampSeconds = FMath::Max(0., Ev.TimestampSeconds - From);
		if (Ev.Status != 0)
		{
			if (Ev.Status == 0xB0 && Ev.MidiNote >= 64 && Ev.MidiNote <= 67) Pedals.Add(KeyOf(Ev), Ev);
			if (!bBefore) { Kept.Add(Ev); continue; }
			FRecordedEvent* Same = Setup.FindByPredicate([&](const FRecordedEvent& Other) { return KeyOf(Other) == KeyOf(Ev); });
			if (Same) *Same = Ev;
			else Setup.Add(Ev);
			continue;
		}
		if (bBefore) continue;
		if (Ev.bIsNoteOn && Ev.Velocity > 0) Held.FindOrAdd(KeyOf(Ev)).Add(Ev);
		else
		{
			// A release for a note struck before the section has nothing to end.
			TArray<FRecordedEvent>* Struck = Held.Find(KeyOf(Ev));
			if (!Struck || Struck->IsEmpty()) continue;
			Struck->RemoveAt(0);
		}
		Kept.Add(Ev);
	}
	if (!bToTheEnd)
	{
		const auto Release = [&](FRecordedEvent Ev)
		{
			Ev.TimestampSeconds = To - From;
			Ev.Velocity = 0;
			Ev.bIsNoteOn = false;
			Kept.Add(Ev);
		};
		for (const FRecordedEvent& Ev : TArray<FRecordedEvent>(Kept))
			if (Ev.Status == 0 && Ev.bIsNoteOn && Ev.Velocity > 0)
				if (TArray<FRecordedEvent>* Struck = Held.Find(KeyOf(Ev)); Struck && !Struck->IsEmpty())
				{
					Struck->RemoveAt(0);
					Release(Ev);
				}
		for (const auto& Pedal : Pedals) if (Pedal.Value.Velocity > 0) Release(Pedal.Value);
	}
	Score.Performance = MoveTemp(Setup);
	Score.Performance.Append(Kept);

	std::vector<Performer::FBeatPoint> Clock = {{0, 0}};
	for (const Performer::FBeatPoint& Point : Score.MidiClock)
		if (Point.Beat > Start + Close && (bToTheEnd || Point.Beat < End - Close)) Clock.push_back({Point.Time - From, Point.Beat - Start});
	if (!bToTheEnd) Clock.push_back({To - From, End - Start});
	Score.MidiClock = MoveTemp(Clock);
}
}

void CutScore(FParsedScore& Score, int32 First, int32 End)
{
	Performer::FScore& Written = Score.Written;
	const int32 Count = (int32)Written.Bars.size();
	First = FMath::Clamp(First, 0, Count);
	End = FMath::Clamp(End, First, Count);
	if (First == 0 && End == Count) return;
	Score.CutBars = First;
	const auto Fail = [&Score]()
	{
		Score.bSuccess = false;
		Score.ErrorMessage = TEXT("There are no notes in this section.");
	};
	if (First == End) return Fail();
	const bool bToTheEnd = End == Count;
	const double From = Written.Bars[First].Beat;
	const double To = bToTheEnd ? 1e12 : Written.Bars[End].Beat;
	const auto Inside = [&](double Beat) { return Beat >= From - Close && Beat < To - Close; };

	// The player stays inside the section. A repeat whose beginning or other ending lies outside is played once.
	const std::vector<int> Targets = Performer::RepeatTargets(Written.Bars);
	for (int32 i = First; i < End; ++i)
		if (Targets[i] >= 0 && (Targets[i] < First || (Written.Bars[i].Ending && i + 1 == End && End < Count && Written.Bars[End].Ending)))
		{
			Written.Bars[i].bRepeatEnd = true;
			Written.Bars[i].Times = 1;
		}
	// A note tied over the first bar line is struck there instead.
	TSet<int32> TiedIn;
	for (const Performer::FSheetNote& Item : Written.Sheet)
		if (Item.bContinued && Item.Source >= 0 && Inside(Item.Beat) && Written.Notes[Item.Source].Beat < From - Close) TiedIn.Add(Item.Source);
	TArray<int32> Moved;
	Moved.Init(INDEX_NONE, (int32)Written.Notes.size());
	std::vector<Performer::FNote> Notes;
	for (int32 i = 0; i < Moved.Num(); ++i)
	{
		Performer::FNote Note = Written.Notes[i];
		if (TiedIn.Contains(i))
		{
			Note.Length -= From - Note.Beat;
			Note.Beat = From;
		}
		// Small notes that close a bar stand at the beat where the next one begins.
		if (Note.Bar >= 0 && !TiedIn.Contains(i) ? Note.Bar < First || Note.Bar >= End : !Inside(Note.Beat)) continue;
		if (Note.Bar >= 0) Note.Bar = FMath::Max(0, Note.Bar - First);
		if (!(Note.Marks & Performer::Grace)) Note.Length = FMath::Max(.01, FMath::Min(Note.Length, To - Note.Beat));
		Note.Beat = FMath::Max(0., Note.Beat - From);
		Moved[i] = (int32)Notes.size();
		Notes.push_back(Note);
	}
	Written.Notes = MoveTemp(Notes);

	std::vector<Performer::FSheetNote> Sheet;
	std::vector<int32> OnPage(Written.Sheet.size(), INDEX_NONE);
	int32 Place = -1;
	for (Performer::FSheetNote Item : Written.Sheet)
	{
		++Place;
		if (Item.Bar >= 0 ? Item.Bar < First || Item.Bar >= End : !Inside(Item.Beat)) continue;
		if (Item.Bar >= 0) Item.Bar -= First;
		if (Item.Beat + Item.Length >= To - Close) Item.bTie = false;
		if (Item.Source >= 0)
		{
			// Only its first notehead is struck, even if the tie goes on.
			if (Item.bContinued && TiedIn.Contains(Item.Source) && Item.Beat < From + Close) Item.bContinued = false;
			Item.Source = Moved[Item.Source];
		}
		Item.Beat = FMath::Max(0., Item.Beat - From);
		OnPage[Place] = (int32)Sheet.size();
		Sheet.push_back(Item);
	}
	Written.Sheet = MoveTemp(Sheet);
	for (Performer::FSheetSlur& Slur : Written.SheetSlurs) { Slur.First = OnPage[Slur.First]; Slur.Last = OnPage[Slur.Last]; }
	std::erase_if(Written.SheetSlurs, [](const Performer::FSheetSlur& Slur) { return Slur.First < 0 || Slur.Last < 0; });
	CutMarks(Written.SheetClefs, From, To, [](const Performer::FSheetClef& Clef) { return Clef.Staff; });
	for (Performer::FSheetClef& Clef : Written.SheetClefs) Clef.Bar = FMath::Max(0, Clef.Bar - First);
	std::erase_if(Written.SheetSigns, [&](const Performer::FSheetSign& Sign) { return Sign.End < From - Close || Sign.Beat >= To - Close || (Sign.End == Sign.Beat && !Inside(Sign.Beat)); });
	for (Performer::FSheetSign& Sign : Written.SheetSigns)
	{
		Sign.Beat = FMath::Max(Sign.Beat, From) - From;
		Sign.End = FMath::Min(Sign.End, To) - From;
		Sign.Bar = FMath::Max(0, Sign.Bar - First);
	}

	CutMarks(Written.Dynamics, From, To, [](const Performer::FDynamic& Mark) { return Mark.Part * 16 + Mark.Staff; });
	CutMarks(Written.Pedals, From, To, [](const Performer::FPedal& Mark) { return Mark.Part; });
	CutMarks(Written.Techniques, From, To, [](const Performer::FTechnique& Mark) { return Mark.Part * 256 + Mark.Control; });
	CutMarks(Written.Tempos, From, To, [](const Performer::FTempo&) { return 0; });
	std::erase_if(Written.Pedals, [](const Performer::FPedal& Mark) { return Mark.Beat == 0 && !Mark.bDown; });
	if (!Written.Pedals.empty() && !bToTheEnd)
	{
		TMap<int32, bool> Down;
		for (const Performer::FPedal& Mark : Written.Pedals) Down.Add(Mark.Part, Mark.bDown);
		for (const auto& Part : Down) if (Part.Value) Written.Pedals.push_back({To - From, Part.Key, false});
	}
	if (!Written.Tempos.empty() && Written.Tempos.front().Beat <= Close) Score.BPM = Written.Tempos.front().BPM;

	const auto CutSpans = [&](auto& Spans)
	{
		std::erase_if(Spans, [&](const auto& Span) { return Span.End <= From + Close || Span.Start >= To - Close; });
		for (auto& Span : Spans)
		{
			Span.Start = FMath::Max(Span.Start, From) - From;
			Span.End = FMath::Min(Span.End, To) - From;
		}
	};
	CutSpans(Written.Hairpins);
	CutSpans(Written.Ramps);

	if (!Score.Performance.IsEmpty() && Score.MidiClock.size() > 1)
	{
		CutPerformance(Score, From, To, bToTheEnd);
		if (Score.MidiClock.size() > 1)
			Score.BPM = float(60. * (Score.MidiClock[1].Beat - Score.MidiClock[0].Beat) / FMath::Max(1e-6, Score.MidiClock[1].Time));
	}

	Written.Bars = std::vector<Performer::FBar>(Written.Bars.begin() + First, Written.Bars.begin() + End);
	for (Performer::FBar& Bar : Written.Bars) { Bar.Beat -= From; Bar.Written = int32(&Bar - Written.Bars.data()); }
	for (const int32 Tied : TiedIn)
	{
		const Performer::FNote& Note = Written.Notes[Moved[Tied]];
		FNoteEvent& Ev = Score.Notes.AddDefaulted_GetRef();
		Ev.MidiNote = Note.Pitch;
		Ev.StartBeat = float(From);
		Ev.DurationBeats = float(Note.Length);
		Ev.Staff = Note.Staff;
		Ev.MeasureIndex = First;
		Ev.Hand = Note.Hand;
	}
	Score.Notes.RemoveAll([&](const FNoteEvent& Note) { return !Inside(Note.StartBeat); });
	Score.Notes.StableSort([](const FNoteEvent& A, const FNoteEvent& B) { return A.StartBeat < B.StartBeat; });
	for (FNoteEvent& Note : Score.Notes)
	{
		Note.DurationBeats = float(FMath::Min(double(Note.DurationBeats), To - Note.StartBeat));
		Note.StartBeat = float(FMath::Max(0., Note.StartBeat - From));
		Note.MeasureIndex = FMath::Clamp(Note.MeasureIndex - First, 0, End - First - 1);
	}
	if (Score.Notes.IsEmpty()) Fail();
}
