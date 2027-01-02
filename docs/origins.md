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

These files are not in the newest state of this repository. The public branches were rewritten to remove the fitted sounds and the two learned models. Older clones and pull request references may retain copies.

## Checked and kept

* **Samples.** Every note of `Felt.bank` comes from two CC0 libraries at fixed commits. `Instrument/MakeBank.py` fetches them again and builds the same bank.
* **Copisteria's models.** The publisher gives the code and the weights under Apache 2.0, with a NOTICE that ships too.
* **The rooms.** The geometry, materials and light are made in code by `Tools/Cinematic/bake_scenes.py`, without photographs in the picture. Each was laid out from a reference photograph, and its camera was worked out from that photograph, so the framing is close to it. That has not been cleared with anyone: see the first point below. A shape that copies one real, protected design would be a problem, so the instruments carry no maker's name or mark.
* **Numbers in the performer's code.** Limits and starting values in `Interpretation.cpp` were set while comparing with recordings. They are general facts about playing, such as how far a phrase slows down, and hold nothing of a single performance. They act fully only with the private model.

* **Lacquer typography.** Hanken Grotesk regular and semibold are instantiated from [Google Fonts at f799419](https://github.com/google/fonts/tree/f7994199ffbeca6b96a96d252c381ff08938dc1b/ofl/hankengrotesk) under SIL OFL 1.1; `make_fonts.py` checks equal digit widths and copies the license. The new kit reuses Source Serif 4 and the existing MIT Fluent icon font. All new visual components are code-drawn; UI feedback sounds are original procedural noise, with no samples.

## Still open

1. **The four rooms.** The December 29 reference chat linked [Stage Grand](https://www.worldpianonews.com/wp-content/uploads/2026/06/steinway-carnegie-hall-limited-edition-stage-out-iso_post-1024x577.webp), [Home Grand (Google thumbnail only)](https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcQh2cty6Etm8kwWGKnx13SVyGhQ4fuy-U26qy6oFQS6aYNTo6tL-QQ6nitt&s=10), [Home Upright](https://images.squarespace-cdn.com/content/v1/55313f1de4b0aca1f659fb84/1560389192254-90WMSUIJCDH7HO914AYA/Midcentury+traditional+living+room+with+upright+piano%2C+violin%2C+and+art), and [Grand Library](https://www.dreamstime.com/grand-piano-luxurious-library-warm-lighting-sits-open-sheet-music-dimly-lit-surrounded-bookshelves-filled-old-books-image367577599). These links establish the references used. Ownership and permission remain unverified. No photograph is in Vision, but each render keeps its photograph's viewpoint and layout, so an owner could object that it is too close. The maintainer knows this and chose on 1 January 2027 to keep the rooms as they are. Nobody has cleared them.
2. Unreal's terms and the AGPL do not mix in one program. The sound program is therefore a separate one that the game starts and talks to over a pipe. This is a common reading of both licences, and not a ruling.
3. If Vision ever earns money, have a lawyer look at the two points above and at the JUCE licence first.
