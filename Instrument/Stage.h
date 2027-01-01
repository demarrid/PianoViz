#pragma once
// From the soundboard to the finished recording: lid -> room -> microphones -> recorder. Included by Engine.h.
// At Neutral every stage runs the plain code it always ran, or nothing at all, so the sound stays the same to the last bit.

namespace felt {

// A value that moves in a straight line across each chunk, so that no control can be heard as steps.
struct Glide {
    float now = 0, to = 0;
    void snap(float x) { now = to = x; }
    bool still() const { return now == to; }
    // Returns the change per sample for the next n samples.
    float step(int n, float dt, float tau) {
        if (now == to) return 0;
        float next = now + (to - now) * (1 - std::exp(-dt / tau));
        if (std::abs(to - next) < 1e-5f * (1 + std::abs(to))) next = to;
        const float d = (next - now) / n;
        now = next;
        return d;
    }
};

// Walls, ears and lid as the stage needs them.
struct Spot {
    float size = 1, distance = 4.2f, side = 0, height = 2.6f, spacing = .17f, lid = 2.f / 3;
    bool operator==(const Spot& o) const { return size == o.size && distance == o.distance && side == o.side && height == o.height && spacing == o.spacing && lid == o.lid; }
    bool operator!=(const Spot& o) const { return !(*this == o); }
    bool neutral() const { return *this == Spot{}; }
    // No back row in a practice room: the distance runs out softly where the room does.
    float reach() const {
        const float limit = 16 * size, knee = .7f * limit;
        return distance <= knee ? distance : limit - .3f * limit * std::exp(-(distance - knee) / (.3f * limit));
    }
};

// What leaves the piano in each direction, in decibels for everything and for the treble, with the lid closed, on the short stick,
// on the full stick and off. An open lid is a mirror that faces the audience and a screen to whoever sits behind it.
struct Lid {
    enum { Front, Player, Tail, Behind, Up, Down, Ways };
    struct Db { float all, treble; };
    static Db toward(float lid, int way) {
        static const Db t[4][Ways] = {
            {{-5, -12}, {-4.5f, -11}, {-5, -11}, {-5.5f, -13}, {-7, -15}, {-1, -5}},
            {{-2, -4}, {-2, -4}, {-2.5f, -5.5f}, {-5.5f, -10}, {-4, -9}, {0, -2.5f}},
            {{0, 0}, {-1, -1}, {-1.5f, -3}, {-5, -9}, {-2, -5}, {0, -2}},
            {{-2, -2}, {-1.5f, -1.5f}, {-2, -2.5f}, {-2, -2.5f}, {1.5f, 2}, {0, -2}}};
        const float x = clamp(lid, 0, 1) * 3; const int i = std::min(2, int(x)); const float f = x - i;
        const Db &a = t[i][way], &b = t[i + 1][way];
        return {a.all + (b.all - a.all) * f, a.treble + (b.treble - a.treble) * f};
    }
    static Db around(float lid, float degrees) {
        static const int ring[4] = {Front, Tail, Behind, Player};
        float q = degrees / 90; q -= 4 * std::floor(q / 4);
        const int i = int(q) & 3; const float f = q - std::floor(q), w = f * f * (3 - 2 * f);
        const Db a = toward(lid, ring[i]), b = toward(lid, ring[(i + 1) & 3]);
        return {a.all + (b.all - a.all) * w, a.treble + (b.treble - a.treble) * w};
    }
};

// Each source is placed in the room and heard by two microphones: the direct sound, seven walls and corners, and the lid.
struct Place {
    static constexpr int Size = 16384, Walls = 8, Taps = 9;
    struct Tap { float dl, dr, gl, gr; };
    struct Layout {
        std::array<Tap, Taps> taps{};
        std::array<float, Taps> shelf{};         // treble of each path, as a factor less one
        float hallGain = 1, hallShelf = 0;       // the room hears the whole piano, not only the side that faces the microphones
        bool plain = true;
        float ll = 0, lr = 0, lp[Taps + 1][2]{};
        float direct = 0, walls = 0;             // energies, for even loudness
    };
    std::vector<float> buf = std::vector<float>(Size, 0.f);
    Layout at[2];
    int front = 0;
    float fade = 1, fadeStep = 0;                // from the other layout to this one
    int w = 0;

    void clear() { std::fill(buf.begin(), buf.end(), 0.f); w = 0; fade = 1; for (auto& a : at) { a.ll = a.lr = 0; std::fill(&a.lp[0][0], &a.lp[0][0] + 2 * (Taps + 1), 0.f); } }

    // The usual seat, written exactly as it always was: even a regrouped sum would change the last bit.
    static __declspec(noinline) void usual(std::array<Tap, Taps>& taps, float x, float y, double sr) {
        if (sr == 48000) for (const auto& seat : seatTable) if (std::abs(seat.x - x) < 1e-4f && std::abs(seat.y - y) < 1e-4f) {
            for (int i = 0; i < 8; ++i) taps[i] = {seat.taps[i][0], seat.taps[i][1], seat.taps[i][2], seat.taps[i][3]};
            return;
        }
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
    static void build(Layout& a, float x, float y, const Spot& spot, double sr) {
        const bool usual = spot.neutral();
        const float far = spot.reach(), small = std::min(1.f, spot.size);
        const float W = 9 * spot.size, Top = usual ? 11.f : std::max(2.4f, 11 * spot.size);
        const float micZ = std::min(spot.height, .85f * Top), srcZ = 1.2f;
        float Back = 12.5f;
        if (!usual) {
            // Seats keep their places on the stage while the microphones walk away from it.
            const float turn = spot.side * 3.14159265f / 180;
            // From the player's seat and the hall the bass is on the left. Behind the piano it is on the right.
            const float wide = spot.side >= -90 && spot.side <= 0 ? 1.f : spot.side > 0 ? std::cos(turn) : -std::sin(turn * 2 + 1.5707963f);
            Back = far + 8.3f * spot.size;
            y = std::max(.35f, far + (y - 4.2f) * small + .5f * x * std::sin(turn) * (spot.side > 0 ? 1.f : 0.f));
            x = clamp(x * wide * (spot.size < .5f ? .5f + spot.size : 1.f), -.8f * W, .8f * W);
        }
        struct Image { float x, y, z, g; };
        const Image im[Walls] = {
            {x, y, srcZ, 1}, {-2 * W - x, y, srcZ, .66f}, {2 * W - x, y, srcZ, .66f},
            {x, 2 * Back - y, srcZ, .62f}, {x, y, -srcZ, .3f}, {x, y, 2 * Top - srcZ, .5f},
            {-2 * W - x, 2 * Back - y, srcZ, .42f}, {2 * W - x, 2 * Back - y, srcZ, .42f}};
        const float ref = std::sqrt(x * x + y * y + (srcZ - micZ) * (srcZ - micZ));
        const float axis = 55.f * 3.14159265f / 180.f, half = spot.spacing * .5f, c = 343.f;
        a.direct = a.walls = 0;
        for (int i = 0; i < Walls; ++i) {
            const auto& p = im[i];
            const float dz = p.z - micZ;
            auto ear = [&](float ex, float sign, float& d, float& g) {
                const float dx = p.x - ex, r = std::sqrt(dx * dx + p.y * p.y + dz * dz);
                const float hor = std::cos(std::atan2(dx, p.y) - sign * axis) * std::sqrt(dx * dx + p.y * p.y) / r;
                d = clamp((r - ref + .2f) / c * float(sr), 0.f, float(Size - 3));
                g = p.g * (ref / r) * (.5f + .5f * hor) / .787f;
            };
            ear(-half, -1, a.taps[i].dl, a.taps[i].gl);
            ear(half, 1, a.taps[i].dr, a.taps[i].gr);
        }
        if (usual) Place::usual(a.taps, x, y, sr);
        a.shelf.fill(0); a.taps[8] = {}; a.hallGain = 1; a.hallShelf = 0; a.plain = usual;
        if (!usual) {
            // Nearer than a few metres the two ears of a spaced pair are at clearly different distances. Keep what they hear within reason.
            for (auto& t : a.taps) { t.gl = std::min(t.gl, 2.2f); t.gr = std::min(t.gr, 2.2f); }
            static const float turn[Walls] = {0, -90, 90, 180, 0, 0, -135, 135};
            const float full = 2.f / 3;
            Lid::Db heard{};
            for (int i = 0; i < Walls; ++i) {
                Lid::Db now, was;
                if (i == 4) { now = Lid::toward(spot.lid, Lid::Down); was = Lid::toward(full, Lid::Down); }
                else if (i == 5) { now = Lid::toward(spot.lid, Lid::Up); was = Lid::toward(full, Lid::Up); }
                else { now = Lid::around(spot.lid, spot.side + turn[i]); was = Lid::around(full, turn[i]); }
                Lid::Db d{now.all - was.all, now.treble - was.treble};
                if (i) { d.all = std::min(d.all, 2.f); d.treble = std::min(d.treble, 2.f); }   // these echoes were never dull to begin with
                if (!i) { heard = d; d.treble += far > 4.2f ? -.17f * (far - 4.2f) : .7f * (4.2f - far); }   // air, and nearness
                const float g = dbGain(d.all);
                a.taps[i].gl *= g; a.taps[i].gr *= g; a.shelf[i] = dbGain(d.treble) - 1;
            }
            Lid::Db all{};
            static const float part[Lid::Ways] = {.25f, .15f, .15f, .15f, .2f, .1f};
            for (int k = 0; k < Lid::Ways; ++k) {
                const auto now = Lid::toward(spot.lid, k), was = Lid::toward(full, k);
                all.all += part[k] * (now.all - was.all); all.treble += part[k] * (now.treble - was.treble);
            }
            a.hallGain = dbGain(all.all - heard.all); a.hallShelf = dbGain(all.treble) - 1;
            // A lid that is nearly shut sends the sound round inside the case once more before it gets out.
            const float shut = clamp(1 - spot.lid / full, 0, 1), k = .28f * shut, late = (.0021f - .0012f * shut) * float(sr);
            const float even = 1 / std::sqrt(1 + k * k);
            a.taps[0].gl *= even; a.taps[0].gr *= even;
            a.taps[8] = {std::min(a.taps[0].dl + late, float(Size - 3)), std::min(a.taps[0].dr + late, float(Size - 3)), a.taps[0].gl * k, a.taps[0].gr * k};
            a.shelf[8] = a.shelf[0];
        }
        for (int i = 0; i < Taps; ++i) (i % 8 ? a.walls : a.direct) += .5f * (a.taps[i].gl * a.taps[i].gl + a.taps[i].gr * a.taps[i].gr) * (i % 8 ? .8f : 1.f);
    }
    void home(float x, float y, double sr) {
        auto& a = at[front]; usual(a.taps, x, y, sr);
        a.shelf.fill(0); a.taps[8] = {}; a.hallGain = 1; a.hallShelf = 0; a.plain = true; fade = 1;
    }
    void set(float x, float y, const Spot& spot, double sr) { build(at[front], x, y, spot, sr); fade = 1; }
    bool fading() const { return fade < 1; }
    void move(float x, float y, const Spot& spot, double sr) {
        const Layout& old = at[front]; Layout& next = at[front ^ 1];
        next.ll = old.ll; next.lr = old.lr; std::copy(&old.lp[0][0], &old.lp[0][0] + 2 * (Taps + 1), &next.lp[0][0]);
        build(next, x, y, spot, sr);
        front ^= 1; fade = 0; fadeStep = float(1 / (.045 * sr));
    }
    float read(float d) const {
        const int i = int(d); const float f = d - i;
        return buf[(w - i) & (Size - 1)] * (1 - f) + buf[(w - i - 1) & (Size - 1)] * f;
    }
    bool simple() const { return fade >= 1 && at[front].plain; }

    void process(const float* in, float* l, float* r, int n, float g, float direct, float walls) {
        auto& taps = at[front].taps; float &ll = at[front].ll, &lr = at[front].lr;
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
    // The same with a lid, and with a fade when something moved. hl and hr are what the room hears.
    void process(const float* in, float* l, float* r, float* hl, float* hr, int n, float g, float direct, float walls, float sr) {
        const float k = clamp(6.2832f * 1100.f / sr, 0.f, .9f);
        const auto one = [&](Layout& a, float& x, float& y, float& hx, float& hy) {
            float el = 0, er = 0, dl = 0, dr = 0;
            for (int i = 0; i < Taps; ++i) {
                float p = read(a.taps[i].dl) * a.taps[i].gl, q = read(a.taps[i].dr) * a.taps[i].gr;
                if (!i) {
                    a.lp[Taps][0] += k * (p - a.lp[Taps][0]); a.lp[Taps][1] += k * (q - a.lp[Taps][1]);
                    hx = (p + a.hallShelf * (p - a.lp[Taps][0])) * a.hallGain * direct; hy = (q + a.hallShelf * (q - a.lp[Taps][1])) * a.hallGain * direct;
                }
                a.lp[i][0] += k * (p - a.lp[i][0]); a.lp[i][1] += k * (q - a.lp[i][1]);
                p += a.shelf[i] * (p - a.lp[i][0]); q += a.shelf[i] * (q - a.lp[i][1]);
                if (i % 8) { el += p; er += q; } else { dl += p; dr += q; }
            }
            a.ll += .42f * (el - a.ll); a.lr += .42f * (er - a.lr);
            x = dl * direct + a.ll * walls; y = dr * direct + a.lr * walls;
            hx += a.ll * walls; hy += a.lr * walls;
        };
        for (int s = 0; s < n; ++s) {
            w = (w + 1) & (Size - 1);
            buf[w] = in[s] * g;
            float x, y, hx, hy;
            one(at[front], x, y, hx, hy);
            if (fade < 1) {
                float ox, oy, ohx, ohy;
                one(at[front ^ 1], ox, oy, ohx, ohy);
                fade = std::min(1.f, fade + fadeStep);
                const float f = fade * fade * (3 - 2 * fade);
                x = ox + (x - ox) * f; y = oy + (y - oy) * f; hx = ohx + (hx - ohx) * f; hy = ohy + (hy - ohy) * f;
            }
            l[s] += x; r[s] += y; hl[s] += hx; hr[s] += hy;
        }
    }
};

// The late sound of one room. The size is fixed while it sounds; length, colour and amount may move.
struct Hall {
    static constexpr int Lines = 16;
    static constexpr float Largest = 2.55f;
    std::array<std::vector<float>, Lines> d;
    std::array<int, Lines> pos{}, n{};
    std::array<float, Lines> gain{}, low{}, bass{};
    struct Diffuser { std::vector<float> b; int p = 0; };
    std::array<Diffuser, 6> diff;
    std::vector<float> pre;
    int pp = 0, preN = 0;
    float cut = 0, hpl = 0, hpr = 0, usualCut = 0, size = 1, late = 1, peak = 0;
    Glide seconds, bright, warmth, out, feed;
    float made[3]{};
    double sr = 48000;

    void prepare(double rate) {
        sr = rate;
        for (int i = 0; i < Lines; ++i) d[i].assign(size_t(length(i) * Largest * sr / 48000.0) + 2, 0.f);
        static const int ap[6] = {211, 347, 557, 229, 367, 541};
        for (int i = 0; i < 6; ++i) { diff[i].b.assign(int(ap[i] * sr / 48000.0), 0.f); diff[i].p = 0; }
        pre.assign(2 * (int(.09 * sr) + 1), 0.f);
        usualCut = float(1 - std::exp(-2 * 3.14159265 * 5200 / sr));
        shape(1, 1); tune(1.9f, 0, 0);
        seconds.snap(1.9f); bright.snap(0); warmth.snap(0); out.snap(1); feed.snap(1);
        peak = 0;
    }
    static int length(int i) {
        static const int len[Lines] = {1123, 1277, 1429, 1583, 1741, 1901, 2069, 2237, 2399, 2579, 2749, 2927, 3109, 3299, 3491, 3697};
        return len[i];
    }
    // Only for a hall that is empty.
    void shape(float s, float wait) {
        size = s; late = wait;
        for (int i = 0; i < Lines; ++i) { n[i] = int(length(i) * double(s) * sr / 48000.0 + 1e-6); pos[i] = 0; low[i] = bass[i] = 0; }
        for (auto& a : diff) a.p = 0;
        preN = std::max(1, std::min(int(.09 * sr), int(.018 * sr * double(wait) - 1e-6))); pp = 0; hpl = hpr = 0;
        made[0] = -1;
    }
    // Emptied a line at a time, so that no block has to pay for all of it.
    bool wipe(int step) {
        if (step < Lines) std::fill(d[step].begin(), d[step].end(), 0.f);
        else if (step == Lines) for (auto& a : diff) std::fill(a.b.begin(), a.b.end(), 0.f);
        else { std::fill(pre.begin(), pre.end(), 0.f); return true; }
        return false;
    }
    // How many seconds 4 kHz lasts: bright rooms keep it, and the air of large ones takes it.
    void tune(float t, float tone, float warm) {
        if (made[0] == t && made[1] == tone && made[2] == warm) return;
        made[0] = t; made[1] = tone; made[2] = warm;
        for (int i = 0; i < Lines; ++i) gain[i] = float(std::pow(10.0, -3.0 * n[i] / (t * sr)));
        if (t == 1.9f && tone == 0 && size == 1) { cut = usualCut; return; }
        const double w = 6.283185307 * 4000 / sr, mean = 2350.0 / 48000 * size;
        const double a0 = 1 - usualCut, loss0 = -10 * std::log10((1 - a0) * (1 - a0) / (1 - 2 * a0 * std::cos(w) + a0 * a0));
        const double usual = 60 / (60 / 1.9 + loss0 / (2350.0 / 48000));
        const double top = std::min({usual * std::pow(t / 1.9, .8) * std::exp2(1.1 * tone), .97 * t, 3.2});
        const double loss = std::max(.02, 60 * mean * (1 / top - 1 / t)), K = std::pow(10.0, -loss / 10), b = 1 - K * std::cos(w);
        cut = float(1 - (b - std::sqrt(std::max(0.0, b * b - (1 - K) * (1 - K)))) / (1 - K));
    }
    // How much louder this room is than the usual one for the same sound sent into it.
    float strength(float t) const {
        const auto e = [](double s, double t_) { return 1 / (1 - std::pow(10.0, -6 * 2350.0 / 48000 * s / t_)); };
        return float(std::sqrt(e(size, t) / e(1, 1.9)));
    }
    float diffuse(Diffuser& a, float x) {
        float y = a.b[a.p], v = x + y * -.62f;
        a.b[a.p] = v; if (++a.p == int(a.b.size())) a.p = 0;
        return y + v * .62f;
    }
    bool plain() const { return size == 1 && late == 1 && seconds.still() && bright.still() && warmth.still() && out.still() && feed.still() && seconds.now == 1.9f && bright.now == 0 && warmth.now == 0 && out.now == 1 && feed.now == 1; }

    void process(const float* inL, const float* inR, float* l, float* r, int count) {
        if (plain()) run<true>(inL, inR, l, r, count); else run<false>(inL, inR, l, r, count);
    }
    template<bool Plain> void run(const float* inL, const float* inR, float* l, float* r, int count) {
        const float dt = float(count / sr);
        float f = feed.now, o = out.now, df = 0, dout = 0, wk = 0, more = 0;
        float hk = 6.2832f * 130.f / float(sr);
        if (!Plain) {
            seconds.step(1, dt, .08f); bright.step(1, dt, .08f); warmth.step(1, dt, .08f);
            df = feed.step(count, dt, .05f); dout = out.step(count, dt, .05f);
            hk *= std::exp2(-1.8f * warmth.now);
            wk = 6.2832f * 220.f / float(sr);
            more = warmth.now == 0 ? 0.f : dbGain(60 * 2350.f / 48000 * size / seconds.now * (1 - 1 / (1 + .6f * warmth.now))) - 1;
        }
        tune(seconds.now, bright.now, warmth.now);
        float most = 0;
        for (int s = 0; s < count; ++s) {
            float a = pre[pp], b = pre[pp + 1];
            if (Plain) { pre[pp] = inL[s]; pre[pp + 1] = inR[s]; }
            else { f += df; pre[pp] = inL[s] * f; pre[pp + 1] = inR[s] * f; }
            pp += 2; if (pp >= 2 * preN) pp = 0;
            hpl += hk * (a - hpl); a -= hpl;             // keep the bass clear
            hpr += hk * (b - hpr); b -= hpr;
            for (int i = 0; i < 3; ++i) { a = diffuse(diff[i], a); b = diffuse(diff[i + 3], b); }
            float v[Lines];
            for (int i = 0; i < Lines; ++i) {
                const float x = d[i][pos[i]] * gain[i];
                low[i] += cut * (x - low[i]);
                v[i] = low[i];
            }
            if (!Plain) for (int i = 0; i < Lines; ++i) { bass[i] += wk * (v[i] - bass[i]); v[i] += more * bass[i]; }
            float ol = 0, orr = 0;
            for (int i = 0; i < Lines; i += 4) { ol += v[i] - v[i + 2]; orr += v[i + 1] - v[i + 3]; }
            if (Plain) { l[s] += ol * .35f; r[s] += orr * .35f; }
            else { o += dout; l[s] += ol * .35f * o; r[s] += orr * .35f * o; most = std::max(most, std::abs(ol) + std::abs(orr)); }
            for (int h = 1; h < Lines; h *= 2)
                for (int i = 0; i < Lines; i += h * 2)
                    for (int j = i; j < i + h; ++j) { float p = v[j], q = v[j + h]; v[j] = p + q; v[j + h] = p - q; }
            for (int i = 0; i < Lines; ++i) {
                d[i][pos[i]] = v[i] * .25f + ((i & 1) ? b : a) * ((i & 4) ? -.35f : .35f);
                if (++pos[i] == n[i]) pos[i] = 0;
            }
        }
        peak = most;
    }
};

// Two halls, so that the size of a room can change while it sounds: the new one takes over what is sent, the old one rings out.
struct Halls {
    Hall hall[2];
    int front = 0, washing = -1;                 // -1 clean, otherwise the next part to empty
    bool ringing = false;
    float wantSize = 1, wantLate = 1, quiet = 0;

    void prepare(double sr) { for (auto& h : hall) h.prepare(sr); front = 0; washing = -1; ringing = false; wantSize = wantLate = 1; quiet = 0; }
    void want(float size, float late, float seconds, float tone, float warm, float level, bool now) {
        wantSize = size; wantLate = late;
        auto aim = [&](Hall& h) {
            h.seconds.to = seconds; h.bright.to = tone; h.warmth.to = warm;
            h.out.to = seconds == 1.9f && h.size == 1 && level == 1 ? 1.f : level / h.strength(seconds);
        };
        auto& h = hall[front];
        if (now && (h.size != size || h.late != late)) h.shape(size, late);
        aim(h);
        if (now) { h.seconds.snap(h.seconds.to); h.bright.snap(h.bright.to); h.warmth.snap(h.warmth.to); h.out.snap(h.out.to); h.feed.snap(1); }
        else if ((h.size != size || h.late != late) && !ringing && washing < 0) {
            auto& next = hall[front ^ 1];
            next.shape(size, late); aim(next);
            next.seconds.snap(next.seconds.to); next.bright.snap(next.bright.to); next.warmth.snap(next.warmth.to); next.out.snap(next.out.to);
            next.feed.snap(0); next.feed.to = 1; h.feed.to = 0; h.out.to = h.out.now;
            front ^= 1; ringing = true; quiet = 0;
        }
    }
    void process(const float* inL, const float* inR, float* l, float* r, int n, float dt) {
        hall[front].process(inL, inR, l, r, n);
        if (ringing) {
            auto& old = hall[front ^ 1];
            // Somebody is still moving the walls: let go of the older room sooner.
            if (hall[front].size != wantSize || hall[front].late != wantLate) old.out.to = 0;
            old.process(inL, inR, l, r, n);
            quiet = old.feed.now == 0 && old.peak * old.out.now < 2e-6f ? quiet + dt : 0;
            if (quiet > .12f) { ringing = false; washing = 0; }
        } else if (washing >= 0) washing = hall[front ^ 1].wipe(washing) ? -1 : washing + 1;
    }
};

// Microphone colour, leveller, tape, and the disc. All of it is skipped while every value is at rest.
struct Recorder {
    struct Svf {                                   // stays stable while the cutoff moves
        float a = 0, b = 0;
        float low(float x, float g, float k) { const float v = (x - (k + g) * a - b) / (1 + g * (g + k)), y = g * v + a, z = g * y + b; a = g * v + y; b = g * y + z; return z; }
        float high(float x, float g, float k) { const float v = (x - (k + g) * a - b) / (1 + g * (g + k)), y = g * v + a, z = g * y + b; a = g * v + y; b = g * y + z; return v; }
    };
    static constexpr int Size = 1024;
    std::vector<float> tape = std::vector<float>(2 * Size, 0.f);
    int w = 0;
    float bassL = 0, bassR = 0, airL = 0, airR = 0, env = 0, gain = 1, phase[3]{}, hush = 0, pop = 0;
    float shelfB = 1, shelfA = 1, drive = 0, mono = 0, noise = 0, band = 0;
    Glide waver;
    Svf lp[2][2], hp[2];
    Rng rng;
    bool on = false;

    void prepare() { rng.s = 0x51f15e37u; reset(); }
    void reset() {
        std::fill(tape.begin(), tape.end(), 0.f);
        w = 0; bassL = bassR = airL = airR = env = hush = pop = 0; gain = target = 1; phase[0] = phase[1] = phase[2] = 0;
        shelfB = shelfA = 1; drive = mono = noise = band = 0; waver.snap(0); on = false;
        for (auto& a : lp) for (auto& f : a) f = {};
        for (auto& f : hp) f = {};
    }
    void process(float* l, float* r, int n, float sr, const Made& m, float bassDb, float airDb, bool playing) {
        waver.to = m.flutter;
        const bool want = bassDb != 0 || airDb != 0 || m.noise > 0 || m.flutter > 0 || m.drive > 0 || m.narrow > 0 || m.mono > 0 || m.levelling > 0;
        if (!want && waver.now == 0 && std::abs(gain - 1) < 1e-4f && shelfB == 1 && shelfA == 1 && drive == 0 && mono == 0 && noise == 0 && band == 0) {
            if (on) reset();
            return;
        }
        on = true;
        const float dt = n / sr;
        hush = clamp(hush + (playing ? dt / .3f : -dt / 1.5f), 0, 1);
        const auto ramp = [&](float& now, float to) { const float from = now; now = to; return std::make_pair(from, (to - from) / n); };
        auto [sb, dsb] = ramp(shelfB, dbGain(bassDb));
        auto [sa, dsa] = ramp(shelfA, dbGain(airDb));
        auto [dv, ddv] = ramp(drive, m.drive);
        auto [mo, dmo] = ramp(mono, m.mono);
        auto [ns, dns] = ramp(noise, m.noise > 0 ? hush * dbGain(-100 + 62 * m.noise) * std::min(1.f, 20 * m.noise) : 0.f);
        auto [bd, dbd] = ramp(band, std::min(1.f, 20 * m.narrow));
        float wv = waver.now; const float dwv = waver.step(n, dt, .6f);     // a slow change of speed cannot be heard as a slide
        const float kb = 6.2832f * 140 / sr, ka = clamp(1 - std::exp(-6.2832f * 4500 / sr), 0, 1);
        // Loudness of the last moments decides how far the leveller opens.
        const float up = 1 - std::exp(-1 / (.012f * sr)), down = 1 - std::exp(-1 / (.35f * sr));
        const float hi = std::min(.45f * sr, 20000 * std::exp2(-2.6f * m.narrow)), lo = 12 * std::exp2(4.4f * m.narrow);
        const float gh = std::tan(3.14159265f * hi / sr), gl = std::tan(3.14159265f * lo / sr);
        const float slow = (.0062f / .9f) * sr / 6.2832f, fast = (.0016f / 6.7f) * sr / 6.2832f;
        const float even = shelfB > 1 ? std::pow(shelfB, -.35f) : 1.f;        // more bass, not more sound
        for (int s = 0; s < n; ++s) {
            float x = l[s], y = r[s];
            sb += dsb; sa += dsa; dv += ddv; mo += dmo; ns += dns; bd += dbd; wv += dwv;
            bassL += kb * (x - bassL); bassR += kb * (y - bassR); x += (sb - 1) * bassL; y += (sb - 1) * bassR; x *= even; y *= even;
            airL += ka * (x - airL); airR += ka * (y - airR); x += (sa - 1) * (x - airL); y += (sa - 1) * (y - airR);
            const float p = .5f * (x * x + y * y);
            env += (p > env ? up : down) * (p - env);
            if (!(s & 7)) {
                const float e = 10 * std::log10(env + 1e-12f);
                float g = clamp(-.8f * m.levelling * (e + 19), -14, 14);
                if (g > 0) g *= clamp((e + 78) / 24, 0, 1);               // silence is left alone
                target = dbGain(g);
            }
            gain += (target - gain) * (target < gain ? up : down * 4);
            x *= gain; y *= gain;
            if (dv > 0) {
                const float k = 1 + 11 * dv, mix = std::min(1.f, 8 * dv), same = (1 + .9f * dv) / k;
                x += mix * (std::tanh(k * x) * same - x); y += mix * (std::tanh(k * y) * same - y);
            }
            w = (w + 1) & (Size - 1); tape[2 * w] = x; tape[2 * w + 1] = y;
            if (wv > 0) {
                static const float hz[3] = {.9f, .57f, 6.7f};
                for (int i = 0; i < 3; ++i) { phase[i] += hz[i] / sr; if (phase[i] >= 1) phase[i] -= 1; }
                const float q = wv * (slow * (1 + .65f * std::sin(6.2832f * phase[0]) + .35f * std::sin(6.2832f * phase[1])) + fast * (1 + std::sin(6.2832f * phase[2])));
                const int i = int(q); const float f = q - i;
                const auto at = [&](int back, int c) { return tape[2 * ((w - back) & (Size - 1)) + c]; };
                const auto curve = [&](int c) {                             // cubic, so that the treble does not waver
                    const float a = at(i - 1 < 0 ? 0 : i - 1, c), b = at(i, c), d = at(i + 1, c), e = at(i + 2, c);
                    return b + .5f * f * (d - a + f * (2 * a - 5 * b + 4 * d - e + f * (3 * (b - d) + e - a)));
                };
                x = curve(0); y = curve(1);
            }
            if (ns > 0) {
                x += ns * rng.bi() * 1.7f; y += ns * rng.bi() * 1.7f;
                if (m.crackle > 0) {
                    if (rng.uni() < 14 * m.crackle / sr) { const float u = rng.uni(); pop = ns * m.crackle * (3 + 40 * u * u * u) * (rng.bi() > 0 ? 1.f : -1.f); }
                    pop *= .90f; x += pop; y += pop;
                }
            }
            if (bd > 0) {
                float a = lp[0][1].low(lp[0][0].low(x, gh, .765f), gh, 1.848f), b = lp[1][1].low(lp[1][0].low(y, gh, .765f), gh, 1.848f);
                a = hp[0].high(a, gl, 1.414f); b = hp[1].high(b, gl, 1.414f);
                x += bd * (a - x); y += bd * (b - y);
            }
            if (mo > 0) {
                const float mid = .5f * (x + y) * (1 + .2f * mo), side = .5f * (x - y) * (1 - mo);
                x = mid + side; y = mid - side;
            }
            l[s] = x; r[s] = y;
        }
    }
private:
    float target = 1;
};
}
