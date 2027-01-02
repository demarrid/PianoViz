#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>

// Five small unpitched felt/wood gestures plus a subdued mix detent. No samples,
// frequency oscillator, allocations or lock; the host's master gain applies afterwards.
namespace felt
{
class InterfaceVoice {
    int kind=0;
    double age=1, rate=48000;
    uint32_t random=0x9e3779b9u;
    float smooth=0, low=0;
public:
    void start(int event,double sampleRate) {
        kind=std::clamp(event,0,6);age=0;rate=std::max(8000.,sampleRate);
        if(!kind) { age=1; return; }
        random^=0x85ebca6bu+uint32_t(kind);smooth=low=0;
    }
    float next() {
        static constexpr float Dur[]={0,.024f,.031f,.027f,.052f,.055f,.018f};
        static constexpr float Tone[]={0,2200,2700,1500,3100,1100,1900};
        static constexpr float Amp[]={0,.010f,.009f,.009f,.009f,.008f,.004f};
        if(!kind||age>=Dur[kind])return 0;
        random^=random<<13;random^=random>>17;random^=random<<5;
        const float n=float(random>>8)*(2.f/16777216.f)-1.f;
        const float k=float(1-std::exp(-6.283185307*Tone[kind]/rate));
        smooth+=(n-smooth)*k;low+=(smooth-low)*float(1-std::exp(-6.283185307*180/rate));
        const double x=age/Dur[kind];
        // Zero at both ends, with an extremely short attack and soft natural tail.
        const float env=float(std::min(1.,x*14.)*std::pow(std::max(0.,1.-x),3.));
        const float tap=Amp[kind]*(smooth-low)*env;
        age+=1/rate;
        return tap;
    }
    void stop(){kind=0;age=1;}
};
}
