Add music theory interpretation to Vision. When I open a piece I want to see what the music is doing, written with the sheet music I play from: keys, Roman numerals, secondary dominants, seventh chords, extensions, inversions, cadences, hemiolas, tuplets and the rhythmic habit of each passage. The same understanding must make the PDF reader read fewer wrong notes, because a piece is internally consistent and a reading that contradicts it is almost always a misreading.

The test piece is Mozart's 12 Variations on "Ah, vous dirai-je, Maman", K. 265. Do not stop until all of K. 265, theme and twelve variations, reads musically and rhythmically sound.

Follow AGENTS.md. The repository is the source of truth: read the code before relying on anything below. Keep Unreal Editor closed during C++ work and run builds and renders in the background. Other sessions may be working here, so check for their changes before editing and do not overwrite them.

## What exists already

A first version was written on 1 January 2027 in a workspace that could not download scores. It is described in [Tools/PdfScores/Reader/THEORY.md](Tools/PdfScores/Reader/THEORY.md). Read that first. In short:

* `Tools/PdfScores/Reader/theory.py` analyses notes: local keys (Krumhansl–Kessler profiles with a Viterbi path), chords by dynamic programming over beats, numerals with secondary functions, the Neapolitan, mixture, cadential six-fours and augmented sixths, extensions, non-chord tones, cadences, sections, figurations and hemiolas. `theory.findings` lists where a reading contradicts the piece's own habits.
* `theory_repair.py` is that analysis as a prior in the Clock reader, the game's default PDF reader (see CLOCK.md). It removes unsure heads that double a one-line staff or add an onset to a figuration, and offers the habit's onsets and tuplet to the rhythm decoder. Every edit must pay for itself in the decoder's own cost and is written to `bars.json`.
* `soundness.py` reports, bar by bar and variation by variation, whether a reading is sound and where it disagrees with reference files.
* `Source/Vision/Notation/Harmony.cpp` is the same analysis in the game. The H key cycles Off, Numerals, With chords, With rhythm. It is also under Settings, Score, and in the commandlet as `-Sheet=... -Analysis`. `harmony_parity.py` checks it against Python.
* All unit tests pass on Linux. **Nothing has yet been built in Unreal or run on a real PDF, and K. 265 has not been read.** That is the work now.

## Get the scores and the reference MIDIs

Download these yourself into `C:\Real\Piano\k265` (a folder of its own, not under the repository). Keep a list of file, source URL, size and licence in `sources.json` there, with a SHA-256 for each file. Do not commit any of them.

IMSLP work page: https://imslp.org/wiki/Variations_on_'Ah,_vous_dirai-je_maman'_K.265_(Mozart,_Wolfgang_Amadeus)

Each `Special:ImagefromIndex/N` link opens the file's page. IMSLP asks to accept its disclaimer before a download. `curl -L -b "imslpdisclaimeraccepted=yes" https://imslp.org/wiki/Special:IMSLPDisclaimerAccept/N -o file` may work (not tested); otherwise download in a browser. Respect the copyright note beside each file.

Scores, as PDF, public domain unless noted:

| IMSLP file | Edition | Why |
|---|---|---|
| [#24784](https://imslp.org/wiki/Special:ImagefromIndex/24784) | Breitkopf & Härtel, Mozart Werke series XXI no. 6, 1878, 8 pages | Clean 19th-century engraving, the main test |
| [#40557](https://imslp.org/wiki/Special:ImagefromIndex/40557) | Peters, Köhler and Ruthardt, plate 6695, 7 pages | A second engraving of the same text |
| [#86720](https://imslp.org/wiki/Special:ImagefromIndex/86720) | Muzyka reprint of the Peters edition | The same plates after another scan |
| [#104399](https://imslp.org/wiki/Special:ImagefromIndex/104399) | Porro, Paris, plate 79, 10 pages | An early hand-engraved print, the hard case |
| [#697626](https://imslp.org/wiki/Special:ImagefromIndex/697626) | Siloti, Carl Fischer, 1924, 14 pages | An edited text, for disagreements between editions |
| [#228371](https://imslp.org/wiki/Special:ImagefromIndex/228371) | Jürgen Knuth, WIMA, typeset, 19 pages | Modern typesetting; its MIDI below was made from the same source |
| [#188992](https://imslp.org/wiki/Special:ImagefromIndex/188992) | Neue Mozart-Ausgabe IX/26, Bärenreiter, 1961 | Urtext. Public domain in the EU only: use it locally, do not redistribute |
| [#472376](https://imslp.org/wiki/Special:ImagefromIndex/472376) | Autograph, incomplete | Only for settling a disagreement by eye |

Also use my own `C:\Real\Piano\sheets\k265uber.pdf` and `k265.pdf` (the old hand-engraved edition), which the game already opens.

Reference MIDI and notation files. Find more; K. 265 is one of the most transcribed piano pieces there is. Prefer files made from a score over recorded performances, and note which edition each follows:

* IMSLP [#228379](https://imslp.org/wiki/Special:ImagefromIndex/228379): MIDI by Jürgen Knuth (WIMA), made from his typeset edition. Also his Capella source, [#228372](https://imslp.org/wiki/Special:ImagefromIndex/228372).
* Wikimedia Commons, "File:K265 (Ah vous dirai-je, Maman).mid", linked from the English Wikipedia article on K. 265: https://en.wikipedia.org/wiki/File:K265_(Ah_vous_dirai-je,_Maman).mid
* MidiShow: https://www.midishow.com/en/midi/75723.html (about six minutes, two piano tracks: check how much of the work it covers) and https://www.midishow.com/en/midi/34627.html
* Kunstderfuge (kunstderfuge.com), under Mozart, piano works (free downloads are limited per day)
* MuseScore community scores of K. 265, exported as MusicXML (needs an account). MusicXML is better than MIDI here because it keeps staves, voices and tuplets.
* If you find a public-domain MusicXML, kern or MEI transcription (OpenScore, KernScores, DCML), use it.

Use at least four independent references. Record for each one whether repeats are written out, because a MIDI file usually plays them.

## What the reading must get right

The reader must understand that a piece means something. Whatever historians and editors disagree about, the composer's intention is not random, and some readings are nonsense. Fix nonsense always. Leave genuine editorial disagreement as it is and mark it.

Nonsense includes:

* A bar whose staves do not add up to the meter, or a note that starts after the bar ends.
* A figuration that breaks for one beat for no reason. Variation 3 is continuous triplet eighths in the right hand: every bar of it is triplets, and the reading must assign triplets to all of them.
* A note that the texture cannot hold. In bar 5 of variation 3 the reader currently puts an extra note in the right hand, which plays one line. That note must go.
* A leap away and straight back that no voice would make, a wrong octave, a note on the wrong staff.
* A chromatic note that neither the harmony nor any non-chord pattern explains, in a passage that is otherwise diatonic.

Each variation has its own habit. Work it out from the score and write it into your notes before you fix anything. For example, and check each against the page: which hand carries the sixteenths in variations 1 and 2, the left-hand triplets of variation 4, the offbeat entries of variation 5, the minor key of variation 8, the imitation of variation 9, the hand crossing of variation 10, the ornamented Adagio of variation 11 and the change to 3/4 in variation 12.

Use the piece against itself, not the references against the page. A reference tells you that a reading is wrong; the structure of the piece tells the reader how to read it right. Never look up a piece by name, use a bar number or copy notes from a reference into a reading. What you learn from K. 265 must become a general rule that helps other scores too.

## How to work

1. Build the clock search (`python build_clock.py`) and run every test named in THEORY.md. Build the game module and check that H, the settings row and `-Analysis` work. Fix anything that does not compile under Unreal's settings (shadowed variables, unity-build name clashes).
2. Read each K. 265 PDF with the Clock reader, first with the prior switched off (`theory=0`), then on. Keep both readings.
3. Run `python soundness.py <reading folder> --ref <each reference> --json report.json --analysis analysis.json` for each edition. It prints, per section, how many bars are sound and how many agree with the references, then every problem bar with the reason.
4. For every bar that is not sound or does not agree, look at the page yourself. Decide whether the fault is in detection, staff assignment, pitch, rhythm, ties or the analysis. Fix the cause in the reader or in the analysis. If a rule is missing, add it to `theory.py` and `theory_repair.py` as a general rule and give it a unit test. Record the bar, the cause and the fix in a ledger beside this file.
5. After every change, run the reader's regression sets as CLOCK.md describes (the development songs, S.139, the historical works) and show that no bar that was right has become wrong. A fix for K. 265 that loses bars elsewhere is not a fix.
6. Repeat until every bar of K. 265 is sound in the Breitkopf and Peters readings and agrees with the reference consensus wherever the references agree. Then do the same for the Porro print and my two PDFs, and say how far they get.
7. Check the analysis on K. 265 itself: keys and numerals of the theme, the cadences at the ends of phrases, the minor variation, the triplets of variation 3 and the 3/4 of variation 12. Compare with a published analysis of the theme where you can find one. Adjust the analysis where it is musically wrong, with a test.
8. Only then change `clock-release.txt`, so that published readings are read again, and rematch studied recordings as CLOCK.md says.

## What to show me

* Per variation, against each reference: bars sound, bars agreeing, notes missing, notes extra, notes in dispute between editions. Before and after the prior.
* What the reader got wrong in K. 265 and why, grouped by cause, with a picture of the page beside the game's sheet for the worst cases (`round_trip.py`).
* The game's sheet with the analysis shown, for the theme and variations 3, 8 and 12 (the commandlet or `harmony_test` with `engrave_view.py`).
* What is still unresolved, and what is a guess.
* Regression results on the other scores.
