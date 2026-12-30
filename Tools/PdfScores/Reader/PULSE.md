# PianoViz timing experiments • 30 December 2026

Keep Audiveris as the default. The new local experiment uses `-PulseScore` and a separate cache. It improves the five-piece result but cannot yet reconstruct unfamiliar scores reliably. The new clean sample is small, strongly concentrated in one sonata, and does not establish performance on other editions.

## Measurements through Unreal

Each row compares the previous visual reader with the new model. Pitch F1 is unchanged at the reported precision. All F1 values are percentages. The duration column requires a strict pitch and onset match as well. The opening-measure experiment is separate.

| Score | Pitch | Exact bars | Strict | Tolerant | With duration |
|---|---:|---:|---:|---:|---:|
| Chopin Op.25/5 |96.6|46.8 → 46.8|91.7 → 91.5|92.1 → 92.0|75.8 → 75.6|
| Beethoven Op.13 |95.5|53.4 → 54.0|82.4 → 83.1|85.8 → 86.1|74.4 → 74.4|
| Liszt S.141/6 |98.7|48.2 → 50.9|73.6 → 74.9|88.8 → 89.0|67.1 → 68.1|
| Liszt S.144/3 |91.3|9.2 → 9.2|40.2 → 40.9|59.7 → 60.9|28.8 → 29.0|
| Liszt S.541/3 |91.0|33.0 → 35.2|61.5 → 67.8|63.4 → 68.2|56.4 → 60.0|
| Liszt pooled |94.8|37.0 → 39.1|60.7 → 62.8|74.4 → 75.9|53.0 → 54.3|
| All five |95.3|46.9 → 48.0|73.1 → 74.4|81.1 → 81.9|64.4 → 65.0|

The existing production figures are 82.3 pitch, 33.2 exact, 68.2 strict, 71.9 tolerant and 61.7 full. The previous visual baseline was recomputed from cached Unreal exports, the candidate from fresh commandlets. The prior two strict regressions against production persist (83.7 Beethoven and 68.9 S.541). The original five were inspected previously and are evaluation only. No fitting or model selection used them. Historical PDFs are mixed quality with mismatched references possible, especially the MIDI for S.144. Do not interpret the pooled score as a historical-scan-only estimate.

## Matched clean evaluations

[Inventory and file hashes](mutopia.json) cover 33 A4 pages and eight matched PDF and symbolic LilyPond MIDI pairs. Five distinct Bach inventions and one Mozart sonata, six compositions. [Bach example](https://www.mutopiaproject.org/cgibin/piece-info.cgi?id=70) identifies Bach-Gesellschaft, the nineteenth-century edition. [Mozart](https://www.mutopiaproject.org/cgibin/piece-info.cgi?id=356) identifies Schirmer 1918 and Breitkopf & Härtel 1878. Mutopia marks each transcription public domain. The script checks the catalogue before acquisition. No recordings, protected editions or externally sourced model training labels were added. The [DCML Mozart collection](https://github.com/DCMLab/mozart_piano_sonatas) follows a different edition and has noncommercial terms. It was excluded. PDMX and other large collections have not been cleared. No new real historical scans were acquired.

Splits were assigned before recognition or degradation. Validation has three inventions. The initial blind run includes two more and all of K.457. This set is now seen. Reserve new compositions before further selection. These are Python XML results. Numbers in parentheses are baseline values where they differ.

| Work | Split | Pages | Printed grid bars | Pitch | Strict | Tolerant | Exact | Full |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Bach Invention 3 | validation |2|60|99.4|99.2|99.2|90.0|97.8|
| Bach 11 | validation |2|23|99.7|99.4|99.7|82.6|98.9|
| Bach 7 | validation |2|23|99.7|99.3|99.7|78.3|98.2|
| Bach 14 | test |3|20|100|100|100|100|99.7|
| Bach 15 | test |2|22|99.9|99.9|99.9|95.5|99.3|
| Mozart K.457 I | test |8|185|99.3|98.5 (98.3)|98.7 (98.5)|84.3 (83.8)|97.4|
| Mozart II | test |6|58|99.7|85.5 (84.2)|90.7 (90.3)|46.6 (43.1)|82.7 (81.4)|
| Mozart III | test |8|320|98.8|96.0|96.0|83.8|90.9|
| Validation | |6|106|99.6|99.3|99.5|85.8|98.3|
| Test | |27|605|99.4|94.6 (94.3)|96.0 (95.9)|81.3 (80.8)|92.0 (91.6)|

The unmodified MIDI evaluator gives validation 93.2 pitch, 71.4 strict, 71.7 tolerant and 35.2 exact. Test goes from 92.1 / 73.7 / 75.3 / 36.6 to 92.1 / 74.0 / 75.4 / 37.1. These are the original blind measurements. The table above is a subsequent reference audit. The first printed bars in [Bach 3](https://www.mutopiaproject.org/ftp/BachJS/BWV774/bach-invention-03/bach-invention-03.ly) and [Mozart III](https://www.mutopiaproject.org/ftp/MozartWA/KV457/sonata3/sonata3.ly) are declared partial in the LilyPond and verified against both PDFs. The MIDI parser partitions from zero into full measures. Repartitioning at 0.5 and 1 quarter without moving a single reference attack or changing predictions corrects the local evaluation. Both pieces scored zero exact bars under the initial grid. Counts are inferred grid sizes, not hand-verified transcriptions.

A separate optical pickup pass looks for an unusually narrow opening relative to adjacent measures, checks continuous coverage and short printed values, and removes excess padding. It has no reference inputs. On the inspected Bach and Mozart examples absolute strict F1 rises from 6.45 to 99.19 and 21.16 to 96.02. The corrected caches also passed Unreal (497 and 2,181 written notes, 90.0 and 83.8 exact). This post-audit diagnostic needs new blind testing. It also selected the one-quarter openings of Chopin and S.541, raising absolute F1 to 32.93 and 24.86 in XML. It can mistake short notes followed by silence for pickups. It stays optional.

A deterministic 145 dpi rescan of the validation pages combined 0.55° skew, fading, a brightness gradient, Gaussian noise and JPEG quality 52. With printed boundaries, strict scores before → after are 99.1 → 99.1, 96.0 → 99.6 and 99.3 → 99.3 respectively. Exact scores remained 90.0, 82.6 and 78.3. This synthetic test cannot substitute for real scans.

## Reconstruction and ablations

The existing selector chooses a whole timing source. Pulse builds a new shortest-path lattice over attack columns. Candidate paths can skip ticks. Costs combine logarithmic spacing and printed duration errors with a beat preference. Other proposals use unions of independent periodic voices, interpolated staff anchors, repeated onset patterns from the same document, literal or normalized values and snapped grids. Denominators include 3, 5, 6, 7, 9 and 11, rounded to 10,080 ticks. Coordinates, voice occupancy, value consistency and recurrence enter an 80-tree extra-trees ensemble. It estimates changes in strict recall, tolerant recall and exact success, plus an absolute exact score. The final utility weights are 0.55, 0.20 and 0.25. No pitch changes are proposed. The decoder cannot split or join existing attack columns, invent missing heads or correct barlines. It preserves ties by comparing eligible note pairs before and after edits using the parser's 0.02-quarter window. Ambiguous changes revert. Bars without a usable path stay in the score.

Training used only the seven S.139 development works. 14,340 candidates from 849 aligned nonempty usable bars. Leave-one-étude-out changes in matched strict attacks / tolerant attacks / exact bars before serialization were +399 / +132 / +3 for strict-only utility, −150 / −270 / +14 for exact-only, and +396 / +171 / +5 for the mixture. The upstream selector was already fitted to all seven, so this is an ablation of the second stage only. Training labels count all extras, including optional grace notes. Test scoring retains the historical exclusions.

On the five older pieces, before the tie safeguard an oracle choosing among these paths strictly matches 15,238 of 18,715 attacks on 1,103 one-to-one XML pairs. Baseline on that same subset matches 13,986. Exact potential before optional grace handling is 566 versus 527. The previous four-proposal oracle used different alignments. Even perfect selection leaves substantial errors. For comparison [Sheet Music Transformer](https://arxiv.org/abs/2402.07596) predicts a score sequence from an image. It was reviewed, not trained or benchmarked. The next useful experiment is joint column membership and voice inference directly from stems, beams, rests and image patches. This would allow attacks to separate or coincide before lattice search. Train against matched written voices, ties and rests, with all variants grouped by composition.

## What still fails

The unchanged bench.py matches ordered attacks within 1/32 and 1/8 quarter, deduplicates unisons on a 1/48 grid, merges ties and allows optional reference graces. Full allows duration error up to the greater of 1/16 quarter or 10%. Pitch-based alignment permits splits and joins up to three bars. Exact requires one-to-one alignment and no unmatched strict attacks. Audited weaknesses include ambiguous same-pitch ties across voices, missing offsets in MIDI pickups, omitted empty or extra hypothesis bars from the exact denominator, and inferred lengths in .notes. The historical chord diagnostic rounds to 1/16 and accepts adjacent bins. It rises from 66.5 to 67.9. It is not an exact chord metric.

Using XML measure lengths with Unreal notes, 536 of 1,117 reference measures are exact, up from 524. Of the rest, 127 have one discrepancy, 55 two and 385 at least three, using the larger attack count minus strict matches. Fourteen structural failures are separate (9 split/join measures and 5 unaligned). Primary observable failures are 206 pure timing, 116 missing, 113 extra, 17 isolated semitone substitutions and 115 other pitch/mixed. A semitone mismatch is not proof of an accidental error. With fixed alignments, correcting only timing could recover at most 206 and reach 66.4%. The analogous counts with no additional timing misses are 68 extra, 21 missing, 11 semitone and 56 mixed pitch. These are accounting bounds. The evaluator cannot establish the causal contributions of missing rests, octave lines, voice assignment, tuplets, tremolos, ties or edition differences from these events alone. Durations alone cannot change the historical exact metric. Exact written voices and rests are unmeasured. The writer uses forwards for silence.

Whole-score strict F1 uses one clock, no alignment, no optional drops, XML lengths and Unreal attacks. Boundary F1 matches accumulated ends within 1/32. Peak drift is the maximum absolute difference at aligned starts. A quarter equals 0.5 seconds at a hypothetical constant 120 BPM. No expressive tempo curve is assumed.

| Piece | Reference → read quarters | End drift seconds at 120 | Peak quarters | Absolute F1 | Boundary F1 | Pitch-free onset recall¹ | Longest run | Exact systems |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Chopin |421 → 423|+1|19|7.97|3.57|96.0|7|0/26|
| Beethoven |2205 → 2275|+35|70|8.26|2.85|86.0|20|19/114|
| S.141 |433.879 → 440|+3.06|6.12|1.88|6.36|82.4|11|5/52|
| S.144 |360.5 → 328|−16.25|39|16.26|45.57|52.6|3|1/40|
| S.541 |589 → 540|−24.5|49|5.98|0|80.4|7|3/30|

¹ One-to-one aligned hits divided by all reference attacks. All 48 pages imported but none had every emitted measure exact. Systems and pages refer to detected units, so omitted reference material may not map to them. S.141 has 220 bars on both sides despite different totals. Beethoven has 600 vs 594, S.144 has 82 vs 76 and S.541 has 90 vs 88. The latter two are shorter despite more bars. Pickup repair alone cannot correct the remaining internal meter and segmentation disagreements. Repeat and edition differences remain unresolved.

The new XML alone gets 95.2 pitch, 74.5 strict, 82.0 tolerant, 64.8 full, 48.3 exact. Unreal merges ties by endpoint proximity, while bench.py uses pitch and XML tie flags. Pairwise XML voice agreement ranges from 51.7% to 95.8% on strict matches. MIDI tracks are proxies. On 1,084 scored Unreal measures, ten-bin expected calibration error for exact success is 12.78 points and Brier loss 0.2054. The other 33 measures are included in accuracy but have no confidence estimate. On the combined clean printed grid 697 predictions yield 29.92 points and 0.1966. Do not use these scores as guarantees.

Local overlays mark strict agreements green and unmatched emitted attacks orange. Missing notes have no circle. The [S.141 page 8 figure](../../../Saved/Omr/pulse/s141no6-gain.jpg) shows parallel double notes across two staves, with XML measure 199 going from 24 discrepancies to zero. [S.541 page 4](../../../Saved/Omr/pulse/s541no3-gain.jpg) also goes from 24 to zero. [S.144 page 6](../../../Saved/Omr/pulse/s144no3-loss.jpg) shows a rolled chord over a continuous cross-staff beam. Measure 48 worsens from 16 to 29 discrepancies against the MIDI. [Individual bar labels and drift](../../../Saved/Omr/pulse/UEtarget.json) and [clean audit](../../../Saved/Omr/pulse/printedtarget.json) use zero-based indices.

## Unreal and reproduction

Built PianoVizEditor Win64 Development with three parallel actions. The initial unity build failed on conflicting Never, Error and Close identifiers. Local renames fixed those collisions. No editor UI or game was launched. The S.137 commandlet reused cached recognition. The original visual path produced 116 pages, 1,701 measures, 58,359 written notes and 117,745 playback events. The first unguarded run lost 22 written notes to changed tie eligibility. The protected run restores all per-bar pitch counts with 117,749 events. That difference is two additional paired attacks and releases after performance processing. The exact playback cause is unresolved. All 584 detected systems have written notes, all report two staves, including five systems on each of pages 107 and 108. This checks the cache against the import, not independent human coverage of every printed system. No S.137 accuracy labels are available. Direct MIDI and MusicXML smoke imports produced 568/1,138 and 300/601 notes/events. Three reader tests, two meter tests and four Pulse checks passed. No interactive hand, color, navigation, recording or rendering QA was performed.

The eight clean runs took about 141 seconds summed after initial model load. Peak PyTorch allocation was 765 MiB, excluding driver and other application memory. CPU refinement took 0.6–2.4 seconds per historical evaluation piece and 13 seconds for S.137. The compressed 7.7 MB local model contains numeric arrays only. For native inference the tree traversal can be ported directly or evaluated with ONNX TreeEnsembleRegressor after parity checks. Detector, geometry and candidate generation still need integration. No ONNX conversion was tested. Keep the fitted weights local pending reference rights review. Upstream notices and rasterizer restrictions in README still apply.

Run from the Reader directory with the existing environment, with only one writer per PDF. Prepare a fresh score as follows, then start the application with `-PulseScore`. Omit `--pickup` to reproduce the primary model.

```powershell
$py = '..\..\..\Saved\Omr\env\Scripts\python.exe'
& $py select_score.py 'C:\Real\Piano\sheets\op25no6.pdf'
& $py pulse.py prepare --pickup 'C:\Real\Piano\sheets\op25no6.pdf'
```

Reproduction requires the existing local references and trusted consensus caches described in README. Training additionally used scikit-learn 1.6.1, joblib 1.6.0, threadpoolctl 3.8.0 and cloudpickle 3.1.3. No pickle is loaded at inference.

```powershell
& $py corpus.py fetch validation blind
& $py stress.py
& $py pulse.py train
& $py pulse.py prepare op25no5 op13no8 s141no6 s144no3 s541no3 70 71 73 72 68 356 357 358
& $py check_pulse.py 70 358 s137
& $py -c "from regress import *; [run(engine,Path('C:/Real/Piano/sheets')/(n+'.pdf'),out,'pulse-'+n,['-PulseScore']) and print(n) for n in pieces]"
& $py pulse_audit.py validation blind five
& $py printed.py --oracle
& $py pickup.py
& $py pulse_audit.py detail
& $py pulse_evidence.py
& $py -c "from pulse_evidence import summarize; summarize('UE'); summarize('printed')"
& $py test_pulse.py
```
