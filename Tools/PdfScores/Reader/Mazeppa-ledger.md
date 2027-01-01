# Mazeppa, S.139 no.4

## Before changing the reader

The collection has the study on PDF pages 15–28. The separate Muzgiz score is byte-identical to IMSLP 601696. The other scans are the first edition (83042, PDF 14–27) and Busoni (55010, PDF 18–30). The 206 MusicXML measures in the local transcription do not have the same numbering as the print. Never use a printed number to align these.

| Collection page | Habit seen on the page |
|---|---|
| 15 | Chordal introduction, then an unmeasured two-hand cadenza spanning systems |
| 16–17 | Outer chords and short pickups around a central line of sixteenths in pairs of thirds. Frequent clef switches. Leave outer gaps open |
| 18 | Double octaves and alternate small staves. Do not play both alternatives in succession |
| 19–20 | Six eighths across two beats, passing between hands with separate sustained melody and pickup. Explicit triplet brackets at the start then simile. The later rising pairs change grouping |
| 21–22 | Octave link, then two groups of six with an initial rest and short octave shifts above broad rolled bass chords. Repeated thirds and a chromatic line follow |
| 23–24 | Quiet octaves, ossia, crescendo and return of the octave transition |
| 25–26 | Animato redistributes the theme in a shorter meter. Allegro deciso tightens the alternation again |
| 27–28 | Beamed groups, collapse into the sparse Più moderato, then Vivace block chords in D major |

Peter Jost discusses intentional gaps in the outer parts at the first thematic statement [Henle, 2023](https://blog.henle.de/en/2023/02/13/gaps-in-the-notation-liszts-mazeppa-etude/). A complete inner voice is stronger evidence here than summing all durations on either staff.

On the archived geometry before this change 71/206 reference bars were exact both ways. Reference 34 had all 30 pitches but just 13 strict matches. Reference 65 contains cue heads on the printed sextuplets. Suppressing them gives an unreliable comparator.

## Paired readings

Local diagnostics in C:/Real/Piano/mazeppa. The off folders end in -base-0 and the final on folders in -checked-1. The intermediate runs have other names. The report index links to all results. Sources and hashes are in sources.json. No score was installed.

The two notated witnesses are the local s139_4.xml and [PDMX 132858](https://pianosoloist.app/songs/liszt-transcendental-etude4-mazeppa), both 206 measures without repeat signs. They agree strictly in 109 measures. Editorial independence is unknown. The [PDMX catalogue](https://zenodo.org/records/14889671) also lists a Grande étude, a different version. The [IMSLP scans](https://imslp.org/wiki/12_Transcendental_Etudes_%28Liszt%2C_Franz%29) are visual witnesses only.

Sound is the automatic findings test. Compatible means every attack is supported by at least one aligned witness and every attack common to both is present. Counts of missing, extra and disputed attacks are restricted to bars with both witnesses. Different onsets can produce both a missing and an extra. The numbers below are reader bars, including separate cadenza fragments. See sections.csv for per-section and individual-reference results and bars.csv for individual attacks.

| Edition | Reader bars | Sound | Both aligned | Compatible | Missing | Extra | Disputed |
|---|---:|---:|---:|---:|---:|---:|---:|
| Collection | 215 | 197 → 200 | 205 | 82 → 94 | 989 → 811 | 1569 → 1383 | 2639 |
| Muzgiz | 210 | 188 → 191 | 202 | 83 → 91 | 1055 → 904 | 1668 → 1509 | 2641 |
| 1852 | 208 | 187 → 189 | 201 | 55 → 65 | 1439 → 1308 | 2148 → 2011 | 2633 |
| Busoni | 214 | 195 → 198 | 204 | 70 → 78 | 1511 → 1339 | 2105 → 1923 | 2637 |

## Diagnosis

- Timing. At collection page 19, printed 31 onwards, the inner line changes staff halfway through the second triplet. A single staff model squeezed beats together. Group simultaneous heads once, trace six eighths over two beats, require a neighbouring occurrence, then re-decode. Accept only lower cost by at least three with every proposed attack retained. The keys and pitches never enter this proposal. The game labels repeated shared pulses separately from the reader.
- Detection. The first engraving often divides one chord among several events. Keeping them together in the timing proposal makes the rule usable there. Unreliable flag counts still affect pickups. In the earlier theme the middle staff is compressed into a two-staff display. A missing head or an octave sign still requires checking the scan.
- Segmentation. The opening cadenza crosses systems. Ossias and alternative textures can become extra bars. Strict comparison then depends on the alignment, especially on collection pages 15, 18 and 23. A displaced cue is not proof that the pianist should omit it.
- Analysis. The collection starts in D minor and ends on I in D major, consistent with [PTNA](https://enc.piano.or.jp/en/musics/23697). The cadence labels are sparse and provisional. Outer octave returns can trigger false spike warnings. Inspect individual flags in the local report. The page comparisons are automated and only selected systems were reviewed visually.
- Regression. A written value matching the bar length can have a false dot. Preserve a later attack when a distinct downbeat precedes it. A chord split into two stems must not supply an extra attack to a beam. No piece identifier is used.

| Set | Scores | Reference bars | Exact off | Exact on | Lost |
|---|---:|---:|---:|---:|---:|
| Historical | 5 | 1117 | 802 | 803 | 0 |
| S.139 | 7 | 916 | 467 | 472 | 0 |
| Development | 100 | 5475 | 4378 | 4383 | 0 |

## Accepted timing edits

Reader pages start at the extracted study. Mismatches are missing plus extra attacks against the available witnesses. Costs are decoder scores. A lower cost alone does not establish a correct reading.

| Edition | Page / system | Reader bar | Evidence | Cost | Mismatches |
|---|---|---:|---|---:|---:|
| Collection | 5 / 1 | 42 | repeated interlocking eighths | 39.29 → 20.06 | 0 → 0 |
| Collection | 5 / 1 | 43 | repeated interlocking eighths | 62.18 → 24.53 | 20 → 0 |
| Collection | 5 / 1 | 44 | repeated interlocking eighths | 62.23 → 28.73 | 24 → 0 |
| Collection | 5 / 2 | 45 | repeated interlocking eighths | 66.58 → 24.69 | 28 → 0 |
| Collection | 5 / 2 | 46 | repeated interlocking eighths | 66.01 → 28.84 | 32 → 0 |
| Collection | 5 / 2 | 47 | repeated interlocking eighths | 63.94 → 22.98 | 26 → 0 |
| Collection | 5 / 3 | 48 | repeated interlocking eighths | 59.55 → 24.76 | 28 → 0 |
| Collection | 5 / 3 | 49 | repeated interlocking eighths | 64.7 → 25.88 | 43 → 0 |
| Collection | 5 / 3 | 50 | repeated interlocking eighths | 62.03 → 28.14 | 31 → 0 |
| Collection | 5 / 4 | 51 | repeated interlocking eighths | 59.71 → 19.35 | 32 → 0 |
| Collection | 5 / 4 | 52 | repeated interlocking eighths | 66.0 → 29.17 | 42 → 0 |
| Collection | 5 / 5 | 55 | repeated interlocking eighths | 67.43 → 21.59 | 32 → 0 |
| Collection | 5 / 5 | 56 | repeated interlocking eighths | 62.53 → 18.63 | 26 → 0 |
| Collection | 12 / 3 | 158 | dots missed under the beams | 10.67 → 5.98 | 0 → 0 |
| Collection | 12 / 4 | 162 | dots missed under the beams | 10.12 → 6.2 | 0 → 0 |
| Collection | 12 / 4 | 163 | dot missed under the beam | 13.93 → 10.88 | 0 → 0 |
| Muzgiz | 5 / 1 | 37 | repeated interlocking eighths | 48.14 → 27.84 | 0 → 0 |
| Muzgiz | 5 / 1 | 38 | repeated interlocking eighths | 58.64 → 28.41 | 42 → 0 |
| Muzgiz | 5 / 1 | 39 | repeated interlocking eighths | 59.83 → 38.61 | 28 → 0 |
| Muzgiz | 5 / 2 | 40 | repeated interlocking eighths | 64.28 → 28.01 | 44 → 0 |
| Muzgiz | 5 / 2 | 41 | repeated interlocking eighths | 65.23 → 31.55 | 32 → 0 |
| Muzgiz | 5 / 2 | 42 | repeated interlocking eighths | 85.8 → 33.63 | 31 → 1 |
| Muzgiz | 5 / 3 | 43 | repeated interlocking eighths | 64.95 → 29.33 | 32 → 0 |
| Muzgiz | 5 / 3 | 44 | repeated interlocking eighths | 65.22 → 22.77 | 43 → 0 |
| Muzgiz | 5 / 3 | 45 | repeated interlocking eighths | 60.78 → 23.73 | 31 → 0 |
| Muzgiz | 5 / 4 | 46 | repeated interlocking eighths | 55.63 → 15.02 | 0 → 0 |
| Muzgiz | 5 / 4 | 47 | repeated interlocking eighths | 65.1 → 18.18 | 28 → 0 |
| Muzgiz | 5 / 5 | 50 | repeated interlocking eighths | 62.64 → 15.53 | 0 → 0 |
| Muzgiz | 5 / 5 | 51 | repeated interlocking eighths | 51.71 → 12.93 | 0 → 0 |
| Muzgiz | 12 / 4 | 149 | dot missed under the beam | 16.79 → 13.56 | 0 → 0 |
| Muzgiz | 12 / 5 | 153 | dots missed under the beams | 11.22 → 6.18 | 0 → 0 |
| Muzgiz | 12 / 5 | 155 | dots missed under the beams | 9.61 → 5.65 | 0 → 0 |
| Muzgiz | 13 / 1 | 157 | dots missed under the beams | 10.22 → 5.81 | 0 → 0 |
| 1852 | 5 / 1 | 35 | repeated interlocking eighths | 40.79 → 25.11 | 20 → 0 |
| 1852 | 5 / 1 | 36 | repeated interlocking eighths | 47.73 → 31.31 | 28 → 0 |
| 1852 | 5 / 1 | 37 | repeated interlocking eighths | 52.64 → 37.95 | 28 → 0 |
| 1852 | 5 / 2 | 38 | repeated interlocking eighths | 47.37 → 39.89 | 28 → 0 |
| 1852 | 5 / 2 | 39 | repeated interlocking eighths | 45.69 → 30.47 | 28 → 0 |
| 1852 | 5 / 2 | 40 | repeated interlocking eighths | 48.22 → 27.22 | 26 → 0 |
| 1852 | 5 / 3 | 41 | repeated interlocking eighths | 54.0 → 28.86 | 32 → 0 |
| 1852 | 5 / 3 | 42 | repeated interlocking eighths | 51.19 → 24.28 | 47 → 0 |
| 1852 | 5 / 3 | 43 | repeated interlocking eighths | 52.18 → 27.64 | 27 → 0 |
| 1852 | 5 / 4 | 44 | repeated interlocking eighths | 47.36 → 16.34 | 4 → 0 |
| 1852 | 12 / 2 | 146 | dot missed under the beam | 10.97 → 7.94 | 0 → 0 |
| 1852 | 12 / 2 | 148 | dot missed under the beam | 13.37 → 10.19 | 0 → 0 |
| 1852 | 12 / 3 | 153 | dots missed under the beams | 10.62 → 6.83 | 12 → 12 |
| 1852 | 12 / 3 | 155 | dots missed under the beams | 12.22 → 7.46 | 0 → 0 |
| Busoni | 5 / 1 | 41 | repeated interlocking eighths | 41.53 → 21.81 | 14 → 0 |
| Busoni | 5 / 1 | 42 | repeated interlocking eighths | 55.18 → 24.86 | 28 → 0 |
| Busoni | 5 / 1 | 43 | repeated interlocking eighths | 54.73 → 30.15 | 32 → 14 |
| Busoni | 5 / 2 | 44 | repeated interlocking eighths | 66.1 → 25.64 | 45 → 1 |
| Busoni | 5 / 2 | 45 | repeated interlocking eighths | 63.87 → 27.44 | 42 → 0 |
| Busoni | 5 / 2 | 46 | repeated interlocking eighths | 62.55 → 25.76 | 38 → 0 |
| Busoni | 5 / 3 | 47 | repeated interlocking eighths | 64.88 → 26.57 | 32 → 0 |
| Busoni | 5 / 3 | 48 | repeated interlocking eighths | 66.17 → 24.28 | 43 → 0 |
| Busoni | 5 / 3 | 49 | repeated interlocking eighths | 66.25 → 27.37 | 31 → 0 |
| Busoni | 5 / 4 | 50 | repeated interlocking eighths | 72.56 → 20.76 | 34 → 2 |
| Busoni | 5 / 4 | 51 | repeated interlocking eighths | 66.7 → 16.16 | 32 → 0 |
| Busoni | 5 / 5 | 54 | repeated interlocking eighths | 63.48 → 11.5 | 0 → 0 |
| Busoni | 5 / 5 | 55 | repeated interlocking eighths | 60.65 → 11.14 | 0 → 0 |
| Busoni | 11 / 2 | 157 | dots missed under the beams | 12.51 → 6.6 | 0 → 0 |

## Groupings and octave shifts

Compared the checked-1 and groups-1 folders with the theory prior enabled in both. Counts use reader bars with both transcriptions aligned. An octave pair is a missing and an extra pitch exactly twelve semitones apart at the same onset. Timing changes can also change this count.

| Edition | Aligned | Compatible | PDMX octave pairs | Local octave pairs |
|---|---|---|---|---|
| Collection | 205 → 205 | 94 → 102 | 52 → 12 | 30 → 18 |
| Muzgiz | 202 → 202 | 91 → 103 | 46 → 24 | 34 → 29 |
| 1852 | 201 → 201 | 65 → 74 | 76 → 59 | 48 → 49 |
| Busoni | 204 → 204 | 78 → 91 | 53 → 21 | 30 → 19 |

The repeated beam test counts rhythmic positions including the opening rest. The reader checks nested triplets against the other staff, tests a short octave hook against notehead centres and rejects octave signs on a separate optional staff. In reflowed game notation, a uniform six-note division can span a voice change at the initial rest. Printed octave changes inside the run leave the beam intact. The engraver checks clearance over the full octave label.

Across 112 regression scores the exact counts went from 803 to 804 of 1,117 development bars, 472 to 474 of 916 étude bars and 4,383 to 4,384 of 5,475 historical bars. No previously exact bar was lost. The cadenza, alternate staves, cue notes and remaining timing differences still need review. See C:/Real/Piano/mazeppa/groups.html for the renders, grouping.csv for bar details and group-sections.csv for the section totals.

Eight bars acquired automatic warnings despite unchanged missing, extra and disputed attacks. The surrounding triplet pattern now flags collection bars 88, 90 and 91, Muzgiz 86 and Busoni 87, 89 and 90. Collection 181 has a suspected pitch spike. These need visual review. Sound bars total 778 before and 777 after. The game describes the beat as triplet eighths while grouping two beats under each six. The engraving changes alone preserved all four performance files byte for byte. The two synthetic reflow tests passed and Python and game analysis matched on 19 test passages and four readings.

| Edition | Extract page / system | Reader bar | Evidence and correction | Missing + extra on aligned bars |
|---|---|---|---|---|
| Collection | 6 / 5 | 68 | triplets within aligned outer triplets | 6 → 0 |
| Collection | 7 / 3 | 77 | short octave bracket confirmed by adjacent beams | 6 → 0 |
| Collection | 7 / 4 | 79 | equal sextuplets under repeated beams, short octave bracket confirmed by adjacent beams | 18 → 0 |
| Collection | 7 / 4 | 80 | equal sextuplets under repeated beams, short octave bracket confirmed by adjacent beams | 4 → 0 |
| Collection | 7 / 4 | 82 | equal sextuplets under repeated beams | 7 → 0 |
| Collection | 7 / 5 | 84 | equal sextuplets under repeated beams | 19 → 5 |
| Collection | 7 / 5 | 86 | short octave bracket confirmed by adjacent beams | 6 → 0 |
| Collection | 9 / 4 | 112 | octave sign belongs to a separate staff | 17 → 2 |
| Collection | 13 / 2 | 178 | equal sextuplets under repeated beams | 24 → 0 |
| Collection | 13 / 3 | 179 | short octave bracket confirmed by adjacent beams | 4 → 0 |
| Collection | 13 / 3 | 180 | equal sextuplets under repeated beams, digit and hook over beam ending, digit and hook over beam ending | 24 → 6 |
| Muzgiz | 7 / 3 | 70 | short octave bracket confirmed by adjacent beams | 2 → 0 |
| Muzgiz | 7 / 3 | 72 | short octave bracket confirmed by adjacent beams | 2 → 0 |
| Muzgiz | 7 / 4 | 73 | short octave bracket confirmed by adjacent beams | 2 → 0 |
| Muzgiz | 7 / 4 | 74 | short octave bracket confirmed by adjacent beams | 2 → 0 |
| Muzgiz | 7 / 4 | 75 | short octave bracket confirmed by adjacent beams | 2 → 0 |
| Muzgiz | 7 / 4 | 76 | short octave bracket confirmed by adjacent beams | 2 → 0 |
| Muzgiz | 7 / 5 | 77 | equal sextuplets under repeated beams, short octave bracket confirmed by adjacent beams | 19 → 0 |
| Muzgiz | 7 / 5 | 78 | short octave bracket confirmed by adjacent beams | 2 → 0 |
| Muzgiz | 7 / 5 | 79 | equal sextuplets under repeated beams, short octave bracket confirmed by adjacent beams | 19 → 0 |
| Muzgiz | 7 / 5 | 80 | short octave bracket confirmed by adjacent beams | 1 → 0 |
| Muzgiz | 8 / 1 | 82 | short octave bracket confirmed by adjacent beams | 2 → 0 |
| Muzgiz | 13 / 4 | 169 | equal sextuplets under repeated beams | 22 → 2 |
| Muzgiz | 13 / 4 | 170 | short octave bracket confirmed by adjacent beams | 8 → 4 |
| Muzgiz | 13 / 5 | 174 | equal sextuplets under repeated beams | 24 → 0 |
| 1852 | 7 / 3 | 67 | equal sextuplets under repeated beams, short octave bracket confirmed by adjacent beams | 14 → 2 |
| 1852 | 7 / 3 | 68 | equal sextuplets under repeated beams | 4 → 0 |
| 1852 | 7 / 3 | 69 | equal sextuplets under repeated beams | 22 → 2 |
| 1852 | 7 / 3 | 70 | short octave bracket confirmed by adjacent beams | 6 → 0 |
| 1852 | 7 / 4 | 75 | equal sextuplets under repeated beams, short octave bracket confirmed by adjacent beams | 18 → 0 |
| 1852 | 7 / 5 | 76 | equal sextuplets under repeated beams | 12 → 0 |
| 1852 | 7 / 5 | 77 | equal sextuplets under repeated beams | 17 → 0 |
| 1852 | 7 / 5 | 78 | short octave bracket confirmed by adjacent beams | 1 → 0 |
| 1852 | 7 / 5 | 79 | equal sextuplets under repeated beams | 7 → 2 |
| 1852 | 9 / 3 | 105 | equal sextuplets under repeated beams | 1 → 1 |
| 1852 | 9 / 4 | 109 | equal sextuplets under repeated beams | 0 → 0 |
| 1852 | 13 / 1 | 166 | equal sextuplets under repeated beams | 4 → 0 |
| 1852 | 13 / 1 | 167 | equal sextuplets under repeated beams | 22 → 12 |
| 1852 | 13 / 1 | 168 | equal sextuplets under repeated beams | 40 → 6 |
| 1852 | 13 / 1 | 169 | short octave bracket confirmed by adjacent beams | 12 → 4 |
| 1852 | 13 / 2 | 170 | equal sextuplets under repeated beams | 12 → 4 |
| 1852 | 13 / 2 | 171 | equal sextuplets under repeated beams | 20 → 0 |
| 1852 | 13 / 2 | 172 | equal sextuplets under repeated beams | 8 → 0 |
| 1852 | 13 / 2 | 173 | equal sextuplets under repeated beams | 22 → 16 |
| Busoni | 7 / 1 | 74 | equal sextuplets under repeated beams | 2 → 0 |
| Busoni | 7 / 1 | 76 | equal sextuplets under repeated beams | 2 → 0 |
| Busoni | 7 / 2 | 77 | short octave bracket confirmed by adjacent beams | 2 → 0 |
| Busoni | 7 / 2 | 78 | short octave bracket confirmed by adjacent beams | 2 → 0 |
| Busoni | 7 / 2 | 79 | equal sextuplets under repeated beams | 7 → 0 |
| Busoni | 7 / 2 | 80 | short octave bracket confirmed by adjacent beams | 2 → 0 |
| Busoni | 7 / 2 | 81 | equal sextuplets under repeated beams | 2 → 0 |
| Busoni | 7 / 3 | 82 | equal sextuplets under repeated beams | 2 → 0 |
| Busoni | 7 / 3 | 84 | equal sextuplets under repeated beams | 2 → 0 |
| Busoni | 7 / 3 | 85 | equal sextuplets under repeated beams | 2 → 0 |
| Busoni | 8 / 2 | 107 | equal sextuplets under repeated beams | 4 → 2 |
| Busoni | 8 / 4 | 111 | octave sign belongs to a separate staff | 16 → 1 |
| Busoni | 12 / 1 | 172 | equal sextuplets under repeated beams | 6 → 4 |
| Busoni | 12 / 1 | 173 | equal sextuplets under repeated beams, short octave bracket confirmed by adjacent beams | 14 → 0 |
| Busoni | 12 / 1 | 174 | short octave bracket confirmed by adjacent beams | 8 → 4 |
| Busoni | 12 / 1 | 175 | equal sextuplets under repeated beams | 8 → 0 |
| Busoni | 12 / 2 | 177 | short octave bracket confirmed by adjacent beams | 12 → 0 |
| Busoni | 12 / 2 | 178 | short octave bracket confirmed by adjacent beams | 8 → 4 |

## Opening rolls, print and sound

Worked out on the PC on 1 January 2027, after the tables above.

- The opening has nine rolled chords in three measures. The reader took the waves for bar lines and wrote eleven bars.
  `clockread.rolled_edges` now tells them apart by the width of the stroke, which pulses once a wave, and asks for two such
  strokes in a row with chords on both staves behind them. The collection reads as three measures with two, three and four
  rolls. The opening agrees with both transcriptions in the collection, Muzgiz and Busoni. Measures two and three of the
  1852 edition still differ. A first version also fired in two other scores. The narrower rule lost none of the 7,508 bars.
- A roll is one line of tapered curls through both staves (`RollNumber` carries the MusicXML number).
- Even triplets and sextuplets are numbered once a line while they go on. Mixed groups keep their bracket. A page that
  says which numbers it prints is followed.
- Directions, octave lines and measure numbers keep clear of each other, and long directions are set smaller.
- Numerals, chord symbols and measure numbers use Source Serif 4.
- Settings, Score, Export PDF writes the sheet with or without the analysis, on A4 or Letter, with or without measure
  numbers (`score_pdf.py`).

The checks of the two exported PDFs and of the listening page (`C:/Real/Piano/mazeppa/listen.html`) were cut off. The
engraving rules and the export are covered by `test_reflow.py` on made-up notes. Look at the real pages once more.
