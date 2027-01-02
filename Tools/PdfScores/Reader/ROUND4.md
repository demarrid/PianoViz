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
