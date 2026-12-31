"""Clean engravings: Bach inventions against both verified MIDI grids, next to the earlier timing on the same files."""
import json
from collections import Counter
from pathlib import Path
import bench, clockread, clock_score
from joint_audit import variants, verify


def reading(pdf):
    pngs = clock_score.render(pdf)
    clock_score.collect(pngs)
    bars, L, info = clockread.read(pngs)
    out = variants/(pdf.stem+'_clock')
    clock_score.document(L, info, out)
    return out


if __name__ == '__main__':
    total = {}
    for row in json.loads((variants/'inventory.json').read_text()):
        k = str(row['id'])
        try:
            refs = verify(k)
        except (ValueError, UnboundLocalError) as e:
            print('left out', k, e)
            continue
        for size in 'al':
            pdf = next(variants.glob(f'{k}{size}.pdf'))
            for name, folder in (('pulse', variants/f'{k}{size}_pulse'), ('joint', Path(clock_score.ROOT/f'Saved/Omr/joint/{k}{size}')), ('clock', reading(pdf))):
                files = sorted(folder.glob('*.musicxml'))
                if not files:
                    continue
                c, why, per = bench.compare(bench.load(refs[0]), bench.load(files, True))
                total.setdefault((row.get('split'), name), Counter()).update(c)
                print(bench.line(f'{k}{size} {name}', c), c['exact'], c['bars'], dict(why) if name == 'clock' else '', flush=True)
    print(bench.HEAD)
    for key, c in sorted(total.items(), key=str):
        print(bench.line(' '.join(map(str, key)), c), c['exact'], c['bars'])
