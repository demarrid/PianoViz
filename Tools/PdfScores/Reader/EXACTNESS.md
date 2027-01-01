# Exactness follow-up (1 January 2027)

Base: `f8ab707` (the latest theory-and-K.265 branch). The pre-existing
112-score corpus and cached detector evidence are the same for both sides;
nothing was downloaded and no reference was edited.

## Corrections

- Two staves can independently show the same short beamed triplets around
  a sustained note and an opposite-stem chord. Serializing the latter two
  forces both into artificial tuplets. Require matching staff columns,
  two groups of three beam notes, visible beam endpoints, triplet evidence,
  opposite stems, the written value relation, and a rest that closes the
  meter. Offer the resulting overlapping voices to the existing solver.
  A partial proposal, an event dropped from the winning solution or a
  proposal that does not improve decoder cost is rejected.
- Long parallel beams can be mistaken for an adjacent staff by the ledger
  screen. An already detected, confident solid head can be restored only
  when it joins the measured endpoint of its own established stem, has
  matching written duration, strong local ink and ledger support, exactly
  two suspicious long rules, no nearby competing staff and no duplicate.
  It is not a hypothesized pitch or a copied head from another measure.
  This check occurs after geometry loading and before rhythm decoding, so
  both fresh and cached geometry take the same path.

## Validation

Baseline 5,732 of 7,508 exact bars; candidate 5,735 of 7,508.
Three won, zero lost across 112 scores. All three wins are in S.141 no.6,
reference bar indices 139, 194 and 198 (zero-based in exact_bars.py).
The lost bar from the earlier full run is recovered. The source scans
confirmed the voice overlap and the two omitted ledger heads. A fresh
geometry check for this composition independently improved from 173 to
176 of 220 exact bars. Both full-corpus runs otherwise used identical
existing geometry; only the post-geometry reader changed. This is not a
composition-separated blind test of the new rules.

The paired diagnostics independently reproduced the baseline and the
three wins. Their aggregate counters are identical for the other 111
scores, with no change to any remaining failure row.

| Metric (counts) | Baseline | Candidate | Delta |
|---|---:|---:|---:|
| Pitch matches | 119,847 | 119,849 | +2 |
| Strict onset matches | 113,127 | 113,133 | +6 |
| Tolerant onset matches | 114,724 | 114,730 | +6 |
| Duration-qualified matches | 109,737 | 109,745 | +8 |
| Correct chord groups | 46,036 | 46,039 | +3 |
| Exact bars | 5,732 | 5,735 | +3 |
| Voice pairs agreeing / all compared | 1,054,657 / 1,160,167 | 1,054,772 / 1,160,335 | +115 / +168 |

The newly matched attacks change the denominator for voice-pair agreement
(90.9056% to 90.9024%); the attack-level exact-bar metric is not a proof
of improved voice assignment.

The base branch advanced to `4f5fce2` while this work was underway, including
a new pages25 geometry version. The two commits apply cleanly on top.
A separate targeted run using the newer geometry reproduced the three
wins (173 to 176 of 220 bars, zero lost). The full-corpus measurement
above is pinned to f8ab707/pages24; a full paired pages25 run remains
necessary before promoting the combined branch.

### Baseline census: remaining work

The 1,776 non-exact reference bars at f8ab707 split into:

| Metric-level failure | Reference bars |
|---|---:|
| Incorrect/missing/extra pitches in 1:1 alignment | 1,364 |
| Pitch matches but onset does not | 289 |
| Unmapped reference bars | 84 |
| Split or merged alignment | 39 |

Note-level labels emitted by bench: missing 1,519; extra 960; accidental
542; octave 343; step 248; third 171; clef 102. These are plausible
symptoms, not established detector failure modes. The highest remaining
non-exact bar counts include S.139 no.4 (125/206), Op.13 (122/594),
S.139 no.11 (87/156), S.139 no.9 (80/117), S.139 no.10 (63/182),
and Un sospiro (62/76). Prioritize the concentrated pitch/coverage
problems, then the timing-only group. Audit actual print and trace each
case to its first failing processing stage before changing rules.

## Diagnostic workflow

```powershell
# In Tools/PdfScores/Reader, use the existing OMR Python environment.
python exact_bars.py before.json --reader PATH_TO_BASE_READER --geometry BASE_CACHE --diagnostics before-failures.json
python exact_bars.py after.json --geometry CANDIDATE_CACHE --diagnostics after-failures.json
python exact_bars.py --compare before.json after.json

# Quick iteration on one reference; compare with the same selection.
python exact_bars.py part.json --scores s141no6 --geometry CANDIDATE_CACHE --diagnostics part-failures.json
```

The full baseline and candidate must each have the native solver built in
their checkout via build_clock.py. The comparison now fails for a missing
score or a changed reference-bar count, even when no exact bar is lost.
Use separate geometry directories for geometry-changing experiments.
`--no-copies` gets its own cache suffix.

The diagnostic JSON includes aggregate pitch, strict/tolerant onset,
duration-qualified (full), chord, voice-pair and exact-bar counts, then
per-score breakdowns and non-exact reference alignment rows. Those rows
contain pitch deficits, extra pitches, onset mismatches and split/merged
or unmapped alignment identifiers, not transcribed notes. Rank the counts
to find cases worth examining; they are not proof of optical failure modes.
Confirm each proposed explanation against the existing printed edition.

The exact-bar benchmark is **attack pitch and onset within 1/32 of a
quarter note**, not exact note duration, notation, grace notes, ties,
staff/voice, or visual engraving. Check those separately. Do not alter the
score reference to make a reader correction look successful, or use
agreement with a reference edition in place of evidence from the scan.

## Combined integration (1 January 2027)

Integrated the outstanding reader, release, platform and census branches.
The merger keeps the PDFium-compatible image loader and the ledger-head
recovery in the same path. Windows Unreal Editor Development built after
correcting the generated-header ordering. All 13 public release test
suites passed (one Windows-only standalone PDF test skipped because a
GCC-style compiler was unavailable; the PDF writer compiled in Unreal).
Document-link checks passed.

A full 112-score run on an isolated copy of the existing pages25 geometry
produced **5,727/7,508** exact bars: seven won and zero lost against the
previous main benchmark (5,720). On fresh pages26 geometry, S.141 no.6
reproduced 176/220 exact bars, including the three earlier fixes. The full
corpus has not been regenerated from scratch with pages26, and no game
installer or Mac/Linux Unreal package has been published.
