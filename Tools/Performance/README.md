# The performer and what it learned

**This folder is for the maintainer's private build.** What is learned from recordings of pianists, the sounds fitted to them and the names of the recordings are not part of Vision: not in the repository, the installer or the downloads. They live in `Private`, which Git ignores. Vision as it is published plays Expressive from the rules alone, the third row of the table below.

ML playback is a performer written in C++ (`Source/Vision/Performance/Interpretation*.cpp`, no engine code), with a small model trained on recordings of pianists. This folder finds out what the recordings contain, trains the model and measures the result. The recordings are only ever read. Everything made from them stays under `Saved/Performance`.

## From a recording to an interpretation

| Step | Script | What it does |
| --- | --- | --- |
| Read the page | `pages.py` | Titles, tempo words, dynamics, slurs and pedal signs from the PDF. Finds pieces, movements and sections from several signs together: titles, numbers, indents, final bars, key, meter, tempo and gaps. A new page alone never starts a piece. See [Tempo](#tempo) for how it decides on a speed |
| Find the music | `match.py` | Which score a recording belongs to and which bars it holds. It can wait outside the music and jump over cuts and repeats, and it never stretches a fragment over the whole score |
| Listen | `hear.py` | Attack, loudness and length of every written note, with a confidence for each. The sound of the room and microphone is estimated and taken out |
| Tell pedal from hall | `pedal.py` | How much of the time the pedal is down. A hall answers every note alike and fades at its own rate, while strings held by the pedal fade as slowly as their pitch does. Taught on performances by Felt with a known pedal, in synthetic rooms from dead to cathedral |
| Describe the sound | `acoustics.py` | Room, distance, brightness, noise, stereo and tuning of each recording, in `Saved/Performance/acoustics.json`. The sounds below start from this.  |
| Learn | `learn.py` | Three small networks for tempo, loudness, pedal and voicing, trained offline. Writes `Private/Content/Performance/Interpretation.model` and one profile for each recording |
| Add a recording | `study.py` | The whole way for a new file. The game runs it for **Add a recording** and **Search my folder**. `-stale` matches recordings again after the reader has published a new reading of their score. `-again` then rewrites their profiles. Until that is done the game does not follow them. After a new reading run `pages.py` on its PDF, `study.py -stale`, `study.py -again` and the tests, in this order |
| Play | `Perform.cpp`, `engine.py` | The performer of the game as a command line program |

```powershell
$env:PYTHONIOENCODING = 'utf8'
$python = '.\Saved\Omr\env\Scripts\python.exe'
& $python Tools\Performance\pages.py "C:\Scores\example.pdf"
& $python Tools\Performance\match.py -all
& $python Tools\Performance\hear.py -teach
& $python Tools\Performance\pedal.py -teach
& $python Tools\Performance\hear.py -foot
& $python Tools\Performance\learn.py -compare
& $python Tools\Performance\learn.py -train
```

## The sound of a recording

How the piano sounds is separate from how it is played. `sounds.py` lets Felt replay the notes a recording was heard to play, with the pedal from `pedal.py`, and searches for the age, lid, room, position and recording that sound most alike. It searches on the first half and is judged on the second.

| Script | What it does |
| --- | --- |
| `bench.py` | The engine of the instrument without the plugin, fast enough for a search |
| `replay.py` | The notes and pedal of a recording as events |
| `likeness.py` | How alike two sounds are when both play the same notes. The fullness of the gaps comes first, measured against a dry piano with the same pedal |
| `sounds.py` | The search. `-all` or parts of names. Results in `Saved/Sound/fits` |
| `ship.py` | The table of all fits. `-write` writes those that are matches to `Private/Content/Performance/Sounds`, numbers only |
| `audition.py` | A local page to compare recording, Neutral and fitted without seeing which is which. `-all -sweeps`. It holds excerpts, so it stays on this computer |
| `test_rooms.py` | Puts dry performances with known pedal into three rooms and asks `pedal.py` again |

A fit is a match if it is closer than Neutral on the unseen half by 7% or more, and if the same pedalling still reads the same. The position of the lid cannot be heard for certain and is a guess. The errors compare measurements. A listener decides.

## How good is it?

`compare.py -measure` compares performances with 15 recordings of 12 works. The new ML is judged with models that never heard a recording of the work in question. 1 would be the same curve as the recording. Range compares the spread of loudness, and 1 is equal. Tempo error is the typical (RMS) distance of the local tempo, and lower is better. All tempos are compared after setting the average tempo equal.

| | Tempo curve | Tempo error | Loudness | Range | Phrases | Voicing | Pedal down |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Straight | 0.01 | 13.9% | 0.36 | 1.52 | 0.45 | 0.00 | 32% |
| ML before this one | 0.07 | 13.8% | 0.36 | 1.57 | 0.44 | 0.52 | 14% |
| ML, rules without the model | 0.14 | 14.3% | 0.36 | 1.57 | 0.44 | 0.46 | 80% |
| **ML** | **0.29** | **13.9%** | **0.43** | **1.32** | **0.51** | **0.63** | **68%** |
| Two pianists with each other | 0.61, 0.50 | | 0.47, 0.53 | | | | |
| ML following the recording itself | 0.98 | 2.3% | 0.96 | 0.99 | 0.99 | 0.97 | 63% |
| The recordings | | | | | | | 63% |

What to make of it:

- Loudness comes near the agreement between two pianists. Tempo does not. ML bends the tempo in the right places more often than chance, but not by the right amount: beat by beat it is no closer to a recording than a steady tempo. Rubato is mostly personal, and 15 recordings do not explain much of it. For the timing of a certain pianist choose their recording and raise **Follow recording**.
- Straight has the loudness that is printed on the page, now that dynamics are read from it.
- The total amount of pedal is right, its places are not: where ML presses on its own agrees with a recording at only 0.09. Following a recording brings that to 0.58. With a recording's pedal, the Turkish March has the pedal down about half of the time.
- `pedal.py` judges 83% of the moments right in a room and 88% in a hall, and is off by 10 to 16 points for the share in one excerpt. It never hears the foot itself, so a very wet recording stays less certain.
- The general manner of a pianist hardly carries over to works they did not record here (loudness 0.458 with it, 0.456 without).
- Loudness is measured from the sound, so it is less certain than timing, and the listening step makes contrasts about 15% smaller than they are.
- ML has a wider range of loudness than the recordings, which are often compressed. Lower **Dynamic range** if you like it flatter.
- Finding pieces was right for S.139 and S.137 (12 pieces each), Op. 13, and BWV 847. In Op. 10 No. 4 it hears a second movement at bar 84 that is not there. **Join to the previous** removes it.

## Tempo

`pages.py` gives every piece a speed in quarter notes a minute, and ML starts from it.

- A number is a metronome mark only with an equals sign, or beside a word for a tempo. The equals sign is also looked for in the ink, because text recognition often drops it. Without that rule the page number "72 (104)" becomes a tempo of 104.
- A word alone stands for the beat of the meter. If one hand would then play more than 14 notes a second, it stands for the quarter note, and 17 notes a second is the limit. *Non troppo* and *quasi* take a quarter off a fast word.
- Against 19 pieces with a printed number or a recording, words are off by 15% on average and by 37% at worst. **Pieces → Correct this piece** sets another tempo.

ML follows tempo changes inside a piece, so its average can differ from Straight, which keeps one tempo for a PDF.

## Listening

`compare.py -listen` renders 19 passages through the real instrument and writes `Saved/Performance/Listening/index.html`. Open it in a browser. Pressing another version goes on from the same bar, so Straight, the earlier ML, presets, learned profiles and the recording can be compared directly. The page holds excerpts of your recordings, so keep it to yourself.

## Tests

| Script | Checks |
| --- | --- |
| `test_interpreter.py` | Every control moves what it names, notes are kept, the same take is the same, no drift |
| `test_pages.py` | Page numbers are never speeds, metronome marks are, and the scores that once went wrong stay right |
| `test_matching.py` | Nine damaged excerpts are found, music that is not in the library and noise are not. `-study` adds the way from a file to a profile |
| `check_tone.py` | Every tone control of the instrument at both ends, and that centred controls leave the sound untouched |
| `check_wire.py` | What the game sent to the instrument: no stuck or doubled keys, nothing late, no flickering pedal |
