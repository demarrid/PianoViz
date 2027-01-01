#!/bin/sh
# Builds the sound program on macOS or Linux into Instrument/Bin. On Windows use Build.ps1.
#   Instrument/build.sh /path/to/JUCE-8.0.6
set -eu
here=$(cd "$(dirname "$0")" && pwd)
[ -f "${1:-}/CMakeLists.txt" ] || { echo "Pass the folder of JUCE 8.0.6" >&2; exit 1; }
juce=$(cd "$1" && pwd)
cmake -S "$here" -B "$here/Build" -DCMAKE_BUILD_TYPE=Release "-DJUCE_ROOT=$juce" ${CMAKE_OPTIONS:-}
cmake --build "$here/Build" --config Release --target Felt_VST3 PianoHost --parallel 4
mkdir -p "$here/Bin"
cp "$here/Build/PianoHost_artefacts/Release/PianoHost" "$here/Bin/"
rm -rf "$here/Bin/Felt.vst3"
cp -R "$here/Build/Felt_artefacts/Release/VST3/Felt.vst3" "$here/Bin/"
if [ -f "$here/Felt.bank" ]; then
    mkdir -p "$here/Bin/Felt.vst3/Contents/Resources"
    cp "$here/Felt.bank" "$here/Bin/Felt.vst3/Contents/Resources/Felt.bank"
    # The seal that macOS puts on the plug-in covers its contents, so it is renewed after the bank went in.
    [ "$(uname)" != Darwin ] || codesign --force --sign - "$here/Bin/Felt.vst3"
else
    echo "Felt.bank is missing. See Instrument/README.md to make the acoustic bank." >&2
fi
"$here/Bin/PianoHost" --check
