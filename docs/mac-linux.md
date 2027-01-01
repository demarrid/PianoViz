# macOS and Linux

**Neither is supported yet.** Nobody has built or played the game there, and no download may be offered until somebody has. This page is for getting there, after the Windows version works.

## Where each part stands

| Part | macOS | Linux |
| --- | --- | --- |
| Sound program | Builds on an Apple Silicon computer of GitHub and passes its own check. Nobody has listened to it | Builds and passes its own check. Nobody has listened to it |
| Launcher | Builds, and its download tests pass | The same, and it updated a stand-in from 0.9.0 to 0.9.1 |
| Game | Never compiled | Never compiled |
| Choosing files | Written with the system's own window. Not tried | Written for zenity and KDialog. Not tried |
| Fonts and icons | Come with Vision | Come with Vision |
| MIDI and MusicXML files | Should work | Should work |
| PDF sheet music | Not there. Both readers are set up for Windows | Not there |
| Following a recording | Not there | Not there |
| Your own video behind the score | Unreal's own player. Not tried | Unreal has none for most videos |
| Light | Ray tracing needs an M3 or newer. Others start with the lighter look | Vulkan with SM6 |
| Installer | `vpk` makes one. Other people's Macs refuse it until it is signed and checked by Apple | An AppImage |

The sound is the same: on an emulated ARM processor the sums in `Instrument/Simd.h` differ from Intel's by at most one step of 16 bits.

## On the Mac

Find out first what is there:

```sh
sw_vers -productVersion; uname -m; sysctl -n machdep.cpu.brand_string; df -h / | tail -1
xcodebuild -version; ls "/Users/Shared/Epic Games" 2>/dev/null; cmake --version; git --version
```

You need Unreal Engine 5.9 from the Epic Games Launcher (check its page for the macOS and Xcode versions it wants), Xcode, CMake, Git, and about 100 GB of room. Installing these is yours to do.

```sh
git clone https://github.com/demarrid/Vision.git && cd Vision
git switch mac-linux
git clone --depth 1 --branch 8.0.6 https://github.com/juce-framework/JUCE ../JUCE-8.0.6
# Copy Instrument/Felt.bank from the Windows PC (274 MB) to Instrument/Felt.bank
Instrument/build.sh ../JUCE-8.0.6
Launcher/build.sh
"/Users/Shared/Epic Games/UE_5.9/Engine/Build/BatchFiles/Mac/Build.sh" VisionEditor Mac Development "-Project=$PWD/Vision.uproject" -WaitMutex
"/Users/Shared/Epic Games/UE_5.9/Engine/Binaries/Mac/UnrealEditor.app/Contents/MacOS/UnrealEditor" "$PWD/Vision.uproject" -game -windowed -ResX=1600 -ResY=900
```

Compile errors are likely at the first build, because this code was written without Unreal. Then:

- [ ] The piano sounds, without clicks, with the computer keys and with a digital piano over USB.
- [ ] The picture is right in each lighting (**F6**), and smooth.
- [ ] Open a MIDI and a MusicXML file, mark a passage, record a take, save, quit, and start again.
- [ ] The four rooms, and a video of your own.

Then the package, and the same again in it:

```sh
dotnet tool install -g vpk --version 1.2.161      # needs the .NET SDK
Tools/Release/package.sh ../JUCE-8.0.6
open Release/Stage/Mac/Vision.app
```

## For other people's Macs

macOS blocks an app that Apple has not checked, and since macOS 15 there is no simple way round the warning. Checking needs a membership in the Apple Developer Program, which costs money every year, and signing with your own certificate. That is a decision for later. Until then the Mac version is only for your own Mac.

## On Linux

The same with `Linux` for `Mac`, in Epic's own build of Unreal for Linux. Install `libasound2-dev libfreetype-dev libx11-dev libxrandr-dev libxinerama-dev libxcursor-dev libxcomposite-dev libfontconfig1-dev` for the sound program, and `zenity` or `kdialog` to choose files.
