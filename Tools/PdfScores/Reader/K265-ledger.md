# K. 265 diagnostic ledger

Observed in Breitkopf & Härtel, 1878, plate W.A.M. 265, before changing the reader. Bar numbers here count printed measures including alternate endings. The labels are for evaluation only.

| Passage | Printed bars | Page | What to expect |
|---|---:|---:|---|
| Theme | 1–24 | 1 | C major, 2/4, paired quarters, short ornamental turns at phrase endings |
| I | 25–49 | 1 | Right sixteenths with two written endings for the first strain |
| II | 50–73 | 2 | Left sixteenths, sustained and tied upper voices |
| III | 74–97 | 2 | Right triplet eighths. The lower staff takes over at cadences, including the last beat before the repeat. Preserve genuine breaks and rests. |
| IV | 98–121 | 3 | Left triplets under upper chords with exchanges between staves |
| V | 122–145 | 3–4 | Interlocking offbeat entries, short rests and ties |
| VI | 146–169 | 4 | Left repeated sixteenths with detached chords, roles exchanged in the middle |
| VII | 170–193 | 5 | Rising and falling right sixteenths and broken groups with rests |
| VIII | 194–217 | 5 | C minor, independent voices with suspensions and changes of clef |
| IX | 218–241 | 6 | C major, staggered imitation, entries in different registers |
| X | 242–265 | 6 | Crossing hands, L.H. above the upper staff. Staff does not uniquely identify hand. |
| XI | 266–289 | 7 | Adagio, varied ornamental subdivisions, short note groups and rests |
| XII | 290–325 | 7–8 | Allegro in 3/4 from the first bar, running left sixteenths, both hands in motion, alternate endings and coda |

The original analysis grouped 1–193, 194–217, 218–290 and 291–325. It missed most changes in texture at backward repeats and placed the final meter change one measure late. Neither the edition nor any passage index is input to the reader.

## Reading on 1 January 2027

Each cell gives the bars, then the bars in which this edition alone differs from the others that hold the bar. That second number mixes real differences between editions with reader errors. Every bar in every edition passes `soundness.py`.

| Passage | Breitkopf 24784 | Peters 40557 | Muzyka 86720 | Porro 104399 | Siloti 697626 |
|---|---:|---:|---:|---:|---:|
| Theme | 24, 0 | 24, 0 | 24, 0 | 24, 1 | 24, 0 |
| I | 25, 3 | 25, 0 | 25, 0 | 16, 4 | 25, 6 |
| II | 24, 2 | 24, 1 | 24, 0 | 24, 6 | 24, 4 |
| III | 24, 0 | 24, 0 | 24, 0 | 16, 5 | absent |
| IV | 24, 0 | 24, 0 | 24, 1 | 16, 8 | absent |
| V | 24, 0 | 24, 0 | 24, 0 | 24, 0 | 24, 5 |
| VI | 24, 0 | 24, 0 | 24, 0 | 16, 1 | 24, 1 |
| VII | 24, 0 | 24, 0 | 24, 0 | 16, 2 | absent |
| VIII | 24, 1 | 24, 1 | 24, 0 | 24, 7 | 24, 5 |
| IX | 24, 1 | 24, 0 | 24, 0 | 24, 7 | 24, 7 |
| X | 24, 2 | 24, 1 | 24, 0 | 16, 6 | 24, 3 |
| XI | 24, 6 | 24, 1 | 24, 1 | 17, 8 | 24, 5 |
| XII | 36, 0 | 36, 0 | 36, 2 | 36, 6 | 35, 16 |
| Unmapped | | | | | 24, 0 |
| Total | 325, 15 | 325, 4 | 325, 4 | 269, 61 | 276, 52 |

**Sound is not the same as right.** The checker sees wrong beat counts, broken figurations and crowded voices. It does not see a pitch one step off, a missing chord note, or a wrong rhythm where the passage has no steady figuration. Porro 218, 219 and 234 were misread and still passed.

Part of the gain is the checker. Sound bars before and after this work, by each version of it:

| Checker | Reading | Breitkopf | Peters | Muzyka | Porro | Siloti |
|---|---|---:|---:|---:|---:|---:|
| As it was | before | 325 | 325 | 323 | 261 | 263 |
| As it was | after | 325 | 325 | 325 | 266 | 266 |
| Now | before | 325 | 325 | 324 | 265 | 272 |
| Now | after | 325 | 325 | 325 | 269 | 276 |

It now judges figurations by passage, and accepts a longer note held over moving ones, a full chord where a passage opens or closes, and one pitch printed in two voices.

### Known reader errors

- Breitkopf 69 (left hand from 1.25 should be C#4 B#3 C#4), 253 (D5 at 1.5 not detected), 271 (timing of D#5).
- Peters 69 (sharp on C3), 254 (E5 not detected), 280 (C6 at 0.5 taken for a tie).
- Muzyka 106 (C4 missing at 1.333, E4 should follow at 1.667), 293 (last G5 of the trill ending is struck with the F#5), 311 (D5 for C5).
- Porro 232: wrong rhythm. The plate lines up notes of different beats, so position and values contradict each other. 23, 89, 143, 170, 207, 227 and 266: wrong or doubtful rhythm, in 143 and 170 beside a rest that was not detected. 226: one inner chord (D4 F4) an eighth of a beat late. 183, 199, 215 and 216: missing low octaves. Others are one step off or lack an accidental. The scan is faint and the plates are old.

Corrected in a second pass over Porro, each checked on the scan: the key of 177-187 (three naturals had been read as flats), the rhythm of 131, 212, 219, 220, 226, 229, 238 and 239, and false notes read from quarter rests in 32, 120, 208 and 251. Porro 222 is not an error. The plate prints F5 dotted, then D#5 and E5 as thirty-seconds.

Siloti is an arrangement, so most of its differences are his. Breitkopf 28, 45, 47, 70, 196, 231 and 272 were checked on the scan and are differences between editions.

K. 265 was used to find these faults, so it is no longer an independent test of this reader.

## r45 checkpoint, 1 January 2027

Incomplete. K. 265 is no longer an independent test. Leave round-trip-2 in place.
The helper folder pianoviz contains audit45.csv (one entry for each printed bar),
coverage45.csv (edition and variation), scan45/ (130 contact sheets from cached
scans and per-page XML), repeat_scan.py, the five *-r45-repeats.tsv lists and lone-r45.txt.
Unchecked and review rows do not count as verified. The 24 unmapped Siloti bars
are printed theme repeats, 9-16 and 33-48. The repeat detector compares one export
at a time. Its windows are four measures, single bars and single-staff quarter
units, with transposition allowed for figures. Compare counters, including rests,
duration, pitch and ties. A mismatch is a review lead only. Sheet labels use
quarter units, zero duration for graces, < for tie stop, > for start, and MIDI
pitch names, so use the XML for spelling.

- r41 tried a dotted-pair proposal through the decoder. No attack changes.
- r42 resolved Porro 23 against 7. The local beamed eighth and sixteenth
  leave a sixteenth gap. Dot D5 and start E5 at 1.75.
- r43 compares simultaneous chord notes independently of event grouping.
  Breitkopf 271 against 287 has a trace of a dot and strong evidence of the
  second note being a thirty-second. D#5 moves from .25 to .375.
- r44 updates the written value too. The r43 render showed the timing change
  alone left the dot missing. Verified the new dot in the PianoPerform -Analysis
  sheet. The opening pair in 271 still renders as separate flags.
- r45 restored the third grace C5 in Peters 23 and Siloti 31. Both have a
  small grace detection below the normal floor after two descending grace
  notes. Its own staff position supplies the pitch. Only those two XML bars
  changed from r44. The attack comparison ignores graces.
- All five both.sh runs against each immediate predecessor held 5687/7508
  across 112 reference pieces, 0 won and 0 lost. No Mazeppa gain included.
  r45 passed the eight suites (135 tests), with 0 differences in harmony parity
  for 24 cases including five whole.xml files. Inspected the annotated render.
  Separate work changed clockread.py and marks.py at 10:00:52 after the r45
  score read. Preserve those changes. The report concerns the saved r45 files.
- Still unresolved, among others, are all prior named errors except the two
  timing fixes above. Peters 207 has a natural before B and a flat before A.
  Inspect the two accidentals together. Peters 280 has an extra tie from .375
  to .5, followed by a genuine one from .5 to 1. Check the Siloti theme ties
  in the review rows before accepting them. No scan audit is implied by the
  automatic checks or the availability of crops.

## After r45

Measured on the PC on 1 January 2027, each run against the one before over the 7,508 bars of the 112 reference scores.
A control run first took in the concurrent Mazeppa work, which had won four bars, so the base is 5,691.

- r46 joins a short curve across a bar line if the same figure has the same curve elsewhere, once with both halves at a
  line break (`curves.repeated_curves`). It restored the tie of F5 into Breitkopf 30, Peters 30 and 47, and Muzyka 30
  and 47. `pitch.paired_natural` reads a faint natural beside a flat when two adjacent heads stand staggered, which gives
  B natural in Peters 207. 5,691 exact bars, none lost. 137 tests, harmony parity 0 differences.
- r47 reads a run of triplet eighths whose last beam crosses to the other staff (`beam_sums.crossing_run`), Porro 89,
  and a sixteenth rest that stands under the quarter before it (`beam_sums.displaced_rest`), Porro 266, where C4 now
  starts at 1.25. Only those two bars changed. 5,691 exact bars, none lost. 139 tests, harmony parity 0 differences.
  The annotated render of r47 was not looked at.

Found on the scans and not corrected: Breitkopf 69 and 253, Peters 69, 254 and 280, Muzyka 106, 293 and 311, Siloti 49
(C5 and B4 together at .25, and a missing tie from C4), Porro 28 and 29 (dotted eighth rests), 32, 36, 39, 53, 77, 143,
170, 183, 207, 226, 227 and 232. Still to check on the scan: Muzyka 278, Porro 43 to 48, 90, 94, 130, 199, 215 and 216,
Siloti 10 to 12, 39, 40, 42 to 44, 50, 51, 67 and 68.

## After r47, read on the scans

Run on 1 January 2027 in a cloud workspace without Windows, on the same five scans. Every bar that differs from r47 was
compared with the printed page. **All 29 are nearer to the print, and none is further from it.** That is a count of changes
looked at, not an accuracy figure: bars both versions read alike were only checked where this ledger lists them.

| Edition | Bars changed |
|---|---|
| Breitkopf 24784 | 69, 203, 246, 247, 253 |
| Peters 40557 | 69, 254, 295, 306 |
| Muzyka 86720 | 106, 295, 306, 311 |
| Porro 104399 | 36, 47 |
| Siloti 697626 | 9 to 12, 40 to 44, 49, 66 to 68, 155 |

Every bar of every edition passes `soundness.py` before and after, which shows how little that check sees of such errors.

What the edits written after r47 did, and what the scans showed to be wrong with them:

- `twins.py` copies certain heads and signs. It took the foot of a thick repeat line for a head, which cost Breitkopf 74
  and 82, and a stem on a staff line for a flat in Porro 222. Both are excluded now.
- `clockread.crosses` took every doubtful double sharp that was not its own mirror image for a fingering. In Chopin
  op. 25 no. 6 that dropped real ones. `twins.crossed` now compares the ink with a double sharp and with the digits. On
  148 double sharps and 41 fingerings it keeps all of the first and removes 37 of the second.
- `heights.level` moves a ledger head if only two neighbours disagree with it. They may now differ by .3 of a step,
  which settles Breitkopf 69.

Added in this pass:

- `curves.whole`: one curve over a two-note chord no longer holds the note that is already held into it. In Siloti's
  theme the two voices take turns, and C4 is struck on the second beat.
- `stemlines.attach`: a head whose box was drawn around several heads looks for its stem at its own edges (Siloti 49).
- `dashes.lettered`: the dots of i and j in a printed line are no octave line (Siloti 40, over the word "repetition").

Still wrong: Breitkopf 271 (beams of the first pair). Peters 280 (tie at .5). Muzyka 293 (G5 of the trill ending struck
with F#5). Porro 39 (F5 read G5), 53 (D#4 and E4 a step off), 77, 143, 170, 207, 226, 227 and 232 (rhythm), 183, 215 and
216 (the 8 under the bass is not read), 266 (D#4 read C#4). Siloti 50 and 51 (one tie missing in each). Checked and right: Porro 28, 29, 32, 43 to 46, 48, 89, 90, 94,
130 and 199, Muzyka 278 and Siloti 39.

Page geometry is stored in a new folder, `pages26`, so the first run after this measures every page again.
