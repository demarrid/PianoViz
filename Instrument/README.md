# Felt for Vision

Felt and PianoHost are a program of their own, under the [GNU AGPL 3](LICENSE), because they are built with JUCE. Vision starts it and talks to it over a pipe.

Import a PDF or uncompressed MusicXML score in Vision and press **Play**. The performer reads the complete score before playback. It uses the melody, bass, harmony, meter, rests and slurs to shape each phrase. The host queues about 0.4 seconds of events ahead and places notes within the device buffer. Live keys skip that queue.

Choose **Straight** or **ML** in the top bar or press **B**. Both use the same Felt VST3. MIDI import handles format 0 and 1 with ticks per quarter note, including velocity, channel, programs, tempo changes, control changes and pitch bend. Pressure, SysEx and SMPTE timing are unsupported. The live device records keys and the three piano pedals.

## Playback modes

**Straight** preserves the source order of simultaneous MIDI events and the original timestamps, velocities, channels, programs, bends and pedals. For sheet music without recorded timing, it integrates explicit tempo changes and uses written note lengths, dynamics and controllers. Untimed grace notes take one eighth of a quarter note each. Repeats and endings are played, and trills, turns, mordents and tremolos sound in even note values. Unisons on the same channel sound once. [docs/playing-notes.md](../docs/playing-notes.md) has the rules.

**ML**, called Expressive on the screen, is a performer that works from rules about the score. It plans the whole piece first, then its sections, phrases and beats, and last the single notes of each chord. In the maintainer's private build a small model also suggests tempo, loudness, length and voicing around each attack. No version that players get has it. The controls under **Interpretation** decide how much of that is heard and add what the score asks for. MIDI and recordings keep their own timing and touch as the starting point. See [Tools/Performance](../Tools/Performance/README.md).

Everything runs locally on a background thread, never on the audio thread. The same settings and take number give the same performance. Scores with other instruments than a keyboard use the earlier performer. The sheet in ML mode is transcribed from the performed attacks. Drawn rhythms snap to the staff grid and highlights keep the actual attack and release times.

## Interpretation

* The performer reads dynamic marks, crescendos and diminuendos, slurs, accents, tenuto, staccato, ties, ornaments, rolled chords, tremolo, grace notes, pedal changes, tempo changes and fermatas. It understands common words including *rit.*, *accel.*, *una corda*, *tre corde*, *pizz.*, *arco* and *senza vibrato*.
* Press **I** in the game for the controls. Changes are heard at the next beat. Straight ignores them. With **Expression** and **Freedom** at 0 a MIDI file plays exactly as it does in Straight.
* The sheet cursor follows the playback tempo map. When score recognition supplies no tempo, playback starts at 120 quarter notes per minute. The game reserves MIDI channel 1 for live notes during score playback and channel 10 for drums. Up to 14 written parts can have separate channels. Additional parts share channels.
* The score interpreter lives in Vision. Loading the VST3 by itself gives a MIDI instrument. It has no notation input or editor.

Felt is an independent implementation inspired by [NotePerformer's public version history](https://noteperformer.com/media/NotePerformer%20-%20Version%20History.pdf) and [controller guide](https://noteperformer.com/media/NotePerformer%20-%20Users%20Guide.pdf). It has its own instruments and interpretation rules.

## Sound

Felt loads a stereo bank at initialization. The grand uses three velocity layers, per-key damper envelopes, half pedal, sostenuto, soft pedal and sympathetic resonance. Sustained instruments use continuous dynamics, crossfaded loops and legato transitions. The model supplies other patches and explicit multi-player sections. The stage uses a virtual ORTF pair, early reflections and a feedback delay network for the hall.

The bank contains 406 isolated CC0 notes by Versilian Studios and contributors. The Steinway B comes from [VCSL](https://github.com/sgossner/VCSL/tree/7f9e4b50cf48d03092cbcb8091c77bc67cd81409). Solo violin, violin section, viola and cello sections, bass, trumpet, trombone, tuba, horn, oboe, bassoon, clarinet and flute come from [VSCO 2 Community Edition](https://github.com/sgossner/VSCO-2-CE/tree/52ceb8232052f43e60090dbdccc6eff7d0252ac2). [CC0 dedication](https://creativecommons.org/publicdomain/zero/1.0/). MakeBank.py selects individual notes, resamples them to 32 kHz stereo PCM, filters rumble, aligns attacks, sets trims and prepares sustain loops.

| MIDI control | Behavior |
| --- | --- |
| CC1, 7, 11, 91 | Sustained dynamics, volume, expression, hall send |
| CC64, 66, 67, 68 | Damper, sostenuto, soft pedal, legato. The soft pedal of the grand has depth |
| CC71 to 79 | Voicing around 64: sustain, release, hammer, brightness, sympathetic resonance, pedal noise, stereo width, room, distance. At 64 the sound is untouched |
| CC102 | Detuning in cents relative to 64 |
| CC104 | Player count up to 16. Zero uses the patch default |
| CC105, 106 | Modeled vibrato depth and speed. Recorded vibrato remains in the samples |
| CC109, 110 | A4 tuning around 440 Hz and secondary dynamic offset |
| CC111, 112 | Portamento and reduced player variation |
| CC119 | Zero-based instrument program on the VST3 transport |
| Pitch bend | Two semitones by default. RPN 0 sets the range up to 24 |

## The sound of the piano

A sound is one line of numbers such as `1 age=0.4 lid=0.2 room=0.5`. The 1 is the version and anything not named stays Neutral, so a line stays valid when controls are added. `Sound.h` lists every control with its range. `Seats.h` holds the lid, the listening position and the strings of a key, `Stage.h` the room and the recording. Neutral takes the earlier code paths and is the same sample for sample.

| Where | How |
| --- | --- |
| Live pipe | `V 1 room=1 distance=11`. Everything glides to the new values, and `V 1` is Neutral. Without a `V` the host sounds as it always did |
| Plugin | Every control is a parameter, and the same line is the saved state |
| `PianoHost.exe --weigh "1 age=1" "1 room=1"` | How much louder each sound is than Neutral, in LU. The game puts the opposite into `trim` so that sounds compare at equal loudness |

`voicing=1` is a second grand made of the same recordings. `voicing=0`, the default, is the earlier one. `Piano.h` holds what is different:

* One recording sounds at a time, and three gentle shelves take it towards the next strength. The earlier piano fades between two recordings whose strings are not in step, so some notes get softer when they are struck harder.
* Every recording is brought in line with its neighbours in loudness, colour, tuning and how fast it dies. `python Tools/Performance/voice_bank.py` measures that from `Felt.bank` and writes `Voicing.h`.
* An eight-point interpolation in place of a straight line. It leaves 13 to 20 dB less of what does not belong above the recordings' 16 kHz.
* The dampers follow the whole travel of the pedal, take the treble first and let go of a note that the pedal catches. The open strings answer as far as the pedal is down, and the soft pedal acts by degrees.
* A voice is given up only when it is the quietest at that moment, and it fades in a few milliseconds. 112 voices sound and 16 stay free.

`python Tools/Performance/test_piano.py` checks these with a made-up bank, `-bank` with the real one. `python Tools/Performance/keyboard.py` measures all 88 keys at eight touches.

`trim` corrects loudness only. No control changes a note, its strength, its time or the pedal.

## Windows build and tests

Close Vision and keep the editor closed while rebuilding. The local build uses JUCE 8.0.6, CMake 4.5.2, Visual Studio 2026 x64 and an AVX2/FMA CPU. The game loads `Instrument/Bin/PianoHost.exe` and the adjacent `Felt.vst3` bundle. Keep the complete bundle including `Contents/Resources/Felt.bank`. If the bank is absent, the voice models remain available. The host selects the Windows default playback device at startup.

Run the following from the project root. Regenerate the bank only if needed. Bank creation uses Python 3.10+, requests, NumPy and SciPy, caches about 1.13 GB of source recordings under Intermediate, and writes a 274 MB bank. Playback is offline.

```powershell
python .\Instrument\MakeBank.py .\Intermediate\FeltNotes
.\Instrument\Build.ps1 -JuceRoot $juceRoot -CMake $cmakePath
.\Instrument\Bin\PianoHost.exe --check
```

`PianoHost.exe --capture out.wav` takes the same commands as the game sends, in real time, and writes the sound to a file instead of the sound card.

After building the Unreal module, run `python .\Instrument\Tests\Verify.py --cached` with NumPy installed. Omit `--cached` to check the fixtures and repeated-chord exercise. These tests run the score commandlet and real VST3 without opening a playback device. Three more cover the sound:

- `Tests\Neutral.py` compares Neutral with the earlier build kept in `Saved/Sound/Reference`, sample for sample.
- `Tests\Sweep.py` moves every control from end to end while music plays: what it changes, clicks, loudness, the limiter and random extreme combinations.
- `Tests\Streams.py <score>` lets the game play with several sounds, in Straight and ML, and compares everything it tells the instrument about the playing.

 The fixtures exercise articulation, technique changes, controller order, tempo and MIDI replay.

Add `-ML`, `-Straight` or `-Previous` (the performer before the trained one) to select the offline mode. ML takes `-Preset=romantic`, `-Second=baroque -Mix=0.5`, `-Set=rubato:150,legato:80` and `-Recordings=<file name>:1`. `-Clock=<file>` writes beats and seconds. Without a switch the commandlet uses ML for notation and Straight for MIDI, independent of the game setting. To render your own file, set `$score` to its absolute path. Run the commands in a background shell. The host writes stereo 48 kHz, 24-bit PCM.

```powershell
$engine = Join-Path $HOME 'Epic Games\UE_5.9\Engine'
& "$engine\Binaries\Win64\UnrealEditor-Cmd.exe" "$PWD\Vision.uproject" -run=PianoPerform "-Score=$score" "-Out=$PWD\Saved\take.txt" -ML -Seed=1 -nullrhi -unattended -nosound -nosplash -DisablePython
if ($LASTEXITCODE) { throw 'Score interpretation failed' }
.\Instrument\Bin\PianoHost.exe --render .\Saved\take.txt .\Saved\take.wav
```

The text format is one event per line with seconds, decimal MIDI status including channel, data byte 1 and data byte 2. For the live pipe, prefix timed events with `E`, start a queue with `S 0.35`, forget what is queued from a time on with `K 2.75`, and stop with `X`. A plain note number and velocity play immediately, with zero for release. `C 64 127` presses the live damper. EOF or `-1 0` closes the host.

These binaries are local development builds. Review JUCE licensing before redistribution.
