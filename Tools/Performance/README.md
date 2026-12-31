# The performer and what it learned

ML playback is a performer written in C++ (`Source/PianoViz/Performance/Interpretation*.cpp`, no engine code), with a small model trained on recordings of pianists. This folder finds out what the recordings contain, trains the model and measures the result. The recordings are only ever read. Everything made from them stays under `Saved/Performance`.

## From a recording to an interpretation

| Step | Script | What it does |
| --- | --- | --- |
| Read the page | `pages.py` | Titles, tempo words, dynamics, slurs and pedal signs from the PDF. Finds pieces, movements and sections from several signs together: titles, numbers, indents, final bars, key, meter, tempo and gaps. A new page alone never starts a piece |
| Find the music | `match.py` | Which score a recording belongs to and which bars it holds. It can wait outside the music and jump over cuts and repeats, and it never stretches a fragment over the whole score |
| Listen | `hear.py` | Attack, loudness and length of every written note, with a confidence for each. The sound of the room and microphone is estimated and taken out |
| Learn | `learn.py` | Three small networks for tempo, loudness, length and voicing, trained offline. Writes `Content/Performance/Interpretation.model` and one profile for each recording |
| Add a recording | `study.py` | The whole way for a new file. The game runs it for **Add a recording** and **Search my folder** |
| Play | `Perform.cpp`, `engine.py` | The performer of the game as a command line program |

```powershell
$env:PYTHONIOENCODING = 'utf8'
$python = '.\Saved\Omr\env\Scripts\python.exe'
& $python Tools\Performance\pages.py "C:\Scores\example.pdf"
& $python Tools\Performance\match.py -all
& $python Tools\Performance\hear.py -teach
& $python Tools\Performance\learn.py -compare
& $python Tools\Performance\learn.py -train
```

## How good is it?

`compare.py -measure` compares performances with 15 recordings of 12 works. The new ML is judged with models that never heard a recording of the work in question. 1 would be the same curve as the recording. Range compares the spread of loudness, and 1 is equal. Tempo error is the typical (RMS) distance of the local tempo, and lower is better. All tempos are compared after setting the average tempo equal.

| | Tempo curve | Tempo error | Loudness | Range | Phrases | Voicing | Length of notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Straight | 0.02 | 13.3% | 0.00 | 0.00 | 0.00 | 0.00 | 0.02 |
| ML before this one | 0.00 | 13.3% | -0.01 | 0.38 | -0.19 | 0.54 | -0.11 |
| ML, rules without the model | 0.14 | 14.4% | 0.36 | 1.58 | 0.44 | 0.46 | 0.17 |
| **ML** | **0.27** | **14.1%** | **0.42** | **1.32** | **0.51** | **0.63** | **0.19** |
| Two pianists with each other | 0.58, 0.60 | | 0.52, 0.47 | | | | |
| ML following the recording itself | 0.97 | 2.3% | 0.96 | 0.99 | 0.99 | 0.97 | 0.19 |

What to make of it:

- Loudness comes near the agreement between two pianists. Tempo does not. ML bends the tempo in the right places more often than chance, but not by the right amount: beat by beat it is no closer to a recording than a steady tempo. Rubato is mostly personal, and 15 recordings do not explain much of it. For the timing of a certain pianist choose their recording and raise **Follow recording**.
- The general manner of a pianist hardly carries over to works they did not record here (loudness 0.474 with it, 0.471 without).
- Loudness is measured from the sound, so it is less certain than timing, and the listening step makes contrasts about 15% smaller than they are.
- ML has a wider range of loudness than the recordings, which are often compressed. Lower **Dynamic range** if you like it flatter.
- Finding pieces was right for S.139 and S.137 (12 pieces each), Op. 13, and BWV 847. In Op. 10 No. 4 it hears a second movement at bar 84 that is not there. **Join to the previous** removes it.

## Listening

`compare.py -listen` renders 19 passages through the real instrument and writes `Saved/Performance/Listening/index.html`. Open it in a browser. Pressing another version goes on from the same bar, so Straight, the earlier ML, presets, learned profiles and the recording can be compared directly. The page holds excerpts of your recordings, so keep it to yourself.

## Tests

| Script | Checks |
| --- | --- |
| `test_interpreter.py` | Every control moves what it names, notes are kept, the same take is the same, no drift |
| `test_matching.py` | Nine damaged excerpts are found, music that is not in the library and noise are not. `-study` adds the way from a file to a profile |
| `check_tone.py` | Every tone control of the instrument at both ends, and that centred controls leave the sound untouched |
| `check_wire.py` | What the game sent to the instrument: no stuck or doubled keys, nothing late, no flickering pedal |
