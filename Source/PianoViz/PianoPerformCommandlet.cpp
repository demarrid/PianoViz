#include "PianoPerformCommandlet.h"

#include "Misc/FileHelper.h"
#include "Performance/PlaybackPlan.h"
#include "Parsing/SheetMusicParser.h"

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
	// The score before it is performed: bar, beat, length and pitch. Tools/PdfScores/score.py reads this.
	FString NotesPath;
	if (FParse::Value(*Params, TEXT("Notes="), NotesPath))
	{
		FString Written;
		for (const FNoteEvent& Note : Score.Notes)
		{
			const double Start = Score.Written.Bars.empty() ? Note.MeasureIndex * 4. : Score.Written.Bars[Note.MeasureIndex].Beat;
			Written += FString::Printf(TEXT("%d %.4f %.4f %d\n"), Note.MeasureIndex, Note.StartBeat - Start, Note.DurationBeats, Note.MidiNote);
		}
		if (!FFileHelper::SaveStringToFile(Written, *NotesPath))
		{
			UE_LOG(LogTemp, Error, TEXT("Cannot write notes to %s"), *NotesPath);
			return 3;
		}
	}
	if (!Score.Warning.IsEmpty()) UE_LOG(LogTemp, Warning, TEXT("%s"), *Score.Warning);

	Performer::FOptions Options;
	FParse::Value(*Params, TEXT("Seed="), Options.Seed);
	FParse::Value(*Params, TEXT("Humanize="), Options.Humanize);
	FParse::Value(*Params, TEXT("Expression="), Options.Expression);

	const bool bML = FParse::Param(*Params, TEXT("ML"));
	const bool bStraight = FParse::Param(*Params, TEXT("Straight"));
	if (bML && bStraight) return 1;
	// Optional diagnostic tap before PlaybackPlan applies expression and timing.
	FString BeforePath;
	if (FParse::Value(*Params, TEXT("BeforeExpression="), BeforePath) && Score.Performance.IsEmpty() && !bStraight)
	{
		FString Before;
		for (const auto& Event : Performer::Perform(Score.Written, Options, nullptr))
			Before += FString::Printf(TEXT("%.8f %d %d %d\n"), Event.Time, int32(Event.Status), int32(Event.Data1), int32(Event.Data2));
		if (!FFileHelper::SaveStringToFile(Before, *BeforePath)) return 3;
	}
	if (FParse::Param(*Params, TEXT("StrokeAudit")) && Score.Performance.IsEmpty() && !bStraight)
	{
		Performer::FPerformanceCounts Counts;
		Performer::Perform(Score.Written, Options, nullptr, &Counts);
		UE_LOG(LogTemp, Display, TEXT("StrokeAudit written=%d unisons=%d strokes=%d close=%d"),
			Counts.Written, Counts.Unisons, Counts.Strokes, Counts.CloseStrikes);
	}
	const auto Plan = FPlaybackPlan::Build(Score.Written, Score.Performance, Score.MidiClock, Score.BPM,
		bML || (!bStraight && Score.Performance.IsEmpty()), Options);
	FString Text;
	for (const auto& Ev : Plan.Events)
	{
		const int32 Status = Ev.Status ? Ev.Status : Ev.bIsNoteOn && Ev.Velocity > 0 ? 0x90 : 0x80;
		Text += FString::Printf(TEXT("%.8f %d %d %d\n"), Ev.TimestampSeconds, Status | Ev.Channel, Ev.MidiNote, Ev.Velocity);
	}

	int32 Slurred = 0, Marked = 0;
	for (const Performer::FNote& Note : Score.Written.Notes) { Slurred += Note.Slur >= 0; Marked += Note.Marks != 0; }
	UE_LOG(LogTemp, Display, TEXT("%d notes, %d slurred, %d marked, %d dynamics, %d hairpins, %d pedal signs, %d tempos, %d events"),
		Score.Notes.Num(), Slurred, Marked, (int32)Score.Written.Dynamics.size(), (int32)Score.Written.Hairpins.size(),
		(int32)Score.Written.Pedals.size(), (int32)Score.Written.Tempos.size(), Plan.Events.Num());
	return FFileHelper::SaveStringToFile(Text, *Out) ? 0 : 3;
}
