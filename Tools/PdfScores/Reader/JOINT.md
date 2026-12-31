# Joint PDF reconstruction experiment

Keep the production importer unchanged. The new experimental switch is -JointScore. The clean sample is encouraging but the difficult five-score set still has 580 measures that disagree with the original reference. The biggest observed risk is confidently playing plausible notes at the wrong time.

## Interpreting the historical results after listening review

The 48.1% figure measures exact agreement with one reference. Its complement cannot estimate the reader error rate. The player accepted examples 5, 6, 7, 9 and 10 and identified reader errors in 1, 2, 3, 4 and 8. These ten examples were chosen for variety. Do not extrapolate their proportions. Of 580 mismatches, 570 remain unreviewed. A matching reference can also share an error.

[Review ledger](historical_review.json) records one-based reference indices and hashes of the original PDF and Unreal note export. Run historical_review.py to regenerate the separate review-status file. Changes to the source or predictions invalidate the associated verdicts. These labels must stay outside training and inference.

Evaluate each engraving against its own printed notes and verified symbolic source first. Compare across at least two independently sourced PDF and MIDI families per work before attributing discrepancies to the importer. Keep unresolved and source-dependent readings separate. A majority across editions cannot override a legitimate reading of the actual input. Match movements, repeats, pickups, ornament conventions and bar divisions before comparing attacks. Renderings of one transcription share a single source family.

## Multiple readings of the same work

[Manifest](joint_inventory.json) records six additional Bach compositions, twelve PDFs, 29 pages, six published symbolic MIDI files and six LilyPond sources. The two validation pieces occupy ten pages, the other four occupy nineteen. Every entry passed the Mutopia Public Domain and Bach-Gesellschaft source checks. The edition is nineteenth century. Source URLs, SHA-256 hashes, paper sizes, MIDI grid counts and split labels are in the manifest. Files stay local. Mutopia 174 failed screening. No recordings or new commercial editions were used.

A4 and Letter sometimes paginate differently, as in BWV 784. They share the same transcription. For each work verify_variants.py independently parses the two relative LilyPond voices, meter, rests, ties, chords and the supported tuplet syntax into a second, piano MIDI. It checks input hashes and requires agreement with the published MIDI on every measure length and multiset of pitches, attacks and durations at 480 ticks per quarter. Unsupported or mismatched material fails review. This narrow parser is only intended for the pinned fixtures. Track numbering and instrument changes do not affect this comparison.

One inspected exception is [BWV 776](https://www.mutopiaproject.org/cgibin/piece-info.cgi?id=55). The grace immediately before bar 32 shortens the previous same-pitch note in the published MIDI. The score-time render leaves the grace unmeasured. The verification check joins only this contiguous pair for comparison and leaves both MIDI files intact. We score each separately. For each layout the published MIDI gives 30/32 exact, the score-time version 31/32. Both yield 99.7 strict F1. This is an editorial timing convention, with the difference assigned to bar 31 by the MIDI clock.

These are twelve MIDI files from six transcriptions, with no independent edition or expressive performance validation. A shared copying mistake can survive all checks. No claim of error-free sources follows from this test. Never use a second render as an independent vote or a performed MIDI as the printed clock. The historical references remain legacy comparisons with unresolved edition differences.

| Work | Split | A4 exact | Letter exact | Exact in all four comparisons | Variable bars | Never exact |
|---|---|---:|---:|---:|---|---|
| BWV 773 | validation |24/27|24/27|23|2, 10|11, 21|
| BWV 775 | validation |47/52|47/52|46|20, 32|21, 22, 30, 47|
| BWV 776 | blind |30/32|30/32|30|31|32|
| BWV 779 | blind |34/34|34/34|34|none|none|
| BWV 781 | blind |25/32|26/32|25|12|2, 10, 20, 21, 25, 31|
| BWV 784 | blind |24/25|24/25|24|none|6|

The two layout columns use published MIDI. All four requires both PDFs to match both MIDI files. Each bar counts once. The blind intersection is 113/123 (91.9%). All references and layouts of a work stayed together. Membership was assigned before recognition. The second model was frozen before blind recognition. The reference reader was extended afterward to parse chords and tuplets and check the printed grace. Predictions did not change. These works are now seen.

### Paired optical results

Python MusicXML, micro-averaged across layouts with the published reference. The paired layouts are correlated. Absolute uses a single clock. Full requires duration in addition to strict pitch and onset.

| Set | Pitch F1 | Strict | Tolerant | Full | Exact bars | Absolute |
|---|---:|---:|---:|---:|---:|---:|
| Validation Pulse |99.6|99.4|99.6|98.7|140/158|99.40|
| Validation Joint |99.6|99.6|99.6|98.8|142/158|99.58|
| Blind Pulse and Joint |99.8|99.7|99.7|99.5|227/246|99.70|
| Degraded validation Pulse |98.7|97.1|97.5|96.4|137/158|—|
| Degraded validation Joint |98.7|97.3|97.5|96.6|139/158|—|

The synthetic rescan uses stress.py at 145 dpi, rotation, fading, a gradient, noise and JPEG compression. BWV 773 Letter lost a measure boundary (26 vs 27) and strict fell to 92.0. No new real historical scan set was validated. BWV 784 Letter also went through the actual Unreal PDF cache, yielding 565 written notes, 1,131 events and 96% exact.

[Corrected bar 26](../../../Saved/Omr/joint/58a-gain.jpg) shows two lower-staff timing corrections on BWV 773. [Remaining discrepancy](../../../Saved/Omr/joint/58a-remaining.jpg) uses the same green strict matches and orange unmatched emitted heads. Missing heads have no marker. These are local diagnostics.

## Reconstruction

[MUSCIMA++](https://github.com/OMR-Research/muscima-pp) separates graphical primitives from attachment edges. We use an analogous attachment graph over existing Copisteria detections and pixels. Unlike an image-to-sequence model such as [Sheet Music Transformer](https://arxiv.org/abs/2402.07596), this experiment keeps detected pitches and reranks alternate graphs. Neither external model nor dataset was trained here.

Match printed coordinates, pitch, staff and grace state to XML. Estimate a stem axis and admit displaced seconds. Link to detector beams and thick ink strips recovered with morphological openings at three slopes. Require vertical ink between the estimated stem and beam. Propose different chord columns, separate staff and stem-direction lanes, and proportional beam sequences that can cross staves. Preserve display staff. An independent lane can reassign voice and onset. Durations remain inherited except for clipping at the bar end. Reject new same-pitch unison collisions. Skip edits to bars containing ties or graces. No reference is consulted when proposing or ranking graphs.

Only the seven S.139 development études trained the 72-tree ExtraTrees regressor. Rows describe entire alternatives including voice gaps, onset changes, spacing conflicts, beam coverage and grid fit. The target consists of changes in strict recall, tolerant recall and exact success plus absolute exact success. Selection weights are .45, .15 and .40 with Pulse retained at nonpositive estimated gain. Version one had 630 training rows and no validation gain. Adding pixel strips and alternate stem columns gave 963 rows and two more exact validation bars. No structural truth supervision or GNN training was attempted. The local numeric model Saved/Omr/joint/rank.npz has SHA-256 04b9f09f364ab9ccdf5ee3c3efffbbbebd0a658a92a6b1919223f3dfc13af19f. Keep fitted arrays local pending review of the older development reference rights.

Voice-pair F1 on strictly matched blind attacks went from 99.968% to 100% against MIDI tracks. Shared-onset F1 was 100% for both. These conditional metrics exclude unmatched notes and the two-track sources have very few actual chords. There were no positive validation same-voice chord pairs. The blind chord proxy reached 100%. No reliable cross-staff or beam ground truth is available. The synthetic cross-staff unit test checks a four-head alternating run and a tie veto. This is insufficient to validate the rolled chord and continuous beam in [Un sospiro](../../../Saved/Omr/pulse/s144no3-loss.jpg), where the model chose no cross-staff alternatives.

## Historical comparison in Unreal

[Definitions and previous results](PULSE.md) remain in force, including optional grace handling, strict 1/32 and tolerant 1/8 quarter windows and the historical Chopin scope. Production and visual numbers are prior reports. Pulse and Joint were rerun through PianoPerform. No per-piece correction was fitted.

| Method | Pitch F1 | Strict | Tolerant | Full | Exact |
|---|---:|---:|---:|---:|---:|
| Production |82.3|68.2|71.9|61.7|33.2|
| Visual |95.3|73.1|81.1|64.4|46.9|
| Pulse |95.3|74.4|81.9|65.0|536/1117|
| Joint |95.3|74.4|81.9|65.0|537/1117|

Joint pitch precision 96.0%, recall 94.6%. First drift is the first aligned reference start beyond the strict tolerance. Peak and end drift are quarter notes. Reference start 1 can align after extra opening material.

| Piece | Pitch | Strict | Tolerant | Full | Exact % | Absolute | Boundary F1 | First drift | Peak | End |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Chopin Op.25/5 |96.6|91.6|92.0|75.7|46.8|7.97|3.57|2|19|+2|
| Beethoven Op.13 |95.5|83.2|86.2|74.5|54.2|8.26|2.85|10|70|+70|
| Liszt S.141/6 |98.7|74.9|89.0|68.1|50.9|1.88|6.36|1|6.12|+6.12|
| Liszt S.144/3 |91.3|40.9|60.9|29.0|9.2|16.26|45.57|19|39|−32.5|
| Liszt S.541/3 |91.0|67.8|68.2|60.0|35.2|5.98|0|2|49|−49|

537 exact, 128 one error, 57 two, 381 three or more and 14 structural. The discrepancy categories are 205 pure onset, 116 missing, 113 extra, 115 mixed, 17 semitone, nine segmentation and five unaligned. The fixed-reference timing-only ceiling remains 742/1117 at fixed alignment. On 647 aligned measures with competing hypotheses, ten-bin calibration error was 9.86 percentage points and Brier 0.2031. That selective subset cannot certify whole-score confidence. [Local per-bar results](../../../Saved/Omr/joint/ue.json) include drift and alignments.

### Cumulative XML ablation

| Enabled alternatives | Strict hits | Exact |
|---|---:|---:|
| Pulse |14271|539|
| Plus chords |14271|539|
| Plus lanes |14283|540|
| Plus within-staff beams |14286|540|
| Plus cross-staff beams, final joint selection |14286|540|

XML and Unreal have different tie handling. The cross and joint labels use the same final set of hypotheses. The oracle over 1,939 options in 643 aligned competing bars could gain 614 strict attacks or 11 exact bars over Pulse, before serialization and optional grace handling. Those are separate maxima. The narrow candidate set and unchanged pitch inventory bound this approach.

The separate recovery audit revisited actual multiscale heads below the normal .30 confidence floor down to .10. It required a nearby onset within .55 staff spaces, excluded existing heads and projected pitches using the page geometry. On frozen XML alignments, only 17/53 added pitches were useful (32.1% precision, 17/1083 or 1.57% recall of aligned pitch misses). Fifteen matched strictly. Exact changes by row above were +2, +8, +2, 0, −3. S.541 contributed 30 additions with zero matching missing pitches. Reject this approach for playback despite a net nine extra exact bars. It remains offline.

## Integration and limits

Background Win64 Development build, no editor UI. Separate hash_joint directories require completed Pulse input. New PDFs use direct rasterization and ink strips. Cached historical pages additionally use fused beam detections. Runtime was 1.58–5.0 seconds per historical piece and 35.53 seconds for S.137 after recognition. Clean GPU runs peaked at 732 MiB of PyTorch allocations excluding the driver and other processes. The CPU tree arrays could be exported to ONNX after feature and parity tests. No native graph inference or automatic cache preparation was deployed.

S.137 used all 116 cached pages. Manual contact-sheet counts of primary systems, with closer inspection of ambiguous margins, agree page by page with 584 detected systems. Alternate ossia are excluded. Horizontal line counting alone gave many false discrepancies. All 1,701 measures were imported with 58,359 written notes. Every primary system contained notes and reported two staves, including five systems on each of pages 107 and 108. This checks coverage at system-count granularity, not every note or the identity of every region. No musical ground truth is claimed. Direct MIDI and MusicXML smoke tests produced 634/1,270 and 291/585 written notes/events.


The new -StrokeAudit commandlet option measures a separate diagnostic performance pass. The parser's written-note export and the performer's input have different counts. All three modes passed 59,025 notes into Perform, merged 41 simultaneous unisons and generated 58,984 strokes. The same-pitch, same-channel gap filter in ScorePerformer.cpp collapses strikes less than 30 ms apart. Pulse merged 110 and both Joint and Visual merged 112. With one program change this gives 117,749 versus 117,745 events, resolving the earlier four-event difference. Individual pitch histograms also changed. Equal totals do not imply identical performances.

Thirteen tests passed. The C++ diagnostics do not change the 30 ms threshold or playback behavior. Interactive hand coloring, rendering, recording, timeline and game controls were not tested. The next experiments should target document-level boundary hypotheses and train a symbol verifier on separately labeled ink crops, with ambiguous low-confidence notes left out until externally validated. Independent historical editions and multi-voice labels remain essential. This round did not establish accurate rest, tie, tuplet, tremolo, accidental or hand reconstruction. No broader deployment is justified.

## Reproduction

Use the existing local environment from Tools/PdfScores/Reader. Follow [Pulse setup](PULSE.md) for the seven local development references, consensus caches and historical baseline caches. Do not use the old regression/pulse-s137 exports as the guarded baseline. Regenerate the commandlet outputs with the current build. One writer per cache.

~~~powershell
$py = '../../../Saved/Omr/env/Scripts/python.exe'
& $py variants.py fetch
& $py variants.py validation
& $py pulse.py prepare s139_1 s139_3 s139_4 s139_5 s139_9 s139_10 s139_11
& $py joint.py train
& $py variants.py blind
& $py joint.py prepare s137
& $py joint_audit.py clean regression historical ablate
& $py joint_metrics.py
& $py joint_recovery.py
& $py joint_review.py
& $py joint_stress.py
& $py -m unittest test_joint test_reader test_pulse expand_test
~~~

For another PDF, run select_score.py, pulse.py prepare and joint.py prepare in that order with the same absolute PDF path. Use the experimental switch only after the last stage succeeds. The alternate MIDI files, source PDFs, diagnostic images and numeric arrays remain local under Saved/Omr. The manifest is the source verification pin. Upstream reader and rasterizer terms in [README](README.md) still apply.

## Beethoven source comparison

Run edition_review.py fetch recognize compare from this directory. [Source pins](beethoven_sources.json) cover all three Mutopia movements, 22 pages. The older local MusicXML was rendered as a symbolic MIDI attack grid, with 8,249 attacks checked on round trip. Comparison retains the original XML boundaries and optional graces. The other source is the published Mutopia MIDI paired with the new PDF. The older XML's editorial lineage is uncertain. No independent vote is assigned to its conversion.

The third movement begins with a printed three-eighth-note pickup. Correcting the MIDI grid without shifting any attacks raised reference agreement from 0 to 197/211. Across all movements the references agree on 556/594 original measures. For the 272 legacy Beethoven mismatches, 261 have reference agreement, 10 show differing reference readings and one lacks a one-to-one alignment. None of those counts establishes causality. In particular the references agree on examples 7 and 10 despite the player's acceptance of the original PDF readings.

New PDF against its matched MIDI through Python XML scored 210/312, 30/73 and 154/211 exact. These are separate comparisons with different denominators from the original Unreal benchmark. The second PDF matched its reference in examples 4 and 8. No additional edition has been tested here for the four other historic works.
