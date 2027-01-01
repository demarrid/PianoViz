#include "Performance/ScoreMap.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <map>

namespace ScoreMap
{
using namespace Performer;

static std::vector<std::string> Cells(const std::string& Line)
{
	std::vector<std::string> Out(1);
	for (char C : Line) if (C == '\t') Out.emplace_back(); else if (C != '\r') Out.back() += C;
	return Out;
}

bool FMap::Read(const std::string& Text)
{
	*this = {};
	size_t At = 0;
	bool bHead = false;
	const auto Int = [](const std::string& S) { return std::atoi(S.c_str()); };
	const auto Num = [](const std::string& S) { return std::atof(S.c_str()); };
	while (At < Text.size())
	{
		size_t Stop = Text.find('\n', At);
		if (Stop == std::string::npos) Stop = Text.size();
		const auto C = Cells(Text.substr(At, Stop - At));
		At = Stop + 1;
		if (!bHead)
		{
			if (C.size() < 6 || C[0] != "pianoviz-map" || Int(C[1]) != Version) return false;
			Release = C[2]; Bars = Int(C[3]); Title = C[4]; Kind = C[5];
			bHead = true;
		}
		else if (C[0] == "piece" && C.size() >= 19)
		{
			FPiece P;
			P.Id = C[1]; P.Number = Int(C[2]); P.Kind = C[3]; P.Bar = Int(C[4]); P.End = Int(C[5]);
			P.Page = Int(C[6]); P.Share = Num(C[7]); P.LastPage = Int(C[8]); P.Confidence = Num(C[9]);
			P.BPM = Num(C[10]); P.TempoFrom = C[11]; P.Beats = Int(C[12]); P.Unit = Int(C[13]); P.Fifths = Int(C[14]);
			P.Title = C[15]; P.TempoText = C[16]; P.Evidence = C[17]; P.bManual = Int(C[18]) != 0;
			if (P.End > P.Bar) Pieces.push_back(std::move(P));
		}
		else if (C[0] == "part" && C.size() >= 5 && !Pieces.empty()) Pieces.back().Sections.push_back({C[1], C[4], Int(C[2]), Int(C[3])});
		else if (C[0] == "system" && C.size() >= 6) Systems.push_back({Int(C[1]), Int(C[2]), Int(C[3]), Num(C[4]), Num(C[5])});
		else if (C[0] == "m" && C.size() >= 10)
			Marks.push_back({C[1], Int(C[2]), Int(C[7]), Int(C[4]), Num(C[3]), Num(C[8]), Num(C[6]), Num(C[9]), Int(C[5]) != 0});
	}
	std::stable_sort(Systems.begin(), Systems.end(), [](const FSystem& A, const FSystem& B) { return A.Bar < B.Bar; });
	return bHead;
}

const FSystem* FMap::SystemAt(int Bar) const
{
	auto It = std::upper_bound(Systems.begin(), Systems.end(), Bar, [](int B, const FSystem& S) { return B < S.Bar; });
	return It == Systems.begin() ? nullptr : &*(It - 1);
}

std::string FMap::Place(int Bar) const
{
	const auto* S = SystemAt(Bar);
	return S ? std::to_string(S->Page) + " " + std::to_string(S->Index) + " " + std::to_string(Bar - S->Bar) : "";
}

int FMap::Find(const std::string& Text) const
{
	int Page = 0, Index = 0, Offset = 0;
	if (std::sscanf(Text.c_str(), "%d %d %d", &Page, &Index, &Offset) != 3) return -1;
	for (size_t i = 0; i < Systems.size(); ++i)
		if (Systems[i].Page == Page && Systems[i].Index == Index)
			return std::min(Systems[i].Bar + Offset, (i + 1 < Systems.size() ? Systems[i+1].Bar : Bars) - 1);
	return -1;
}

void FMap::Settle()
{
	for (auto& P : Pieces)
	{
		if (const auto* S = SystemAt(P.Bar)) { if (P.Page != S->Page || P.Share < S->Top - .35 || P.Share > S->Bottom) { P.Page = S->Page; P.Share = std::max(0., S->Top - .02); } }
		if (const auto* S = SystemAt(P.End - 1)) P.LastPage = S->Page;
	}
}

bool FEdits::Read(const std::string& Text)
{
	*this = {};
	size_t At = 0;
	bool bHead = false;
	while (At < Text.size())
	{
		size_t Stop = Text.find('\n', At);
		if (Stop == std::string::npos) Stop = Text.size();
		const auto C = Cells(Text.substr(At, Stop - At));
		At = Stop + 1;
		if (!bHead) { if (C.size() < 3 || C[0] != "pianoviz-edits" || C[1] != "1") return false; Bars = std::atoi(C[2].c_str()); bHead = true; }
		else if (C.size() >= 7) List.push_back({C[0], C[2], C[4], C[6], std::atoi(C[1].c_str()), std::atoi(C[3].c_str()), std::atof(C[5].c_str())});
	}
	return bHead;
}

std::string FEdits::Write() const
{
	std::string Out = "pianoviz-edits\t1\t" + std::to_string(Bars) + "\n";
	const auto Plain = [](std::string S) { for (char& C : S) if (C == '\t' || C == '\n' || C == '\r') C = ' '; return S; };
	for (const auto& E : List)
		Out += E.Kind + "\t" + std::to_string(E.Bar) + "\t" + E.Place + "\t" + std::to_string(E.ToBar) + "\t" + E.To + "\t" + std::to_string(E.BPM) + "\t" + Plain(E.Title) + "\n";
	return Out;
}

static bool Carry(FMap& Map, const FEdit& E, int Bar, int To)
{
	const int i = Map.PieceAt(Bar);
	if (i < 0) return false;
	const bool bStart = Map.Pieces[i].Bar == Bar;
	if (E.Kind == "split") return Map.Split(Bar, E.Title, E.BPM);
	if (E.Kind == "merge") return bStart && Map.Merge(i);
	if (E.Kind == "move") return bStart && Map.Move(i, To);
	if (E.Kind == "name") return Map.Rename(i, E.Title);
	if (E.Kind == "tempo") return Map.SetTempo(i, E.BPM);
	return false;
}

bool FEdits::Do(FMap& Map, FEdit E)
{
	if (!Carry(Map, E, E.Bar, E.ToBar)) return false;
	Map.Settle();
	Bars = Map.Bars;
	E.Place = Map.Place(E.Bar); E.To = E.Kind == "move" ? Map.Place(E.ToBar) : "";
	List.push_back(std::move(E));
	return true;
}

int FEdits::Apply(FMap& Map) const
{
	int Lost = 0;
	for (const auto& E : List)
	{
		int Bar = E.Bar, To = E.ToBar;
		if (Map.Bars != Bars)
		{
			if (const int B = Map.Find(E.Place); B >= 0) Bar = B;
			if (const int B = Map.Find(E.To); B >= 0) To = B;
			// The start of a piece may have been found one bar away in the new reading.
			if (E.Kind != "split") for (const auto& P : Map.Pieces) if (std::abs(P.Bar - Bar) == 1 && Map.PieceAt(Bar) >= 0 && Map.Pieces[Map.PieceAt(Bar)].Bar != Bar) { Bar = P.Bar; break; }
		}
		Lost += !Carry(Map, E, Bar, To);
	}
	Map.Settle();
	return Lost;
}

int FMap::PieceAt(int Bar) const
{
	for (size_t i = 0; i < Pieces.size(); ++i) if (Bar >= Pieces[i].Bar && Bar < Pieces[i].End) return int(i);
	return -1;
}

static void KeepInside(FPiece& P)
{
	std::vector<FSpan> Kept;
	for (auto S : P.Sections)
	{
		S.Bar = std::max(S.Bar, P.Bar); S.End = std::min(S.End, P.End);
		if (S.End > S.Bar) Kept.push_back(S);
	}
	P.Sections = Kept.size() > 1 ? Kept : std::vector<FSpan>{};
}

bool FMap::Split(int Bar, const std::string& Name, double BPM)
{
	const int i = PieceAt(Bar);
	if (i < 0 || Pieces[i].Bar == Bar) return false;
	FPiece Next = Pieces[i];
	Pieces[i].End = Bar;
	Next.Bar = Bar;
	Next.Title = Name.empty() ? "New piece" : Name;
	Next.Id += "." + std::to_string(Bar);
	Next.Evidence = "you"; Next.Confidence = 1; Next.bManual = true;
	Next.TempoText.clear();
	if (BPM > 0) { Next.BPM = BPM; Next.TempoFrom = "you"; }
	KeepInside(Pieces[i]); KeepInside(Next);
	Pieces.insert(Pieces.begin() + i + 1, Next);
	return true;
}

bool FMap::Merge(int i)
{
	if (i < 1 || i >= int(Pieces.size())) return false;
	auto& Into = Pieces[i-1];
	Into.End = Pieces[i].End;
	Into.LastPage = Pieces[i].LastPage;
	Into.Sections.insert(Into.Sections.end(), Pieces[i].Sections.begin(), Pieces[i].Sections.end());
	Into.bManual = true;
	Pieces.erase(Pieces.begin() + i);
	return true;
}

bool FMap::Move(int i, int Bar)
{
	if (i < 1 || i >= int(Pieces.size()) || Bar <= Pieces[i-1].Bar || Bar >= Pieces[i].End) return false;
	Pieces[i-1].End = Pieces[i].Bar = Bar;
	Pieces[i].bManual = true;
	KeepInside(Pieces[i-1]); KeepInside(Pieces[i]);
	return true;
}

bool FMap::Rename(int i, const std::string& Name)
{
	if (i < 0 || i >= int(Pieces.size()) || Name.empty()) return false;
	Pieces[i].Title = Name; Pieces[i].bManual = true;
	return true;
}

bool FMap::SetTempo(int i, double BPM)
{
	if (i < 0 || i >= int(Pieces.size()) || BPM < 10 || BPM > 500) return false;
	Pieces[i].BPM = BPM; Pieces[i].TempoFrom = "you"; Pieces[i].bManual = true;
	return true;
}

// A misread "a tempo" or a missing one must not leave a passage crawling, so every change of tempo is bounded.
static void Tempi(FScore& Score, const FMap& Map, const auto& At, const auto& Has)
{
	Score.Tempos.clear();
	Score.Ramps.clear();
	for (const auto& P : Map.Pieces)
	{
		if (!Has(P.End - 1) && !Has(P.Bar)) continue;
		int Begin = P.Bar;
		while (Begin < P.End && !Has(Begin)) ++Begin;
		const double Base = P.BPM > 0 ? P.BPM : 100;
		double Now = Base, Section = Base;
		// Starting inside a piece still takes the tempo it has reached there.
		std::vector<FTempo> Mine;
		const auto Set = [&](int Bar, double Beat, double BPM)
		{
			Now = std::clamp(BPM, Base * .33, Base * 3.);
			if (Has(Bar)) Mine.push_back({At(Bar, Beat), float(Now)});
			else if (Bar < Begin) { Mine.clear(); }
		};
		double Before = Base;
		for (const auto& M : Map.Marks)
		{
			if (M.Bar < P.Bar || M.Bar >= P.End) continue;
			const bool bOpening = M.Bar <= P.Bar + 1 && M.Kind == "tempo";
			if (bOpening) continue;
			const double Was = Now;
			if (M.Kind == "tempo" && M.Value > 0) { Set(M.Bar, M.Beat, M.Value); Section = Now; }
			else if (M.Kind == "shift" && M.Value > 0) { Set(M.Bar, M.Beat, Now * M.Value); Section = Now; }
			else if (M.Kind == "back") { Set(M.Bar, M.Beat, M.Value > 0 ? Base : Section); if (M.Value > 0) Section = Now; }
			else if (M.Kind == "ramp" && M.Value > 0 && Has(M.Bar))
			{
				const double S = At(M.Bar, M.Beat), E = Has(M.LastBar) ? At(M.LastBar, M.LastBeat) : S + 4;
				if (E > S + .2) Score.Ramps.push_back({S, std::min(E, S + 32), float(std::clamp(M.Value, .5, 1.6))});
			}
			if (M.Bar < Begin && Was != Now) Before = Now;
		}
		Score.Tempos.push_back({At(Begin, 0), float(Before)});
		Score.Tempos.insert(Score.Tempos.end(), Mine.begin(), Mine.end());
	}
	std::stable_sort(Score.Tempos.begin(), Score.Tempos.end(), [](const FTempo& A, const FTempo& B) { return A.Beat < B.Beat; });
}

FEnriched Enrich(const FScore& Source, const FMap& Map, int First)
{
	FEnriched Out;
	Out.Score = Source;
	auto& Score = Out.Score;
	const int Count = int(Score.Bars.size());
	if (Map.Bars == 0 || Count == 0) return Out;
	const auto Has = [&](int Bar) { return Bar >= First && Bar < First + Count; };
	const auto At = [&](int Bar, double Beat)
	{
		const auto& B = Score.Bars[std::clamp(Bar - First, 0, Count - 1)];
		return B.Beat + std::clamp(Beat, 0., B.Length);
	};
	if (!Map.Pieces.empty()) Tempi(Score, Map, At, Has);

	std::vector<int> Order(Score.Notes.size());
	for (size_t i = 0; i < Order.size(); ++i) Order[i] = int(i);
	std::stable_sort(Order.begin(), Order.end(), [&](int A, int B) { return Score.Notes[A].Beat < Score.Notes[B].Beat; });
	const auto From = [&](double Beat) { return std::lower_bound(Order.begin(), Order.end(), Beat, [&](int A, double B) { return Score.Notes[A].Beat < B; }); };
	// The attack nearest to where the sign stands, in its own staff.
	const auto Chord = [&](double Beat, int Staff, double Reach)
	{
		std::vector<int> Found;
		double Best = Reach;
		for (auto It = From(Beat - Reach); It != Order.end() && Score.Notes[*It].Beat <= Beat + Reach; ++It)
		{
			const FNote& N = Score.Notes[*It];
			if ((N.Marks & Grace) || (Staff >= 0 && N.Staff != Staff)) continue;
			const double D = std::abs(N.Beat - Beat);
			if (D < Best - 1e-4) { Best = D; Found.clear(); }
			if (D < Best + 1e-4) Found.push_back(*It);
		}
		return Found;
	};
	const bool bDynamics = Score.Dynamics.empty() && Score.Hairpins.empty(), bPedals = Score.Pedals.empty();
	static const std::map<std::string, uint32_t> Signs = {{"stacc", Staccato}, {"wedge", Staccatissimo}, {"ten", Tenuto}, {"acc", Accent}, {"marc", Marcato},
		{"ferm", Fermata}, {"arp", Arpeggio}, {"trill", Trill}, {"mordent", Mordent}, {"sf", Sforzando}};
	struct FSlurIn { double Start, End; int Staff; bool bUp; };
	std::vector<FSlurIn> Slurs;
	double Soft = -1;
	for (const auto& M : Map.Marks)
	{
		if (!Has(M.Bar)) continue;
		const double Beat = At(M.Bar, M.Beat);
		const auto Sign = Signs.find(M.Kind);
		if (Sign != Signs.end())
		{
			const auto Hit = Chord(Beat, M.Staff, M.Kind == "sf" ? .5 : .26);
			if (M.Kind == "ferm" && Hit.empty()) for (int i : Chord(Beat, -1, 1.)) Score.Notes[i].Marks |= Fermata;
			// Above the staff a sign belongs to the upper voice, below it to the lower.
			int Low = 999, High = -1;
			for (int i : Hit) { Low = std::min(Low, Score.Notes[i].Voice); High = std::max(High, Score.Notes[i].Voice); }
			for (int i : Hit)
				if (M.Kind == "arp" || M.Kind == "sf" || Low == High || Score.Notes[i].Voice == (M.bAbove ? Low : High)) Score.Notes[i].Marks |= Sign->second;
		}
		else if (M.Kind == "dyn" && bDynamics) Score.Dynamics.push_back({Beat, 0, std::max(0, M.Staff), float(M.Value), false});
		else if ((M.Kind == "pin" || M.Kind == "grow") && bDynamics)
		{
			const double End = M.Kind == "pin" ? (Has(M.LastBar) ? At(M.LastBar, M.LastBeat) : Beat + 2) : Beat + M.LastBeat;
			if (End > Beat + .2) Score.Hairpins.push_back({Beat, End, 0, M.Value > 0});
		}
		else if (M.Kind == "ped" && bPedals) Score.Pedals.push_back({Beat, 0, true});
		else if (M.Kind == "slur" && Has(M.LastBar))
		{
			const double End = At(M.LastBar, M.LastBeat);
			if (End > Beat + .05) Slurs.push_back({Beat - .1, End + .1, M.Staff, M.bAbove});
		}
		else if (M.Kind == "soft") { if (M.Value > 0) { if (Soft < 0) Soft = Beat; } else if (Soft >= 0) { Out.SoftPedal.push_back({Soft, Beat}); Soft = -1; } }
		else if (M.Kind == "feel") Out.Feel.push_back({Beat, float(M.Value)});
	}
	if (Soft >= 0) Out.SoftPedal.push_back({Soft, std::min(Soft + 32, Score.Bars.back().Beat + Score.Bars.back().Length)});
	// Longer slurs first, so that the innermost one stays with the note.
	std::stable_sort(Slurs.begin(), Slurs.end(), [](const FSlurIn& A, const FSlurIn& B) { return A.End - A.Start > B.End - B.Start; });
	int Id = 0;
	for (const auto& N : Score.Notes) Id = std::max(Id, N.Slur + 1);
	const bool bSlurs = Id == 0;
	for (const auto& S : Slurs)
	{
		Out.Arcs.push_back({S.Start + .1, S.End - .1, S.Staff});
		if (!bSlurs) continue;
		int Used = 0;
		for (auto It = From(S.Start); It != Order.end() && Score.Notes[*It].Beat <= S.End; ++It)
			if (Score.Notes[*It].Staff == S.Staff && !(Score.Notes[*It].Marks & Grace)) { Score.Notes[*It].Slur = Id; ++Used; }
		Id += Used > 0;
	}
	std::stable_sort(Out.Arcs.begin(), Out.Arcs.end(), [](const FArc& A, const FArc& B) { return A.Start < B.Start; });
	return Out;
}
}
