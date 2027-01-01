// Offline checks for Engine.h. Needs only a C++17 compiler.
//   Bench levels            loudness of every patch at mf, against the piano
//   Bench load [sound]      worst-case cost, of Neutral, of every stage, or of one sound
//   Bench serve             renders on request without loading the bank again: "events<TAB>out.f32<TAB>sound" per line
//   Bench render in out     event file ("seconds status d1 d2" per line) to a WAV
#include <chrono>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iostream>
#include <sstream>
#include <string>
#include "Engine.h"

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
    _mm_setcsr(_mm_getcsr() | 0x8040);     // as the plugin does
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
