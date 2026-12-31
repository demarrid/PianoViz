"""Run the built editor commandlet, without launching the editor UI."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from verify import PROJECT, run

engine = Path.home() / 'Epic Games/UE_5.9/Engine'
out = PROJECT / 'Saved/Omr/regression'
out.mkdir(exist_ok=True)
pieces = 'op25no5 op13no8 s141no6 s144no3 s541no3'.split()
flags = dict(raw=['-PdfRaw'], rules=['-PdfRulesOnly'], app=['-AudiverisScore'], visual=['-VisualScore'])
if __name__ == '__main__':
    for mode in sys.argv[1:]:
        for piece in (pieces + (['s137'] if mode == 'visual' else [])):
            source = Path('C:/Real/Piano/sheets') / (piece + '.pdf')
            label = mode + '-' + piece
            try:
                notes, events, _ = run(engine, source, out, label, flags[mode])
                print(label, len(notes.splitlines()), len(events.splitlines()), flush=True)
            except Exception as e:
                print(label, e, flush=True)
                raise

