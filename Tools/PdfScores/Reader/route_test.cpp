// Checks the order in which printed bars are played and what is heard at the jumps. Run with route_test.py.
#include "Performance/ScorePerformer.h"
#include <cmath>
#include <cstdio>
#include <sstream>

using namespace Performer;
static int Failed = 0;
static void Check(bool bGood, const std::string& What) { if (!bGood) { ++Failed; std::printf("FAILED %s\n", What.c_str()); } }

/** Bars from a sketch: | plain, [ repeat start, ] repeat end, 1 2 3 one ending bar, a b open and close a longer first ending. */
static std::vector<FBar> Bars(int N) { std::vector<FBar> B(N); for (int i = 0; i < N; ++i) { B[i].Beat = 4 * i; B[i].Length = 4; } return B; }
static void Ending(std::vector<FBar>& B, int First, int Last, uint32_t Passes)
{
	for (int i = First; i <= Last; ++i) B[i - 1].Ending = Passes;
	B[First - 1].bEndingStart = true; B[Last - 1].bEndingStop = true;
}
static std::string Show(const std::vector<FVisit>& V)
{
	std::ostringstream S;
	for (size_t i = 0; i < V.size();)
	{
		size_t j = i;
		while (j + 1 < V.size() && V[j + 1].Bar == V[j].Bar + 1) ++j;
		S << (i ? " " : "") << V[i].Bar + 1;
		if (j > i) S << "-" << V[j].Bar + 1;
		i = j + 1;
	}
	return S.str();
}
static void Order(const char* Name, const std::vector<FBar>& B, const std::string& Expected)
{
	const auto V = Route(B);
	Check(Show(V) == Expected, std::string(Name) + ": " + Show(V) + " instead of " + Expected);
	double At = 0;
	for (const auto& X : V) { Check(std::abs(X.Beat - At) < 1e-9, std::string(Name) + " beats"); At += X.Length; }
}
static FNote Note(int Pitch, double Beat, double Length) { FNote N; N.Pitch = Pitch; N.Beat = Beat; N.Length = Length; return N; }

int main()
{
	{ Order("no signs", Bars(5), "1-5"); auto B = Bars(5); B[2].Line = FBar::Double; Order("plain double bar", B, "1-5"); }
	{ auto B = Bars(6); B[3].bRepeatEnd = true; Order("implicit start", B, "1-4 1-6"); }
	{ auto B = Bars(8); B[3].bRepeatEnd = true; B[7].bRepeatEnd = true; Order("implicit second start", B, "1-4 1-8 5-8"); }
	{ auto B = Bars(8); B[2].bRepeatStart = true; B[5].bRepeatEnd = true; Order("both signs", B, "1-6 3-8"); }
	{ auto B = Bars(8); B[2].bRepeatStart = true; B[5].bRepeatEnd = true; B[5].Times = 3; Order("three times", B, "1-6 3-6 3-8"); }
	{ auto B = Bars(6); B[2].bRepeatStart = true; Order("start without end", B, "1-6"); }
	{
		// The repeat opened in bar 3 is never closed, and a variation begins in bar 5.
		auto B = Bars(8); B[2].bRepeatStart = true; B[6].bRepeatEnd = true;
		Order("no new piece", B, "1-7 3-8");
		B[4].bSystem = true; Order("a new line alone is no new piece", B, "1-7 3-8");
		B[4].Sign = FBar::Figures; Order("the time signature again", B, "1-7 5-8");
		B[4].BeatType = 8; Order("another time signature", B, "1-7 3-8");
		B[4].Sign = FBar::NoSign; B[3].Line = FBar::Final; Order("a final bar line", B, "1-7 5-8");
		B[3].bRepeatEnd = true; Order("a closed repeat", B, "1-4 3-7 5-8");
	}
	{ auto B = Bars(6); B[1].bRepeatStart = true; B[3].bRepeatStart = true; B[4].bRepeatEnd = true; Order("start twice", B, "1-5 4-6"); }
	{ auto B = Bars(6); B[4].bRepeatEnd = true; Ending(B, 5, 5, 1); Ending(B, 6, 6, 2); Order("two endings", B, "1-5 1-4 6"); }
	{ auto B = Bars(9); B[5].bRepeatEnd = true; Ending(B, 5, 6, 1); Ending(B, 7, 8, 2); Order("endings of two bars", B, "1-6 1-4 7-9"); }
	{ auto B = Bars(9); B[5].bRepeatEnd = true; Ending(B, 5, 6, 1); B[6].Ending = 2; B[6].bEndingStart = true; Order("open second ending", B, "1-6 1-4 7-9"); }
	{ auto B = Bars(8); B[4].bRepeatEnd = B[5].bRepeatEnd = true; Ending(B, 5, 5, 3); Ending(B, 6, 6, 4); B[5].bRepeatEnd = false; Order("one bracket for two passes", B, "1-5 1-5 1-4 6-8"); }
	{ auto B = Bars(8); B[4].bRepeatEnd = B[5].bRepeatEnd = true; Ending(B, 5, 5, 1); Ending(B, 6, 6, 2); Ending(B, 7, 7, 4); Order("three endings", B, "1-5 1-4 6 1-4 7-8"); }
	{ auto B = Bars(6); Ending(B, 5, 5, 1); Ending(B, 6, 6, 2); Order("dots lost at the first ending", B, "1-5 1-4 6"); }
	{ auto B = Bars(6); Ending(B, 5, 5, 1); Order("first ending without any repeat", B, "1-6"); }
	{ auto B = Bars(6); Ending(B, 5, 5, 2); Order("second ending alone", B, "1-6"); }
	{ auto B = Bars(6); B[4].bRepeatEnd = true; Ending(B, 5, 5, 1); Order("first ending alone", B, "1-5 1-4 6"); }
	{ auto B = Bars(6); B[4].bRepeatEnd = true; B[4].Times = 1; Ending(B, 5, 5, 1); Ending(B, 6, 6, 2); Order("target outside a selection", B, "1-4 6"); }
	{ auto B = Bars(5); B[4].bRepeatEnd = true; B[4].Times = 1; Ending(B, 5, 5, 1); Order("second ending outside a selection", B, "1-5"); }
	{ auto B = Bars(6); B[3].bRepeatEnd = true; B[3].Times = 1; Order("repeat cut off", B, "1-6"); }
	{ auto B = Bars(6); B[5].Jump = FBar::DaCapo; B[2].Jump = FBar::Fine; Order("da capo al fine", B, "1-6 1-3"); }
	{ auto B = Bars(8); B[1].Jump = FBar::Segno; B[5].Jump = FBar::DalSegno; B[3].Jump = FBar::ToCoda; B[6].Jump = FBar::Coda; Order("dal segno al coda", B, "1-6 2-4 7-8"); }
	{ auto B = Bars(8); B[3].bRepeatEnd = true; Ending(B, 4, 4, 1); Ending(B, 5, 5, 2); B[7].Jump = FBar::DaCapo; Order("da capo takes the last ending", B, "1-4 1-3 5-8 1-3 5-8"); }
	{
		// A theme and two variations of an old edition. Each has a first part with the word Fine and leads back to its own beginning.
		auto B = Bars(18);
		for (int k : {0, 6, 12}) { B[k + 1].bRepeatEnd = true; B[k + 1].Jump = FBar::Fine; B[k + 5].Jump = FBar::DaCapo; B[k + 5].Line = FBar::Heavy; }
		Order("da capo in every variation", B, "1-2 1-6 1-2 7-8 7-12 7-8 13-14 13-18 13-14");
		for (int k : {0, 6, 12}) { B[k].Jump = FBar::Segno; B[k + 5].Jump = FBar::DalSegno; B[k + 5].Line = FBar::Plain; }
		Order("dal segno in every variation", B, "1-2 1-6 1-2 7-8 7-12 7-8 13-14 13-18 13-14");
		B[17].Jump = FBar::DalSegno | FBar::Segno;
		Order("the sign stands at the jump too", B, "1-2 1-6 1-2 7-8 7-12 7-8 13-14 13-18 13-14");
	}
	{ auto B = Bars(8); B[1].Jump = FBar::Fine; B[4].Jump = B[7].Jump = FBar::DaCapo; Order("rondeau", B, "1-5 1-2 6-8 1-2"); }
	{ auto B = Bars(8); B[0].Jump = FBar::Segno; B[1].Jump = FBar::Fine; B[4].Jump = B[7].Jump = FBar::DalSegno; Order("rondeau with a sign", B, "1-5 1-2 6-8 1-2"); }
	{ auto B = Bars(8); B[3].Line = FBar::Heavy; B[5].bRepeatEnd = true; B[7].Jump = FBar::DaCapo; Order("trio without the word fine", B, "1-6 5-8 1-4"); }
	{ auto B = Bars(10); B[3].Line = FBar::Final; B[7].Line = FBar::Final; B[7].Jump = FBar::DaCapo; Order("trio, then another movement", B, "1-8 1-4 9-10"); }
	{ auto B = Bars(8); B[4].Jump = FBar::DaCapo; Order("da capo in the middle of nothing", B, "1-8"); }
	{
		// Three variations of an old print: each has the sign at its head and D.C. at its end. The word Fine was read in the first one only.
		auto B = Bars(18);
		for (int k : {0, 6, 12}) { B[k].Jump = FBar::Segno; B[k + 1].bRepeatEnd = true; B[k + 5].Jump = FBar::DaCapo; B[k + 5].Line = FBar::Heavy; }
		B[1].Jump = FBar::Fine;
		Order("da capo to the sign", B, "1-2 1-6 1-2 7-8 7-12 7-8 13-14 13-18 13-14");
	}
	{
		// As above, but neither the sign nor the word was read in the second and third one.
		auto B = Bars(18);
		for (int k : {0, 6, 12}) { B[k + 1].bRepeatEnd = true; B[k + 5].Jump = FBar::DaCapo; }
		B[0].Jump = FBar::Segno;
		Order("a sign is used once", B, "1-2 1-6 1-2 7-8 7-12 7-8 13-14 13-18 13-14");
	}
	{
		// A variation with D.C., one written out in full, and another with D.C. Only the last one is played again at the end.
		auto B = Bars(18);
		B[1].Jump = FBar::Fine; B[5].Jump = B[17].Jump = FBar::DaCapo;
		for (int k : {1, 7, 11, 13}) B[k].bRepeatEnd = true;
		Order("da capo after a variation written out", B, "1-2 1-6 1-2 7-8 7-12 9-14 13-18 13-14");
	}
	{
		// The word Fine was read in the first variation only, and a thick double bar line stands before the second one.
		auto B = Bars(18);
		B[1].Jump = FBar::Fine; B[6].Jump = FBar::Segno; B[5].Line = FBar::Heavy;
		for (int k : {0, 6, 12}) { B[k + 1].bRepeatEnd = true; B[k + 5].Jump = FBar::DaCapo; }
		Order("no way back to an earlier variation", B, "1-2 1-6 1-2 7-8 7-12 7-8 13-14 13-18 13-14");
	}
	{ auto B = Bars(12); B[1].Jump = B[7].Jump = FBar::Fine; B[5].Jump = B[11].Jump = FBar::DaCapo; Order("each variation has its own fine", B, "1-6 1-2 7-12 7-8"); }
	{ auto B = Bars(12); B[3].Jump = FBar::Fine; B[3].Line = B[7].Line = B[11].Line = FBar::Final; B[5].bRepeatEnd = B[9].bRepeatEnd = true; B[7].Jump = B[11].Jump = FBar::DaCapo; Order("two trios", B, "1-6 5-8 1-4 9-10 9-12 1-4"); }
	{ auto B = Bars(8); B[0].Jump = FBar::Segno; B[2].bRepeatEnd = true; Ending(B, 3, 3, 1); Ending(B, 4, 4, 2); B[7].Jump = FBar::DaCapo; Order("da capo to the sign with endings", B, "1-3 1-2 4-8 1-2 4"); }
	{ auto B = Bars(8); B[3].Jump = FBar::Segno; B[7].Jump = FBar::DaCapo; Order("a sign in the middle is no beginning", B, "1-8 1-8"); }
	{ auto B = Bars(10); B[2].Line = FBar::Double; B[3].Jump = FBar::Segno; B[5].Jump = FBar::DalSegno; B[1].Jump = FBar::Fine; B[9].Jump = FBar::DaCapo; Order("the sign belongs to the dal segno", B, "1-6 4-10 1-2"); }
	{ auto B = Bars(8); B[4].Jump = FBar::DalSegno; Order("dal segno without a sign", B, "1-8"); }
	{ auto B = Bars(8); B[3].bRepeatEnd = true; Ending(B, 4, 4, 1); Ending(B, 5, 5, 2); B[3].Jump = FBar::Fine; B[7].Jump = FBar::DaCapo; Order("the word fine in the first ending", B, "1-4 1-3 5-8 1-4"); }
	{ auto B = Bars(8); B[2].Jump = FBar::ToCoda; B[5].Jump = FBar::DaCapo; B[6].Jump = FBar::Coda; B[7].bRepeatEnd = B[6].bRepeatStart = true; Order("a coda with a repeat", B, "1-6 1-3 7-8 7-8"); }
	{ auto B = Bars(6); B[2].Line = FBar::Heavy; B[5].bRepeatEnd = true; Order("a repeat after a thick double bar", B, "1-6 4-6"); }
	{ auto B = Bars(40); for (auto& X : B) { X.bRepeatStart = X.bRepeatEnd = true; X.Times = 99; } Check(Route(B).size() == 40 * 9, "passes are bounded"); }

	// The first page of a set of variations, sign by sign.
	{
		auto B = Bars(49);
		B[7].bRepeatEnd = B[8].bRepeatStart = B[23].bRepeatEnd = B[24].bRepeatStart = B[31].bRepeatEnd = B[33].bRepeatStart = B[48].bRepeatEnd = true;
		Ending(B, 32, 32, 1); Ending(B, 33, 33, 2);
		Order("variations", B, "1-8 1-24 9-32 25-31 33-49 34-49");
		Check(Route(B).size() == 96, "96 visits");
	}
	{
		// Two bars, the second a first ending. A note held into it, one struck in the second ending, and a tie into both.
		FScore S;
		S.Programs = {0};
		S.Bars = Bars(4);
		S.Bars[1].bRepeatEnd = true; Ending(S.Bars, 2, 2, 1); Ending(S.Bars, 3, 3, 2);
		S.Notes = {Note(60, 0, 8), Note(64, 2, 2), Note(60, 8, 2), Note(67, 12, 4)};
		S.Notes[2].bTieIn = true;
		S.Dynamics = {{0, 0, 0, 2, false}, {4, 0, 0, 6, false}};
		S.Pedals = {{4, 0, true}, {9, 0, false}};
		S.Tempos = {{0, 100}, {5, 50}};
		const FScore P = Unfold(S, Route(S.Bars));
		Check(P.Bars.size() == 5 && P.Bars[2].Written == 0 && P.Bars[2].Pass == 2 && P.Bars[3].Written == 2, "bars of the played score");
		int C = 0; double Longest = 0;
		for (const auto& N : P.Notes) if (N.Pitch == 60) { ++C; Longest = std::max(Longest, N.Length); }
		Check(C == 2, "a tie into both endings");
		Check(std::abs(P.Notes[0].Length - 8) < 1e-9, "held through the first ending");
		for (const auto& N : P.Notes) if (N.Pitch == 60 && N.Beat > 7) Check(std::abs(N.Length - 6) < 1e-9, "held into the second ending");
		bool bBack = false, bFast = false;
		for (const auto& D : P.Dynamics) bBack |= std::abs(D.Beat - 8) < 1e-9 && D.Level == 2;
		for (const auto& T : P.Tempos) bFast |= std::abs(T.Beat - 8) < 1e-9 && T.BPM == 100;
		Check(bBack, "dynamics go back"); Check(bFast, "tempo goes back");
		bool bUp = false;
		for (const auto& D : P.Pedals) bUp |= std::abs(D.Beat - 8) < 1e-9 && !D.bDown;
		Check(bUp, "the foot comes up at the jump");
		std::vector<FBeatPoint> Clock;
		int On = 0, Off = 0;
		for (const auto& E : Straight(P, Clock)) { On += E.IsOn(); Off += E.IsOff(); }
		Check(On == Off && On == int(P.Notes.size()), "every key comes up");
	}
	{
		// A note held over the start of a repeated section is struck again when the section comes back.
		FScore S;
		S.Programs = {0}; S.Bars = Bars(3); S.Bars[1].bRepeatStart = S.Bars[1].bRepeatEnd = true;
		S.Notes = {Note(60, 0, 6), Note(62, 6, 6)};
		const FScore P = Unfold(S, Route(S.Bars));
		Check(P.Notes.size() == 4, "struck again after a jump");
		Check(P.Notes.size() == 4 && P.Notes[1].Pitch == 62 && std::abs(P.Notes[1].Length - 2) < 1e-9, "released at the jump");
	}
	{
		// Two hollow chords, three strokes: eight thirty-seconds to a quarter.
		FScore S;
		S.Programs = {0}; S.Bars = Bars(1);
		auto A = Note(72, 0, 1), C = Note(75, 0, 1), D = Note(66, 1, 1);
		A.Shake = C.Shake = 1; D.Shake = 2; A.Tremolo = C.Tremolo = D.Tremolo = 1;
		S.Notes = {A, C, D, Note(43, 2, 2)};
		const FScore P = Unfold(S, Route(S.Bars));
		int High = 0, Low = 0;
		for (const auto& N : P.Notes) { High += N.Pitch == 72 && N.Written == 0; Low += N.Pitch == 66 && N.Written == 2; Check(N.Pitch == 43 || std::abs(N.Length - .5) < 1e-9, "stroke length"); }
		Check(High == 2 && Low == 2 && P.Notes.size() == 7, "tremolo between chords");
	}
	{
		// Without repeats the played score is the written one.
		FScore S;
		S.Programs = {0}; S.Bars = Bars(3);
		S.Notes = {Note(60, 0, 1), Note(64, 3, 6), Note(62, 11, 1)};
		S.Hairpins = {{1, 7, 0, true}}; S.Pedals = {{0, 0, true}, {12, 0, false}};
		const FScore P = Unfold(S, Route(S.Bars));
		Check(IsPlain(Route(S.Bars)) && P.Notes.size() == 3 && P.Notes[1].Length == 6 && P.Hairpins.size() == 1 && P.Pedals.size() == 2 && P.Dynamics.empty(), "nothing to repeat");
	}
	{
		// Signs that make no sense together, as a poor scan can give them. Play must end, and every visit must be a real one.
		uint32_t State = 1;
		const auto Dice = [&](int Of) { State = State * 1664525u + 1013904223u; return int((State >> 16) % uint32_t(Of)); };
		bool bEnds = true, bReal = true, bPaired = true;
		for (int Score = 0; Score < 20000; ++Score)
		{
			const int N = 1 + Dice(12);
			FScore S;
			S.Programs = {0}; S.Bars = Bars(N);
			for (int i = 0; i < N; ++i)
			{
				FBar& B = S.Bars[i];
				B.bRepeatStart = !Dice(4); B.bRepeatEnd = !Dice(4);
				if (!Dice(6)) B.Times = Dice(300) - 5;
				if (!Dice(3)) { B.Ending = uint32_t(Dice(2) ? 1 << Dice(4) : Dice(65536)); B.bEndingStart = Dice(2) != 0; B.bEndingStop = Dice(2) != 0; }
				if (!Dice(6)) B.Jump = uint8_t(Dice(64));
				if (!Dice(5)) { B.bSystem = true; B.Sign = FBar::Figures; }
				if (!Dice(8)) B.Line = Dice(2) ? FBar::Heavy : FBar::Final;
				S.Notes.push_back(Note(60 + i, 4 * i, 1 + Dice(9)));
			}
			const auto V = Route(S.Bars);
			bEnds &= int(V.size()) <= (10 + N) * N && !V.empty();
			double Beat = 0;
			for (const auto& Visit : V) { bReal &= Visit.Bar >= 0 && Visit.Bar < N && std::abs(Visit.Beat - Beat) < 1e-6; Beat += Visit.Length; }
			std::vector<FBeatPoint> Clock;
			int On = 0, Off = 0;
			for (const auto& E : Straight(Unfold(S, V), Clock)) { On += E.IsOn(); Off += E.IsOff(); }
			bPaired &= On == Off;
		}
		Check(bEnds, "random signs: play ends");
		Check(bReal, "random signs: every visit is a printed bar, one after the other");
		Check(bPaired, "random signs: every key comes up");
	}
	std::printf(Failed ? "%d checks failed\n" : "all good\n", Failed);
	return Failed != 0;
}
