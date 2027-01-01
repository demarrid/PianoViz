// The interpreter without the game: features for training, renders for listening, and the regression tests.
//   perform features SCORE MAP OUT
//   perform play SCORE MAP OUT.txt [-seed=1] [-preset=natural] [-set=rubato:150] [-model=FILE] [-profile=FILE[:weight]] [-bars=a-b] [-clock=FILE]
//     -why=FILE.csv tells for every note which chord, key and cadence it belongs to and what that did to it
//     -mode=straight|previous plays in the two other ways, -notes=FILE writes the unfolded score, -same=FILE the unisons that sound once
// SCORE is a text file. Beats are quarter notes from the start:
//   b beat length meter beat-type fifths [start] [end]           a bar, with its repeat signs
//   n beat length pitch staff voice grace-order [key=value ...]   keys: part hand marks slur trem slash value before after make shared bar x
//     With x=, the place across the page, grace-order counts up as in a file and the numbers are worked out as the importer does
//   t beat bpm / d beat staff level / h start end grow / p beat down / r start end ratio
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <fstream>
#include <iostream>
#include <iterator>
#include <sstream>

#include "Performance/Interpretation.h"
#ifndef VISION_BEFORE
#include "Performance/Strokes.h"
#endif

using namespace Interpretation;
using Performer::FScore;

static std::string Slurp(const std::string& Path)
{
	std::ifstream In(Path, std::ios::binary);
	return {std::istreambuf_iterator<char>(In), {}};
}

static bool Load(const std::string& Path, FScore& Score)
{
	std::ifstream In(Path);
	std::string Line;
	int Parts = 1;
#ifndef VISION_BEFORE
	std::vector<double> Across;
#endif
	while (std::getline(In, Line))
	{
		std::istringstream W(Line);
		char Kind; W >> Kind;
		if (Kind == 'b')
		{
			Performer::FBar B; W >> B.Beat >> B.Length >> B.Meter >> B.BeatType >> B.Fifths;
			for (std::string Sign; W >> Sign;) { B.bRepeatStart |= Sign == "start"; B.bRepeatEnd |= Sign == "end"; }
			Score.Bars.push_back(B);
		}
		if (Kind == 't') { Performer::FTempo T; W >> T.Beat >> T.BPM; Score.Tempos.push_back(T); }
		if (Kind == 'd') { Performer::FDynamic D; W >> D.Beat >> D.Staff >> D.Level; Score.Dynamics.push_back(D); }
		if (Kind == 'h') { Performer::FHairpin H; int Grow = 1; W >> H.Start >> H.End >> Grow; H.bGrow = Grow != 0; Score.Hairpins.push_back(H); }
		if (Kind == 'p') { Performer::FPedal P; int Down = 1; W >> P.Beat >> Down; P.bDown = Down != 0; Score.Pedals.push_back(P); }
		if (Kind == 'r') { Performer::FTempoRamp R; W >> R.Start >> R.End >> R.Ratio; Score.Ramps.push_back(R); }
		if (Kind == 'n')
		{
			Performer::FNote N; int Grace;
			W >> N.Beat >> N.Length >> N.Pitch >> N.Staff >> N.Voice >> Grace;
			for (std::string Item; W >> Item;)
			{
				const std::string Key = Item.substr(0, Item.find('='));
				const double V = std::atof(Item.substr(Item.find('=') + 1).c_str());
				if (Key == "part") N.Part = int(V);
#ifndef VISION_BEFORE
				if (Key == "bar") N.Bar = int(V);
#endif
				if (Key == "hand") N.Hand = int(V);
				if (Key == "marks") N.Marks = uint32_t(V);
				if (Key == "slur") N.Slur = int(V);
				if (Key == "trem") N.Tremolo = int(V);
#ifndef VISION_BEFORE
				if (Key == "slash") N.Slash = int8_t(V);
				if (Key == "value") N.GraceValue = float(V);
				if (Key == "before") N.StealBefore = float(V);
				if (Key == "after") N.StealAfter = float(V);
				if (Key == "make") N.MakeTime = float(V);
				if (Key == "shared") N.bGraceShared = V != 0;
				if (Key == "x") { Across.resize(Score.Notes.size() + 1, -1); Across.back() = V; }
#endif
				Parts = std::max(Parts, N.Part + 1);
			}
			if (Grace) { N.Marks |= Performer::Grace; N.GraceOrder = Grace; }
			N.Id = int(Score.Notes.size()); Score.Notes.push_back(N);
		}
	}
#ifndef VISION_BEFORE
	if (!Across.empty())
	{
		Across.resize(Score.Notes.size(), -1);
		for (auto& N : Score.Notes)        // the bar that a small note is printed in is known to the importer
			if (N.Bar < 0) for (int i = 0; i < int(Score.Bars.size()); ++i) if (Score.Bars[i].Beat < N.Beat + 1e-6) N.Bar = i;
		Performer::ShareGraces(Score.Notes, Across);
		Performer::NumberGraces(Score.Notes);
	}
#endif
	Score.Programs.assign(Parts, 0);
	return !Score.Notes.empty() && !Score.Bars.empty();
}

/** Keeps a run of bars, as the game does when it loads one section. */
static void Cut(FScore& Score, int From, int To)
{
	const double Start = Score.Bars[From].Beat, End = Score.Bars[To].Beat + Score.Bars[To].Length;
	std::vector<Performer::FBar> Bars(Score.Bars.begin() + From, Score.Bars.begin() + To + 1);
	for (auto& B : Bars) B.Beat -= Start;
	Score.Bars = Bars;
	std::vector<Performer::FNote> Notes;
	for (auto N : Score.Notes) if (N.Beat > Start - 1e-6 && N.Beat < End - 1e-6) { N.Beat -= Start; N.Id = int(Notes.size()); Notes.push_back(N); }
	Score.Notes = Notes;
}

int main(int Argc, char** Argv)
{
	if (Argc < 4) return 1;
	const std::string Task = Argv[1];
	FScore Score;
	ScoreMap::FMap Map;
	if (!Load(Argv[2], Score)) { std::cerr << "No score\n"; return 2; }
	const bool bMap = Map.Read(Slurp(Argv[3]));
	if (!bMap && std::string(Argv[3]) != "-") { std::cerr << "No map\n"; return 2; }
	FModel Model;
	std::vector<FPick> Picks;
	FStyle Style;
	std::string Clock, Notes, Same, Mode, Why;
	uint32_t Seed = 1;
	double BPM = 0;
	int From = 0, To = int(Score.Bars.size()) - 1;
	for (int i = 4; i < Argc; ++i)
	{
		const std::string A = Argv[i];
		const auto Is = [&](const char* K) { return A.rfind(K, 0) == 0; };
		const std::string V = A.substr(A.find('=') + 1);
		if (Is("-model=")) { const auto S = Slurp(V); if (!Model.Read({S.begin(), S.end()})) { std::cerr << "Unreadable model\n"; return 3; } }
		if (Is("-seed=")) Seed = uint32_t(std::atoi(V.c_str()));
		if (Is("-bpm=")) BPM = std::atof(V.c_str());
		if (Is("-clock=")) Clock = V;
		if (Is("-notes=")) Notes = V;
		if (Is("-same=")) Same = V;
		if (Is("-why=")) Why = V;
		if (Is("-mode=")) Mode = V;
		if (Is("-preset=")) { const auto* P = FindPreset(V); if (!P) { std::cerr << "Unknown preset\n"; return 3; } Style = P->Style; }
		if (Is("-set=")) { const int K = FindKnob(V.substr(0, V.find(':'))); if (K < 0) { std::cerr << "Unknown control " << V << "\n"; return 3; } Style.V[K] = float(std::atof(V.substr(V.find(':') + 1).c_str())); }
		if (Is("-bars=")) { From = std::atoi(V.c_str()); To = std::atoi(V.substr(V.find('-') + 1).c_str()); }
		if (Is("-profile="))
		{
			const size_t Star = V.rfind('*');
			auto P = std::make_shared<FProfile>();
			if (!P->Read(Slurp(V.substr(0, Star)))) { std::cerr << "Unreadable profile\n"; return 3; }
			Picks.push_back({P, Star == std::string::npos ? 1.f : float(std::atof(V.substr(Star + 1).c_str()))});
		}
	}
	if (From > 0 || To + 1 < int(Score.Bars.size())) Cut(Score, From, To);
	if (Task == "play" && Argc > 4 && (!Notes.empty() || !Mode.empty()))
	{
		const FScore Played = Performer::Unfold(Score, Performer::Route(Score.Bars));
		if (!Notes.empty())
		{
			std::ofstream Out(Notes);
			for (size_t i = 0; i < Played.Notes.size(); ++i)
			{
				const auto& N = Played.Notes[i];
				Out << i << ' ' << N.Beat << ' ' << N.Length << ' ' << N.Pitch << ' ' << N.Part << ' ' << N.Staff << ' ' << N.Voice << ' ' << N.Marks << ' ' << N.GraceOrder << ' ' << N.Tremolo << ' ' << N.Written << ' ' << N.Visit << '\n';
			}
		}
		if (!Mode.empty())
		{
			std::vector<Performer::FBeatPoint> Points;
			Performer::FOptions Options; Options.Seed = Seed;
#ifdef VISION_BEFORE
			const auto Events = Mode == "straight" ? Performer::Straight(Played, Points) : Performer::Perform(Played, Options, &Points);
#else
			Performer::FPerformanceCounts Counts;
			const auto Events = Mode == "straight" ? Performer::Straight(Played, Points, &Counts) : Performer::Perform(Played, Options, &Points, &Counts);
			if (!Same.empty()) { std::ofstream S(Same); for (const auto& P : Counts.Same) S << P.first << ' ' << P.second << '\n'; for (int N : Counts.Plain) S << "plain " << N << '\n'; }
#endif
			std::ofstream Out(Argv[4]);
			char Row[96];
			for (const auto& E : Events) { std::snprintf(Row, sizeof Row, "%.6f %d %d %d %d\n", E.Time, E.Status, E.Data1, E.Data2, E.Note); Out << Row; }
			if (!Clock.empty()) { std::ofstream C(Clock); for (const auto& P : Points) { std::snprintf(Row, sizeof Row, "%.6f %.6f\n", P.Beat, P.Time); C << Row; } }
			std::cout << Events.size() << " events\n";
			return 0;
		}
	}
	const auto T0 = std::chrono::steady_clock::now();
	const auto Read = Analyse(Score, bMap ? &Map : nullptr, From);
	const auto T1 = std::chrono::steady_clock::now();
	if (!Read) return 4;
	const auto Ms = [](auto A, auto B) { return std::chrono::duration<double, std::milli>(B - A).count(); };
	if (Task == "features" && Argc > 4)
	{
		std::ofstream Out(Argv[4], std::ios::binary);
		const auto Int = [&](int32_t V) { Out.write(reinterpret_cast<const char*>(&V), 4); };
		const auto Double = [&](double V) { Out.write(reinterpret_cast<const char*>(&V), 8); };
		Int(int(Read->Events.size())); Int(int(Read->Notes.size())); Int(EventFeatures); Int(NoteFeatures); Int(int(Read->Phrases.size()));
		for (const auto& E : Read->Events) { Double(E.Beat); Double(E.Gap); Double(Read->Seconds(E.Beat)); Double(E.Phrase); Double(E.Piece); Double(E.Written); Double(double(std::upper_bound(Read->Sections.begin(), Read->Sections.end(), E.Beat + 1e-3) - Read->Sections.begin())); }
		for (const auto& N : Read->Notes) { Double(N.Id); Double(N.Event); Double(N.Pitch); Double(N.Length); Double(N.bMelody ? 1 : N.bBass ? 2 : 0); }
		for (const auto& P : Read->Phrases) { Double(P.Start); Double(P.End); Double(P.Peak); Double(P.Strength); }
		Out.write(reinterpret_cast<const char*>(Read->EventX.data()), Read->EventX.size() * 4);
		Out.write(reinterpret_cast<const char*>(Read->NoteX.data()), Read->NoteX.size() * 4);
		std::cout << Read->Events.size() << " events, " << Read->Notes.size() << " notes, " << Read->Phrases.size() << " phrases, " << Read->Pieces.size() - 1 << " pieces, " << Ms(T0, T1) << " ms\n";
		return 0;
	}
	if (Task == "predict" && Argc > 4 && Model.Ready())
	{
		std::vector<float> E, N;
		Predict(*Read, Model, Picks.empty() ? Model.Average : Picks[0].Profile->Trait, E, N);
		std::ofstream Out(Argv[4], std::ios::binary);
		Out.write(reinterpret_cast<const char*>(E.data()), E.size() * 4);
		Out.write(reinterpret_cast<const char*>(N.data()), N.size() * 4);
		std::cout << "predicted in " << Ms(T1, std::chrono::steady_clock::now()) << " ms\n";
		return 0;
	}
	if (Task == "play" && Argc > 4)
	{
		FRegion Region; Region.Style = Style; Region.Profiles = Picks; Region.BPM = BPM;
		const auto Made = Perform(*Read, {Region}, Model.Ready() ? &Model : nullptr, Seed);
		const auto T2 = std::chrono::steady_clock::now();
		std::ofstream Out(Argv[4]);
		char Row[96];
		for (const auto& E : Made.Events) { std::snprintf(Row, sizeof Row, "%.6f %d %d %d %d\n", E.Time, E.Status, E.Data1, E.Data2, E.Note); Out << Row; }
#ifndef VISION_BEFORE
		if (!Same.empty()) { std::ofstream S(Same); for (const auto& P : Made.Same) S << P.first << ' ' << P.second << '\n'; for (int N : Made.Plain) S << "plain " << N << '\n'; }
		if (!Why.empty()) std::ofstream(Why) << Explain(*Read, Made);
#endif
		if (!Clock.empty()) { std::ofstream C(Clock); for (const auto& P : Made.Clock) { std::snprintf(Row, sizeof Row, "%.6f %.6f\n", P.Beat, P.Time); C << Row; } }
		std::cout << Made.Events.size() << " events, " << Made.Clock.back().Time << " s, " << Made.Pedals << " pedals, " << Made.Rolls << " rolled, reference " << Made.ReferenceShare << ", read " << Ms(T0, T1) << " ms, play " << Ms(T1, T2) << " ms\n";
		return 0;
	}
	return 1;
}
