# How harmony shapes a performance

**Harmonic phrasing** under **Interpretation** sets how much the Expressive player follows chords, keys and cadences. At 0, where it starts, a performance is the same to the last event as before there was such a control. The preset **Shaped by Harmony** is Natural with the control at 100.

## What is read from the score

`Source/Vision/Notation/Harmony.cpp` finds keys, chords and cadences. The sheet shows them, the PDF reader has the same rules in [theory.py](../Tools/PdfScores/Reader/THEORY.md), and `harmony_parity.py` compares the two. The player reads the notes in the order in which they sound, so a bar that is repeated is judged by what follows it each time.

| Result | How |
| --- | --- |
| Certainty of a key | How much better it fits five bars than any other key. Close relatives count a little less as rivals |
| Certainty of a chord | How much of the sound belongs to it, and how far behind the next best reading is |
| Tension | From the chord's place in its key, its inversion, added notes, and how far that key is from the section's own |
| Closes | See below |
| Role of a note | Chord note, passing, neighbour, suspension, appoggiatura and so on, by how it is reached and left |

A dominant that goes to its tonic is not a cadence yet. A close needs signs that a phrase ends there: a long last note, silence, the first beat, the end of a section, a phrase after it that begins like the first one. A fourth bar counts a little and never decides. The kinds are perfect, imperfect, half, deceptive, plagal and evaded. A perfect one has both chords in root position and the tonic on top. A six-four before the dominant belongs to the dominant. In 6/8 and its relatives the beat is cut in three here, because a cadence often fits into one. The sheet keeps to whole beats.

## What the player does with it

`InterpretationHarmony.cpp` turns this into suggestions. Each is scaled by certainty, so unclear music is played as before. All of them together move a note by at most 8 steps of MIDI velocity at 100.

| Control | What it does | At 100 |
| --- | --- | --- |
| Harmonic phrasing | Scales the four below. Strength scales it too | |
| Cadence emphasis | Grows into the dominant, lets go on the tonic. A half close stays open, a deceptive one gets weight and a short wait, an evaded one goes on | 3 velocity steps up, 2 down, 6% broader at the end of a perfect close |
| Tension and release | More weight on chords that are tenser than their phrase, less on calmer ones. It moves over about a beat | 4 steps |
| Harmonic voicing | Suspensions lean and resolve lighter. The bass of a new chord, the leading note and the seventh at a cadence come forward | 4 steps |
| Harmonic pedalling | The pedal changes with the chord. A figure that goes round in one chord shares one pedal | |

What the page says comes first. A tonic that is grown into, written *f* or louder, or accented is not softened, and a diminuendo is not worked against. Written pedal marks stay. The extra time at a cadence is borrowed from the rest of the piece. A MIDI file that somebody really played keeps its own phrasing, and so does one without bars.

Harmony does not move the borders of phrases. They still come from slurs, rests, long notes and dynamics.

## Looking into it

```
python Tools/Performance/build.py
Saved/Performance/bin/perform play SCORE - OUT.txt -set=harmonic:100 -why=why.csv
```

`why.csv` has one line a note: bar and visit, key, chord and their certainty, tension, cadence, role, velocity, time and length, what tension, cadence and voicing each added, and the pedal. In the game's command line `-Why=` does the same.

`python Tools/Performance/test_harmony.py` and `python Tools/PdfScores/Reader/test_cadences.py` hold the rules above, on passages made for them, in every key.
