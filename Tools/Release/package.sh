#!/bin/sh
# Makes the macOS or Linux game on a computer with that system, and a package to try it with. Nothing is uploaded.
#
#   Tools/Release/package.sh /path/to/JUCE-8.0.6 [/path/to/UE_5.9/Engine]
#
# Nobody has run this yet. docs/mac-linux.md has the steps before it and what to look at after it.
set -eu
root=$(cd "$(dirname "$0")/../.." && pwd)
juce=${1:-}
[ -n "$juce" ] || { sed -n '2,7p' "$0"; exit 1; }
case "$(uname)" in
    Darwin) platform=Mac; channel=osx; engine=${2:-"/Users/Shared/Epic Games/UE_5.9/Engine"} ;;
    Linux) platform=Linux; channel=linux; engine=${2:-"$HOME/UE_5.9/Engine"} ;;
    *) echo 'On Windows use Package.ps1' >&2; exit 1 ;;
esac
[ -f "$engine/Build/BatchFiles/RunUAT.sh" ] || { echo "Unreal Engine 5.9 is not in $engine" >&2; exit 1; }
version=$(tr -d '\r' < "$root/Config/DefaultGame.ini" | sed -n 's/^ProjectVersion=//p')
bank="$root/Instrument/Felt.bank"
[ -f "$bank" ] || { echo "Copy Felt.bank from the Windows PC to $bank, or make it with Instrument/MakeBank.py" >&2; exit 1; }

echo "== Vision $version for $platform"
"$root/Instrument/build.sh" "$juce"
"$root/Launcher/build.sh"
stage="$root/Release/Stage"
rm -rf "$stage/$platform"
"$engine/Build/BatchFiles/RunUAT.sh" BuildCookRun "-project=$root/Vision.uproject" -target=Vision "-platform=$platform" -clientconfig=Shipping \
    -build -cook -stage -pak -iostore -compressed -distribution -nodebuginfo -NoBootstrapExe -nop4 -utf8output -unattended "-stagingdirectory=$stage"

if [ "$platform" = Mac ]; then
    app=$(find "$stage/Mac" -maxdepth 1 -name '*.app' | head -1)
    [ -n "$app" ] || { echo "There is no .app in $stage/Mac" >&2; exit 1; }
    if [ "$app" != "$stage/Mac/Vision.app" ]; then mv "$app" "$stage/Mac/Vision.app"; app="$stage/Mac/Vision.app"; fi
    plist="$app/Contents/Info.plist"
    # macOS opens the launcher, and the launcher becomes the game.
    cp "$root/Launcher/Bin/VisionStart" "$app/Contents/MacOS/"
    /usr/libexec/PlistBuddy -c 'Set :CFBundleExecutable VisionStart' "$plist"
    /usr/libexec/PlistBuddy -c "Set :CFBundleShortVersionString $version" "$plist" || true
    cp "$root/LICENSE" "$root/THIRD_PARTY_NOTICES.md" "$root/PLAYER_LICENSE.txt" "$app/Contents/Resources/"
    host=$(find "$app" -name PianoHost -type f | head -1)
    pack=$app
else
    app="$stage/Linux"
    cp "$root/Launcher/Bin/VisionStart" "$root/LICENSE" "$root/THIRD_PARTY_NOTICES.md" "$root/PLAYER_LICENSE.txt" "$app/"
    host="$app/Vision/Instrument/Bin/PianoHost"
    pack=$app
fi
[ -f "$host" ] || { echo 'The sound program is not in the package' >&2; exit 1; }
chmod +x "$host"
if [ "$platform" = Mac ]; then
    # Good on this Mac only. For other people's Macs it needs a Developer ID and Apple's check.
    codesign --force --deep --sign - "$app"
fi
for bad in '*Interpretation.model' '*rhythm-model.bin' 'ENABLED' '*.npz' '*.dSYM' '*.debug'; do
    found=$(find "$app" -name "$bad" | head -1)
    [ -z "$found" ] || { echo "Must not ship: $found" >&2; exit 1; }
done
du -sh "$app"
if command -v vpk >/dev/null; then
    vpk pack --packId demarrid.Vision --packVersion "$version" --packDir "$pack" --mainExe VisionStart --packTitle Vision --channel "$channel" \
        $( [ "$platform" = Mac ] || echo "--icon $root/docs/site/icon.png" ) --outputDir "$root/Release/Out-$platform"
else
    echo 'For an installer too: dotnet tool install -g vpk --version 1.2.161'
fi
echo "Try it: $app"
