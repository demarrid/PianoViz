// Offline checks for Engine.h. Needs only a C++17 compiler.
//   Bench levels            loudness of every patch at mf, against the piano
//   Bench load [sound]      worst-case cost, of Neutral, of every stage, or of one sound
//   Bench stress [sound]    rates, block sizes, memory, wild controllers, silence and how long blocks take. 1 if anything is wrong
//   Bench serve             renders on request without loading the bank again: "events<TAB>out.f32<TAB>sound" per line
//   Bench render in out     event file ("seconds status d1 d2" per line) to a WAV
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iostream>
#include <map>
#include <new>
#include <sstream>
#include <string>
#include "Engine.h"

// Counts what the sound engine asks of the heap while it renders. It should be nothing.
static std::atomic<long> taken{0};
void* operator new(size_t n) { ++taken; if (void* p = std::malloc(n ? n : 1)) return p; throw std::bad_alloc(); }
void operator delete(void* p) noexcept { std::free(p); }
void operator delete(void* p, size_t) noexcept { std::free(p); }

static void send(felt::Engine& e, int st, int a, int b) {
    const int c = st & 15;
    switch (st & 0xf0) {
    case 0x90: if (b) e.noteOn(c, a, b); else e.noteOff(c, a); break;
    case 0x80: e.noteOff(c, a); break;
    case 0xb0: e.control(c, a, b); break;
    case 0xc0: e.program(c, a); break;
    case 0xe0: e.bend(c, a | b << 7); break;
    }
}
static void wav(const char* path, const std::vector<float>& x, int sr) {
    FILE* f = fopen(path, "wb");
    const uint32_t bytes = uint32_t(x.size() * 2), riff = bytes + 36, sixteen = 16, rate = sr, br = sr * 4;
    const uint16_t pcm = 1, two = 2, align = 4, bits = 16;
    fwrite("RIFF", 1, 4, f); fwrite(&riff, 4, 1, f); fwrite("WAVEfmt ", 1, 8, f); fwrite(&sixteen, 4, 1, f);
    fwrite(&pcm, 2, 1, f); fwrite(&two, 2, 1, f); fwrite(&rate, 4, 1, f); fwrite(&br, 4, 1, f);
    fwrite(&align, 2, 1, f); fwrite(&bits, 2, 1, f); fwrite("data", 1, 4, f); fwrite(&bytes, 4, 1, f);
    std::vector<int16_t> s(x.size());
    for (size_t i = 0; i < x.size(); ++i) s[i] = int16_t(std::lround(felt::clamp(x[i], -1, 1) * 32767));
    fwrite(s.data(), 2, s.size(), f); fclose(f);
}

struct Ev { double t; int st, a, b; };
static std::vector<Ev> events(const std::string& path) {
    std::vector<Ev> ev; std::ifstream in(path); std::string line;
    while (std::getline(in, line)) { std::istringstream q(line); Ev x; if (q >> x.t >> x.st >> x.a >> x.b) ev.push_back(x); }
    return ev;
}

int main(int argc, char** argv) {
    const std::string mode = argc > 1 ? argv[1] : "";
    const int sr = 48000;
    felt::dropTiny();     // as the plugin does
    static felt::Engine e;
    if (e.loadBank("Felt.bank")) { std::puts("Loaded acoustic bank"); std::fflush(stdout); }
    std::vector<float> l(256), r(256);
    if (mode == "levels") {
        double ref = 0; bool bad = false;
        for (int p = 0; p < 128; ++p) {
            e.prepare(sr); e.seed(7); e.program(0, p);
            const int low = p >= 32 && p <= 39 || p == 43 || p == 58 || p == 47 ? 36 : 60;
            double sum = 0; int n = 0; float peak = 0;
            for (int key : {low, low + 7, low + 12}) {
                e.noteOn(0, key, 76);
                for (int i = 0; i < 188; ++i) {
                    if (i == 94) e.noteOff(0, key);
                    e.render(l.data(), r.data(), 256);
                    for (int s = 0; s < 256; ++s) {
                        if (!std::isfinite(l[s]) || !std::isfinite(r[s])) bad = true;
                        peak = std::max(peak, std::max(std::abs(l[s]), std::abs(r[s])));
                        if (i < 94) { sum += l[s] * l[s] + r[s] * r[s]; ++n; }
                    }
                }
            }
            const double db = 10 * std::log10(sum / n + 1e-12);
            if (!p) ref = db;
            printf("%3d %s rms %6.1f  vs piano %+5.1f  peak %.3f\n", p, felt::isSustained(p) ? "sus" : "hit", db, db - ref, peak);
        }
        return bad ? 1 : 0;
    }
    if (mode == "load") {
        struct Case { const char* name; std::string sound; };
        std::vector<Case> cases{{"Neutral", "1"}, {"strings apart", "1 strings=1 drift=1 uneven=1"}, {"lid and position", "1 lid=0 distance=12"}, {"another room", "1 room=1"}, {"recorder", "1 era=1"},
            {"everything", "1 age=1 lid=0.2 room=0.9 distance=20 era=1 bass=-3 air=-3"}, {"everything, moving", "*"}};
        if (argc > 2) cases = {{argv[2], argv[2]}};
        for (const bool band : {false, true}) for (const auto& what : cases) {
        felt::Sound sound; const bool moving = what.sound == "*";
        sound.parse(moving ? "1 age=1 room=1 era=1" : what.sound);
        e.prepare(sr); e.sound(sound); e.control(0, 64, 127);
        for (int i = 0; i < 400; ++i) e.render(l.data(), r.data(), 256);    // the sound glides to its place before the keys go down
        for (int k = 21; k < 109; ++k) e.noteOn(0, k, 110);
        if (band) for (int c = 1; c < 7; ++c) { e.program(c, 48); e.control(c, 104, 16); for (int k = 0; k < 4; ++k) e.noteOn(c, 48 + k * 4, 80); }
        auto t = std::chrono::steady_clock::now(); std::vector<double> took;
        for (int i = 0; i < 400; ++i) {
            auto a = std::chrono::steady_clock::now();
            if (moving) { const float x = .5f + .5f * std::sin(i * .09f); sound.set(felt::RoomMain, x); sound.set(felt::Distance, 1 + 25 * x); sound.set(felt::Lid, x); sound.set(felt::Age, x); sound.set(felt::Era, x); e.sound(sound); }
            e.render(l.data(), r.data(), 256);
            took.push_back(std::chrono::duration<double>(std::chrono::steady_clock::now() - a).count());
        }
        const double s = std::chrono::duration<double>(std::chrono::steady_clock::now() - t).count();
        std::sort(took.begin(), took.end());
        printf("%-34s %-20s %5.1f%% of real time, 99 of 100 blocks within %.2f ms, worst %.2f of 5.33\n", band ? "88 keys + 24 notes of 16 strings" : "88 pedalled keys", what.name, 100 * s / (400 * 256.0 / sr), took[took.size() * 99 / 100] * 1000, took.back() * 1000);
        }
        return 0;
    }
    if (mode == "stress") {
        using Clock = std::chrono::steady_clock;
        felt::Sound sound; if (!sound.parse(argc > 2 ? argv[2] : "1")) return 2;
        bool bad = false;
        felt::Sound back; if (!back.parse(sound.text()) || back != sound) { puts("FAIL a sound does not come back as it was written"); bad = true; }
        const auto fail = [&](const char* what) { printf("FAIL %s\n", what); bad = true; };
        std::vector<float> a(8192), b(8192);
        // Blocks as hosts send them: notes inside a block are rendered up to, as Felt.cpp does.
        struct Out { std::vector<float> x; std::vector<double> took; long heap = 0; };
        const auto play = [&](const std::vector<Ev>& ev, double rate, int block, double seconds) {
            Out o; const int64_t total = int64_t(seconds * rate); o.x.reserve(size_t(total + block) * 2); o.took.reserve(size_t(total / block) + 2);
            e.prepare(rate); e.seed(1); e.sound(sound); size_t k = 0;
            for (int64_t at = 0; at < total; at += block) {
                const long before = taken; const auto t = Clock::now(); int pos = 0;
                for (; k < ev.size() && std::llround(ev[k].t * rate) < at + block; ++k) {
                    const int when = int(std::max<int64_t>(0, std::llround(ev[k].t * rate) - at));
                    if (when > pos) { e.render(a.data() + pos, b.data() + pos, when - pos); pos = when; }
                    send(e, ev[k].st, ev[k].a, ev[k].b);
                }
                e.render(a.data() + pos, b.data() + pos, block - pos);
                o.took.push_back(std::chrono::duration<double>(Clock::now() - t).count()); o.heap += taken - before;
                for (int i = 0; i < block; ++i) { if (!(std::abs(a[i]) <= 1) || !(std::abs(b[i]) <= 1)) o.heap = -1000000; o.x.push_back(a[i]); o.x.push_back(b[i]); }
            }
            return o;
        };
        // A strike starts on its own sample, whatever the rate and the size of the blocks.
        int most = 0;
        for (const double rate : {44100., 48000., 96000.}) for (const int block : {32, 63, 64, 127, 128, 256, 441, 512, 1024}) for (const double at : {.0137, .2501}) {
            const auto o = play({{0, 0xb0, 112, 127}, {at, 0x90, 60, 100}}, rate, block, .6);
            size_t i = 0; while (i < o.x.size() && std::abs(o.x[i]) < 1e-7f) ++i;
            static std::map<double, int> home; const int late = int(int64_t(i / 2) - std::llround(at * rate));
            const int first = home.emplace(rate, late).first->second;
            most = std::max(most, std::abs(late - first)); if (o.heap) fail("heap or range in a single note");
        }
        printf("onsets: at most %d samples apart between 9 block sizes\n", most); if (most > 1) fail("onset");
        // The same music in any block size is the same sound.
        std::vector<Ev> piece{{0, 0xb0, 112, 127}}; felt::Rng r; r.s = 5;
        for (double t = .05; t < 6; t += .11) { const int key = 36 + int(r.uni() * 50), vel = 25 + int(r.uni() * 95); piece.push_back({t, 0x90, key, vel}); piece.push_back({t + .09, 0x80, key, 0}); if (r.uni() < .3f) piece.push_back({t + .03, 0xb0, 64, int(r.uni() * 127)}); }
        std::stable_sort(piece.begin(), piece.end(), [](const Ev& x, const Ev& y) { return x.t < y.t; });
        const auto whole = play(piece, 48000, 256, 7), again = play(piece, 48000, 256, 7);
        if (whole.x != again.x) fail("the same music twice");
        double worst = -200;
        for (const int block : {32, 63, 441, 1024}) {
            const auto o = play(piece, 48000, block, 7); double d = 0, p = 1e-12;
            for (size_t i = 0; i < std::min(o.x.size(), whole.x.size()); ++i) { d += (o.x[i] - whole.x[i]) * double(o.x[i] - whole.x[i]); p += whole.x[i] * double(whole.x[i]); }
            worst = std::max(worst, 10 * std::log10(d / p + 1e-20)); if (o.heap) fail("heap or range in music");
        }
        printf("block sizes differ by %.0f dB\n", worst); if (worst > -30) fail("block size");
        // Everything at once and out of all reason.
        for (uint32_t seed = 1; seed <= 4; ++seed) {
            r.s = seed * 7919; std::vector<Ev> wild;
            for (double t = 0; t < 8; t += .002) { const float x = r.uni(); const int c = x < .7f ? 0 : int(r.uni() * 16);
                if (x < .6f) wild.push_back({t, 0x90 | c, int(r.uni() * 128), int(r.uni() * 128)}); else if (x < .8f) wild.push_back({t, 0x80 | c, int(r.uni() * 128), 0});
                else if (x < .97f) wild.push_back({t, 0xb0 | c, int(r.uni() * 128), int(r.uni() * 128)}); else if (x < .99f) wild.push_back({t, 0xe0 | c, int(r.uni() * 128), int(r.uni() * 128)}); else wild.push_back({t, 0xc0 | c, int(r.uni() * 128), 0}); }
            if (const auto o = play(wild, 48000, 127, 9); o.heap) { printf("%ld ", o.heap); fail("heap or range in wild events"); }
        }
        puts("wild events: finite, within range, nothing from the heap");
        // Time. Dense pedalled music, and the silence after it, where tiny numbers would be slow.
        std::vector<Ev> dense{{0, 0xb0, 64, 127}}; r.s = 77;
        for (double t = .01; t < 10; t += .012) { const int key = 24 + int(r.uni() * 80); dense.push_back({t, 0x90, key, 30 + int(r.uni() * 90)}); dense.push_back({t + .01, 0x80, key, 0}); }
        for (const int block : {64, 256, 1024}) {
            auto o = play(dense, 48000, block, 34); const double length = block / 48000. * 1000;
            const size_t ten = size_t(10 * 48000 / block); std::vector<double> busy(o.took.begin() + long(ten / 3), o.took.begin() + long(ten)), quiet(o.took.end() - long(ten / 5), o.took.end());
            std::sort(busy.begin(), busy.end()); std::sort(quiet.begin(), quiet.end());
            const auto at = [](const std::vector<double>& v, double q) { return v[size_t(q * double(v.size() - 1))] * 1000; };
            printf("blocks of %4d (%5.2f ms): %.2f, 95%% %.2f, 99%% %.2f, longest %.2f ms. In the silence after %.3f ms\n", block, length, at(busy, .5), at(busy, .95), at(busy, .99), busy.back() * 1000, at(quiet, .5));
            if (at(busy, .5) > .7 * length) fail("speed"); if (o.heap) fail("heap in dense music");
        }
        puts(bad ? "FAILED" : "all good");
        return bad;
    }
    if (mode == "serve") {
        // Blocks of 256 and the seed of a fresh plugin, so this is what PianoHost renders.
        std::string line, last; std::vector<Ev> ev;
        while (std::getline(std::cin, line) && line != "quit") {
            std::istringstream q(line); std::string from, to, text;
            std::getline(q, from, '\t'); std::getline(q, to, '\t'); std::getline(q, text);
            if (from != last) { ev = events(from); last = from; }
            felt::Sound s;
            // "~lid 0 1" moves one control there and back while the notes sound, as a hand on a slider would.
            int knob = -1; float from_ = 0, to_ = 0;
            if (!text.empty() && text[0] == '~') { std::istringstream z(text.substr(1)); std::string name; z >> name >> from_ >> to_; knob = felt::Sound::find(name); text = "1"; if (knob >= 0) text += " " + name + "=" + std::to_string(from_); }
            if (ev.empty() || !s.parse(text)) { std::puts("bad"); std::fflush(stdout); continue; }
            e.prepare(sr); e.seed(0x9e3779b9u); e.sound(s);
            std::vector<float> out; out.reserve(size_t((ev.back().t + 4) * sr * 2) + 1024);
            size_t k = 0; int held = 0, all = 0;
            for (int64_t at = 0; at < std::llround(ev.back().t * sr) + 4 * sr; at += 256) {
                int pos = 0;
                if (knob >= 0 && at % 1024 == 0) { s.set(knob, from_ + (to_ - from_) * (.5f - .5f * std::cos(6.2832f * std::max(0.f, float(at) / sr - 1) / 3.1f))); e.sound(s); }
                for (; k < ev.size() && std::llround(ev[k].t * sr) < at + 256; ++k) {
                    const int when = int(std::max<int64_t>(0, std::llround(ev[k].t * sr) - at));
                    if (when > pos) { e.render(l.data() + pos, r.data() + pos, when - pos); pos = when; }
                    send(e, ev[k].st, ev[k].a, ev[k].b);
                }
                e.render(l.data() + pos, r.data() + pos, 256 - pos);
                held += e.limiting() < .999f; ++all;
                for (int i = 0; i < 256; ++i) { out.push_back(l[i]); out.push_back(r[i]); }
            }
            FILE* f = fopen(to.c_str(), "wb");
            if (!f) { std::puts("bad"); std::fflush(stdout); continue; }
            fwrite(out.data(), 4, out.size(), f); fclose(f);
            printf("done %.4f\n", double(held) / all); std::fflush(stdout);
        }
        return 0;
    }
    if (mode == "render" && argc > 3) {
        const auto ev = events(argv[2]);
        if (ev.empty()) return 2;
        const double limit = argc > 4 ? atof(argv[4]) : 1e9;
        const double end = std::min(limit, ev.back().t + 4);
        e.prepare(sr); std::vector<float> out; size_t k = 0; int64_t pos = 0, total = int64_t(end * sr); int most = 0;
        while (pos < total) {
            while (k < ev.size() && int64_t(ev[k].t * sr) <= pos) { send(e, ev[k].st, ev[k].a, ev[k].b); ++k; }
            int64_t n = std::min<int64_t>(256, total - pos);
            if (k < ev.size()) n = std::min(n, std::max<int64_t>(1, int64_t(ev[k].t * sr) - pos));
            e.render(l.data(), r.data(), int(n));
            for (int i = 0; i < n; ++i) { out.push_back(l[i]); out.push_back(r[i]); }
            pos += n; most = std::max(most, e.voices());
        }
        wav(argv[3], out, sr);
        printf("%zu events, %.1f s, %d voices at most\n", ev.size(), end, most);
        return 0;
    }
    return 2;
}
