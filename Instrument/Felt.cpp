#include <juce_audio_processors/juce_audio_processors.h>
#include "Engine.h"

using namespace juce;
// The VST3 shell. All of the sound is in Engine.h and Patches.h.
class Felt final : public AudioProcessor {
    felt::Engine engine;
public:
    Felt(): AudioProcessor(BusesProperties().withOutput("Stereo",AudioChannelSet::stereo(),true)) {
        const auto contents = File::getSpecialLocation(File::currentExecutableFile).getParentDirectory().getParentDirectory();
        const auto path = contents.getChildFile("Resources/Felt.bank").getFullPathName();
        engine.loadBank(std::filesystem::path(path.toWideCharPointer()));
    }
    bool isBusesLayoutSupported(const BusesLayout& l) const override {return l.getMainOutputChannelSet()==AudioChannelSet::stereo();}
    void prepareToPlay(double sr,int) override {engine.prepare(sr);}
    void releaseResources() override {}
    void processBlock(AudioBuffer<float>& b,MidiBuffer& events) override {
        ScopedNoDenormals guard;
        int at=0;
        const int n=b.getNumSamples();
        auto until=[&](int next) {
            if(next>at) engine.render(b.getWritePointer(0,at),b.getWritePointer(1,at),next-at);
            at=std::max(at,next);
        };
        for(const auto event:events) {
            until(jlimit(0,n,event.samplePosition));
            const auto m=event.getMessage();
            const int c=m.getChannel()-1;
            if(m.isNoteOn()) engine.noteOn(c,m.getNoteNumber(),m.getVelocity());
            else if(m.isNoteOff()) engine.noteOff(c,m.getNoteNumber());
            else if(m.isProgramChange()) engine.program(c,m.getProgramChangeNumber());
            else if(m.isPitchWheel()) engine.bend(c,m.getPitchWheelValue());
            // VST3 has no program change, so hosts can also choose the sound with CC119.
            else if(m.isController() && m.getControllerNumber()==119) engine.program(c,m.getControllerValue());
            else if(m.isController()) engine.control(c,m.getControllerNumber(),m.getControllerValue());
        }
        until(n);
        events.clear();
    }
    const String getName() const override{return "Felt";}
    bool acceptsMidi() const override{return true;}
    bool producesMidi() const override{return false;}
    bool isMidiEffect() const override{return false;}
    double getTailLengthSeconds() const override{return 10;}
    bool hasEditor() const override{return false;}
    AudioProcessorEditor* createEditor() override{return nullptr;}
    int getNumPrograms() override{return 1;}
    int getCurrentProgram() override{return 0;}
    void setCurrentProgram(int) override{}
    const String getProgramName(int) override{return "Felt";}
    void changeProgramName(int,const String&) override{}
    void getStateInformation(MemoryBlock&) override{}
    void setStateInformation(const void*,int) override{}
};
AudioProcessor* JUCE_CALLTYPE createPluginFilter(){return new Felt;}
