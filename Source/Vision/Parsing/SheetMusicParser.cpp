#include "Parsing/SheetMusicParser.h"
#include "Performance/Strokes.h"
#include "Parsing/RhythmDecoder.h"
#include "Parsing/RhythmRepair.h"

#include "Notation/Engraver.h"

#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "HAL/PlatformProcess.h"
#include "HAL/PlatformMemory.h"
#include "Async/ParallelFor.h"
#include "Misc/CoreMisc.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Misc/SecureHash.h"
#include "Misc/ScopeExit.h"
#include "HAL/FileManager.h"
#include "HAL/CriticalSection.h"
#include "Misc/ScopeLock.h"
#include "Serialization/Archive.h"
#include "XmlFile.h"
#include "XmlNode.h"
#include "Dom/JsonObject.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "VisionPaths.h"

#include <algorithm>

// =============================================================================
// Public API
// =============================================================================

namespace
{
// A cancelled import may still be releasing its files. Reset only between PDF readers.
FCriticalSection ReaderLock;

FString ClockReadingRoot(const FString& Pdf)
{
	if (!FPaths::GetExtension(Pdf).Equals(TEXT("pdf"), ESearchCase::IgnoreCase)) return FString();
	const FMD5Hash Hash = FMD5Hash::HashFile(*Pdf);
	return Hash.IsValid() ? VisionPaths::Data(TEXT("PdfScores")) / (LexToString(Hash) + TEXT("_clock")) : FString();
}

bool ClockResetPending(const FString& Root)
{
	return FPaths::FileExists(Root / TEXT("reset-requested.txt"))
		|| FPaths::FileExists(Root / TEXT("reset-in-progress.txt"));
}

FParsedScore ParsePages(const TArray<const FXmlNode*>& Roots, bool bRecognized, TArray<int32>* FirstBars = nullptr);

/**
 * The number of bars above a height on a recognized page, counting whole systems.
 * A system belongs to the side that holds its middle.
 */
int32 BarsAbove(const FXmlNode* Root, double Share)
{
	const auto Number = [](const FXmlNode* Node, std::initializer_list<const TCHAR*> Tags)
	{
		for (const TCHAR* Tag : Tags) Node = Node ? Node->FindChildNode(Tag) : nullptr;
		return Node ? FCString::Atod(*Node->GetContent()) : 0.;
	};
	const FXmlNode* Page = Root->FindChildNode(TEXT("defaults"));
	Page = Page ? Page->FindChildNode(TEXT("page-layout")) : nullptr;
	// Audiveris adds the margins around the scanned page. Its distances start at the scan itself.
	const double Height = Number(Page, {TEXT("page-height")}) - Number(Page, {TEXT("page-margins"), TEXT("top-margin")})
		- Number(Page, {TEXT("page-margins"), TEXT("bottom-margin")});
	if (Height <= 0.) return 0;

	struct FLine { int32 Bar; double Gap, Tall; };
	TArray<FLine> Lines;
	int32 Count = 0;
	for (const FXmlNode* Part : Root->GetChildrenNodes())
	{
		if (Part->GetTag() != TEXT("part")) continue;
		int32 Bar = 0, Staves = 1;
		bool bHidden = false;
		for (const FXmlNode* Measure : Part->GetChildrenNodes())
		{
			if (Measure->GetTag() != TEXT("measure")) continue;
			for (const FXmlNode* Child : Measure->GetChildrenNodes())
			{
				if (Child->GetTag() != TEXT("attributes")) continue;
				if (Child->FindChildNode(TEXT("staves"))) Staves = FMath::Clamp((int32)Number(Child, {TEXT("staves")}), 1, 4);
				if (const FXmlNode* Details = Child->FindChildNode(TEXT("staff-details")))
					bHidden = Details->GetAttribute(TEXT("print-object")) == TEXT("no");
			}
			const FXmlNode* Print = Measure->FindChildNode(TEXT("print"));
			if (Bar == 0 || (Print && Print->GetAttribute(TEXT("new-system")) == TEXT("yes")))
			{
				FLine* Line = Lines.FindByPredicate([Bar](const FLine& L) { return L.Bar == Bar; });
				if (!Line) Line = &Lines.Add_GetRef({Bar, 0., 0.});
				// A part that is not printed on this system takes no room.
				if (!bHidden)
				{
					Line->Gap = FMath::Max(Line->Gap, Number(Print, {TEXT("system-layout"), Bar ? TEXT("system-distance") : TEXT("top-system-distance")}));
					Line->Tall += 40. * Staves;
					if (Print)
						for (const FXmlNode* Staff : Print->GetChildrenNodes())
							if (Staff->GetTag() == TEXT("staff-layout")) Line->Tall += Number(Staff, {TEXT("staff-distance")});
				}
			}
			++Bar;
		}
		Count = FMath::Max(Count, Bar);
	}
	Lines.Sort([](const FLine& A, const FLine& B) { return A.Bar < B.Bar; });
	double Y = 0.;
	for (const FLine& Line : Lines)
	{
		Y += Line.Gap;
		if (Y + Line.Tall / 2 >= Share * Height) return Line.Bar;
		Y += Line.Tall;
	}
	return Count;
}

// Keep the documents alive while their roots are merged. An interrupted export
// can leave truncated XML, which must be retried just like a missing file.
struct FPdfPage
{
	TArray<TUniquePtr<FXmlFile>> Documents;
	int32 Bars = 0, Pitches = 0, ShortNotes = 0;
	bool bMissingStart = false, bTryLarger = false;

	// Some small scans lose nearly every beam. A page crowded with quarter
	// notes can then play several times too slowly. Limit the second pass to
	// small, dense pages, and compare it with the first before replacing it.
	void Inspect(const FXmlNode* Root)
	{
		const FXmlNode* Id = Root->FindChildNode(TEXT("identification"));
		const FXmlNode* Fields = Id ? Id->FindChildNode(TEXT("miscellaneous")) : nullptr;
		if (Fields)
			for (const FXmlNode* Field : Fields->GetChildrenNodes())
				if (Field->GetAttribute(TEXT("name")).StartsWith(TEXT("source-sheet-")))
					bMissingStart = FCString::Atoi(*Field->GetContent()) > 1;

		const FXmlNode* Defaults = Root->FindChildNode(TEXT("defaults"));
		const FXmlNode* Scale = Defaults ? Defaults->FindChildNode(TEXT("scaling")) : nullptr;
		const FXmlNode* Mm = Scale ? Scale->FindChildNode(TEXT("millimeters")) : nullptr;
		const double Height = Mm ? FCString::Atod(*Mm->GetContent()) : 0.;
		for (const FXmlNode* Part : Root->GetChildrenNodes())
		{
			if (Part->GetTag() != TEXT("part")) continue;
			int32 Count = 0;
			for (const FXmlNode* Bar : Part->GetChildrenNodes())
			{
				if (Bar->GetTag() != TEXT("measure")) continue;
				++Count;
				for (const FXmlNode* Note : Bar->GetChildrenNodes())
				{
					if (Note->GetTag() != TEXT("note") || !Note->FindChildNode(TEXT("pitch"))) continue;
					++Pitches;
					const FXmlNode* Type = Note->FindChildNode(TEXT("type"));
					if (Type && (Type->GetContent() == TEXT("eighth") || FCString::Atoi(*Type->GetContent()) >= 16))
						++ShortNotes;
				}
			}
			Bars = FMath::Max(Bars, Count);
		}
		bTryLarger = Height > 0. && Height <= 5.1 && Bars > 0 && Pitches >= 16 * Bars && ShortNotes * 2 < Pitches;
	}

	bool Improves(const FPdfPage& First) const
	{
		if (bMissingStart || Bars < First.Bars || Pitches * 4 < First.Pitches * 3) return false;
		return First.bMissingStart || ShortNotes > First.ShortNotes + First.Pitches / 10;
	}

	bool Load(const TArray<FString>& Paths)
	{
		for (const FString& Path : Paths)
		{
			auto Xml = MakeUnique<FXmlFile>();
			if (!Xml->LoadFile(Path) || !Xml->GetRootNode() ||
				Xml->GetRootNode()->GetTag() != TEXT("score-partwise") ||
				!Xml->GetRootNode()->FindChildNode(TEXT("part")))
			{
				Documents.Reset();
				return false;
			}
			Documents.Add(MoveTemp(Xml));
		}
		if (Documents.Num() == 1) Inspect(Documents[0]->GetRootNode());
		return !Documents.IsEmpty();
	}
};

/** One page being read by its own copy of Audiveris. */
struct FPageJob
{
	int32 Page = 0;
	FString Folder;
	FProcHandle Process;
	double Started = 0.;
	int32 Dpi = 300;
};

/**
 * Some scans declare a sheet the size of a poster. Audiveris refuses the image
 * that makes, and logs its pixel count. Returns the resolution that renders the
 * page like A4 at 300 dpi, or 0 when the size was not the problem.
 */
int32 FittingDpi(const FString& Log, int32 Dpi)
{
	const FString Mark = TEXT("Too large image: ");
	const int32 At = Log.Find(Mark);
	if (At == INDEX_NONE) return 0;
	double Pixels = 0.;
	for (int32 i = At + Mark.Len(); i < Log.Len() && Log[i] != TEXT(' '); ++i)
		if (FChar::IsDigit(Log[i])) Pixels = Pixels * 10. + (Log[i] - TEXT('0'));
	const int32 Fit = Pixels > 0. ? FMath::FloorToInt32(Dpi * FMath::Sqrt(8.7e6 / Pixels)) : 0;
	return Fit >= 20 && Fit < Dpi ? Fit : 0;
}

/**
 * Every page is read by a separate process. Pages are then independent: several
 * are read at once, and a page that Audiveris fails on does not lose the others.
 */
FParsedScore RecognizePdfWith(const FScoreSection& Section, const USheetMusicParser::FProgress& Progress, const TAtomic<bool>* Cancel, bool bClock)
{
	const FString& Path = Section.Source;
	FParsedScore ParseFailure;
	const FMD5Hash Hash = FMD5Hash::HashFile(*Path);
	if (!Hash.IsValid())
	{
		ParseFailure.ErrorMessage = TEXT("Cannot read PDF.");
		return ParseFailure;
	}
	const FString Exe = VisionPaths::Audiveris();
	// Precomputed visual readings must never mix with Audiveris pages.
	const bool bPulse = FParse::Param(FCommandLine::Get(), TEXT("PulseScore"));
	const bool bJoint = FParse::Param(FCommandLine::Get(), TEXT("JointScore"));
	const bool bVisual = bClock || bJoint || bPulse || FParse::Param(FCommandLine::Get(), TEXT("VisualScore"));
	const FString Root = (VisionPaths::Data(TEXT("PdfScores")) / (LexToString(Hash) + (bClock ? TEXT("_clock") : bJoint ? TEXT("_joint") : bPulse ? TEXT("_pulse") : bVisual ? TEXT("_visual") : TEXT("_pages"))));
	const auto PageFile = [&Root](int32 Page, const TCHAR* Extension) { return Root / FString::Printf(TEXT("%03d.%s"), Page, Extension); };
	IFileManager& Files = IFileManager::Get();

	// Explicit precomputed imports must not bypass a reset requested by the player.
	if (bClock && ClockResetPending(Root))
	{
		ParseFailure.ErrorMessage = TEXT("The saved Clock reading has been cleared. Open this PDF normally to read it again.");
		return ParseFailure;
	}

	// Each finished page is kept, so an interrupted import picks up where it left off.
	int32 PageCount = 0;
	FString CountText;
	if (FFileHelper::LoadFileToString(CountText, *(Root / TEXT("count.txt")))) PageCount = FCString::Atoi(*CountText);
	if (bVisual && (PageCount <= 0 || PageCount >= 99999))
	{
		ParseFailure.ErrorMessage = bClock ? TEXT("Missing clock reading. Run Reader/clock_score.py on this PDF.") : bJoint ? TEXT("Missing joint cache. Run Reader/joint.py prepare after Pulse.") : bPulse ? TEXT("Missing timing cache. Run Reader/pulse.py prepare after select_score.py.") : TEXT("Missing visual reading. Run Tools/PdfScores/Reader/read_score.py first.");
		return ParseFailure;
	}
	if (PageCount <= 0 || PageCount >= 99999)
	{
		PageCount = 0;
		if (!FPaths::FileExists(Exe))
		{
			ParseFailure.ErrorMessage = TEXT("This needs the basic PDF reader. Get it under Settings, Updates & extras.");
			return ParseFailure;
		}
		if (!Files.MakeDirectory(*Root, true))
		{
			ParseFailure.ErrorMessage = TEXT("Cannot create PDF import folder.");
			return ParseFailure;
		}
		// Asking for a page that cannot exist makes Audiveris report the page count and stop.
		FString Output;
		int32 Code = -1;
		const FString Probe = Root / TEXT("probe");
		void* Read = nullptr;
		void* Write = nullptr;
		if (!FPlatformProcess::CreatePipe(Read, Write))
		{
			ParseFailure.ErrorMessage = TEXT("Could not start Audiveris.");
			return ParseFailure;
		}
		FProcHandle CountJob = FPlatformProcess::CreateProc(*Exe, *FString::Printf(TEXT("-batch -sheets 99999 -output \"%s\" -- \"%s\""), *Probe, *Path),
			false, true, true, nullptr, -1, nullptr, Write, nullptr, Write);
		if (CountJob.IsValid())
		{
			while (FPlatformProcess::IsProcRunning(CountJob))
			{
				Output += FPlatformProcess::ReadPipe(Read);
				if (IsEngineExitRequested() || (Cancel && Cancel->Load()))
					FPlatformProcess::TerminateProc(CountJob, true);
				FPlatformProcess::Sleep(.05f);
			}
			Output += FPlatformProcess::ReadPipe(Read);
			FPlatformProcess::GetProcReturnCode(CountJob, &Code);
			FPlatformProcess::CloseProc(CountJob);
		}
		FPlatformProcess::ClosePipe(Read, Write);
		Files.DeleteDirectory(*Probe, false, true);
		TArray<FString> Lines;
		if (Cancel && Cancel->Load()) return ParseFailure;
		Output.ParseIntoArrayLines(Lines);
		for (const FString& Line : Lines)
		{
			int32 At = Line.Find(TEXT(" sheets in "));
			if (At == INDEX_NONE) At = Line.Find(TEXT(" sheet in "));
			if (At == INDEX_NONE) continue;
			int32 First = At;
			while (First > 0 && FChar::IsDigit(Line[First - 1])) --First;
			if (First < At) { PageCount = FCString::Atoi(*Line.Mid(First, At - First)); break; }
		}
		if (PageCount <= 0 || PageCount >= 99999)
		{
			UE_LOG(LogTemp, Warning, TEXT("Audiveris exit %d, no page count for %s"), Code, *Path);
			ParseFailure.ErrorMessage = TEXT("Could not open this PDF.");
			return ParseFailure;
		}
		FFileHelper::SaveStringToFile(FString::FromInt(PageCount), *(Root / TEXT("count.txt")));
	}

	const int32 FirstPage = FMath::Max(Section.FirstPage, 1);
	const int32 LastPage = Section.LastPage > 0 ? FMath::Min(Section.LastPage, PageCount) : PageCount;
	const int32 Wanted = LastPage - FirstPage + 1;
	if (Wanted <= 0)
	{
		ParseFailure.ErrorMessage = FString::Printf(TEXT("This PDF has %d pages. The section starts on page %d."), PageCount, FirstPage);
		return ParseFailure;
	}

	const auto MovementFile = [&PageFile](int32 Page, int32 Movement)
	{
		return PageFile(Page, Movement == 1 ? TEXT("musicxml") : *FString::Printf(TEXT("%d.musicxml"), Movement));
	};
	TArray<FPdfPage> Pages;
	Pages.SetNum(PageCount);
	TArray<int32> Waiting;
	TSet<int32> Retry, MainStavesOnly, NoStaves;
	// Clock says what each page is: music, something else such as a cover, or music it could not read.
	TMap<int32, FString> Kinds;
	FString KindText;
	if (bClock && FFileHelper::LoadFileToString(KindText, *(Root / TEXT("pages.json"))))
	{
		TArray<TSharedPtr<FJsonValue>> Entries;
		if (FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(KindText), Entries))
			for (const TSharedPtr<FJsonValue>& Entry : Entries)
				if (const TSharedPtr<FJsonObject>* Object; Entry->TryGetObject(Object))
					Kinds.Add((int32)(*Object)->GetNumberField(TEXT("page")), (*Object)->GetStringField(TEXT("kind")));
	}
	for (int32 Page = FirstPage; Page <= LastPage; ++Page)
	{
		TArray<FString> Cached;
		for (int32 k = 1; FPaths::FileExists(MovementFile(Page, k)); ++k) Cached.Add(MovementFile(Page, k));
		FPdfPage& Read = Pages[Page - 1];
		if (bVisual)
		{
			const FString* Kind = Kinds.Find(Page);
			if (Kind && *Kind == TEXT("other"))
			{
				NoStaves.Add(Page);
				UE_LOG(LogTemp, Display, TEXT("Page %d has no music"), Page);
				continue;
			}
			if (Kind && *Kind == TEXT("failed"))
			{
				ParseFailure.ErrorMessage = FString::Printf(TEXT("Clock could not read the music on page %d. Choose other pages, or try Audiveris."), Page);
				return ParseFailure;
			}
			if (Cached.Num() != 1 || !Read.Load(Cached) || !Read.Pitches)
			{
				ParseFailure.ErrorMessage = FString::Printf(TEXT("Invalid visual reading on page %d."), Page);
				return ParseFailure;
			}
			UE_LOG(LogTemp, Display, TEXT("Visual page %d: %d bars, %d heads"), Page, Read.Bars, Read.Pitches);
			continue;
		}
		if (Read.Load(Cached))
		{
			const bool bTryLarger = Read.bTryLarger && !FPaths::FileExists(PageFile(Page, TEXT("checked")));
			if ((Read.bMissingStart || bTryLarger) && FPaths::FileExists(Exe)) Waiting.Add(Page);
			continue;
		}

		// Older caches used "blank" even for scans that were too small to read.
		// Only skip pages confirmed to have no staff lines at both resolutions.
		FString State;
		if (Cached.IsEmpty() && FFileHelper::LoadFileToString(State, *PageFile(Page, TEXT("empty"))) && State == TEXT("no-staves"))
			NoStaves.Add(Page);
		else
			Waiting.Add(Page);
	}
	if (!Waiting.IsEmpty() && !FPaths::FileExists(Exe))
	{
		ParseFailure.ErrorMessage = TEXT("This needs the basic PDF reader. Get it under Settings, Updates & extras.");
		return ParseFailure;
	}

	// A process needs about 1 GB and keeps two cores busy.
	const int32 ByMemory = (int32)(FPlatformMemory::GetStats().AvailablePhysical / (1536ull << 20));
	const int32 Most = FMath::Clamp(FMath::Min(FPlatformMisc::NumberOfCores(), ByMemory), 1, 10);
	constexpr double PageLimit = 600.;
	TArray<FPageJob> Running;
	TMap<int32, int32> PageDpi;               // pages with their own resolution
	int32 SharedDpi = 300;                    // for the rest of the book
	int32 Done = Wanted - Waiting.Num();
	if (Progress) Progress(FString::Printf(TEXT("Reading pages (%d of %d)"), Done, Wanted), .95f * Done / Wanted);
	while (!Waiting.IsEmpty() || !Running.IsEmpty())
	{
		if (Cancel && Cancel->Load())
		{
			for (auto& Job : Running)
			{
				FPlatformProcess::TerminateProc(Job.Process, true);
				FPlatformProcess::CloseProc(Job.Process);
			}
			return ParseFailure;
		}
		if (IsEngineExitRequested()) Waiting.Reset();
		while (!Waiting.IsEmpty() && Running.Num() < Most)
		{
			FPageJob Job;
			Job.Page = Waiting[0];
			Waiting.RemoveAt(0);
			Job.Folder = Root / FString::Printf(TEXT("job%03d"), Job.Page);
			Job.Started = FPlatformTime::Seconds();
			Files.DeleteDirectory(*Job.Folder, false, true);
			Files.MakeDirectory(*Job.Folder, true);
			const FPdfPage& First = Pages[Job.Page - 1];
			const int32* Own = PageDpi.Find(Job.Page);
			Job.Dpi = Own ? *Own : SharedDpi;
			FString Fallback;
			if (First.bTryLarger) Job.Dpi = Job.Dpi * 5 / 3;
			else if (MainStavesOnly.Contains(Job.Page))
				Fallback = TEXT(" -constant org.audiveris.omr.sheet.ScaleBuilder.maxSecondRatio=1.0");
			else if (Retry.Contains(Job.Page)) Job.Dpi = Job.Dpi * 4 / 3;
			if (Job.Dpi != 300)
				Fallback += FString::Printf(TEXT(" -constant org.audiveris.omr.image.ImageLoading.pdfResolution=%d"), Job.Dpi);
			UE_LOG(LogTemp, Display, TEXT("Recognizing PDF page %d of %d%s"), Job.Page, PageCount, *Fallback);
			const FString Args = FString::Printf(
				// A page is already isolated. Splitting it again can export two
				// movements under the same .mvtnull.xml name, losing whole systems.
				TEXT("-batch -export -constant org.audiveris.omr.sheet.BookManager.useCompression=false")
				TEXT(" -constant org.audiveris.omr.sheet.ProcessingSwitches.indentations=false%s -sheets %d -output \"%s\" -- \"%s\""),
				*Fallback, Job.Page, *Job.Folder, *Path);
			// Below normal priority: the piano stays playable during an import.
			Job.Process = FPlatformProcess::CreateProc(*Exe, *Args, false, true, true, nullptr, -1, nullptr, nullptr);
			if (!Job.Process.IsValid())
			{
				for (FPageJob& Other : Running) { FPlatformProcess::TerminateProc(Other.Process, true); FPlatformProcess::CloseProc(Other.Process); }
				ParseFailure.ErrorMessage = TEXT("Could not start Audiveris.");
				return ParseFailure;
			}
			Running.Add(MoveTemp(Job));
		}
		FPlatformProcess::Sleep(.1f);
		for (int32 i = Running.Num() - 1; i >= 0; --i)
		{
			FPageJob& Job = Running[i];
			const bool bStop = IsEngineExitRequested() || FPlatformTime::Seconds() - Job.Started > PageLimit;
			if (FPlatformProcess::IsProcRunning(Job.Process))
			{
				if (!bStop) continue;
				FPlatformProcess::TerminateProc(Job.Process, true);
			}
			int32 Code = -1;
			FPlatformProcess::GetProcReturnCode(Job.Process, &Code);
			FPlatformProcess::CloseProc(Job.Process);
			if (IsEngineExitRequested()) { Running.RemoveAt(i); Waiting.Reset(); continue; }

			// A movement break can yield multiple files. Sort .mvt2 before .mvt10.
			TArray<FString> Outputs;
			Files.FindFilesRecursive(Outputs, *Job.Folder, TEXT("*.xml"), true, false);
			Outputs.Sort([](const FString& A, const FString& B) { return A.Len() == B.Len() ? A < B : A.Len() < B.Len(); });
			const int32 Page = Job.Page;
			FPdfPage& Read = Pages[Page - 1];
			const bool bSecondPass = !Read.Documents.IsEmpty();
			FPdfPage Candidate;
			const bool bValid = !bStop && Code == 0 && Candidate.Load(Outputs);
			if (bSecondPass && (!bValid || !Candidate.Improves(Read)))
			{
				UE_LOG(LogTemp, Display, TEXT("Keeping the original reading of PDF page %d"), Page);
				if (bValid) FFileHelper::SaveStringToFile(TEXT("original"), *PageFile(Page, TEXT("checked")));
			}
			else if (bValid)
			{
				Read = MoveTemp(Candidate);
				// Publish the first file last so an interrupted save isn't a cache hit.
				bool bSaved = true;
				for (int32 k = Outputs.Num() - 1; k >= 0; --k)
				{
					if (!Files.Move(*MovementFile(Page, k + 1), *Outputs[k]))
					{
						bSaved = false;
						break;
					}
				}
				if (!bSaved) UE_LOG(LogTemp, Warning, TEXT("Could not cache page %d of %s"), Page, *Path);
				// Retried pages can have fewer movements than a partial export.
				if (bSaved)
					for (int32 k = Outputs.Num() + 1; FPaths::FileExists(MovementFile(Page, k)); ++k)
						Files.Delete(*MovementFile(Page, k));
				Files.Delete(*PageFile(Page, TEXT("empty")));
				NoStaves.Remove(Page);
				if (bSecondPass && bSaved) FFileHelper::SaveStringToFile(TEXT("refined"), *PageFile(Page, TEXT("checked")));
				if (!bSecondPass && Read.bTryLarger)
				{
					UE_LOG(LogTemp, Display, TEXT("Checking dense PDF page %d at a higher resolution"), Page);
					Waiting.Add(Page);
					Files.DeleteDirectory(*Job.Folder, false, true);
					Running.RemoveAt(i);
					continue;
				}
			}
			else
			{
				TArray<FString> Logs;
				Files.FindFilesRecursive(Logs, *Job.Folder, TEXT("*.log"), true, false);
				FString Log;
				if (!Logs.IsEmpty()) FFileHelper::LoadFileToString(Log, *Logs[0]);
				if (const int32 Fit = PageDpi.Contains(Page) ? 0 : FittingDpi(Log, Job.Dpi))
				{
					// The other pages are most likely the same size.
					PageDpi.Add(Page, Fit);
					SharedDpi = Fit;
					Waiting.Insert(Page, 0);
					UE_LOG(LogTemp, Display, TEXT("PDF page %d is very large. Reading it at %d DPI"), Page, Fit);
					Files.DeleteDirectory(*Job.Folder, false, true);
					Running.RemoveAt(i);
					continue;
				}
				const bool bNoLines = Log.Contains(TEXT("No regularly spaced lines"));
				if (!Retry.Contains(Page) && !bStop)
				{
					// A low resolution scan can be flagged invalid even when it contains music.
					if (bNoLines) NoStaves.Add(Page);
					Retry.Add(Page);
					Waiting.Add(Page);
					// A smaller ossia staff can break Audiveris's measure alignment.
					if (Log.Contains(TEXT("small_interline("))) MainStavesOnly.Add(Page);
					UE_LOG(LogTemp, Display, TEXT("Retrying PDF page %d %s"), Page,
						MainStavesOnly.Contains(Page) ? TEXT("with full-size staves") : TEXT("at a higher resolution"));
					if (!Logs.IsEmpty()) Files.Move(*PageFile(Page, TEXT("first.log")), *Logs[0]);
					Files.DeleteDirectory(*Job.Folder, false, true);
					Running.RemoveAt(i);
					continue;
				}
				if (!bNoLines) NoStaves.Remove(Page);
				const bool bBlank = NoStaves.Contains(Page);
				FFileHelper::SaveStringToFile(bBlank ? TEXT("no-staves") : TEXT("failed"), *PageFile(Page, TEXT("empty")));
				if (!Logs.IsEmpty()) Files.Move(*PageFile(Page, TEXT("log")), *Logs[0]);
				if (!bBlank) UE_LOG(LogTemp, Warning, TEXT("Audiveris could not read page %d of %s"), Page, *Path);
			}
			Files.DeleteDirectory(*Job.Folder, false, true);
			Running.RemoveAt(i);
			++Done;
			if (Progress) Progress(FString::Printf(TEXT("Reading pages (%d of %d)"), Done, Wanted), .95f * Done / Wanted);
		}
	}
	if (IsEngineExitRequested()) return ParseFailure;

	TArray<const FXmlNode*> Roots;
	TArray<int32> RootPages;
	TArray<FString> Lost, Skipped;
	for (int32 Page = FirstPage; Page <= LastPage; ++Page)
	{
		const FPdfPage& Read = Pages[Page - 1];
		if (Read.Documents.IsEmpty() || Read.bMissingStart)
			(NoStaves.Contains(Page) ? Skipped : Lost).Add(FString::FromInt(Page));
		for (const auto& Xml : Read.Documents) { Roots.Add(Xml->GetRootNode()); RootPages.Add(Page); }
	}
	if (Roots.IsEmpty())
	{
		ParseFailure.ErrorMessage = !Skipped.IsEmpty() && Lost.IsEmpty() && bVisual
			? FString(FirstPage == 1 && LastPage == PageCount ? TEXT("There is no music in this PDF.") : TEXT("There is no music on the chosen pages."))
			: FString(TEXT("Could not read this PDF. Try a clearer scan or MusicXML."));
		return ParseFailure;
	}
	TArray<int32> FirstBars;
	FParsedScore Result = ParsePages(Roots, !bVisual && !FParse::Param(FCommandLine::Get(), TEXT("PdfRaw")), &FirstBars);
	if (Result.bSuccess)
	{
		const auto BarAt = [&](int32 Page, double Share)
		{
			const int32 Bars = (int32)Result.Written.Bars.size();
			for (int32 i = 0; i < Roots.Num(); ++i)
			{
				if (RootPages[i] < Page) continue;
				if (RootPages[i] > Page) return FirstBars[i];
				const int32 End = FirstBars.IsValidIndex(i + 1) ? FirstBars[i + 1] : Bars;
				const int32 Bar = FirstBars[i] + BarsAbove(Roots[i], Share);
				if (Bar < End) return Bar;
			}
			return Bars;
		};
		CutScore(Result, Section.StartAt > 0.f ? BarAt(FirstPage, Section.StartAt) : 0,
			Section.EndAt < 1.f ? BarAt(LastPage, Section.EndAt) : MAX_int32);
	}
	if (!Lost.IsEmpty())
		Result.Warning = FString::Printf(TEXT("Incomplete %s %s. Import again to retry."),
			Lost.Num() == 1 ? TEXT("page") : TEXT("pages"), *FString::Join(Lost, TEXT(", ")));
	if (!Skipped.IsEmpty())
	{
		if (!Result.Warning.IsEmpty()) Result.Warning += TEXT(" ");
		Result.Warning += FString::Printf(TEXT("No staves detected on %s %s."),
			Skipped.Num() == 1 ? TEXT("page") : TEXT("pages"), *FString::Join(Skipped, TEXT(", ")));
	}
	return Result;
}

/**
 * Read a whole PDF with Tools/PdfScores/Reader/clock_score.py and keep the result.
 * It prints "@share|step" lines as it goes. Returns what went wrong, or nothing.
 */
FString PrepareClock(const FString& Pdf, const USheetMusicParser::FProgress& Progress, const TAtomic<bool>* Cancel)
{
	const FString Python = VisionPaths::ReaderPython();
	const FString Folder = VisionPaths::App(TEXT("Tools/PdfScores/Reader"));
	const FString Script = Folder / TEXT("clock_score.py");
	if (!FPaths::FileExists(Python) || !FPaths::FileExists(Script))
		return TEXT("The Clock reader is not set up on this computer.");

	if (Progress) Progress(TEXT("Starting the Clock reader"), 0.f);
	void* Read = nullptr;
	void* Write = nullptr;
	if (!FPlatformProcess::CreatePipe(Read, Write)) return TEXT("Could not start the Clock reader.");
	FProcHandle Process = FPlatformProcess::CreateProc(*Python,
		*FString::Printf(TEXT("-u -X utf8 \"%s\" -progress \"%s\""), *Script, *FPaths::ConvertRelativePathToFull(Pdf)),
		false, true, true, nullptr, -1, *Folder, Write);
	if (!Process.IsValid())
	{
		FPlatformProcess::ClosePipe(Read, Write);
		return TEXT("Could not start the Clock reader.");
	}

	FString Text, Said;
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
			{
				if (Progress) Progress(Step, FMath::Clamp(FCString::Atof(*Share), 0.f, 1.f));
			}
			else if (!Line.IsEmpty()) Said = (Said + TEXT("\n") + Line).Right(4000);
		}
	};
	while (FPlatformProcess::IsProcRunning(Process))
	{
		Listen();
		if (IsEngineExitRequested() || (Cancel && Cancel->Load())) FPlatformProcess::TerminateProc(Process, true);
		FPlatformProcess::Sleep(.05f);
	}
	Text += TEXT("\n");
	Listen();
	int32 Code = -1;
	FPlatformProcess::GetProcReturnCode(Process, &Code);
	FPlatformProcess::CloseProc(Process);
	FPlatformProcess::ClosePipe(Read, Write);
	if (Code == 0) return FString();
	UE_LOG(LogTemp, Warning, TEXT("Clock reader exit %d for %s%s"), Code, *Pdf, *Said);
	return TEXT("The reading stopped early. Saved/Logs/Vision.log says why.");
}

/**
 * Clock reads PDFs unless the section asks for Audiveris. Its reading is made the first time and kept.
 * -ClockScore, -JointScore, -PulseScore and -VisualScore use only a reading made earlier.
 * -AudiverisScore, -PdfRaw and -PdfRulesOnly are for Audiveris.
 */
FParsedScore RecognizePdf(const FScoreSection& Section, const USheetMusicParser::FProgress& Progress, const TAtomic<bool>* Cancel)
{
	const auto Asked = [](const TCHAR* Name) { return FParse::Param(FCommandLine::Get(), Name); };
	if (Asked(TEXT("ClockScore"))) return RecognizePdfWith(Section, Progress, Cancel, true);
	for (const TCHAR* Name : {TEXT("AudiverisScore"), TEXT("JointScore"), TEXT("PulseScore"), TEXT("VisualScore"), TEXT("PdfRaw"), TEXT("PdfRulesOnly")})
		if (Asked(Name)) return RecognizePdfWith(Section, Progress, Cancel, false);
	if (Section.Reader == 1) return RecognizePdfWith(Section, Progress, Cancel, false);

	FParsedScore Score;
	if (USheetMusicParser::HasClockReading(Section.Source))
	{
		if (Progress) Progress(TEXT("Building the score"), .97f);
		Score = RecognizePdfWith(Section, nullptr, Cancel, true);
		if (Score.bSuccess) return Score;
		UE_LOG(LogTemp, Warning, TEXT("Reading %s again: %s"), *Section.Source, *Score.ErrorMessage);
	}
	Score = FParsedScore();
	Score.ErrorMessage = PrepareClock(Section.Source, Progress, Cancel);
	if (Score.ErrorMessage.IsEmpty())
	{
		if (Progress) Progress(TEXT("Building the score"), .97f);
		Score = RecognizePdfWith(Section, nullptr, Cancel, true);
	}
	Score.bClockFailed = !Score.bSuccess;
	return Score;
}
}

namespace
{
// --- MusicXML markings -------------------------------------------------------

/** Something written in a bar, before the bars have been laid end to end. */
template <class T> struct TInBar { T Item; int32 Bar; };

struct FSlurEdge { double Beat; int32 Bar, Part, Staff, Voice, Number; bool bStart; int32 Chord = INDEX_NONE; int32 Sheet = INDEX_NONE, Above = 0; };
struct FClefChange { double Beat; int32 Bar, Part, Staff, Clef; };
struct FOctaveEdge { double Beat; int32 Bar, Part, Staff, Number, Way; };      // 0 stops
struct FSignOfPart { Performer::FSheetSign Item; int32 Bar, Part, Number, Kind; };   // Kind 0 stands alone, 1 opens and -1 closes a span
struct FWedgeEdge { double Beat; int32 Bar, Part, Number, Kind; };       // 1 grow, -1 fade, 0 stop
struct FTempoWord { double Beat; int32 Bar; float Ratio; };              // 0 marks a tempo

FString ChildText(const FXmlNode* Node, const TCHAR* Tag)
{
	const FXmlNode* Child = Node ? Node->FindChildNode(Tag) : nullptr;
	return Child ? Child->GetContent().TrimStartAndEnd() : FString();
}

float LevelOf(const FString& Tag)
{
	static const TMap<FString, float> Levels = {
		{TEXT("pppp"), -.6f}, {TEXT("ppp"), 0.f}, {TEXT("pp"), 1.f}, {TEXT("p"), 2.f}, {TEXT("mp"), 3.f},
		{TEXT("mf"), 4.f}, {TEXT("f"), 5.f}, {TEXT("ff"), 6.f}, {TEXT("fff"), 7.f}, {TEXT("ffff"), 7.5f}};
	const float* Found = Levels.Find(Tag);
	return Found ? *Found : -9.f;
}

float TempoFromWords(const FString& Words)
{
	// Longer names first, since andantino contains andante's stem.
	static const TPair<const TCHAR*, float> Names[] = {
		{TEXT("prestissimo"), 192.f}, {TEXT("presto"), 176.f}, {TEXT("vivace"), 152.f}, {TEXT("allegretto"), 112.f},
		{TEXT("allegro"), 132.f}, {TEXT("moderato"), 104.f}, {TEXT("andantino"), 84.f}, {TEXT("andante"), 76.f},
		{TEXT("larghetto"), 62.f}, {TEXT("adagio"), 60.f}, {TEXT("lento"), 52.f}, {TEXT("largo"), 48.f}, {TEXT("grave"), 40.f}};
	for (const auto& Name : Names) if (Words.Contains(Name.Key)) return Name.Value;
	return 0.f;
}

uint8 TupletBits(const FXmlNode* Sign)
{
	using FNote = Performer::FSheetNote;
	if (Sign->GetAttribute(TEXT("type")) == TEXT("stop")) return FNote::TupletStop;
	return FNote::TupletStart | (Sign->GetAttribute(TEXT("bracket")) == TEXT("yes") ? FNote::TupletBracket : 0)
		| (Sign->GetAttribute(TEXT("show-number")) == TEXT("none") ? FNote::TupletHidden : 0);
}

int32 PlacementOf(const FXmlNode* Node)
{
	const FString Place = Node->GetAttribute(TEXT("placement"));
	if (Place == TEXT("above")) return 1;
	if (Place == TEXT("below")) return -1;
	const FString Way = Node->GetAttribute(TEXT("orientation"));
	if (Way == TEXT("over")) return 1;
	if (Way == TEXT("under")) return -1;
	return 0;
}

/** "1", "1, 2" or "1-3" as bits. */
uint32 PassesOf(const FString& Numbers)
{
	uint32 Passes = 0;
	int32 Last = 0;
	bool bRange = false;
	for (const TCHAR Char : Numbers)
	{
		if (Char == TEXT('-')) { bRange = Last > 0; continue; }
		if (!FChar::IsDigit(Char) || Char == TEXT('0')) continue;
		const int32 Number = Char - TEXT('0');
		for (int32 k = bRange ? Last : Number; k <= Number; ++k) Passes |= 1u << (k - 1);
		Last = Number;
		bRange = false;
	}
	return Passes;
}

Performer::FBar::ELine LineOf(const FString& Style)
{
	if (Style == TEXT("light-light")) return Performer::FBar::Double;
	if (Style == TEXT("light-heavy") || Style == TEXT("heavy")) return Performer::FBar::Final;
	if (Style == TEXT("heavy-heavy")) return Performer::FBar::Heavy;
	if (Style == TEXT("dashed")) return Performer::FBar::Dashed;
	if (Style == TEXT("dotted")) return Performer::FBar::Dotted;
	if (Style == TEXT("none")) return Performer::FBar::None;
	return Performer::FBar::Plain;
}

int32 ProgramFromName(const FString& Name)
{
	static const TPair<const TCHAR*, int32> Names[] = {
		{TEXT("upright"), 3}, {TEXT("electric piano"), 4}, {TEXT("harpsichord"), 6}, {TEXT("celesta"), 8}, {TEXT("glockenspiel"), 9},
		{TEXT("vibraphone"), 11}, {TEXT("marimba"), 12}, {TEXT("xylophone"), 13}, {TEXT("organ"), 19}, {TEXT("accordion"), 21},
		{TEXT("guitar"), 24}, {TEXT("violins"), 48}, {TEXT("violas"), 48}, {TEXT("violin"), 40}, {TEXT("viola"), 41}, {TEXT("cello"), 42},
		{TEXT("contrabass"), 43}, {TEXT("double bass"), 43}, {TEXT("strings"), 48}, {TEXT("harp"), 46}, {TEXT("timpani"), 47},
		{TEXT("choir"), 52}, {TEXT("soprano"), 52}, {TEXT("alto sax"), 65}, {TEXT("sax"), 66}, {TEXT("voice"), 53}, {TEXT("vocal"), 53},
		{TEXT("trumpet"), 56}, {TEXT("trombone"), 57}, {TEXT("tuba"), 58}, {TEXT("horn"), 60}, {TEXT("oboe"), 68},
		{TEXT("bassoon"), 70}, {TEXT("clarinet"), 71}, {TEXT("piccolo"), 72}, {TEXT("flute"), 73}, {TEXT("recorder"), 74}};
	for (const auto& Entry : Names) if (Name.Contains(Entry.Key)) return Entry.Value;
	return 0;
}
}

EClockCacheState USheetMusicParser::ClockCacheState(const FString& Pdf)
{
	const FString Root = ClockReadingRoot(Pdf);
	if (Root.IsEmpty() || !FPaths::DirectoryExists(Root)) return EClockCacheState::Missing;
	if (ClockResetPending(Root)) return EClockCacheState::ResetPending;
	// A completed score can still belong to an older Clock reader.
	FString Current, Published;
	const bool bReady = FPaths::FileExists(Root / TEXT("count.txt"))
		&& FFileHelper::LoadFileToString(Current, *VisionPaths::App(TEXT("Tools/PdfScores/Reader/clock-release.txt")))
		&& FFileHelper::LoadFileToString(Published, *(Root / TEXT("release.txt")))
		&& !Current.TrimStartAndEnd().IsEmpty()
		&& Current.TrimStartAndEnd().Equals(Published.TrimStartAndEnd(), ESearchCase::CaseSensitive);
	return bReady ? EClockCacheState::Ready : EClockCacheState::Stored;
}

bool USheetMusicParser::HasClockReading(const FString& Pdf)
{
	return ClockCacheState(Pdf) == EClockCacheState::Ready;
}

FString USheetMusicParser::QueueClockReset(const FString& Pdf)
{
	if (!ReaderLock.TryLock()) return TEXT("A PDF reader is still working. Try again when it is done.");
	ON_SCOPE_EXIT { ReaderLock.Unlock(); };
	const FString Root = ClockReadingRoot(Pdf);
	if (Root.IsEmpty() || !FPaths::DirectoryExists(Root)) return TEXT("There is no saved Clock reading for this PDF.");
	if (ClockResetPending(Root)) return FString();

	// A marker invalidates the reading on disk without deleting the source PDF or any user data.
	// Clock consumes it before rendering, and retires the old output only after a successful reread.
	const FString Marker = Root / TEXT("reset-requested.txt");
	TUniquePtr<FArchive> File(IFileManager::Get().CreateFileWriter(*Marker, FILEWRITE_NoReplaceExisting));
	if (File) File->Close();
	if (!FPaths::FileExists(Marker))
		return TEXT("Could not clear the stored reading. Check that the reading folder is writable.");
	return FString();
}

FParsedScore USheetMusicParser::ParseFile(const FString& AbsoluteFilePath)
{
	return ParseFileWithProgress(AbsoluteFilePath, nullptr);
}

FParsedScore USheetMusicParser::ParseFileWithProgress(const FString& AbsoluteFilePath, const FProgress& Progress)
{
	FScoreSection Whole;
	Whole.Source = AbsoluteFilePath;
	return ParseSection(Whole, Progress);
}

FParsedScore USheetMusicParser::ParseSection(const FScoreSection& Section, const FProgress& Progress, const TAtomic<bool>* Cancel)
{
	const FString& Path = Section.Source;
	const FString Ext = FPaths::GetExtension(Path).ToLower();
	FParsedScore Out;
	if (!FPaths::FileExists(Path))
	{
		Out.ErrorMessage = FString::Printf(TEXT("Cannot find %s. It may have been moved or renamed."), *Path);
		return Out;
	}

	if (Ext == TEXT("pdf")) {
		// A cancelled worker may still be releasing page files when the same PDF is reopened.
		FScopeLock Lock(&ReaderLock);
		if (Cancel && Cancel->Load()) return {};
		return RecognizePdf(Section, Progress, Cancel);
	}
	const bool bMidi = Ext == TEXT("mid") || Ext == TEXT("midi");
	if (bMidi || Ext == TEXT("xml") || Ext == TEXT("musicxml") || Ext == TEXT("mxl"))
	{
		Out = bMidi ? ParseMidiFile(Path) : ParseMusicXml(Path);
		if (!Out.bSuccess) return Out;
		Out.SourceBars = (int32)Out.Written.Bars.size();
		Out.FirstNumber = Engraver::BarNumber(Out.Written.Bars, 0);
		CutScore(Out, FMath::Max(Section.FirstBar, 1) - 1, Section.LastBar > 0 ? Section.LastBar : MAX_int32);
		return Out;
	}

	Out.ErrorMessage = FString::Printf(
		TEXT("Unsupported extension '.%s'. Use PDF, MIDI or MusicXML."), *Ext);
	return Out;
}

// =============================================================================
// Standard MIDI File parser (format 0 and format 1)
// =============================================================================

namespace
{
/** Which lines are the right hand (0) and the left (1). Empty unless the file makes it clear. */
template <class TNote>
TMap<int32, int32> FindHands(const TArray<TNote>& Notes, const TMap<int32, FString>& Names, const TMap<int32, int32>& Programs)
{
	struct FLine { double Sum = 0; int32 Count = 0; };
	TMap<int32, FLine> Lines;
	for (const TNote& Note : Notes)
	{
		if (Note.Line % 16 == 9) continue;    // drums
		FLine& Line = Lines.FindOrAdd(Note.Line);
		Line.Sum += Note.Midi;
		++Line.Count;
	}
	TMap<int32, int32> Hands;
	bool bRight = false, bLeft = false;
	for (const auto& Pair : Lines)
	{
		const FString* Name = Names.Find(Pair.Key / 16);
		if (!Name) continue;
		TArray<FString> Words;
		FString Plain = Name->ToLower();
		for (TCHAR& C : Plain.GetCharArray()) if (C && !FChar::IsAlnum(C)) C = TEXT(' ');
		Plain.ParseIntoArrayWS(Words);
		const bool bR = Words.Contains(TEXT("right")) || Words.Contains(TEXT("rh"));
		const bool bL = Words.Contains(TEXT("left")) || Words.Contains(TEXT("lh"));
		if (bR == bL) continue;
		Hands.Add(Pair.Key, bL ? 1 : 0);
		bRight |= bR;
		bLeft |= bL;
	}
	if (bRight && bLeft) return Hands;
	Hands.Reset();
	// A piano file with exactly two lines keeps one hand in each.
	if (Lines.Num() != 2) return Hands;
	TArray<int32> Ids;
	Lines.GetKeys(Ids);
	for (int32 Id : Ids)
	{
		const int32* Program = Programs.Find(Id);
		if (Program && !Performer::IsKeyboard(*Program)) return Hands;
	}
	const auto Mean = [&Lines](int32 Id) { return Lines[Id].Sum / Lines[Id].Count; };
	const bool bFirstHigher = Mean(Ids[0]) >= Mean(Ids[1]);
	Hands.Add(Ids[0], bFirstHigher ? 0 : 1);
	Hands.Add(Ids[1], bFirstHigher ? 1 : 0);
	return Hands;
}
}

FParsedScore USheetMusicParser::ParseMidiFile(const FString& AbsoluteFilePath)
{
	FParsedScore Out;

	TArray<uint8> Raw;
	if (!FFileHelper::LoadFileToArray(Raw, *AbsoluteFilePath))
	{
		Out.ErrorMessage = TEXT("Could not read file.");
		return Out;
	}

	int32 Pos = 0;

	// --- Header chunk ---
	if (Raw.Num() < 14
		|| Raw[0] != 'M' || Raw[1] != 'T' || Raw[2] != 'h' || Raw[3] != 'd')
	{
		Out.ErrorMessage = TEXT("Not a valid MIDI file (missing MThd).");
		return Out;
	}
	Pos = 4;

	const uint32 HeaderLen  = ReadU32BE(Raw, Pos); // should be 6
	const uint16 Format     = ReadU16BE(Raw, Pos);
	const uint16 NumTracks  = ReadU16BE(Raw, Pos);
	const uint16 Division   = ReadU16BE(Raw, Pos); // ticks per quarter-note

	if (HeaderLen < 6 || HeaderLen > uint32(Raw.Num() - 8) || (Division & 0x8000))
	{
		Out.ErrorMessage = TEXT("Invalid MIDI header or unsupported SMPTE division.");
		return Out;
	}
	Pos = 8 + int32(HeaderLen);
	if (Format > 1)
	{
		Out.ErrorMessage = TEXT("MIDI format 2 is not supported.");
		return Out;
	}

	// --- Collect note events across all tracks ---
	// We use absolute-tick note_on pairs.
	struct RawNote { int32 Midi; uint32 OnTick; uint32 OffTick; int32 Line; };
	TArray<RawNote> RawNotes;

	struct FRaw { uint32 Tick; uint8 Status, A, B; int32 Line; };
	TArray<FRaw> Events;
	TArray<TPair<uint32, uint32>> Tempos; // tick, microseconds per beat
	struct FSign { uint32 Tick; int32 Beats, BeatType; };
	struct FKeySign { uint32 Tick; int32 Fifths; };
	TArray<FSign> Signs;
	TArray<FKeySign> Keys;
	TMap<int32, FString> TrackNames;
	TMap<int32, int32> LinePrograms;      // a line is one channel of one track

	for (int32 Track = 0; Track < (int32)NumTracks; ++Track)
	{
		// Find 'MTrk'
		while (Pos + 8 <= Raw.Num())
		{
			if (Raw[Pos] == 'M' && Raw[Pos+1] == 'T'
			    && Raw[Pos+2] == 'r' && Raw[Pos+3] == 'k')
			{
				break;
			}
			++Pos;
		}
		if (Pos + 8 > Raw.Num()) break;
		Pos += 4; // skip 'MTrk'

		const uint32 TrackLen = ReadU32BE(Raw, Pos);
		if (TrackLen > uint32(Raw.Num() - Pos))
		{
			Out.ErrorMessage = TEXT("Truncated MIDI track.");
			return Out;
		}
		const int32 TrackEnd  = Pos + TrackLen;

		uint32 AbsTick  = 0;
		uint8  RunStatus = 0;

		TMap<int32, uint32> NoteOnTick; // channel and pitch → absolute tick

		while (Pos < TrackEnd && Pos < Raw.Num())
		{
			AbsTick += ReadVarLen(Raw, Pos);

			if (Pos >= TrackEnd) break;

			uint8 StatusByte = Raw[Pos];

			if (StatusByte & 0x80)
			{
				RunStatus = StatusByte;
				++Pos;
			}
			else
			{
				// Running status — re-use last status byte, don't advance
				StatusByte = RunStatus;
			}

			const uint8 MsgType = StatusByte & 0xF0;
			const uint8 Channel = StatusByte & 0x0F;

			if (MsgType == 0x90 || MsgType == 0x80) // note on / note off
			{
				if (Pos + 1 >= TrackEnd) break;
				const uint8 Note = Raw[Pos++];
				const uint8 Vel  = Raw[Pos++];

				const int32 NoteKey = Channel * 128 + Note;
				const bool bNoteOn = (MsgType == 0x90 && Vel > 0);
				Events.Add({AbsTick, uint8((bNoteOn ? 0x90 : 0x80) | Channel), Note, Vel, Track * 16 + Channel});

				if (bNoteOn)
				{
					NoteOnTick.Add(NoteKey, AbsTick);
				}
				else
				{
					if (uint32* OnTick = NoteOnTick.Find(NoteKey))
					{
						RawNote Rn;
						Rn.Midi    = Note;
						Rn.OnTick  = *OnTick;
						Rn.OffTick = AbsTick;
						Rn.Line    = Track * 16 + Channel;
						RawNotes.Add(Rn);
						NoteOnTick.Remove(NoteKey);
					}
				}
			}
			else if (MsgType == 0xA0 || MsgType == 0xB0 || MsgType == 0xE0)
			{
				if (Pos + 1 >= TrackEnd) break;
				if (MsgType != 0xA0) Events.Add({AbsTick, StatusByte, Raw[Pos], Raw[Pos + 1], 0});
				Pos += 2; // two data bytes
			}
			else if (MsgType == 0xC0 || MsgType == 0xD0)
			{
				if (Pos >= TrackEnd) break;
				if (MsgType == 0xC0)
				{
					Events.Add({AbsTick, StatusByte, Raw[Pos], 0, 0});
					LinePrograms.Add(Track * 16 + Channel, Raw[Pos]);
				}
				Pos += 1; // one data byte
			}
			else if (StatusByte == 0xFF) // Meta event
			{
				if (Pos >= TrackEnd) break;
				const uint8 MetaType = Raw[Pos++];
				const uint32 MetaLen = ReadVarLen(Raw, Pos);

				if (Pos > TrackEnd || MetaLen > uint32(TrackEnd - Pos)) break;
				if (MetaType == 0x51 && MetaLen == 3) // Set Tempo
				{
					Tempos.Emplace(AbsTick,
						((uint32)Raw[Pos] << 16) |
						((uint32)Raw[Pos+1] << 8) |
						 (uint32)Raw[Pos+2]);
				}
				if (MetaType == 0x58 && MetaLen >= 2 && Raw[Pos] > 0 && Raw[Pos+1] <= 5) Signs.Add({AbsTick, Raw[Pos], 1 << Raw[Pos+1]});
				if (MetaType == 0x59 && MetaLen == 2) Keys.Add({AbsTick, FMath::Clamp((int32)(int8)Raw[Pos], -7, 7)});
				if (MetaType == 0x03)
				{
					FString& Name = TrackNames.FindOrAdd(Track);
					for (uint32 i = 0; i < MetaLen; ++i) Name.AppendChar(TCHAR(Raw[Pos + i]));
				}
				Pos += (int32)MetaLen;
			}
			else if (StatusByte == 0xF0 || StatusByte == 0xF7) // SysEx
			{
				const uint32 SysLen = ReadVarLen(Raw, Pos);
				if (Pos > TrackEnd || SysLen > uint32(TrackEnd - Pos)) break;
				Pos += (int32)SysLen;
			}
		}

		Pos = TrackEnd; // advance past this track regardless
	}

	if (RawNotes.IsEmpty())
	{
		Out.ErrorMessage = TEXT("No complete playable notes in MIDI file.");
		return Out;
	}
	if (Division == 0)
	{
		Out.ErrorMessage = TEXT("Invalid MIDI division.");
		return Out;
	}

	Tempos.RemoveAll([](const TPair<uint32, uint32>& P){return P.Value == 0;});
	Tempos.StableSort([](const TPair<uint32, uint32>& A, const TPair<uint32, uint32>& B) { return A.Key < B.Key; });
	Out.BPM = Tempos.IsEmpty() || Tempos[0].Key != 0 ? 120.f : 60000000.f / (float)Tempos[0].Value;
	const float TicksPerBeat = (float)Division;
	const TMap<int32, int32> Hands = FindHands(RawNotes, TrackNames, LinePrograms);
	const auto HandOf = [&Hands](int32 Line) { const int32* Hand = Hands.Find(Line); return Hand ? *Hand : -1; };

	// Keep the performance itself: velocities, pedal and every tempo change.
	Events.StableSort([](const FRaw& A, const FRaw& B) { return A.Tick < B.Tick; });
	double Seconds = 0, PerTick = .5 / Division;
	uint32 LastTick = 0;
	int32 NextTempo = 0;
	Out.MidiClock.push_back({0, 0});
	for (const FRaw& Event : Events)
	{
		while (NextTempo < Tempos.Num() && Tempos[NextTempo].Key <= Event.Tick)
		{
			Seconds += (Tempos[NextTempo].Key - LastTick) * PerTick;
			LastTick = Tempos[NextTempo].Key;
			PerTick = Tempos[NextTempo++].Value * 1e-6 / Division;
			if (Seconds > Out.MidiClock.back().Time) Out.MidiClock.push_back({Seconds, double(LastTick) / Division});
		}
		Seconds += (Event.Tick - LastTick) * PerTick;
		LastTick = Event.Tick;
		FRecordedEvent& Replay = Out.Performance.AddDefaulted_GetRef();
		const uint8 Type = Event.Status & 0xF0;
		Replay.TimestampSeconds = Seconds;
		Replay.MidiNote = Event.A;
		Replay.Velocity = Event.B;
		Replay.bIsNoteOn = Type == 0x90;
		Replay.Channel = Event.Status & 0x0F;
		Replay.Status = Type == 0x90 || Type == 0x80 ? 0 : Type;
		if (Replay.Status == 0) Replay.Hand = HandOf(Event.Line);
	}

	Out.MidiClock.push_back({Seconds + PerTick * Division, 1. + double(LastTick) / Division});

	// Lay out the bars. MIDI stores time signatures, never bar lines.
	Signs.StableSort([](const FSign& A, const FSign& B) { return A.Tick < B.Tick; });
	Keys.StableSort([](const FKeySign& A, const FKeySign& B) { return A.Tick < B.Tick; });
	Out.bKeyKnown = !Keys.IsEmpty();
	{
		const double End = double(LastTick) / Division;
		int32 Beats = 4, BeatType = 4, Fifths = 0, NextSign = 0, NextKey = 0;
		for (double Beat = 0; Beat < End - .01 || Out.Written.Bars.empty();)
		{
			for (; NextSign < Signs.Num() && double(Signs[NextSign].Tick) / Division <= Beat + .01; ++NextSign)
			{
				Beats = Signs[NextSign].Beats;
				BeatType = Signs[NextSign].BeatType;
			}
			for (; NextKey < Keys.Num() && double(Keys[NextKey].Tick) / Division <= Beat + .01; ++NextKey) Fifths = Keys[NextKey].Fifths;
			Performer::FBar Bar;
			Bar.Beat = Beat;
			Bar.BeatType = BeatType;
			Bar.Fifths = Fifths;
			Bar.Meter = Bar.Length = Beats * 4. / BeatType;
			// A signature in the middle of a bar ends it early.
			if (NextSign < Signs.Num()) Bar.Length = FMath::Min(Bar.Length, double(Signs[NextSign].Tick) / Division - Beat);
			Out.Written.Bars.push_back(Bar);
			Beat += Bar.Length;
		}
	}

	// Convert raw notes → FNoteEvent (beats)
	for (const RawNote& Rn : RawNotes)
	{
		FNoteEvent Ev;
		Ev.MidiNote      = Rn.Midi;
		Ev.StartBeat     = Rn.OnTick  / TicksPerBeat;
		Ev.DurationBeats = (Rn.OffTick - Rn.OnTick) / TicksPerBeat;
		Ev.DurationBeats = FMath::Max(Ev.DurationBeats, 0.01f);
		Ev.Hand          = HandOf(Rn.Line);
		Ev.Staff         = Ev.Hand >= 0 ? Ev.Hand : Rn.Midi < 60 ? 1 : 0;
		const auto Bar = std::upper_bound(Out.Written.Bars.begin(), Out.Written.Bars.end(), Ev.StartBeat + .001,
			[](double Beat, const Performer::FBar& X) { return Beat < X.Beat; });
		Ev.MeasureIndex  = FMath::Max(0, int32(Bar - Out.Written.Bars.begin()) - 1);
		Out.Notes.Add(Ev);
	}

	Out.Notes.Sort([](const FNoteEvent& A, const FNoteEvent& B)
	{
		return A.StartBeat < B.StartBeat;
	});

	Out.bSuccess = true;
	return Out;
}

// =============================================================================
// MusicXML parser
// =============================================================================

FParsedScore USheetMusicParser::ParseMusicXml(const FString& AbsoluteFilePath)
{
	FParsedScore ParseFailure;
	FXmlFile Xml;
	if (!Xml.LoadFile(AbsoluteFilePath))
	{
		ParseFailure.ErrorMessage = FString::Printf(TEXT("Failed to load XML: %s"), *Xml.GetLastError());
		return ParseFailure;
	}
	const FXmlNode* Root = Xml.GetRootNode();
	if (Root && Root->GetTag() != TEXT("score-partwise")) Root = Root->FindChildNode(TEXT("score-partwise"));
	if (!Root)
	{
		ParseFailure.ErrorMessage = TEXT("Not a score-partwise MusicXML file.");
		return ParseFailure;
	}
	return ParsePages({Root}, false);
}

namespace
{
/** Keep hands only where a part really has both, and settle the notes left without one. */
void FinishHands(TArray<TInBar<Performer::FNote>>& Notes, const std::vector<int>& Programs)
{
	struct FPartHands { bool bLeft = false; double Sum = 0; int32 Count = 0; };
	TMap<int32, FPartHands> Parts;
	for (const auto& Note : Notes)
	{
		if (!Performer::IsKeyboard(Programs[Note.Item.Part])) continue;
		FPartHands& Part = Parts.FindOrAdd(Note.Item.Part);
		Part.bLeft |= Note.Item.Hand == 1;
		Part.Sum += Note.Item.Pitch;
		++Part.Count;
	}
	bool bAny = false;
	for (const auto& Pair : Parts) bAny |= Pair.Value.bLeft;
	// Some editors export each hand as a part of its own.
	int32 Right = INDEX_NONE, Left = INDEX_NONE;
	if (!bAny && Parts.Num() == 2)
	{
		TArray<int32> Ids;
		Parts.GetKeys(Ids);
		const bool bFirstHigher = Parts[Ids[0]].Sum / Parts[Ids[0]].Count >= Parts[Ids[1]].Sum / Parts[Ids[1]].Count;
		Right = Ids[bFirstHigher ? 0 : 1];
		Left = Ids[bFirstHigher ? 1 : 0];
	}
	for (auto& Note : Notes)
	{
		const FPartHands* Part = Parts.Find(Note.Item.Part);
		if (!Part) Note.Item.Hand = -1;
		else if (Part->bLeft) { if (Note.Item.Hand < 0) Note.Item.Hand = FMath::Min(Note.Item.Staff, 1); }
		else Note.Item.Hand = Note.Item.Part == Right ? 0 : Note.Item.Part == Left ? 1 : -1;
	}
}

/** A printed note value in quarter notes, without its dots. */
double PrintedValue(const FString& Type)
{
	static const TMap<FString, double> Values = {{TEXT("breve"), 8.}, {TEXT("whole"), 4.}, {TEXT("half"), 2.}, {TEXT("quarter"), 1.},
		{TEXT("eighth"), .5}, {TEXT("16th"), .25}, {TEXT("32nd"), .125}, {TEXT("64th"), .0625}, {TEXT("128th"), .03125}, {TEXT("256th"), .015625}};
	const double* Value = Values.Find(Type);
	return Value ? *Value : 0.;
}

/** Decides when the chords of recognized bars are played. */
void FindRhythm(std::vector<Rhythm::FBar>& Bars)
{
	Rhythm::FDecoder Decoder;
	TArray<uint8> Model;
	const FString ModelPath = VisionPaths::Private(TEXT("Tools/PdfScores/rhythm-model.bin"));
	// The model was trained on performances under a non-commercial licence, so only the maintainer's own build has it.
	if (ModelPath.IsEmpty() || !FFileHelper::LoadFileToArray(Model, *ModelPath) || !Decoder.Load(Model.GetData(), (size_t)Model.Num()))
	{
		if (VisionPaths::bExperiments) UE_LOG(LogTemp, Warning, TEXT("No rhythm model in Private/Tools/PdfScores. Using the simpler repair."));
		Rhythm::Repair(Bars);
		return;
	}
	TArray<uint8> Decoded;
	Decoded.SetNumZeroed((int32)Bars.size());
	const std::vector<double> Lengths = Rhythm::FDecoder::Lengths(Bars);
	std::vector<Rhythm::FDecoder::FWeights> Weights(Bars.size());
	ParallelFor((int32)Bars.size(), [&](int32 i) { Weights[i] = Decoder.Weigh(Bars[i], Lengths); });
	Rhythm::FDecoder::FindMeters(Bars, Weights, Lengths);
	ParallelFor((int32)Bars.size(), [&](int32 i) { Decoded[i] = Decoder.Decode(Bars[i]); });
	// Empty bars, and bars crowded beyond the model's reach.
	std::vector<Rhythm::FBar> Others;
	for (int32 i = 0; i < Decoded.Num(); ++i) if (!Decoded[i]) Others.push_back(Bars[i]);
	Rhythm::Repair(Others);
	for (int32 i = 0, k = 0; i < Decoded.Num(); ++i) if (!Decoded[i]) Bars[i] = Others[k++];
}

/** Reads one score that may be split over several files, such as the pages of a PDF. */
FParsedScore ParsePages(const TArray<const FXmlNode*>& Roots, bool bRecognized, TArray<int32>* FirstBars)
{
	FParsedScore Out;
	Out.BPM = 120.f;

	float CurrentBeat   = 0.f;
	int32 Divisions     = 1;    // <divisions> per quarter note
	int32 MeasureIndex  = 0;
	int32 StaffNumber   = 0;
	Performer::FScore& Written = Out.Written;

	TArray<TInBar<Performer::FNote>> Notes;
	TArray<uint8> Ties;                       // 1 starts, 2 stops
	TArray<double> PrintedAt;                 // per note, its place across the page, or -1
	TArray<TInBar<Performer::FSheetNote>> Sheet;
	TArray<int32> SheetChord;                 // like ChordOf
	TArray<FIntVector> Unprinted;              // rests the file hides: part, bar, staff
	TArray<TInBar<Performer::FDynamic>> Dynamics;
	TArray<TInBar<Performer::FDynamic>> Accents;
	TArray<TInBar<Performer::FPedal>> Pedals;
	TArray<TInBar<Performer::FTempo>> Tempos;
	TArray<TInBar<Performer::FTechnique>> Techniques;
	TArray<FSlurEdge> SlurEdges;
	TArray<FWedgeEdge> Wedges, WordWedges;
	TArray<FTempoWord> TempoWords;
	TArray<Performer::FBar> Bars;
	const auto BarOf = [&Bars](int32 Index) -> Performer::FBar& { if (Bars.Num() <= Index) Bars.SetNum(Index + 1); return Bars[Index]; };
	TArray<FClefChange> Clefs;
	TArray<FOctaveEdge> OctaveEdges;
	TArray<FSignOfPart> Signs;
	int32 BeamGroups = 0, MostStaves = 1;

	// Store offsets within each measure first. All parts share bar lines,
	// even when recognition has omitted a measure from one part.
	TArray<float> MeasureLengths;
	// What a recognized page shows, for the rhythm repair.
	std::vector<Rhythm::FBar> Seen;
	TArray<int32> ChordOf;                    // per note, INDEX_NONE for a grace note

	// Pages after the first repeat the key but not the time signature.
	int32 CarriedFifths = 0, CarriedBeatType = 4;
	double CarriedMeter = 0;

	for (const FXmlNode* ScoreRoot : Roots)
	{
	const int32 FirstMeasure = MeasureLengths.Num();
	if (FirstBars) FirstBars->Add(FirstMeasure);
	TMap<FString, int32> FirstPartBars;

	// Instruments. Audiveris labels any stray single staff "Voice". Without words
	// to sing it is a fragment of the piano part, and plays there.
	bool bAudiveris = false;
	if (const FXmlNode* Identification = ScoreRoot->FindChildNode(TEXT("identification")))
		if (const FXmlNode* Encoding = Identification->FindChildNode(TEXT("encoding")))
			for (const FXmlNode* Entry : Encoding->GetChildrenNodes())
				if (Entry->GetTag() == TEXT("software") && Entry->GetContent().Contains(TEXT("Audiveris"))) bAudiveris = true;
	struct FPart { int32 Index = INDEX_NONE, Source = INDEX_NONE, Program = 0; bool bLyrics = false, bStrayVoice = false; int32 Transpose = 0; };
	TMap<FString, FPart> Parts;
	if (const FXmlNode* List = ScoreRoot->FindChildNode(TEXT("part-list")))
	{
		for (const FXmlNode* Entry : List->GetChildrenNodes())
		{
			if (Entry->GetTag() != TEXT("score-part")) continue;
			FPart Info;
			Info.bStrayVoice = bAudiveris && ChildText(Entry, TEXT("part-name")).Equals(TEXT("Voice"), ESearchCase::IgnoreCase);
			const FString Program = ChildText(Entry->FindChildNode(TEXT("midi-instrument")), TEXT("midi-program"));
			Info.Program = Program.IsEmpty() ? ProgramFromName(ChildText(Entry, TEXT("part-name")).ToLower())
				: FMath::Clamp(FCString::Atoi(*Program) - 1, 0, 127);
			Parts.Add(Entry->GetAttribute(TEXT("id")), Info);
		}
	}
	int32 PianoPart = INDEX_NONE, PartCount = 0;
	bool bPianoFragments = bRecognized && bAudiveris, bHasVoice = false;
	for (const FXmlNode* Part : ScoreRoot->GetChildrenNodes())
	{
		if (Part->GetTag() != TEXT("part")) continue;
		FPart& Info = Parts.FindOrAdd(Part->GetAttribute(TEXT("id")));
		Info.Source = Info.Index = PartCount++;
		for (const FXmlNode* Measure : Part->GetChildrenNodes())
			for (const FXmlNode* Note : Measure->GetChildrenNodes())
				if (!Info.bLyrics && Note->GetTag() == TEXT("note") && Note->FindChildNode(TEXT("lyric"))) Info.bLyrics = true;
		if (PianoPart == INDEX_NONE && Performer::IsKeyboard(Info.Program)) PianoPart = Info.Index;
		bHasVoice |= Info.bStrayVoice;
		if (Info.bLyrics || (!Info.bStrayVoice && Info.Program != 0)) bPianoFragments = false;
	}
	// In solo piano scans the same instrument can be P4 on one page, P1 on the
	// next and split across lyricless "Voice" parts on a third. Keep one patch,
	// but keep the source staves and beams separate for the rhythm solver.
	if (bPianoFragments && bHasVoice)
	{
		PartCount = 1;
		PianoPart = 0;
		for (auto& Pair : Parts)
		{
			Pair.Value.Index = 0;
			Pair.Value.Program = 0;
		}
	}
	const int32 KnownParts = (int32)Written.Programs.size();
	Written.Programs.resize(FMath::Max3(PartCount, KnownParts, 1), 0);
	for (auto& Pair : Parts)
	{
		FPart& Info = Pair.Value;
		if (Info.Index >= KnownParts && Info.Index < PartCount) Written.Programs[Info.Index] = Info.Program;
		if (Info.bStrayVoice && !Info.bLyrics && PianoPart != INDEX_NONE) Info.Index = PianoPart;
	}

	bool bFirstPart = true;
	// Iterate parts → measures → notes
	for (const FXmlNode* Part : ScoreRoot->GetChildrenNodes())
	{
		if (Part->GetTag() != TEXT("part")) continue;

		FPart& Info = Parts.FindChecked(Part->GetAttribute(TEXT("id")));
		const int32 PartIndex = Info.Index;
		CurrentBeat  = 0.f;
		MeasureIndex = FirstMeasure;
		Divisions = 1;
		int32 Fifths = CarriedFifths, BeatType = CarriedBeatType;
		double Meter = CarriedMeter;
		int32 BeamCount = 0;
		bool bHiddenStaff = false;
		uint32 OpenEnding = 0;

		for (const FXmlNode* Measure : Part->GetChildrenNodes())
		{
			if (Measure->GetTag() != TEXT("measure")) continue;

			const FString Number = Measure->GetAttribute(TEXT("number"));
			if (!Number.IsEmpty())
			{
				if (bFirstPart) FirstPartBars.FindOrAdd(Number, MeasureIndex);
				else if (const int32* Bar = FirstPartBars.Find(Number))
					MeasureIndex = FMath::Max(MeasureIndex, *Bar);
			}
			CurrentBeat = 0.f;
			const float MeasureStartBeat = 0.f;
			float MeasureEnd = CurrentBeat;
			float ChordStart = CurrentBeat;
			int32 ChordArpeggio = 0;
			int32 GraceCount = 0;                 // small notes of this bar so far. Turned around below, when every beat is known
			int32 ChordIndex = INDEX_NONE;
			TMap<int32, int32> OpenBeams;
			TMap<int32, double> VoiceEnds;
			TMap<int32, int32> SheetBeams;            // by voice and size
			TMap<int32, int32> BeamStems;             // which way the stems of a beam went at its start
			int32 FirstOfChord = INDEX_NONE, FirstOnSheet = INDEX_NONE;
			if (bFirstPart)
			{
				Performer::FBar& Bar = BarOf(MeasureIndex);
				Bar.Width = FCString::Atof(*Measure->GetAttribute(TEXT("width"))) / 10.f;
				if (const FXmlNode* Print = Measure->FindChildNode(TEXT("print")))
					Bar.bSystem = Print->GetAttribute(TEXT("new-system")) == TEXT("yes") || Print->GetAttribute(TEXT("new-page")) == TEXT("yes");
				if (MeasureIndex == FirstMeasure) Bar.bSystem = true;
			}
			if (bRecognized && (int32)Seen.size() <= MeasureIndex) Seen.resize(MeasureIndex + 1);

			for (const FXmlNode* Child : Measure->GetChildrenNodes())
			{
				if (Child->GetTag() == TEXT("barline") && bFirstPart)
				{
					const bool bLeft = Child->GetAttribute(TEXT("location")) == TEXT("left");
					const FString Style = ChildText(Child, TEXT("bar-style"));
					if (!Style.IsEmpty() && !Child->FindChildNode(TEXT("repeat")))
					{
						if (!bLeft) BarOf(MeasureIndex).Line = LineOf(Style);
						else if (MeasureIndex > 0 && LineOf(Style) != Performer::FBar::Plain) BarOf(MeasureIndex - 1).Line = LineOf(Style);
					}
					if (const FXmlNode* Ending = Child->FindChildNode(TEXT("ending")))
					{
						const FString Kind = Ending->GetAttribute(TEXT("type"));
						const uint32 Passes = PassesOf(Ending->GetAttribute(TEXT("number")));
						Performer::FBar& Bar = BarOf(MeasureIndex);
						if (Kind == TEXT("start")) { OpenEnding = Passes; Bar.Ending = Passes; Bar.bEndingStart = true; }
						else
						{
							if (!Bar.Ending) Bar.Ending = OpenEnding ? OpenEnding : Passes;
							Bar.bEndingStop = true;
							Bar.bEndingOpen = Kind == TEXT("discontinue");
							OpenEnding = 0;
						}
					}
					if (const FXmlNode* Repeat = Child->FindChildNode(TEXT("repeat")))
					{
						Performer::FBar& Bar = BarOf(MeasureIndex);
						if (Repeat->GetAttribute(TEXT("direction")) == TEXT("forward")) Bar.bRepeatStart = true;
						else
						{
							Bar.bRepeatEnd = true;
							const FString Times = Repeat->GetAttribute(TEXT("times"));
							if (!Times.IsEmpty()) Bar.Times = FMath::Clamp(FCString::Atoi(*Times), 1, 9);
						}
					}
				}

				// <attributes>
				if (Child->GetTag() == TEXT("attributes"))
				{
					if (Child->FindChildNode(TEXT("staves"))) MostStaves = FMath::Max(MostStaves, FCString::Atoi(*ChildText(Child, TEXT("staves"))));
					for (const FXmlNode* Clef : Child->GetChildrenNodes())
					{
						if (Clef->GetTag() != TEXT("clef")) continue;
						const FString Sign = ChildText(Clef, TEXT("sign"));
						const int32 Line = FCString::Atoi(*ChildText(Clef, TEXT("line")));
						const int32 Code = Sign == TEXT("G") ? 0 : Sign == TEXT("F") ? 1 : Sign == TEXT("C") ? (Line == 4 ? 3 : 2) : INDEX_NONE;
						if (Code != INDEX_NONE) Clefs.Add({CurrentBeat, MeasureIndex, PartIndex, FMath::Max(0, FCString::Atoi(*Clef->GetAttribute(TEXT("number"))) - 1), Code});
					}
					if (const FXmlNode* Details = Child->FindChildNode(TEXT("staff-details")))
						bHiddenStaff = Details->GetAttribute(TEXT("print-object")) == TEXT("no");
					if (const FXmlNode* DivNode = Child->FindChildNode(TEXT("divisions")))
					{
						Divisions = FCString::Atoi(*DivNode->GetContent());
						if (Divisions <= 0) Divisions = 1;
					}
					if (const FXmlNode* Key = Child->FindChildNode(TEXT("key")))
						Fifths = FMath::Clamp(FCString::Atoi(*ChildText(Key, TEXT("fifths"))), -7, 7);
					if (const FXmlNode* Time = Child->FindChildNode(TEXT("time")))
					{
						BeatType = FMath::Clamp(FCString::Atoi(*ChildText(Time, TEXT("beat-type"))), 1, 32);
						Meter = FCString::Atoi(*ChildText(Time, TEXT("beats"))) * 4. / BeatType;
						if (bRecognized && Meter > 0.) Seen[MeasureIndex].Printed = Meter;
						if (bFirstPart && Time->GetAttribute(TEXT("print-object")) != TEXT("no"))
						{
							const FString Symbol = Time->GetAttribute(TEXT("symbol"));
							BarOf(MeasureIndex).Sign = Symbol == TEXT("common") ? Performer::FBar::Common : Symbol == TEXT("cut") ? Performer::FBar::Cut : Performer::FBar::Figures;
						}
					}
					if (const FXmlNode* Transpose = Child->FindChildNode(TEXT("transpose")))
						Info.Transpose = FCString::Atoi(*ChildText(Transpose, TEXT("chromatic")))
							+ 12 * FCString::Atoi(*ChildText(Transpose, TEXT("octave-change")));
				}

				// <direction>: tempo, dynamics, hairpins, pedal and words
				if (Child->GetTag() == TEXT("direction") || Child->GetTag() == TEXT("sound"))
				{
					const double At = CurrentBeat + FCString::Atod(*ChildText(Child, TEXT("offset"))) / Divisions;
					bool bTempo = false;
					const auto Technique = [&](int32 Control, int32 Value)
					{
						Techniques.Add({{At, PartIndex, Control, Value}, MeasureIndex});
					};
					const int32 Patch = Written.Programs[PartIndex];
					const bool bBowed = (Patch >= 40 && Patch <= 44) || Patch == 48 || Patch == 49;
					const FXmlNode* Sound = Child->GetTag() == TEXT("sound") ? Child : Child->FindChildNode(TEXT("sound"));
					if (Sound && bFirstPart)
					{
						uint8& Jump = BarOf(MeasureIndex).Jump;
						if (Sound->GetAttribute(TEXT("dacapo")) == TEXT("yes")) Jump |= Performer::FBar::DaCapo;
						if (!Sound->GetAttribute(TEXT("dalsegno")).IsEmpty()) Jump |= Performer::FBar::DalSegno;
						if (!Sound->GetAttribute(TEXT("tocoda")).IsEmpty()) Jump |= Performer::FBar::ToCoda;
						if (!Sound->GetAttribute(TEXT("fine")).IsEmpty()) Jump |= Performer::FBar::Fine;
						if (!Sound->GetAttribute(TEXT("segno")).IsEmpty()) Jump |= Performer::FBar::Segno;
						if (!Sound->GetAttribute(TEXT("coda")).IsEmpty()) Jump |= Performer::FBar::Coda;
					}
					const int32 BeforeDynamics = Dynamics.Num(), BeforePedals = Pedals.Num(), BeforeAccents = Accents.Num();
					if (Sound)
					{
						const FString TempoStr = Sound->GetAttribute(TEXT("tempo"));
						if (!TempoStr.IsEmpty() && FCString::Atof(*TempoStr) > 0.f)
						{
							Tempos.Add({{At, FCString::Atof(*TempoStr)}, MeasureIndex});
							bTempo = true;
						}
					}
					const int32 Staff = FMath::Max(0, FCString::Atoi(*ChildText(Child, TEXT("staff"))) - 1);
					const bool bAbove = Child->GetAttribute(TEXT("placement")) == TEXT("above");
					for (const FXmlNode* Type : Child->GetChildrenNodes())
					{
						if (Type->GetTag() != TEXT("direction-type")) continue;
						for (const FXmlNode* Sign : Type->GetChildrenNodes())
						{
							const FString& Tag = Sign->GetTag();
							const FString Kind = Sign->GetAttribute(TEXT("type"));
							const FString Where = Sign->GetAttribute(TEXT("default-y"));
							// What the page shows, beside what it means.
							const auto Show = [&](Performer::FSheetSign::EKind Shape, const FString& Words, int32 Number = 0, int32 Edge = 0)
							{
								FSignOfPart& Entry = Signs.AddDefaulted_GetRef();
								Entry.Item.Kind = Shape;
								Entry.Item.Beat = Entry.Item.End = At;
								Entry.Item.Staff = Staff;
								Entry.Item.bAbove = bAbove;
								Entry.Item.Height = Where.IsEmpty() ? 0.f : FCString::Atof(*Where) / 10.f + 2.f;
								Entry.Item.Text = TCHAR_TO_UTF8(*Words);
								Entry.Bar = MeasureIndex; Entry.Part = PartIndex; Entry.Number = Number; Entry.Kind = Edge;
							};
							if (Tag == TEXT("segno")) Show(Performer::FSheetSign::Segno, FString());
							if (Tag == TEXT("coda")) Show(Performer::FSheetSign::Coda, FString());
							if (Tag == TEXT("symbol") && Sign->GetContent().Contains(TEXT("fermata"))) Show(Performer::FSheetSign::Fermata, FString());
							if (Tag == TEXT("octave-shift"))
							{
								const int32 Octaves = FCString::Atoi(*Sign->GetAttribute(TEXT("size"))) == 15 ? 2 : 1;
								const int32 Way = Kind == TEXT("down") ? Octaves : Kind == TEXT("up") ? -Octaves : 0;
								if (Kind != TEXT("continue")) OctaveEdges.Add({At, MeasureIndex, PartIndex, Staff, FCString::Atoi(*Sign->GetAttribute(TEXT("number"))), Way});
							}
							if (Tag == TEXT("dynamics"))
							{
								for (const FXmlNode* Mark : Sign->GetChildrenNodes())
								{
									Show(Performer::FSheetSign::Dynamic, Mark->GetTag() == TEXT("other-dynamics") ? Mark->GetContent().TrimStartAndEnd() : Mark->GetTag());
									const FString& Name = Mark->GetTag();
									Performer::FDynamic Dynamic{At, PartIndex, Staff, LevelOf(Name), bAbove};
									if (Dynamic.Level > -9.f) Dynamics.Add({Dynamic, MeasureIndex});
									else if (Name.Contains(TEXT("f")) && Name != TEXT("pf")) Accents.Add({Dynamic, MeasureIndex});
									if (Name == TEXT("fp") || Name == TEXT("sfp") || Name == TEXT("sfzp"))
									{
										Dynamic.Level = 2.f; Dynamic.Beat += .05;
										Dynamics.Add({Dynamic, MeasureIndex});
									}
								}
							}
							else if (Tag == TEXT("wedge"))
							{
								const int32 Id = FCString::Atoi(*Sign->GetAttribute(TEXT("number")));
								const int32 Way = Kind == TEXT("crescendo") ? 1 : Kind == TEXT("diminuendo") ? -1 : 0;
								if (Kind != TEXT("continue"))
								{
									Wedges.Add({At, MeasureIndex, PartIndex, Id, Way});
									Show(Way < 0 ? Performer::FSheetSign::Fade : Performer::FSheetSign::Grow, FString(), Id, Way ? 1 : -1);
								}
							}
							else if (Tag == TEXT("pedal"))
							{
								const bool bDown = Kind == TEXT("start") || Kind == TEXT("resume") || Kind == TEXT("change");
								if (bDown || Kind == TEXT("stop")) Show(bDown ? Performer::FSheetSign::Pedal : Performer::FSheetSign::PedalUp, FString());
								if (Kind == TEXT("change")) Pedals.Add({{At, PartIndex, false}, MeasureIndex});
								if (Kind == TEXT("start") || Kind == TEXT("change") || Kind == TEXT("resume")) Pedals.Add({{At, PartIndex, true}, MeasureIndex});
								else if (Kind == TEXT("stop") || Kind == TEXT("discontinue")) Pedals.Add({{At, PartIndex, false}, MeasureIndex});
							}
							else if (Tag == TEXT("metronome") && !bTempo)
							{
								const FString Unit = ChildText(Sign, TEXT("beat-unit"));
								float Quarter = Unit == TEXT("whole") ? 4.f : Unit == TEXT("half") ? 2.f : Unit == TEXT("eighth") ? .5f : Unit == TEXT("16th") ? .25f : 1.f;
								if (Sign->FindChildNode(TEXT("beat-unit-dot"))) Quarter *= 1.5f;
								const float PerMinute = FCString::Atof(*ChildText(Sign, TEXT("per-minute")));
								if (PerMinute > 0.f) { Tempos.Add({{At, PerMinute * Quarter}, MeasureIndex}); bTempo = true; }
							}
							else if (Tag == TEXT("words"))
							{
								const FString Words = Sign->GetContent().ToLower();
								if (!Sign->GetContent().TrimStartAndEnd().IsEmpty())
								{
									Show(Performer::FSheetSign::Words, Sign->GetContent().TrimStartAndEnd());
									Performer::FSheetSign& Printed = Signs.Last().Item;
									const FString Slant = Sign->GetAttribute(TEXT("font-style")), Weight = Sign->GetAttribute(TEXT("font-weight"));
									if (!Slant.IsEmpty() || !Weight.IsEmpty())
										Printed.Style = (Slant == TEXT("italic") ? Performer::FSheetSign::Italic : 0) | (Weight == TEXT("bold") ? Performer::FSheetSign::Bold : 0);
									Printed.Size = FMath::Clamp(FCString::Atof(*Sign->GetAttribute(TEXT("font-size"))) / 5.f, 0.f, 5.f);
									Printed.Shift = FMath::Clamp(FCString::Atof(*Sign->GetAttribute(TEXT("relative-x"))) / 10.f, -14.f, 14.f);
								}
								const float Named = TempoFromWords(Words);
								if (Performer::IsKeyboard(Patch))
								{
									if (Words.Contains(TEXT("una corda"))) Technique(67, 127);
									if (Words.Contains(TEXT("tre corde")) || Words.Contains(TEXT("tutte le corde"))) Technique(67, 0);
								}
								if (bBowed)
								{
									if (Words.StartsWith(TEXT("pizz"))) Technique(-1, 45);
									if (Words.StartsWith(TEXT("arco"))) Technique(-1, Patch);
								}
								if (Words.Contains(TEXT("senza vibr")) || Words.Contains(TEXT("non vibr"))) Technique(105, 1);
								else if (Words.StartsWith(TEXT("vibr")) || Words.Contains(TEXT("con vibr"))) Technique(105, 0);
								if (Words.Contains(TEXT("a tempo")) || Words.Contains(TEXT("tempo i"))) TempoWords.Add({At, MeasureIndex, 0.f});
								else if (Words.StartsWith(TEXT("rit")) || Words.StartsWith(TEXT("rall")) || Words.Contains(TEXT("ritard"))) TempoWords.Add({At, MeasureIndex, .74f});
								else if (Words.Contains(TEXT("accel")) || Words.Contains(TEXT("stringendo"))) TempoWords.Add({At, MeasureIndex, 1.25f});
								else if (Named > 0.f && !bTempo) { Tempos.Add({{At, Named}, MeasureIndex}); bTempo = true; }
								if (Words.Contains(TEXT("decresc")) || Words.StartsWith(TEXT("dim"))) WordWedges.Add({At, MeasureIndex, PartIndex, 0, -1});
								else if (Words.Contains(TEXT("cresc"))) WordWedges.Add({At, MeasureIndex, PartIndex, 0, 1});
							}
						}
					}
					if (Sound)
					{
						// Prefer the engraved sign if both forms are present.
						const float Percent = FCString::Atof(*Sound->GetAttribute(TEXT("dynamics")));
						if (Percent > 0 && BeforeDynamics == Dynamics.Num() && BeforeAccents == Accents.Num())
							Dynamics.Add({{At, PartIndex, Staff, FMath::Clamp((Percent * .9f - 22) / 13.4f, -.6f, 7.5f), bAbove}, MeasureIndex});
						const FString Damper = Sound->GetAttribute(TEXT("damper-pedal"));
						if (!Damper.IsEmpty() && BeforePedals == Pedals.Num())
							Pedals.Add({{At, PartIndex, Damper == TEXT("yes") || FCString::Atof(*Damper) >= 50}, MeasureIndex});
						const FString Pizz = Sound->GetAttribute(TEXT("pizzicato"));
						if (bBowed && !Pizz.IsEmpty()) Technique(-1, Pizz == TEXT("yes") ? 45 : Patch);
						const FString Soft = Sound->GetAttribute(TEXT("soft-pedal"));
						if (!Soft.IsEmpty()) Technique(67, Soft == TEXT("yes") || FCString::Atof(*Soft) >= 50 ? 127 : 0);
					}
				}

				// Each voice can rewind to the same measure origin.
				const bool bBackup = Child->GetTag() == TEXT("backup");
				if (bBackup || Child->GetTag() == TEXT("forward"))
				{
					if (const FXmlNode* Duration = Child->FindChildNode(TEXT("duration")))
					{
						const float Beats = FCString::Atof(*Duration->GetContent()) / Divisions;
						CurrentBeat = FMath::Max(MeasureStartBeat, CurrentBeat + (bBackup ? -Beats : Beats));
						MeasureEnd = FMath::Max(MeasureEnd, CurrentBeat);
					}
					continue;
				}

				// <note>
				if (Child->GetTag() == TEXT("note"))
				{
					const bool bGrace    = (Child->FindChildNode(TEXT("grace")) != nullptr);
					const bool bIsRest   = (Child->FindChildNode(TEXT("rest")) != nullptr);
					const bool bIsChord  = (Child->FindChildNode(TEXT("chord")) != nullptr);
					// Whole rests on invisible parts are layout placeholders. They have
					// no X position and may span dozens of beats on a misread page.
					if (bRecognized && bIsRest && bHiddenStaff && Child->GetAttribute(TEXT("default-x")).IsEmpty()) continue;
					int32 DurationTicks  = 1;

					if (const FXmlNode* DurNode = Child->FindChildNode(TEXT("duration")))
					{
						DurationTicks = FMath::Max(1, FCString::Atoi(*DurNode->GetContent()));
					}

					const float DurationBeats = bGrace ? 0.f :
						(float)DurationTicks / (float)(Divisions);

					if (!bIsChord) { ChordStart = CurrentBeat; ChordArpeggio = 0; }
					MeasureEnd = FMath::Max(MeasureEnd, ChordStart + DurationBeats);

					if (bGrace) ChordIndex = INDEX_NONE;
					else if (bRecognized && !bIsChord)
					{
						Rhythm::FChord Chord;
						Chord.X = FCString::Atod(*Child->GetAttribute(TEXT("default-x")));
						Chord.bPlaced = !Child->GetAttribute(TEXT("default-x")).IsEmpty() && Child->GetAttribute(TEXT("print-object")) != TEXT("no")
							&& !Child->FindChildNode(TEXT("cue"));
						Chord.Type = PrintedValue(ChildText(Child, TEXT("type")));
						for (const FXmlNode* Dot : Child->GetChildrenNodes()) Chord.Dots += Dot->GetTag() == TEXT("dot");
						if (const FXmlNode* Rest = Child->FindChildNode(TEXT("rest")))
							Chord.bWhole = Rest->GetAttribute(TEXT("measure")) == TEXT("yes") || Chord.Type <= 0.;
						Chord.Onset = ChordStart;
						Chord.Length = DurationBeats;
						Chord.Voice = Info.Source * 100 + FCString::Atoi(*ChildText(Child, TEXT("voice")));
						Chord.Staff = Info.Source * 10 + FCString::Atoi(*ChildText(Child, TEXT("staff")));
						Chord.bRest = bIsRest;
						Chord.bTuplet = Child->FindChildNode(TEXT("time-modification")) != nullptr;
						const double* Before = VoiceEnds.Find(Chord.Voice);
						Chord.bFollows = Before && FMath::Abs(*Before - Chord.Onset) < 1e-3;
						VoiceEnds.Add(Chord.Voice, Chord.Onset + Chord.Length);
						for (const FXmlNode* Beam : Child->GetChildrenNodes())
						{
							if (Beam->GetTag() != TEXT("beam") || Beam->GetAttribute(TEXT("number")) != TEXT("1")) continue;
							if (Beam->GetContent().TrimStartAndEnd() == TEXT("begin") || !OpenBeams.Contains(Chord.Voice)) OpenBeams.Add(Chord.Voice, Info.Source * 100000 + ++BeamCount);
							if (const int32* Open = OpenBeams.Find(Chord.Voice)) Chord.Beam = *Open;
							if (Beam->GetContent().TrimStartAndEnd() == TEXT("end")) OpenBeams.Remove(Chord.Voice);
						}
						ChordIndex = (int32)Seen[MeasureIndex].Chords.size();
						Seen[MeasureIndex].Chords.push_back(Chord);
					}

					Performer::FSheetNote Printed;
					Printed.Beat = ChordStart;
					Printed.Length = DurationBeats;
					Printed.Voice = PartIndex * 1000 + (bRecognized ? (Info.Source - PartIndex) * 100 : 0) + FCString::Atoi(*ChildText(Child, TEXT("voice")));
					Printed.bGrace = bGrace;
					{
						static const TCHAR* Types[] = {TEXT("whole"), TEXT("half"), TEXT("quarter"), TEXT("eighth"), TEXT("16th"), TEXT("32nd"), TEXT("64th"), TEXT("128th")};
						const FString Type = ChildText(Child, TEXT("type"));
						for (int32 i = 0; i < UE_ARRAY_COUNT(Types); ++i) if (Type == Types[i]) Printed.Type = i;
						for (const FXmlNode* Item : Child->GetChildrenNodes()) if (Item->GetTag() == TEXT("dot")) ++Printed.Dots;
						if (const FXmlNode* Ratio = Child->FindChildNode(TEXT("time-modification")))
						{
							Printed.Actual = FMath::Clamp(FCString::Atoi(*ChildText(Ratio, TEXT("actual-notes"))), 1, 99);
							Printed.Normal = FMath::Clamp(FCString::Atoi(*ChildText(Ratio, TEXT("normal-notes"))), 1, 99);
						}
						Printed.Bar = MeasureIndex;
						const FString Way = ChildText(Child, TEXT("stem"));
						Printed.Stem = Way == TEXT("up") ? 1 : Way == TEXT("down") ? -1 : 0;
						Printed.bPrinted = Child->FindChildNode(TEXT("accidental")) != nullptr;
						if (const FXmlNode* Small = Child->FindChildNode(TEXT("grace"))) Printed.bSlash = Small->GetAttribute(TEXT("slash")) == TEXT("yes");
						const int32 Line = Printed.Voice * 2 + (bGrace ? 1 : 0);
						if (!bIsChord)
						{
							for (const FXmlNode* Beam : Child->GetChildrenNodes())
							{
								if (Beam->GetTag() != TEXT("beam")) continue;
								const FString Word = Beam->GetContent().TrimStartAndEnd();
								const int32 Level = FMath::Max(1, FCString::Atoi(*Beam->GetAttribute(TEXT("number"))));
								if (Level == 1 && Word == TEXT("begin")) { BeamStems.Add(BeamGroups, Printed.Stem); SheetBeams.Add(Line, BeamGroups++); }
								else if (Level == 1 && !SheetBeams.Contains(Line))
								{
									// A beam that crosses the staves goes on in the voice of the other staff.
									int32 Group = INDEX_NONE, Score = INDEX_NONE;
									for (const auto& Open : SheetBeams)
									{
										const int32 Value = Open.Value + (BeamStems.FindRef(Open.Value) == Printed.Stem ? 1 << 24 : 0);    // the last one begun with stems this way
										if ((Open.Key & 1) == (Line & 1) && Value > Score) { Score = Value; Group = Open.Value; }
									}
									if (Group == INDEX_NONE) Group = BeamGroups++;
									SheetBeams.Add(Line, Group);
								}
								if (Word == TEXT("begin") || Word == TEXT("continue") || Word == TEXT("forward hook")) Printed.BeamRight = FMath::Max(Printed.BeamRight, Level);
								if (Word == TEXT("end") || Word == TEXT("continue") || Word == TEXT("backward hook")) Printed.BeamLeft = FMath::Max(Printed.BeamLeft, Level);
								if (const int32* Group = SheetBeams.Find(Line)) Printed.Beam = *Group;
								if (Level == 1 && Word == TEXT("end") && SheetBeams.Contains(Line))
								{
									const int32 Group = SheetBeams[Line];
									for (auto It = SheetBeams.CreateIterator(); It; ++It) if (It.Value() == Group) It.RemoveCurrent();
								}
							}
						}
						else if (FirstOnSheet != INDEX_NONE)
						{
							const Performer::FSheetNote& First = Sheet[FirstOnSheet].Item;
							Printed.Beam = First.Beam; Printed.BeamLeft = First.BeamLeft; Printed.BeamRight = First.BeamRight;
							if (!Printed.Stem) Printed.Stem = First.Stem;
						}
					}
					const bool bPrinted = Child->GetAttribute(TEXT("print-object")) != TEXT("no");
					if (bIsRest && !bPrinted) Unprinted.Add({PartIndex, MeasureIndex, FMath::Clamp(FCString::Atoi(*ChildText(Child, TEXT("staff"))) - 1, 0, 1)});
					if (bIsRest && bPrinted && !bGrace)
					{
						const FXmlNode* Rest = Child->FindChildNode(TEXT("rest"));
						Printed.bRest = true;
						Printed.bWholeBar = Rest->GetAttribute(TEXT("measure")) == TEXT("yes") || (Printed.Type <= 0 && Child->FindChildNode(TEXT("type")) == nullptr);
						Printed.Staff = FMath::Clamp(FCString::Atoi(*ChildText(Child, TEXT("staff"))) - 1, 0, 1);
						Printed.Source = -1 - PartIndex;     // the part, until the notes are joined
						const FString Step = ChildText(Rest, TEXT("display-step"));
						if (!Step.IsEmpty())
						{
							Printed.Step = FMath::Max(0, FString(TEXT("CDEFGAB")).Find(Step.ToUpper()));
							Printed.Octave = FCString::Atoi(*ChildText(Rest, TEXT("display-octave")));
							Printed.bPrinted = true;
						}
						else if (const FString Y = Child->GetAttribute(TEXT("relative-y")); !Y.IsEmpty()) Printed.Place = FCString::Atof(*Y) / 10.f;
						for (const FXmlNode* Item : Child->GetChildrenNodes())
							if (Item->GetTag() == TEXT("notations"))
								for (const FXmlNode* Sign : Item->GetChildrenNodes())
								{
									if (Sign->GetTag() == TEXT("fermata")) { Printed.Marks |= Performer::Fermata; Printed.MarksAbove = Sign->GetAttribute(TEXT("type")) == TEXT("inverted") ? -1 : 1; }
									if (Sign->GetTag() == TEXT("tuplet")) Printed.Tuplet |= TupletBits(Sign);
								}
						Sheet.Add({Printed, MeasureIndex});
						SheetChord.Add(ChordIndex);
					}

					if (!bIsRest)
					{
						const FXmlNode* PitchNode = Child->FindChildNode(TEXT("pitch"));
						if (PitchNode)
						{
							FString Step   = TEXT("C");
							int32   Octave = 4;
							int32   Alter  = 0;

							if (const FXmlNode* S = PitchNode->FindChildNode(TEXT("step")))
								Step = S->GetContent();
							if (const FXmlNode* O = PitchNode->FindChildNode(TEXT("octave")))
								Octave = FCString::Atoi(*O->GetContent());
							if (const FXmlNode* A = PitchNode->FindChildNode(TEXT("alter")))
								Alter = FMath::RoundToInt(FCString::Atof(*A->GetContent()));

							const int32 MidiNote = USheetMusicParser::StepOctaveToMidi(Step, Octave, Alter) + Info.Transpose;

							if (const FXmlNode* StaffNode = Child->FindChildNode(TEXT("staff")))
							{
								StaffNumber = FMath::Max(0, FCString::Atoi(*StaffNode->GetContent()) - 1);
							}
							else
							{
								StaffNumber = (MidiNote < 60) ? 1 : 0;
							}

							if (ChordIndex != INDEX_NONE)
							{
								Rhythm::FChord& Chord = Seen[MeasureIndex].Chords[ChordIndex];
								Chord.MeanPitch = (Chord.MeanPitch * Chord.Pitches + MidiNote) / (Chord.Pitches + 1);
								++Chord.Pitches;
							}

							Performer::FNote Note;
							Note.Pitch  = MidiNote;
							Note.Beat   = ChordStart;
							Note.Length = DurationBeats;
							Note.Staff  = Performer::IsKeyboard(Written.Programs[PartIndex]) ? StaffNumber : 0;
							Note.Voice  = FCString::Atoi(*ChildText(Child, TEXT("voice")));
							if (bRecognized) Note.Voice += (Info.Source - PartIndex) * 100;
							Note.Part   = PartIndex;
							if (Performer::IsKeyboard(Written.Programs[PartIndex]) && Child->FindChildNode(TEXT("staff")))
								Note.Hand = FMath::Min(StaffNumber, 1);
							if (bGrace)
							{
								Note.Marks |= Performer::Grace;
								const FXmlNode* Small = Child->FindChildNode(TEXT("grace"));
								const auto Share = [Small](const TCHAR* Which) { const FString Percent = Small->GetAttribute(Which); return Percent.IsEmpty() ? -1.f : FMath::Clamp(FCString::Atof(*Percent) / 100.f, 0.f, 1.f); };
								// The readers of scanned pages do not tell a stroke through the stem, so there its absence says nothing.
								Note.Slash = Printed.bSlash ? 1 : bRecognized ? -1 : 0;
								if (Printed.Type >= 0) Note.GraceValue = 4.f / (1 << Printed.Type) * (Printed.Dots ? 1.5f : 1.f);
								Note.StealBefore = Share(TEXT("steal-time-previous"));
								Note.StealAfter = Share(TEXT("steal-time-following"));
								Note.MakeTime = FMath::Max(0.f, FCString::Atof(*Small->GetAttribute(TEXT("make-time"))) / FMath::Max(1, Divisions));
							}
							uint8 Tie = 0;
							for (const FXmlNode* Item : Child->GetChildrenNodes())
							{
								if (Item->GetTag() == TEXT("tie")) Tie |= Item->GetAttribute(TEXT("type")) == TEXT("start") ? 1 : 2;
								if (Item->GetTag() != TEXT("notations")) continue;
								for (const FXmlNode* Sign : Item->GetChildrenNodes())
								{
									const FString& Tag = Sign->GetTag();
									if (Tag == TEXT("tied"))
									{
										const FString Kind = Sign->GetAttribute(TEXT("type"));
										Tie |= Kind == TEXT("start") ? 1 : Kind == TEXT("stop") ? 2 : 0;
									}
									else if (Tag == TEXT("slur"))
									{
										const FString Kind = Sign->GetAttribute(TEXT("type"));
										if (Kind != TEXT("continue"))
											SlurEdges.Add({ChordStart, MeasureIndex, PartIndex, Note.Staff, Note.Voice,
												FCString::Atoi(*Sign->GetAttribute(TEXT("number"))), Kind == TEXT("start"), ChordIndex, Sheet.Num(), PlacementOf(Sign)});
									}
									else if (Tag == TEXT("tuplet")) Printed.Tuplet |= TupletBits(Sign);
									else if (Tag == TEXT("fermata"))
									{
										Note.Marks |= Performer::Fermata;
										if (!Printed.MarksAbove) Printed.MarksAbove = Sign->GetAttribute(TEXT("type")) == TEXT("inverted") ? -1 : 1;
									}
									else if (Tag == TEXT("arpeggiate"))
									{
										ChordArpeggio = Performer::Arpeggio | (Sign->GetAttribute(TEXT("direction")) == TEXT("down") ? Performer::ArpeggioDown : 0);
										Printed.RollNumber = FMath::Max(1, FCString::Atoi(*Sign->GetAttribute(TEXT("number"))));
									}
									else if (Tag == TEXT("articulations"))
									{
										for (const FXmlNode* Touch : Sign->GetChildrenNodes())
										{
											const FString& Name = Touch->GetTag();
											if (Name == TEXT("staccato")) Note.Marks |= Performer::Staccato;
											else if (Name == TEXT("staccatissimo") || Name == TEXT("spiccato")) Note.Marks |= Performer::Staccatissimo;
											else if (Name == TEXT("tenuto")) Note.Marks |= Performer::Tenuto;
											else if (Name == TEXT("detached-legato")) Note.Marks |= Performer::Tenuto | Performer::Staccato;
											else if (Name == TEXT("accent")) Note.Marks |= Performer::Accent;
											else if (Name == TEXT("strong-accent")) Note.Marks |= Performer::Marcato;
											if (!Printed.MarksAbove) Printed.MarksAbove = PlacementOf(Touch);
										}
									}
									else if (Tag == TEXT("ornaments"))
									{
										for (const FXmlNode* Ornament : Sign->GetChildrenNodes())
										{
											const FString& Name = Ornament->GetTag();
											if (Name == TEXT("trill-mark")) Note.Marks |= Performer::Trill;
											else if (Name == TEXT("mordent")) Note.Marks |= Performer::Mordent;
											else if (Name == TEXT("inverted-mordent")) Note.Marks |= Performer::InvertedMordent;
											else if (Name.EndsWith(TEXT("turn")))
												Note.Marks |= Performer::Turn | (Name.Contains(TEXT("inverted")) ? Performer::InvertedTurn : 0) | (Name.StartsWith(TEXT("delayed")) ? Performer::DelayedTurn : 0);
											else if (Name == TEXT("tremolo"))
											{
												const FString Kind = Ornament->GetAttribute(TEXT("type"));
												Printed.Tremolo = FMath::Clamp(FCString::Atoi(*Ornament->GetContent()), 0, 5);
												Printed.Shake = Kind == TEXT("start") ? 1 : Kind == TEXT("stop") ? 2 : 0;
												// Beams and flags already divide the note. The strokes divide it further.
												Note.Tremolo = Printed.Tremolo ? FMath::Min(6, Printed.Tremolo + FMath::Max(0, Printed.Type - 2)) : 0;
												Note.Shake = Printed.Shake;
											}
										}
									}
								}
							}
							if (ChordArpeggio)
							{
								Note.Marks |= ChordArpeggio;
								// The sign may be written on a later note of the chord.
								if (bIsChord) for (int32 k = Notes.Num() - 1; k >= 0 && Notes[k].Bar == MeasureIndex && Notes[k].Item.Part == PartIndex
									&& Notes[k].Item.Beat == ChordStart && Notes[k].Item.Voice == Note.Voice; --k) Notes[k].Item.Marks |= ChordArpeggio;
							}
							if (bIsChord && FirstOfChord != INDEX_NONE)
							{
								// A sign over a chord is for all of it. A decorated chord decorates its top note.
								constexpr uint32 Touch = Performer::Staccato | Performer::Staccatissimo | Performer::Tenuto | Performer::Accent | Performer::Marcato | Performer::Fermata;
								constexpr uint32 Decoration = Performer::Trill | Performer::Mordent | Performer::InvertedMordent | Performer::Turn | Performer::InvertedTurn | Performer::DelayedTurn;
								uint32 Shared = Note.Marks & Touch;
								int32 Top = Notes.Num() - 1;
								for (int32 k = FirstOfChord; k < Notes.Num(); ++k) { Shared |= Notes[k].Item.Marks & Touch; if (Notes[k].Item.Marks & Decoration) Top = k; }
								Note.Marks |= Shared;
								for (int32 k = FirstOfChord; k < Notes.Num(); ++k) Notes[k].Item.Marks |= Shared;
								if ((Notes[Top].Item.Marks & Decoration) && Notes[Top].Item.Pitch < Note.Pitch)
								{
									Note.Marks |= Notes[Top].Item.Marks & Decoration;
									Notes[Top].Item.Marks &= ~Decoration;
								}
								const Performer::FNote& First = Notes[FirstOfChord].Item;
								if (!Note.Tremolo) { Note.Tremolo = First.Tremolo; Note.Shake = First.Shake; }
								if (FirstOnSheet != INDEX_NONE && !Printed.Tremolo) { Printed.Tremolo = Sheet[FirstOnSheet].Item.Tremolo; Printed.Shake = Sheet[FirstOnSheet].Item.Shake; }
							}
							Note.Bar = MeasureIndex;
							const int32 Added = Notes.Add({Note, MeasureIndex});
							if (!bIsChord) { FirstOfChord = Added; FirstOnSheet = Sheet.Num(); }
							Ties.Add(Tie);
							const FString& Across = Child->GetAttribute(TEXT("default-x"));
							PrintedAt.Add(Across.IsEmpty() ? -1. : FCString::Atod(*Across));
							ChordOf.Add(ChordIndex);
							Printed.Pitch = MidiNote;
							Printed.Step = FMath::Max(0, FString(TEXT("CDEFGAB")).Find(Step.TrimStartAndEnd().ToUpper()));
							Printed.Octave = Octave;
							Printed.Alter = Alter;
							Printed.Staff = FMath::Min(StaffNumber, 1);
							Printed.Source = Added;
							Printed.Marks |= Note.Marks & ~uint32(Performer::Grace);
							Sheet.Add({Printed, MeasureIndex});
							SheetChord.Add(ChordIndex);
							if (bGrace) Notes[Added].Item.GraceOrder = bIsChord && GraceCount ? GraceCount : ++GraceCount;
						}
					}

					if (!bIsChord)
					{
						CurrentBeat += DurationBeats;
					}
				}
			}

			if (MeasureLengths.Num() <= MeasureIndex) MeasureLengths.SetNumZeroed(MeasureIndex + 1);
			MeasureLengths[MeasureIndex] = FMath::Max(MeasureLengths[MeasureIndex], MeasureEnd);
			BarOf(MeasureIndex);
			if (bFirstPart && OpenEnding && !Bars[MeasureIndex].Ending) Bars[MeasureIndex].Ending = OpenEnding;
			if (bFirstPart || PartIndex == PianoPart) { Bars[MeasureIndex].BeatType = BeatType; Bars[MeasureIndex].Fifths = Fifths; Bars[MeasureIndex].Meter = Meter; }
			if (bRecognized) Seen[MeasureIndex].Meter = FMath::Max(Seen[MeasureIndex].Meter, Meter);
			++MeasureIndex;
		}
		if (bFirstPart) { CarriedFifths = Fifths; CarriedBeatType = BeatType; CarriedMeter = Meter; }
		bFirstPart = false;
	}
	}

	if (bRecognized)
	{
		Seen.resize(MeasureLengths.Num());
		for (int32 i = 0; i < MeasureLengths.Num(); ++i) Seen[i].Length = MeasureLengths[i];
		const std::vector<Rhythm::FBar> Read = Seen;
		if (FParse::Param(FCommandLine::Get(), TEXT("PdfRulesOnly"))) Rhythm::Repair(Seen);
		else FindRhythm(Seen);
		// A marking moves with the chord it was read at.
		const auto Move = [&Read, &Seen](double Beat, int32 Bar, int32 Voice = INDEX_NONE)
		{
			double Nearest = 1e9, Moved = Beat;
			for (size_t k = 0; k < Read[Bar].Chords.size(); ++k)
			{
				const Rhythm::FChord& Chord = Read[Bar].Chords[k];
				const double Gap = FMath::Abs(Chord.Onset - Beat) + (Voice != INDEX_NONE && Chord.Voice != Voice ? .02 : 0.);
				if (Gap < Nearest) { Nearest = Gap; Moved = Seen[Bar].Chords[k].Onset + FMath::Clamp(Beat - Chord.Onset, -.25, .25); }
			}
			return FMath::Clamp(Moved, 0., Seen[Bar].Length);
		};
		for (int32 i = 0; i < Notes.Num(); ++i)
		{
			Performer::FNote& Note = Notes[i].Item;
			if (ChordOf[i] == INDEX_NONE) { Note.Beat = Move(Note.Beat, Notes[i].Bar, Note.Part * 100 + Note.Voice); continue; }
			const Rhythm::FChord& Chord = Seen[Notes[i].Bar].Chords[ChordOf[i]];
			Note.Beat = Chord.Onset;
			Note.Length = Chord.Length;
		}
		for (int32 i = 0; i < Sheet.Num(); ++i)
		{
			Performer::FSheetNote& Item = Sheet[i].Item;
			if (SheetChord[i] == INDEX_NONE) { if (!Item.bRest) Item.Beat = Notes[Item.Source].Item.Beat; continue; }
			const Rhythm::FChord& Chord = Seen[Sheet[i].Bar].Chords[SheetChord[i]];
			// A repaired length no longer matches the printed value.
			if (FMath::Abs(Item.Length - Chord.Length) > .01) { Item.Type = -1; Item.Dots = 0; Item.Actual = Item.Normal = 1; }
			Item.Beat = Chord.Onset;
			Item.Length = Chord.Length;
		}
		for (FSlurEdge& Edge : SlurEdges)
			Edge.Beat = Edge.Chord == INDEX_NONE ? Move(Edge.Beat, Edge.Bar, Edge.Part * 100 + Edge.Voice) : Seen[Edge.Bar].Chords[Edge.Chord].Onset;
		const auto MoveItems = [&Move](auto& Items) { for (auto& Entry : Items) Entry.Item.Beat = Move(Entry.Item.Beat, Entry.Bar); };
		MoveItems(Dynamics); MoveItems(Accents); MoveItems(Pedals); MoveItems(Tempos); MoveItems(Techniques);
		for (FWedgeEdge& Edge : Wedges) Edge.Beat = Move(Edge.Beat, Edge.Bar);
		for (FWedgeEdge& Edge : WordWedges) Edge.Beat = Move(Edge.Beat, Edge.Bar);
		for (FTempoWord& Word : TempoWords) Word.Beat = Move(Word.Beat, Word.Bar);
		for (int32 i = 0; i < MeasureLengths.Num(); ++i) MeasureLengths[i] = (float)Seen[i].Length;
	}

	double Offset = 0.;
	TArray<double> BarStart;
	for (int32 i = 0; i < MeasureLengths.Num(); ++i)
	{
		BarStart.Add(Offset);
		Bars[i].Beat = Offset;
		Bars[i].Length = FMath::Max(MeasureLengths[i], .25f);
		Offset += MeasureLengths[i];
	}
	for (int32 i = 0; i < Bars.Num(); ++i)
	{
		Bars[i].Written = i;
		// A bracket that nothing closes covers its first bar.
		if (Bars[i].bEndingStart && !Bars[i].bEndingStop)
		{
			int32 Last = i;
			while (Last < Bars.Num() && !Bars[Last].bEndingStop && (Last == i || !Bars[Last].bEndingStart)) ++Last;
			if (Last >= Bars.Num() || !Bars[Last].bEndingStop)
			{
				for (int32 k = i + 1; k < Last; ++k) Bars[k].Ending = 0;
				Bars[i].bEndingStop = Bars[i].bEndingOpen = true;
			}
		}
	}
	Written.Bars.assign(Bars.GetData(), Bars.GetData() + Bars.Num());
	const auto Place = [&BarStart](auto& From, auto& To)
	{
		for (auto& Entry : From) { Entry.Item.Beat += BarStart[Entry.Bar]; To.push_back(Entry.Item); }
	};
	for (auto& Note : Notes) Note.Item.Beat += BarStart[Note.Bar];
	{
		// Small notes count from their main note backward, each voice for itself.
		// Where one row passes from hand to hand, both staves are counted together.
		std::vector<Performer::FNote> Small;
		std::vector<double> Across;
		for (int32 i = 0; i < Notes.Num(); ++i) if (Notes[i].Item.Marks & Performer::Grace) { Small.push_back(Notes[i].Item); Across.push_back(PrintedAt[i]); }
		Performer::ShareGraces(Small, Across);
		Performer::NumberGraces(Small);
		size_t Next = 0;
		for (auto& Note : Notes) if (Note.Item.Marks & Performer::Grace) { Note.Item.GraceOrder = Small[Next].GraceOrder; Note.Item.bGraceShared = Small[Next++].bGraceShared; }
	}
	Place(Dynamics, Written.Dynamics);
	Place(Pedals, Written.Pedals);
	Place(Tempos, Written.Tempos);
	Place(Techniques, Written.Techniques);
	std::stable_sort(Written.Tempos.begin(), Written.Tempos.end(),
		[](const Performer::FTempo& A, const Performer::FTempo& B) { return A.Beat < B.Beat; });
	if (!Written.Tempos.empty() && Written.Tempos.front().Beat <= .001) Out.BPM = Written.Tempos.front().BPM;

	for (auto& Accent : Accents)
	{
		const double At = Accent.Item.Beat + BarStart[Accent.Bar];
		for (auto& Note : Notes)
			if (Note.Item.Part == Accent.Item.Part && FMath::Abs(Note.Item.Beat - At) < .13
				&& (Accent.Item.Staff == 0 || Note.Item.Staff == Accent.Item.Staff)) Note.Item.Marks |= Performer::Sforzando;
	}

	// Pair hairpin and slur ends. Unmatched ends are recognition errors.
	TMap<int32, FWedgeEdge> OpenWedges;
	for (FWedgeEdge& Edge : Wedges)
	{
		Edge.Beat += BarStart[Edge.Bar];
		const int32 Key = Edge.Part * 64 + Edge.Number;
		if (Edge.Kind != 0) { OpenWedges.Add(Key, Edge); continue; }
		if (const FWedgeEdge* Open = OpenWedges.Find(Key))
		{
			if (Edge.Beat > Open->Beat + .1 && Edge.Beat - Open->Beat < 48.) Written.Hairpins.push_back({Open->Beat, Edge.Beat, Edge.Part, Open->Kind > 0});
			OpenWedges.Remove(Key);
		}
	}
	for (const FWedgeEdge& Edge : WordWedges)
	{
		const double Start = Edge.Beat + BarStart[Edge.Bar];
		double End = Start + 2 * Bars[Edge.Bar].Length;
		for (const Performer::FDynamic& Dynamic : Written.Dynamics)
			if (Dynamic.Part == Edge.Part && Dynamic.Beat > Start + .3 && Dynamic.Beat < Start + 6 * Bars[Edge.Bar].Length) { End = Dynamic.Beat; break; }
		Written.Hairpins.push_back({Start, End, Edge.Part, Edge.Kind > 0});
	}
	for (int32 i = 0; i < TempoWords.Num(); ++i)
	{
		if (TempoWords[i].Ratio == 0.f) continue;
		const double Start = TempoWords[i].Beat + BarStart[TempoWords[i].Bar];
		double End = Start + 2 * Bars[TempoWords[i].Bar].Length;
		if (i + 1 < TempoWords.Num()) End = FMath::Min(End, TempoWords[i + 1].Beat + BarStart[TempoWords[i + 1].Bar]);
		for (const Performer::FTempo& Tempo : Written.Tempos) if (Tempo.Beat > Start + .1) { End = FMath::Min(End, Tempo.Beat); break; }
		if (End > Start + .1) Written.Ramps.push_back({Start, End, TempoWords[i].Ratio});
	}

	struct FSlur { double Start, End; int32 Part, Staff, Voice, EndVoice; };
	TArray<FSlur> Slurs;
	struct FDrawn { int32 First, Last, Above; };
	TArray<FDrawn> DrawnSlurs;
	TMap<int32, FSlurEdge> OpenSlurs;
	for (FSlurEdge& Edge : SlurEdges)
	{
		Edge.Beat += BarStart[Edge.Bar];
		const int32 Key = Edge.Part * 64 + Edge.Number;
		if (Edge.bStart) { OpenSlurs.Add(Key, Edge); continue; }
		if (const FSlurEdge* Open = OpenSlurs.Find(Key))
		{
			if (Edge.Beat >= Open->Beat - .001 && Edge.Beat - Open->Beat < 64. && Edge.Sheet != Open->Sheet)
				DrawnSlurs.Add({Open->Sheet, Edge.Sheet, Open->Above ? Open->Above : Edge.Above});
			if (Edge.Beat > Open->Beat && Edge.Beat - Open->Beat < 32. && Edge.Staff == Open->Staff)
				Slurs.Add({Open->Beat, Edge.Beat, Edge.Part, Edge.Staff, Open->Voice, Edge.Voice});
			OpenSlurs.Remove(Key);
		}
	}
	for (auto& Note : Notes)
	{
		double Shortest = 1e9;
		for (int32 i = 0; i < Slurs.Num(); ++i)
		{
			const FSlur& Slur = Slurs[i];
			if (Slur.Part != Note.Item.Part || Slur.Staff != Note.Item.Staff || Note.Item.Beat < Slur.Start - .001 || Note.Item.Beat > Slur.End + .001) continue;
			// Voices are renumbered in every bar, so they only help when both ends agree.
			if (Slur.Voice == Slur.EndVoice && Note.Item.Voice != Slur.Voice) continue;
			if (Slur.End - Slur.Start < Shortest) { Shortest = Slur.End - Slur.Start; Note.Item.Slur = i; }
		}
	}

	// Tied notes are one sound.
	TArray<int32> Order;
	for (int32 i = 0; i < Notes.Num(); ++i) Order.Add(i);
	Order.StableSort([&Notes](int32 A, int32 B) { return Notes[A].Item.Beat < Notes[B].Item.Beat; });
	TMap<int32, int32> Joined;                // continuation → the note that sounds
	FinishHands(Notes, Written.Programs);
	for (int32 a = 0; a < Order.Num(); ++a)
	{
		const int32 First = Order[a];
		if (Joined.Contains(First) || (Notes[First].Item.Marks & Performer::Grace)) continue;
		int32 Last = First;
		for (int32 b = a + 1; b < Order.Num(); ++b)
		{
			const int32 Next = Order[b];
			const double End = Notes[First].Item.Beat + Notes[First].Item.Length;
			if (Notes[Next].Item.Beat > End + .02) break;
			if (Notes[Next].Item.Beat < End - .02 || Joined.Contains(Next) || Notes[Next].Item.Pitch != Notes[First].Item.Pitch
				|| Notes[Next].Item.Part != Notes[First].Item.Part || (Notes[Next].Item.Marks & Performer::Grace)
				|| !((Ties[Last] & 1) || (Ties[Next] & 2))) continue;
			Notes[First].Item.Length = Notes[Next].Item.Beat + Notes[Next].Item.Length - Notes[First].Item.Beat;
			Notes[First].Item.Marks |= Notes[Next].Item.Marks & Performer::Fermata;
			Joined.Add(Next, First);
			Ties[Last] |= 4;
			Ties[Next] |= 8;
			Last = Next;
		}
		// Ends that nothing answers may be answered at a repeat or in another ending.
		Notes[First].Item.bTieIn = (Ties[First] & 2) != 0;
		Notes[First].Item.bTieOut = (Ties[Last] & 1) && !(Ties[Last] & 4);
	}
	TMap<int32, int32> Sounding;
	for (int32 i = 0; i < Notes.Num(); ++i)
	{
		if (Joined.Contains(i)) continue;
		Performer::FNote& Note = Notes[i].Item;
		Sounding.Add(i, (int32)Written.Notes.size());
		Written.Notes.push_back(Note);
		if (Note.Marks & Performer::Grace) continue;
		FNoteEvent Ev;
		Ev.MidiNote      = Note.Pitch;
		Ev.StartBeat     = (float)Note.Beat;
		Ev.DurationBeats = (float)Note.Length;
		Ev.Staff         = Note.Staff;
		Ev.MeasureIndex  = Notes[i].Bar;
		Ev.Hand          = Note.Hand;
		Out.Notes.Add(Ev);
	}

	// The printed page: the piano part, or everything when there is none.
	bool bPiano = false;
	struct FRange { double Sum = 0; int32 Count = 0, Hands = 0; };
	TMap<int32, FRange> Range;
	for (const auto& Note : Notes)
	{
		bPiano |= Performer::IsKeyboard(Written.Programs[Note.Item.Part]);
		FRange& Part = Range.FindOrAdd(Note.Item.Part);
		Part.Sum += Note.Item.Pitch;
		++Part.Count;
		if (Note.Item.Hand >= 0) Part.Hands |= 1 << Note.Item.Hand;
	}
	// A single line stays on one staff even where it crosses middle C.
	const auto StaffOf = [&Range](int32 Part, int32 Printed)
	{
		const FRange* Found = Range.Find(Part);
		if (!Found || Found->Hands == 3) return Printed;
		return Found->Hands ? Found->Hands - 1 : Found->Sum / Found->Count < 55 ? 1 : 0;
	};
	TArray<int32> OnPage;                     // where each entry of Sheet went
	OnPage.Init(INDEX_NONE, Sheet.Num());
	TSet<int32> SheetParts;
	for (int32 i = 0; i < Sheet.Num(); ++i)
	{
		Performer::FSheetNote Item = Sheet[i].Item;
		const int32 SheetPart = Item.bRest ? -1 - Item.Source : Notes[Item.Source].Item.Part;
		if (bPiano && !Performer::IsKeyboard(Written.Programs[SheetPart])) continue;
		Item.Staff = StaffOf(SheetPart, Item.Staff);
		if (Item.bRest) Item.Source = -1;
		else
		{
			const int32 Raw = Item.Source;
			const int32* First = Joined.Find(Raw);
			Item.Source = Sounding[First ? *First : Raw];
			Item.bTie = (Ties[Raw] & 4) != 0;
			Item.bContinued = (Ties[Raw] & 8) != 0;
			Item.Hand = Notes[Raw].Item.Hand;
			if (Item.Hand >= 0) Item.Staff = Item.Hand;
			Item.Order = Notes[Raw].Item.GraceOrder;
			SheetParts.Add(SheetPart);
			int32 Open = 0;
			for (const FOctaveEdge& Edge : OctaveEdges)
			{
				if (Edge.Part != SheetPart || FMath::Min(Edge.Staff, 1) != Sheet[i].Item.Staff) continue;
				const double At = Edge.Bar == Sheet[i].Bar ? Edge.Beat - Item.Beat : Edge.Bar < Sheet[i].Bar ? -1. : 1.;
				if (At < .001) Open = Edge.Way;
			}
			Item.Shift = Open;
		}
		Item.Beat += BarStart[Sheet[i].Bar];
		OnPage[i] = (int32)Written.Sheet.size();
		Written.Sheet.push_back(Item);
	}
	for (const FIntVector& Rest : Unprinted)
	{
		const int32 Staff = StaffOf(Rest.X, Rest.Z);
		if (Written.Bars.size() > size_t(Rest.Y) && (!bPiano || Performer::IsKeyboard(Written.Programs[Rest.X]))
			&& std::none_of(Written.Sheet.begin(), Written.Sheet.end(), [&](const Performer::FSheetNote& Item) { return Item.Bar == Rest.Y && Item.Staff == Staff; }))
			Written.Bars[Rest.Y].Blank |= 1 << Staff;
	}
	for (const FDrawn& Slur : DrawnSlurs)
		if (OnPage.IsValidIndex(Slur.First) && OnPage.IsValidIndex(Slur.Last) && OnPage[Slur.First] >= 0 && OnPage[Slur.Last] >= 0)
			Written.SheetSlurs.push_back({OnPage[Slur.First], OnPage[Slur.Last], Slur.Above});
	const auto Prints = [&](int32 Part) { return !bPiano || Performer::IsKeyboard(Written.Programs[Part]); };
	for (const FClefChange& Clef : Clefs)
		if (Prints(Clef.Part) && Clef.Staff < 2)
			Written.SheetClefs.push_back({Clef.Beat + BarStart[Clef.Bar], Clef.Bar, Clef.Staff, Clef.Clef});
	std::stable_sort(Written.SheetClefs.begin(), Written.SheetClefs.end(), [](const Performer::FSheetClef& A, const Performer::FSheetClef& B) { return A.Beat < B.Beat; });
	for (Performer::FSheetNote& Item : Written.Sheet)
	{
		if (!Item.bRest || !Item.bPrinted) continue;
		int32 Clef = Item.Staff;
		for (const Performer::FSheetClef& Change : Written.SheetClefs) if (Change.Staff == Item.Staff && Change.Beat < Item.Beat + .001) Clef = Change.Clef;
		static const int32 Middles[] = {34, 22, 28, 26};
		Item.Place = FMath::RoundToFloat((Item.Octave * 7 + Item.Step - Middles[Clef]) * .5f);
		Item.bPrinted = false;
	}
	TMap<int32, int32> OpenSigns;
	for (FSignOfPart& Sign : Signs)
	{
		if (!Prints(Sign.Part)) continue;
		Sign.Item.Beat += BarStart[Sign.Bar];
		Sign.Item.End = Sign.Item.Beat;
		Sign.Item.Bar = Sign.Bar;
		Sign.Item.Staff = FMath::Min(Sign.Item.Staff, 1);
		const int32 Key = Sign.Part * 64 + Sign.Number;
		if (Sign.Kind < 0)
		{
			if (const int32* Open = OpenSigns.Find(Key))
				if (Sign.Item.Beat > Written.SheetSigns[*Open].Beat + .05) Written.SheetSigns[*Open].End = Sign.Item.Beat;
			OpenSigns.Remove(Key);
			continue;
		}
		if (Sign.Kind > 0) OpenSigns.Add(Key, (int32)Written.SheetSigns.size());
		Written.SheetSigns.push_back(Sign.Item);
	}
	std::erase_if(Written.SheetSigns, [](const Performer::FSheetSign& Sign)
	{
		return (Sign.Kind == Performer::FSheetSign::Grow || Sign.Kind == Performer::FSheetSign::Fade) && Sign.End <= Sign.Beat;
	});
	// One instrument on two staves is set as its source shows it. Anything pieced together is left to the engraver.
	Written.bPage = SheetParts.Num() == 1 && MostStaves == 2 && !Written.SheetClefs.empty() && !bRecognized;

	if (Out.Notes.IsEmpty())
	{
		Out.ErrorMessage = TEXT("No playable notes found.");
		return Out;
	}
	Out.Notes.Sort([](const FNoteEvent& A, const FNoteEvent& B)
	{
		return A.StartBeat < B.StartBeat;
	});

	Out.bSuccess = true;
	return Out;
}

}

// =============================================================================
// Recording → Score
// =============================================================================

FParsedScore USheetMusicParser::RecordingToScore(
	const TArray<FRecordedEvent>& Recording, float AssumedBPM)
{
	FParsedScore Out;
	Out.BPM     = FMath::Max(AssumedBPM, 20.f);
	const float BeatsPerSecond = Out.BPM / 60.f;

	TMap<int32, double> NoteOnTime;

	for (const FRecordedEvent& Ev : Recording)
	{
		if (Ev.Status != 0) continue;
		if (Ev.bIsNoteOn && Ev.Velocity > 0)
		{
			NoteOnTime.Add(Ev.MidiNote, Ev.TimestampSeconds);
		}
		else
		{
			if (double* OnTime = NoteOnTime.Find(Ev.MidiNote))
			{
				FNoteEvent Note;
				Note.MidiNote      = Ev.MidiNote;
				Note.StartBeat     = (*OnTime) * BeatsPerSecond;
				Note.DurationBeats = FMath::Max(
					float(Ev.TimestampSeconds - *OnTime) * BeatsPerSecond, 0.05f);
				Note.Staff         = (Ev.MidiNote < 60) ? 1 : 0;
				Note.MeasureIndex  = (int32)(Note.StartBeat / 4.f);
				Out.Notes.Add(Note);
				NoteOnTime.Remove(Ev.MidiNote);
			}
		}
	}

	Out.Notes.Sort([](const FNoteEvent& A, const FNoteEvent& B)
	{
		return A.StartBeat < B.StartBeat;
	});

	Out.bSuccess = true;
	return Out;
}

// =============================================================================
// SMF binary helpers
// =============================================================================

uint32 USheetMusicParser::ReadVarLen(const TArray<uint8>& Data, int32& Pos)
{
	uint32 Value = 0;
	for (int32 i = 0; i < 4 && Pos < Data.Num(); ++i)
	{
		const uint8 Byte = Data[Pos++];
		Value = (Value << 7) | (Byte & 0x7F);
		if (!(Byte & 0x80)) break;
	}
	return Value;
}

uint16 USheetMusicParser::ReadU16BE(const TArray<uint8>& Data, int32& Pos)
{
	const uint16 V = ((uint16)Data[Pos] << 8) | Data[Pos+1];
	Pos += 2;
	return V;
}

uint32 USheetMusicParser::ReadU32BE(const TArray<uint8>& Data, int32& Pos)
{
	const uint32 V =
		((uint32)Data[Pos]   << 24) | ((uint32)Data[Pos+1] << 16) |
		((uint32)Data[Pos+2] << 8)  |  (uint32)Data[Pos+3];
	Pos += 4;
	return V;
}

// =============================================================================
// MusicXML pitch helpers
// =============================================================================

int32 USheetMusicParser::StepOctaveToMidi(const FString& Step, int32 Octave, int32 Alter)
{
	static const TMap<FString, int32> StepBase =
	{
		{TEXT("C"), 0}, {TEXT("D"), 2}, {TEXT("E"), 4}, {TEXT("F"), 5},
		{TEXT("G"), 7}, {TEXT("A"), 9}, {TEXT("B"), 11}
	};

	const int32* Base = StepBase.Find(Step.ToUpper());
	if (!Base) return 60;

	return 12 * (Octave + 1) + *Base + Alter;
}
