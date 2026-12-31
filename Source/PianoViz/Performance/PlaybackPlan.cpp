#include "Performance/PlaybackPlan.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <deque>
#include <map>

namespace PianoExpression
{
using FFeatures = std::array<double, 4>;
struct FAttack
{
	int32 Event;
	double Time, End;
	int Pitch;
	FFeatures X{};
	double Lead = .5;
};

struct FChord
{
	int Begin, End;
	double Time;
	int Low, High;
	double Weight = 0, Arc = 0;
};

// Fit two diagonal Gaussians by expectation maximization. Register, prominence
// within the chord, sustain and proximity to the next voice are all relative
// to this performance. Weak priors keep the components identifiable on tiny takes.
static void LearnVoicing(std::vector<FAttack>& Notes)
{
	const FFeatures Prior[] = {{-.45, -.65, -.24, -.1}, {.5, .8, .25, .3}};
	FFeatures Mean[] = {Prior[0], Prior[1]};
	FFeatures Variance[] = {{1, 1, 1, 1}, {1, 1, 1, 1}};
	double Mix[] = {.55, .45};
	constexpr double Mass = 8;
	for (int Step = 0; Step < 10; ++Step)
	{
		double Count[] = {Mass, Mass};
		FFeatures Sum[2]{}, Square[2]{};
		for (FAttack& Note : Notes)
		{
			double LogP[2]{};
			for (int k = 0; k < 2; ++k)
			{
				LogP[k] = std::log(Mix[k]);
				for (size_t d = 0; d < Note.X.size(); ++d)
				{
					const double Diff = Note.X[d] - Mean[k][d], Var = Variance[k][d];
					LogP[k] -= .5 * (std::log(Var) + Diff * Diff / Var);
				}
			}
			Note.Lead = 1 / (1 + std::exp(std::clamp(LogP[0] - LogP[1], -20., 20.)));
			for (int k = 0; k < 2; ++k)
			{
				const double W = k ? Note.Lead : 1 - Note.Lead;
				Count[k] += W;
				for (size_t d = 0; d < Note.X.size(); ++d)
				{
					Sum[k][d] += W * Note.X[d];
					Square[k][d] += W * Note.X[d] * Note.X[d];
				}
			}
		}
		for (int k = 0; k < 2; ++k)
		{
			Mix[k] = Count[k] / (Count[0] + Count[1]);
			for (size_t d = 0; d < Mean[k].size(); ++d)
			{
				const double P = Prior[k][d];
				Mean[k][d] = (Sum[k][d] + Mass * P) / Count[k];
				const double Second = (Square[k][d] + Mass * (1 + P * P)) / Count[k];
				Variance[k][d] = std::max(.28, Second - Mean[k][d] * Mean[k][d]);
			}
		}
	}
}

// Use the timing already present in a played take. Grid-locked passages have
// more room for phrasing and a small spread between fingers of a block chord.
static double GridStrength(const std::vector<FAttack>& Notes, const auto& BeatAt)
{
	double Locked = 0;
	for (const auto& N : Notes)
	{
		const double Tick = BeatAt(N.Time) * 12;
		Locked += std::max(0., 1 - std::abs(Tick - std::round(Tick)) * 8);
	}
	return Locked / Notes.size();
}

static void ShapePhrases(std::vector<FChord>& Chords, double Median, const auto& BeatAt)
{
	for (size_t Start = 0; Start < Chords.size();)
	{
		size_t End = Start + 1;
		const double First = BeatAt(Chords[Start].Time);
		while (End < Chords.size())
		{
			const double Beat = BeatAt(Chords[End].Time);
			if (Chords[End].Time - Chords[End-1].Time > std::clamp(2.4 * Median, .62, 1.55)) break;
			if (Beat - First >= 12 || (Beat - First >= 7.8 && std::abs(Beat - std::round(Beat)) < .05)) break;
			++End;
		}
		const double Span = BeatAt(Chords[End-1].Time) - First;
		if (Span >= 1.5)
		{
			// Move the crest toward the strongest melodic arrival inside this phrase.
			double Crest = .56, Best = -1.;
			for (size_t i = Start; i < End; ++i)
			{
				const double At = (BeatAt(Chords[i].Time) - First) / Span;
				const double Score = Chords[i].Weight - 2 * std::abs(At - .56);
				if (At > .28 && At < .8 && Score > Best) { Best = Score; Crest = At; }
			}
			for (size_t i = Start; i < End; ++i)
			{
				const double At = (BeatAt(Chords[i].Time) - First) / Span;
				const double FromPeak = (At - Crest) / (At < Crest ? Crest : 1 - Crest);
				Chords[i].Arc = (.4 - FromPeak * FromPeak) * std::min(1., Span / 4);
			}
		}
		Start = End;
	}
}

static void Interpret(FPlaybackPlan& Plan, double BPM, bool bMidi, const Performer::FOptions& Options)
{
	using Performer::FBeatPoint;
	auto& Events = Plan.Events;
	std::vector<FAttack> Notes;
	std::map<int, std::deque<int>> Held;
	for (int i = 0; i < Events.Num(); ++i)
	{
		const auto& E = Events[i];
		if (E.Status || E.Channel == 9) continue;
		auto& Open = Held[128 * E.Channel + E.MidiNote];
		if (E.bIsNoteOn && E.Velocity > 0)
		{
			Open.push_back(int(Notes.size()));
			Notes.push_back({i, E.TimestampSeconds, E.TimestampSeconds + .25, E.MidiNote});
		}
		else if (!Open.empty())
		{
			Notes[Open.front()].End = E.TimestampSeconds;
			Open.pop_front();
		}
	}
	if (Notes.empty()) return;

	std::vector<FChord> Chords;
	std::vector<double> Lengths;
	double Register = 0;
	for (int i = 0; i < int(Notes.size()); ++i)
	{
		const auto& N = Notes[i];
		Register += N.Pitch;
		Lengths.push_back(std::max(.025, N.End - N.Time));
		if (Chords.empty() || N.Time - Chords.back().Time > .042)
			Chords.push_back({i, i + 1, N.Time, N.Pitch, N.Pitch});
		auto& C = Chords.back();
		C.End = i + 1;
		C.Low = std::min(C.Low, N.Pitch);
		C.High = std::max(C.High, N.Pitch);
	}
	Register /= Notes.size();
	std::nth_element(Lengths.begin(), Lengths.begin() + Lengths.size()/2, Lengths.end());
	const double Median = Lengths[Lengths.size()/2];
	for (size_t j = 0; j < Chords.size(); ++j)
	{
		const FChord& C = Chords[j];
		for (int i = C.Begin; i < C.End; ++i)
		{
			auto& N = Notes[i];
			double Continuity = 0;
			if (j + 1 < Chords.size() && Chords[j+1].Time - N.Time < 1.1)
			{
				int Distance = 12;
				for (int k = Chords[j+1].Begin; k < Chords[j+1].End; ++k)
					Distance = std::min(Distance, std::abs(N.Pitch - Notes[k].Pitch));
				Continuity = std::clamp((4. - Distance) / 5, -1., 1.);
			}
			N.X = {std::clamp((N.Pitch - Register) / 12, -2., 2.),
				C.High == C.Low ? 0. : N.Pitch == C.High ? 1. : -.85,
				std::clamp(std::log2(std::max(.025, N.End - N.Time) / Median), -1.5, 1.5), Continuity};
		}
	}
	LearnVoicing(Notes);
	for (auto& C : Chords)
		for (int i = C.Begin; i < C.End; ++i) C.Weight = std::max(C.Weight, Notes[i].Lead);

	// The same increasing time map applies to every channel, controller, release
	// and visual beat. A held chord cannot drift across its pedal or its next attack.
	auto& Clock = Plan.Clock;
	if (Clock.size() < 2) Clock = {{0, 0}, {60. / std::max(1., BPM), 1}};
	const auto BeatAt = [&Clock](double Time)
	{
		auto B = std::upper_bound(Clock.begin() + 1, Clock.end() - 1, Time, [](double T, const FBeatPoint& P) { return T < P.Time; });
		const auto& A = *(B - 1);
		return A.Beat + (Time - A.Time) * (B->Beat - A.Beat) / std::max(1e-9, B->Time - A.Time);
	};
	const double Grid = bMidi ? GridStrength(Notes, BeatAt) : 0;
	if (bMidi) ShapePhrases(Chords, Median, BeatAt);
	const double Touch = std::clamp(double(Options.Expression), 0., 2.) * (bMidi ? .52 + .48 * Grid : .52);
	const double Timing = std::clamp(double(Options.Humanize), 0., 1.) * (bMidi ? .35 + .65 * Grid : .58);
	struct FKnot { double Time, Offset; };
	std::vector<FKnot> Knots;
	bool bSpread = false;
	double Shift = 0;
	const double End = Events.Last().TimestampSeconds;
	for (size_t j = 0; j < Chords.size(); ++j)
	{
		const auto& C = Chords[j];
		const auto* Next = j+1 < Chords.size() ? &Chords[j+1] : nullptr;
		const double Gap = (Next ? Next->Time : End) - C.Time;
		const double Breath = Next ? std::clamp((Gap / std::max(.16, Median) - 1.35) * .6, 0., 1.) : 1.;
		const double Beat = BeatAt(C.Time);
		const double Pulse = std::abs(Beat - std::round(Beat)) < .085 ? 1. : 0.;
		// Only spread exact, contiguous note-ons. A controller or release in the
		// group is an ordering barrier, even when it shares the attack timestamp.
		const int First = Notes[C.Begin].Event, Last = Notes[C.End-1].Event;
		double Spread = 0;
		if (Grid > .5 && C.High != C.Low && Notes[C.End-1].Time == C.Time && Last - First == C.End - C.Begin - 1 && Last + 1 < Events.Num())
		{
			Spread = Timing * Grid * std::min(.014, .24 * (Events[Last+1].TimestampSeconds - C.Time));
			bSpread |= Spread > 0;
		}
		for (int i = C.Begin; i < C.End; ++i)
		{
			const auto& N = Notes[i];
			auto& V = Events[N.Event].Velocity;
			const double Height = double(N.Pitch - C.Low) / std::max(1, C.High - C.Low);
			Events[N.Event].TimestampSeconds += Spread * (.7 * (1 - N.Lead) + .3 * (1 - Height));
			const double Balance = (N.Lead - .5) * (C.High != C.Low ? 15. : 8.);
			const double Shape = 9. * C.Arc + 2.6 * Pulse + 1.8 * N.X[2] - 2.2 * Breath - 1.4;
			const double Headroom = std::min({1., V / 28., (128 - V) / 26.});
			V = std::clamp(int(std::lround(V + Touch * Headroom * (Balance + Shape))), 1, 127);
		}
		if (Timing == 0 || Gap <= 0) continue;
		Knots.push_back({C.Time, Shift});
		const double Arrival = Next ? Next->Weight : C.Weight;
		const double Stretch = -.045 * C.Arc + .052 * (Arrival - .5) + .062 * Breath + .016 * Pulse - .013;
		Shift += Timing * std::min(Gap, .72) * Stretch;
	}
	if (bSpread)
		Events.StableSort([](const FRecordedEvent& A, const FRecordedEvent& B) { return A.TimestampSeconds < B.TimestampSeconds; });
	if (Knots.empty()) return;
	Knots.push_back({End, Shift});
	const auto Warp = [&Knots](double Time)
	{
		auto B = std::upper_bound(Knots.begin(), Knots.end(), Time, [](double T, const FKnot& P) { return T < P.Time; });
		if (B == Knots.begin()) return Time;
		const auto& A = *(B - 1);
		if (B == Knots.end()) return Time + A.Offset;
		return Time + A.Offset + (Time - A.Time) * (B->Offset - A.Offset) / (B->Time - A.Time);
	};
	// Split the tempo segments at warp knots before retiming both axes.
	std::vector<FBeatPoint> Points = Clock;
	for (const auto& K : Knots) Points.push_back({K.Time, BeatAt(K.Time)});
	std::sort(Points.begin(), Points.end(), [](auto A, auto B) { return A.Time < B.Time; });
	Clock.clear();
	for (auto P : Points)
	{
		P.Time = Warp(P.Time);
		if (Clock.empty() || P.Time > Clock.back().Time + 1e-9) Clock.push_back(P);
	}
	for (auto& E : Events) E.TimestampSeconds = Warp(E.TimestampSeconds);
}
}

FPlaybackPlan FPlaybackPlan::Build(const Performer::FScore& Score, const TArray<FRecordedEvent>& Midi,
	const std::vector<Performer::FBeatPoint>& MidiClock, double BPM, bool bML, const Performer::FOptions& Options)
{
	FPlaybackPlan Plan;
	if (!Midi.IsEmpty())
	{
		Plan.Clock = MidiClock;
		Plan.Events = Midi;
		Plan.Events.StableSort([](const FRecordedEvent& A, const FRecordedEvent& B) { return A.TimestampSeconds < B.TimestampSeconds; });
	}
	else
	{
		const auto Played = bML ? Performer::Perform(Score, Options, &Plan.Clock) : Performer::Straight(Score, Plan.Clock);
		Plan.Events.Reserve(int32(Played.size()));
		for (const auto& Event : Played)
		{
			auto& E = Plan.Events.AddDefaulted_GetRef();
			E.TimestampSeconds = Event.Time;
			E.MidiNote = Event.Data1;
			E.Velocity = Event.Data2;
			E.bIsNoteOn = Event.IsOn();
			E.Channel = Event.Status & 0x0F;
			E.Status = Event.IsOn() || Event.IsOff() ? 0 : Event.Status & 0xF0;
			E.Source = Event.Note;
			if (Event.Note >= 0) E.Hand = Score.Notes[Event.Note].Hand;
		}
	}
	if (bML) PianoExpression::Interpret(Plan, BPM, !Midi.IsEmpty(), Options);
	return Plan;
}

double FPlaybackPlan::BeatAt(double Time) const
{
	if (Clock.size() < 2) return Time * 2;
	auto After = std::upper_bound(Clock.begin() + 1, Clock.end() - 1, Time, [](double T, const Performer::FBeatPoint& P) { return T < P.Time; });
	const auto& A = *(After - 1);
	return A.Beat + (Time - A.Time) * (After->Beat - A.Beat) / std::max(1e-9, After->Time - A.Time);
}

double FPlaybackPlan::TimeAt(double Beat) const
{
	if (Clock.size() < 2) return Beat / 2;
	auto After = std::upper_bound(Clock.begin() + 1, Clock.end() - 1, Beat, [](double B, const Performer::FBeatPoint& P) { return B < P.Beat; });
	const auto& A = *(After - 1);
	return A.Time + (Beat - A.Beat) * (After->Time - A.Time) / std::max(1e-9, After->Beat - A.Beat);
}

FPlaybackPlan FPlaybackPlan::Join(const FPlaybackPlan& Next, double Beat, double& From) const
{
	FPlaybackPlan Out;
	Out.Beats = Next.Beats;
	const double Here = TimeAt(Beat), There = Next.TimeAt(Beat), Shift = Here - There;
	From = Here;
	// Notes change sides by the beat they are written on, not by the clock. A melody note that comes a little
	// early in one performance and late in the other is then neither lost nor struck twice.
	const auto IsLater = [Beat](const FPlaybackPlan& Plan, const FRecordedEvent& E, double Time)
	{
		return E.Status == 0 && E.Source >= 0 && E.Source < int32(Plan.Beats.size()) ? Plan.Beats[E.Source] >= Beat - 1e-4 : E.TimestampSeconds >= Time;
	};
	std::map<int, int> Before, After;             // controllers in force on both sides of the seam
	const auto Control = [](const FRecordedEvent& E) { return E.Channel * 256 + E.MidiNote; };
	for (const auto& E : Events)
	{
		if (IsLater(*this, E, Here)) { From = std::min(From, E.TimestampSeconds); continue; }
		if (E.Status == 0xB0) Before[Control(E)] = E.Velocity;
		Out.Events.Add(E);
	}
	const int32 Kept = Out.Events.Num();
	std::map<int, double> Struck;                 // the first new attack on every key
	for (const auto& E : Next.Events)
	{
		if (!IsLater(Next, E, There)) { if (E.Status == 0xB0) After[Control(E)] = E.Velocity; continue; }
		auto& New = Out.Events.Add_GetRef(E);
		New.TimestampSeconds = std::max(0., E.TimestampSeconds + Shift);
		From = std::min(From, New.TimestampSeconds);
		if (E.Status == 0 && E.bIsNoteOn) Struck.try_emplace(E.Channel * 128 + E.MidiNote, New.TimestampSeconds);
	}
	const auto Resting = [](int Key) { const int C = Key % 256; return C == 91 ? 50 : C >= 71 && C <= 79 ? 64 : 0; };
	const auto Put = [&](int Key, int Value)
	{
		FRecordedEvent E;
		E.Status = 0xB0; E.Channel = Key / 256; E.MidiNote = Key % 256; E.Velocity = Value; E.bIsNoteOn = false; E.TimestampSeconds = Here;
		Out.Events.Add(E);
	};
	for (const auto& [Key, Value] : After) { const auto Old = Before.find(Key); if (Value != (Old == Before.end() ? Resting(Key) : Old->second)) Put(Key, Value); }
	for (const auto& [Key, Value] : Before) if (!After.count(Key) && Value != Resting(Key)) Put(Key, Resting(Key));
	// A key that is still down when the new performance wants it comes up first.
	std::map<int, double> Down;
	for (int32 i = 0; i < Kept; ++i)
	{
		auto& E = Out.Events[i];
		if (E.Status) continue;
		const int Key = E.Channel * 128 + E.MidiNote;
		if (E.bIsNoteOn) Down[Key] = E.TimestampSeconds;
		else if (const auto Hit = Struck.find(Key); Hit != Struck.end() && E.TimestampSeconds > Hit->second - .012 && Down.count(Key) && Down[Key] < Hit->second)
			E.TimestampSeconds = std::max(Down[Key] + .01, Hit->second - .012);
	}
	From -= .015;
	Out.Events.StableSort([](const FRecordedEvent& A, const FRecordedEvent& B) { return A.TimestampSeconds < B.TimestampSeconds; });
	for (const auto& P : Clock) if (P.Beat < Beat - 1e-6 && P.Time < Here - 1e-7) Out.Clock.push_back(P);
	Out.Clock.push_back({Here, Beat});
	for (const auto& P : Next.Clock) if (P.Beat > Beat + 1e-6 && P.Time > There + 1e-7) Out.Clock.push_back({P.Time + Shift, P.Beat});
	return Out;
}
