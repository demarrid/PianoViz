Build a customizable piano sound for PianoViz. I want to choose how the piano itself sounds, independently of how it is played: the instrument and its age, the lid, the room, where I am listening from, and the recording it seems to come from. The reference is the 15 recordings in `C:\Real\Piano\audio`. I should be able to pick "sounds like the Volodos recording" and hear that piano in that space, with any interpretation, on any score. I should also be able to build my own sound from plain controls.

Follow AGENTS.md. The repository is the source of truth: read the code before relying on anything below. Keep Unreal Editor closed during C++ work and run builds and renders in the background. Other sessions may be working here, so check for their changes before editing and do not overwrite them. Never modify the recordings, never publish excerpts of them, and ask me before downloading anything (file, source, size, license).

## The rule that matters most

Playing and sound are two separate things. A hall is not a pedal. In the Volodos recording the hall was once mistaken for sustain pedal, and it must not happen again in either direction.

* A sound never changes a note, a velocity, a timing or a pedal event. For the same performance, the event stream is identical with every sound. Test this by comparing the streams.
* When you fit a sound to a recording, take the pedal from `Tools/Performance/pedal.py`, which was taught on known pedalling in rooms from dry to cathedral. Do not let reverb make up for wrong pedalling, or pedalling for missing reverb.
* If the pedal reading looks wrong in a recording, fix that first and say so.

## What exists

* `Instrument/Engine.h` is the Felt VST3: three velocity layers of one Steinway B (VCSL, CC0), damper envelopes, half pedal, sympathetic strings, a virtual ORTF pair, seven early reflections in one fixed room of about 18 x 12.5 x 11 m, and a 16-line feedback delay hall with a fixed decay of 1.9 s.
* CC71 to 79 and 91 already set sustain, release, hammer, brightness, sympathetic strings, mechanical noise, width, early reflections, distance and hall level. CC102 detunes and CC109 sets A4. The value 64 (50 for CC91) leaves the sound untouched.
* These appear as the Instrument group of the Interpretation panel (key I), so today they only work in ML and are mixed up with the way of playing. Distance only trades levels. Nothing changes the size or decay of the room, the lid, the condition of the piano, the position of the microphones or the age of the recording.
* `Tools/Performance/acoustics.py` measures the sound of every recording and writes `Saved/Performance/acoustics.json`. `check_tone.py` tests the tone controls. `compare.py -listen` builds the listening page.
* The game can already follow each recording note by note, with its timing, loudness and pedal. So Felt can play the same notes as the recording, and the two can be compared directly. Use this for fitting.

## What I want to control

Give each control a name a pianist understands, a one-line explanation, and a real effect that can be heard and measured. Leave out any control you cannot make work.

1. **Piano.** Age and condition as one main control: from freshly voiced to old and worn. Underneath it: hammer hardness, how evenly the keys are voiced, how far the strings of a note and the keys have drifted out of tune, how long the strings sing, how quickly the dampers stop them, mechanical noise. Also A4 and brightness. Tuning drift is fixed per key and stays the same every time I open the piano.
2. **Lid.** Closed, short stick, full stick, removed, and anything between. A lid changes level, treble, direction and the first reflections together, and differently for the player, the front rows and a microphone behind the piano. It is not just a treble filter.
3. **Room.** Size, length of the reverberation, how much of it is heard, and how bright or dark it is. Size moves the timing of the first reflections and the density of the tail, not only the decay. From a small practice room to a church, plus nearly dry.
4. **Listening position.** From the player's bench and close microphones to the back of the hall, with height and side. Distance must act together on direct level, treble, stereo image, delay before the room answers and share of the room, as it does in reality.
5. **Recording.** Age of the recording, separate from the age of the piano: modern, analogue tape, old broadcast, 78. It covers bandwidth, noise, slight speed variation, saturation, stereo or mono, and levelling. Off by default.

The controls interact. Model the path strings and soundboard -> lid -> room -> microphones -> recording in that order, so that any combination remains believable.

## Sounds like my recordings

Fit one sound to each of the 15 recordings, offline:

1. Render the passage the recording covers with that recording's own timing, loudness and pedal, through Felt.
2. Match loudness, then search the sound parameters for the smallest difference in: octave-band spectrum, how much of a note is left after its release with the foot up, decay by band, attack against sustain, stereo correlation by band, noise floor, tuning.
3. Fit on one half of the recording and report the error on the other half, next to the error of the untouched sound. A fit that is no better than the untouched sound on the unseen half is not shipped as a match. Say so instead.
4. Save the result as a small readable sound file. It contains parameters only, never audio from the recording.

Starting measurements, most reverberant after a release first. They come from `acoustics.py`:

| Recording | Left after release, foot up / down (dB) | Pedal down (% of time) | Quietest 5% below loudest (dB) | Loudness / range (LUFS / LU) | 63 Hz / 8 kHz against 1 kHz (dB) | Left-right correlation low / mid / high | A4 (Hz) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Lim, Liszt S. 139 No. 12 | -6 / -4 | 66 | 20 | -24 / 16 | -17 / -22 | 0.6 / 0.2 / 0.4 | 438 |
| Nobuyuki, Chopin Op. 10 No. 1 | -7 / -3 | 50 | 10 | -17 / 5 | -11 / -37 | 0.7 / 0.3 / 0.0 | 438 |
| Lim, Liszt S. 139 No. 4 | -11 / -5 | 77 | 46 | -22 / 15 | -18 / -32 | 0.6 / 0.2 / 0.7 | 439 |
| Oppitz, Brahms Op. 35 Book 1 | -12 / -7 | 76 | 23 | -18 / 16 | -18 / -32 | 0.9 / 0.6 / 0.3 | 444 |
| Pollini, Chopin Op. 10 No. 4 | -12 / -5 | 65 | 14 | -17 / 7 | -23 / -31 | 0.8 / 0.7 / 0.1 | 442 |
| Lim, Liszt S. 139 No. 8 | -12 / -6 | 68 | 18 | -23 / 11 | -19 / -33 | 0.7 / 0.1 / 0.7 | 440 |
| Ashkenazy, Chopin Op. 10 No. 1 | -12 / -5 | 66 | 11 | -19 / 5 | -16 / -20 | 1.0 / 1.0 / 1.0 | 443 |
| Volodos, Turkish March (K. 331) | -13 / -8 | 48 | 12 | -12 / 6 | -18 / -34 | 0.2 / 0.2 / 0.0 | 440 |
| Pogorelich, Liszt S. 139 No. 8 | -13 / -5 | 73 | 15 | -14 / 8 | -23 / -22 | 0.9 / 0.6 / 0.1 | 446 |
| Oppitz, Brahms Op. 35 Book 2 | -14 / -7 | 70 | 23 | -18 / 14 | -18 / -32 | 0.9 / 0.6 / 0.2 | 444 |
| Lim, Liszt S. 139 No. 7 | -14 / -5 | 71 | 34 | -22 / 17 | -8 / -32 | 0.6 / 0.1 / -0.1 | 442 |
| Lubantsyev, Liszt S. 141 No. 6 | -14 / -6 | 50 | 25 | -14 / 11 | -14 / -22 | 0.8 / 0.4 / 0.0 | 444 |
| Wang, Rachmaninoff Op. 23 No. 5 | -14 / -6 | 69 | 24 | -17 / 17 | -12 / -30 | 0.6 / 0.4 / 0.0 | 442 |
| Rousseau, Rachmaninoff Op. 39 No. 6 | -16 / -7 | 59 | 25 | -16 / 14 | -6 / -34 | 0.9 / 0.3 / 0.2 | 440 |
| Him, Chopin Op. 25 No. 5 | -17 / -9 | 73 | 21 | -17 / 10 | -11 / -41 | 0.8 / 0.4 / 0.1 | 441 |

Read them with care:

* "Left after release" is measured about 0.06 s after a key comes up. With the foot up it is mostly the room and the dampers. It differs by 11 dB between recordings, while pedal against no pedal differs by only 2 to 9 dB within one. That is why level alone cannot tell the two apart.
* The room length and direct-to-room values in the JSON come from a model taught on artificial rooms. On unseen tests the length was typically within a factor of 1.5 and the direct-to-room balance was off by about 5 dB. Treat them as a starting point for the fit, not as facts.
* The model calls the Volodos recording fairly dry. My ears say it is a reverberant concert. Trust my ears. The recording is loud and levelled, and its music almost never falls more than 12 dB below its loudest, so the hall is always audible between the notes. Find a measurement that agrees with what is heard before fitting it.
* The files are AAC. The treble limit near 16 kHz in most of them is the codec, not the age of the piano or the recording. In the Ashkenazy file both channels are identical.
* The quiet level also depends on the music: an étude without rests never falls silent.
* The lid position cannot be read from a stereo recording with certainty. Offer it as a likely setting, marked as a guess.

## In the game

* A **Sound** panel of its own, one click away and usable in Straight, ML and live playing. Move the Instrument knobs there from the Interpretation panel, and keep the saved settings people already have.
* The first view is simple: choose a sound, and five main controls (Age, Lid, Room, Distance, Recording). Details open on request.
* Sounds to choose from: Neutral (exactly today's sound), the recordings that passed the fit by the pianist's name and piece, and a small set of places such as practice room, living room with a closed lid, studio close-up, recital hall, concert hall from the tenth row, church, and an old broadcast.
* Blend between two sounds. Save, rename and delete my own. Remember a sound per piece, with a default for everything else.
* Compare with one key: my sound against Neutral, and against the original recording where one is matched, at equal loudness and without losing the place in the music.
* "After Volodos" (how it is played) and "Volodos recording" (how it sounds) are two choices that can be combined freely. Presets of the interpretation may suggest a sound, but never replace one that I chose.
* Optional and off by default: follow the room on screen, so that the upright at home, the library and the stage each have a fitting sound. Do not edit the scene files for this.

## Sound engine requirements

* Neutral is identical to today's output, sample by sample.
* Every control moves smoothly while notes sound: no clicks, no zipper noise, no pitch jumps, no cut tails. Changing the size of the room crossfades between two rooms.
* No allocation, locks, file access or fitting on the audio thread. Measure the worst case with `Bench load` and report the cost of each stage. Everything together must stay within half of the available time per block on this computer.
* Loudness stays comparable when a control moves, and the output never clips. The limiter should not be what holds the level.
* The free MIDI controllers are few, so choose a clean way to send sounds to the host (a versioned message on the existing pipe, stored in the plugin state) and keep the old controllers working.
* Use what is on disk first. If another piano, an upright or measured impulse responses would clearly help, tell me which, under which license and how large, and wait for my answer. Everything must also work without them.

## Proof

* Tests: identical event streams with every sound, Neutral identical to before, each control moves its own measurement in the right direction and leaves the others mostly alone, no clicks during sweeps, extreme combinations stay stable, saved sounds survive a restart, old settings load.
* Repeat the pedal test: add three rooms to dry performances with known pedalling, and show that the pedal reading stays put.
* A table per recording: error of Neutral, error of the fitted sound, both on the unseen half.
* A local listening page with the recording, Neutral and the fitted sound at equal loudness, plus sweeps of each main control. Let me mark which one sounds closer without seeing the names. Start with Volodos.
* Build, run the offscreen probes, then launch the game with Play-PianoViz.ps1 and leave it running for me.

Work in this order: measurements that agree with the ear, engine stages, fitting, panel, tests and listening page. Show me the Volodos comparison as soon as it exists, before fitting the rest. At the end, tell me plainly what matches well, what does not, and what you could only measure rather than hear.
