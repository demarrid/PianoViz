#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <vector>

namespace felt {
// Loaded once, outside processBlock. All voices borrow immutable stereo PCM.
struct Sample {
    int key = 0, loop = 0;
    float trim = 1;
    std::vector<int16_t> pcm;
    int frames() const { return int(pcm.size()/2) - 1; } // final interpolation guard
};

class AcousticBank {
    const Sample* map[128][3][128]{};
    std::vector<Sample> samples;
public:
    bool load(const std::filesystem::path& file) {
        if (!samples.empty()) return true;
        std::ifstream in(file, std::ios::binary);
        auto read = [&](auto& v) { return bool(in.read(reinterpret_cast<char*>(&v), sizeof(v))); };
        char id[8];
        uint32_t rate, count;
        if (!read(id) || std::string(id, 8) != "FELTPCM1" || !read(rate) || rate != 32000 ||
            !read(count) || count == 0 || count > 1024) return false;
        struct Entry { uint8_t program, key, layer, unused; uint32_t frames, loop; float trim; };
        static_assert(sizeof(Entry) == 16);
        std::vector<Entry> entries(count);
        std::vector<Sample> data(count);
        size_t total = 0;
        for (size_t i = 0; i < count; ++i) {
            auto& e = entries[i];
            if (!read(e) || e.program >= 128 || e.key >= 128 || e.layer >= 3 || e.frames < 64 ||
                e.frames > 16*rate || e.loop >= e.frames-32 || !(e.trim > 0 && e.trim < 1000) ||
                (total += e.frames) > 128*1024*1024) return false;
            auto& s = data[i];
            s.key = e.key; s.loop = int(e.loop); s.trim = e.trim / 32768.f;
            s.pcm.resize(2*(e.frames+1));
            if (!in.read(reinterpret_cast<char*>(s.pcm.data()), e.frames*4)) return false;
            if (e.loop) for (int c = 0; c < 2; ++c) s.pcm[e.frames*2+c] = s.pcm[e.loop*2+c];
        }
        samples.swap(data);
        for (size_t i = 0; i < count; ++i) {
            const auto& e = entries[i];
            for (int k = 0; k < 128; ++k) {
                auto& slot = map[e.program][e.layer][k];
                if (!slot || std::abs(k-e.key) < std::abs(k-slot->key)) slot = &samples[i];
            }
        }
        return true;
    }
    const Sample* find(int program, int layer, int key) const {
        const auto* s = map[program][layer][key];
        return s && std::abs(s->key-key) <= 7 ? s : nullptr;
    }
};

struct SampleHead {
    const Sample* sample = nullptr;
    double pos = 0;
    float step = 0, gain = 0;
    void start(const Sample* s, int key, double rate, float seconds = 0) {
        sample = s; pos = 32000. * seconds; gain = 0;
        if (s) step = float((32000. / rate) * std::exp2((key - s->key) / 12.));
    }
    // Ramp CC/expression and release envelopes at audio rate.
    void mix(float* a, float* b, int n, float pitchRatio, float target) {
        if (!sample) return;
        const float delta = (target * sample->trim - gain) / n;
        const double speed = step * pitchRatio;
        const int end = sample->frames();
        for (int i = 0; i < n; ++i) {
            if (pos >= end) {
                if (!sample->loop) { sample = nullptr; return; }
                pos -= end - sample->loop;
            }
            int frame = int(pos);
            float f = float(pos - frame);
            const auto* p = sample->pcm.data() + frame*2;
            gain += delta;
            a[i] += gain * (p[0] + f * (p[2] - p[0]));
            b[i] += gain * (p[1] + f * (p[3] - p[1]));
            pos += speed;
        }
    }
};

// Equal-power fade between adjacent dynamic layers.
struct AcousticVoice {
    SampleHead lo, hi;
    float blend = 0, level = 0, pitch = 1;
    bool active() const { return lo.sample || hi.sample; }
    void mix(float* a, float* b, int n, float tuning, float volume, float x) {
        x = !lo.sample ? 1.f : !hi.sample ? 0.f : std::clamp(x, 0.f, 1.f);
        lo.mix(a,b,n,tuning,volume * std::sqrt(1-x));
        hi.mix(a,b,n,tuning,volume * std::sqrt(x));
    }
};
}
