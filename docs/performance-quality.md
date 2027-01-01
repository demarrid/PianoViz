# How good the piano and its playing are, and how that is known

**Engineering tests pass. Listening and reference parity are not yet established.** Nobody has compared this with NotePerformer 5, another program or a pianist in a listening test, so nothing here says that it is as good as any of them. What follows is measured on Vision's own sound and playing, before and after the changes of January 2027.

## What can be switched

Everything new stands beside the old and starts switched off, so what you hear does not change until you change it.

| | Old | New |
| --- | --- | --- |
| Piano | `voicing=0`, **As before** under **Sound** | `voicing=1`, **Evened** |
| Playing | **Harmonic phrasing** at 0 | The preset **Shaped by Harmony**, or the control on any style |
| Missing notes | | Fixed in every mode, with no switch |

With both at their start the sound is the same to the last sample (18 passages of `Instrument/Tests/Neutral.py`, 3 kinds of sound) and the playing to the last event (147 renders over 9 presets).

## Notes that did not sound

Counted on 296 short made-up passages with grace notes, ornaments and fast repeats, as passages that lose something:

| | Before | After |
| --- | --- | --- |
| Expressive | 109 | 0 |
| Straight | 37 | 0 |
| Other instruments | 122 | 0 |

They were lost in planning: two strikes of a key closer than 28 ms became one, and ornaments on short notes became plain notes. The reader, the host and the instrument lost none. [How written notes become strokes](playing-notes.md) has the rules, `test_strokes.py` holds them. `check_attacks.py` subtracts each strike from the sound: the faintest of 67 passages is there with 0.61 of what it gives alone.

Not checked: the Turkish March arrangement (`v331`) in which this was noticed. It is not in the repository.

## The piano

88 keys at 8 touches, without a room (`keyboard.py`):

| | Old | Evened |
| --- | --- | --- |
| Places where a harder strike is softer, of 616 | 39 | 0 |
| Places where a harder strike is clearly duller | 81 | 7 |
| Step in loudness from key to key, usual and largest | 1.2, 6.2 dB | 1.0, 4.4 dB |
| Step in brightness, usual and largest | 0.22, 1.14 octaves | 0.16, 0.69 octaves |
| From softest to loudest the colour rises by | 0.56 octaves | 0.93 octaves |
| Out of tune against the keys around | 3.1 cents | 2.4 cents |
| Images above 16 kHz, keys 96 to 105 | -48 to -49 dB | -62 to -68 dB |
| 88 pedalled keys at once | 3.7% of real time | 5.5% |

What is left of the unevenness comes mostly from the reflections of the lid and the floor, which are the same for both. The seven duller places are around keys 60 and 104 to 108. Loudness of the same performance is within 1 LU.

Not done: more than three recorded strengths, recordings of half pedal or una corda, or a model of the strings in place of recordings. They need material that is not in the bank.

`test_piano.py` holds touch, half pedal, catching a note with the pedal, sostenuto, una corda, repeated keys and crowded passages, with a made-up bank so that GitHub can run it.

## The playing

The same notes in every take (`evaluate.py`):

| Piece | Playing | Spread of velocity | Pedals | Length |
| --- | --- | --- | --- | --- |
| Bach, Prelude BWV 846 | as before | 4.6 | 133 | 130.2 s |
| | with harmony | 5.0 | 64 | 130.2 s |
| Theme after Mozart, K. 331 | as before | 10.5 | 20 | 29.4 s |
| | with harmony | 10.9 | 11 | 29.4 s |

The numbers show a small change, and that is the intention. At a perfect cadence the dominant gains about 4 steps of velocity and the tonic gives back about 3. The prelude changes its harmony once a bar or so. The old pedal changed four times a bar, the new one about twice. By itself each part does what [How harmony shapes a performance](playing-harmony.md) says, and a V to I inside a running line gets no gesture.

Cadences are found in every made-up passage that has one, in every key, in none that has none, and alike in C++ and Python (44 passages). No annotated corpus was used, so how often real pieces are read wrongly is not known.

## In real time

`Bench stress`, for both pianos: 3 rates, blocks of 32 to 1024 samples and odd sizes between.

| | Old | Evened |
| --- | --- | --- |
| Onsets between block sizes | same sample | same sample |
| Difference between block sizes | -55 dB | -68 dB |
| Memory taken while rendering | none | none |
| Random events on all channels | finite, in range | finite, in range |
| Dense pedalled music, blocks of 256 (5.33 ms), 50, 95 and 99 of 100 | 0.19, 0.22, 0.24 ms | 0.43, 0.61, 0.63 ms |

These times are from one Linux machine without a sound card. The audio callback of the host no longer takes a lock that the game's messages also take. True peak stays below -1 dB for the evened piano where the limiter works.

## Where each thing ran

| | |
| --- | --- |
| Linux, for this change | The tests above, the plugin and its host built with JUCE, the live pipe written to a file instead of a sound card |
| A Windows PC, still to do | The build of the game in Unreal, `Instrument/Build.ps1`, `Verify.py`, the two settings on the screen, playing through a sound card |
| By people, still to do | Listening |

## Listening

`python Tools/Performance/evaluate.py` writes `listen.html` into `Saved/Performance/evaluation`: four takes of a piece without their names, in a new order each time. Choose, then look. For a claim about other programs the same score would have to be rendered by them under a licence that allows it, matched in loudness, and judged blind by several people.

Learning from recordings is not part of this. Nothing was trained, and no recording of a pianist was used.
