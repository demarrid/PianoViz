#include "PianoPerformCommandlet.h"

#include "Misc/FileHelper.h"
#include "Performance/Interpreter.h"
#include "Parsing/SheetMusicParser.h"
#include "Notation/Engraver.h"
#include "Notation/Harmony.h"
#include "Notation/ScoreText.h"

namespace
{
/** The performance ML playback gives in the game, with the settings from the command line. */
bool Interpret(const FString& Params, const FScoreSection& Section, const FParsedScore& Score, const Performer::FScore& Played, uint32 Seed, FPlaybackPlan& Out)
{
	FInterpreter Mind;
	Mind.Load();
	Mind.Open(Section.Source, Section.FirstPage, Score.CutBars, int32(Score.Written.Bars.size()),
		FPaths::GetExtension(Section.Source).Equals(TEXT("pdf"), ESearchCase::IgnoreCase) && Section.Reader == 0);
	FString Text;
	if (FParse::Value(*Params, TEXT("Preset="), Text))
	{
		FInterpretationChoice Choice;
		if (!Mind.Resolve(Text, Choice)) { UE_LOG(LogTemp, Error, TEXT("No preset is called %s"), *Text); return false; }
		Mind.Book.Everywhere = Choice;
	}
	if (float Mix = .5f; FParse::Value(*Params, TEXT("Second="), Text))
	{
		FParse::Value(*Params, TEXT("Mix="), Mix);
		Mind.Blend(Text, Mix);
	}
	auto& Style = Mind.Book.Everywhere.Style;
	float Value = 1;
	if (FParse::Value(*Params, TEXT("Expression="), Value)) Style.V[Interpretation::Strength] *= Value;
	if (FParse::Value(*Params, TEXT("Humanize="), Value)) Style.V[Interpretation::Freedom] *= Value;
	const auto Pairs = [&Params](const TCHAR* Key, TFunctionRef<bool(const FString&, float)> Use)
	{
		FString All, Name, Number;
		if (!FParse::Value(*Params, Key, All, false)) return true;
		TArray<FString> Parts;
		All.ParseIntoArray(Parts, TEXT(","));
		for (const FString& Part : Parts)
		{
			if (!Part.Split(TEXT(":"), &Name, &Number)) { Name = Part; Number = TEXT("1"); }
			if (!Use(Name, FCString::Atof(*Number))) { UE_LOG(LogTemp, Error, TEXT("%s is not known"), *Name); return false; }
		}
		return true;
	};
	if (!Pairs(TEXT("Set="), [&Style](const FString& Name, float To)
		{
			const int Knob = Interpretation::FindKnob(TCHAR_TO_UTF8(*Name));
			if (Knob >= 0) Style.V[Knob] = To;
			return Knob >= 0;
		})) return false;
	if (!Pairs(TEXT("Recordings="), [&Mind](const FString& Name, float Weight)
		{
			const auto* R = Mind.Recordings.FindByPredicate([&Name](const FStudiedRecording& One) { return One.Id == Name || FPaths::GetBaseFilename(One.File) == Name; });
			if (R && R->Profile) Mind.Book.Everywhere.Recordings.Add(R->Id, Weight);
			return R && R->Profile;
		})) return false;
	Style.Tidy();
	const auto Study = FInterpreter::Study(Score.Written, Score.Performance, Score.MidiClock, Score.BPM, Mind.bMap ? &Mind.Map : nullptr, Mind.FirstBar);
	if (!Study) { Out = FPlaybackPlan::Build(Played, Score.Performance, Score.MidiClock, Score.BPM, true, Mind.Simple()); return true; }
	const double Begun = FPlatformTime::Seconds();
	Out = FInterpreter::Play(*Study, Mind.Regions(*Study), Mind.Model.get(), Seed, Played, Score.Performance);
	// -Why=file.csv: for every note the chord, key and cadence it belongs to, and what they did to it.
	if (FString Why; FParse::Value(*Params, TEXT("Why="), Why))
		FFileHelper::SaveStringToFile(FString(UTF8_TO_TCHAR(Interpretation::Explain(*Study, Interpretation::Perform(*Study, Mind.Regions(*Study), Mind.Model.get(), Seed)).c_str())), *Why);
	UE_LOG(LogTemp, Display, TEXT("Interpreted in %.0f ms: %d pieces, page signs %s, model %s"), (FPlatformTime::Seconds() - Begun) * 1000,
		Mind.Pieces().Num(), Mind.bMap ? TEXT("read") : TEXT("missing"), Mind.Model ? UTF8_TO_TCHAR(Mind.Model->Release.c_str()) : TEXT("missing"));
	return true;
}
}

int32 UPianoPerformCommandlet::Main(const FString& Params)
{
	FString Path, Out;
	if (!FParse::Value(*Params, TEXT("Score="), Path) || !FParse::Value(*Params, TEXT("Out="), Out)) return 1;
	// Part of the file: -Pages=29-39 with -From= and -To= as shares of the page height, or -Bars=9-24.
	FScoreSection Section;
	Section.Source = Path;
	const auto Range = [&Params](const TCHAR* Key, int32& First, int32& Last)
	{
		FString Text, From, To;
		if (!FParse::Value(*Params, Key, Text)) return;
		if (!Text.Split(TEXT("-"), &From, &To)) From = To = Text;
		First = FCString::Atoi(*From);
		Last = FCString::Atoi(*To);
	};
	Range(TEXT("Pages="), Section.FirstPage, Section.LastPage);
	Range(TEXT("Bars="), Section.FirstBar, Section.LastBar);
	FParse::Value(*Params, TEXT("From="), Section.StartAt);
	FParse::Value(*Params, TEXT("To="), Section.EndAt);
	const FParsedScore Score = USheetMusicParser::ParseSection(Section, nullptr);
	if (!Score.bSuccess)
	{
		UE_LOG(LogTemp, Error, TEXT("%s"), *Score.ErrorMessage);
		return 2;
	}
	const std::vector<Performer::FVisit> Visits = Performer::Route(Score.Written.Bars);
	const Performer::FScore Played = Performer::Unfold(Score.Written, Visits);
	// The score before it is performed: bar, beat, length and pitch. Tools/PdfScores/score.py reads this.
	FString NotesPath;
	if (FParse::Value(*Params, TEXT("Notes="), NotesPath))
	{
		FString Written;
		// One reading of the page as it sounds, so tremolos are written out and repeats are not.
		std::vector<Performer::FVisit> Once;
		for (int32 b = 0; b < int32(Score.Written.Bars.size()); ++b) Once.push_back({b, 1, Score.Written.Bars[b].Beat, Score.Written.Bars[b].Length});
		for (const Performer::FNote& Note : Performer::Unfold(Score.Written, Once).Notes)
		{
			if (Note.Marks & Performer::Grace) continue;   // takes its time from its neighbour
			const double Start = Score.Written.Bars.empty() ? Note.Bar * 4. : Score.Written.Bars[Note.Bar].Beat;
			Written += FString::Printf(TEXT("%d %.4f %.4f %d\n"), Note.Bar, Note.Beat - Start, Note.Length, Note.Pitch);
		}
		if (Score.Written.Notes.empty())
			for (const FNoteEvent& Note : Score.Notes) Written += FString::Printf(TEXT("%d %.4f %.4f %d\n"), Note.MeasureIndex, Note.StartBeat - Note.MeasureIndex * 4., Note.DurationBeats, Note.MidiNote);
		if (!FFileHelper::SaveStringToFile(Written, *NotesPath))
		{
			UE_LOG(LogTemp, Error, TEXT("Cannot write notes to %s"), *NotesPath);
			return 3;
		}
	}
	FString SheetPath;
	if (FParse::Value(*Params, TEXT("Sheet="), SheetPath))
	{
		// The page as imported, the order its bars are played in, and what the engraver puts on the sheet.
		FString Text = UTF8_TO_TCHAR(ScoreText::Write(Score.Written).c_str());
		for (const auto& V : Visits) Text += FString::Printf(TEXT("visit %d %d %.5f %.5f\n"), V.Bar, V.Pass, V.Beat, V.Length);
		float Width = 180.f;
		FParse::Value(*Params, TEXT("Width="), Width);
		Engraver::FSetting Setting;
		Setting.bSourceLines = FParse::Param(*Params, TEXT("SourceLines"));
		auto Systems = Engraver::Layout(Score.Written, Width, Setting);
		// -Analysis writes the music theory in, as the game shows it with H.
		if (FParse::Param(*Params, TEXT("Analysis")))
			Harmony::Annotate(Systems, Harmony::Analyse(Score.Written.Sheet, Score.Written.Bars), Harmony::Numerals | Harmony::Symbols | Harmony::Rhythm);
		Text += UTF8_TO_TCHAR(ScoreText::Items(Systems).c_str());
		FFileHelper::SaveStringToFile(Text, *SheetPath);
	}
	if (!Score.Warning.IsEmpty()) UE_LOG(LogTemp, Warning, TEXT("%s"), *Score.Warning);

	Performer::FOptions Options;
	FParse::Value(*Params, TEXT("Seed="), Options.Seed);
	FParse::Value(*Params, TEXT("Humanize="), Options.Humanize);
	FParse::Value(*Params, TEXT("Expression="), Options.Expression);

	const bool bML = FParse::Param(*Params, TEXT("ML"));
	const bool bStraight = FParse::Param(*Params, TEXT("Straight")), bPrevious = FParse::Param(*Params, TEXT("Previous"));
	if (int32(bML) + int32(bStraight) + int32(bPrevious) > 1) return 1;
	// Optional diagnostic tap before PlaybackPlan applies expression and timing.
	FString BeforePath;
	if (FParse::Value(*Params, TEXT("BeforeExpression="), BeforePath) && Score.Performance.IsEmpty() && !bStraight)
	{
		FString Before;
		for (const auto& Event : Performer::Perform(Played, Options, nullptr))
			Before += FString::Printf(TEXT("%.8f %d %d %d\n"), Event.Time, int32(Event.Status), int32(Event.Data1), int32(Event.Data2));
		if (!FFileHelper::SaveStringToFile(Before, *BeforePath)) return 3;
	}
	if (FParse::Param(*Params, TEXT("StrokeAudit")) && Score.Performance.IsEmpty() && !bStraight)
	{
		Performer::FPerformanceCounts Counts;
		Performer::Perform(Played, Options, nullptr, &Counts);
		UE_LOG(LogTemp, Display, TEXT("StrokeAudit written=%d unisons=%d strokes=%d close=%d"),
			Counts.Written, Counts.Unisons, Counts.Strokes, Counts.CloseStrikes);
	}
	FPlaybackPlan Plan;
	if (bML || (!bStraight && !bPrevious && Score.Performance.IsEmpty()))
	{
		if (!Interpret(Params, Section, Score, Played, Options.Seed, Plan)) return 1;
	}
	else Plan = FPlaybackPlan::Build(Played, Score.Performance, Score.MidiClock, Score.BPM, bPrevious, Options);
	FString Text, ClockPath;
	const bool bClock = FParse::Value(*Params, TEXT("Clock="), ClockPath);
	for (const auto& Ev : Plan.Events)
	{
		const int32 Status = Ev.Status ? Ev.Status : Ev.bIsNoteOn && Ev.Velocity > 0 ? 0x90 : 0x80;
		Text += FString::Printf(TEXT("%.8f %d %d %d"), Ev.TimestampSeconds, Status | Ev.Channel, Ev.MidiNote, Ev.Velocity);
		if (bClock) Text += FString::Printf(TEXT(" %.5f"), Ev.Source >= 0 && Ev.Source < int32(Played.Notes.size()) ? Played.Notes[Ev.Source].Beat : -1.);
		Text += TEXT("\n");
	}
	if (bClock)
	{
		FString Rows;
		for (const auto& Point : Plan.Clock) Rows += FString::Printf(TEXT("%.6f %.6f\n"), Point.Beat, Point.Time);
		if (!FFileHelper::SaveStringToFile(Rows, *ClockPath)) return 3;
	}

	int32 Slurred = 0, Marked = 0;
	for (const Performer::FNote& Note : Score.Written.Notes) { Slurred += Note.Slur >= 0; Marked += Note.Marks != 0; }
	UE_LOG(LogTemp, Display, TEXT("%d notes, %d slurred, %d marked, %d dynamics, %d hairpins, %d pedal signs, %d tempos, %d events"),
		Score.Notes.Num(), Slurred, Marked, (int32)Score.Written.Dynamics.size(), (int32)Score.Written.Hairpins.size(),
		(int32)Score.Written.Pedals.size(), (int32)Score.Written.Tempos.size(), Plan.Events.Num());
	UE_LOG(LogTemp, Display, TEXT("%d printed bars, %d played"), (int32)Score.Written.Bars.size(), (int32)Visits.size());
	return FFileHelper::SaveStringToFile(Text, *Out) ? 0 : 3;
}
