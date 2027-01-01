# How written notes become strokes

Vision strikes every note that the score writes. This page says what it does where a note is small, decorated or very fast. All of it is in `Source/Vision/Performance/Strokes.cpp`, which Expressive, Straight and the performer for other instruments share.

## What counts as one strike

* Two notes that the page writes at the same moment on the same key of the same channel sound as one key. The performer lists each silent note with the one that sounds for it.
* Nothing else is ever joined. Two strokes on one key that come close together both sound, however fast they are. The key comes up between them. If expression has moved them closer than 30 ms, they keep at least 80% of their written distance.
* In a MIDI file, strikes of one key within 4 ms are still one strike. Such doubles come from layered tracks.

## Grace notes

Grace notes belong to the next main note of their own voice. The time they have runs from the last attack of that voice to the next one.

| What the score says | What is played |
| --- | --- |
| Nothing, or a stroke through the stem | Before the beat, 72 ms each at the normal ornament speed. If that takes more than 60% of the time since the last attack, they move closer together and the rest falls on the beat |
| `steal-time-following` in MusicXML | On the beat. They take that share of the main note |
| `steal-time-previous` in MusicXML | Before the beat. They take that share of the note before |
| `make-time` in MusicXML | Expressive puts that much time in before the beat. Straight keeps its beats and takes the time from the note before |
| A single small note without a stroke, a step from its main note, whose printed length fits twice into it | A long appoggiatura. It leans on the beat for its printed length, and the main note follows more softly. **Long appoggiaturas** sets how much, down to none |

A scanned page does not tell a stroke through the stem from a small note without one. Its grace notes are therefore always short.

Eight or more small notes in a row are a passage, not an ornament. They are played inside their own bar: after the last note of their hand, or from the start of the bar if there is none, and up to their main note or the bar line. Two such bars follow each other. Expressive lets the bar wait if the row would otherwise be faster than 48 ms a note. Straight keeps its beats and starts the row closer to the note before.

Where small notes of both staves are printed in turn, they are one row that passes from hand to hand. Where they stand above each other, both hands play together.

**Grace notes** moves short ones from before the beat onto it. Straight gives each an eighth of a quarter note, or half of the note before shared between them if that is less.

## Signs

| Sign | Strokes | Where there is little room |
| --- | --- | --- |
| Trill | Main and upper note in turn, ending on the main note | Three strokes: main, upper, main |
| Mordent, inverted mordent | Main, neighbour, main | The same, closer together |
| Turn | Upper, main, lower, main. After its note, the main note comes first | The same, closer together |
| Tremolo | Eighths and sixteenths are counted exactly. Faster ones are played as written down to 45 ms a stroke, and thinned out beyond that | |

The neighbour comes from the key signature. A short sign takes the whole written note, even if the note has a dot. The closest that strokes of a sign are played is 30 ms. A note with no room for that is struck once, and the performer lists it. Until January 2027 a trill on an eighth note at 120, a turn there, or a mordent on a sixteenth was struck once without a word.

An ornament ends where the grace notes after it begin.

## Jumps and loops

At a bar line, playing begins just before the first strike that belongs to the bar. Grace notes before the beat and a melody that comes a little early are no longer cut off.

## Checking it

`python Tools/Performance/test_strokes.py` plays made-up passages and random busy music in every mode and preset, and follows each written note to its strokes. `-table` counts what a build loses. `python Tools/Performance/check_attacks.py` renders them and looks for every strike in the sound.
