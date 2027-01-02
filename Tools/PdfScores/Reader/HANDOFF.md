# Handoff: rebuild Vision's PDF sheet music reader

You are taking over unfinished work. This file is self-contained; you have not seen the conversation behind it.
State as of 2026-12-29.

## The goal, as the owner set it

Vision is an Unreal Engine 5.9 piano visualizer in `C:\Repositories\Vision`. It imports PDF scores, and its
reading of them is not good enough. The owner wants a fundamentally more accurate PDF-to-playable-music system, not
another round of tuning on the present one (Audiveris, then a small rhythm network and Viterbi).

Targets:

- At least 98% pitch precision and recall on clean, conventionally engraved piano scores.
- At least 95% joint pitch and onset on clean scores, 90% on difficult but legible scans.
- Every page read. No timing drift through a piece because one bar was misread.
- If a target cannot be reached, show the bottleneck with experimental evidence. A five-point gain is not a reason to stop.

What the owner asked for:

- Find where recognition fails at each stage, from PDF to playback events, and show it with overlays on the score.
- Read pitch and octave marks from the image, never from what is musically plausible. Keep probabilities where a symbol is ambiguous.
- Decode rhythm from visual evidence with structured inference. Look at Un sospiro and the Pathetique in particular.
- Audit the evaluator. Report strict and tolerant metrics separately, and check typical errors against the page by eye.
- Compare: original Audiveris; with rule repair; with the present network and Viterbi; with better visual parts;
  other pretrained readers; hybrids; anything newly trained. Include ablations and confidence calibration.
- Ship a part only if it helps on real scores it has not seen.
- Work through the app's real import. Keep MIDI and MusicXML import, sheet display, hand detection, timeline
  navigation, and the performance and visualization systems working.
- Check Python against C++, run real Unreal builds, and import the whole 116-page `s137.pdf`.
- Investigate the earlier MusicXML playback-event discrepancy without assuming another session caused it.
- Keep weights, scripts and instructions somewhere durable and versioned, within their licences.
- Final report: root causes, before and after figures, pictures of corrected failures, architecture, training and
  evaluation method, ablations, remaining failures, build and regression results, licensing. Separate what is verified
  from what is a guess, incomplete or untested.

Limits the owner stated:

- Do not tune on the five test pieces: `op25no5`, `op13no8`, `s141no6`, `s144no3`, `s541no3`.
- Do not circumvent security restrictions. If a model may not be run, use another one.
- Look at the git working tree before changing files, and preserve other sessions' changes.
- Use the GPU without disturbing other running programs.
- From `AGENTS.md`: the project folder is the source of truth. Keep Unreal Editor closed for C++ work. Run builds and
  diagnostic renders in the background. For a play test run `Play-Vision.ps1` and leave the game running. Use PIE only if asked.

## Where it stands

- Nothing is committed. The branch is `main` with one commit and a large uncommitted tree, mostly from other sessions.
- This work changed no file under `Source/`. The app still imports with Audiveris.
- The pitch half of a new Python reader works. Rhythm, voices, ties and MusicXML output are not started.
- No model has been trained. No Unreal build or import has been run for this work.

### Main finding

The present app does not fail because the notes are hard to see. A pretrained symbol detector boxes nearly every
notehead, clef, accidental and beam on the pages inspected. The errors come from interpreting them: which staff a note
belongs to, which clef or key is in force, where an 8va line runs, and how the notes line up in time. So the plan is to
keep that detector and replace everything after it.

The detector is the one in Copisteria (KobiMusic, code and weights Apache-2.0; its NOTICE must be kept, with credit and a link).

### Figures

Current app and stock Copisteria, from `bench.py` over the five test pieces, in percent:

| Reader | Pitch P | Pitch R | Pitch F1 | Pitch + onset, tolerant | Pitch + onset, strict | Also right duration | Exact bars |
|---|---:|---:|---:|---:|---:|---:|---:|
| Current app | 86.7 | 78.3 | 82.3 | 71.9 | 68.2 | 61.7 | 33.2 |
| Stock Copisteria | 89.2 | 85.1 | 87.1 | 72.0 | 67.6 | 62.1 | 40.8 |

Tolerant is within 1/8 of a quarter note, strict within 1/32.

New reader, pitch only, from `pp.py`:

| Piece | P | R | F1 | Current app F1 |
|---|---:|---:|---:|---:|
| Chopin Op. 25 No. 5 | 95.5 | 97.5 | 96.5 | 83.4 |
| Beethoven Op. 13 | 95.6 | 93.2 | 94.4 | 90.7 |
| Liszt S.141 No. 6 | 98.6 | 98.8 | 98.7 | 76.1 |
| Liszt S.144 No. 3, Un sospiro | 91.8 | 80.1 | 85.6 | 65.9 |
| Liszt S.541 No. 3, Liebestraum | 89.3 | 92.1 | 90.7 | 81.3 |
| All five | 95.1 | 92.9 | 94.0 | 82.3 |
| Development set, seven etudes of S.139 | 92.2 | 97.4 | 94.7 | not measured |

Read these with care:

- `pp.py` and `bench.py` are not the same measure. `pp.py` has no onsets: it uses x position in the bar to count
  repeated notes. Re-score with `bench.py` once the reader writes MusicXML, before claiming a gain.
- `pp.py` counts tied continuations as extra notes, because the references merge ties and the reader does not read
  ties yet. This lowers precision.
- The test pieces were scored twice while the reader was being built, and their worst bars were listed once. Before that,
  some of their pages were inspected to diagnose the existing readers. Rules were
  chosen on S.139 and on pages without references, not on these pieces, but they are not a fully blind test. More unseen scores are needed.
- Some references differ from the printed edition. Examples seen in S.139: page 13 last bar (printed D5, reference C5)
  and page 30 bar 20. The reference stores the page 73 cadenza as grace notes.

### What caused the pitch errors, and what fixed them

1. **8va lines missed.** The detector gives long dashed lines 0.06 to 0.49 confidence, or nothing. They are now read
   from the ink as a regular chain of marks with an "8" and a hook. On S.139, F1 went from 87.7 to 91.2.
2. **Symbols dropped at random.** The same clef scores 1.00 at one image scale and nothing at the next. Four scales are
   now run and fused by vote. On S.139, recall went from 96.9 to 97.5. A pass takes about 0.1 s on an RTX 4070.
3. **Staff size guessed from the wrong boxes** laid out several pages wrongly. It now comes from the ink.
4. **Ledger lines** on old plates are not spaced like the staff. Each one is now located.
5. **Keys** are decided over the whole document, using what each line prints at its start.
6. **Double flats** detected as one or two single flats are merged.
7. **Ossia staves** (about 70% size) are set aside and not played. Systems are grouped by dynamic programming.
8. **Grey systems** on a page belong to another piece (page 1 of `op25no5.pdf` has Op. 25 No. 4 in grey) and are dropped.

## Files

In `Tools/PdfScores/Reader/` (untracked, not ignored):

- `layout.py`: ink mask, staff size, staves, systems, bar lines, ossias.
- `dashes.py`: octave lines from the ink.
- `pitch.py`: heads to staff and step, clefs, keys, accidentals, octaves. Entry points: `read_page(gray, dets)`, then `name_all(pages)` over the document.
- `fuse.py`: joins detections from several scales.
- `bench.py`: the evaluator. Its docstring defines every metric. Voice accuracy and page import rate are not in it yet.

In `Saved/Omr/` (git-ignored, so copy anything essential out of it):

- `env/`: Python 3.12 with torch cu126, torchvision, verovio, opencv, onnx, onnxruntime, numba and pymupdf.
- `work/`: development scripts and data. Run them from this folder.
  - `pp.py dev` or `pp.py <pieces>`: pitch scores. `pw.py N <pieces>`: worst bars from the last `pp.py` run.
  - `eo.py out.png piece:page:system`: error overlay. Green is in the reference, red is not, blue is a grace note.
  - `lay.py`, `sysv.py`: check layout. `octc.py`: contact sheet of octave-line candidates that were not accepted. `zm.py`: close-up with staff lines.
  - `b1.py app cop`: scores the current app and stock Copisteria. `cmp0.py` needs a temporary folder from an older session and may not run.
  - `omr/render.py`, then `omr/multi.py`: render PDFs and run the detector at four scales.
  - `omr/pages/`: page images and `NNN.fused.json` detections for all 12 PDFs. `omr/copisteria/`: code and weights. `refs/`: references.

Elsewhere:

- `C:\Real\Piano\sheets`: the PDFs. S.139 nos. 1, 3, 4, 5, 9, 10 and 11 are the development set (page ranges are in `pp.py`).
  `op35book1`, `op35book2`, `op39no6`, `op25no6`, `liebesleid` and `s137` have no references and were used to check layout and octave lines by eye.
- `Source/Vision/Parsing/SheetMusicParser.cpp`: the import. `ParsePages` reads the per-page MusicXML cached in `Saved/PdfScores/<hash>_pages`, and `FindRhythm` runs the present rhythm network.
- `Source/Vision/Parsing/PdfPreview.cpp`: draws PDF pages with Windows, useful for a native rasterizer.
- `Tools/PdfScores/verify.py`, `score.py`: existing import checks. `Saved/PdfChecks/RhythmTraining/`: how the present network was trained.
- Engine: `C:\Users\thera\Epic Games\UE_5.9`. It bundles ONNX Runtime under `Engine/Plugins/NNE/NNERuntimeORT`.

Quick check that the setup works (PowerShell, about a minute):

```powershell
cd "C:\Repositories\Vision\Saved\Omr\work"; ..\env\Scripts\python.exe pp.py dev
```

It should end with `all P 92.2 R 97.4 F1 94.7`.

## What is left

1. **Finish pitch.**
   - Un sospiro has the lowest recall (80.1). The cause is not confirmed for the present code. An earlier run lost one bar of about 120 notes on page 7.
   - Op. 13 recall (93.2) has not been diagnosed.
   - `s137.pdf` pages 107 and 108 still show three-staff systems. On page 107 the third staff looked false; 108 was not checked.
   - A few 8va lines whose "8" touches a slur or beam are still missed.
2. **Rhythm and voices.** This is the largest remaining gap: about 68% strict pitch and onset for both readers measured.
   - Suggested design, not tested: group heads into chords by stem and x; take values from head type, beams, flags and dots;
     then decode onsets across all staves of a bar together, with meter and tuplet habits carried through the document.
   - Un sospiro prints groups of seven notes per quarter across two staves with no number. Decoding must allow unmarked tuplets.
   - Ties, rests, grace notes and small-note cadenzas also need handling.
3. **Output** per-page MusicXML into the existing cache so the rest of the app is unchanged. Then score with `bench.py`.
4. **Audit and ablations.** Add voice accuracy and page import rate, baselines for plain Audiveris and rule repair, and calibration. Check references by eye.
5. **Train only where the evidence calls for it.** Split by composition.
   - The present rhythm network was trained on ASAP, which is CC BY-NC-SA. That is a problem for shipping it.
   - PDMX is a candidate source; its size and licence were not checked.
   - Homr is AGPL and was never run here.
6. **Port to C++.** Suggested, not tested: export the detector to ONNX, run it in the app, port the Python reader, and check parity.
   Then build, run MIDI and MusicXML regressions, import all 116 pages of `s137.pdf`, and look at the notation and playback in the app.
7. **Store and document.** Weights, licence files, scripts and instructions in the repository, and an updated README.


## 2027-01-01 Round 3 handoff

Round 3 builds on draft PR #10 head ae6e195; see CENSUS.md for exact legacy/corrected baselines, candidate coverage, accepted/rejected experiments and calibration evidence. Both selected default changes act after existing pages32 geometry; they do not invalidate its schema. Normal published reading advances to round-trip-5. The optional explain/overlay, K-best audit and calibration tools are evaluator/debug paths; they do not silently substitute reference labels or confidence-based guesses into output. The historical holdout is not a blind corpus. Next priorities are independently annotated symbol/position/owner labels, a genuinely composition-disjoint unseen evaluation set, raw per-scale boxes/logits, and evidence-backed presence/pitch hypotheses compatible with the full timing search, not a wider unbounded beam or harmonizing missing notes.


## 2027-01-02 Round 4

Round 4: see [ROUND4.md](ROUND4.md). Preserve both benchmarks, the historical protected split, and the difference between reference agreement, visible source evidence, and actual scheduled playback. The next genuine blind set requires explicit owner-authorized existing material and independent annotation; do not train or gather copyrighted scores to make the metric rise.
