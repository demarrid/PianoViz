#pragma once
// The sound of Felt. No JUCE here, so Bench.cpp can render and measure it alone.
//
// Struck and plucked sounds are banks of decaying modes. Bowed, blown and sung
// sounds are additive sections in which every player has their own pitch, vibrato
// and entry. Both feed a stage: an ORTF pair, ray-traced early reflections, a hall.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <memory>
#include <vector>
#include <immintrin.h>
#include "Patches.h"
#include "AcousticBank.h"

namespace felt {

constexpr int MaxChunk = 32;
constexpr int MaxModes = 96;
constexpr int MaxPlayers = 16;
constexpr int MaxHarmonics = 48;

inline float clamp(float x, float lo, float hi) { return std::min(hi, std::max(lo, x)); }
inline float dbGain(float db) { return std::pow(10.f, db * .05f); }

inline float sum(__m256 v) {
    __m128 q = _mm_add_ps(_mm256_castps256_ps128(v), _mm256_extractf128_ps(v, 1));
    q = _mm_add_ps(q, _mm_movehl_ps(q, q));
    return _mm_cvtss_f32(_mm_add_ss(q, _mm_shuffle_ps(q, q, 1)));
}
// Advance n oscillators (a multiple of eight) and mix them to two outputs.
inline void turn(float* re, float* im, const float* cr, const float* ci, const float* wa, const float* wb, int n, float& x, float& y) {
    __m256 sa = _mm256_setzero_ps(), sb = sa;
    for (int i = 0; i < n; i += 8) {
        const __m256 r = _mm256_load_ps(re + i), m = _mm256_load_ps(im + i), c = _mm256_load_ps(cr + i), s = _mm256_load_ps(ci + i);
        const __m256 nm = _mm256_fmadd_ps(r, s, _mm256_mul_ps(m, c));
        _mm256_store_ps(re + i, _mm256_fmsub_ps(r, c, _mm256_mul_ps(m, s)));
        _mm256_store_ps(im + i, nm);
        sa = _mm256_fmadd_ps(nm, _mm256_load_ps(wa + i), sa);
        sb = _mm256_fmadd_ps(nm, _mm256_load_ps(wb + i), sb);
    }
    x = sum(sa); y = sum(sb);
}

struct Rng {
    uint32_t s = 0x9e3779b9u;
    uint32_t next() { s ^= s << 13; s ^= s >> 17; s ^= s << 5; return s; }
    float uni() { return float(next() >> 8) * (1.f / 16777216.f); }
    float bi() { return uni() * 2.f - 1.f; }
    float normal() { return (uni() + uni() + uni() + uni() - 2.f) * 1.73f; }
};
// Fixed irregularity: a given key always has the same character.
inline float keyed(int key, int n) {
    Rng r; r.s = uint32_t(key * 7919 + n * 104729 + 17) * 2654435761u | 1u;
    r.next(); r.next();
    return r.normal();
}

struct Channel {
    int program = 0;
    float volume = 1, expression = 1, reverb = .39f;
    float dyn = -1, dynSmooth = -1;      // CC1. Negative means velocity decides.
    float shift = 0;                     // CC110, in dynamic levels
    float vibDepth = 1, vibRate = 1;     // CC105, CC106
    float detune = 0;                    // CC102, cents
    float bend = 0, bendRange = 2, wheel = 0; // MIDI defaults to two semitones
    int rpnMsb = 127, rpnLsb = 127;
    float a4 = 440;                      // CC109
    float human = 1;                     // CC112 inverted
    float pedal = 0;
    float una = 0;                       // CC67, how far the soft pedal is down
    bool legato = false, portamento = false, drums = false;
    int unisons = 0;                     // CC104, 0 = the patch's own section
    bool active = false;
    float quiet = 0;                     // seconds since the last voice ended

    // Voicing of the instrument, CC71 to CC79, -1 to 1. At 0 none of it touches the signal.
    enum { Sustain, Release, Hammer, Bright, Sympathy, Noise, Width, Room, Distance, Tones };
    float want[Tones]{}, tone[Tones]{};
    float shelfL = 0, shelfR = 0, nlow = 0, nhigh = 0, key = 0, lift = 0, foot = 0;
    void settle(float dt) {
        const float k = 1 - std::exp(-dt / .04f);
        for (int i = 0; i < Tones; ++i)
            if (tone[i] != want[i]) {
                tone[i] += (want[i] - tone[i]) * k;
                if (std::abs(want[i] - tone[i]) < 1e-3f) tone[i] = want[i];
            }
    }
};

// ---------------------------------------------------------------------------
// Struck and plucked
// ---------------------------------------------------------------------------
struct StruckVoice {
    AcousticVoice acoustic;
    float releaseRate = 0;
    alignas(32) float re[MaxModes], im[MaxModes], cr[MaxModes], ci[MaxModes];
    alignas(32) float wa[MaxModes], wb[MaxModes];
    float baseR[MaxModes], baseI[MaxModes], damp[MaxModes];
    int modes = 0, key = 0, ch = 0;
    bool on = false, held = false, sustained = false, sostenuto = false, damped = true, ghost = false;
    float applied = -1, attack = 1, step = 1, level = 0;
    float noise = 0, noiseDecay = 0, nlp = 0, nhp = 0, nk = 0, hk = 0, na = 0, nb = 0;
    float time = 0, lent = 0;            // seconds since the strike, decibels of extra sustain given so far
    uint64_t age = 0;

    // amount: 0 strings ring freely, 1 dampers fully down.
    void setDamping(float amount) {
        if (std::abs(amount - applied) < .004f) return;
        applied = amount;
        for (int i = 0; i < modes; ++i) {
            float g = amount > 0 ? 1.f + (damp[i] - 1.f) * amount * amount : 1.f;
            cr[i] = baseR[i] * g; ci[i] = baseI[i] * g;
        }
    }
    void render(float* a, float* b, int n, Rng& rng) {
        const int m = modes;
        for (int s = 0; s < n; ++s) {
            float x, y;
            turn(re, im, cr, ci, wa, wb, m, x, y);
            if (attack < 1) {
                attack = std::min(1.f, attack + step);
                float g = attack * attack * (3 - 2 * attack);
                x *= g; y *= g;
            }
            if (noise > 1e-6f) {
                float w = rng.bi() * noise;
                noise *= noiseDecay;
                nlp += nk * (w - nlp); nhp += hk * (nlp - nhp);
                float v = nlp - nhp;
                x += v * na; y += v * nb;
            }
            a[s] += x; b[s] += y;
        }
        float e = 0;
        for (int i = 0; i < m; ++i) e += (re[i] * re[i] + im[i] * im[i]) * (wa[i] * wa[i] + wb[i] * wb[i]);
        level = std::sqrt(e) + noise;
        if (level < 2e-6f && attack >= 1) on = false;
    }
};

// ---------------------------------------------------------------------------
// Bowed, blown and sung
// ---------------------------------------------------------------------------
struct SustainVoice {
    AcousticVoice acoustic;
    bool joined = false;
    alignas(32) float zr[MaxPlayers], zi[MaxPlayers], rr[MaxPlayers], ri[MaxPlayers];
    alignas(32) float ga[MaxPlayers], gb[MaxPlayers], ea[MaxPlayers], eb[MaxPlayers], da[MaxPlayers], db[MaxPlayers];
    float cents[MaxPlayers], drift[MaxPlayers], vphase[MaxPlayers], vrate[MaxPlayers], vdepth[MaxPlayers];
    float entry[MaxPlayers], env[MaxPlayers], weight[MaxPlayers], side[MaxPlayers];
    float amp[MaxHarmonics], next[MaxHarmonics];
    int players = 1, lanes = 8, key = 0, ch = 0, patch = 0;
    bool on = false, held = false, first = true;
    float pitch = 60, target = 60, glide = 0, tune = 0, time = 0, sinceLegato = 9;
    float velocity = .6f, accent = 0, dip = 0, level = 0, attack = .05f;
    float nl = 0, nh = 0;
    uint64_t age = 0;
};

// ---------------------------------------------------------------------------
// Stage: each source is placed in a hall and heard by an ORTF pair.
// ---------------------------------------------------------------------------
struct Place {
    static constexpr int Size = 8192;
    struct Tap { float dl, dr, gl, gr; };
    std::vector<float> buf = std::vector<float>(Size, 0.f);
    std::array<Tap, 8> taps{};
    int w = 0;
    float ll = 0, lr = 0;

    void set(float x, float y, double sr) {
        const float W = 9, Back = 12.5f, Top = 11, micZ = 2.6f, srcZ = 1.2f;
        struct Image { float x, y, z, g; };
        const Image im[8] = {
            {x, y, srcZ, 1}, {-2 * W - x, y, srcZ, .66f}, {2 * W - x, y, srcZ, .66f},
            {x, 2 * Back - y, srcZ, .62f}, {x, y, -srcZ, .3f}, {x, y, 2 * Top - srcZ, .5f},
            {-2 * W - x, 2 * Back - y, srcZ, .42f}, {2 * W - x, 2 * Back - y, srcZ, .42f}};
        const float ref = std::sqrt(x * x + y * y + (srcZ - micZ) * (srcZ - micZ));
        const float axis = 55.f * 3.14159265f / 180.f, half = .085f, c = 343.f;
        for (int i = 0; i < 8; ++i) {
            const auto& p = im[i];
            const float dz = p.z - micZ;
            auto ear = [&](float ex, float sign, float& d, float& g) {
                const float dx = p.x - ex, r = std::sqrt(dx * dx + p.y * p.y + dz * dz);
                const float hor = std::cos(std::atan2(dx, p.y) - sign * axis) * std::sqrt(dx * dx + p.y * p.y) / r;
                d = clamp((r - ref + .2f) / c * float(sr), 0.f, float(Size - 3));
                g = p.g * (ref / r) * (.5f + .5f * hor) / .787f;
            };
            ear(-half, -1, taps[i].dl, taps[i].gl);
            ear(half, 1, taps[i].dr, taps[i].gr);
        }
    }
    float read(float d) const {
        const int i = int(d); const float f = d - i;
        return buf[(w - i) & (Size - 1)] * (1 - f) + buf[(w - i - 1) & (Size - 1)] * f;
    }
    void process(const float* in, float* l, float* r, int n, float g, float direct = 1, float walls = 1) {
        for (int s = 0; s < n; ++s) {
            w = (w + 1) & (Size - 1);
            buf[w] = in[s] * g;
            l[s] += read(taps[0].dl) * taps[0].gl * direct;
            r[s] += read(taps[0].dr) * taps[0].gr * direct;
            float el = 0, er = 0;
            for (int i = 1; i < 8; ++i) { el += read(taps[i].dl) * taps[i].gl; er += read(taps[i].dr) * taps[i].gr; }
            ll += .42f * (el - ll); lr += .42f * (er - lr);   // walls absorb treble
            l[s] += ll * walls; r[s] += lr * walls;
        }
    }
};

struct Hall {
    static constexpr int Lines = 16;
    std::array<std::vector<float>, Lines> d;
    std::array<int, Lines> pos{};
    std::array<float, Lines> gain{}, low{};
    struct Diffuser { std::vector<float> b; int p = 0; };
    std::array<Diffuser, 6> diff;
    std::vector<float> pre;
    int pp = 0;
    float cut = 0, hpl = 0, hpr = 0;

    void prepare(double sr, float seconds) {
        static const int len[Lines] = {1123, 1277, 1429, 1583, 1741, 1901, 2069, 2237, 2399, 2579, 2749, 2927, 3109, 3299, 3491, 3697};
        for (int i = 0; i < Lines; ++i) {
            const int n = int(len[i] * sr / 48000.0);
            d[i].assign(n, 0.f); pos[i] = 0; low[i] = 0;
            gain[i] = float(std::pow(10.0, -3.0 * n / (seconds * sr)));
        }
        static const int ap[6] = {211, 347, 557, 229, 367, 541};
        for (int i = 0; i < 6; ++i) { diff[i].b.assign(int(ap[i] * sr / 48000.0), 0.f); diff[i].p = 0; }
        pre.assign(2 * int(.018 * sr), 0.f); pp = 0;
        cut = float(1 - std::exp(-2 * 3.14159265 * 5200 / sr));
        hpl = hpr = 0;
    }
    float diffuse(Diffuser& a, float x) {
        float y = a.b[a.p], v = x + y * -.62f;
        a.b[a.p] = v; if (++a.p == int(a.b.size())) a.p = 0;
        return y + v * .62f;
    }
    void process(const float* inL, const float* inR, float* l, float* r, int n, float sr) {
        const float hk = 6.2832f * 130.f / sr;
        for (int s = 0; s < n; ++s) {
            float a = pre[pp], b = pre[pp + 1];
            pre[pp] = inL[s]; pre[pp + 1] = inR[s];
            pp += 2; if (pp >= int(pre.size())) pp = 0;
            hpl += hk * (a - hpl); a -= hpl;             // keep the bass clear
            hpr += hk * (b - hpr); b -= hpr;
            for (int i = 0; i < 3; ++i) { a = diffuse(diff[i], a); b = diffuse(diff[i + 3], b); }
            float v[Lines];
            for (int i = 0; i < Lines; ++i) {
                const float x = d[i][pos[i]] * gain[i];
                low[i] += cut * (x - low[i]);
                v[i] = low[i];
            }
            float ol = 0, orr = 0;
            for (int i = 0; i < Lines; i += 4) { ol += v[i] - v[i + 2]; orr += v[i + 1] - v[i + 3]; }
            l[s] += ol * .35f; r[s] += orr * .35f;
            for (int h = 1; h < Lines; h *= 2)
                for (int i = 0; i < Lines; i += h * 2)
                    for (int j = i; j < i + h; ++j) { float p = v[j], q = v[j + h]; v[j] = p + q; v[j + h] = p - q; }
            for (int i = 0; i < Lines; ++i) {
                d[i][pos[i]] = v[i] * .25f + ((i & 1) ? b : a) * ((i & 4) ? -.35f : .35f);
                if (++pos[i] == int(d[i].size())) pos[i] = 0;
            }
        }
    }
};

// ---------------------------------------------------------------------------
class Engine {
    AcousticBank bank;
    static constexpr int Struck = 96, Sustained = 48;
    std::vector<StruckVoice> struck = std::vector<StruckVoice>(Struck);
    std::vector<SustainVoice> sung = std::vector<SustainVoice>(Sustained);
    std::array<Channel, 16> ch;
    std::array<std::array<Place, 2>, 16> place;
    std::array<int, 16> placed{};
    Hall hall;
    double sr = 48000;
    uint64_t clock = 0;
    Rng rng;
    float limit = 1, hallQuiet = 99;

    // Strings that nobody struck, answering through the lifted dampers.
    static constexpr int Sym = 176;
    struct Soundboard {
        alignas(32) float re[Sym]{}, im[Sym]{}, sc[Sym]{}, ss[Sym]{}, sg[Sym]{};
        std::array<uint8_t, 88> open{};
        float level = 0;
    };
    std::array<Soundboard, 16> boards;
    alignas(32) float sa[Sym], sb[Sym];
    float symR[Sym], symI[Sym];

    float hz(const Channel& c, float note) const { return c.a4 * std::pow(2.f, (note - 69.f + c.bend + c.detune * .01f) / 12.f); }

    void updateSympathetic(int c) {
        auto& board = boards[c];
        std::array<uint8_t, 88> lifted{};
        if (ch[c].pedal > .5f) lifted.fill(1);
        else {
            std::fill(lifted.begin()+69, lifted.end(), 1);
            for (auto& v : struck)
                if (v.on && v.ch == c && v.key >= 21 && v.key <= 108 && (v.held || v.sostenuto))
                    lifted[v.key-21] = 1;
        }
        for (int k = 0; k < 88; ++k) {
            if (board.open[k] == lifted[k]) continue;
            board.open[k] = lifted[k];
            for (int p = 0; p < 2; ++p) {
                const int i = k * 2 + p;
                const float tau = lifted[k] ? 1.5f * std::pow(2.f, -k / 26.f) : .045f;
                const float g = float(std::exp(-1.0 / (tau * sr)));
                board.sc[i] = symR[i] * g; board.ss[i] = symI[i] * g;
                board.sg[i] = lifted[k] ? (1 - g) * 2.f : 0.f;
            }
        }
    }

    float damperFor(const StruckVoice& v) const {
        if (!v.damped || v.held || v.sostenuto) return 0;
        const float p = ch[v.ch].pedal;             // half pedal lets the dampers brush the strings
        return 1.f - clamp((p - .2f) / .45f, 0.f, 1.f);
    }

    StruckVoice& freeStruck() {
        StruckVoice* best = nullptr; float score = 1e9f;
        for (auto& v : struck) {
            if (!v.on) return v;
            const float s = v.level * (v.held ? 4.f : 1.f) + (v.attack < 1 ? 10.f : 0.f);
            if (s < score) { score = s; best = &v; }
        }
        return *best;
    }

    void strike(int c, int key, float vel) {
        auto& C = ch[c];
        const auto& P = C.drums ? drumPatch(key) : struckPatch(C.program);
        for (auto& v : struck) if (v.on && v.ch == c && v.key == key && !v.ghost) {
            // The hammer lands on a moving string and mostly replaces its motion.
            v.held = v.sostenuto = false; v.ghost = true;
            for (int i = 0; i < v.modes; ++i) v.damp[i] = std::min(v.damp[i], float(std::exp(-1.0 / (.06 * sr))));
            v.applied = -1; v.setDamping(1);
        }
        auto& v = freeStruck();
        const float human = C.human;
        vel = clamp(vel * std::pow(2.f, C.shift * .21f), .02f, 1.3f);
        vel *= 1 + .018f * human * rng.normal();
        const bool piano = P.kind == Kind::Piano;
        v.acoustic = {};
        if (piano && C.program <= 2 && key >= 21 && key <= 108) {
            const float touch = vel * 127.f * (1 - .27f * C.una) + (C.program == 1 ? 11.f : 0.f) + 24.f * C.tone[Channel::Hammer];
            const int layer = touch < 74 ? 0 : 1;
            auto& sound = v.acoustic;
            sound.lo.start(bank.find(0,layer,key),key,sr);
            sound.hi.start(bank.find(0,layer+1,key),key,sr);
            if (sound.active()) {
                sound.blend = clamp((touch - (layer ? 79.f : 43.f)) / 26.f, 0.f, 1.f);
                sound.level = .104f * std::pow(vel,1.83f) * (1 - .32f * C.una)
                    * dbGain(-.88f * std::max(0,key-60)/12.f + .28f * human * rng.normal() - 1.7f * std::abs(C.tone[Channel::Hammer]));
                sound.pitch = 1.f + .00022f * human * rng.normal();
                v.releaseRate = float(1 / (sr * (.023 + .046 * std::exp2((60.-key)/28.))));
                v.key = key; v.ch = c; v.age = ++clock; v.modes = 0;
                v.on = v.held = true; v.sostenuto = v.ghost = false;
                v.damped = key <= 89; v.level = sound.level; v.attack = 1;
                v.time = v.lent = 0;
                C.key = std::max(C.key, .25f + vel);
                updateSympathetic(c);
                return;
            }
        }
        const float note = C.drums ? P.fixed : float(key);
        float stretch = 0;
        if (piano) stretch = key > 72 ? 12.f * std::pow((key - 72) / 36.f, 2.f) : key < 48 ? -12.f * std::pow((48 - key) / 27.f, 2.f) : 0.f;
        const float f0 = hz(C, note + stretch * .01f);
        const float B = P.inharm * (std::exp(.0926f * note - 13.64f) + std::exp(-.0847f * note - 5.82f));
        const float una = 1 - .3f * C.una;
        const float reg = std::pow(f0 / 262.f, .42f);
        const float fc = P.bright * reg * (1 + P.brightVel * std::pow(vel, 1.55f)) * una * (1 + .03f * human * rng.normal());
        const float sigma0 = P.decay * std::pow(2.f, (note - 60) / P.decayKey);
        const float centre = clamp((key - 62) / 44.f, -1.f, 1.f) * P.width;
        int m = 0; float energy = 0;
        auto add = [&](float f, float a, float sigma, float ph, int n) {
            if (m >= MaxModes || f > .44f * sr || f < 12) return;
            const float w = float(6.283185307 * f / sr), g = float(std::exp(-sigma / sr));
            v.baseR[m] = g * std::cos(w); v.baseI[m] = g * std::sin(w);
            v.re[m] = std::cos(ph); v.im[m] = std::sin(ph);
            const float pan = clamp(centre + P.width * .45f * keyed(key, n + 300), -1.f, 1.f);
            const float th = (pan + 1) * .7853982f;
            v.wa[m] = a * std::cos(th); v.wb[m] = a * std::sin(th);
            const float tau = P.release * std::pow(2.f, -(note - 60) / 40.f) / (1 + f / 2600.f) + .012f;
            v.damp[m] = float(std::exp(-1.0 / (tau * sr)));
            energy += a * a; ++m;
        };
        const int count = P.ratios ? P.ratioCount : std::min(P.partials, int(15000.f / f0) + 1);
        for (int h = 1; h <= count; ++h) {
            const float ratio = P.ratios ? P.ratios[h - 1].ratio : h * std::sqrt((1 + B * h * h) / (1 + B));
            const float f = f0 * ratio;
            float a = P.ratios ? P.ratios[h - 1].gain : std::pow(float(h), -P.slope);
            if (!P.ratios) a *= .14f + .86f * std::abs(std::sin(3.14159265f * h * P.position));
            if (P.oddOnly && h % 2 == 0) a *= .18f;
            const float q = f / fc;
            a *= std::pow(1 + q * q, -P.roll);
            if (piano) a *= f * f / (f * f + 85.f * 85.f) * dbGain(2.3f * keyed(key, h));
            const float sigma = P.ratios ? sigma0 * P.ratios[h - 1].damp : sigma0 + P.loss * f * f;
            if (piano && h <= 26) {
                // Paired strings trade energy: a prompt sound, then a slow singing one.
                const float split = (.00022f + .00012f * keyed(key, h + 90)) * (key < 32 ? .35f : 1.f);
                add(f, a * .74f, sigma * 1.75f, 0, h);
                add(f * (1 + split), a * (una < 1 ? .4f : .28f), sigma * .5f, 0, h + 100);
            } else add(f, a, sigma * (piano ? 1.2f : 1.f), P.ratios ? rng.uni() * .4f : 0.f, h);
        }
        const float norm = 1.f / std::sqrt(std::max(energy, 1e-9f));
        const float loud = .34f * P.gain * std::pow(vel, P.curve) * una * dbGain(P.tilt * (note - 60) / 12.f) * dbGain(.45f * human * rng.normal());
        for (int i = 0; i < m; ++i) { v.wa[i] *= norm * loud; v.wb[i] *= norm * loud; }
        if (piano) for (int i = 0; i < 9; ++i) {
            // Key bed and soundboard thump.
            const float f = 70.f * std::pow(1.52f, float(i)) * (1 + .06f * keyed(key, i + 500));
            const float before = energy;
            add(f, P.knock * loud * (.4f + vel) / (1 + i * .4f), 38.f + 14.f * i, rng.uni() * 6.28f, i + 520);
            energy = before;
        }
        while (m % 8) { v.baseR[m] = v.baseI[m] = v.re[m] = v.im[m] = v.wa[m] = v.wb[m] = 0; v.damp[m] = 1; ++m; }
        v.modes = m; v.key = key; v.ch = c; v.age = ++clock;
        v.on = v.held = true; v.sustained = v.sostenuto = v.ghost = false;
        v.damped = P.dampers && !(piano && key > 89);
        v.applied = -1; v.setDamping(0);
        v.time = v.lent = 0;
        const float contact = P.attack * std::pow(2.f, -(note - 60) / 36.f) * (1.7f - vel);
        v.attack = 0; v.step = float(1.0 / (std::max(.0004f, contact) * sr));
        v.noise = P.noise * loud * (.35f + vel); v.noiseDecay = float(std::exp(-1.0 / (P.noiseTime * sr)));
        v.nk = clamp(6.2832f * P.noiseHi / float(sr), 0.f, .95f); v.hk = clamp(6.2832f * P.noiseLo / float(sr), 0.f, .9f);
        v.nlp = v.nhp = 0;
        const float th = (centre + 1) * .7853982f;
        v.na = std::cos(th); v.nb = std::sin(th);
        v.level = loud;
        if (!P.dampers) v.held = false;
        if (piano) updateSympathetic(c);
    }

    // Pull sustained notes toward pure intervals above whatever else is sounding.
    float intonation(int c, int key) const {
        static const float just[12] = {0, 12, 4, 16, -14, -2, -10, 2, 14, -16, -4, -12};
        int bass = 128;
        for (auto& v : sung) if (v.on && v.held && v.key < bass) bass = v.key;
        for (auto& v : struck) if (v.on && v.held && !ch[v.ch].drums) return 0;   // a piano fixes the tuning
        return bass >= key ? 0.f : just[(key - bass) % 12] * .5f;
    }

    void sing(int c, int key, float vel) {
        auto& C = ch[c];
        const auto& P = sustainPatch(C.program);
        int patch = C.program;
        if (patch == 48 || patch == 49) patch = key < 36 ? 43 : key < 52 ? 42 : key < 58 ? 41 : 48;
        // An explicit section size uses the individual-player model.
        const Sample* soft = C.unisons > 1 ? nullptr : bank.find(patch,0,key);
        const Sample* loud = C.unisons > 1 ? nullptr : bank.find(patch,1,key);
        bool join = false;
        if (C.legato || C.portamento) {
            SustainVoice* from = nullptr;
            for (auto& v : sung)
                if (v.on && v.held && v.ch == c && v.patch == C.program && v.time > .05f && v.key != key && std::abs(v.key - key) <= 14
                    && (!from || std::abs(v.key - key) < std::abs(from->key - key))) from = &v;
            if (from && (soft || loud) && !C.portamento) {
                // Overlap a new bow or breath with the outgoing note, skipping its attack.
                from->held = false; from->joined = true; join = true;
            } else if (from) {
                auto& v = *from;
                const float span = float(std::abs(v.key - key));
                v.key = key; v.target = float(key); v.tune = intonation(c, key);
                v.glide = C.portamento ? .16f + .012f * span : P.glide + .0015f * span;
                v.velocity = vel; v.sinceLegato = 0; v.dip = P.bowed ? .16f : .1f;
                v.age = ++clock;
                return;
            }
        }
        SustainVoice* use = nullptr;
        for (auto& v : sung) if (!v.on) { use = &v; break; }
        if (!use) use = &*std::min_element(sung.begin(), sung.end(), [](auto& a, auto& b) { return a.level * (a.held ? 4 : 1) < b.level * (b.held ? 4 : 1); });
        auto& v = *use;
        v = SustainVoice{};
        v.players = std::max(1, std::min(MaxPlayers, C.unisons ? C.unisons : P.players));
        v.lanes = v.players > 8 ? 16 : 8;
        v.key = key; v.ch = c; v.patch = C.program; v.age = ++clock;
        v.pitch = v.target = float(key); v.tune = intonation(c, key);
        v.velocity = vel; v.on = v.held = true;
        if (soft || loud) {
            const float start = join ? .22f : 0.f;
            v.acoustic.lo.start(soft,key,sr,start);
            v.acoustic.hi.start(loud,key,sr,start);
            v.acoustic.pitch = float(key);
            v.joined = join;
        }
        v.accent = std::max(0.f, vel - .82f) * 1.6f;
        v.attack = P.attack * (1.5f - vel) * (key < 48 ? 1.3f : 1.f);
        const float human = C.human, crowd = v.players > 1 ? 1.f : .35f;
        for (int i = 0; i < MaxPlayers; ++i) {
            const bool real = i < v.players;
            const float ph = rng.uni() * 6.2832f;
            v.zr[i] = std::cos(ph); v.zi[i] = std::sin(ph);
            v.cents[i] = P.detune * human * crowd * rng.normal();
            v.drift[i] = 0;
            v.vphase[i] = rng.uni(); v.vrate[i] = 1 + .09f * human * rng.normal(); v.vdepth[i] = 1 + .25f * human * rng.normal();
            v.entry[i] = i ? P.spread * human * rng.uni() : 0.f;
            v.env[i] = 0;
            v.weight[i] = real ? (1 + .12f * human * rng.bi()) / std::sqrt(float(v.players)) : 0.f;
            const float seat = v.players > 1 ? 2.f * i / (v.players - 1) - 1 : 0.f;
            const float th = (seat * .8f + 1) * .7853982f;
            v.ga[i] = std::cos(th); v.gb[i] = std::sin(th);
        }
    }

    void render(SustainVoice& v, float* a, float* b, int n) {
        auto& C = ch[v.ch];
        const auto& P = sustainPatch(v.patch);
        const float dt = float(n / sr);
        v.time += dt; v.sinceLegato += dt;
        float d = C.dynSmooth >= 0 ? C.dynSmooth : v.velocity;
        d = clamp(d + C.shift * .106f, .02f, 1.f) + v.accent * std::exp(-v.time * 7.f);
        const float maxStep = v.glide > 0 ? 1 - std::exp(-dt / (v.glide * .33f)) : 1.f;
        v.pitch += (v.target - v.pitch) * maxStep;
        if (v.acoustic.active()) {
            auto& sound = v.acoustic;
            const float dd = clamp(d, .01f, 1.1f);
            const float tau = v.held ? (v.joined ? .018f : .009f) : (v.joined ? .032f : P.release*.39f);
            v.env[0] += ((v.held ? 1.f : 0.f) - v.env[0]) * (1 - std::exp(-dt / tau));
            v.vphase[0] += dt * P.vibRate * C.vibRate * v.vrate[0];
            if (v.vphase[0] >= 1) v.vphase[0] -= 1;
            // The string recordings already contain bow vibrato.
            const float depth = P.vibCents * (P.bowed && v.patch != 43 ? .16f : .85f);
            const float vib = depth * C.vibDepth * clamp((v.time - P.vibDelay)/.5f,0,1) * std::sin(6.2831853f*v.vphase[0]);
            const float ratio = C.a4 / 440.f * std::exp2((v.pitch - sound.pitch + C.bend +
                (v.tune + C.detune + v.cents[0] + vib)*.01f)/12.f);
            const float loud = (P.bowed ? .079f : .071f) * dbGain(-30.f * (1-dd));
            v.level = loud * v.env[0];
            sound.mix(a,b,n,ratio,v.level,clamp((dd-.34f)/.46f,0.f,1.f));
            if (!v.held && v.env[0] < 2e-4f) v.on = false;
            return;
        }
        const float f0 = hz(C, v.pitch + v.tune * .01f);
        const int H = std::max(1, std::min(MaxHarmonics, int(std::min(13500.f, .42f * float(sr)) / f0)));

        // Spectrum follows the dynamic, so ff is brighter as well as louder.
        const float dd = clamp(d, 0.f, 1.25f), slope = P.slopeSoft + (P.slopeLoud - P.slopeSoft) * dd;
        const float loud = P.gain * dbGain(-P.range * (1 - dd));
        float e = 0;
        for (int h = 1; h <= MaxHarmonics; ++h) {
            if (h > H) { v.next[h - 1] = 0; continue; }
            const float f = f0 * h;
            float g = slope * std::log2(float(h));
            for (const auto& q : P.formants) if (q.gain != 0) { const float u = (f - q.hz) / q.width; g += q.gain / (1 + u * u); }
            if (P.cut > 0) g -= 12.f * std::max(0.f, std::log2(f / (P.cut * (.45f + dd))));
            float x = dbGain(g);
            if (h % 2 == 0) x *= P.even;
            v.next[h - 1] = x; e += x * x;
        }
        const float dip = 1 - v.dip * std::exp(-std::pow((v.sinceLegato - .03f) / .035f, 2.f));
        const float norm = loud * dip / std::sqrt(std::max(e, 1e-9f));
        for (int h = 0; h < MaxHarmonics; ++h) { v.next[h] *= norm; if (v.first) v.amp[h] = v.next[h]; }
        v.first = false;

        const float fade = clamp((std::min(v.time, v.sinceLegato + .25f) - P.vibDelay) / .45f, 0.f, 1.f);
        const float depth = P.vibCents * C.vibDepth * fade * (.65f + .5f * dd);
        float peak = 0;
        for (int i = 0; i < v.lanes; ++i) {
            v.vphase[i] += dt * P.vibRate * C.vibRate * v.vrate[i];
            if (v.vphase[i] >= 1) v.vphase[i] -= 1;
            v.drift[i] += (-v.drift[i] * 1.6f * dt) + std::sqrt(dt) * P.wander * C.human * rng.normal();
            const float s = std::sin(6.2832f * v.vphase[i]);
            const float cents = v.cents[i] + v.drift[i] + depth * v.vdepth[i] * s;
            const float w = float(6.283185307 / sr) * f0 * std::pow(2.f, cents / 1200.f);
            v.rr[i] = std::cos(w); v.ri[i] = std::sin(w);
            const float m = 1.f / std::sqrt(v.zr[i] * v.zr[i] + v.zi[i] * v.zi[i]);
            v.zr[i] *= m; v.zi[i] *= m;
            const bool gate = v.held && v.time >= v.entry[i];
            const float tau = v.held ? std::max(.004f, v.attack * .4f) : P.release * .4f;
            v.env[i] += ((gate ? 1.f : v.held ? 0.f : 0.f) - v.env[i]) * (1 - std::exp(-dt / tau));
            const float am = 1 + P.vibAm * C.vibDepth * fade * s;
            const float g = v.env[i] * v.weight[i] * am;
            peak = std::max(peak, v.env[i]);
            const float ta = g * v.ga[i], tb = g * v.gb[i];
            v.da[i] = (ta - v.ea[i]) / n; v.db[i] = (tb - v.eb[i]) / n;
        }
        float dh[MaxHarmonics];
        for (int h = 0; h < H; ++h) dh[h] = (v.next[h] - v.amp[h]) / n;
        const float nk = clamp(6.2832f * P.noiseHz / float(sr), 0.f, .7f);
        const int L = v.lanes;
        for (int s = 0; s < n; ++s) {
            alignas(32) float out[MaxPlayers];
            for (int h = 0; h < H; ++h) v.amp[h] += dh[h];
            for (int i = 0; i < L; i += 8) {
                const __m256 r = _mm256_load_ps(v.zr + i), m = _mm256_load_ps(v.zi + i), c = _mm256_load_ps(v.rr + i), q = _mm256_load_ps(v.ri + i);
                const __m256 zr = _mm256_fmsub_ps(r, c, _mm256_mul_ps(m, q)), zi = _mm256_fmadd_ps(r, q, _mm256_mul_ps(m, c));
                _mm256_store_ps(v.zr + i, zr); _mm256_store_ps(v.zi + i, zi);
                __m256 wr = zr, wi = zi, acc = _mm256_setzero_ps();
                for (int h = 0; h < H; ++h) {
                    acc = _mm256_fmadd_ps(_mm256_set1_ps(v.amp[h]), wi, acc);
                    const __m256 t = _mm256_fmsub_ps(wr, zr, _mm256_mul_ps(wi, zi));
                    wi = _mm256_fmadd_ps(wr, zi, _mm256_mul_ps(wi, zr)); wr = t;
                }
                _mm256_store_ps(out + i, acc);
            }
            // Bow and breath noise breathes with the waveform instead of sitting on top of it.
            const float white = rng.bi();
            v.nl += nk * (white - v.nl); v.nh += nk * .35f * (v.nl - v.nh);
            const float air = (v.nl - v.nh) * P.noise * loud * peak;
            float x = 0, y = 0;
            for (int i = 0; i < L; ++i) {
                v.ea[i] += v.da[i]; v.eb[i] += v.db[i];
                x += out[i] * v.ea[i]; y += out[i] * v.eb[i];
            }
            a[s] += x + air * .7f; b[s] += y + air * .7f;
        }
        for (int h = H; h < MaxHarmonics; ++h) v.amp[h] = v.next[h];
        v.level = peak * loud;
        if (!v.held && peak < 2e-4f) v.on = false;
    }

    void chunk(float* l, float* r, int n) {
        alignas(32) float a[MaxChunk], b[MaxChunk], sendL[MaxChunk] = {}, sendR[MaxChunk] = {};
        std::fill(l, l + n, 0.f); std::fill(r, r + n, 0.f);
        const float dt = float(n / sr);
        for (int c = 0; c < 16; ++c) {
            auto& C = ch[c];
            if (!C.active) continue;
            std::fill(a, a + n, 0.f); std::fill(b, b + n, 0.f);
            C.settle(dt);
            if (C.dyn >= 0) C.dynSmooth = C.dynSmooth < 0 ? C.dyn : C.dynSmooth + (C.dyn - C.dynSmooth) * (1 - std::exp(-dt / .035f));
            bool busy = false;
            for (auto& v : struck) if (v.on && v.ch == c) {
                if (v.acoustic.active()) {
                    auto& sound = v.acoustic;
                    const float damp = v.ghost ? 1.f : damperFor(v);
                    if (damp > 0) sound.level *= std::exp(-n * damp * damp * v.releaseRate * std::exp2(-2.f * C.tone[Channel::Release]));
                    if (const float s = C.tone[Channel::Sustain]; s != 0) {
                        // Treble strings die sooner, so they are given or robbed of more. A string cannot gain more than it had.
                        float db = s * dt * (s > 0 ? 3.2f : 9.f) * std::exp2((v.key - 60) / 30.f);
                        if (s > 0) db = std::min(db, 14.f - v.lent);
                        v.lent += db; sound.level *= dbGain(db);
                    }
                    float hit = 1;
                    if (const float h = C.tone[Channel::Hammer]; h != 0 && v.time < .25f)
                        hit = h < 0 ? 1 + h * .82f * std::exp(-v.time / .016f) : 1 + h * .75f * std::exp(-v.time / .022f);
                    v.time += dt;
                    const float ratio = C.a4/440.f * std::exp2((C.bend + C.detune*.01f)/12.f);
                    sound.mix(a,b,n,ratio * sound.pitch,sound.level * hit,sound.blend);
                    v.level = sound.level;
                    v.on = sound.active() && v.level > 1e-6f;
                } else {
                    if (!v.ghost) v.setDamping(damperFor(v));
                    v.render(a, b, n, rng);
                }
                busy = true;
            }
            for (auto& v : sung) if (v.on && v.ch == c) { render(v, a, b, n); busy = true; }
            if (C.tone[Channel::Noise] > 0) mechanics(C, a, b, n);
            if (!C.drums && struckPatch(C.program).kind == Kind::Piano && !isSustained(C.program)) {
                if (busy || boards[c].level > 1e-6f) { sympathetic(boards[c], a, b, n, C.tone[Channel::Sympathy]); busy = busy || boards[c].level > 1e-6f; }
            }
            C.quiet = busy ? 0 : C.quiet + dt;
            if (C.quiet > .4f) { C.active = false; continue; }
            if (placed[c] != C.program + (C.drums ? 1000 : 0)) seat(c);
            const float g = C.volume * C.expression;
            alignas(32) float dl[MaxChunk] = {}, dr[MaxChunk] = {};
            const float* T = C.tone;
            if (T[Channel::Bright] != 0) {
                const float k = clamp(6.2832f * 1900.f / float(sr), 0.f, .9f), up = dbGain(T[Channel::Bright] * (T[Channel::Bright] > 0 ? 8.f : 13.f)) - 1;
                for (int s = 0; s < n; ++s) {
                    C.shelfL += k * (a[s] - C.shelfL); a[s] += up * (a[s] - C.shelfL);
                    C.shelfR += k * (b[s] - C.shelfR); b[s] += up * (b[s] - C.shelfR);
                }
            }
            // Moving the microphones back trades the strings for the walls and the hall.
            const float far = T[Channel::Distance], direct = far == 0 ? 1.f : dbGain(far > 0 ? -7.f * far : -2.f * far);
            const float walls = (T[Channel::Room] == 0 ? 1.f : T[Channel::Room] < 0 ? 1 + T[Channel::Room] : 1 + 1.5f * T[Channel::Room])
                * (far == 0 ? 1.f : dbGain(far > 0 ? 3.f * far : 10.f * far));
            const float send = C.reverb * (far == 0 ? 1.f : dbGain(far > 0 ? 9.f * far : 14.f * far));
            place[c][0].process(a, dl, dr, n, g, direct, walls);
            place[c][1].process(b, dl, dr, n, g, direct, walls);
            if (const float w = T[Channel::Width]; w != 0) {
                const float side = w < 0 ? 1 + w : 1 + 1.4f * w;
                for (int s = 0; s < n; ++s) { const float m = .5f * (dl[s] + dr[s]), d = .5f * (dl[s] - dr[s]) * side; dl[s] = m + d; dr[s] = m - d; }
            }
            for (int s = 0; s < n; ++s) {
                l[s] += dl[s]; r[s] += dr[s];
                sendL[s] += dl[s] * send; sendR[s] += dr[s] * send;
            }
            hallQuiet = 0;
        }
        if (hallQuiet < 6) { hall.process(sendL, sendR, l, r, n, float(sr)); hallQuiet += dt; }
        const float rel = float(1 - std::exp(-1.0 / (.18 * sr)));
        for (int s = 0; s < n; ++s) {
            const float p = std::max(std::abs(l[s]), std::abs(r[s]));
            const float want = p > .9f ? .9f / p : 1.f;
            limit = std::min(want, limit + (1 - limit) * rel);
            l[s] *= limit; r[s] *= limit;
        }
    }

    // Keys landing, dampers falling back, the pedal lifting eighty-eight of them.
    void mechanics(Channel& C, float* a, float* b, int n) {
        const float g = C.tone[Channel::Noise] * .012f, kd = std::exp(-1.f / (.011f * float(sr))), ld = std::exp(-1.f / (.02f * float(sr))), fd = std::exp(-1.f / (.11f * float(sr)));
        const float lk = clamp(6.2832f * 900.f / float(sr), 0.f, .9f), hk = clamp(6.2832f * 170.f / float(sr), 0.f, .9f);
        if (C.key + C.lift + C.foot < 1e-5f) return;
        for (int s = 0; s < n; ++s) {
            const float w = rng.bi();
            C.nlow += lk * (w - C.nlow); C.nhigh += hk * (C.nlow - C.nhigh);
            const float x = g * ((C.nlow - C.nhigh) * (2.6f * C.key + .5f * C.lift) + C.nhigh * (3.f * C.key + 3.4f * C.foot) + .11f * w * C.lift);
            C.key *= kd; C.lift *= ld; C.foot *= fd;
            a[s] += x; b[s] += x * .85f;
        }
    }

    void sympathetic(Soundboard& board, float* a, float* b, int n, float more) {
        const float out = more == 0 ? 1.f : more < 0 ? 1 + more : std::exp2(2.4f * more);
        auto& sr_ = board.re;
        auto& si_ = board.im;
        for (int s = 0; s < n; ++s) {
            const float in = a[s] + b[s];
            float x, y;
            turn(sr_, si_, board.sc, board.ss, sa, sb, Sym, x, y);
            const __m256 q = _mm256_set1_ps(in);
            for (int i = 0; i < Sym; i += 8) _mm256_store_ps(sr_ + i, _mm256_fmadd_ps(q, _mm256_load_ps(board.sg + i), _mm256_load_ps(sr_ + i)));
            a[s] += x * out; b[s] += y * out;
        }
        float e = 0;
        for (int i = 0; i < Sym; ++i) e += sr_[i] * sr_[i] + si_[i] * si_[i];
        board.level = std::sqrt(e);
    }

    void seat(int c) {
        const auto s = ch[c].drums ? Seat{1.5f, 9.5f, .8f} : seatFor(ch[c].program);
        place[c][0].set(s.x - s.half, s.y, sr); place[c][1].set(s.x + s.half, s.y, sr);
        placed[c] = ch[c].program + (ch[c].drums ? 1000 : 0);
    }

public:
    bool loadBank(const std::filesystem::path& path) { return bank.load(path); }
    void prepare(double rate) {
        sr = rate;
        for (auto& v : struck) v.on = false;
        for (auto& v : sung) v.on = false;
        for (int c = 0; c < 16; ++c) { ch[c] = Channel{}; ch[c].drums = c == 9; placed[c] = -1; }
        hall.prepare(sr, 1.9f);
        limit = 1; hallQuiet = 99;
        for (auto& pair : place) for (auto& p : pair) {
            std::fill(p.buf.begin(),p.buf.end(),0.f); p.w = 0; p.ll = p.lr = 0;
        }
        for (int k = 0; k < 88; ++k) for (int p = 0; p < 2; ++p) {
            const int i = k * 2 + p;
            const double w = 6.283185307 * 440.0 * std::pow(2.0, (k - 48) / 12.0) * (p + 1) / sr;
            const bool ok = w < 2.6;
            symR[i] = ok ? float(std::cos(w)) : 0; symI[i] = ok ? float(std::sin(w)) : 0;
            const float th = ((k - 41) / 60.f + 1) * .7853982f, g = (p ? .016f : .026f);
            sa[i] = g * std::cos(th); sb[i] = g * std::sin(th);
        }
        for (int c = 0; c < 16; ++c) {
            boards[c] = Soundboard{};
            boards[c].open.fill(2);
            updateSympathetic(c);
        }
    }
    void seed(uint32_t s) { rng.s = s | 1u; }

    void noteOn(int c, int key, int velocity) {
        if (key < 0 || key > 127) return;
        c &= 15; ch[c].active = true; ch[c].quiet = 0;
        const float v = velocity / 127.f;
        if (!ch[c].drums && isSustained(ch[c].program)) sing(c, key, v); else strike(c, key, v);
    }
    void noteOff(int c, int key) {
        c &= 15;
        bool piano = false;
        for (auto& v : struck) if (v.on && v.held && v.ch == c && v.key == key) { v.held = false; piano = true; }
        for (auto& v : sung) if (v.on && v.held && v.ch == c && v.key == key) v.held = false;
        if (piano) { updateSympathetic(c); ch[c].lift = std::max(ch[c].lift, .6f); }
    }
    void program(int c, int p) { c &= 15; if (!ch[c].drums) ch[c].program = p & 127; }
    void bend(int c, int value) {
        auto& C = ch[c & 15];
        C.wheel = (value - 8192) / 8192.f;
        C.bend = C.bendRange * C.wheel;
    }
    void control(int c, int cc, int value) {
        c &= 15;
        auto& C = ch[c];
        const float x = value / 127.f;
        // NotePerformer's numbering. Zero restores the default for its overrides.
        const float twice = value ? (value - 1) / 63.f : 1.f;
        const float bi = value ? (value - 64) / 63.f : 0.f;
        const float tone = std::max(-1.f, (value - 64) / 63.f);
        switch (cc) {
        case 1: C.dyn = x; break;
        case 100: C.rpnLsb = value; break;
        case 101: C.rpnMsb = value; break;
        case 98: case 99: C.rpnMsb = C.rpnLsb = 127; break;
        case 6:
            if (!C.rpnMsb && !C.rpnLsb) {
                C.bendRange = float(std::min(24, value));
                C.bend = C.bendRange * C.wheel;
            }
            break;
        case 7: C.volume = std::pow(value / 100.f, 1.6f); break;
        case 11: C.expression = std::pow(x, 1.6f); break;
        case 64: {
            const bool was = C.pedal > .5f;
            C.pedal = x;
            if (was != (x > .5f)) { updateSympathetic(c); C.foot = std::max(C.foot, was ? 1.f : .6f); }
            break;
        }
        case 66: for (auto& v : struck) if (v.on && v.ch == c) v.sostenuto = value >= 64 ? v.sostenuto || v.held : false; updateSympathetic(c); break;
        case 67: C.una = value >= 64 ? x : 0.f; break;
        case 68: C.legato = value >= 64; break;
        case 71: C.want[Channel::Sustain] = tone; break;
        case 72: C.want[Channel::Release] = tone; break;
        case 73: C.want[Channel::Hammer] = tone; break;
        case 74: C.want[Channel::Bright] = tone; break;
        case 75: C.want[Channel::Sympathy] = tone; break;
        case 76: C.want[Channel::Noise] = std::max(0.f, tone); break;
        case 77: C.want[Channel::Width] = tone; break;
        case 78: C.want[Channel::Room] = tone; break;
        case 79: C.want[Channel::Distance] = tone; break;
        case 91: C.reverb = x; break;
        case 102: C.detune = value ? float(value - 64) : 0.f; break;
        case 104: C.unisons = std::min(value, MaxPlayers); break;
        case 105: C.vibDepth = twice; break;
        case 106: C.vibRate = twice; break;
        case 109: C.a4 = 440 + bi * 63; break;
        case 110: C.shift = bi * 2; break;
        case 111: C.portamento = value > 0; break;
        case 112: C.human = 1 - x; break;
        case 120: case 123:
            for (auto& v : struck) if (v.ch == c) {
                v.held = v.sostenuto = false;
                if (cc == 120) v.on = false;
            }
            for (auto& v : sung) if (v.ch == c) {
                v.held = false;
                if (cc == 120) v.on = false;
            }
            updateSympathetic(c);
            break;
        case 121: {
            const int program = C.program;
            const bool active = C.active;
            const Channel old = C;
            C = Channel{}; C.drums = c == 9;
            std::copy(old.tone, old.tone + Channel::Tones, C.tone);   // glides back to neutral
 C.active = active; C.program = program;
            for (auto& v : struck) if (v.ch == c) v.sostenuto = false;
            updateSympathetic(c);
            break;
        }
        default: break;
        }
    }
    void render(float* l, float* r, int n) {
        while (n > 0) { const int m = std::min(n, MaxChunk); chunk(l, r, m); l += m; r += m; n -= m; }
    }
    int voices() const { int k = 0; for (auto& v : struck) k += v.on; for (auto& v : sung) k += v.on; return k; }
};
}
