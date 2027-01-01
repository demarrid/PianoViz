# Where things come from, and what stays out

[What Vision is made of](../THIRD_PARTY_NOTICES.md) lists what ships. This page is the audit behind it, done on 1 January 2027. It was written without a lawyer.

## Not in any version that players get

| What | Why |
| --- | --- |
| `Interpretation.model`, the tempo and touch learned from recordings of pianists | The maintainer's decision: nothing learned from performers ships. Part of its training data (ASAP) is also for non-commercial use only |
| Thirteen piano sounds fitted to single recordings | The same decision. They also carried the performers' names |
| `rhythm-model.bin`, which rated beats in PDFs | Trained on the same kind of data. Rules take its place |
| Recordings, excerpts and features cut from them | They belong to others |
| Four pictures in `Tools/Cinematic/plates` | Made by an image generator, with the marks of real piano makers in them |
| `jumps.npz`, `segno.npz`, `turns.npz` | Three small networks of the accurate PDF reader. Two learned from drawings of commercial typefaces and from OLiMPiC (CC BY-SA), and the origin of the third is not written down. Without them the reader misses more signs such as D.C. and Segno |
| `pulse.npz`, `selector.json`, `calibration.json` | From earlier experiments, fitted on a reference score of unknown origin. Nothing that ships uses them |
| PyMuPDF | Its AGPL would reach further than wanted. PDFium reads pages, and Vision writes PDFs itself |
| Goudy Old Style, Tw Cen MT, Segoe and Times New Roman | They come with Windows and Office and may not be passed on |

These files are not in the newest state of this repository. The earlier commits of the original repository still hold some of them, which is why the public one starts from a clean first commit.

## Checked and kept

* **Samples.** Every note of `Felt.bank` comes from two CC0 libraries at fixed commits. `Instrument/MakeBank.py` fetches them again and builds the same bank.
* **Copisteria's models.** The publisher gives the code and the weights under Apache 2.0, with a NOTICE that ships too.
* **The rooms.** The geometry, materials and light are made in code by `Tools/Cinematic/bake_scenes.py`, without photographs in the picture. Each was laid out from a reference photograph, and its camera was worked out from that photograph, so the framing is close to it. That part is not settled: see the first point below. A shape that copies one real, protected design would be a problem, so the instruments carry no maker's name or mark.
* **Numbers in the performer's code.** Limits and starting values in `Interpretation.cpp` were set while comparing with recordings. They are general facts about playing, such as how far a phrase slows down, and hold nothing of a single performance. They act fully only with the private model.

## Still open

1. **The four rooms, to settle before a release.** The reference photographs came from a general web search, so their owners and licences are unknown. No photograph is in Vision, but each render keeps its photograph's viewpoint and layout, which can make it too close to the original. A different camera angle, layout and lighting for each room would move them away from the photographs. This has not been decided.
2. Unreal's terms and the AGPL do not mix in one program. The sound program is therefore a separate one that the game starts and talks to over a pipe. This is a common reading of both licences, and not a ruling.
3. If Vision ever earns money, have a lawyer look at the two points above and at the JUCE licence first.
