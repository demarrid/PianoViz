# Round 4 experiment register

Started from merged main aa362c93ec6b64a498caad79c6c0169bc7c5feb2, isolated worktree.
The reproduced 112-score cached read exactly matches both Round 3 census JSONs
(6,102/7,508 legacy; 6,213/7,431 corrected). Old evidence and geometry remain
read-only. This register does not contain printed music or reference labels.

Predeclared tests:
- Severe-error evaluator: report written attack and tremolo expansion proxy separately, not actual playback.
  Compare within unique aligned bars; timing density at illustrative 120 BPM is not a
  clinical/physiological limit. Silent alignment has explicit ambiguity.
- Detection collision hypotheses A/B: deployed obj-recall-30m uses objectness-only
  peaks then class/box decoder. Keep all base detections and scores. Classify bounded
  suppressed neighbors of actual accepted measure cells, A local radius 1, B radius
  2 and staff-normalized dense-size screen. Require visible crop ink, compatible
  glyph class/size, nonduplicate spatial identity and multi-scale support or strong
  single classification. Test four-scale fresh read of selected development
  scores ol:6412767, ol:6249298, ol:6001354, ol:5077917, ol:5862368, s139_4.
  Compare actual base fresh vs old cached and A/B independently. Stop default if
  fewer than 10 dev exact gains unless independently justified smaller source-
  verified improvement; any exact loss fails. Full fresh 112 required to promote.
- CPU structural candidates independent (pickup, short-grace, free bar, recurrence)
  diagnostic score set s139_3,s139_4,s139_5,s139_10,ol:6001354,ol:5862368,
  ol:4976604,ol:6632270,ol:4985973. All development; include prior positive and
  negative cases. No reference tuning; stop after no change/no gain and no independent
  severe improvement or any new loss. Candidate outputs are explicitly experimental.
  If a candidate is promoted, frozen full 112, both yardsticks, extra editions
  and manual audit of every changed source bar, including non-exact, are mandatory.
- No new data/weights/models/dependencies. New blind-set manifest preparation is
  conditional on genuinely unseen owner-authorized sources; historical holdout is
  not blind. No reference-derived oracle used in runtime.


Second free-span candidate, predeclared after examining original development S139_4 printed crops: long matched actual octave-dyad runs, 16+ separate columns each, measured alignment within .35 staff space, no visible tuplet numeral, strong eighth value and beam evidence, >2.5x regular length and serious existing 12+ pileup. This tests source-backed printed ordering and duration, no pitch synthesis. Exact and severity gate as above.

Upstream verified direct primary links: https://github.com/kobimusic/copisteria/issues/15 and https://github.com/kobimusic/copisteria/pull/30 (open), https://github.com/kobimusic/copisteria/pull/31 (draft). The upstream class-only secondary confidence and anomalously short measure alternate are materially distinct from initial conservative A/B product scores. New C/D independent trial uses only actual accepted measure neighborhoods, class confidence separately labeled, staff-size/class checks and the same physical novelty and fusion gates; D additionally proposes alternative glyphs at anomalously short measure cells. Independent adaptation under existing Apache-2.0 provenance; no upstream code/model/score download. The upstream proposal also includes more general neighboring peaks, not reproduced here.

A/B crop audit found near-identical repeated rest observations and note/rest cross-class mistakes: C/D robust novelty gate frozen before evaluation, rejecting close same-family rest/accidental and close mutually exclusive note/rest observations while preserving half-staff-spaced distinct notes. Raw hypotheses remain inspectable; C/D use same single forward and shared logits, with D alone adding tiny-measure alt.

Additional octave-presence/cross-hand trials frozen: same measured stem and distinct actual reserve inside current column, neighboring octave chords only nominate search (neighbor head negative fixture); alternating actual shared beam with equal measured values, independent endpoints, and existing bounded timing path. Same nine development scores and exact/severity gate. No guess or new pitch.

## Outcome of the structural gate

Five kinds of CPU structural tests plus octave reserve and shared-beam
alternation were evaluated on development selections; the independently run
pickup, grace, free, recurrence, reserve and alternation variants all yielded
0 exact gains and 0 losses. Their broad variants stay experimental; no score-
specific correction or reference pitch was introduced.

One narrower visually supported rule is default: paired octave dyads in very
long free spans (actual independent visible attacks, strong eighth-note beam
evidence, no printed tuplet, unsupported regular-meter pileup). Two S139_4
physical bars (zero based 30 and 117) changed. The original scans show 27 and
29 successive four-note columns. The old regular 4-quarter spans contained
25/30 simultaneous attacks, 93/86 total distinct attacks; the new 13.5/14.5
quarter spans retain 108/116 attacks, at most four simultaneous. This represents
45 previously collapsed attacks. Reference duration differs from the printed
eighth-note evidence, so the exact metric does not improve, and strict reference
agreement actually falls slightly: corrected 94.3 to 94.2%; legacy 93.7 to 93.6%.
No prior exact bar was lost; all 112 scores, 7,431 corrected / 7,508 legacy
denominators, are retained, including all historical protected bars. Both
authorized K265 and Mazeppa extra edition smoke checks remained unchanged.
The 14->12 false-pileup alarms and 239->184 excess attacks are independently
meaningful, but the worst remaining pileup is still 42 and seven proxy speed
flags exceed those in the reference. The gate does not pretend to solve all
timing failures. Disable via --disable-experiment round4_octave_free for
census comparison; other experimental passes do not become default.

Missing-head audit: 996 reference-label missing attacks across 283 corrected
bars; 716 not freshly traced (including protected), 203 outside bounded
collision windows, 68 close to an accepted primary head (geometry/edition
uncertain), 5 close to a suppressed head class, 3 close to a different
suppressed class, 1 uncertain alignment. Forty actual diagnostic source crops
are kept privately. Some show dense chords and ledger lines; several show a
projection with no obvious ink. The audit's spatial projection is a triage
proxy, not independently labelled symbol ground truth.

Actual fresh GPU A/B on 118 selected pages: 8/10 added fused proposals,
many false duplicate rests, competing glyph types or fingering-like marks.
A/B have zero exact gains/losses relative to their freshly computed base
395/570 corrected, 381/578 legacy; strict agreement fell 84.3->84.2%. Fresh
base itself has one exact gain and one loss compared with historical cached
base, so do not conflate the comparators. The optical experiments remain
off by default; no new weights/dependencies or new published music.

The K-best evaluator now differentiates ordinary pruning and true exhausted
offer budget in the same native ABI. 7,373 eligible bars / 1,140 supported
failed bars: K1/K3/K5 exact reference alternatives 8/36/40;
7,174 ordinary-pruned, only 47 actually hit work offer budget, 0 invalid
limits, peak offers 200,000 and peak retained nodes 8,659. P50/P95/P99 search
approximately 1.13/9.71/34.54 ms. This is timing re-search of retained
events, not joint probability of all optical interpretations. Recalibration
excludes two known printed-duration/edition disagreements. Compositions are
split before fitting, train/calibration/protected 2,659/1,633/3,081. Joint
vs cost-only Brier on development calibration .12263 vs .12438;
protected joint Brier/ECE/NLL .12452/.02410/.40549. This remains an
offline estimate of noisy reference agreement, not per-glyph confidence or
certification of printed truth, and is not plugged into production.

Free-tempo text is retained as printed words, including narrow ad libitum
recognition, with source beat/staff metadata but no invented BPM. A printed
cadenza indication does not by itself identify absolute duration or the
performer's intended rubato.

## Real application round trip and expressive playback repair

The actual cold Python Clock publisher read the supplied v331 PDF (12 pages,
168 bars, 120.8 s) and an original owner-provided S139 pages 15--28 extract
(14 pages, 207 bars, 182.2 s). The warm reread took 11.3/44.0 s;
all 26 per-page MusicXML SHA-256 hashes identical, stamp round-trip-6.
The independently fresh 112-score default census also exactly equals the
promoted experiment's two JSON metric files.

The actual UE entry point exposed a systemic expressive playback failure,
independent of optical recognition: imported XML grace notes have
Length=0 (notated duration is zero), and InterpretationScore::Analyse had
discarded them before the dedicated grace timing logic. BeforeExpression
already rendered those graces in the alternate Performer path; the default
expressive plan omitted exactly every one. The fix lets explicitly marked
zero-metrical-duration grace notes reach the existing scheduler, while
rejecting invalid regular durations and nonfinite time/length. No artificial
pitches, duration values or score marks are inserted.

| Actual commandlet input | XML graces | Pre-expression attacks | Old default | Fixed default |
|---|---:|---:|---:|---:|
| v331 supplied PDF | 258 | 3,996 | 3,738 | 3,996 |
| S139-4 supplied extract | 289 | 7,079 | 6,790 | 7,079 |
| Original synthetic MusicXML, 180 BPM | 2 | 24 | 22 | 24 |

Fresh full Unreal 5.9 VisionEditor build succeeded; actual PianoPerform
-ClockScore -StrokeAudit -BeforeExpression with seed 1 generated the above
streams. Each passed finite/order checks, positive paired note releases,
no overlap on the same channel/key and no held notes/pedal at end.
The written regular-note pitch/onset comparison retained 3,738/3,738
v331 and 6,788/6,788 S139-4; v331 166/168 exact written-bars with same
regular note matches, S139-4 207/207. One v331 pre-existing diagnostic
“No staves detected on page 1” accompanies the separate map enrich step;
all 12 published pages and 168 imported bars are accounted for, and
every non-grace attack agrees. This does not independently verify the
original PDF against human ground truth, nor exercise the live UI,
instrument audio callback, physical device or listening test.

New standalone regression test_strokes.Strokes.test_zero_metrical_duration_graces_from_musicxml
exercises the specific difference from earlier positive-length fixtures.
Run `python round4_app_check.py --engine <UE Engine path>` to reproduce the
actual parser-to-performance proof on the committed original elementary fixture
(no copyrighted repertoire). To repeat on user-authorized existing PDFs,
provide `--pdf` followed by their local paths; this command reports event
counts without changing or claiming ownership of the score.

The strict benchmark identity, optical evidence and actual playback checks
are separate axes. The narrow source correction does not pretend that all
non-exact measures were repaired. The 549 actual scheduled attacks restored
in three app tests are not 549 independently labelled OMR recoveries.

### Source controls

The private source montage includes adjacent control bars: physical 24
has explicit nested triplet brackets and remains excluded; physical 31
has the return common-time sign and regularly grouped beams; 118 has
similar octave writing but no new severe-collapse trigger and remains
unchanged; 182 has explicit tuplets and fermatas (performance timing is
underdetermined). Physical 30 itself includes a printed 3/2 sign at
entry and common time at the right-hand return. That sign must be
preserved, not asserted to make all 27 simultaneous-paired columns
fit exactly six quarters. The literal printed eighth-note ordering and
individual attacks are the repaired part; free-span absolute metrical
interpretation remains editorially ambiguous. The phrase 'il più forte
possibile' at the two corrected locations is a dynamic indication,
not proof of an unmarked tempo. The correction is based on visually
observed structure and severe pileup, not on that text.

Independent attack ledger compares (channel, MIDI pitch) multisets of actual BeforeExpression and fixed default events: all three match exactly, with zero residual missing or extra attacks. Before the fix, those multiset deficits were 258, 289 and 2. This controls count coincidences without assuming identical artistic timing.

Actual shortest same-channel/key re-strike intervals for v331, S139-4
and original fast fixture respectively: 66.54, 19.09 and 20.82 ms.
Shortest positive releases: 49.44, 14.89 and 16.24 ms; minimum off-to-next-on
gaps for that key: 14.64, 4.20 and 4.58 ms. No same-key interval below
10 ms in these outputs. These are schedule measurements, not a claim about
hammer mechanics or general human speed limits. The original fast fixture
has 64th-note values at 180 BPM, including repeated notes.

The broader private Reader unittest discovery was attempted as well: 339 tests
ran; one failure and three errors were due to absent local fixtures, rather
than a reported assertion comparing actual score data (private pulse cache,
two old commandlet exports and immutable variant MIDI 58). Those inputs were
also absent from the authorized prior workspaces. They were not downloaded
or manufactured. The project's configured public release gate excludes
these local-only tests and all 27 suites passed, including the new source and
native performance regressions, with two existing skips.

## Final class-only C/D paired trial

Actual same-weight GPU paired replay 178.64 s: all 118 selected pages
covered; 71 fresh forward passes and 47 trace-proven ineligible pages
reused from the already fresh A evidence. All 118 independent base evidence
files are byte-identical after decompression, so their fresh geometry is
safe to reuse, not the older historical baseline. C 113 unchanged/5
recomputed geometry pages, D 112 unchanged/6 recomputed. The original
synthetic measure-centre fixture was also run in clean and degraded versions:
baseline, C, D each identified 6/6 near and 18/18 distant glyph locations
and classes; this fixture does not reproduce the failure mechanism.

C logs 14,938 bounded raw candidates and 6 fused additions; D logs 14,958
and 7. D additionally records 20 alternate-class undersized measure
hypotheses, 16 surviving initial candidate screening, one standalone
fused addition relative to C. The audit reviewed all 13 arm candidates on
actual supplied images: 5077917 p2-s3 points at the stem between two heads
(false); 5862368 p1-s2 aligns partly off an already visible head (uncertain);
6001354 p1-s1 two overlapping detections of the same rest; S139 p15 one
near-existing head (0.44 staff spaces from the nearest primary); S139 p24
clearly visible head with no nearby primary (nearest note 2.6 staff spaces);
and D-only S139 p27 clearly visible notehead (nearest primary note 2.52
staff spaces). This is a mixture of plausible recovered evidence and outright
false positives; not 13 improved notes. No runtime confidence is promoted.

| Detector arm | Corrected exact / denominator | Legacy exact / denominator | Exact gain/loss | Corrected strict |
|---|---:|---:|---:|---:|
| Fresh frozen base | 395/570 | 381/578 | comparator | 84.3 |
| A | 395/570 | 381/578 | 0/0 | 84.2 |
| B | 395/570 | 381/578 | 0/0 | 84.2 |
| C | 395/570 | 381/578 | 0/0 | 84.2 |
| D | 395/570 | 381/578 | 0/0 | 84.2 |

All four optical variants fail the predeclared promotion bar; no full
112-score corpus fresh detection pass justified for any arm. The 118-page
selection is a development trial, not full held-out optical verification.
The next approach should separately measure true ink location from rendered
staff/stem clutter for the mask-level candidates, annotate directly against
source crops, carry multiple nonexclusive optical alternatives through the
clock and test independently on genuinely unseen authorized compositions.
Do not use the benchmark references to pick pitches or tune protected data.
