# PianoViz PDF reader experiment · 30 December 2026

**Decision. Keep the production importer unchanged.** The local experimental reader substantially improves pitch and wins on aggregate onset accuracy, but misses the requested thresholds and loses strict onset accuracy on two of five scores. There is no independent clean-versus-scan test split, so these numbers cannot certify either target. No new model was deployed by default.

## What reached Unreal

Micro-averages in percent. The three Audiveris rows use the same existing page exports, the same built commandlet and the same evaluation code. The five-piece set has 19,345 reference attacks before optional grace exclusions. Stock Copisteria is scored from its MusicXML. Other rows below use written notes captured from the Unreal import.

| Reading | Pitch P | Pitch R | Pitch F1 | Strict F1 | Tolerant F1 | Strict + duration | Exact bars |
|---|---:|---:|---:|---:|---:|---:|---:|
| Audiveris export, no timing repair | 86.3 | 78.4 | 82.2 | 52.5 | 55.9 | 46.0 | 25.4 |
| Audiveris + rules | 86.3 | 78.8 | 82.3 | 63.5 | 67.6 | 57.9 | 32.9 |
| Current network + Viterbi | 86.7 | 78.3 | 82.3 | 68.2 | 71.9 | 61.7 | 33.2 |
| Stock Copisteria XML | 89.2 | 85.1 | 87.1 | 67.6 | 72.1 | 62.1 | 40.8 |
| Visual decoder, original layout | 95.8 | 92.9 | 94.3 | 62.2 | 72.1 | 52.2 | 37.0 |
| Selector, reject entire invalid proposals | 95.7 | 92.9 | 94.3 | 66.1 | 73.4 | 56.8 | 37.7 |
| Supported staves + monotone anchors | 96.0 | 94.3 | 95.1 | 67.9 | 75.9 | 58.6 | 35.1 |
| Above + meter consensus | **96.0** | **94.6** | **95.3** | **73.1** | **81.1** | **64.4** | **46.9** |

| Piece | Pitch F1 current → new | New P / R | Strict current → new | Tolerant current → new |
|---|---:|---:|---:|---:|
| Chopin Op. 25 No. 5 | 83.4 → 96.6 | 95.7 / 97.5 | 79.1 → 91.7 | 79.1 → 92.1 |
| Beethoven Op. 13 | 90.7 → 95.5 | 97.2 / 93.9 | 83.7 → 82.4 | 85.2 → 85.8 |
| Liszt S.141 No. 6 | 76.1 → 98.7 | 98.9 / 98.6 | 58.3 → 73.6 | 64.6 → 88.8 |
| Liszt S.144 No. 3 | 65.9 → 91.3 | 92.6 / 90.1 | 26.8 → 40.2 | 39.3 → 59.7 |
| Liszt S.541 No. 3 | 81.3 → 91.0 | 90.0 / 92.0 | 68.9 → 61.5 | 68.9 → 63.4 |

## Evidence on the page

The diagnostic pictures below link to local renders in Saved. They are intentionally excluded from Git. The final overlays show grey detection boxes, blue-grey assigned heads, green strict matches, purple strict matches missing from the baseline, orange pitch matches with wrong onset, and red unmatched attacks. A head without a matching emitted event can be a grace note, a tie, or an alignment omission. Colours depend on the reference edition and alignment. They are not ground truth.

- *Un sospiro*, page 7. Five systems are visible. The old darkness test rejected thin staff lines on a black-on-white scan. Only 179 heads were assigned in two surviving systems out of 431 detected. Measuring ink inside noteheads recovered all 431 in five systems, including the middle cadenza. Of these, 46 were treated as grace notes. The previously missing reference bars are now aligned. The cadenza still contains many incorrectly timed attacks. [Before](../../../Saved/Omr/audit/s144no3-preview.jpg) · [After](../../../Saved/Omr/final-audit/s144no3-preview.jpg) · [Cadenza](../../../Saved/Omr/final-audit/cadenza.jpg)
- S.137. Beam groups looked like partial extra staves. Removing unsupported traces that intersect beams restored two rows on the inspected systems. The lower staff on system two no longer appears as the third row in red. [107 before](../../../Saved/Omr/audit/s137-107.jpg) · [107 after](../../../Saved/Omr/final-audit/s137-107.jpg) · [108 before](../../../Saved/Omr/audit/s137-108.jpg) · [108 after](../../../Saved/Omr/final-audit/s137-108.jpg)
- *Pathétique*. On page 5, bar 137 starts with E natural on an unaltered staff, while the reading carries forward E flat. A key transition is missing. Abbreviated alternating bass figures are also visible. This reader does not expand tremolos. Pages 2, 5 and 6 account for 352 pitch misses in aligned bars. When the old meter rejected alternative onsets, it excluded 1,058 strict matches on one-to-one Op. 13 bars. Meter consensus raised actual strict F1 from 70.3 to 82.4. Page 11 alone still has 337 matched pitches with wrong starts. [Opening](../../../Saved/Omr/final-audit/op13no8-preview.jpg) · [Printed bar 137](../../../Saved/Omr/final-audit/tremolo.jpg)
- [S.141 opening](../../../Saved/Omr/final-audit/s141no6-preview.jpg) · [Full overlay set](../../../Saved/Omr/final-audit) · [In-game sheet and roll](../../../Saved/Omr/TourReader/read_2.png)

## Architecture and experiments

The fresh path renders grayscale pages at 3,508 pixels on the long edge. [KobiMusic Copisteria](https://github.com/kobimusic/copisteria) supplies object and attribute predictions at four scales. Voting joins detections. Image geometry locates staves, ledger lines, barlines and octave dashes. Clefs, key signatures, accidentals and octave marks determine pitch, without a melodic plausibility model. Staff alternatives are ranked by geometry. Ties require curve evidence, proximity and equal pitch. Cross-page ties, cue interpretation, voice separation and tuplets are incomplete. Small staves can still be misclassified as ossias.

Durations use detected head classes, dots, rests and stem/voice evidence. The decoder forms columns across staves, anchors complete voices and searches a grid with printed-duration, triplet and spacing costs. Equal subdivisions can represent unnumbered tuplets. Timing proposals include equal spacing, normalized printed values, structured decoding and aligned stock Copisteria timing. Only timing and duration are transferred. The final selector uses a ridge fit on 885 one-to-one development bars from S.139 nos. 1, 3, 4, 5, 9, 10 and 11. Targets count strict matches per reference attack. There is no training on the five evaluation scores. They were inspected for failure analysis across iterations, so this is not a blind validation. No independent unseen labelled corpus was available locally. Hyperparameters were not searched on the five.

The selected timing is constrained to increasing anchors. Missing columns interpolate. A dynamic program votes across bars using independently estimated lengths. Shorter proposals cannot truncate the visual measure. At least two bars in a continuous run must support an extension. The writer uses 10,080 ticks per quarter and explicit backups and forwards. An individual duration error is confined to the measure, but a missing bar, wrong meter or pickup still shifts playback.

On the original visual layout, equal spacing, normalized values, structured decoding without ties and structured decoding with ties scored 56.5, 58.0, 62.0 and 62.1 strict F1 in Python. The unbounded transfer and selector experiments reached 73.0 and 74.6. Those included proposals outside their bar. Even an oracle choosing the best of four proposals per aligned one-to-one bar only matched 15,197 of 18,578 reference attacks strictly (81.8% recall on that subset). That is evidence that the timing proposals themselves need improvement. On S.139 the new staff check alone left pitch F1 at 95.1 and strict F1 at 54.2. The full selector reached 67.5 strict on those training compositions. Earlier octave-line and multiscale figures in the handoff were not rerun.

## Evaluator and calibration

Pitch is a multiset match within aligned bars. Alignment allows up to three bars against one. A maximum-cardinality, minimum-onset-error ordered matcher replaces a greedy nearest match that could steal the only candidate for a repeated pitch. Strict is within 1/32 quarter note and tolerant within 1/8. Full adds duration error at most 1/16 quarter or 10%, whichever is greater. Exact bars require all strict attacks and no extras in a one-to-one alignment. Unisons are deduplicated on a 1/48-quarter grid. Reference grace pitches may absorb otherwise extra notes. Only Op. 25 No. 5 excludes material outside the aligned span. Its final excluded count was zero. Cue durations now advance the cursor. The XML evaluator merges ties by pitch and may conflate voices. MIDI and XML reference editions are not interchangeable. Voice agreement is pairwise agreement about same versus different voice on strict matches within aligned blocks, 99,455 / 111,421 (89.3%) for final XML. MIDI tracks are proxies. This is not hand accuracy.

Calibration used 27,603 development attacks and 18,995 matched-to-metadata evaluation attacks. Ten equal-width confidence bins with Laplace smoothing changed pitch ECE from 4.18% to 5.57% and joint ECE from 21.35% to 22.29%. Pitch Brier score changed from .0446 to .0438, joint from .2310 to .2384. Do not use that calibration in production. A detector score does not measure timing correctness.

## Verification and remaining risk

- UE 5.9 Development Editor target built successfully with the editor UI closed. The commandlet imported 48/48 evaluation pages. The S.137 run used all 116 previously rasterized pages and fused detections, then rebuilt geometry, pitches, rhythm and XML. Unreal logged each page, 1,701 bars, 58,359 written notes and 117,745 playback events. Event checks passed for ordering, valid ranges, releases, overlap and pedal state. This is coverage and integrity evidence only. S.137 has no reference. Its run used visual decoding without the stock timing selector.
- Python scored the final XML at 95.2 pitch F1 and 73.2 strict versus 95.3 and 73.1 in C++. All page and bar counts agreed. On S.137 all 58,065 deduplicated Python attacks matched within .001 quarter, with 58,306 deduplicated C++ attacks and 57,815 matching durations. C++ requires temporal adjacency for ties within .02 quarter, whereas the evaluator uses tie flags. Full parity remains open.
- No global drift guarantee. Reference versus output XML quarter totals were 421 / 423, 2205 / 2275, 433.879 / 440, 360.5 / 328 and 589 / 540 in table order. Editions, pickups, cadenzas and bar counts all affect those totals. Local onset scores do not test cumulative drift.
- A separate fresh GPU run used the restored weights and all four pages of Op. 25 No. 6. It produced 2,545 notes and 5,093 events. The five comparisons reused cached visual detections and stock XML. The same local C++ importer handles both cases. There is no native ONNX port. Python preparation remains required.
- Repeated replay.mid and marks.musicxml imports were byte-stable (2 notes / 6 events and 32 / 272). The older and later marks.notes hashes agree. The diagnostic tap before playback expression reproduced the earlier event file exactly (SHA-256 prefix FC016BCB5772). After expression it matched the later file (B21EB109FD92). The first two velocities changed from 61 and 54 to 58 and 59. The first following controller time moved from 0.03497836 to 0.03655204 seconds. No parser change is needed for that difference.
- The offscreen game tour of *Un sospiro* showed 3,088 sheet items, sought to 45 seconds and played from 12 to 14.768 seconds with the sheet, keyboard and falling notes visible. The tour used the pre-consensus cache. No audible check, systematic hand labels or exhaustive performance tests. Visual output omits slurs, dynamics, hairpins, tempo directions and pedal marks. The current importer remains preferable when those matter.
- The [runbook and licence notes](README.md) cover reader setup and reproduction. See local [diagnostic logs](../../../Saved/Omr) for per-page and per-piece results. Do not ship until fresh labelled scores, duration and expressive-mark tests, cumulative timing, calibration, and distribution rights are addressed.

