#include "Performance/PerformanceMatch.h"
#include "Algo/BinarySearch.h"
#include "Misc/FileHelper.h"
#include "Misc/ScopeExit.h"

FPerformanceMatch FPerformanceMatch::Analyse(const FString& Media, const FString& Attacks)
{
	FPerformanceMatch Result;
	const FString Script = FPaths::ConvertRelativePathToFull(FPaths::ProjectDir() / TEXT("Tools/Cinematic/align.py"));
	const FString Dir = FPaths::ConvertRelativePathToFull(FPaths::ProjectSavedDir() / TEXT("Cinematic"));
	IFileManager::Get().MakeDirectory(*Dir, true);
	const FString Base = Dir / FGuid::NewGuid().ToString();
	const FString Input = Base + TEXT(".notes"), Output = Base + TEXT(".times");
	ON_SCOPE_EXIT
	{
		IFileManager::Get().Delete(*Input);
		IFileManager::Get().Delete(*Output);
	};
	if (!FFileHelper::SaveStringToFile(Attacks, *Input, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM))
	{
		Result.Error = TEXT("Cannot write to Saved/Cinematic.");
		return Result;
	}
	const FString Args = FString::Printf(TEXT("-I \"%s\" \"%s\" \"%s\" \"%s\""), *Script, *Media, *Input, *Output);
	int32 Code = -1;
	FString Stdout, Stderr;
	TArray<FString> Rows;
	if (!FPlatformProcess::ExecProcess(TEXT("python.exe"), *Args, &Code, &Stdout, &Stderr) || Code != 0 ||
		!FFileHelper::LoadFileToStringArray(Rows, *Output) || Rows.Num() < 3)
	{
		UE_LOG(LogTemp, Warning, TEXT("[PianoViz] Match failed (%d): %s"), Code, *Stderr);
		Stderr.TrimStartAndEndInline();
		Result.Error = Stderr.IsEmpty() || Stderr.Contains(TEXT("Traceback")) || Stderr.Len() > 110
			? TEXT("Check Python, NumPy, SciPy and FFmpeg. See the log for details.") : Stderr;
		return Result;
	}
	for (const FString& Row : Rows)
	{
		FString X, Y;
		FVector2D P;
		if (!Row.Split(TEXT(" "), &X, &Y) || !LexTryParseString(P.X, *X) || !LexTryParseString(P.Y, *Y) ||
			!FMath::IsFinite(P.X) || !FMath::IsFinite(P.Y) || P.X < 0 || P.Y < 0 ||
			(!Result.Points.IsEmpty() && (P.X <= Result.Points.Last().X || P.Y <= Result.Points.Last().Y)))
		{
			Result.Points.Reset();
			Result.Error = TEXT("Invalid timing data. Original timing kept.");
			break;
		}
		Result.Points.Add(P);
	}
	return Result;
}

double FPerformanceMatch::At(double Original) const
{
	const int32 Next = Algo::UpperBoundBy(Points, Original, [](const FVector2D& P){ return P.X; });
	if (Next == 0) return Points[0].Y + Original - Points[0].X;
	if (Next == Points.Num()) return Points.Last().Y + Original - Points.Last().X;
	const FVector2D A = Points[Next - 1], B = Points[Next];
	return FMath::Lerp(A.Y, B.Y, (Original - A.X) / (B.X - A.X));
}
