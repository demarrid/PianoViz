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
