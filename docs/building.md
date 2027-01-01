# Build Vision from its source code

You need Windows for the whole game. [Releasing](releasing.md) is for making an installer.

## Prerequisites

- **Unreal Engine 5.9** (installed via Epic Games Launcher)
- **Visual Studio 2022** with the **Desktop development with C++** workload
(Game dev workload is not enough — you need the native C++ tools)
- A MIDI-capable digital piano connected via USB

---

## Not in this repository

- **The sound program and its samples.** `Instrument/Felt.bank` is too large for GitHub. Build both with the steps in [Instrument/README.md](../Instrument/README.md).
- **Audiveris**, used for PDF import. Run `Tools\Setup-Pdf.ps1` to download it.
- **Visual Studio project files.** Generate them as described below.

`Play-Vision.ps1` expects the engine in `$HOME\Epic Games\UE_5.9`. Edit the path there if yours is elsewhere.

## First-time Setup

### 1. Generate Visual Studio project files

Right-click `Vision.uproject` → **Generate Visual Studio project files**

Or via command line:

```bat
"C:\Program Files\Epic Games\UE_5.9\Engine\Binaries\DotNET\UnrealBuildTool\UnrealBuildTool.exe" ^
  -projectfiles ^
  -project="C:\Repositories\Vision\Vision.uproject" ^
  -game -rocket -progress
```

### 2. Compile

Open `Vision.sln` in Visual Studio 2022, set configuration to
**Development Editor | Win64**, press **Ctrl+Shift+B**.

### 3. Open in UE5 Editor

Double-click `Vision.uproject`. The editor will detect the compiled module.

### 4. Play

Run `Play-Vision.ps1`, or double-click `Play Vision.cmd`. The level, materials and effects are in Git, and the HUD is built in C++, so the editor needs no setup. [Rendering and controls](../Rendering.md) has the lighting modes and GPU checks.

`Launcher\Build.ps1` builds the small program that fetches extras, so that **Get** works under Settings, Updates & extras. For PDF import alone, `Tools\Setup-Pdf.ps1` is enough.

## Project structure

```
Source/Vision/
├── VisionTypes.h              Shared enums and structs (FNoteEvent, FRecordedEvent)
├── VisionGameMode.h/.cpp      GameMode — spawns HUD widget
├── Actors/
│   ├── PianoKeyActor.h/.cpp     One per key; press animation, Niagara burst
│   ├── FallingNoteActor.h/.cpp  Note bar — live (rise) or playback (fall)
│   └── PianoManager.h/.cpp      Spawns 88 keys, hosts MIDI component, sets camera
├── Subsystems/
│   ├── NoteManagerSubsystem.h/.cpp  Central state — note routing, record, playback
│   └── PlaybackInterpretation.cpp   Changes the interpretation while the music goes on
├── Performance/
│   ├── Interpretation*.h/.cpp   The performer, its controls and presets (no engine code)
│   ├── ScoreMap.h/.cpp          Pieces, movements and sections of a score, and corrections
│   ├── Interpreter.h/.cpp       What the player chose, profiles, import and export
│   ├── PreparedPlayback.h/.cpp  A performance with its ribbons and page, made in the background
│   ├── Strokes.cpp              Grace notes, ornaments and repeated keys, so that every written note is struck
│   ├── ScoreRoute.cpp           From the printed page to the order it is played in: repeats, endings, jumps
│   └── PlaybackPlan.h/.cpp      Events and clock of one performance
├── Components/
│   └── MidiInputComponent.h/.cpp    Wraps UE5 MIDIDevice plugin
├── RollClock.h                  Links audio time to the height of notes and measure lines
├── Notation/
│   └── Engraver.h/.cpp         Lays notes out as a grand staff
├── Parsing/
│   ├── SheetMusicParser.h/.cpp  SMF MIDI + MusicXML → FNoteEvent array
│   ├── ScoreSection.h/.cpp     Virtual sheets: saving them and cutting a score to its bars
│   └── PdfPreview.h/.cpp       Draws PDF pages with Windows
└── UI/
    ├── SheetMusicWidget.h/.cpp  Draws the engraved page and its playback line
    ├── RecitalSections.h/.cpp  Sheets panel: marks sections of a score and lists them
    ├── RecitalInterpretation.h/.cpp  Interpretation panel
    ├── RecitalSound.h/.cpp  Sound panel
    ├── RollNumbersWidget.h/.cpp Measure numbers beside the bar lines
    └── MainMenuWidget.h/.cpp    HUD overlay — device select, mode, import, transport
```

Not listed above: `VisionPaths` knows every folder that Vision reads or writes, `Release/VisionRelease` talks to the launcher, `UI/RecitalRelease.cpp` is its page in Settings, and `Notation/ScorePdf` writes PDF exports. `Launcher/` is a program of its own.

## Public and private builds

The game that players get has nothing in it that was learned from recordings of pianists. The maintainer can switch on experiments with their own recordings in a build of their own: a folder called `Private`, which Git ignores, holds them, and `Vision.Build.cs` turns them on only for the editor build and only when `Private/ENABLED` exists. A packaged game never has them, and `Tools/Release/check_package.py` checks that.
