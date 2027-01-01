#pragma once
// How the piano sounds, apart from how it is played: a list of named numbers. No JUCE and no Unreal here.
// The plugin, the host, the game and the fitting tools all read this one table.
//
// Every value at its default is Neutral. A sound is written as "1 age=0.4 lid=0.2": the version, then whatever differs from Neutral.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <string>

namespace felt {

constexpr int SoundVersion = 1;

struct SoundParam {
    const char* name;
    const char* label;
    const char* hint;
    const char* group;
    float low, high, neutral;
    bool main;
    const char* unit;
};

enum SoundId {
    Age, Hammers, Uneven, Drift, Strings, Singing, Dampers, Resonance, Action, Brightness, A4,
    Lid,
    RoomMain, RoomSize, RoomLength, RoomLevel, RoomTone, RoomWarmth,
    Distance, Side, Height, Spacing, Width, Bass, Air,
    Era, Noise, Flutter, Drive, Narrow, Mono, Levelling,
    Trim,
    PianoVoicing,
    SoundCount
};

inline const std::array<SoundParam, SoundCount>& soundParams() {
    static const std::array<SoundParam, SoundCount> table{{
        {"age", "Age", "From freshly voiced to old and worn. Moves hammers, tuning, strings, dampers and noise together", "Piano", 0, 1, 0, true, "%"},
        {"hammers", "Hammers", "Soft new felt or hard, worn felt", "Piano", -1, 1, 0, false, ""},
        {"uneven", "Uneven keys", "How much the keys differ in loudness and colour", "Piano", -1, 1, 0, false, ""},
        {"drift", "Keys out of tune", "How far each key has drifted. The same keys every time", "Piano", -1, 1, 0, false, ""},
        {"strings", "Strings out of tune", "The strings of one note beat against each other", "Piano", -1, 1, 0, false, ""},
        {"singing", "Singing tone", "How long a held note goes on sounding", "Piano", -1, 1, 0, false, ""},
        {"dampers", "Dampers", "Quick and firm to the left, slow and leaking to the right", "Piano", -1, 1, 0, false, ""},
        {"resonance", "Sympathetic strings", "How much the open strings answer", "Piano", -1, 1, 0, false, ""},
        {"action", "Mechanical noise", "Keys, dampers and pedal", "Piano", -1, 1, 0, false, ""},
        {"brightness", "Brightness", "Treble of the instrument itself", "Piano", -1, 1, 0, false, ""},
        {"a4", "A4", "Pitch of the A above middle C", "Piano", 410, 470, 440, false, "Hz"},
        {"lid", "Lid", "Closed, short stick, full stick, removed, and anything between", "Lid", 0, 1, 2.f / 3, true, "lid"},
        {"room", "Room", "From a small practice room through a hall to a church", "Room", 0, 1, .5f, true, "%"},
        {"size", "Size", "Moves the first echoes and the density of the reverberation", "Room", -1, 1, 0, false, ""},
        {"length", "Reverberation", "How long the room goes on sounding", "Room", -1, 1, 0, false, ""},
        {"level", "Amount of room", "How much of the room is heard", "Room", -36, 24, 0, false, "dB"},
        {"tone", "Dark or bright", "Curtains and wood, or stone and glass", "Room", -1, 1, 0, false, ""},
        {"warmth", "Warmth", "How much bass the room gives back", "Room", 0, 1, 0, false, "%"},
        {"distance", "Distance", "From the keyboard to the back of the hall. A small room has no back row", "Listening position", .6f, 30, 4.2f, true, "m"},
        {"side", "Side", "Around the piano: 0 faces the open lid, -90 is the player, 90 the tail, 180 behind the lid", "Listening position", -180, 180, 0, false, "deg"},
        {"height", "Height", "Height of the ears or microphones", "Listening position", .8f, 8, 2.6f, false, "m"},
        {"spacing", "Microphone spacing", "Two microphones close together, or far apart", "Listening position", .17f, 3, .17f, false, "m"},
        {"width", "Stereo width", "From the middle to wide", "Listening position", -1, 1, 0, false, ""},
        {"bass", "Bass", "Low end of the microphones", "Listening position", -18, 12, 0, false, "dB"},
        {"air", "Air", "Highest treble of the microphones", "Listening position", -24, 12, 0, false, "dB"},
        {"era", "Recording", "Modern, analogue tape, old broadcast, 78. This is the age of the recording, not of the piano", "Recording", 0, 1, 0, true, "%"},
        {"noise", "Noise", "Hiss, and the crackle of a 78", "Recording", -1, 1, 0, false, ""},
        {"flutter", "Speed variation", "Slow waver and fast flutter", "Recording", -1, 1, 0, false, ""},
        {"drive", "Saturation", "Warm to overloaded", "Recording", -1, 1, 0, false, ""},
        {"narrow", "Narrow band", "How much treble and bass the recording lost", "Recording", -1, 1, 0, false, ""},
        {"mono", "Mono", "One channel instead of two", "Recording", -1, 1, 0, false, ""},
        {"levelling", "Levelling", "Lifts quiet passages and the room between notes", "Recording", -1, 1, 0, false, ""},
        // Not a control: what makes this sound as loud as Neutral. PianoHost --weigh finds it.
        {"trim", "Loudness", "", "", -12, 12, 0, false, "dB"},
        // Which piano, rather than how it is set. Anything at Neutral stays Neutral in either of them.
        {"voicing", "Voicing", "The piano as it always was, or with even keys, a touch without steps and finer pedals", "Instrument", 0, 1, 0, false, "voicing"},
    }};
    return table;
}

struct Sound {
    std::array<float, SoundCount> v;
    Sound() { for (int i = 0; i < SoundCount; ++i) v[i] = soundParams()[i].neutral; }
    float operator[](int i) const { return v[i]; }
    float& operator[](int i) { return v[i]; }
    bool operator==(const Sound& o) const { return v == o.v; }
    bool operator!=(const Sound& o) const { return v != o.v; }
    /** Nothing changed about the piano. Which of the two it is does not count. */
    bool neutral() const { Sound s; s.v[PianoVoicing] = v[PianoVoicing]; return *this == s; }

    void set(int i, float x) {
        const auto& p = soundParams()[i];
        if (std::isfinite(x)) v[i] = std::min(p.high, std::max(p.low, x));
    }
    static int find(const std::string& name) {
        for (int i = 0; i < SoundCount; ++i) if (name == soundParams()[i].name) return i;
        return -1;
    }
    // Names this version does not know are passed over, so newer files still open. False if it is no sound at all.
    bool parse(const std::string& text) {
        size_t at = text.find_first_not_of(" \t");
        if (at == std::string::npos || std::atoi(text.c_str() + at) < 1) return false;
        Sound s;
        at = text.find(' ', at);
        while (at != std::string::npos) {
            const size_t begin = text.find_first_not_of(" \t\r\n", at);
            if (begin == std::string::npos) break;
            at = text.find_first_of(" \t\r\n", begin);
            const std::string word = text.substr(begin, at == std::string::npos ? at : at - begin);
            const size_t eq = word.find('=');
            if (eq == std::string::npos) continue;
            const int i = find(word.substr(0, eq));
            if (i >= 0) s.set(i, float(std::atof(word.c_str() + eq + 1)));
        }
        *this = s;
        return true;
    }
    std::string text() const {
        std::string out = std::to_string(SoundVersion);
        char b[64];
        for (int i = 0; i < SoundCount; ++i) if (v[i] != soundParams()[i].neutral) {
            std::snprintf(b, sizeof b, " %s=%.5g", soundParams()[i].name, v[i]);
            out += b;
        }
        return out;
    }
    // Distances are felt as ratios, so they are blended as ratios.
    static Sound blend(const Sound& a, const Sound& b, float x) {
        if (x <= 0) return a;
        if (x >= 1) return b;
        Sound s;
        for (int i = 0; i < SoundCount; ++i)
            s.set(i, i == Distance || i == Spacing ? a[i] * std::pow(b[i] / a[i], x) : a[i] + (b[i] - a[i]) * x);
        return s;
    }
};

// What the main controls mean. Details are added on top, so 0 is always "as the main control suggests".
struct Made {
    float hammers, uneven, drift, strings, singing, dampers, resonance, action, brightness, pitch;
    float size, seconds, level, tone, warmth;
    float noise, crackle, flutter, drive, narrow, mono, levelling;

    static float along(float x, const float (&p)[4]) {
        x = std::min(1.f, std::max(0.f, x)) * 3;
        const int i = std::min(2, int(x));
        return p[i] + (p[i + 1] - p[i]) * (x - i);
    }
    explicit Made(const Sound& s) {
        const auto both = [](float x) { return std::min(1.f, std::max(-1.f, x)); };
        const auto part = [](float x) { return std::min(1.f, std::max(0.f, x)); };
        const float age = s[Age], old = age * age;
        hammers = both(.65f * age + s[Hammers]);
        uneven = part(.25f * age + .65f * old + s[Uneven]);
        drift = part(.15f * age + .75f * old + s[Drift]);
        strings = part(.2f * age + .6f * old + s[Strings]);
        singing = both(-.5f * age + s[Singing]);
        dampers = both(.55f * age + s[Dampers]);
        resonance = both(s[Resonance]);
        action = part(.1f * age + .55f * old + s[Action]);
        brightness = both(s[Brightness]);
        pitch = s[A4] / 440.f;

        const float r = s[RoomMain] * 2 - 1;                   // -1 practice room, 0 the hall of Neutral, 1 church
        const float grow = (r < 0 ? 2.1f * r : 1.15f * r) + 1.2f * s[RoomSize];
        size = grow == 0 ? 1.f : std::min(2.5f, std::max(.18f, std::exp2(grow)));
        const float stay = (r < 0 ? 2.5f * r : 1.5f * r) + 2.f * s[RoomLength];
        seconds = stay == 0 ? 1.9f : std::min(9.f, std::max(.15f, 1.9f * std::exp2(stay)));
        level = (r < 0 ? 1.f * -r : 9.f * r) + s[RoomLevel];
        tone = both(s[RoomTone]);
        warmth = part((r > 0 ? .4f * r : 0.f) + s[RoomWarmth]);

        const float e = s[Era];
        noise = part(along(e, {0, .5f, .7f, .86f}) + s[Noise]);
        crackle = part(along(e, {0, 0, .08f, 1}) * (1 + s[Noise]));
        flutter = part(along(e, {0, .15f, .3f, .7f}) + s[Flutter]);
        drive = part(along(e, {0, .25f, .5f, .7f}) + s[Drive]);
        narrow = part(along(e, {0, .2f, .62f, .9f}) + s[Narrow]);
        mono = part(along(e, {0, 0, 1, 1}) + s[Mono]);
        levelling = part(along(e, {0, .15f, .5f, .5f}) + s[Levelling]);
    }
};
}
