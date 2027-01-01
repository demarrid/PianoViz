# PDF sheet music

[Player guide](guide.md)

Vision reads printed sheet music from a PDF and plays it. Mistakes are normal, more so with scans and dense pages. This works on Windows.

To open PDFs, get a reader first: **Settings, Updates & extras**. The **Basic PDF reader** works on any PC. The **Accurate PDF reader** is a download of several gigabytes and needs an NVIDIA graphics card.

Press **F2**, choose a PDF of printed sheet music, then choose **Open only** or **Save & open** in the import form. Press **Play** when the note count appears. MIDI and uncompressed MusicXML work too. Import sets the Play button to the imported piece. Finishing a new recording switches it back to that recording.

When you open a PDF, Vision asks which reader to use. A progress bar then shows the current step. Everything runs on this computer.

- The **Accurate reader** (Clock) is the default and the more accurate reader. The first time, it reads the whole PDF with Python and the graphics card, even if you open only one section, so a long book takes a while. The reading is kept in `Saved/PdfScores/<hash>_clock` and later opens quickly. See [how it works and what it still gets wrong](../Tools/PdfScores/Reader/CLOCK.md).
  To discard a saved reading, choose **Clear Clock reading...** in the reader picker, or in **Settings > Sheet music** for the currently open PDF, then confirm. The next accurate opening starts afresh from the original PDF; all sections of that PDF share the reset. The original file, library, basic-reader result and open score stay intact. Vision keeps the prior generated results under its Clock reading archive for comparison, and replaces the active result only after a successful fresh read. A fresh reading may take as long as the first one.
  The sheet shows the printed page set again: its bars and lines, repeats and endings, slurs, dynamics, ornaments, tremolos and headings. Playback takes the repeats, endings, D.C., D.S. and Coda, and the playhead goes back with the music, with Expressive too. Covers and pages of text are skipped and named. A page of music that cannot be read stops the import with its number.
- The **Basic reader** (Audiveris) is offered when Clock is not installed or cannot read the file. The rest of this section is about Audiveris.

On the command line, `-AudiverisScore` always uses Audiveris. `-ClockScore`, `-JointScore`, `-PulseScore` and `-VisualScore` use only a reading that was made earlier.

Audiveris recognition uses [Audiveris 5.11.0](https://github.com/Audiveris/audiveris/releases/tag/5.11.0). No separate Java setup is needed.

Allow several minutes for a new score. Vision reads pages independently and shows the page count during import. It stores MusicXML for each page in `Saved/PdfScores/<hash>_pages`. An interrupted import can resume from the pages already saved. A PDF with multiple movements plays in page order.

Vision retries failed pages with different recognition settings. It can also check small, dense print at higher resolution when the first pass appears to have missed beams. It compares the readings before replacing a usable result. Oversized pages are read at the highest resolution that Audiveris accepts.

Audiveris finds the notes, and Vision then works out when each is played. It repairs rhythms that do not fill their bar with rules about notation. Whole bars of triplets printed without a 3 are the most common remaining rhythm mistake.

If a page is incomplete, import the same PDF again to retry it. A separate warning lists pages where the reader found no staves, which can include title pages. Check those page numbers against the score. Diagnostics are in the PDF cache folder. To correct a page by hand, save a copy of its MusicXML outside the cache, edit it in a notation editor and open that copy directly. Opening an individual MusicXML file plays only that file.

Dense passages, octave signs and scanned markings can still be misread. Playback follows recognized tempo changes, grace notes, pedals, phrasing and dynamics. The default tempo is 120 BPM when no marking is recognized. MIDI files and recordings keep their original event data for As written. See [Felt playback and sound](../Instrument/README.md) for listening controls, sound sources, builds and offline tests.

### Virtual sheets

Mark off one piece or passage of a score and open it like a score of its own. Audiveris reads only the pages of that section. Clock reads the whole file once, and then every section opens quickly.

1. Click **Import score** and pick the PDF. Every score opens in the import form, including short PDFs, MIDI and MusicXML. Use **Library → Add score file** for anything else.
2. Click the first page of the piece, then the last. *Feux follets* is pages 29 to 39 of a 116-page S.139, for example.
3. If a piece shares its first or last page with another, drag the line on the large page. The cut falls between systems.
4. Type a title (or use the filename by leaving it blank). **Save & open** saves the title and chosen range to the library before opening it. **Save to library** keeps the form open and shows confirmation. **Open only** opens the shown range without changing the library. **Whole score** resets the range without resetting the title. Choose **New entry from this file** to add another piece without changing the saved one.

For MIDI and MusicXML files, enter the first and last bar, or move playback to the place and click **Use playback position**. The tempo, dynamics, key and pedal in force at the cut carry over.

Open **Library** (F3) to browse saved scores directly. Search by title, filename, format or folder, filter by PDF/MIDI/MusicXML or missing source files, and sort alphabetically or newest first. Select a score to open it, edit its section, move it to a virtual folder, or remove only the saved library reference.

Create folders from the left column (use a slash for nested folders); when a folder is selected, new folders are created inside it. Rename the selected folder from the same field, or remove it when it and its subfolders are empty. Folder selection includes subfolders; choose **All sheets** to search across the whole library. Older saved sheets appear under **Unfiled**.

To save a whole file in the library, open **Add score file** and leave the section range empty, or choose **Whole score**, then select **Save to library** or **Save & open**. A saved reference remains in the library even if reading is cancelled or fails. Each saved item refers to the original file, so keep that file where it is. Folders organize library references only and do not move source files. The list is in `Saved/VirtualSheets.json`. Whole imports and sheets share the pages already read.
