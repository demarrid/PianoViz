#pragma once
// The grand with its recordings evened out and a touch without steps. Chosen with voicing=1 in a Sound. voicing=0 is the piano as before.
//
// The bank holds three strengths of every second key. Fading from one to the other adds two strings that are not in step, so notes
// between two strengths came out weaker, louder or duller than their neighbours. Here one recording sounds at a time, and three gentle
// shelves take it the rest of the way towards the next strength. Voicing.h says how far, and what each recording needs to fit beside
// the keys next to it. It was measured from the bank by Tools/Performance/voice_bank.py.
#include <array>
#include <cmath>
#include <cstdint>
#include "AcousticBank.h"
#include "Voicing.h"

namespace felt {

// Eight neighbours of every point between two samples, weighted by a windowed sinc. 512 points, and a straight line from one to the next.
class Reader {
    static constexpr int Points = 512, Taps = 8;
    alignas(32) float table[Points + 1][16];
    static double bessel(double x) { double s = 1, t = 1; for (int k = 1; k < 30; ++k) { t *= x * x / (4. * k * k); s += t; } return s; }
    Reader() {
        for (int p = 0; p <= Points; ++p) {
            double w[Taps], sum = 0;
            for (int i = 0; i < Taps; ++i) {
                const double x = i - 3 - double(p) / Points, u = x / 4.;
                w[i] = (x == 0 ? 1. : std::sin(3.14159265358979 * x) / (3.14159265358979 * x)) * (std::abs(u) < 1 ? bessel(5. * std::sqrt(1 - u * u)) / bessel(5.) : 0.);
                sum += w[i];
            }
            for (int i = 0; i < Taps; ++i) table[p][2 * i] = table[p][2 * i + 1] = float(w[i] / sum);
        }
    }
public:
    static const Reader& get() { static const Reader r; return r; }
    /** Adds n stereo samples and returns how many there were. The caller stays within [3, frames-5]. */
    int read(const Sample& s, double& pos, double speed, float* l, float* r, int n, float gain) const {
        const int end = s.frames() - 5;
        for (int i = 0; i < n; ++i) {
            if (pos >= end) return i;
            const int at = int(pos);
            const float f = float(pos - at) * Points;
            const int p = int(f);
            const f256 k = all8(f - p), a = load8(table[p]), b = load8(table[p] + 8);
            const f256 wa = madd8(k, msub8(load8(table[p + 1]), all8(1), a), a), wb = madd8(k, msub8(load8(table[p + 1] + 8), all8(1), b), b);
            const int16_t* x = s.pcm.data() + 2 * (at - 3);
            float u, v;
            pairs(madd8(wa, ints8(x), mul8(wb, ints8(x + 8))), u, v);
            l[i] += gain * u; r[i] += gain * v;
            pos += speed;
        }
        return n;
    }
};

// First order, so it bends a spectrum without ringing. What lies well above the corner changes by `db`.
struct Shelf {
    float b0 = 1, b1 = 0, a1 = 0, zl = 0, zr = 0;
    void set(float db, float corner, float sr) {
        const float K = std::tan(3.14159265f * corner / sr), g = std::pow(10.f, db * .05f), d = 1 / (K + 1);
        b0 = (K + g) * d; b1 = (K - g) * d; a1 = (K - 1) * d;
    }
    void process(float* l, float* r, int n) {
        float x = zl, y = zr;
        for (int i = 0; i < n; ++i) {
            const float u = l[i], v = r[i], p = b0 * u + x, q = b0 * v + y;
            x = b1 * u - a1 * p; y = b1 * v - a1 * q; l[i] = p; r[i] = q;
        }
        zl = x; zr = y;
    }
};

struct GrandVoice {
    static constexpr float Corner[3] = {300, 1100, 3500};        // of the shelves in Voicing.h
    static constexpr float Turn = .35f;                          // how far up the next recording takes over
    const Sample* sample = nullptr;
    std::array<double, 3> pos{};                          // the strings of the note. Two of them only when they are out of tune
    int strings = 1;
    Shelf shelf[3];
    float step = 1, level = 0, gain = 0, treble = 0, muffled = 0, set = 0, fade = 0, given = 0;
    bool leaving = false, fresh = true;

    static constexpr float Strength[3] = {43, 74, 105};   // the touch at which each layer was recorded
    /** Softer recordings are used a third of the way up. Taking treble away is cleaner than adding it. */
    static int layerFor(float touch) { return touch < Strength[0] + 31 * Turn ? 0 : touch < Strength[1] + 31 * Turn ? 1 : 2; }

    static float clampShelf(float db) { return std::min(18.f, std::max(-24.f, db)); }
    static float lift(float db, float corner, float f) { const float w = f * f / (corner * corner); return (1 + std::pow(10.f, .1f * db) * w) / (1 + w); }

    void start(const AcousticBank& bank, int key, float touch, float much, float soft, double sr) {
        *this = {};
        const int layer = layerFor(touch);
        sample = bank.find(0, layer, key);
        if (!sample) return;
        const auto& v = sample->voicing;
        const auto& s = bank.step(key);
        const float d = (touch - Strength[layer]) / 31.f;
        float shape[3], was = 1e-9f, is = 1e-9f;
        for (int i = 0; i < 3; ++i) {
            // Beyond the softest and the loudest recording the change goes on, but not as fast.
            const float up = d >= 0 ? layer < 2 ? d / Turn * s.open[layer][i] : -.6f * d / (1 - Turn) * s.close[1][i]
                : layer ? -d / (1 - Turn) * s.close[layer - 1][i] : .6f * d / Turn * s.open[0][i];
            shape[i] = v.shape[i] + (v.frames ? clampShelf(up) : 0.f) - (i + 1) * 1.2f * soft;
            shelf[i].set(shape[i], Corner[i], float(sr));
        }
        treble = set = shape[2];
        // A strike is as loud as the touch says, whatever the shelves did.
        for (int b = 0; b < 7; ++b) {
            float e = std::pow(10.f, .1f * v.band[b]); was += e;
            for (int i = 0; i < 3; ++i) e *= lift(shape[i], Corner[i], voicingBands[b]);
            is += e;
        }
        level = much * std::pow(10.f, v.gain * .05f) * std::sqrt(was / is);
        fade = v.fade;
        step = float(32000. / sr * std::exp2((key - sample->key) / 12. + v.cents / 1200.));
        pos.fill(3);
    }
    /** How loud it is now. Recordings fade by themselves. */
    float loudness() const { return sample ? gain * sample->at(pos[0]) : 0.f; }

    /** ratio: bend and tuning. want: level. apart: how far the strings of the note have drifted, 0 to 1. */
    void render(float* a, float* b, int n, float ratio, float want, float apart, const float (&cents)[2], int count, float sr) {
        if (!sample) return;
        alignas(32) float l[32] = {}, r[32] = {};
        const auto& reader = Reader::get();
        const float wanted = want * sample->trim;
        if (fresh) { gain = wanted; fresh = false; }
        int got;
        if (apart <= 0) { strings = 1; got = reader.read(*sample, pos[0], step * ratio, l, r, n, 1); }
        else {
            if (strings == 1) { pos[1] = pos[2] = pos[0]; strings = 3; }
            const float each = apart / (count + 1), up = 1 + .3f * apart;
            got = reader.read(*sample, pos[0], step * ratio, l, r, n, (1 - each * count) * up);
            for (int i = 0; i < count; ++i) reader.read(*sample, pos[1 + i], step * ratio * std::exp2(cents[i] / 1200.f), l, r, n, each * up);
        }
        if (std::abs(treble - muffled - set) > .1f) shelf[2].set(set = treble - muffled, Corner[2], sr);
        for (auto& s : shelf) s.process(l, r, n);
        const float d = (wanted - gain) / n;
        for (int i = 0; i < n; ++i) { gain += d; a[i] += gain * l[i]; b[i] += gain * r[i]; }
        if (got < n) sample = nullptr;
    }
};
}
