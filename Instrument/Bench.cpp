// Offline checks for Engine.h. Needs only a C++17 compiler.
//   Bench levels            loudness of every patch at mf, against the piano
//   Bench load              worst-case cost
//   Bench render in out     event file ("seconds status d1 d2" per line) to a WAV
#include <chrono>
#include <cstdio>
#include <cstring>
#include <fstream>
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

int main(int argc, char** argv) {
    const std::string mode = argc > 1 ? argv[1] : "";
    const int sr = 48000;
    static felt::Engine e;
    if (e.loadBank("Felt.bank")) std::puts("Loaded acoustic bank");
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
        e.prepare(sr); e.control(0, 64, 127);
        for (int k = 21; k < 109; ++k) e.noteOn(0, k, 110);
        for (int c = 1; c < 7; ++c) { e.program(c, 48); e.control(c, 104, 16); for (int k = 0; k < 4; ++k) e.noteOn(c, 48 + k * 4, 80); }
        auto t = std::chrono::steady_clock::now(); double worst = 0;
        for (int i = 0; i < 400; ++i) {
            auto a = std::chrono::steady_clock::now();
            e.render(l.data(), r.data(), 256);
            worst = std::max(worst, std::chrono::duration<double>(std::chrono::steady_clock::now() - a).count());
        }
        const double s = std::chrono::duration<double>(std::chrono::steady_clock::now() - t).count();
        printf("88 pedalled keys + 24 notes of 16 strings: %.1f%% of real time, worst block %.2f ms of 5.33\n", 100 * s / (400 * 256.0 / sr), worst * 1000);
        return 0;
    }
    if (mode == "render" && argc > 3) {
        struct Ev { double t; int st, a, b; };
        std::vector<Ev> ev; std::ifstream in(argv[2]); std::string line;
        while (std::getline(in, line)) { std::istringstream q(line); Ev x; if (q >> x.t >> x.st >> x.a >> x.b) ev.push_back(x); }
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
