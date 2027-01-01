cmake_minimum_required(VERSION 3.22)
project(VisionAudio VERSION 1.0.0 LANGUAGES CXX C)
set(CMAKE_CXX_STANDARD 17)
# The runtime of Visual C++ goes inside, so that a player's PC needs nothing installed.
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
add_subdirectory("${JUCE_ROOT}" juce)
juce_add_plugin(Felt COMPANY_NAME Vision PLUGIN_MANUFACTURER_CODE Pviz PLUGIN_CODE Pvft
  FORMATS VST3 IS_SYNTH TRUE NEEDS_MIDI_INPUT TRUE PRODUCT_NAME "Felt")
target_sources(Felt PRIVATE Felt.cpp)
juce_add_console_app(PianoHost PRODUCT_NAME PianoHost)
target_sources(PianoHost PRIVATE Host.cpp)
target_compile_definitions(PianoHost PRIVATE JUCE_PLUGINHOST_VST3=1)
foreach(t Felt PianoHost)
  target_compile_definitions(${t} PUBLIC JUCE_WEB_BROWSER=0 JUCE_USE_CURL=0 JUCE_VST3_CAN_REPLACE_VST2=0)
  target_link_libraries(${t} PRIVATE juce::juce_audio_utils)
  target_compile_options(${t} PRIVATE /MP3)
endforeach()
# Engine.h uses AVX2 and FMA directly.
target_compile_options(Felt PRIVATE /arch:AVX2 /fp:fast)
