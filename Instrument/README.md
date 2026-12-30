# Felt for PianoViz

Import a PDF or uncompressed MusicXML score in PianoViz and press **Play**. The performer reads the complete score before playback. It uses the melody, bass, harmony, meter, rests and slurs to shape each phrase. The host queues about 0.4 seconds of events ahead and places notes within the device buffer. Live keys skip that queue.

Choose **Straight** or **ML** in the top bar or press **B**. Both use the same Felt VST3. MIDI import handles format 0 and 1 with ticks per quarter note, including velocity, channel, programs, tempo changes, control changes and pitch bend. Pressure, SysEx and SMPTE timing are unsupported. The live device records keys and the three piano pedals.

## Playback modes

**Straight** preserves the source order of simultaneous MIDI events and the original timestamps, velocities, channels, programs, bends and pedals. For sheet music without recorded timing, it integrates explicit tempo changes and uses written note lengths, dynamics and controllers. Untimed grace notes take one eighth of a quarter note each. Unisons on the same channel sound once.

**ML** uses the score interpreter for notation, then fits a two-component Gaussian mixture to the attacks in the piece. For MIDI and recordings it fits the same model directly to the existing events. The features are register relative to the piece, chord position, relative duration and voice continuity. The inferred melodic weight shapes the velocity balance and timing of arrivals. Precisely aligned MIDI gets more phrase shaping and a small spread between fingers of simultaneous chords. A shared tempo map retimes notes, controllers and the visual playhead together.

The model runs locally at load time, without a download or a training collection. Both versions stay in memory so seeking, restarting and switching back reproduce the same performance. The sheet in ML mode is transcribed from the performed attacks. Drawn rhythms snap to the staff grid and highlights keep the actual attack and release times.

## Interpretation

* The performer reads dynamic marks, crescendos and diminuendos, slurs, accents, tenuto, staccato, ties, ornaments, rolled chords, tremolo, grace notes, pedal changes, tempo changes and fermatas. It understands common words including *rit.*, *accel.*, *una corda*, *tre corde*, *pizz.*, *arco* and *senza vibrato*.
* The Unreal console variables `piano.Humanize` (0 to 1) and `piano.Expression` (0 to 2) default to 1. Adjust **Human touch** and **Phrase expression** under Settings, then restart ML playback from the beginning to apply them. Clear any video match first. Straight ignores these settings. Setting both to 0 keeps explicit markings while disabling extra timing variation and phrase shaping.
* The sheet cursor follows the playback tempo map. When score recognition supplies no tempo, playback starts at 120 quarter notes per minute. The game reserves MIDI channel 1 for live notes during score playback and channel 10 for drums. Up to 14 written parts can have separate channels. Additional parts share channels.
* The score interpreter lives in PianoViz. Loading the VST3 by itself gives a MIDI instrument. It has no notation input or editor.

Felt is an independent implementation inspired by [NotePerformer's public version history](https://noteperformer.com/media/NotePerformer%20-%20Version%20History.pdf) and [controller guide](https://noteperformer.com/media/NotePerformer%20-%20Users%20Guide.pdf). It has its own instruments and interpretation rules.

## Sound

Felt loads a stereo bank at initialization. The grand uses three velocity layers, per-key damper envelopes, half pedal, sostenuto, soft pedal and sympathetic resonance. Sustained instruments use continuous dynamics, crossfaded loops and legato transitions. The model supplies other patches and explicit multi-player sections. The stage uses a virtual ORTF pair, early reflections and a feedback delay network for the hall.

The bank contains 406 isolated CC0 notes by Versilian Studios and contributors. The Steinway B comes from [VCSL](https://github.com/sgossner/VCSL/tree/7f9e4b50cf48d03092cbcb8091c77bc67cd81409). Solo violin, violin section, viola and cello sections, bass, trumpet, trombone, tuba, horn, oboe, bassoon, clarinet and flute come from [VSCO 2 Community Edition](https://github.com/sgossner/VSCO-2-CE/tree/52ceb8232052f43e60090dbdccc6eff7d0252ac2). [CC0 dedication](https://creativecommons.org/publicdomain/zero/1.0/). MakeBank.py selects individual notes, resamples them to 32 kHz stereo PCM, filters rumble, aligns attacks, sets trims and prepares sustain loops.

| MIDI control | Behavior |
| --- | --- |
| CC1, 7, 11, 91 | Sustained dynamics, volume, expression, hall send |
| CC64, 66, 67, 68 | Damper, sostenuto, soft pedal, legato |
| CC102 | Detuning in cents relative to 64 |
| CC104 | Player count up to 16. Zero uses the patch default |
| CC105, 106 | Modeled vibrato depth and speed. Recorded vibrato remains in the samples |
| CC109, 110 | A4 tuning around 440 Hz and secondary dynamic offset |
| CC111, 112 | Portamento and reduced player variation |
| CC119 | Zero-based instrument program on the VST3 transport |
| Pitch bend | Two semitones by default. RPN 0 sets the range up to 24 |

## Windows build and tests

Close PianoViz and keep the editor closed while rebuilding. The local build uses JUCE 8.0.6, CMake 4.5.2, Visual Studio 2026 x64 and an AVX2/FMA CPU. The game loads `Instrument/Bin/PianoHost.exe` and the adjacent `Felt.vst3` bundle. Keep the complete bundle including `Contents/Resources/Felt.bank`. If the bank is absent, the voice models remain available. The host selects the Windows default playback device at startup.

Run the following from the project root. Regenerate the bank only if needed. Bank creation uses Python 3.10+, requests, NumPy and SciPy, caches about 1.13 GB of source recordings under Intermediate, and writes a 274 MB bank. Playback is offline.

```powershell
python .\Instrument\MakeBank.py .\Intermediate\FeltNotes
.\Instrument\Build.ps1 -JuceRoot $juceRoot -CMake $cmakePath
.\Instrument\Bin\PianoHost.exe --check
```

After building the Unreal module, run `python .\Instrument\Tests\Verify.py --cached` with NumPy installed. Omit `--cached` to check the fixtures and repeated-chord exercise. These tests run the score commandlet and real VST3 without opening a playback device. The fixtures exercise articulation, technique changes, controller order, tempo and MIDI replay.

Add `-ML` or `-Straight` to select the offline mode. Without a switch the commandlet uses ML for notation and Straight for MIDI, independent of the game setting. To render your own file, set `$score` to its absolute path. Run the commands in a background shell. The host writes stereo 48 kHz, 24-bit PCM.

```powershell
$engine = Join-Path $HOME 'Epic Games\UE_5.9\Engine'
& "$engine\Binaries\Win64\UnrealEditor-Cmd.exe" "$PWD\PianoViz.uproject" -run=PianoPerform "-Score=$score" "-Out=$PWD\Saved\take.txt" -ML -Seed=1 -nullrhi -unattended -nosound -nosplash -DisablePython
if ($LASTEXITCODE) { throw 'Score interpretation failed' }
.\Instrument\Bin\PianoHost.exe --render .\Saved\take.txt .\Saved\take.wav
```

The text format is one event per line with seconds, decimal MIDI status including channel, data byte 1 and data byte 2. For the live pipe, prefix timed events with `E`, start a queue with `S 0.35`, and stop with `X`. A plain note number and velocity play immediately, with zero for release. `C 64 127` presses the live damper. EOF or `-1 0` closes the host.

These binaries are local development builds. Review JUCE licensing before redistribution.
