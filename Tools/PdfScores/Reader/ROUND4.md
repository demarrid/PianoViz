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
