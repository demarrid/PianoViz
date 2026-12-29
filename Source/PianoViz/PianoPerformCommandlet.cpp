#include "PianoPerformCommandlet.h"

#include "Misc/FileHelper.h"
#include "Parsing/SheetMusicParser.h"

int32 UPianoPerformCommandlet::Main(const FString& Params)
{
	FString Path, Out;
	if (!FParse::Value(*Params, TEXT("Score="), Path) || !FParse::Value(*Params, TEXT("Out="), Out)) return 1;
	const FParsedScore Score = USheetMusicParser::ParseFile(Path);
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

	FString Text;
	int32 Count = 0;
	const auto Line = [&Text, &Count](double Time, int32 Status, int32 A, int32 B)
	{
		Text += FString::Printf(TEXT("%.8f %d %d %d\n"), Time, Status, A, B);
		++Count;
	};
	for (const FRecordedEvent& Ev : Score.Performance)
		Line(Ev.TimestampSeconds, (Ev.Status ? Ev.Status : Ev.bIsNoteOn ? 0x90 : 0x80) | Ev.Channel, Ev.MidiNote, Ev.Velocity);
	if (Score.Performance.IsEmpty())
		for (const Performer::FEvent& Ev : Performer::Perform(Score.Written, Options)) Line(Ev.Time, Ev.Status, Ev.Data1, Ev.Data2);

	int32 Slurred = 0, Marked = 0;
	for (const Performer::FNote& Note : Score.Written.Notes) { Slurred += Note.Slur >= 0; Marked += Note.Marks != 0; }
	UE_LOG(LogTemp, Display, TEXT("%d notes, %d slurred, %d marked, %d dynamics, %d hairpins, %d pedal signs, %d tempos, %d events"),
		Score.Notes.Num(), Slurred, Marked, (int32)Score.Written.Dynamics.size(), (int32)Score.Written.Hairpins.size(),
		(int32)Score.Written.Pedals.size(), (int32)Score.Written.Tempos.size(), Count);
	return FFileHelper::SaveStringToFile(Text, *Out) ? 0 : 3;
}
