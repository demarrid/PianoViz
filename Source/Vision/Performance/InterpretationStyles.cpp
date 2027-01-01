#include "Performance/Interpretation.h"

#include <algorithm>
#include <cmath>

// Every control of the interpreter and the factory presets.

namespace Interpretation
{
const char* const GroupNames[] = {"Timing", "Dynamics", "Articulation", "Pedal", "Interpretation", "Instrument"};

using G = EGroup;
const FKnob Knobs[KnobCount] =
{
	{"strength", "Expression", G::Timing, 0, 200, 100, 1, "%", true, "How far the performance may move away from the printed rhythm and level. At 0 the score is played plainly."},
	{"rubato", "Rubato", G::Timing, 0, 250, 100, 1, "%", true, "How much the tempo breathes with the phrase."},
	{"rubato_scale", "Rubato span", G::Timing, -100, 100, 0, 1, "", false, "Left: give and take from beat to beat. Right: long lines across whole phrases."},
	{"breath", "Phrase breathing", G::Timing, 0, 300, 100, 1, "%", true, "The small pause before a new phrase begins."},
	{"elasticity", "Tempo elasticity", G::Timing, 20, 250, 100, 1, "%", false, "How far the pulse can stretch before it is pulled back."},
	{"cadence", "Cadence slowing", G::Timing, 0, 250, 100, 1, "%", true, "Broadening at the end of phrases, sections and pieces."},
	{"momentum", "Forward motion", G::Timing, -100, 200, 100, 1, "%", false, "Pressing on toward the high point of a phrase. Below zero the music leans back."},
	{"micro", "Microtiming", G::Timing, 0, 250, 100, 1, "%", false, "Displacements of a few milliseconds within the beat."},
	{"precision", "Rhythmic precision", G::Timing, 0, 100, 60, 1, "%", false, "At 100 nothing is left to chance and every attack falls where the pulse puts it."},
	{"hands", "Hand independence", G::Timing, 0, 300, 100, 1, "%", false, "How freely the right hand floats over the left."},
	{"melody_lead", "Melody ahead", G::Timing, -40, 80, 14, 1, "ms", true, "How early the melody sounds before the notes beneath it. Below zero it arrives late, as in the old style."},
	{"chord_spread", "Chord spread", G::Timing, 0, 90, 8, 1, "ms", false, "Time from the lowest to the highest note of a struck chord."},
	{"rolling", "Arpeggiation", G::Timing, 0, 100, 4, 1, "%", false, "How often wide, expressive chords are rolled when the score does not ask for it."},
	{"pause", "Pauses", G::Timing, 30, 300, 100, 1, "%", false, "Length of silences, and of the gap between pieces."},
	{"fermata", "Fermatas", G::Timing, 0, 300, 100, 1, "%", false, "How long a held note is held."},

	{"range", "Dynamic range", G::Dynamics, 20, 200, 100, 1, "%", true, "Distance between the softest and loudest written levels."},
	{"contrast", "Dynamic contrast", G::Dynamics, 0, 250, 100, 1, "%", false, "How sharply neighbouring moments differ."},
	{"phrase_shape", "Phrase shaping", G::Dynamics, 0, 250, 100, 1, "%", true, "Swelling toward the middle of a phrase and falling away from it."},
	{"crescendo", "Crescendos", G::Dynamics, 0, 250, 100, 1, "%", false, "How much a written crescendo or diminuendo changes the level."},
	{"accents", "Accents", G::Dynamics, 0, 250, 100, 1, "%", false, "Weight of written accents and strong beats."},
	{"melody", "Melody", G::Dynamics, 0, 250, 100, 1, "%", true, "How clearly the melody stands out."},
	{"bass", "Bass", G::Dynamics, 0, 250, 100, 1, "%", true, "Presence of the lowest line."},
	{"softness", "Soft accompaniment", G::Dynamics, 0, 250, 100, 1, "%", false, "How far the accompaniment stays behind the melody."},
	{"inner", "Inner voices", G::Dynamics, 0, 250, 100, 1, "%", false, "Presence of the notes between melody and bass."},
	{"voicing", "Chord voicing", G::Dynamics, -100, 250, 100, 1, "%", false, "Tilt of each chord toward its top note. Below zero the lower notes speak louder."},
	{"repeats", "Repeated notes", G::Dynamics, 0, 250, 100, 1, "%", false, "How much repeated notes and repeated bars differ from each other."},
	{"touch", "Touch variation", G::Dynamics, 0, 300, 100, 1, "%", false, "Small irregularities in weight from finger to finger."},

	{"legato", "Legato", G::Articulation, 0, 200, 100, 1, "%", true, "How closely ordinary notes are joined."},
	{"staccato", "Staccato", G::Articulation, 0, 200, 100, 1, "%", false, "How short dotted notes are."},
	{"note_length", "Note length", G::Articulation, -50, 50, 0, 1, "%", false, "Lengthens or shortens every note."},
	{"overlap", "Legato overlap", G::Articulation, -40, 140, 28, 1, "ms", false, "How long a slurred note is held into the next."},
	{"release", "Release timing", G::Articulation, -60, 120, 0, 1, "ms", false, "Lets every key go earlier or later."},
	{"phrase_gap", "Phrase separation", G::Articulation, 0, 350, 60, 5, "ms", false, "Silence cut from the last note of a phrase. Best heard with little pedal."},
	{"repeat_gap", "Repeated-note gap", G::Articulation, 10, 180, 45, 1, "ms", false, "Air between two strikes of the same key."},
	{"ornament_speed", "Ornament speed", G::Articulation, 50, 200, 100, 1, "%", false, "Speed of trills, turns, mordents and grace notes."},
	{"ornament_level", "Ornament emphasis", G::Articulation, -100, 150, 0, 1, "%", false, "Weight of ornaments against the notes they decorate."},
	{"grace_time", "Grace notes", G::Articulation, 0, 100, 0, 1, "%", false, "At 0 they come before the beat, at 100 they start on it."},
	{"appoggiatura", "Long appoggiaturas", G::Articulation, 0, 100, 100, 1, "%", false, "How much of its printed length a small note without a stroke takes from its main note, a step away. At 0 it is as short as any other grace note."},

	{"pedal_depth", "Pedal depth", G::Pedal, 0, 100, 100, 1, "%", true, "How far the sustain pedal goes down."},
	{"pedal_length", "Pedal length", G::Pedal, 0, 100, 92, 1, "%", false, "How much of each harmony is held by the pedal."},
	{"pedal_timing", "Pedal change", G::Pedal, -60, 160, 25, 1, "ms", false, "When the pedal lifts, measured from the new harmony."},
	{"pedal_clear", "Pedal clearing", G::Pedal, 20, 250, 85, 1, "ms", false, "How long the pedal stays up to clear the old sound."},
	{"half_pedal", "Half pedal", G::Pedal, 0, 100, 25, 1, "%", false, "How often thick or fast passages are only half pedalled."},
	{"harmony", "Harmonic sensitivity", G::Pedal, 0, 100, 60, 1, "%", false, "How small a change of harmony calls for a new pedal."},
	{"blur", "Pedal blur", G::Pedal, 0, 100, 5, 1, "%", false, "How much of the old harmony is left ringing into the new one."},
	{"soft_pedal", "Soft pedal", G::Pedal, 0, 100, 50, 1, "%", false, "Use of the una corda pedal in quiet passages."},

	{"learned", "Learned style", G::Character, 0, 150, 100, 1, "%", true, "How much of the phrasing, balance and timing comes from the trained model."},
	{"reference", "Follow recording", G::Character, 0, 100, 0, 1, "%", true, "How closely tempo and touch follow the recordings chosen under Recordings. It has an effect only where one of them covers the music."},
	{"markings", "Score markings", G::Character, 0, 160, 100, 1, "%", false, "Weight of the printed dynamics, accents and tempo changes."},
	{"structure", "Sense of form", G::Character, 0, 200, 100, 1, "%", false, "Shaping across whole phrases and sections."},
	{"freedom", "Freedom", G::Character, 0, 250, 60, 1, "%", true, "Unplanned drifting of tempo and level, different in every take."},
	{"consistency", "Consistency", G::Character, 0, 100, 60, 1, "%", false, "Whether music that returns is played the same way again."},
	{"variation", "Take variation", G::Character, 0, 100, 70, 1, "%", false, "How much one performance differs from the next."},

	{"harmonic", "Harmonic phrasing", G::Character, 0, 200, 0, 1, "%", true, "How much the playing follows chords, keys and cadences. At 0 it does not, and the four controls below have no effect."},
	{"cadence_emphasis", "Cadence emphasis", G::Character, 0, 200, 100, 1, "%", false, "Leaning into a cadence and letting go on its last chord. Written dynamics come first."},
	{"tension", "Tension and release", G::Character, 0, 200, 100, 1, "%", false, "More weight where the harmony wants to go on, less where it rests."},
	{"harmonic_voicing", "Harmonic voicing", G::Character, 0, 200, 100, 1, "%", false, "Brings out suspensions, the bass of a new chord and the notes that pull towards the next."},
	{"harmonic_pedal", "Harmonic pedalling", G::Character, 0, 200, 100, 1, "%", false, "The pedal changes with the chords instead of with every change of notes."},

	{"brightness", "Brightness", G::Instrument, -100, 100, 0, 1, "", true, "Tone of the instrument, from dark to brilliant.", 74},
	{"hammer", "Hammer hardness", G::Instrument, -100, 100, 0, 1, "", false, "Left for soft felt, right for a hard attack.", 73},
	{"resonance", "Sustain", G::Instrument, -100, 100, 0, 1, "", false, "How long the strings sing.", 71},
	{"sympathy", "Sympathetic strings", G::Instrument, -100, 100, 0, 1, "", false, "Answer of the undamped strings.", 75},
	{"damper", "Release", G::Instrument, -100, 100, 0, 1, "", false, "Left for quick dampers, right for a lingering release.", 72},
	{"noise", "Mechanical noise", G::Instrument, 0, 100, 0, 1, "", false, "Adds the sound of keys, dampers and the pedal.", 76},
	{"width", "Stereo width", G::Instrument, -100, 100, 0, 1, "", false, "From a single point to a wide keyboard.", 77},
	{"ambience", "Room", G::Instrument, -100, 100, 0, 1, "", false, "Early reflections of the room.", 78},
	{"reverb", "Reverb", G::Instrument, -100, 100, 0, 1, "", true, "Level of the hall.", 91},
	{"distance", "Microphones", G::Instrument, -100, 100, 0, 1, "", false, "Left for close to the hammers, right for a seat in the hall.", 79},
};

int FindKnob(const std::string& Id)
{
	for (int i = 0; i < KnobCount; ++i) if (Id == Knobs[i].Id) return i;
	return -1;
}

FStyle::FStyle() { for (int i = 0; i < KnobCount; ++i) V[i] = Knobs[i].Default; }
void FStyle::Tidy() { for (int i = 0; i < KnobCount; ++i) V[i] = std::isfinite(V[i]) ? std::clamp(V[i], Knobs[i].Min, Knobs[i].Max) : Knobs[i].Default; }

FStyle Blend(const FStyle& A, const FStyle& B, float Share)
{
	FStyle Out;
	for (int i = 0; i < KnobCount; ++i) Out.V[i] = A.V[i] + (B.V[i] - A.V[i]) * std::clamp(Share, 0.f, 1.f);
	return Out;
}

struct FSet { EKnob Knob; int Value; };
static FStyle Make(std::initializer_list<FSet> Set)
{
	FStyle S;
	for (const auto& [K, V] : Set) S[K] = float(V);
	S.Tidy();
	return S;
}

const std::vector<FPreset>& Factory()
{
	static const std::vector<FPreset> List =
	{
		{"natural", "Natural", "Shaped by the score, unforced.", FStyle()},
		{"faithful", "Faithful", "The page first: steady, exact markings, little added.", Make({{Strength, 60}, {Rubato, 45}, {Breath, 60}, {Cadence, 60}, {Micro, 50}, {Precision, 85}, {MelodyLead, 6}, {ChordSpread, 3}, {Rolling, 0}, {Markings, 130}, {Range, 105}, {Learned, 60}, {Freedom, 10}, {Consistency, 90}, {Variation, 25}, {Blur, 0}})},
		{"concert", "Concert Grand", "Large hall, wide range, a singing top line.", Make({{Rubato, 110}, {Range, 135}, {Contrast, 120}, {Melody, 135}, {Bass, 130}, {Cadence, 125}, {MelodyLead, 18}, {Brightness, 18}, {Resonance, 25}, {Reverb, 35}, {Distance, 35}, {Width, 15}, {Sympathy, 20}})},
		{"romantic", "Romantic", "Long rubato, rolled chords, deep pedal.", Make({{Rubato, 170}, {RubatoScale, 25}, {Breath, 160}, {Elasticity, 150}, {Cadence, 150}, {Hands, 190}, {MelodyLead, 26}, {ChordSpread, 20}, {Rolling, 22}, {PhraseShape, 145}, {Melody, 130}, {Legato, 135}, {Overlap, 55}, {Blur, 15}, {Freedom, 95}, {Structure, 125}, {Brightness, -10}, {Sympathy, 25}})},
		{"intimate", "Intimate", "Close and quiet, as if for one listener.", Make({{Range, 62}, {Contrast, 80}, {Rubato, 115}, {Breath, 140}, {Accents, 55}, {Softness, 145}, {Inner, 85}, {SoftPedal, 85}, {Legato, 125}, {Freedom, 80}, {Brightness, -35}, {Hammer, -45}, {Distance, -60}, {Reverb, -45}, {Noise, 35}, {Ambience, -20}})},
		{"lyrical", "Lyrical", "Everything sings and nothing is struck.", Make({{Rubato, 135}, {RubatoScale, 35}, {Breath, 150}, {Accents, 60}, {Melody, 175}, {Softness, 160}, {PhraseShape, 165}, {MelodyLead, 24}, {Legato, 165}, {Overlap, 70}, {PhraseGap, 90}, {Hammer, -25}, {Brightness, -8}, {Resonance, 20}})},
		{"dramatic", "Dramatic", "Sudden extremes, heavy bass, held silences.", Make({{Range, 165}, {Contrast, 190}, {Accents, 170}, {Crescendo, 175}, {Bass, 160}, {Pause, 160}, {Hold, 150}, {Cadence, 155}, {Rubato, 130}, {RubatoScale, -20}, {Momentum, 140}, {Elasticity, 150}, {Structure, 135}, {Hammer, 25}, {Brightness, 15}, {Freedom, 75}})},
		{"virtuosic", "Virtuosic", "Fast hands, clean attacks, brilliant tone.", Make({{Rubato, 75}, {Momentum, 175}, {Precision, 88}, {Breath, 55}, {Cadence, 70}, {ChordSpread, 2}, {MelodyLead, 8}, {Contrast, 150}, {Accents, 135}, {Legato, 75}, {Shortness, 130}, {OrnamentSpeed, 135}, {PedalLength, 68}, {PedalClear, 110}, {HalfPedal, 55}, {Brightness, 40}, {Hammer, 35}})},
		{"delicate", "Delicate", "Light touch, short pedal, soft edges.", Make({{Range, 72}, {Accents, 45}, {Softness, 165}, {Bass, 60}, {Voicing, 150}, {Touch, 120}, {Legato, 90}, {Shortness, 125}, {PedalLength, 60}, {PedalDepth, 75}, {HalfPedal, 65}, {SoftPedal, 75}, {OrnamentLevel, -25}, {Hammer, -40}, {Brightness, 8}, {Resonance, -10}})},
		{"passionate", "Passionate", "Surging tempo and big crescendos.", Make({{Strength, 125}, {Rubato, 185}, {Momentum, 185}, {Elasticity, 180}, {RubatoScale, 15}, {Crescendo, 180}, {PhraseShape, 170}, {Range, 140}, {Melody, 145}, {Bass, 135}, {Hands, 170}, {Freedom, 125}, {Consistency, 35}, {Cadence, 140}, {Overlap, 45}})},
		{"restrained", "Restrained", "Few gestures, each one measured.", Make({{Strength, 55}, {Rubato, 60}, {Range, 78}, {Contrast, 70}, {Accents, 70}, {Melody, 90}, {Cadence, 70}, {Momentum, 40}, {Elasticity, 60}, {Freedom, 20}, {Consistency, 85}, {Rolling, 0}, {Brightness, -12}})},
		{"classical", "Classical", "Clear phrases, articulate touch, sparing pedal.", Make({{Rubato, 62}, {RubatoScale, -15}, {Breath, 120}, {Precision, 78}, {Hands, 60}, {MelodyLead, 9}, {Rolling, 0}, {PhraseShape, 110}, {Accents, 110}, {Legato, 72}, {Shortness, 115}, {PhraseGap, 130}, {PedalLength, 42}, {PedalDepth, 80}, {PedalClear, 120}, {Harmony, 85}, {Blur, 0}, {GraceTime, 70}, {Resonance, -15}, {Reverb, -10}})},
		{"baroque", "Baroque", "Detached, level and dancing, almost without pedal.", Make({{Rubato, 35}, {RubatoScale, -45}, {Breath, 110}, {Cadence, 85}, {Precision, 85}, {Range, 52}, {Crescendo, 40}, {PhraseShape, 55}, {Melody, 70}, {Inner, 150}, {Bass, 120}, {Softness, 45}, {Legato, 40}, {Overlap, -20}, {PhraseGap, 160}, {PedalLength, 6}, {PedalDepth, 40}, {SoftPedal, 0}, {OrnamentLevel, 25}, {GraceTime, 100}, {OrnamentSpeed, 110}, {Hammer, 20}, {Resonance, -35}, {Sympathy, -40}, {Learned, 45}})},
		{"impressionist", "Impressionistic", "Washes of pedal, veiled attacks, floating time.", Make({{Rubato, 125}, {RubatoScale, 55}, {Accents, 45}, {Contrast, 75}, {Inner, 140}, {Voicing, 60}, {Melody, 85}, {ChordSpread, 18}, {Rolling, 14}, {Legato, 160}, {Overlap, 80}, {PedalLength, 100}, {Blur, 45}, {HalfPedal, 70}, {Harmony, 25}, {SoftPedal, 80}, {Hammer, -50}, {Brightness, -20}, {Resonance, 40}, {Sympathy, 55}, {Reverb, 30}, {Ambience, 25}})},
		{"cinematic", "Cinematic", "Slow swells, wide stereo, a deep hall.", Make({{Rubato, 120}, {RubatoScale, 70}, {Crescendo, 150}, {PhraseShape, 140}, {Structure, 170}, {Bass, 165}, {Pause, 135}, {Cadence, 145}, {Legato, 145}, {PedalLength, 100}, {Blur, 22}, {Width, 60}, {Reverb, 75}, {Ambience, 40}, {Distance, 45}, {Resonance, 35}, {Brightness, -15}, {Hammer, -20}})},
		{"practice", "Practice", "Even time and level, dry sound, every note clear.", Make({{Strength, 15}, {Rubato, 0}, {Breath, 0}, {Cadence, 0}, {Momentum, 0}, {Micro, 0}, {Precision, 100}, {Hands, 0}, {MelodyLead, 0}, {ChordSpread, 0}, {Rolling, 0}, {Hold, 40}, {Range, 60}, {Touch, 0}, {Learned, 20}, {Freedom, 0}, {Consistency, 100}, {Variation, 0}, {PedalLength, 0}, {SoftPedal, 0}, {Legato, 85}, {Reverb, -100}, {Ambience, -60}, {Distance, -40}})},
		{"highly_expressive", "Highly Expressive", "Every gesture, writ large.", Make({{Strength, 150}, {Rubato, 180}, {Elasticity, 190}, {Breath, 200}, {Cadence, 175}, {Micro, 160}, {Hands, 200}, {MelodyLead, 30}, {ChordSpread, 24}, {Rolling, 15}, {Range, 145}, {Contrast, 170}, {PhraseShape, 180}, {Crescendo, 160}, {Accents, 140}, {Melody, 155}, {Learned, 135}, {Freedom, 130}, {Consistency, 30}, {Variation, 100}})},
		{"precise", "Mechanically Precise", "The printed rhythm to the millisecond, terraced levels.", Make({{Strength, 0}, {Rubato, 0}, {Breath, 0}, {Cadence, 0}, {Momentum, 0}, {Micro, 0}, {Precision, 100}, {Hands, 0}, {MelodyLead, 0}, {ChordSpread, 0}, {Rolling, 0}, {PhraseShape, 0}, {Repeats, 0}, {Touch, 0}, {Learned, 0}, {Structure, 0}, {Freedom, 0}, {Consistency, 100}, {Variation, 0}, {Blur, 0}, {HalfPedal, 0}, {SoftPedal, 0}, {PhraseGap, 0}})},
		{"harmonic", "Shaped by Harmony", "Natural, and it hears where the chords are going.", Make({{HarmonicPhrasing, 100}})},
	};
	return List;
}

const FPreset* FindPreset(const std::string& Id)
{
	for (const auto& P : Factory()) if (Id == P.Id) return &P;
	return nullptr;
}
}
