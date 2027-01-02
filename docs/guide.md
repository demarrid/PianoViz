# Player guide

On a development PC, **Vision Developer** opens the compiled local game directly. **Settings → Updates & extras** shows whether private playback is enabled. Private builds use local profiles under **Interpretation → Recordings**. The public installer excludes them.

While Clock reads a PDF, you can play, use the transport, and change settings. Close settings to see progress or cancel in the lower right. A second import and recording wait until the reader finishes.

Open **Settings** with **F8**. **Master volume** starts at 25% and controls the piano, button clicks and media. Set it to 0% to mute playback. Use **Quit Vision** beside **Done** to close the game.

Everything Vision does, in the order you are likely to need it. [Keyboard shortcuts](keys.md) and [PDF sheet music](pdf-import.md) have their own pages.

Your files are in `%LOCALAPPDATA%\Vision\Saved`. Paste that into the address bar of File Explorer to open it. Where this guide says `Saved`, it means that folder. When you run Vision from its source code, it is the `Saved` folder of the project.

## Start

Vision shows a branded loading screen while the first studio map initializes. The moving indicator is indeterminate rather than an estimated percentage; the screen dismisses automatically when loading completes.

1. Plug in your digital piano over USB before you start Vision, or press **Rescan** afterwards. Without one, turn on the computer keys and play on A S D F G H J K L.
2. Play. Notes rise from the keys. **F4** records a take and finishes it.
3. Or open a file, as described next.

## Open a score

1. Click the folder icon or press **F2**
2. Select a `.mid` or `.musicxml` file, such as one that MuseScore exports. For a PDF, see [PDF sheet music](pdf-import.md).
3. Press **Play**, and slow the tempo or drag the timeline as needed

## Music theory

Press **Shift+H** while the sheet music is shown, or choose **Music theory** under Settings, Sheet music, to read what the music does with the sheet. **Numerals** writes the key at every change and Roman numerals under the bass staff, with inversion figures, secondary dominants such as V7/V, leading-tone chords, the Neapolitan, borrowed chords and augmented sixths, and the cadence where a phrase closes. **Chord symbols** writes symbols such as G7/B above the treble staff. **Rhythm** writes the habit of each section, such as "right hand: triplet eighths", and marks hemiolas. Select any combination, or deselect all three to turn theory off; Shift+H cycles the eight combinations. It works for any score, MIDI file or PDF. The PDF reader uses the same analysis to catch notes that contradict the piece. See [Tools/PdfScores/Reader/THEORY.md](../Tools/PdfScores/Reader/THEORY.md).

## Sound

Press **V** or the speaker icon beside the interpretation slider. This is the piano, the room and the recording, never the playing: notes, speed, loudness of each note and pedal stay the same with every sound. It works in As written, Expressive and when you play yourself.

* **Age**, **Lid**, **Room**, **Distance** and **Recording** are the five main controls. **All controls** opens the rest, from worn hammers to the crackle of an old disc.
* Choose a place, such as a practice room, a concert hall from the tenth row or an old broadcast. These work with any piece and any interpretation. **Blend with...** mixes two, and **Save as** keeps your own.
* **All music** and **This piece** choose what you are changing. A piece remembers its own sound.
* Press **Q** to compare your sound with Neutral at equal loudness and at the same place in the music.
* **As the style likes** is the start: the interpretation style may colour the piano a little, as before. Once you choose a sound, styles leave it alone.
* **Follow the room on screen** gives the recital hall, living room, upright and library scenes a sound of their own. It is off at first.

Your sounds are in `Saved/Vision/Sounds.json`.

## Interpretation

Press **I** or the slider icon beside **Expressive**. Every change is worked out in the background and joins at the next beat, so the music keeps its place, speed and pedal. As written, live playing and recording are never affected.

* **Style** has 19 presets, from Faithful and Mechanically Precise to Romantic and Highly Expressive. Star the ones you like, blend one into another, or save, rename, import and export your own. **A** and **B** hold two complete interpretations. Press **C** to compare them at the same place in the music.
* **Controls** shows the most useful sliders, or all 58 under **All controls**: timing, dynamics, articulation, pedal and interpretation. How the piano itself sounds has its own panel, **Sound**. Hover for what a slider does. The arrow beside a changed slider resets it.
* **Pieces** lists the pieces and movements of a collection such as Liszt's S.139, with their tempo. Play one, repeat it, or play the whole book. Under **Correct this piece** you can split, join, rename, move the beginning or set the tempo. Corrections survive a new import, and each can be undone.

The buttons at the top choose what you are changing: all music, this piece, or this sheet. **Another take** plays the same interpretation with new small variations. The lock keeps one take exactly the same every time.

Your own presets, settings and corrections are in `Saved/Vision/Interpretation`. The performer works from rules about the score. It uses no recording of any pianist.

## Settings and cinematic playback

Use **Settings** (F8) to customise the piano roll, keyboard, sheet music, effects, playback, audio and cinema. Choose **Rise on strike** to hide upcoming ribbons. How Expressive plays is set under **Interpretation**. The hand and monitor sliders scale MIDI velocity for listening. The recording keeps your original attacks.

To practise at your own pace, press **P** or choose **Playback** and select both hands, left or right under **Guided practice**. The roll stops on the selected notes. Play the pitches shown above the keyboard to advance. Only your live notes sound in this mode. For normal playback with one part muted instead, use **Hands that play back** on the same page.

### Presets and autosave

Press **F5** to choose a preset or enter a name and click **Save preset**. Use **Update** to select an existing name, then **Update preset** to replace its settings. The six built-in presets stay available after resetting settings. Presets store appearance, keyboard, timing and velocity settings. They leave the current score, loop, playback speed, lighting engine and devices in place.

Changes autosave locally after a short pause. The active setup and named presets live in `Saved/Vision/Studio.json`. The previous valid setup is retained in a backup file. Use **Hands & takes** to manage MIDI recording autosave. It writes one file per take under `Saved/Vision/Takes`, updating it every five seconds when new events arrive and once more on finish. **Ctrl+S** saves the current take while recording, or exports the loaded performance as a new MIDI file. MIDI export captures performance timing, dynamics and pedal events. The practice speed and monitoring adjustments stay separate. Choose **Open a take** under **Hands & takes** to browse the folder, or use **F2**.

### Rendered pianos

Open **F8 → Cinematic** and select **Stage Grand**, **Home Grand**, **Home Upright** or **Grand Library**. Click **Done** and play live or press **Space** with a take loaded. Each scene shows physical key motion without ribbons, key lights, sparks or score overlays. Move the mouse to bring back the controls. **F9** leaves or returns to the selected view. **Score view** restores notation and any loaded video. The same four rooms can stand behind the score, see below. Selecting a background video switches back to score view.

The camera defaults to **Fixed**. **Slow pan and zoom** follows a 48-second spline across the 16:9 render, timed to playback so it pauses and seeks with the piece. This is a digital crop. 

### Cinematic playback

1. Import a score or finish a recording. Pick **As written** or **Expressive**.
2. Select **Score view** under **F8 → Cinematic** to see the animated score, or open **Settings → Cinematic** to add local media.
3. Under **Behind the score** pick a room, or choose **Video or audio** for a file of your own. It loops beside the score at its own pace. Choose **Follow a recording** for a video or audio recording of the same music. The first match analyzes the soundtrack locally and may take a little while. A successful match rewinds the piece. Click **Done** and press **Space**.
4. Move the mouse to show the hidden controls or click a staff to seek. F9 restores the normal view and keeps the matched timing. Choose **Clear** in Cinematic settings to remove the media and restore the original timing.

The file is what you hear, and Felt stays silent for the piece while the notes follow the file's clock. Your own playing still sounds. **Sound with a file** can mix both or keep the piano only. Felt takes over again if a file has no sound, cannot be played at the chosen speed or stops. Only a matched file lines up with the notes.

Both the main sheet and the cinematic score share the **Sheet appearance (shared)** controls under **Sheet music** and **Cinematic**. **Notes** (M) are Always shown, Appear when played, or are Faded, then lit. Faded notes stay lit once played. When a repeat goes back, the notes it plays again fade and wait for their next attack. **Moving line** sweeps through the bar (N toggles it in cinema; outside cinema, N shows or hides the main sheet). **Played-note colour** chooses the original adaptive tints, the piano palette, a custom colour or **Match stem**. Dynamics, Roman numerals and chord labels fade or appear with their notes. Main view starts with one system per page and cinematic view with two. You can change each separately. **Main view: measures / system** and **Cinematic: measures / system** independently cap the measures on each line (Auto fits naturally; dense music can wrap earlier). Adaptive paper preserves the original light strip and ivory cinematic ink. **Attack glow** (cinematic only) sets the light around struck notes, which grows with velocity. **Full glow** lights the staff, clefs, title and played notes on marked attacks only; waiting faded notes (and notation linked to them) stay faded. Staccato is weakest, then sforzando, tremolo and accents. The light grows with velocity and the number of marked notes struck together. Scores without these marks, such as plain MIDI files, have no full glow. Turn off **Animated controls** under **Light & effects** for a still interface.

The matcher uses the recording's pitches and attacks to retime the selected take, including note releases and pedals. It keeps the take's dynamics. A matched sound file can accompany a separate background video. **Media offset** shifts the file in milliseconds, with positive values playing a later moment. Local media and matches last for the session. A new piece clears its predecessor's match.

For video, use an H.264 MP4 supported by Windows Media Foundation. Audio can be M4A, AAC, WAV or WMA. MP3, FLAC and Ogg are converted with FFmpeg into `Saved/Cinematic` the first time. Matching, and these conversions, need the **Recording matcher** from Settings, Updates & extras. The matcher caches pitch features under `Saved/Cinematic`. Basic score playback and backgrounds work without it.

Use a clear piano soundtrack and the same order of sections and repeats. Silent footage works as a background. The matcher needs an existing score or take and at least three distinct attacks. Chords share timing anchors. Room noise, long introductions, missed score notes and different cuts can reduce accuracy. Use the preview to check the result.

## Updates and extras

**Settings, Updates & extras** shows the version you have. Once a day at most, Vision looks for a newer one when it starts, and tells you only when there is one. It is installed when you press **Update and restart**, never by itself. Offline, nothing changes.

Extras are downloads that most people do not need: two readers for PDF sheet music, and the matcher that lines a recording up with the notes. Each says its size first and can be cancelled, continued and removed.

### Go back to an earlier version

1. Turn off the daily check under **Settings, Updates & extras**.
2. Uninstall Vision in Windows Settings. Choose **No** when it asks about your saved work.
3. Download the Setup file of the version you want from the [releases](https://github.com/demarrid/Vision/releases) and run it.

### Remove Vision

Uninstall it in Windows Settings, under Apps. It asks whether to delete your saved work too, and keeps it unless you choose **Yes**.
