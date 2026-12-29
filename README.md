# PianoViz — UE5 MIDI Piano Visualizer

Real-time 3D piano visualizer for Unreal Engine 5.9.
See [Rendering and controls](Rendering.md) for the local launcher, lighting modes and GPU checks.
Connect your digital piano via USB/MIDI and see notes come alive with
PBR glossy keys, Lumen reflections, Niagara particle bursts, and
Synthesia-style falling/rising note bars.

---

## Features


| Feature          | Details                                                     |
| ---------------- | ----------------------------------------------------------- |
| 3D PBR keyboard  | 88 keys, ivory/ebony materials, Lumen shadows, per-key glow |
| Live mode        | Notes rise from the keyboard as you play                    |
| Playback mode    | Notes fall from above (Synthesia style)                     |
| Recording        | Capture your performance; play it back immediately          |
| Sheet music      | Scrolling grand staff with note highlighting                |
| Score matching   | Tolerance-window detection; green = correct, red = wrong    |
| MIDI file import | Standard MIDI File (.mid) parser                            |
| MusicXML import  | MuseScore / Finale XML export (.xml / .musicxml)            |


---

## Prerequisites

- **Unreal Engine 5.9** (installed via Epic Games Launcher)
- **Visual Studio 2022** with the **Desktop development with C++** workload
(Game dev workload is not enough — you need the native C++ tools)
- A MIDI-capable digital piano connected via USB

---

## Not in this repository

- **Felt sound bank and binaries.** `Instrument/Felt.bank` is too large for GitHub, and the JUCE builds are not redistributed. Build both with the steps in [Instrument/README.md](Instrument/README.md).
- **Audiveris**, used for PDF import. Run `Tools\Setup-Pdf.ps1` to download it.
- **Visual Studio project files.** Generate them as described below.

`Play-PianoViz.ps1` expects the engine in `$HOME\Epic Games\UE_5.9`. Edit the path there if yours is elsewhere.

---

## First-time Setup

### 1. Generate Visual Studio project files

Right-click `PianoViz.uproject` → **Generate Visual Studio project files**

Or via command line:

```bat
"C:\Program Files\Epic Games\UE_5.9\Engine\Binaries\DotNET\UnrealBuildTool\UnrealBuildTool.exe" ^
  -projectfiles ^
  -project="C:\Repositories\PianoViz\PianoViz.uproject" ^
  -game -rocket -progress
```

### 2. Compile

Open `PianoViz.sln` in Visual Studio 2022, set configuration to
**Development Editor | Win64**, press **Ctrl+Shift+B**.

### 3. Open in UE5 Editor

Double-click `PianoViz.uproject`. The editor will detect the compiled module.

---

## Editor Setup (one-time)

### Create the level

1. **File → New Level → Basic** (or Empty Level)
2. Save it as `/Game/Maps/PianoVizMain`

### Create materials

You need three materials with these scalar/vector parameters:


| Material        | Params needed                                            |
| --------------- | -------------------------------------------------------- |
| `M_WhiteKey`    | `EmissiveColor` (vec3), `EmissiveIntensity` (scalar)     |
| `M_BlackKey`    | same                                                     |
| `M_FallingNote` | `EmissiveColor`, `EmissiveIntensity`, `Opacity` (scalar) |


Suggested approach:

1. Create a Material, set **Blend Mode = Translucent** on `M_FallingNote`
2. Add **Material Parameter** nodes for each listed parameter
3. Connect `EmissiveColor * EmissiveIntensity` → Emissive pin
4. Use `Opacity` → Opacity pin for `M_FallingNote`
5. For the key materials, add a **Metallic** value of 0.05 (ivory) / 0.15 (ebony)
  and a **Roughness** of 0.2 (white) / 0.1 (black) for the gloss look

### Create the Niagara system

1. **Content Browser → Add → Niagara System → New System from Template → Fountain**
2. Rename to `NS_KeyStrike`
3. In the system, expose **NoteColor** (LinearColor) and **Intensity** (Float) parameters
4. Use `NoteColor` to tint the particle color and `Intensity` to scale spawn rate

### Place APianoManager in the level

1. **Place Actors** panel → search "PianoManager"
2. Drag one instance into the level
3. In the **Details** panel, assign:
  - **White Key Material** → `M_WhiteKey`
  - **Black Key Material** → `M_BlackKey`
  - **Note Bar Material** → `M_FallingNote`
  - **Key Strike Effect** → `NS_KeyStrike`

### Create the HUD widget

1. **Content Browser → Add → User Interface → Widget Blueprint**
2. Base class = **MainMenuWidget**
3. Name it `WBP_MainMenu`
4. In the Widget Designer, create the following named slots:
  - `DeviceComboBox` (ComboBox String)
  - `BtnLiveMode`, `BtnStartRecord`, `BtnStopRecord`,
  `BtnStartPlayback`, `BtnStopPlayback`, `BtnImportScore` (Buttons)
  - `TxtCurrentBeat`, `TxtMode`, `TxtDeviceStatus` (Text Blocks)
  - `SheetMusic` (add a **SheetMusicWidget** user widget — create a Blueprint
  child of `USheetMusicWidget` first if needed)

### Set up the GameMode

1. **Edit → Project Settings → Maps & Modes**
2. **Default GameMode** → `PianoVizGameMode`
3. Open the **PianoVizGameMode Blueprint** (or create one)
4. Set **HUD Widget Class** → `WBP_MainMenu`

---

## Controls


| Key   | Action                           |
| ----- | -------------------------------- |
| R     | Start/stop recording             |
| Space | Start playback of last recording |
| H     | Toggle sheet music overlay       |


---

## Importing a score for practice

1. Click **Import Score** in the HUD
2. Select a `.mid` or `.musicxml` file (export from MuseScore, IMSLP MIDI files, etc.)
3. Switch to **Live** mode and start playing — matched notes highlight green

---

## Project structure

```
Source/PianoViz/
├── PianoVizTypes.h              Shared enums and structs (FNoteEvent, FRecordedEvent)
├── PianoVizGameMode.h/.cpp      GameMode — spawns HUD widget
├── Actors/
│   ├── PianoKeyActor.h/.cpp     One per key; press animation, Niagara burst
│   ├── FallingNoteActor.h/.cpp  Note bar — live (rise) or playback (fall)
│   └── PianoManager.h/.cpp      Spawns 88 keys, hosts MIDI component, sets camera
├── Subsystems/
│   └── NoteManagerSubsystem.h/.cpp  Central state — note routing, record, playback
├── Components/
│   └── MidiInputComponent.h/.cpp    Wraps UE5 MIDIDevice plugin
├── Parsing/
│   └── SheetMusicParser.h/.cpp  SMF MIDI + MusicXML → FNoteEvent array
└── UI/
    ├── SheetMusicWidget.h/.cpp  NativePaint grand-staff renderer
    └── MainMenuWidget.h/.cpp    HUD overlay — device select, mode, import
```



## Importing sheet music on Windows

Choose **Import score**, open a PDF of printed sheet music, then press **Play** when the note count appears. MIDI and uncompressed MusicXML work too. Import sets the Play button to the imported piece. Finishing a new recording switches it back to that recording.

PDF recognition runs locally using [Audiveris 5.11.0](https://github.com/Audiveris/audiveris/releases/tag/5.11.0). On a fresh checkout run `Tools\Setup-Pdf.ps1` once in PowerShell. It downloads and verifies the Windows console release and extracts it under Tools. No separate Java setup is needed.

Allow several minutes for a new score. PianoViz reads pages independently and shows the page count during import. It stores MusicXML for each page in `Saved/PdfScores/<hash>_pages`. An interrupted import can resume from the pages already saved. A PDF with multiple movements plays in page order.

PianoViz retries failed pages with different recognition settings. It can also check small, dense print at higher resolution when the first pass appears to have missed beams. It compares the readings before replacing a usable result. The rhythm repair uses note positions, voices and meter. It runs only on PDF imports.

If a page is incomplete, import the same PDF again to retry it. A separate warning lists pages where the reader found no staves, which can include title pages. Check those page numbers against the score. Diagnostics are in the PDF cache folder. To correct a page by hand, save a copy of its MusicXML outside the cache, edit it in a notation editor and open that copy directly. Opening an individual MusicXML file plays only that file.

Dense passages, octave signs and scanned markings can still be misread. Playback follows recognized tempo changes, grace notes, pedals, phrasing and dynamics. The default tempo is 120 BPM when no marking is recognized. MIDI files and recordings bypass score interpretation. See [Felt playback and sound](Instrument/README.md) for listening controls, sound sources, builds and offline tests.

### Checking PDF imports

After building PianoVizEditor, run the headless checks from the project directory with Python 3. The scripts use the standard library. Supply local score files and, for accuracy measurements, matching partwise MusicXML.

```powershell
python Tools\PdfScores\verify.py --repeat "C:\Scores\example.pdf"
python Tools\PdfScores\score.py "Saved\PdfChecks\verify-EXAMPLE\01-example.notes" "C:\Scores\reference.musicxml"
```

Use the output directory printed by `verify.py`. It checks for failed pages, invalid events and unreleased keys or pedals. With `--repeat` it checks that the second import reuses the cache and writes identical notes and events. The commandlet's optional `-Notes=` file contains the zero-based bar number, offset and duration in quarter notes, and MIDI pitch.

`score.py` accepts one or more reference movements in order. It aligns bars by pitch content, then measures pitch and onset F1 within each aligned bar. Each onset matches at most once, within one step on a 16-step-per-quarter grid. Simultaneous unisons count once. Grace notes and tied continuations are excluded from the reference. Unmatched notes count against the score. This measures written pitch and beat placement. It does not assess duration, expression, tempo or audio quality.
