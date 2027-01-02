"""Run the actual Vision MusicXML parser + default performer on an original fixture.

Usage: python round4_app_check.py --engine C:/path/to/UE/Engine [--pdf supplied.pdf ...]
No download, no score correction, no public fixture data other than our own test.
"""
import argparse
import json
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from verify import PROJECT, check_events, run


def note_ons(text):
    return [(float(t), int(s) & 15, int(p)) for t, s, p, v in (line.split() for line in text.splitlines())
            if int(s) >> 4 == 9 and int(v) > 0]


def audit(engine, source, out, label, pdf=False):
    flags = ['-StrokeAudit', f'-BeforeExpression={out/(label+"-before.ev")}']
    if pdf:
        flags.append('-ClockScore')
    notes, events, recognized = run(engine, source, out, label, flags)
    before = (out/(label+'-before.ev')).read_bytes()
    check_events(before)
    a, b = note_ons(before), note_ons(events)
    return dict(score=source.name, recognized=recognized, written_regular_notes=len(notes.splitlines()),
                before=len(a), after=len(b), before_pitch_counts=Counter((c,p) for _,c,p in a),
                after_pitch_counts=Counter((c,p) for _,c,p in b), before_order=[p for _,_,p in a],
                after_order=[p for _,_,p in b])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--engine', type=Path, default=Path.home()/'Epic Games/UE_5.9/Engine')
    parser.add_argument('--pdf', nargs='*', type=Path, default=[])
    args = parser.parse_args()
    out = PROJECT/'Saved/Omr/round4-app-check'
    out.mkdir(parents=True, exist_ok=True)
    a = audit(args.engine, Path(__file__).with_name('fixtures')/'round4-fast-graces.musicxml', out, 'fixture')
    assert a['before'] == a['after'] == 24, a
    assert a['before_pitch_counts'] == a['after_pitch_counts'], a
    # The original fixture begins F/G grace strokes before the primary C.
    # Channel order may interleave the other hand; check the three pitches themselves.
    assert [p for p in a['after_order'] if p in (65, 67, 60)][:3] == [65, 67, 60], a
    print('original MusicXML fixture: 24 attacks, both grace notes and release checks passed')
    for k, p in enumerate(args.pdf):
        row = audit(args.engine, p.resolve(strict=True), out, f'pdf-{k}', True)
        # Styles can unfold ornaments differently, so report differences for a human
        # rather than forcing the default expressive plan to copy Performer verbatim.
        print(p.name, 'before', row['before'], 'after', row['after'], 'recognized', row['recognized'])


if __name__ == '__main__':
    main()
