"""Pair exact bars by reference index, keeping the alignment and tolerances in bench.compare.

Run from Reader with the development interpreter:
    second_audit.py before old=1 second=0
    second_audit.py after
    second_audit.py candidate base=guarded only=dev
Append test=1 to both commands for a frozen evaluation. No references are passed to read().
"""
import json
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import clockread as R
import bench
from experiments import dev, reference

FOLDER = R.ROOT/'Saved/Omr/clock/second'
CURRENT = R.GEOMETRY


def trial(arg):
    name, settings = arg
    R.GEOMETRY = CURRENT.with_name('pages19') if settings.pop('old', False) else CURRENT
    song = name.startswith('ol:')
    bars, lengths, info = R.read(R.sources(name), settings, piano=song)
    result, rows = Counter(), {}
    offset = 0
    truth = R.song_truth(name[3:]) if song else [reference(name)]
    for q, (r, rl) in enumerate(truth):
        count = sum(len(y.bars)-1 for y in info['pages'][q].systems) if song else len(lengths)
        section = slice(offset, offset+count)
        c, _, per = bench.compare((R.clean(r) if song else r, rl), (bars[section], lengths[section]))
        result.update(c)
        for i in range(len(r)):
            rows[f'{name}/{q}/{i}'] = {'exact': False}
        for i, a, j, d, u, v, _, t in per:
            k = offset+j
            rows[f'{name}/{q}/{i}'] = dict(
                exact=a == d == 1 and u == v == t, at=k, cost=round(info['cost'][k], 2),
                edits=info['edits'].get(k, []), meter=lengths[k], sign=info['signs'][k], lengths=rl[i],
                attacks=[(round(float(x.on), 3), x.pitch) for x in bars[k]],
                expected=[(round(float(x.on), 3), x.pitch) for x in r[i]])
        offset += count
    assert sum(v['exact'] for v in rows.values()) == result['exact']
    return result, rows


def audit(label, which, names, cfg, base='before'):
    start = time.monotonic()
    counts, rows = Counter(), {}
    with ProcessPoolExecutor(12) as pool:
        for c, data in pool.map(trial, [(n, cfg.copy()) for n in names]):
            counts.update(c)
            rows.update(data)
    print(label, bench.line(which, counts), counts['exact'], counts['bars'], round(time.monotonic()-start, 1), flush=True)
    (FOLDER/f'{label}-{which}.json').write_text(json.dumps(rows, default=float))
    if label == base:
        return
    base = json.loads((FOLDER/f'{base}-{which}.json').read_text())
    assert rows.keys() == base.keys()
    types = Counter()
    for k, r in rows.items():
        edits = ','.join(e[0] for e in r.get('edits', [])) or 'indirect'
        delta = int(r['exact'])-int(base[k]['exact'])
        if delta or edits != 'indirect':
            types[edits, delta] += 1
    print('exact now lost:', *[k for k, r in rows.items() if base[k]['exact'] and not r['exact']][:40])
    print('recovered', sum(v for (_, d), v in types.items() if d > 0),
          'lost', sum(v for (_, d), v in types.items() if d < 0), types, flush=True)


if __name__ == '__main__':
    FOLDER.mkdir(exist_ok=True)
    cfg = dict(x.split('=') for x in sys.argv[2:])
    base, only = cfg.pop('base', 'before'), cfg.pop('only', '')
    cfg = {k: float(v) for k, v in cfg.items()}
    if cfg.pop('test', False):
        audit(sys.argv[1], 'test', ['ol:'+n for n in R.olimpic_songs('test')], cfg, base)
    else:
        if only != 'studies':
            audit(sys.argv[1], 'dev', ['ol:'+n for n in R.olimpic_songs()], cfg, base)
        if only != 'dev':
            audit(sys.argv[1], 'studies', list(dev), cfg, base)
