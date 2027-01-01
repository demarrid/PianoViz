# Experimental visual PDF reader

The application still uses Audiveris by default. This research reader needs a local Python preparation step and the C++ visual-cache switch in the working tree. Its symbols and bar timings are experimental. Keep the original PDFs and prefer verified MusicXML when reliable performance is important.

## Local use

From the Vision project directory, with the editor closed and the existing Python 3.12 environment, run the following in PowerShell. The first command restores the pinned reader and verifies both weight hashes offline. For a clean environment see requirements.txt for the tested versions, including the CUDA 12.6 PyTorch wheels. The two recognition commands are alternatives. Both write to the same experimental cache for that PDF.

```powershell
$py = '.\Saved\Omr\env\Scripts\python.exe'
$r = '.\Tools\PdfScores\Reader'
& $py "$r\setup_reader.py"
& $py "$r\test_reader.py"
& $py "$r\select_score.py" 'C:\Real\Piano\sheets\op25no6.pdf'
# To use only the visual decoder instead
# & $py "$r\read_score.py" 'C:\Real\Piano\sheets\op25no6.pdf'
```

Use `-VisualScore` on a local game or PianoPerform commandlet run. The game uses the precomputed pages on PDF open. A missing cache or corrupt page fails explicitly. This switch has no effect on ordinary MIDI and MusicXML input. Keep separate `_visual` and `_pages` directories. The experimental directory contains numbered MusicXML, diagnostic JSON, and a count marker written last. The JSON records visual alternative values, staff cost differences, clef, octave shift, voice probabilities, confidence and timing. Alternatives are evidence, not calibrated probabilities of MIDI pitch. Rebuild the cache after changing the reader. This is a local prototype with no concurrent writer protection. A blank or title-only page currently blocks publication.

For a background verification run with the built Unreal binary use the following.

```powershell
& $py -c "import sys;sys.path.insert(0,'Tools/PdfScores/Reader');from regress import *;run(engine,Path('C:/Real/Piano/sheets/op25no6.pdf'),out,'local-check',['-VisualScore'])"
```

## Reproduction

The benchmark requires local score images, reference files and prior reader outputs. These are not distributed. The evaluation uses the existing work tree under Saved/Omr/work, reference names and S.139 page ranges in experiments.py, and the PDFs under C:/Real/Piano/sheets. Use only trusted matching page caches. Cached detector output is not authenticated against the PDF. No optional geometry pickle is needed.

```powershell
& $py "$r\regress.py" raw rules app
& $py "$r\experiments.py" dev generate
& $py "$r\experiments.py" test generate
& $py "$r\regress.py" visual
& $py "$r\experiments.py" test raw rules app visual equal values no_ties dp cop
& $py "$r\hybrid.py" --train
& $py "$r\meter_probe.py"
& $py "$r\batch.py" dev
& $py "$r\batch.py" build
& $py "$r\batch.py" verify
& $py "$r\diagnose.py"
& $py "$r\calibrate.py"
& $py "$r\final_audit.py"
```

The raw and rules flags only affect PDF recognition. Raw means the cached Audiveris export passed through the usual parser without timing repair. Existing caches may include rescans and ossia processing. The parser still merges ties, assigns hands and prepares playback. This is not a pristine default Audiveris CLI run. The XML-only comparisons use the same evaluator. The batch uses fused page images for all five and S.137, and precomputed stock Copisteria XML for the five. S.137 uses the visual decoder alone. Run the fresh four-page example above before batch verification. The historical run of regress.py visual also used an already prepared S.137 cache.

## Provenance

Includes [Copisteria by KobiMusic](https://github.com/kobimusic/copisteria), source snapshot 9d7583ff83e365b189eca52ba8d162a53f3ed848. The ZIP contains the upstream src subtree, taxonomy and notices unchanged. The [Copista-28m weights](https://huggingface.co/kobimusic/copista-28m) are revision 44464d11234a22ba23634ec8eb1e31e3b012021a, stored unchanged in binary parts with SHA-256 checks in setup_reader.py. The Apache 2.0 LICENSE and NOTICE here apply to those upstream materials. Preserve them with copies. The visual geometry, fusion, inference, selector, evaluation and application bridge are separate Vision work.

The local PyMuPDF package declares AGPL-3.0 or an Artifex commercial licence. It is not packaged here. Review distribution terms or replace rasterization before distribution. The existing rhythm model is used only by the baseline in these experiments. The handoff reports noncommercial ASAP training material. Local reference redistribution and downstream rights in newly fitted weights have not been cleared. Keep the selector and calibration experimental and local. No reference scores, MIDI, audio, or scans are vendored.


## Local integration state

The project already has the C++ bridge in SheetMusicParser.cpp and PianoPerformCommandlet.cpp. Both files contain other ongoing work. The bridge is recorded separately in visual-import.patch against that local base to keep the reader checkpoint independent of unrelated edits. Do not reapply it to this working tree. A clean checkout of the older project base also needs the contemporary parser and performance code. The patch alone cannot supply those other changes. Use expand_test.py for the two meter tests in addition to test_reader.py.

[Evaluation report](REPORT.md)

[Pulse timing model, optional pickup inference, measured results and reproduction](PULSE.md)

[Joint structure experiment, paired PDF and MIDI checks, and playback diagnostics](JOINT.md)

[Music theory: the analysis shown with the sheet, and the prior it gives the Clock reader](THEORY.md)
