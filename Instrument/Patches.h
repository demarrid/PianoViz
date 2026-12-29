#pragma once
// Instrument tables for Engine.h, chosen by General MIDI program number.
// Trims in dB were set by Bench.exe levels, which matches each patch to the piano.

namespace felt {

enum class Kind { Piano, String, Bar };
struct Ratio { float ratio, gain, damp; };

struct StruckPatch {
    Kind kind = Kind::String;
    float gain = .3f, curve = 1.9f, tilt = 0;          // tilt: dB per octave above C4
    int partials = 32;
    float slope = .7f, position = .13f;                // harmonic rolloff, where it is hit
    float bright = 700, brightVel = 6, roll = 1.1f;    // spectral corner in Hz, and its velocity response
    float inharm = .3f;
    float decay = 1.4f, decayKey = 20, loss = 5e-7f;   // 1/s at C4, semitones per doubling, extra loss per Hz^2
    float attack = .0012f, release = .06f;
    float noise = 0, noiseTime = .01f, noiseLo = 400, noiseHi = 4000;
    float knock = 0, width = .5f;
    bool dampers = true, oddOnly = false;
    const Ratio* ratios = nullptr; int ratioCount = 0;
    float fixed = 60;                                  // drums: the pitch they are tuned to
};

inline const StruckPatch& struckPatch(int program) {
    static const Ratio marimba[] = {{1, 1, 1}, {3.93f, .28f, 3.5f}, {9.6f, .1f, 9}, {16.f, .03f, 16}};
    static const Ratio xylo[] = {{1, 1, 1}, {3.0f, .5f, 1.6f}, {6.1f, .3f, 2.6f}, {10.2f, .16f, 5}};
    static const Ratio bar[] = {{1, 1, 1}, {2.756f, .5f, 1.7f}, {5.404f, .34f, 3}, {8.933f, .2f, 5}, {13.34f, .1f, 8}};
    static const Ratio vibes[] = {{1, 1, 1}, {4.0f, .3f, 2.8f}, {10.1f, .08f, 7}};
    static const Ratio bell[] = {{.5f, .35f, .5f}, {1, .9f, .8f}, {1.19f, .55f, 1}, {1.5f, .35f, 1.3f}, {2.0f, .8f, 1.1f}, {2.52f, .3f, 2}, {3.01f, .35f, 2}, {4.17f, .25f, 3}, {5.43f, .16f, 4}, {6.8f, .1f, 5}};
    static const Ratio tine[] = {{1, 1, 1}, {2, .22f, 1.4f}, {3, .1f, 1.9f}, {7.1f, .12f, 8}, {14.3f, .05f, 16}};
    static const Ratio fm[] = {{1, 1, 1}, {2, .35f, 1.5f}, {3, .3f, 2}, {5, .16f, 2.6f}, {13, .12f, 7}, {15, .1f, 8}};
    static const Ratio pan[] = {{1, 1, 1}, {2, .75f, 1.2f}, {3.01f, .3f, 2}, {4.02f, .28f, 2.4f}, {5.1f, .12f, 4}, {6.2f, .08f, 5}};
    static const Ratio timpani[] = {{1, 1, 1}, {1.504f, .62f, 1.1f}, {1.742f, .2f, 3}, {2.0f, .42f, 1.4f}, {2.494f, .24f, 1.9f}, {2.98f, .12f, 2.6f}};
    auto make = [](auto edit) { StruckPatch p; edit(p); return p; };
    auto bars = [](StruckPatch& p, const Ratio* r, int n, float decay, float gain) {
        p.kind = Kind::Bar; p.ratios = r; p.ratioCount = n; p.decay = decay; p.gain = gain;
        p.bright = 2600; p.brightVel = 4; p.dampers = false; p.width = .4f;
        p.noise = .12f; p.noiseTime = .004f; p.noiseLo = 900; p.noiseHi = 6000;
    };
    static const StruckPatch
        grand = make([](StruckPatch& p) {
            p.kind = Kind::Piano; p.gain = .5f; p.curve = 2.05f; p.tilt = -.9f; p.partials = 48; p.slope = .55f; p.position = .121f;
            p.bright = 560; p.brightVel = 6.6f; p.roll = 1.15f; p.inharm = 1; p.decay = .72f; p.loss = 3.4e-7f;
            p.attack = .0021f; p.release = .085f; p.knock = .055f; p.width = .62f;
            p.noise = .1f; p.noiseTime = .0045f; p.noiseLo = 500; p.noiseHi = 3200; }),
        upright = make([](StruckPatch& p) {
            p.kind = Kind::Piano; p.gain = .46f; p.curve = 1.9f; p.tilt = -.8f; p.partials = 40; p.slope = .7f; p.position = .135f;
            p.bright = 620; p.brightVel = 5; p.roll = 1.25f; p.inharm = 2.1f; p.decay = 1.25f; p.loss = 5e-7f;
            p.attack = .0022f; p.release = .11f; p.knock = .1f; p.width = .4f;
            p.noise = .12f; p.noiseTime = .005f; p.noiseLo = 400; p.noiseHi = 2600; }),
        stage = make([&](StruckPatch& p) { bars(p, tine, 5, 1.1f, .3f); p.dampers = true; p.release = .07f; p.bright = 900; p.brightVel = 5; p.noise = .04f; }),
        fmEp = make([&](StruckPatch& p) { bars(p, fm, 6, 1.2f, .28f); p.dampers = true; p.release = .09f; p.bright = 1200; p.noise = 0; }),
        harpsichord = make([](StruckPatch& p) { p.gain = .24f; p.curve = .45f; p.slope = .35f; p.position = .11f; p.bright = 5200; p.brightVel = .3f; p.decay = 1.7f; p.release = .05f; p.attack = .0004f; p.noise = .3f; p.noiseTime = .003f; p.noiseHi = 9000; p.partials = 48; }),
        clavinet = make([](StruckPatch& p) { p.gain = .26f; p.curve = 1.2f; p.slope = .4f; p.position = .07f; p.bright = 2400; p.brightVel = 2; p.decay = 2.2f; p.release = .03f; p.attack = .0005f; p.noise = .2f; p.noiseTime = .003f; }),
        celesta = make([&](StruckPatch& p) { bars(p, vibes, 3, 1.6f, .26f); p.noise = .05f; }),
        glock = make([&](StruckPatch& p) { bars(p, bar, 5, .55f, .2f); p.decayKey = 34; p.bright = 6000; }),
        vibraphone = make([&](StruckPatch& p) { bars(p, vibes, 3, .55f, .3f); p.dampers = true; p.release = .12f; p.noise = .04f; }),
        marimbaP = make([&](StruckPatch& p) { bars(p, marimba, 4, 4.2f, .36f); p.bright = 1300; }),
        xylophone = make([&](StruckPatch& p) { bars(p, xylo, 4, 9.f, .32f); p.bright = 5200; p.noise = .2f; }),
        bells = make([&](StruckPatch& p) { bars(p, bell, 10, .42f, .26f); p.bright = 3600; }),
        dulcimer = make([](StruckPatch& p) { p.gain = .27f; p.slope = .55f; p.position = .17f; p.bright = 2100; p.brightVel = 3; p.decay = 1.1f; p.dampers = false; p.attack = .0006f; p.noise = .2f; p.noiseTime = .004f; }),
        nylon = make([](StruckPatch& p) { p.gain = .32f; p.slope = 1.f; p.position = .21f; p.bright = 900; p.brightVel = 3.5f; p.decay = 1.9f; p.loss = 1.1e-6f; p.release = .05f; p.noise = .22f; p.noiseTime = .006f; p.noiseHi = 2600; }),
        steel = make([](StruckPatch& p) { p.gain = .29f; p.slope = .7f; p.position = .16f; p.bright = 1900; p.brightVel = 3.5f; p.decay = 1.2f; p.release = .05f; p.noise = .25f; p.noiseTime = .004f; p.noiseHi = 7000; }),
        electric = make([](StruckPatch& p) { p.gain = .29f; p.slope = .8f; p.position = .1f; p.bright = 1500; p.brightVel = 2.5f; p.decay = .8f; p.release = .05f; }),
        bass = make([](StruckPatch& p) { p.gain = .46f; p.slope = .95f; p.position = .15f; p.bright = 900; p.brightVel = 3; p.decay = 1.5f; p.release = .06f; p.noise = .1f; p.noiseHi = 1800; }),
        pizzicato = make([](StruckPatch& p) { p.gain = .42f; p.slope = 1.1f; p.position = .19f; p.bright = 800; p.brightVel = 3; p.decay = 7.5f; p.decayKey = 26; p.loss = 1.6e-6f; p.release = .09f; p.noise = .3f; p.noiseTime = .008f; p.noiseLo = 200; p.noiseHi = 1700; }),
        harp = make([](StruckPatch& p) { p.gain = .33f; p.slope = 1.05f; p.position = .3f; p.bright = 1100; p.brightVel = 3; p.decay = 1.0f; p.dampers = false; p.noise = .08f; p.noiseTime = .006f; p.noiseHi = 2200; }),
        timpaniP = make([&](StruckPatch& p) { bars(p, timpani, 6, 1.1f, .34f); p.decayKey = 40; p.bright = 500; p.brightVel = 5; p.noise = .35f; p.noiseTime = .02f; p.noiseLo = 60; p.noiseHi = 700; }),
        steelpan = make([&](StruckPatch& p) { bars(p, pan, 6, 2.6f, .3f); p.bright = 1500; }),
        koto = make([](StruckPatch& p) { p.gain = .28f; p.slope = .6f; p.position = .09f; p.bright = 1700; p.brightVel = 3.4f; p.decay = 1.9f; p.dampers = false; p.noise = .3f; p.noiseTime = .004f; p.noiseHi = 6000; });
    switch (program) {
    case 0: case 1: case 2: return grand;
    case 3: return upright;
    case 4: return stage;
    case 5: return fmEp;
    case 6: return harpsichord;
    case 7: return clavinet;
    case 8: return celesta;
    case 9: case 10: return glock;
    case 11: return vibraphone;
    case 12: return marimbaP;
    case 13: return xylophone;
    case 14: case 112: return bells;
    case 15: return dulcimer;
    case 24: return nylon;
    case 25: return steel;
    case 26: case 27: case 28: case 29: case 30: case 31: return electric;
    case 32: case 33: case 34: case 35: case 36: case 37: case 38: case 39: return bass;
    case 45: return pizzicato;
    case 46: return harp;
    case 47: case 116: case 117: case 118: return timpaniP;
    case 104: case 105: case 106: case 107: case 108: return koto;
    case 114: return steelpan;
    case 113: case 115: return xylophone;
    default: return grand;
    }
}

inline const StruckPatch& drumPatch(int key) {
    static const Ratio skin[] = {{1, 1, 1}, {1.59f, .5f, 1.6f}, {2.14f, .3f, 2.2f}, {2.65f, .2f, 3}};
    static const Ratio metal[] = {{1, .5f, 1}, {1.47f, .5f, 1.1f}, {2.09f, .6f, 1.2f}, {2.56f, .5f, 1.3f}, {3.39f, .6f, 1.5f}, {4.08f, .5f, 1.7f}, {5.2f, .5f, 2}, {6.7f, .4f, 2.4f}};
    auto drum = [](const Ratio* r, int n, float pitch, float decay, float gain, float noise, float time, float lo, float hi) {
        StruckPatch p; p.kind = Kind::Bar; p.ratios = r; p.ratioCount = n; p.fixed = pitch; p.decay = decay; p.decayKey = 1000;
        p.gain = gain; p.noise = noise; p.noiseTime = time; p.noiseLo = lo; p.noiseHi = hi; p.dampers = false; p.bright = 3000; p.width = .2f;
        return p;
    };
    static const StruckPatch
        kick = drum(skin, 4, 31, 11, .7f, .3f, .008f, 60, 1500), snare = drum(skin, 4, 55, 22, .3f, 2.2f, .07f, 900, 8000),
        tomLow = drum(skin, 4, 41, 8, .5f, .3f, .02f, 100, 1800), tomHigh = drum(skin, 4, 50, 9, .45f, .3f, .02f, 150, 2400),
        closed = drum(metal, 8, 92, 60, .05f, 2.4f, .022f, 6000, 15000), opened = drum(metal, 8, 92, 14, .06f, 2.6f, .16f, 5500, 15000),
        crash = drum(metal, 8, 80, 3, .07f, 3.f, .55f, 2600, 14000), block = drum(metal, 3, 80, 45, .3f, .2f, .003f, 900, 6000);
    switch (key) {
    case 35: case 36: return kick;
    case 37: case 38: case 39: case 40: return snare;
    case 41: case 43: case 45: return tomLow;
    case 47: case 48: case 50: return tomHigh;
    case 42: case 44: case 54: case 69: case 70: return closed;
    case 46: return opened;
    case 49: case 51: case 52: case 53: case 55: case 57: case 59: return crash;
    default: return block;
    }
}

// ---------------------------------------------------------------------------
struct Formant { float hz, gain, width; };
struct SustainPatch {
    float gain = .16f, range = 34;                 // dB from the softest dynamic to the loudest
    float slopeSoft = -13, slopeLoud = -5.5f;      // dB per octave of harmonic number
    float even = 1, cut = 0;
    Formant formants[4] = {{0, 0, 1}, {0, 0, 1}, {0, 0, 1}, {0, 0, 1}};
    float attack = .07f, release = .14f, glide = .045f;
    float vibCents = 14, vibRate = 5.3f, vibDelay = .22f, vibAm = .05f;
    float noise = .02f, noiseHz = 3000;
    int players = 1;
    float detune = 6, wander = 5, spread = .03f;   // cents, cents, seconds
    bool bowed = false;
};

inline bool isSustained(int p) {
    return (p >= 16 && p <= 23) || (p >= 40 && p <= 44) || (p >= 48 && p <= 103) || (p >= 109 && p <= 111);
}

inline const SustainPatch& sustainPatch(int program) {
    auto make = [](auto edit) { SustainPatch p; edit(p); return p; };
    auto strings = [](SustainPatch& p, float body, float air, int players) {
        p.bowed = true; p.slopeSoft = -8.5f; p.slopeLoud = -4.2f; p.cut = 5200; p.noise = .035f; p.noiseHz = 5200;
        p.formants[0] = {body, 5, body * .35f}; p.formants[1] = {body * 2.1f, 3, body * .7f}; p.formants[2] = {air, 5, air * .45f};
        p.players = players; p.vibCents = 17; p.vibRate = 5.6f; p.attack = .085f; p.release = .17f; p.glide = .055f;
        if (players > 1) { p.detune = 7.5f; p.spread = .035f; p.attack = .11f; p.release = .24f; }
    };
    auto brass = [](SustainPatch& p, float peak, float cut) {
        p.slopeSoft = -17; p.slopeLoud = -2.6f; p.range = 38; p.cut = cut; p.formants[0] = {peak, 8, peak * .7f};
        p.vibCents = 5; p.vibDelay = .5f; p.attack = .05f; p.release = .1f; p.noise = .008f; p.glide = .03f; p.detune = 4;
    };
    static const SustainPatch
        organ = make([](SustainPatch& p) { p.gain = .075f; p.slopeSoft = p.slopeLoud = -5; p.range = 8; p.vibCents = 0; p.attack = .025f; p.release = .09f; p.detune = 1.5f; p.wander = .5f; p.players = 3; p.spread = .004f; p.noise = .012f; p.cut = 4200; }),
        drawbar = make([](SustainPatch& p) { p.gain = .065f; p.slopeSoft = p.slopeLoud = -4; p.even = .8f; p.range = 9; p.vibCents = 7; p.vibRate = 6.6f; p.vibDelay = 0; p.vibAm = .12f; p.attack = .008f; p.release = .03f; p.wander = .3f; p.cut = 2600; }),
        accordion = make([](SustainPatch& p) { p.slopeSoft = -6; p.slopeLoud = -3; p.players = 3; p.detune = 9; p.vibCents = 0; p.attack = .04f; p.release = .06f; p.formants[0] = {1500, 5, 900}; p.cut = 4500; p.spread = .004f; }),
        violin = make([&](SustainPatch& p) { strings(p, 480, 2900, 1); }),
        viola = make([&](SustainPatch& p) { strings(p, 350, 2100, 1); }),
        cello = make([&](SustainPatch& p) { strings(p, 230, 1500, 1); p.vibRate = 5.1f; }),
        contrabass = make([&](SustainPatch& p) { strings(p, 130, 900, 1); p.vibRate = 4.6f; p.vibCents = 9; p.attack = .12f; }),
        section = make([&](SustainPatch& p) { strings(p, 430, 2600, 8); }),
        warm = make([&](SustainPatch& p) { strings(p, 380, 1700, 12); p.attack = .28f; p.release = .5f; p.cut = 2600; }),
        choir = make([](SustainPatch& p) { p.slopeSoft = -11; p.slopeLoud = -6; p.players = 12; p.detune = 11; p.spread = .05f; p.attack = .15f; p.release = .28f; p.glide = .07f; p.vibCents = 20; p.vibRate = 5.2f; p.noise = .03f; p.noiseHz = 4200;
            p.formants[0] = {720, 13, 170}; p.formants[1] = {1180, 10, 220}; p.formants[2] = {2750, 9, 420}; p.formants[3] = {3500, 6, 500}; }),
        solo = make([](SustainPatch& p) { p.slopeSoft = -11; p.slopeLoud = -5; p.attack = .09f; p.release = .14f; p.glide = .06f; p.vibCents = 32; p.vibRate = 5.6f; p.vibDelay = .28f; p.noise = .02f; p.noiseHz = 4200;
            p.formants[0] = {680, 13, 150}; p.formants[1] = {1150, 10, 200}; p.formants[2] = {2850, 13, 420}; p.formants[3] = {3600, 7, 500}; }),
        trumpet = make([&](SustainPatch& p) { brass(p, 1250, 5200); p.attack = .035f; }),
        trombone = make([&](SustainPatch& p) { brass(p, 620, 3300); }),
        tuba = make([&](SustainPatch& p) { brass(p, 280, 1500); p.attack = .07f; }),
        muted = make([&](SustainPatch& p) { brass(p, 1900, 5200); p.slopeSoft = -8; p.slopeLoud = -1; p.formants[1] = {500, -9, 350}; }),
        horn = make([&](SustainPatch& p) { brass(p, 420, 1900); p.slopeLoud = -4.5f; p.attack = .06f; p.release = .16f; }),
        brassSection = make([&](SustainPatch& p) { brass(p, 900, 4200); p.players = 5; p.detune = 6; }),
        sax = make([](SustainPatch& p) { p.slopeSoft = -10; p.slopeLoud = -3; p.cut = 4400; p.formants[0] = {650, 6, 300}; p.formants[1] = {1500, 4, 500}; p.vibCents = 13; p.attack = .045f; p.release = .09f; p.noise = .025f; p.glide = .03f; }),
        oboe = make([](SustainPatch& p) { p.slopeSoft = -5; p.slopeLoud = -2; p.cut = 4600; p.range = 24; p.formants[0] = {1100, 10, 330}; p.formants[1] = {2900, 7, 600}; p.vibCents = 9; p.attack = .03f; p.release = .08f; p.noise = .012f; p.glide = .03f; }),
        corAnglais = make([](SustainPatch& p) { p.slopeSoft = -6; p.slopeLoud = -3; p.cut = 3300; p.range = 24; p.formants[0] = {920, 10, 280}; p.formants[1] = {2200, 5, 500}; p.vibCents = 9; p.attack = .035f; p.release = .09f; p.glide = .03f; }),
        bassoon = make([](SustainPatch& p) { p.slopeSoft = -8; p.slopeLoud = -4; p.cut = 2300; p.range = 24; p.formants[0] = {490, 11, 170}; p.formants[1] = {1150, 5, 330}; p.vibCents = 6; p.attack = .035f; p.release = .09f; p.glide = .025f; }),
        clarinet = make([](SustainPatch& p) { p.slopeSoft = -12; p.slopeLoud = -5; p.even = .16f; p.cut = 3600; p.range = 36; p.formants[0] = {1600, 4, 700}; p.vibCents = 1.5f; p.attack = .045f; p.release = .09f; p.noise = .012f; p.glide = .025f; }),
        flute = make([](SustainPatch& p) { p.slopeSoft = -15; p.slopeLoud = -8.5f; p.cut = 4200; p.range = 24; p.formants[0] = {800, 4, 500}; p.vibCents = 9; p.vibAm = .14f; p.vibRate = 5.1f; p.attack = .055f; p.release = .1f; p.noise = .07f; p.noiseHz = 3800; p.glide = .025f; }),
        square = make([](SustainPatch& p) { p.slopeSoft = p.slopeLoud = -6; p.even = 0; p.vibCents = 0; p.attack = .006f; p.release = .05f; p.wander = 0; p.detune = 0; p.noise = 0; p.range = 26; p.cut = 4000; }),
        saw = make([](SustainPatch& p) { p.slopeSoft = p.slopeLoud = -6; p.players = 3; p.detune = 6; p.spread = 0; p.vibCents = 0; p.attack = .006f; p.release = .06f; p.wander = 1; p.noise = 0; p.range = 26; p.cut = 5200; }),
        pad = make([](SustainPatch& p) { p.slopeSoft = -9; p.slopeLoud = -6; p.players = 8; p.detune = 9; p.spread = .08f; p.vibCents = 4; p.attack = .45f; p.release = .8f; p.noise = .01f; p.range = 24; p.cut = 2400; });
    if (program >= 16 && program <= 20) return program == 19 || program == 20 ? organ : drawbar;
    if (program >= 21 && program <= 23) return accordion;
    switch (program) {
    case 40: case 110: return violin;
    case 41: return viola;
    case 42: return cello;
    case 43: return contrabass;
    case 44: case 48: case 49: return section;
    case 50: case 51: return warm;
    case 52: case 53: return choir;
    case 54: return solo;
    case 55: case 61: case 62: case 63: return brassSection;
    case 56: return trumpet;
    case 57: return trombone;
    case 58: return tuba;
    case 59: return muted;
    case 60: return horn;
    case 64: case 65: case 66: case 67: return sax;
    case 68: case 111: case 109: return oboe;
    case 69: return corAnglais;
    case 70: return bassoon;
    case 71: return clarinet;
    case 72: case 73: case 74: case 75: case 76: case 77: case 78: case 79: return flute;
    case 80: case 82: case 83: return square;
    case 81: case 84: case 85: case 86: case 87: return saw;
    default: return program >= 88 && program <= 103 ? pad : section;
    }
}

// Seats on stage in metres: right of centre, back from the microphones, half width.
struct Seat { float x, y, half; };
inline Seat seatFor(int p) {
    if (p < 8) return {0, 4.2f, 1.35f};
    if (p < 16) return {-3.5f, 9, .7f};
    if (p < 24) return {0, 8, 2.2f};
    if (p < 32) return {1.2f, 4.5f, .4f};
    if (p < 40) return {1.8f, 5.5f, .4f};
    switch (p) {
    case 40: return {-2.6f, 4.6f, .35f};
    case 41: return {1.3f, 5.2f, .35f};
    case 42: return {2.5f, 5.0f, .35f};
    case 43: return {4.6f, 6.8f, .4f};
    case 44: case 45: case 48: case 49: case 50: case 51: return {-1.2f, 5.8f, 2.6f};
    case 46: return {-4.6f, 7, .4f};
    case 47: return {1.2f, 10, .6f};
    case 52: case 53: return {0, 10.5f, 3.6f};
    case 54: return {-.5f, 3.8f, .15f};
    case 60: return {-2.4f, 9, .5f};
    default: break;
    }
    if (p < 64) return {2.6f, 9.2f, p == 61 ? 1.4f : .4f};
    if (p < 72) return {1.0f, 7.8f, .3f};
    if (p < 80) return {-1.0f, 7.4f, .3f};
    return {0, 6, 1.6f};
}
}
