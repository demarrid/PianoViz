// What chords, keys and cadences suggest to a player: where to lean, where to let go, which notes carry it and when the foot
// changes. Worked out once for a score. The settings decide how much of it is played, and at 0 nothing of it is.
//
// Nothing here looks up a strength for a chord. Every suggestion is a change against its surroundings, scaled by how sure the
// analysis is, and the whole stays within about eight steps of MIDI velocity. Where the harmony is unclear it says nothing.
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <unordered_map>

#include "Performance/InterpretationParts.h"

namespace Interpretation
{
static float Within(double X, double Most) { return float(std::clamp(X, -Most, Most)); }

std::shared_ptr<const FHarmonicPlan> PlanHarmony(const FAnalysis& A)
{
	using Harmony::FClose;
	using Harmony::ERole;
	auto Out = std::make_shared<FHarmonicPlan>();
	auto& P = *Out;
	const auto& E = A.Events;
	const auto& N = A.Notes;
	const int Count = int(E.size());
	P.Chord.assign(Count, -1); P.Sure.assign(Count, 0); P.Pull.assign(Count, 0); P.Gesture.assign(Count, 0); P.Delay.assign(Count, 0); P.Foot.assign(Count, .5f);
	P.Lean.assign(N.size(), 0); P.Role.assign(N.size(), uint8_t(ERole::Chord));
	// A MIDI file without bars, or one that was really played, keeps its own phrasing.
	if (A.Text.Score.Bars.empty() || (A.bPlayed && A.Grid < .75f)) return Out;
	std::vector<Performer::FNote> Notes;
	Notes.reserve(N.size());
	for (const auto& Note : N) { Performer::FNote X; X.Beat = Note.Beat; X.Length = Note.Length; X.Pitch = Note.Pitch; X.Staff = Note.Hand; Notes.push_back(X); }
	P.Theory = Harmony::Analyse(Notes, A.Text.Score.Bars);
	const auto& T = P.Theory;
	if (T.Chords.empty()) return Out;

	// --- Tension --------------------------------------------------------------------------------------------------------
	std::vector<double> Raw(Count, 0);
	for (int e = 0; e < Count; ++e)
	{
		const int c = Harmony::ChordAt(T, E[e].Beat);
		if (c < 0 || T.Chords[c].Root < 0) continue;
		P.Chord[e] = c;
		P.Sure[e] = T.Chords[c].Sure * T.KeySure[T.Chords[c].Bar];
	}
	for (int From = 0; From < Count;)
	{
		// Against the usual tension of the phrase, so that a piece full of dominants is not simply loud.
		int To = From;
		double Sum = 0, Weight = 1e-6;
		for (; To < Count && E[To].Phrase == E[From].Phrase; ++To) if (P.Chord[To] >= 0) { const double W = E[To].Gap * P.Sure[To]; Sum += W * T.Chords[P.Chord[To]].Tension; Weight += W; }
		for (int e = From; e < To; ++e) if (P.Chord[e] >= 0) Raw[e] = P.Sure[e] * (T.Chords[P.Chord[e]].Tension - Sum / Weight);
		// A hand leans in and out of a chord, it does not switch. It hears the next one just before it comes.
		for (int e = From; e < To; ++e)
		{
			double Mean = 0, All = 1e-9;
			const auto Add = [&](int k) { const double D = E[k].Beat - E[e].Beat, W = (D > 0 ? 1 - 2 * D : 1 + D) * std::max(.05, E[k].Gap); if (W > 0) { Mean += W * Raw[k]; All += W; } return W > 0; };
			Add(e);
			for (int k = e - 1; k >= From && Add(k); --k) {}
			for (int k = e + 1; k < To && Add(k); ++k) {}
			P.Pull[e] = Within(.36 * Mean / All, .3);
		}
		From = To;
	}

	// --- Cadences -------------------------------------------------------------------------------------------------------
	const auto FirstAt = [&](double Beat) { return int(std::lower_bound(E.begin(), E.end(), Beat - 1e-3, [](const FEventInfo& X, double B) { return X.Beat < B; }) - E.begin()); };
	P.Close.assign(Count, -1);
	for (int x = 0; x < int(T.Closes.size()); ++x)
	{
		const FClose& X = T.Closes[x];
		const auto& Goal = T.Chords[X.Chord];
		const double Bar = std::max(1., A.Text.Score.Bars[Goal.Bar].Length), Arrive = X.Beat, Lean = T.Chords[X.Dominant].Beat;
		const double Begin = std::max(T.Chords[X.Prepare].Beat, std::min(Lean, Arrive) - 2 * Bar), End = Arrive + std::min(Goal.Length, Bar);
		const int a = FirstAt(Arrive);
		if (a >= Count || std::abs(E[a].Beat - Arrive) > .3) continue;
		P.Close[a] = x;
		const double G = X.Sure * (.4 + .6 * X.Weight);
		// The page decides first. A goal that is written loud or grown into stays one, a diminuendo is not worked against.
		const int Way = A.Levels->Way(Arrive - .1);
		uint32_t Marks = 0;
		for (int i = E[a].First; i < E[a].First + E[a].Count; ++i) Marks |= N[i].Marks;
		const bool bGoal = Way > 0 || E[a].Written > 5.3f || (Marks & (Performer::Accent | Performer::Marcato | Performer::Sforzando));
		const double Up = (X.Kind == FClose::Half ? .12 : X.Kind == FClose::Plagal ? .04 : .24) * G * (Way < 0 ? .3 : 1);
		double At = -.16, Settle = -.16;
		switch (X.Kind)
		{
		case FClose::Half: At = .1; Settle = .04; break;                      // it ends on a question
		case FClose::Deceptive: At = .2; Settle = .02; break;                 // not what was expected
		case FClose::Evaded: At = .12; Settle = .12; break;                   // it goes on
		case FClose::Plagal: At = -.1; Settle = -.14; break;
		default: break;
		}
		if (bGoal && At < 0) { At = .1; Settle = 0; }
		for (int e = FirstAt(Begin); e < Count && E[e].Beat < End - 1e-3; ++e)
		{
			const double B = E[e].Beat;
			double V;
			if (B < Arrive - 1e-3)
			{
				if (X.Kind == FClose::Half || B < Lean - 1e-3) V = Up * (B - Begin) / std::max(.25, std::min(Lean, Arrive) - Begin);
				else V = Up * (1 - .4 * (B - Lean) / std::max(.25, Arrive - Lean));
			}
			else V = G * (e == a ? At : Settle);
			if (std::abs(V) > std::abs(P.Gesture[e])) P.Gesture[e] = float(V);
		}
		// Broader into the arrival. The time is borrowed from the rest of the phrase, not added.
		const double Most = X.Kind == FClose::Perfect || X.Kind == FClose::Deceptive ? .06 : X.Kind == FClose::Evaded ? -.02 : .04;
		P.Broad.push_back({std::max(std::min(Lean, Arrive - 1), Arrive - 1.5 * Bar), Arrive, float(Most * G)});
		if (X.Kind == FClose::Deceptive) P.Delay[a] = float(.035 * G);
	}

	// --- Voices --------------------------------------------------------------------------------------------------------
	const auto Key = [](double Beat, int Pitch) { return std::llround(Beat * 480) * 128 + Pitch; };
	std::unordered_map<long long, ERole> Roles;
	for (const auto& H : T.Heard) Roles[Key(H.Beat, H.Pitch)] = H.Role;
	for (int i = 0; i < int(N.size()); ++i) if (const auto It = Roles.find(Key(N[i].Beat, N[i].Pitch)); It != Roles.end()) P.Role[i] = uint8_t(It->second);
	for (int i = 0; i < int(N.size()); ++i)
	{
		const int e = N[i].Event, c = P.Chord[e];
		if (c < 0) continue;
		const auto& C = T.Chords[c];
		const double Q = P.Sure[e];
		const auto Role = ERole(P.Role[i]);
		// Dissonance leans, and its resolution is lighter.
		if (Role == ERole::Suspension || Role == ERole::Appoggiatura || Role == ERole::Retardation)
		{
			P.Lean[i] += float(.2 * Q);
			if (const int k = N[i].Next; k >= 0 && std::abs(N[k].Pitch - N[i].Pitch) <= 2) P.Lean[k] -= float(.14 * Q);
		}
		else if ((Role == ERole::Passing || Role == ERole::Neighbor) && !N[i].bMelody) P.Lean[i] -= float(.07 * Q);
		// The bass that carries a new chord, not every low note.
		if (N[i].bBass && std::abs(N[i].Beat - C.Beat) < .02 && (c == 0 || T.Chords[c-1].Root != C.Root)) P.Lean[i] += float(.09 * Q);
	}
	for (const FClose& X : T.Closes)
	{
		if (X.Kind == FClose::Half || X.Kind == FClose::Plagal) continue;
		const double Lean = T.Chords[X.Dominant].Beat;
		const int Tonic = T.Chords[X.Chord].Key.Tonic;
		for (int e = FirstAt(Lean); e < Count && E[e].Beat < X.Beat - 1e-3; ++e)
			for (int i = E[e].First; i < E[e].First + E[e].Count; ++i)
			{
				// The leading note and the seventh of the dominant are what makes it pull.
				const int D = ((N[i].Pitch - Tonic) % 12 + 12) % 12;
				if ((D == 11 || D == 5) && N[i].Together > 1 && !N[i].bBass) P.Lean[i] += float(.1 * X.Sure);
				if (N[i].bBass && D == 7) P.Lean[i] += float(.06 * X.Sure);
			}
	}
	for (auto& L : P.Lean) L = Within(L, .32);

	// --- Foot ---------------------------------------------------------------------------------------------------------
	for (int e = 0; e < Count; ++e)
	{
		const int c = P.Chord[e], b = e ? P.Chord[e-1] : -1;
		if (c < 0) continue;
		double V = .05;
		if (c != b) V = b < 0 || T.Chords[b].Root != T.Chords[c].Root || T.Chords[b].Quality != T.Chords[c].Quality ? 1. : .45;      // only the bass has moved
		else for (int i = E[e].First; i < E[e].First + E[e].Count; ++i)
		{
			// A low note between two chords blurs more than a high one, and a suspension that resolves wants clean air.
			if (N[i].Pitch < 50 && (ERole(P.Role[i]) == ERole::Passing || ERole(P.Role[i]) == ERole::Neighbor || ERole(P.Role[i]) == ERole::Unexplained)) V = std::max(V, .5);
			if (const int k = N[i].Before; k >= 0 && ERole(P.Role[k]) == ERole::Suspension && ERole(P.Role[i]) == ERole::Chord) V = std::max(V, .55);
		}
		P.Foot[e] = float(V);
	}
	return Out;
}

std::string Explain(const FAnalysis& A, const FPerformance& Performance)
{
	std::string Out = "bar,visit,beat,key,key_sure,chord,sure,tension,cadence,cadence_sure,phrase,hand,voice,pitch,role,marks,velocity,time,length,by_tension,by_cadence,by_voicing,slower,pedal_change,pedal\n";
	if (!A.Harmony) return Out;
	const auto& Plan = *A.Harmony;
	const auto& T = Plan.Theory;
	const auto& Bars = A.Text.Score.Bars;
	std::unordered_map<int, const Performer::FEvent*> On, Off;
	std::vector<std::pair<double, int>> Pedal;
	for (const auto& E : Performance.Events)
	{
		if (E.Note >= 0 && E.IsOn()) On.try_emplace(E.Note, &E);
		if (E.Note >= 0 && E.IsOff()) Off.try_emplace(E.Note, &E);
		if ((E.Status & 0xf0) == 0xb0 && E.Data1 == 64) Pedal.push_back({E.Time, E.Data2});
	}
	std::unordered_map<int, const FReason*> Why;
	for (const auto& R : Performance.Reasons) Why[R.Note] = &R;
	char Row[512];
	for (size_t i = 0; i < A.Notes.size(); ++i)
	{
		const auto& N = A.Notes[i];
		const auto& E = A.Events[N.Event];
		const int b = A.BarAt(E.Beat), c = Plan.Chord[N.Event], x = Plan.Close.empty() ? -1 : Plan.Close[N.Event];
		const bool bBar = b >= 0 && b < int(Bars.size());
		const auto It = On.find(N.Id), End = Off.find(N.Id);
		const double Time = It == On.end() ? -1 : It->second->Time;
		int Down = 0;
		const auto Foot = std::upper_bound(Pedal.begin(), Pedal.end(), std::make_pair(Time + .06, 999));
		if (Foot != Pedal.begin()) Down = std::prev(Foot)->second;
		const FReason Nothing, *R = Why.count(N.Id) ? Why[N.Id] : &Nothing;
		std::snprintf(Row, sizeof Row, "%d,%d,%.4f,%s,%.2f,%s,%.2f,%.2f,%s,%.2f,%d,%d,%d,%d,%s,%u,%d,%.4f,%.4f,%.2f,%.2f,%.2f,%.4f,%.2f,%d\n",
			(bBar && Bars[b].Written >= 0 ? Bars[b].Written : b) + A.FirstBar + 1, bBar ? Bars[b].Pass : 1, E.Beat - (bBar ? Bars[b].Beat : 0),
			c >= 0 ? Harmony::KeyName(T.Chords[c].Key).c_str() : "", c >= 0 ? double(T.KeySure[T.Chords[c].Bar]) : 0, c >= 0 ? T.Chords[c].Numeral().c_str() : "", double(Plan.Sure[N.Event]), c >= 0 ? double(T.Chords[c].Tension) : 0,
			x >= 0 ? Harmony::CloseNames[T.Closes[x].Kind] : "", x >= 0 ? double(T.Closes[x].Sure) : 0, E.Phrase, N.Hand, N.Voice, N.Pitch, Harmony::RoleNames[Plan.Role[i]], N.Marks,
			It == On.end() ? 0 : int(It->second->Data2), Time, It == On.end() || End == Off.end() ? 0 : End->second->Time - Time,
			double(R->Tension), double(R->Cadence), double(R->Voice), double(R->Slow), double(Plan.Foot[N.Event]), Down);
		Out += Row;
	}
	return Out;
}
}
