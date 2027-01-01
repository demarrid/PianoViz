# Vision — UE5 MIDI Piano Visualizer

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
| Playback mode    | Notes fall from above, blue for the left hand, green for the right |
| Transport        | Pause, timeline, tempo and restart                          |
| Recording        | Capture your performance; play it back immediately          |
| Sheet music      | Engraved grand staff that follows playback                  |
| MIDI file import | Standard MIDI File (.mid) parser                            |
| MusicXML import  | MuseScore / Finale XML export (.xml / .musicxml)            |
| Virtual sheets   | Play one piece or passage out of a longer score             |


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

`Play-Vision.ps1` expects the engine in `$HOME\Epic Games\UE_5.9`. Edit the path there if yours is elsewhere.

---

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

---

## Editor Setup (one-time)

### Create the level

1. **File → New Level → Basic** (or Empty Level)
2. Save it as `/Game/PianoVizLevel.PianoVizLevel`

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

### HUD and GameMode

Set **Default GameMode** to **VisionGameMode** in **Project Settings** under **Maps & Modes**. The GameMode builds the HUD, settings, preset browser, sheet and timeline directly in C++.

---

## Controls


Every key lives in one table, `Source/Vision/UI/VisionActions.cpp`. The Shortcuts page (F1) and every tooltip are written from it, and a check at startup reports two commands on one key or a command on a letter of the computer piano. With a panel open, only Esc, Space, F1, the panel keys, Ctrl+S and that panel's own keys act, and the computer piano is silent.

| Key | Action | Where |
| --- | --- | --- |
| Space | Play or pause | Also with a panel open, not while recording |
| Left arrow, Right arrow | Back or forward 5 seconds | During playback |
| Home | Go to the beginning | During playback |
| Down arrow, Up arrow | Slower or faster (speed in playback, grid tempo live) | |
| B | Switch between As written and Expressive | |
| P | Change guided practice: Off, Both hands, Left, Right | |
| Backspace | Return to live playing | |
| [ and ] | Mark where the loop starts and ends. Setting the end turns the loop on | |
| R, \ | Turn the loop on or off, clear the loop | |
| N | Show or hide the sheet music | Outside cinematic mode |
| N | Show or hide the moving line | In cinematic mode |
| M | Change how notes are shown: Always shown, Appear when played, Faded, then lit | |
| Z, X | Computer piano: octave down or up | |
| 1 to 6 | Apply a built-in preset, with Undo | With no panel open |
| Ctrl+Z | Undo the last preset or reset | Also in Settings |
| Shift+H | Music theory with the sheet: Off, Numerals, With chords, With rhythm | While the sheet music is shown, not while recording |
| F1 | Keyboard shortcuts | Also with a panel open |
| F2 or Ctrl+O | Open a file | |
| F3 | Sheets: saved passages | Also with a panel open |
| F4 | Record a take, or finish it | |
| Ctrl+S | Save the take as MIDI and save settings | Also with a panel open |
| F5 | Presets | Also with a panel open |
| F6, F7 | Change the lighting, perspective sky view | |
| F8 | Settings | Also with a panel open |
| F9 | Cinematic mode | |
| I, V | Interpretation panel, Sound panel | Also with a panel open |
| Q | Compare the sound: yours, Neutral, the recording | Also in the Sound panel |
| C | Swap the two interpretations being compared | Also in the Interpretation panel |
| Page Up, Page Down | Previous or next piece of a collection | Also in the Interpretation panel |
| Esc | Close the panel, or leave cinematic mode, or dismiss a message | |

The computer piano plays A S D F G H J K L (white keys) and W E T Y U O (black keys) while **Play with computer keys** is on and no panel is open. A letter held with Ctrl, Alt or Shift is a command, never a note.

Click the play icon to start and the pause icon to hold the current position. Hover over a control for its shortcut. Drag the timeline to any point, or click a place in the sheet music to play from there: the cursor turns into a hand and a faint line shows where you would land. In playback the transport shows the speed as a share of the written tempo, in steps of 5% from 25% to 200%, with the resulting tempo under it; the round arrow beside it goes back to 100%. In live mode the same buttons set the grid tempo of the measure lines. Every key and button says what it did in a short message under the transport.

Choose **As written** (Straight) or **Expressive** (ML) in the top bar. The first time you use Vision, scores open in ML and MIDI files and recordings open in Straight. Clicking either option saves your preference for future imports and sessions. You can switch while paused or playing. The transport stays on the same musical beat at the same speed. Recording and matching to a video lock the choice until you finish recording or clear the match.

* **Straight** sends original MIDI or recorded timings, velocities and pedals to Felt. A printed score follows its written rhythm and explicit tempo changes, plays its repeats, and sounds trills, turns, mordents and tremolos in even note values.
* **ML** plays the way you choose under **Interpretation**, with a model trained on recordings of pianists. The falling notes and sheet highlights follow that performance, including individual attacks in trills and tremolos. The staff rounds rhythms for readability.
* Live playing and recording always use direct input. Switching playback leaves the original take intact.

Hand colors come from the staves of a MusicXML or PDF score. In a MIDI file they come from track names such as "Left hand", or from two keyboard tracks. When a note has no hand assignment, the keyboard split determines its hand. Choose Pitch for a separate colour per note name.

The music font is [Bravura](https://github.com/steinbergmedia/bravura), under the SIL Open Font License in `Content/Fonts/Bravura-OFL.txt`.


---

## Music theory

Press **Shift+H** while the sheet music is shown, or choose **Music theory** under Settings, Sheet music, to read what the music does with the sheet. **Numerals** writes the key at every change and Roman numerals under the bass staff, with inversion figures, secondary dominants such as V7/V, leading-tone chords, the Neapolitan, borrowed chords and augmented sixths, and the cadence where a phrase closes. **With chords** adds chord symbols such as G7/B above the treble staff. **With rhythm** adds the habit of each section, such as "right hand: triplet eighths", and marks hemiolas. It works for any score, MIDI file or PDF. The PDF reader uses the same analysis to catch notes that contradict the piece. See [Tools/PdfScores/Reader/THEORY.md](Tools/PdfScores/Reader/THEORY.md).

## Sound

Press **V** or the speaker icon beside the interpretation slider. This is the piano, the room and the recording, never the playing: notes, speed, loudness of each note and pedal stay the same with every sound. It works in Straight, ML and when you play yourself.

* **Age**, **Lid**, **Room**, **Distance** and **Recording** are the five main controls. **All controls** opens the rest, from worn hammers to the crackle of an old disc.
* Choose a place, such as a practice room, a concert hall from the tenth row or an old broadcast, or a sound that was fitted to one of your recordings. These work with any piece and any interpretation. **Blend with...** mixes two, and **Save as** keeps your own.
* **All music** and **This piece only** choose what you are changing. A piece remembers its own sound.
* Press **Q** to compare your sound with Neutral, and with the original recording where there is one, at equal loudness and at the same place in the music.
* **As the style likes** is the start: the interpretation style may colour the piano a little, as before. Once you choose a sound, styles leave it alone.
* **Follow the room on screen** gives the recital hall, living room, upright and library scenes a sound of their own. It is off at first.

Your sounds are in `Saved/Vision/Sounds.json`. The lid of a fitted sound is a guess, because a recording does not tell it for certain.

## Interpretation

Press **I** or the slider icon beside **ML**. Every change is worked out in the background and joins at the next beat, so the music keeps its place, speed and pedal. Straight, live playing and recording are never affected.

* **Style** has 18 presets, from Faithful and Mechanically Precise to Romantic and Highly Expressive. Star the ones you like, blend one into another, or save, rename, import and export your own. **A** and **B** hold two complete interpretations. Press **C** to compare them at the same place in the music.
* **Controls** shows the most useful sliders, or all 52 under **All controls**: timing, dynamics, articulation, pedal and interpretation. How the piano itself sounds has its own panel, **Sound**. Hover for what a slider does. The arrow beside a changed slider resets it.
* **Recordings** lists the recordings that were studied. **Hear it** plays the recording while the score follows. **Share in the performance** makes ML play after that pianist, and several recordings of one work can be mixed. **Follow recording** sets how closely. **Add a recording** or **Search my folder** finds out which piece and which bars a new file holds, even if it is only part of the score. When Vision is not sure it asks you.
* **Pieces** lists the pieces and movements of a collection such as Liszt's S.139, with their tempo. Play one, repeat it, or play the whole book. Under **Correct this piece** you can split, join, rename, move the beginning or set the tempo. Corrections survive a new import, and each can be undone.

The buttons at the top choose what you are changing: everywhere, only this piece, or only this section. **Another take** plays the same interpretation with new small variations. The lock keeps one take exactly the same every time.

Your own presets, settings and corrections are in `Saved/Vision/Interpretation`. Original recordings are only ever read. Finding pieces and studying recordings needs the Python environment under `Saved/Omr` and FFmpeg. Without them ML still plays with the trained model in `Content/Performance`. [Tools/Performance](Tools/Performance/README.md) explains the training, the measurements and what the model does not do well.

---

## Settings and cinematic playback

Use **Settings** (F8) to customise the piano roll, keyboard, sheet music, effects, playback, audio and cinema. Choose **Rise on strike** to hide upcoming ribbons. How ML plays is set under **Interpretation**. The hand and monitor sliders scale MIDI velocity for listening. The recording keeps your original attacks.

To practise at your own pace, press **P** or choose **Playback** and select both hands, left or right under **Wait for notes**. The roll stops on the selected notes. Play the pitches shown above the keyboard to advance. Only your live notes sound in this mode. For normal playback with one part muted instead, use **Hands that play back** on the same page.

### Presets and autosave

Press **F5** to choose a preset or enter a name and click **Save preset**. Use **Update** to select an existing name, then **Update preset** to replace its settings. The six built-in presets stay available after resetting settings. Presets store appearance, keyboard, timing and velocity settings. They leave the current score, loop, playback speed, lighting engine and devices in place.

Changes autosave locally after a short pause. The active setup and named presets live in `Saved/Vision/Studio.json`. The previous valid setup is retained in a backup file. Use **Hands & takes** to manage MIDI recording autosave. It writes one file per take under `Saved/Vision/Takes`, updating it every five seconds when new events arrive and once more on finish. **Ctrl+S** saves the current take while recording, or exports the loaded performance as a new MIDI file. MIDI export captures performance timing, dynamics and pedal events. The practice speed and monitoring adjustments stay separate. Choose **Open a take** under **Hands & takes** to browse the folder, or use **F2**.

### Rendered pianos

Open **F8 → Cinematic** and select **Stage Grand**, **Home Grand**, **Home Upright** or **Grand Library**. Click **Done** and play live or press **Space** with a take loaded. Each scene shows physical key motion without ribbons, key lights, sparks or score overlays. Move the mouse to bring back the controls. **F9** leaves or returns to the selected view. **Score view** restores notation and any loaded video. The same four rooms can stand behind the score, see below. Selecting a background video switches back to score view.

The camera defaults to **Fixed**. **Slow pan and zoom** follows a 48-second spline across the 16:9 render, timed to playback so it pauses and seeks with the piece. This is a digital crop. New camera angles require another bake. See [Rendering.md](Rendering.md) for the scene source and diagnostics.

### Cinematic playback

1. Import a score or finish a recording. Pick Straight or ML.
2. Select **Score view** under **F8 → Cinematic** to see the animated score, or open **Settings → Cinematic** to add local media.
3. Under **Behind the score** pick a room, or choose **Video or audio** for a file of your own. It loops beside the score at its own pace. Choose **Match performance** for a video or audio recording of the same music. The first match analyzes the soundtrack locally and may take a little while. A successful match rewinds the piece. Click **Done** and press **Space**.
4. Move the mouse to show the hidden controls or click a staff to seek. F9 restores the normal view and keeps the matched timing. Choose **Clear** in Cinematic settings to remove the media and restore the original timing.

The file is what you hear, and Felt stays silent for the piece while the notes follow the file's clock. Your own playing still sounds. **Sound with a file** can mix both or keep the piano only. Felt takes over again if a file has no sound, cannot be played at the chosen speed or stops. Only a matched file lines up with the notes.

The score view has its own look under **Cinematic** and **Sheet music**. **Notes** (M) are Always shown, Appear when played, or are Faded, then lit. Faded notes stay lit once played. When a repeat goes back, the notes it plays again fade and wait for their next attack. **Moving position line** (N) sweeps through the bar. **Attack glow** sets the light around struck notes, which grows with velocity. **Full glow** lights every staff line, clef, beam and title on marked attacks only. Staccato is weakest, then sforzando, tremolo and accents. The light grows with velocity and the number of marked notes struck together. Scores without these marks, such as plain MIDI files, have no full glow. Turn off **Animated controls** under **Light & effects** for a still interface.

The matcher uses the recording's pitches and attacks to retime the selected take, including note releases and pedals. It keeps the take's dynamics. A matched sound file can accompany a separate background video. **Media offset** shifts the file in milliseconds, with positive values playing a later moment. Local media and matches last for the session. A new piece clears its predecessor's match.

For video, use an H.264 MP4 supported by Windows Media Foundation. Audio can be M4A, AAC, WAV or WMA. MP3, FLAC and Ogg are converted with FFmpeg into `Saved/Cinematic` the first time. Install Python 3.10+, NumPy, SciPy and FFmpeg on PATH for matching. The matcher caches pitch features under `Saved/Cinematic`. Run `python Tools/Cinematic/test_align.py` for local regression checks. Basic score playback and backgrounds work without Python.

Use a clear piano soundtrack and the same order of sections and repeats. Silent footage works as a background. The matcher needs an existing score or take and at least three distinct attacks. Chords share timing anchors. Room noise, long introductions, missed score notes and different cuts can reduce accuracy. Use the preview to check the result.

## Importing a score for practice

1. Click the folder icon or press **F2**
2. Select a `.mid` or `.musicxml` file (export from MuseScore, IMSLP MIDI files, etc.)
3. Press **Play**, and slow the tempo or drag the timeline as needed

---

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



## Importing sheet music on Windows

Press **F2**, open a PDF of printed sheet music, then press **Play** when the note count appears. MIDI and uncompressed MusicXML work too. Import sets the Play button to the imported piece. Finishing a new recording switches it back to that recording.

When you open a PDF, Vision asks which reader to use. A progress bar then shows the current step. Everything runs on this computer.

- **Clock** is the default and the more accurate reader. The first time, it reads the whole PDF with Python and the graphics card, even if you open only one section, so a long book takes a while. The reading is kept in `Saved/PdfScores/<hash>_clock` and later opens quickly. It needs the Python environment and models under `Saved/Omr`, which are not in this repository. See [how it works and what it still gets wrong](Tools/PdfScores/Reader/CLOCK.md).
  The sheet shows the printed page set again: its bars and lines, repeats and endings, slurs, dynamics, ornaments, tremolos and headings. Playback takes the repeats, endings, D.C., D.S. and Coda, and the playhead goes back with the music, in ML playback too. Covers and pages of text are skipped and named. A page of music that cannot be read stops the import with its number.
- **Audiveris** is the earlier reader. Vision offers it when Clock is not set up or cannot read the file. The rest of this section is about Audiveris.

On the command line, `-AudiverisScore` always uses Audiveris. `-ClockScore`, `-JointScore`, `-PulseScore` and `-VisualScore` use only a reading that was made earlier.

Audiveris recognition uses [Audiveris 5.11.0](https://github.com/Audiveris/audiveris/releases/tag/5.11.0). On a fresh checkout run `Tools\Setup-Pdf.ps1` once in PowerShell. It downloads and verifies the Windows console release and extracts it under Tools. No separate Java setup is needed.

Allow several minutes for a new score. Vision reads pages independently and shows the page count during import. It stores MusicXML for each page in `Saved/PdfScores/<hash>_pages`. An interrupted import can resume from the pages already saved. A PDF with multiple movements plays in page order.

Vision retries failed pages with different recognition settings. It can also check small, dense print at higher resolution when the first pass appears to have missed beams. It compares the readings before replacing a usable result. Oversized pages are read at the highest resolution that Audiveris accepts.

Audiveris finds the notes, and Vision then works out when each is played. A small neural network in `Tools/PdfScores/rhythm-model.bin` rates the possible beat of every chord and the step to the next one. One Viterbi search picks the time signature across the bars, and another picks the most probable rhythm inside each bar. This runs on the CPU and only on PDF imports. Without the model file Vision falls back to a simpler repair and logs a warning. Whole bars of triplets printed without a 3 are the most common remaining rhythm mistake.

If a page is incomplete, import the same PDF again to retry it. A separate warning lists pages where the reader found no staves, which can include title pages. Check those page numbers against the score. Diagnostics are in the PDF cache folder. To correct a page by hand, save a copy of its MusicXML outside the cache, edit it in a notation editor and open that copy directly. Opening an individual MusicXML file plays only that file.

Dense passages, octave signs and scanned markings can still be misread. Playback follows recognized tempo changes, grace notes, pedals, phrasing and dynamics. The default tempo is 120 BPM when no marking is recognized. MIDI files and recordings keep their original event data for Straight playback. See [Felt playback and sound](Instrument/README.md) for listening controls, sound sources, builds and offline tests.

### Virtual sheets

Mark off one piece or passage of a score and open it like a score of its own. Audiveris reads only the pages of that section. Clock reads the whole file once, and then every section opens quickly.

1. Click **Import score** and pick the PDF. A PDF with more than 12 pages, or one that already has sheets, opens in the **Sheets** panel. Use **Sheets → Open file** for anything else.
2. Click the first page of the piece, then the last. *Feux follets* is pages 29 to 39 of a 116-page S.139, for example.
3. If a piece shares its first or last page with another, drag the line on the large page. The cut falls between systems.
4. Type a name and click **Save and open**. **Save** keeps the panel open to mark the next piece. **Whole score** imports everything.

For MIDI and MusicXML files, enter the first and last bar, or move playback to the place and click **Use playback position**. The tempo, dynamics, key and pedal in force at the cut carry over.

Saved sheets are listed in the panel. Each one refers to the original file, so keep that file where it is. The list is in `Saved/VirtualSheets.json`. Whole imports and sheets share the pages already read.

### Checking PDF imports

After building VisionEditor, run the headless checks from the project directory with Python 3. The scripts use the standard library. Supply local score files and, for accuracy measurements, matching partwise MusicXML.

```powershell
python Tools\PdfScores\verify.py --repeat "C:\Scores\example.pdf"
python Tools\PdfScores\score.py "Saved\PdfChecks\verify-EXAMPLE\01-example.notes" "C:\Scores\reference.musicxml"
```

Use the output directory printed by `verify.py`. It checks for failed pages, invalid events and unreleased keys or pedals. With `--repeat` it checks that the second import reuses the cache and writes identical notes and events. The commandlet's optional `-Notes=` file contains the zero-based bar number, offset and duration in quarter notes, and MIDI pitch.

`python Tools\PdfScores\Reader\route_test.py` checks the order in which repeats, endings and jumps are played. `-ProbeScore=<file> -ProbeSheet=<folder>` in an offscreen game run draws the sheet for `round_trip.py`, which compares it with the scanned page.

`python Tools\PdfScores\test_sections.py` checks that sections of generated MIDI and MusicXML files play exactly what those bars of the whole file hold. The commandlet takes a section as `-Pages=29-39`, with `-From=` and `-To=` as shares of the page height, or as `-Bars=9-24`.

`score.py` accepts one or more reference movements in order. It aligns bars by pitch content, then measures pitch and onset F1 within each aligned bar. Each onset matches at most once, within one step on a 16-step-per-quarter grid. Simultaneous unisons count once. Grace notes and tied continuations are excluded from the reference. Unmatched notes count against the score. This measures written pitch and beat placement. It does not assess duration, expression, tempo or audio quality.

### Studio regression checks

In a silent offscreen game run with the editor closed, use `-game -RenderOffscreen -PreviewFrame -nosound -NoMIDI` and one of the following combinations. The game captures the frame at five seconds and exits at nine. Studio writes go to `Saved/Tests/VisionStudio`.

- `-ProbeActions` runs the check of the table of actions and quits. Look for `Action table check passed`. The check also runs at the start of every non-shipping game.
- `-ProbeToasts` shows one message of each kind under the transport, and `-ProbeEmpty` shows the card that offers three ways to start in live mode, for screenshots.
- `-ProbeControls` exercises F4, the computer keyboard, Ctrl+S, the preset panel, guided practice and MIDI reimport. Look for the Studio check results in the log.
- `-ProbeSaveStudio -ProbePreset=4 -ProbeSettings=4` saves a test workspace and opens the preset browser. In a second run use `-ProbeLoadStudio` and check the restart result.
- Add `-ProbeReader` with a PDF as `-ProbeScore` to show the reader card, or `-ProbeReaderOpen` to answer it and show the progress bar. `-PreviewAt=<seconds>` moves the capture.
- Add `-ProbeScore="<local test file>" -ProbePlayback` and optionally `-ProbeLoop` or `-ProbeGuided` to check playback. With `-ProbeSaveStudio` the loaded performance is exported to the test Takes folder.
- `-ProbeSounds -ProbeSaveStudio` checks choosing, blending, saving and deleting sounds, and `-ProbeSounds -ProbeLoadStudio` in a second run that they survived. `-ProbeSoundPanel` opens the panel, `-ProbeSound=church` or `-ProbeSound="1 age=1"` sets a sound and `-ProbeUseML=1` chooses ML.
- `-ProbeInterpretation=0` to `3` opens a tab of the interpretation panel, with `-ProbeAdvanced` for every control.
- `-ProbeLook="(Room=1,ScoreNotes=1,bScoreLine=True,bFullGlow=True)"` sets any preference. `-ProbeCinema` opens the score view. With `-ProbeMedia=<file>`, and `-ProbeMatch` for a performance, `-ProbeSync` logs how far the file and the notes are apart. `-ProbeResume` pauses, scrubs, resumes and jumps on the way.
- `-ProbeSwitching` changes presets, sliders, mode, speed and position while a score plays, and `-ProbeBook` checks presets, corrections, single pieces and following a recording. It wants a collection, for example `-ProbeSections="<S.139 PDF>" -ProbePages=3-115 -ProbeTitle=S139 -ProbeOpen -ProbeSaveStudio -ProbeLoadStudio`. Look for `Switching` and `Book` in the log.
- `-ProbeWire=<file>` writes down what the instrument was told. Check it with `Tools/Performance/check_wire.py`. `-ProbeCapture=<file.wav>` has the real instrument play into a file. Leave out `-nosound` to test following a recording. It stays silent offscreen.
