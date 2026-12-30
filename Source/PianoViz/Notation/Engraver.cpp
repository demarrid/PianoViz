#include "Notation/Engraver.h"

#include <algorithm>
#include <cmath>
#include <map>
#include <set>

namespace Engraver
{
using Performer::FBar;
using Performer::FSheetNote;

namespace
{
constexpr double Eps = .01;
constexpr float HeadWidth = 1.18f, StemWidth = .13f, BeamWidth = .5f, BeamStep = .75f;

double Nominal(int Type, int Dots) { return 4. / (1 << Type) * (2 - 1. / (1 << Dots)); }

/** Fills in the note value for a length. True when it is exact. */
bool ValueOf(double Length, FSheetNote& Note)
{
	Note.Actual = Note.Normal = 1;
	for (int Dots = 0; Dots < 3; ++Dots)
		for (int Type = 0; Type < 7; ++Type)
			if (std::abs(Nominal(Type, Dots) - Length) < Eps / 2) { Note.Type = Type; Note.Dots = Dots; return true; }
	static const int Ratios[][2] = {{3, 2}, {5, 4}, {7, 4}};
	for (const auto& Ratio : Ratios)
		for (int Type = 1; Type < 6; ++Type)
			if (std::abs(Nominal(Type, 0) * Ratio[1] / Ratio[0] - Length) < Eps / 2)
			{
				Note.Type = Type; Note.Dots = 0; Note.Actual = Ratio[0]; Note.Normal = Ratio[1];
				return true;
			}
	Note.Dots = 0;
	Note.Type = 6;
	for (int Type = 6; Type >= 0; --Type) if (Nominal(Type, 0) <= Length + Eps) Note.Type = Type;
	return false;
}

/** Sharps or flats the key puts on a step, where 0 is C. */
int KeyAlter(int Step, int Fifths)
{
	static const int Order[7] = {1, 3, 5, 0, 2, 4, 6};    // place of each step in F C G D A E B
	if (Fifths > 0) return Order[Step] < Fifths ? 1 : 0;
	return 6 - Order[Step] < -Fifths ? -1 : 0;
}

void Spell(FSheetNote& Note, int Fifths)
{
	// Pick the name closest to the key on the line of fifths, C = 0.
	const int Class = ((Note.Pitch % 12) + 12) % 12;
	int Fifth = (Class * 7) % 12;
	while (Fifth > Fifths + 7) Fifth -= 12;
	while (Fifth < Fifths - 4) Fifth += 12;
	static const int Steps[7] = {3, 0, 4, 1, 5, 2, 6};    // F C G D A E B
	static const int Natural[7] = {0, 2, 4, 5, 7, 9, 11};
	const int Place = Fifth + 1;
	Note.Step = Steps[((Place % 7) + 7) % 7];
	Note.Alter = int(std::floor(Place / 7.));
	Note.Octave = (Note.Pitch - Note.Alter - Natural[Note.Step]) / 12 - 1;
}

struct FChord
{
	double Beat = 0, Length = 0;
	int Staff = 0, Voice = 0, Bar = 0;
	std::vector<int> Heads;               // sheet notes from low to high
	std::vector<int> Offsets;             // half spaces above the middle line, as printed
	bool bRest = false, bGrace = false, bWholeBar = false;
	int GraceOrder = 0;
	int Type = 2, Dots = 0, Actual = 1, Normal = 1;
	int Forced = 0;                       // stem direction when voices share the staff
	bool bUp = true, bBeamed = false;
	int Octave = 0;                       // 1 printed an octave low under 8va, -1 for 8vb
	float X = 0, Shift = 0, StemEnd = 0;
	std::vector<int> Marks;               // accidental per head, 9 is none
	std::vector<float> MarkX;
	float Left = 0, Right = 0;            // room around the head column
};

float MiddleOf(int Staff) { return Staff ? BassMiddle : TrebleMiddle; }
float YOf(const FChord& Chord, int Offset) { return MiddleOf(Chord.Staff) - Offset * .5f; }

struct FBarPlan
{
	std::vector<FChord> Chords;
	std::vector<double> Beats;
	std::vector<float> Left, Right;       // room needed beside each column
	int Clef[2] = {0, 1};                 // 0 treble, 1 bass
	bool bNewClef = false, bNewKey = false, bNewTime = false;
	int OldFifths = 0;
	float Head = 0, Natural = 0;
};

uint32_t AccidentalGlyph(int Alter)
{
	switch (Alter)
	{
	case -2: return 0xE264;
	case -1: return 0xE260;
	case 1: return 0xE262;
	case 2: return 0xE263;
	default: return 0xE261;
	}
}

float KeyWidth(int Fifths) { return Fifths ? std::abs(Fifths) * 1.f + .8f : 0.f; }

/** How many figures a time signature has, and its numerator. */
int Numerator(const FBar& Bar) { return std::max(1, int(std::lround((Bar.Meter > 0 ? Bar.Meter : Bar.Length) * Bar.BeatType / 4))); }

double BeamUnit(const FBar& Bar)
{
	const int N = Numerator(Bar);
	return Bar.BeatType >= 8 && N % 3 == 0 ? 12. / Bar.BeatType : 1.;
}

class FEngraver
{
	const std::vector<FSheetNote>& Notes;
	const std::vector<FBar>& Bars;
	std::vector<FBarPlan> Plans;

public:
	FEngraver(const std::vector<FSheetNote>& InNotes, const std::vector<FBar>& InBars) : Notes(InNotes), Bars(InBars), Plans(InBars.size()) {}

	std::vector<FSystem> Run(float Width)
	{
		std::vector<FSystem> Out;
		if (Bars.empty()) return Out;
		Collect();
		ChooseClefs();
		for (size_t b = 0; b < Bars.size(); ++b) Prepare(int(b));
		for (int First = 0; First < int(Bars.size());)
		{
			float Used = Opening(First);
			int Last = First;
			while (Last < int(Bars.size()))
			{
				const float Need = Plans[Last].Natural + (Last > First ? Plans[Last].Head : 0);
				if (Last > First && Used + Need > Width - .5f) break;
				Used += Need;
				++Last;
			}
			Out.push_back(Draw(First, Last, Width));
			First = Last;
		}
		JoinTies(Out);
		return Out;
	}

private:
	int BarOf(double Beat) const
	{
		auto It = std::upper_bound(Bars.begin(), Bars.end(), Beat + Eps, [](double B, const FBar& X) { return B < X.Beat; });
		return std::max(0, int(It - Bars.begin()) - 1);
	}

	void Collect()
	{
		// Notes of one voice at one moment form a chord.
		std::map<std::pair<int, long long>, std::vector<size_t>> Found;
		for (size_t i = 0; i < Notes.size(); ++i)
		{
			const FSheetNote& Note = Notes[i];
			const int Bar = BarOf(Note.Beat);
			auto& Chords = Plans[Bar].Chords;
			FChord* Same = nullptr;
			const auto Key = std::make_pair(Bar * 2 + Note.Staff, (long long)(Note.Voice) * 1000000 + std::llround((Note.Beat - Bars[Bar].Beat) * 960));
			if (!Note.bRest && !Note.bGrace)
				for (size_t k : Found[Key])
					if (!Chords[k].bRest && std::abs(Chords[k].Length - Note.Length) < Eps) Same = &Chords[k];
			if (!Same)
			{
				FChord Chord;
				Chord.Beat = Note.Beat; Chord.Length = Note.Length;
				Chord.Staff = Note.Staff; Chord.Voice = Note.Voice; Chord.Bar = Bar;
				Chord.bRest = Note.bRest; Chord.bGrace = Note.bGrace; Chord.bWholeBar = Note.bWholeBar;
				FSheetNote Value = Note;
				if (Value.Type < 0 && !Note.bGrace) ValueOf(Note.Length, Value);
				Chord.Type = std::min(6, Value.Type < 0 ? 3 : Value.Type);
				Chord.Dots = std::min(3, Value.Dots); Chord.Actual = Value.Actual; Chord.Normal = Value.Normal;
				if (!Note.bRest && !Note.bGrace) Found[Key].push_back(Chords.size());
				Chords.push_back(Chord);
				Same = &Chords.back();
			}
			Same->Heads.push_back(int(i));
		}
		for (size_t b = 0; b < Plans.size(); ++b)
		{
			auto& Chords = Plans[b].Chords;
			std::stable_sort(Chords.begin(), Chords.end(), [](const FChord& A, const FChord& B) { return A.Beat < B.Beat - 1e-4; });
			// Nothing to play on a staff is still written.
			for (int Staff = 0; Staff < 2; ++Staff)
				if (std::none_of(Chords.begin(), Chords.end(), [=](const FChord& C) { return C.Staff == Staff; }))
				{
					FChord Rest;
					Rest.Beat = Bars[b].Beat; Rest.Length = Bars[b].Length; Rest.Staff = Staff;
					Rest.bRest = Rest.bWholeBar = true;
					Chords.push_back(Rest);
				}
			// Grace notes count down to the note they lead to.
			std::map<std::pair<int, long long>, int> Order;
			for (size_t k = Chords.size(); k-- > 0;)
				if (Chords[k].bGrace) Chords[k].GraceOrder = ++Order[{Chords[k].Staff, std::llround(Chords[k].Beat * 960)}];
		}
	}

	static int Diatonic(const FSheetNote& Note) { return Note.Octave * 7 + Note.Step; }

	void ChooseClefs()
	{
		for (int Staff = 0; Staff < 2; ++Staff)
		{
			int Clef = Staff;
			for (size_t b = 0; b < Plans.size(); ++b)
			{
				double Sum = 0; int Count = 0, Low = 999, High = -999;
				for (const FChord& Chord : Plans[b].Chords)
				{
					if (Chord.Staff != Staff || Chord.bRest) continue;
					for (int Head : Chord.Heads)
					{
						const int D = Diatonic(Notes[Head]);
						Sum += D; ++Count; Low = std::min(Low, D); High = std::max(High, D);
					}
				}
				// C4 is 28. Leave the usual clef only for music that sits well outside it.
				if (Count)
				{
					const double Mean = Sum / Count;
					if (Staff == 1) Clef = Clef == 1 ? (Mean > 31 && Low >= 27 ? 0 : 1) : (Mean < 29.5 || Low < 24 ? 1 : 0);
					else Clef = Clef == 0 ? (Mean < 25 && High <= 29 ? 1 : 0) : (Mean > 27 || High > 32 ? 0 : 1);
				}
				Plans[b].Clef[Staff] = Clef;
				if (b && Plans[b - 1].Clef[Staff] != Clef) Plans[b].bNewClef = true;
			}
		}
	}

	void Prepare(int b)
	{
		FBarPlan& Plan = Plans[b];
		const FBar& Bar = Bars[b];
		if (b)
		{
			Plan.OldFifths = Bars[b - 1].Fifths;
			Plan.bNewKey = Bar.Fifths != Plan.OldFifths;
			Plan.bNewTime = Bar.BeatType != Bars[b - 1].BeatType || (Bar.Meter > 0 && Bars[b - 1].Meter > 0 && Numerator(Bar) != Numerator(Bars[b - 1]));
		}
		Plan.Head = (Plan.bNewClef ? 2.6f : 0) + (Plan.bNewKey ? KeyWidth(Bar.Fifths ? Bar.Fifths : Plan.OldFifths) + .4f : 0) + (Plan.bNewTime ? 2.6f : 0);

		// Which staves carry more than one voice here, and which voice is on top.
		for (int Staff = 0; Staff < 2; ++Staff)
		{
			std::map<int, std::pair<double, int>> Voices;
			for (const FChord& Chord : Plan.Chords)
				if (Chord.Staff == Staff && !Chord.bRest && !Chord.bGrace)
					for (int Head : Chord.Heads) { auto& V = Voices[Chord.Voice]; V.first += Notes[Head].Pitch; ++V.second; }
			int Top = 0; double Best = -1;
			for (const auto& V : Voices) if (V.second.first / V.second.second > Best) { Best = V.second.first / V.second.second; Top = V.first; }
			for (FChord& Chord : Plan.Chords)
			{
				if (Chord.Staff != Staff || Chord.bWholeBar) continue;
				const bool bShared = std::any_of(Plan.Chords.begin(), Plan.Chords.end(), [&](const FChord& Other)
				{
					return Other.Staff == Staff && Other.Voice != Chord.Voice && !Other.bGrace && !Other.bRest
						&& Other.Beat < Chord.Beat + Chord.Length - Eps && Other.Beat + Other.Length > Chord.Beat + Eps;
				});
				if (bShared) Chord.Forced = Chord.Voice == Top ? 1 : -1;
			}
		}

		for (FChord& Chord : Plan.Chords)
		{
			if (Chord.bRest) continue;
			std::sort(Chord.Heads.begin(), Chord.Heads.end(), [this](int A, int B) { return Diatonic(Notes[A]) != Diatonic(Notes[B]) ? Diatonic(Notes[A]) < Diatonic(Notes[B]) : Notes[A].Pitch < Notes[B].Pitch; });
			for (int Head : Chord.Heads) Chord.Offsets.push_back(Diatonic(Notes[Head]) - (Plan.Clef[Chord.Staff] ? 22 : 34));
		}
		Octaves(Plan);
		Accidentals(Plan, Bar);
		Stems(Plan, Bar);

		// Columns of simultaneous events.
		for (const FChord& Chord : Plan.Chords)
			if (!Chord.bWholeBar && std::none_of(Plan.Beats.begin(), Plan.Beats.end(), [&](double B) { return std::abs(B - Chord.Beat) < Eps; }))
				Plan.Beats.push_back(Chord.Beat);
		if (Plan.Beats.empty()) Plan.Beats.push_back(Bar.Beat);
		std::sort(Plan.Beats.begin(), Plan.Beats.end());
		Plan.Left.assign(Plan.Beats.size(), 0);
		Plan.Right.assign(Plan.Beats.size(), HeadWidth);
		for (size_t c = 0; c < Plan.Beats.size(); ++c)
			Crowd(Plan, Plan.Beats[c], Plan.Left[c], Plan.Right[c]);
		Plan.Natural = Advance(Plan, Bar, 1);
	}

	/** Moves voices apart where their heads would touch, and measures the column. */
	void Crowd(FBarPlan& Plan, double Beat, float& Left, float& Right)
	{
		std::vector<FChord*> Here;
		for (FChord& Chord : Plan.Chords) if (!Chord.bWholeBar && std::abs(Chord.Beat - Beat) < Eps) Here.push_back(&Chord);
		for (FChord* A : Here) for (FChord* B : Here)
		{
			if (A == B || A->bRest || B->bRest || A->bGrace || B->bGrace || A->Staff != B->Staff || A->Shift || B->Shift || A->bUp == B->bUp || !A->bUp) continue;
			bool bClash = false;
			for (int X : A->Offsets) for (int Y : B->Offsets)
				bClash |= std::abs(X - Y) == 1 || (X < Y) || (X == Y && (std::min(A->Type, 2) != std::min(B->Type, 2) || A->Dots != B->Dots));
			if (bClash) B->Shift = HeadWidth + .1f;
		}
		float Grace = 0;
		for (FChord* Chord : Here)
		{
			if (Chord->bGrace) { Grace = std::max(Grace, Chord->GraceOrder * 1.35f + .3f); continue; }
			Left = std::max(Left, Chord->Left - Chord->Shift);
			Right = std::max(Right, Chord->Right + Chord->Shift);
		}
		for (FChord* Chord : Here) if (Chord->bGrace) Chord->Shift = -Left - .2f - Chord->GraceOrder * 1.35f;
		Left += Grace;
	}

	float Advance(const FBarPlan& Plan, const FBar& Bar, float Stretch, std::vector<float>* Places = nullptr) const
	{
		float X = 1.1f + Plan.Left[0];
		for (size_t c = 0; c < Plan.Beats.size(); ++c)
		{
			if (Places) Places->push_back(X);
			const bool bLast = c + 1 == Plan.Beats.size();
			const double Length = std::max(.05, (bLast ? Bar.Beat + Bar.Length : Plan.Beats[c + 1]) - Plan.Beats[c]);
			const float Free = std::max(1.5f, 2.3f * float(std::sqrt(std::min(Length, 6.) / .25))) * Stretch;
			X += std::max(Free, Plan.Right[c] + (bLast ? .5f : Plan.Left[c + 1]) + .35f);
		}
		return X;
	}

	void Octaves(FBarPlan& Plan)
	{
		for (int Staff = 0; Staff < 2; ++Staff)
			for (int Way : {1, -1})
			{
				std::vector<FChord*> Line;
				for (FChord& Chord : Plan.Chords) if (Chord.Staff == Staff && !Chord.bRest) Line.push_back(&Chord);
				int Open = -1;
				for (int i = 0; i < int(Line.size()); ++i)
				{
					const int Low = Line[i]->Offsets.front(), High = Line[i]->Offsets.back();
					const bool bNeeds = Way > 0 ? High >= 12 && Low >= 0 : Low <= -12 && High <= 0;
					const bool bMay = Way > 0 ? Low >= 1 : High <= -1;
					if (bNeeds)
					{
						if (Open < 0) Open = i;
						for (int k = Open; k <= i; ++k) Line[k]->Octave = Way;
						Open = i;
					}
					else if (!bMay) Open = -1;
				}
				for (FChord* Chord : Line) if (Chord->Octave == Way) for (int& Offset : Chord->Offsets) Offset -= Way * 7;
			}
	}

	void Accidentals(FBarPlan& Plan, const FBar& Bar)
	{
		std::map<int, int> State[2];
		std::vector<FChord*> Order;
		for (FChord& Chord : Plan.Chords) if (!Chord.bRest) Order.push_back(&Chord);
		std::stable_sort(Order.begin(), Order.end(), [](const FChord* A, const FChord* B)
		{
			return std::abs(A->Beat - B->Beat) > Eps ? A->Beat < B->Beat : A->bGrace > B->bGrace;
		});
		for (FChord* Chord : Order)
		{
			for (int Head : Chord->Heads)
			{
				const FSheetNote& Note = Notes[Head];
				const int Key = Diatonic(Note);
				auto It = State[Chord->Staff].find(Key);
				const int Now = It == State[Chord->Staff].end() ? KeyAlter(Note.Step, Bar.Fifths) : It->second;
				const bool bShow = Note.Alter != Now && !Note.bContinued;
				Chord->Marks.push_back(bShow ? Note.Alter : 9);
				if (bShow) State[Chord->Staff][Key] = Note.Alter;
			}
			// Stack the signs outward so that none overlap.
			Chord->MarkX.assign(Chord->Heads.size(), 0);
			std::vector<int> Lanes;
			for (size_t k = Chord->Heads.size(); k-- > 0;)
			{
				if (Chord->Marks[k] == 9) continue;
				size_t Lane = 0;
				while (Lane < Lanes.size() && Lanes[Lane] - Chord->Offsets[k] < 6) ++Lane;
				if (Lane == Lanes.size()) Lanes.push_back(0);
				Lanes[Lane] = Chord->Offsets[k];
				Chord->MarkX[k] = -1.25f - Lane * 1.05f;
			}
			if (!Lanes.empty()) Chord->Left = .25f + Lanes.size() * 1.05f;
		}
	}

	void Stems(FBarPlan& Plan, const FBar& Bar)
	{
		for (FChord& Chord : Plan.Chords)
		{
			Chord.Right = HeadWidth + (Chord.Dots ? .3f + .55f * Chord.Dots : 0);
			if (Chord.bRest) continue;
			const int Low = Chord.Offsets.front(), High = Chord.Offsets.back();
			Chord.bUp = Chord.bGrace ? true : Chord.Forced ? Chord.Forced > 0 : -Low > High;
			for (size_t k = 1; k < Chord.Offsets.size(); ++k) if (Chord.Offsets[k] - Chord.Offsets[k - 1] <= 1)
			{
				if (Chord.bUp) Chord.Right = std::max(Chord.Right, 2 * HeadWidth + (Chord.Dots ? .8f : 0));
				else Chord.Left = std::max(Chord.Left, HeadWidth);
			}
		}
		for (std::vector<FChord*>& Group : Groups(Plan, Bar))
		{
			int Forced = 0, High = 0, Low = 0;
			for (FChord* Chord : Group)
			{
				if (Chord->Forced) Forced = Chord->Forced;
				High = std::max(High, Chord->Offsets.back());
				Low = std::min(Low, Chord->Offsets.front());
			}
			for (FChord* Chord : Group) { Chord->bUp = Forced ? Forced > 0 : -Low > High; Chord->bBeamed = true; }
		}
		// A flag reaches further right than the head it belongs to.
		for (FChord& Chord : Plan.Chords)
			if (!Chord.bRest && !Chord.bBeamed && Chord.Type >= 3 && Chord.bUp) Chord.Right = std::max(Chord.Right, HeadWidth + (Chord.bGrace ? .6f : 1.05f));
	}

	/** Neighbouring short notes of one voice inside one beat. */
	std::vector<std::vector<FChord*>> Groups(FBarPlan& Plan, const FBar& Bar) const
	{
		std::map<int, std::vector<FChord*>> Voices;
		for (FChord& Chord : Plan.Chords) if (!Chord.bGrace && !Chord.bWholeBar) Voices[Chord.Staff * 100000 + Chord.Voice].push_back(&Chord);
		const double Unit = BeamUnit(Bar);
		std::vector<std::vector<FChord*>> Out;
		for (auto& Voice : Voices)
		{
			std::vector<FChord*> Group;
			const auto Close = [&]() { if (Group.size() > 1) Out.push_back(Group); Group.clear(); };
			for (FChord* Chord : Voice.second)
			{
				const bool bShort = !Chord->bRest && Chord->Type >= 3;
				if (!Group.empty())
				{
					const FChord* Last = Group.back();
					const auto Slot = [&](double Beat) { return std::floor((Beat - Bar.Beat + Eps) / Unit); };
					if (!bShort || std::abs(Last->Beat + Last->Length - Chord->Beat) > .03 || Slot(Last->Beat) != Slot(Chord->Beat) || Last->Octave != Chord->Octave) Close();
				}
				if (bShort) Group.push_back(Chord);
			}
			Close();
		}
		return Out;
	}

	float Opening(int Bar) const { return 1.2f + 3.2f + KeyWidth(Bars[Bar].Fifths) + (Bar == 0 || Plans[Bar].bNewTime ? 2.6f : 0); }

	// --- Drawing -------------------------------------------------------------

	static void Put(FSystem& S, uint32_t Code, float X, float Y, int Note = -1, float Size = 1, bool bHead = false)
	{
		FItem Item;
		Item.Code = Code; Item.X = X; Item.Y = Y; Item.Note = Note; Item.Size = Size; Item.bHead = bHead;
		S.Items.push_back(Item);
	}
	static void Stroke(FSystem& S, float X, float Y, float X2, float Y2, float Thick, int Note = -1, FItem::EKind Kind = FItem::Line)
	{
		FItem Item;
		Item.Kind = Kind; Item.X = X; Item.Y = Y; Item.X2 = X2; Item.Y2 = Y2; Item.Size = Thick; Item.Note = Note;
		S.Items.push_back(Item);
	}

	static void PutClef(FSystem& S, int Staff, int Clef, float X, float Size)
	{
		// The glyphs sit on the line they name: G4 and F3.
		Put(S, Clef ? 0xE062 : 0xE050, X, MiddleOf(Staff) + (Clef ? -1.f : 1.f), -1, Size);
	}

	static void PutKey(FSystem& S, int Staff, int Clef, int Fifths, float X, bool bCancel)
	{
		static const int Sharps[7] = {4, 1, 5, 2, -1, 3, 0}, Flats[7] = {0, 3, -1, 2, -2, 1, -3};
		for (int i = 0; i < std::abs(Fifths); ++i)
		{
			const int Offset = (Fifths > 0 ? Sharps[i] : Flats[i]) - (Clef ? 2 : 0);
			Put(S, bCancel ? 0xE261 : Fifths > 0 ? 0xE262 : 0xE260, X + i, MiddleOf(Staff) - Offset * .5f);
		}
	}

	static void PutTime(FSystem& S, const FBar& Bar, float X)
	{
		const auto Number = [&](int Value, float Y)
		{
			std::vector<int> Digits;
			for (; Value > 0; Value /= 10) Digits.insert(Digits.begin(), Value % 10);
			float At = X + 1 - Digits.size() * .9f;
			for (int Digit : Digits) { Put(S, 0xE080 + Digit, At, Y); At += 1.8f; }
		};
		for (int Staff = 0; Staff < 2; ++Staff)
		{
			Number(Numerator(Bar), MiddleOf(Staff) - 1);
			Number(Bar.BeatType, MiddleOf(Staff) + 1);
		}
	}

	FSystem Draw(int First, int Last, float Width)
	{
		FSystem S;
		S.Width = Width;
		S.Start = Bars[First].Beat;
		S.End = Bars[Last - 1].Beat + Bars[Last - 1].Length;
		const float Top = TrebleMiddle - 2, Bottom = BassMiddle + 2;
		const float Start = 1.2f;

		// Stretch the bars to fill the line.
		const float Room = Width - .5f - Opening(First);
		const auto Total = [&](float Stretch)
		{
			float Sum = 0;
			for (int b = First; b < Last; ++b) Sum += Advance(Plans[b], Bars[b], Stretch) + (b > First ? Plans[b].Head : 0);
			return Sum;
		};
		float Low = .2f, High = Last == int(Bars.size()) ? 1.7f : 12.f;
		for (int i = 0; i < 24; ++i) { const float Mid = (Low + High) / 2; (Total(Mid) > Room ? High : Low) = Mid; }
		const float Stretch = Low, Squeeze = std::min(1.f, Room / Total(Stretch));

		float X = Start;
		for (int Staff = 0; Staff < 2; ++Staff)
		{
			PutClef(S, Staff, Plans[First].Clef[Staff], X + .5f, 1);
			PutKey(S, Staff, Plans[First].Clef[Staff], Bars[First].Fifths, X + 3.5f, false);
		}
		X += 3.2f + KeyWidth(Bars[First].Fifths);
		if (First == 0 || Plans[First].bNewTime) { PutTime(S, Bars[First], X + .3f); X += 2.6f; }
		Stroke(S, Start, Top, Start, Bottom, .16f);
		Put(S, 0xE000, Start - .95f, Bottom, -1, (Bottom - Top) / 4);

		for (int b = First; b < Last; ++b)
		{
			FBarPlan& Plan = Plans[b];
			const FBar& Bar = Bars[b];
			if (b > First)
			{
				if (Plan.bNewClef)
				{
					for (int Staff = 0; Staff < 2; ++Staff)
						if (Plans[b - 1].Clef[Staff] != Plan.Clef[Staff]) PutClef(S, Staff, Plan.Clef[Staff], X - .1f, .72f);
					X += 2.6f;
				}
				Stroke(S, X, Top, X, Bottom, .16f);
				S.Columns.push_back({Bar.Beat, X});
			}
			else S.Columns.push_back({Bar.Beat, X});
			const float Line = b > First ? X : Start;
			FItem Count;
			Count.Kind = FItem::Text; Count.Code = uint32_t(BarNumber(Bars, b)); Count.X = Line + .15f; Count.Y = Top - 1.35f;
			if (Count.Code) S.Items.push_back(Count);
			if (b > First)
			{
				if (Plan.bNewKey)
				{
					for (int Staff = 0; Staff < 2; ++Staff)
						PutKey(S, Staff, Plan.Clef[Staff], Bar.Fifths ? Bar.Fifths : Plan.OldFifths, X + .7f, Bar.Fifths == 0);
					X += KeyWidth(Bar.Fifths ? Bar.Fifths : Plan.OldFifths) + .4f;
				}
				if (Plan.bNewTime) { PutTime(S, Bar, X + .5f); X += 2.6f; }
			}
			std::vector<float> Places;
			const float Size = Advance(Plan, Bar, Stretch, &Places) * Squeeze;
			for (size_t c = 0; c < Places.size(); ++c)
			{
				Places[c] = X + Places[c] * Squeeze;
				const float Centre = Places[c] + HeadWidth / 2;
				if (Plan.Beats[c] > S.Columns.back().Beat + Eps) S.Columns.push_back({Plan.Beats[c], Centre});
				else if (c == 0) S.Columns.back().X = Centre;    // the cursor meets the downbeat, not the bar line
			}
			for (FChord& Chord : Plan.Chords)
			{
				if (Chord.bWholeBar) { Put(S, 0xE4E3, X + Size / 2 - .55f, MiddleOf(Chord.Staff) - 1, Chord.Heads.empty() ? -1 : Chord.Heads[0]); continue; }
				size_t c = 0;
				while (c + 1 < Plan.Beats.size() && std::abs(Plan.Beats[c] - Chord.Beat) > Eps) ++c;
				Chord.X = Places[c] + Chord.Shift;
			}
			DrawBeams(S, Plan, Bar);
			for (FChord& Chord : Plan.Chords) if (!Chord.bWholeBar) DrawChord(S, Chord);
			DrawTuplets(S, Plan);
			DrawOctaves(S, Plan);
			X += Size;
		}
		S.Columns.push_back({S.End, X - .3f});
		const bool bFinal = Last == int(Bars.size());
		Stroke(S, X, Top, X, Bottom, bFinal ? .5f : .16f);
		if (bFinal) Stroke(S, X - .7f, Top, X - .7f, Bottom, .16f);
		for (int Staff = 0; Staff < 2; ++Staff)
			for (int i = -2; i <= 2; ++i) Stroke(S, Start, MiddleOf(Staff) + i, X, MiddleOf(Staff) + i, .12f);
		return S;
	}

	float StemX(const FChord& Chord) const { return Chord.bUp ? Chord.X + HeadWidth - StemWidth / 2 : Chord.X + StemWidth / 2; }

	void DrawBeams(FSystem& S, FBarPlan& Plan, const FBar& Bar)
	{
		for (FChord& Chord : Plan.Chords)
		{
			if (Chord.bRest || Chord.bBeamed) continue;
			const float High = YOf(Chord, Chord.Offsets.back()), Low = YOf(Chord, Chord.Offsets.front()), Mid = MiddleOf(Chord.Staff);
			const float Length = Chord.bGrace ? 2.4f : 3.5f + std::max(0, Chord.Type - 4) * .75f;
			Chord.StemEnd = Chord.bUp ? High - Length : Low + Length;
			if (!Chord.bGrace && !Chord.Forced) Chord.StemEnd = Chord.bUp ? std::min(Chord.StemEnd, Mid) : std::max(Chord.StemEnd, Mid);
		}
		for (std::vector<FChord*>& Group : Groups(Plan, Bar))
		{
			const bool bUp = Group[0]->bUp;
			const float Way = bUp ? -1.f : 1.f;
			int Most = 3;
			for (FChord* Chord : Group) Most = std::max(Most, Chord->Type);
			const float Reach = 2.7f + (Most - 3) * BeamStep;
			const auto Edge = [&](const FChord* Chord) { return YOf(*Chord, bUp ? Chord->Offsets.back() : Chord->Offsets.front()); };
			const float X0 = StemX(*Group.front()), X1 = StemX(*Group.back());
			float Slope = std::max(-1.f, std::min(1.f, (Edge(Group.back()) - Edge(Group.front())) * .5f)) / std::max(1.f, X1 - X0);
			Slope = std::max(-.2f, std::min(.2f, Slope));
			float Base = bUp ? 1e6f : -1e6f;
			for (FChord* Chord : Group)
			{
				const float Need = Edge(Chord) + Way * Reach - Slope * (StemX(*Chord) - X0);
				Base = bUp ? std::min(Base, Need) : std::max(Base, Need);
			}
			const auto At = [&](float X) { return Base + Slope * (X - X0); };
			for (FChord* Chord : Group) Chord->StemEnd = At(StemX(*Chord));
			for (int Type = 3; Type <= Most; ++Type)
			{
				const float Down = -Way * (BeamWidth / 2 + (Type - 3) * BeamStep);
				for (size_t i = 0; i < Group.size(); ++i)
				{
					if (Group[i]->Type < Type) continue;
					const float A = StemX(*Group[i]);
					if (i + 1 < Group.size() && Group[i + 1]->Type >= Type)
					{
						const float B = StemX(*Group[i + 1]);
						Stroke(S, A - StemWidth / 2, At(A) + Down, B + StemWidth / 2, At(B) + Down, BeamWidth, Group[i + 1]->Heads[0], FItem::Beam);
					}
					else if (i == 0 || Group[i - 1]->Type < Type)
					{
						const float B = A + (i == 0 ? 1.1f : -1.1f);
						Stroke(S, std::min(A, B), At(std::min(A, B)) + Down, std::max(A, B), At(std::max(A, B)) + Down, BeamWidth, Group[i]->Heads[0], FItem::Beam);
					}
				}
			}
		}
	}

	void DrawChord(FSystem& S, const FChord& Chord)
	{
		const int First = Chord.Heads.empty() ? -1 : Chord.Heads[0];
		if (Chord.bRest)
		{
			const float Y = MiddleOf(Chord.Staff) - Chord.Forced * 2.f;
			static const uint32_t Rests[7] = {0xE4E3, 0xE4E4, 0xE4E5, 0xE4E6, 0xE4E7, 0xE4E8, 0xE4E9};
			Put(S, Rests[Chord.Type], Chord.X, Chord.Type == 0 ? Y - 1 : Y, First);
			for (int d = 0; d < Chord.Dots; ++d) Put(S, 0xE1E7, Chord.X + HeadWidth + .3f + d * .55f, Y - .5f, First);
			return;
		}
		const float Scale = Chord.bGrace ? .62f : 1.f;
		const uint32_t Head = Chord.bGrace || Chord.Type >= 2 ? 0xE0A4 : Chord.Type == 1 ? 0xE0A3 : 0xE0A2;
		// Heads a step apart go on both sides of the stem.
		std::vector<float> Side(Chord.Heads.size(), 0);
		const int N = int(Chord.Heads.size());
		for (int i = 1; i < N; ++i)
		{
			const int k = Chord.bUp ? i : N - 1 - i, Before = Chord.bUp ? k - 1 : k + 1;
			if (std::abs(Chord.Offsets[k] - Chord.Offsets[Before]) <= 1 && Side[Before] == 0) Side[k] = Chord.bUp ? HeadWidth - StemWidth : -HeadWidth + StemWidth;
		}
		std::set<int> Dotted;
		for (int k = 0; k < N; ++k)
		{
			const int Offset = Chord.Offsets[k], Note = Chord.Heads[k];
			const float X = Chord.X + Side[k], Y = YOf(Chord, Offset);
			const float Over = .35f * Scale, Wide = (Chord.Type == 0 ? 1.69f : HeadWidth) * Scale;
			for (int Line = 6; Line <= Offset; Line += 2) Stroke(S, X - Over, YOf(Chord, Line), X + Wide + Over, YOf(Chord, Line), .16f, Note);
			for (int Line = -6; Line >= Offset; Line -= 2) Stroke(S, X - Over, YOf(Chord, Line), X + Wide + Over, YOf(Chord, Line), .16f, Note);
			Put(S, Head, X, Y, Note, Scale, true);
			if (Chord.Marks[k] != 9) Put(S, AccidentalGlyph(Chord.Marks[k]), Chord.X + Chord.MarkX[k] * Scale, Y, Note, Scale);
			int Space = Offset % 2 == 0 ? Offset + 1 : Offset;
			if (Chord.Dots && !Dotted.insert(Space).second) Dotted.insert(Space -= 2);
			for (int d = 0; d < Chord.Dots; ++d)
				Put(S, 0xE1E7, Chord.X + *std::max_element(Side.begin(), Side.end()) + (Chord.Type == 0 ? 1.69f : HeadWidth) + .3f + d * .55f, YOf(Chord, Space), Note);
		}
		if (Chord.Type == 0 && !Chord.bGrace) return;
		const float X = Chord.bGrace ? Chord.X + HeadWidth * Scale - .06f : StemX(Chord);
		const float From = YOf(Chord, Chord.bUp ? Chord.Offsets.front() : Chord.Offsets.back()) + (Chord.bUp ? -.17f : .17f) * Scale;
		Stroke(S, X, From, X, Chord.StemEnd, StemWidth * (Chord.bGrace ? .8f : 1.f), First);
		if (Chord.Type >= 3 && !Chord.bBeamed)
			Put(S, 0xE240 + 2 * (std::min(Chord.Type, 6) - 3) + (Chord.bUp ? 0 : 1), X - StemWidth / 2, Chord.StemEnd, First, Scale);
	}

	void DrawTuplets(FSystem& S, FBarPlan& Plan)
	{
		std::map<int, std::vector<FChord*>> Voices;
		for (FChord& Chord : Plan.Chords) if (!Chord.bGrace && !Chord.bWholeBar) Voices[Chord.Staff * 100000 + Chord.Voice].push_back(&Chord);
		for (auto& Voice : Voices)
		{
			std::vector<FChord*> Set;
			double Sum = 0, Target = 0;
			const auto Close = [&]()
			{
				if (Set.size() > 1) Tuplet(S, Set);
				Set.clear();
				Sum = 0;
			};
			for (FChord* Chord : Voice.second)
			{
				if (Chord->Actual == Chord->Normal || (!Set.empty() && Set[0]->Actual != Chord->Actual)) { Close(); if (Chord->Actual == Chord->Normal) continue; }
				if (Set.empty()) Target = Chord->Normal * Nominal(Chord->Type, 0);
				Set.push_back(Chord);
				Sum += Chord->Length;
				// A long note first (quarter, eighth) fills half of what it suggests.
				if (Sum > Target - .02 || (std::abs(Sum - Target / 2) < .02 && Set.back()->Type > Set.front()->Type)) Close();
			}
			Close();
		}
	}

	void Tuplet(FSystem& S, const std::vector<FChord*>& Set)
	{
		bool bBeamed = true;
		int Up = 0;
		float Top = 1e6f, Bottom = -1e6f;
		for (const FChord* Chord : Set)
		{
			bBeamed &= Chord->bBeamed;
			if (Chord->bRest) continue;
			Up += Chord->bUp ? 1 : -1;
			Top = std::min(Top, Chord->bUp ? Chord->StemEnd : YOf(*Chord, Chord->Offsets.back()) - .6f);
			Bottom = std::max(Bottom, Chord->bUp ? YOf(*Chord, Chord->Offsets.front()) + .6f : Chord->StemEnd);
		}
		if (Top > 1e5f) return;
		const bool bAbove = Up >= 0;
		const int Note = Set.back()->Heads.empty() ? -1 : Set.back()->Heads[0];
		const float X0 = Set.front()->X, X1 = Set.back()->X + HeadWidth, Centre = (X0 + X1) / 2;
		const float Y = bAbove ? Top - .5f : Bottom + 1.7f;
		const int Actual = Set[0]->Actual;
		if (Actual >= 10) Put(S, 0xE880 + Actual / 10, Centre - 1.f, Y, Note, .9f);
		Put(S, 0xE880 + Actual % 10, Centre - (Actual >= 10 ? 0 : .5f), Y, Note, .9f);
		if (bBeamed) return;
		const float Line = Y - .6f, Hook = bAbove ? .7f : -.7f;
		Stroke(S, X0, Line, Centre - .9f, Line, .12f, Note);
		Stroke(S, Centre + .9f, Line, X1, Line, .12f, Note);
		Stroke(S, X0, Line, X0, Line + Hook, .12f, Note);
		Stroke(S, X1, Line, X1, Line + Hook, .12f, Note);
	}

	void DrawOctaves(FSystem& S, FBarPlan& Plan)
	{
		for (int Staff = 0; Staff < 2; ++Staff)
		{
			std::vector<const FChord*> Run;
			const auto Close = [&]()
			{
				if (Run.empty()) return;
				const bool bUp = Run[0]->Octave > 0;
				float Y = MiddleOf(Staff) + (bUp ? -3.f : 3.f);
				for (const FChord* Chord : Run)
				{
					const float High = std::min(YOf(*Chord, Chord->Offsets.back()) - .6f, Chord->Type && Chord->bUp ? Chord->StemEnd : 1e6f);
					const float Low = std::max(YOf(*Chord, Chord->Offsets.front()) + .6f, Chord->Type && !Chord->bUp ? Chord->StemEnd : -1e6f);
					Y = bUp ? std::min(Y, High - .4f) : std::max(Y, Low + 1.9f);
				}
				const float X0 = Run.front()->X, X1 = Run.back()->X + HeadWidth + .3f;
				Put(S, bUp ? 0xE511 : 0xE51C, X0 - .3f, Y, Run[0]->Heads[0], .85f);
				if (X1 > X0 + 3.4f)
				{
					Stroke(S, X0 + 3.1f, Y - .6f, X1, Y - .6f, .12f, Run.back()->Heads[0], FItem::Dash);
					Stroke(S, X1, Y - .6f, X1, Y + (bUp ? .2f : -1.4f), .12f, Run.back()->Heads[0]);
				}
				Run.clear();
			};
			for (const FChord& Chord : Plan.Chords)
			{
				if (Chord.Staff != Staff || Chord.bRest) continue;
				if (!Run.empty() && Chord.Octave != Run[0]->Octave) Close();
				if (Chord.Octave) Run.push_back(&Chord);
			}
			Close();
		}
	}

	void JoinTies(std::vector<FSystem>& Systems)
	{
		struct FPlace { const FChord* Chord; int Head; };
		std::map<std::pair<int, long long>, std::vector<FPlace>> Ends;      // continuations by pitch and beat
		for (const FBarPlan& Plan : Plans) for (const FChord& Chord : Plan.Chords)
			for (int k = 0; k < int(Chord.Heads.size()); ++k)
				if (!Chord.bRest && Notes[Chord.Heads[k]].bContinued)
					Ends[{Notes[Chord.Heads[k]].Pitch, std::llround(Chord.Beat * 20)}].push_back({&Chord, k});
		const auto SystemAt = [&](double Beat) -> size_t
		{
			size_t s = 0;
			while (s + 1 < Systems.size() && Systems[s + 1].Start <= Beat + Eps) ++s;
			return s;
		};
		for (const FBarPlan& Plan : Plans) for (const FChord& Chord : Plan.Chords)
			for (int k = 0; k < int(Chord.Heads.size()); ++k)
			{
				if (Chord.bRest || !Notes[Chord.Heads[k]].bTie) continue;
				const long long At = std::llround((Chord.Beat + Chord.Length) * 20);
				const FPlace* To = nullptr;
				for (long long Near : {At, At - 1, At + 1})
				{
					const auto It = Ends.find({Notes[Chord.Heads[k]].Pitch, Near});
					if (To || It == Ends.end()) continue;
					for (const FPlace& Place : It->second) if (!To || Place.Chord->Staff == Chord.Staff) To = &Place;
				}
				if (!To) continue;
				const int N = int(Chord.Heads.size());
				const bool bOver = N > 1 ? k * 2 >= N : Chord.Forced ? Chord.Forced > 0 : !Chord.bUp;
				const float Bulge = bOver ? -1.f : 1.f;
				const float Y = YOf(Chord, Chord.Offsets[k]) + Bulge * .55f;
				const float Y2 = YOf(*To->Chord, To->Chord->Offsets[To->Head]) + Bulge * .55f;
				const float X = Chord.X + HeadWidth * .75f, X2 = To->Chord->X + HeadWidth * .25f;
				const size_t A = SystemAt(Chord.Beat), B = SystemAt(To->Chord->Beat);
				if (A == B) Stroke(Systems[A], X, Y, X2, Y2, Bulge, Chord.Heads[k], FItem::Tie);
				else
				{
					Stroke(Systems[A], X, Y, Systems[A].Columns.back().X, Y, Bulge, Chord.Heads[k], FItem::Tie);
					Stroke(Systems[B], std::max(1.f, X2 - 2.2f), Y2, X2, Y2, Bulge, To->Chord->Heads[To->Head], FItem::Tie);
				}
			}
	}
};
}

float FSystem::XAt(double Beat) const
{
	if (Columns.empty()) return 0;
	for (size_t i = 1; i < Columns.size(); ++i)
		if (Beat < Columns[i].Beat)
		{
			const FColumn &A = Columns[i - 1], &B = Columns[i];
			const double X = std::max(0., (Beat - A.Beat) / std::max(1e-6, B.Beat - A.Beat));
			return float(A.X + X * (B.X - A.X));
		}
	return Columns.back().X;
}

double FSystem::BeatAt(float X) const
{
	if (Columns.empty()) return Start;
	if (X <= Columns[0].X) return Columns[0].Beat;
	for (size_t i = 1; i < Columns.size(); ++i)
		if (X < Columns[i].X)
		{
			const FColumn &A = Columns[i - 1], &B = Columns[i];
			return A.Beat + (B.Beat - A.Beat) * (X - A.X) / std::max(1e-4f, B.X - A.X);
		}
	return Columns.back().Beat;
}

std::vector<FSystem> Layout(const std::vector<FSheetNote>& Notes, const std::vector<FBar>& Bars, float Width)
{
	return FEngraver(Notes, Bars).Run(Width);
}

int BarNumber(const std::vector<FBar>& Bars, int Index)
{
	const double Full = Bars.empty() ? 0 : Bars[0].Meter > 0 ? Bars[0].Meter : Bars.size() > 1 ? Bars[1].Length : 0;
	return Index + (Bars.size() > 1 && Bars[0].Length < Full - Eps ? 0 : 1);
}

int GuessKey(const std::vector<FPlayed>& Notes)
{
	double Weight[12] = {};
	for (const FPlayed& Note : Notes) Weight[((Note.Pitch % 12) + 12) % 12] += std::min(Note.Length, 2.);
	int Best = 0;
	double Most = -1;
	for (int Fifths : {0, 1, -1, 2, -2, 3, -3, 4, -4, 5, -5, 6})
	{
		double Sum = 0;
		for (int k = -1; k < 6; ++k) Sum += Weight[(((Fifths + k) * 7) % 12 + 12) % 12];
		if (Sum > Most * 1.0001 + 1e-9) { Most = Sum; Best = Fifths; }
	}
	return Best;
}

std::vector<FSheetNote> Transcribe(const std::vector<FPlayed>& Played, const std::vector<FBar>& Bars)
{
	std::vector<FSheetNote> Out;
	if (Played.empty() || Bars.empty()) return Out;
	const double End = Bars.back().Beat + Bars.back().Length;
	const auto BarOf = [&](double Beat)
	{
		auto It = std::upper_bound(Bars.begin(), Bars.end(), Beat + 1e-4, [](double B, const FBar& X) { return B < X.Beat; });
		return size_t(std::max<ptrdiff_t>(0, It - Bars.begin() - 1));
	};

	// Find the simplest subdivision that explains the attacks in each beat.
	std::map<int, std::vector<double>> Attacks;
	for (const FPlayed& Note : Played) Attacks[int(std::floor(Note.Beat + .06))].push_back(Note.Beat);
	std::map<int, int> Grid;
	for (const auto& Beat : Attacks)
	{
		static const std::pair<int, double> Choices[] = {{4, 0.}, {3, .02}, {8, .03}, {6, .035}};
		double Best = 1e9;
		for (const auto& Choice : Choices)
		{
			double Error = 0;
			for (double At : Beat.second) Error += std::abs(At - std::round(At * Choice.first) / Choice.first);
			Error = Error / Beat.second.size() + Choice.second;
			if (Error < Best - 1e-9) { Best = Error; Grid[Beat.first] = Choice.first; }
		}
	}
	const auto Snap = [&](double Beat)
	{
		const auto It = Grid.find(int(std::floor(Beat + .06)));
		const int G = It == Grid.end() ? 4 : It->second;
		return std::make_pair(std::round(Beat * G) / G, 1. / G);
	};

	struct FGroup { double Beat, End; int Voice; std::vector<const FPlayed*> Notes; };
	for (int Staff = 0; Staff < 2; ++Staff)
	{
		std::map<long long, std::vector<FGroup>> Moments;
		for (const FPlayed& Note : Played)
		{
			if (Note.Staff != Staff) continue;
			const auto On = Snap(Note.Beat);
			if (On.first > End - .05) continue;
			const auto Off = Snap(Note.Beat + Note.Length);
			const double Stop = std::max(On.first + On.second, Off.first);
			auto& Here = Moments[std::llround(On.first * 960)];
			// One chord unless a note is held clearly longer than the rest.
			FGroup* Same = nullptr;
			for (FGroup& Group : Here) if (std::abs(Group.End - Stop) < 1) { Same = &Group; break; }
			if (!Same && Here.size() > 1) Same = &Here.back();
			if (!Same) { Here.push_back({On.first, Stop, 0, {}}); Same = &Here.back(); }
			Same->Notes.push_back(&Note);
			Same->End = std::max(Same->End, Stop);
		}

		// Two voices at most. A third line shortens what it interrupts.
		std::vector<FGroup> Lines[2];
		for (auto& Moment : Moments)
			for (FGroup& Group : Moment.second)
			{
				int Voice = -1;
				for (int v = 0; v < 2 && Voice < 0; ++v)
					if (Lines[v].empty() || (Lines[v].back().End < Group.Beat + .5 && Lines[v].back().Beat < Group.Beat - 1e-4)) Voice = v;
				if (Voice < 0) Voice = Lines[0].back().Beat < Group.Beat - 1e-4 && Lines[0].back().End <= Lines[1].back().End ? 0 : 1;
				if (!Lines[Voice].empty() && Lines[Voice].back().Beat > Group.Beat - 1e-4)
				{
					auto& Into = Lines[Voice].back().Notes;
					Into.insert(Into.end(), Group.Notes.begin(), Group.Notes.end());
					continue;
				}
				if (!Lines[Voice].empty()) Lines[Voice].back().End = std::min(Lines[Voice].back().End, Group.Beat);
				Lines[Voice].push_back(Group);
			}

		// Bars where a second voice has something of its own.
		for (int v = 0; v < 2; ++v)
		{
			auto& Line = Lines[v];
			// Close the small gaps that come from lifting a finger.
			for (size_t i = 0; i < Line.size(); ++i)
			{
				const double Next = i + 1 < Line.size() ? Line[i + 1].Beat : Bars[BarOf(Line[i].Beat)].Beat + Bars[BarOf(Line[i].Beat)].Length;
				const double Gap = Next - Line[i].End;
				if (Gap > 0 && (Gap < .26 || Gap < (Next - Line[i].Beat) * .4) && Next - Line[i].Beat <= 4.01) Line[i].End = Next;
				Line[i].End = std::min(Line[i].End, End);
			}

			const auto Write = [&](double From, double To, const FGroup* Group)
			{
				bool bContinued = false;
				while (From < To - 1e-3)
				{
					const FBar& Bar = Bars[BarOf(From)];
					double Stop = std::min(To, Bar.Beat + Bar.Length);
					if (Stop < From + 1e-3) break;
					FSheetNote Value;
					const double In = From - Bar.Beat, Beat = std::floor(In + 1e-3), Part = In - Beat;
					const bool bThirds = std::abs(Part * 4 - std::round(Part * 4)) > .02 && std::abs(Part * 8 - std::round(Part * 8)) > .02;
					// Rests and triplets do not run over a beat.
					if (Part > 1e-3 && (bThirds || !Group)) Stop = std::min(Stop, Bar.Beat + Beat + 1);
					if (!ValueOf(Stop - From, Value) || (Value.Actual > 1 && Stop - From > 1))
					{
						const double Edge = Bar.Beat + Beat + 1;
						if (Part > 1e-3 && Edge < Stop - 1e-3) Stop = Edge;
						else
						{
							double Longest = 0;
							for (int Type = 0; Type < 6; ++Type) if (Nominal(Type, 0) <= Stop - From + 1e-3) { Longest = Nominal(Type, 0); break; }
							if (Longest > 0) Stop = From + Longest;
						}
						ValueOf(Stop - From, Value);
					}
					Value.Beat = From; Value.Length = Stop - From;
					Value.Staff = Staff; Value.Voice = v + 1;
					if (!Group)
					{
						Value.bRest = true;
						Value.bWholeBar = Value.Length > Bar.Length - 1e-3;
						Out.push_back(Value);
					}
					else for (const FPlayed* Note : Group->Notes)
					{
						FSheetNote Item = Value;
						Item.Pitch = Note->Pitch; Item.Hand = Note->Hand;
						Item.Stroke = Note->Stroke;
						Item.At = Note->Beat; Item.AtEnd = Note->Beat + Note->Length;
						Item.bContinued = bContinued;
						Item.bTie = Stop < To - 1e-3;
						Spell(Item, Bar.Fifths);
						Out.push_back(Item);
					}
					bContinued = true;
					From = Stop;
				}
			};
			double At = 0;
			for (const FGroup& Group : Line)
			{
				if (v == 0) Write(At, Group.Beat, nullptr);
				Write(Group.Beat, Group.End, &Group);
				At = std::max(At, Group.End);
			}
			if (v == 0 && !Line.empty()) Write(At, End, nullptr);
		}
	}
	std::stable_sort(Out.begin(), Out.end(), [](const FSheetNote& A, const FSheetNote& B) { return A.Beat < B.Beat - 1e-4; });
	return Out;
}
}
