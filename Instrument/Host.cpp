#include <juce_audio_utils/juce_audio_utils.h>
#include <atomic>
#include <chrono>
#include <deque>
#include <fstream>
#include <filesystem>
#include <iostream>
#include <sstream>
#include <string>
#include <thread>
using namespace juce;

// "seconds status data1 data2"
static bool parseEvent(std::istream& in, double& time, MidiMessage& message) {
    int status,a,b;
    if(!(in>>time>>status>>a>>b) || status<0x80 || status>0xef) return false;
    a=jlimit(0,127,a); b=jlimit(0,127,b);
    const int channel=(status&15)+1;
    switch(status&0xf0) {
    case 0x90: message=b ? MidiMessage::noteOn(channel,a,(uint8)b) : MidiMessage::noteOff(channel,a); return true;
    case 0x80: message=MidiMessage::noteOff(channel,a,(uint8)b); return true;
    case 0xb0: message=MidiMessage::controllerEvent(channel,a,b); return true;
    case 0xc0: message=MidiMessage::controllerEvent(channel,119,a); return true;   // see Felt.cpp
    case 0xe0: message=MidiMessage::pitchWheel(channel,a|(b<<7)); return true;
    default: return false;
    }
}

// Live notes sound at once. Playback arrives early and waits for its exact sample.
class Player final : public AudioIODeviceCallback {
    struct Event {int64 sample; MidiMessage message;};
    AudioPluginInstance& synth;
    CriticalSection lock;
    std::deque<Event> queue;
    std::vector<MidiMessage> live;
    AudioBuffer<float> buffer;
    MidiBuffer midi;
    int64 clock=0, origin=0;
    double rate=48000;
public:
    explicit Player(AudioPluginInstance& s):synth(s) {}
    void audioDeviceAboutToStart(AudioIODevice* d) override {prepare(d->getCurrentSampleRate(),d->getCurrentBufferSizeSamples());}
    void prepare(double r,int n) {
        const ScopedLock hold(lock);
        rate=r;
        synth.releaseResources();
        synth.setPlayConfigDetails(0,2,rate,n);
        synth.prepareToPlay(rate,n);
        buffer.setSize(2,n); midi.ensureSize(8192);
    }
    void audioDeviceStopped() override {}
    void now(const MidiMessage& m) {const ScopedLock hold(lock); live.push_back(m);}
    void start(double lead) {const ScopedLock hold(lock); queue.clear(); origin=clock+int64(lead*rate);}
    void cut(double time) {
        const ScopedLock hold(lock);
        const int64 at=origin+std::llround(time*rate);
        while(!queue.empty() && queue.back().sample>=at) queue.pop_back();
    }
    void add(double time,const MidiMessage& m) {
        const ScopedLock hold(lock);
        const int64 at=origin+std::llround(time*rate);
        auto place=queue.end();
        while(place!=queue.begin() && std::prev(place)->sample>at) --place;
        queue.insert(place,{at,m});
    }
    void stop() {
        const ScopedLock hold(lock);
        queue.clear();
        for(int c=1;c<=16;++c) {
            live.push_back(MidiMessage::controllerEvent(c,123,0));
            live.push_back(MidiMessage::controllerEvent(c,121,0));
            live.push_back(MidiMessage::controllerEvent(c,119,0));
        }
    }
    void audioDeviceIOCallbackWithContext(const float* const*,int,float* const* out,int channels,int n,const AudioIODeviceCallbackContext&) override {
        midi.clear();
        {
            const ScopedLock hold(lock);
            for(auto& m:live) midi.addEvent(m,0);
            live.clear();
            while(!queue.empty() && queue.front().sample<clock+n) {
                midi.addEvent(queue.front().message,(int)jlimit<int64>(0,n-1,queue.front().sample-clock));
                queue.pop_front();
            }
            clock+=n;
        }
        buffer.setSize(2,n,false,false,true);
        buffer.clear();
        synth.processBlock(buffer,midi);
        for(int c=0;c<channels;++c) {
            if(!out[c]) continue;
            if(channels==1) {
                for(int i=0;i<n;++i) out[c][i]=.5f*(buffer.getSample(0,i)+buffer.getSample(1,i));
            }
            else if(c<2) FloatVectorOperations::copy(out[c],buffer.getReadPointer(c),n);
            else FloatVectorOperations::clear(out[c],n);
        }
    }
};

// Stands in for the sound card: takes blocks in real time and writes them to a file. For tests that nobody has to hear.
class Capture {
    std::unique_ptr<AudioFormatWriter> writer;
    std::atomic<bool> done{false};
    std::thread clock;
public:
    bool start(Player& player,const String& target) {
        const File file=File::getCurrentWorkingDirectory().getChildFile(target);
        if(file.exists() && !file.deleteFile()) return false;
        auto stream=file.createOutputStream();
        if(!stream) return false;
        WavAudioFormat format;
        writer.reset(format.createWriterFor(stream.get(),48000,2,24,{},0));
        if(!writer) return false;
        stream.release();
        player.prepare(48000,256);
        clock=std::thread([this,&player]{
            AudioBuffer<float> out(2,256);
            const auto begun=std::chrono::steady_clock::now();
            for(int64 at=0;!done;at+=256) {
                std::this_thread::sleep_until(begun+std::chrono::microseconds(at*1000000/48000));
                player.audioDeviceIOCallbackWithContext(nullptr,0,out.getArrayOfWritePointers(),2,256,{});
                writer->writeFromAudioSampleBuffer(out,0,256);
            }
        });
        return true;
    }
    ~Capture() {done=true; if(clock.joinable()) clock.join();}
};

static int renderFile(AudioPluginInstance& synth,const String& source,const String& target) {
    std::ifstream in(std::filesystem::path(source.toWideCharPointer()));
    std::string line;
    std::vector<std::pair<int64,MidiMessage>> events;
    const int rate=48000,block=256;
    while(std::getline(in,line)) {
        std::istringstream words(line);
        double time; MidiMessage m;
        if(parseEvent(words,time,m)) events.push_back({std::llround(time*rate),m});
    }
    if(events.empty()) return 7;
    std::stable_sort(events.begin(),events.end(),[](const auto& a,const auto& b){return a.first < b.first;});
    synth.setPlayConfigDetails(0,2,rate,block);
    synth.prepareToPlay(rate,block);
    const File file=File::getCurrentWorkingDirectory().getChildFile(target);
    if (file.exists() && !file.deleteFile()) return 8;
    std::unique_ptr<FileOutputStream> stream(file.createOutputStream());
    if(!stream) return 8;
    WavAudioFormat format;
    std::unique_ptr<AudioFormatWriter> writer(format.createWriterFor(stream.get(),rate,2,24,{},0));
    if(!writer) return 8;
    stream.release();
    AudioBuffer<float> audio(2,block);
    MidiBuffer midi;
    size_t next=0;
    for(int64 at=0;at<events.back().first+4*rate;at+=block) {
        midi.clear(); audio.clear();
        for(;next<events.size() && events[next].first<at+block;++next)
            midi.addEvent(events[next].second,(int)jmax<int64>(0,events[next].first-at));
        synth.processBlock(audio,midi);
        if (!writer->writeFromAudioSampleBuffer(audio,0,block)) return 9;
    }
    synth.releaseResources();
    return 0;
}

int main(int argc,char** argv) {
    ScopedJuceInitialiser_GUI init;
    auto folder=File::getSpecialLocation(File::currentExecutableFile).getParentDirectory();
    auto log=folder.getChildFile("PianoHost.log");
    log.replaceWithText("Loading Felt VST3\n");
    VST3PluginFormat format;
    OwnedArray<PluginDescription> types;
    format.findAllTypesForFile(types,folder.getChildFile("Felt.vst3").getFullPathName());
    if(types.isEmpty()){log.appendText("Plugin unavailable\n");return 2;}
    String error;
    auto synth=format.createInstanceFromDescription(*types[0],48000,256,error);
    if(!synth){log.appendText(error);return 3;}
    const String mode=argc>1 ? argv[1] : "";
    if(mode=="--render") return argc>3 ? renderFile(*synth,argv[2],argv[3]) : 1;
    if(mode=="--check"){
        synth->setPlayConfigDetails(0,2,48000,256);
        synth->prepareToPlay(48000,256);
        AudioBuffer<float> buf(2,256);
        MidiBuffer midi;
        // The dampers have to stop a note, and the pedal has to hold one.
        auto play=[&](bool pedal){
            float peak=0;
            for(int i=0;i<800;++i){
                buf.clear(); midi.clear();
                if(i==0)midi.addEvent(MidiMessage::controllerEvent(1,64,pedal?127:0),0);
                if(i==1)midi.addEvent(MidiMessage::noteOn(1,60,.75f),0);
                if(i==20)midi.addEvent(MidiMessage::noteOff(1,60),0);
                synth->processBlock(buf,midi);
                peak=std::max(peak,buf.getMagnitude(0,256));
            }
            return std::make_pair(peak,buf.getMagnitude(0,256));
        };
        auto dry=play(false),held=play(true);
        std::cout<<"Peak "<<dry.first<<" tail "<<dry.second<<" pedalled "<<held.second<<std::endl;
        synth->releaseResources();
        return dry.first>.01f && dry.second<.001f && held.second>dry.second*4 ? 0:4;
    }
    Player player(*synth);
    AudioDeviceManager devices;
    Capture capture;
    if(mode=="--capture"){
        if(argc<3 || !capture.start(player,argv[2]))return 8;
        log.appendText("Ready: writing to a file\n");
    }
    else{
        error=devices.initialise(0,2,nullptr,true);
        if(error.isNotEmpty()){log.appendText(error);return 5;}
        auto setup=devices.getAudioDeviceSetup();
        if(auto* audio=devices.getCurrentAudioDevice()){
            if(audio->getAvailableBufferSizes().contains(256)) {
                setup.bufferSize=256;
                devices.setAudioDeviceSetup(setup,false);
            }
        }
        auto* device=devices.getCurrentAudioDevice();
        if(!device)return 6;
        devices.addAudioCallback(&player);
        log.appendText("Ready: "+device->getName()+" buffer "+String(device->getCurrentBufferSizeSamples())+"\n");
    }
    auto* loop=MessageManager::getInstance();
    // One command per line:
    //   60 100        live note and velocity, 0 to release. -1 0 quits
    //   C 64 127      live controller
    //   S 0.35        playback time zero is this many seconds from now
    //   E 1.5 144 60 80   playback event: seconds, MIDI status, two data bytes
    //   K 2.75        forget the playback events from this time on. What sounds goes on
    //   X             stop playback
    std::thread input([&]{
        std::string line;
        while(std::getline(std::cin,line)){
            std::istringstream words(line);
            const int first=words.peek();
            if(first=='E' || first=='S' || first=='C' || first=='K' || first=='X'){
                words.get();
                double time=0; int a,b; MidiMessage m;
                if(first=='E'){if(parseEvent(words,time,m))player.add(time,m);}
                else if(first=='S'){words>>time;player.start(jlimit(0.,10.,time));}
                else if(first=='K'){if(words>>time)player.cut(time);}
                else if(first=='X')player.stop();
                else if(words>>a>>b && a>=0 && a<120 && b>=0 && b<128)player.now(MidiMessage::controllerEvent(1,a,b));
                continue;
            }
            int key,vel;
            if(!(words>>key>>vel))continue;
            if(key<0)break;
            if(key>127 || vel<0 || vel>127)continue;
            player.now(vel ? MidiMessage::noteOn(1,key,(uint8)vel) : MidiMessage::noteOff(1,key));
        }
        loop->stopDispatchLoop();
    });
    loop->runDispatchLoop();
    input.join();
    devices.removeAudioCallback(&player);
    synth->releaseResources();
    return 0;
}
