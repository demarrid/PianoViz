"""Which reference bars a reader gets exactly right, and which a change won or lost.

  python exact_bars.py new.json                                    the 112 scores of THEORY.md and CLOCK.md
  python exact_bars.py old.json --reader FOLDER                    the same with the Reader folder of another checkout,
                                                                   after its own build_clock.py
  python exact_bars.py plain.json --no-copies                      without the heads and signs of twins.py
  python exact_bars.py --compare old.json new.json                 exit status 1 if a bar was lost

The pages and references are not in the repository. They are looked for under Saved here, then in the older project
folder. --data names another one."""
import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
OLDER = Path('C:/Repositories/PianoViz 5.9')


def data_root(given=None):
    places = [Path(given)] if given else [HERE.parents[2], OLDER]
    found = next((p for p in places if (p/'Saved/Omr/clock/evidence/olimpic').exists()), None)
    if not found:
        sys.exit('No stored pages of the songs under '+' or '.join(str(p/'Saved/Omr/clock/evidence/olimpic') for p in places))
    return found


def prepare(reader, data, copies):
    """Import that reader in this process and point it at the stored pages. Its own page geometry is kept apart."""
    global R, X, B
    sys.path.insert(0, str(reader))
    (reader.parents[2]/'Saved/Omr').mkdir(parents=True, exist_ok=True)      # regress.py keeps a folder there
    import read_score, regress
    data = Path(data)
    omr = data/'Saved/Omr'
    read_score.ROOT, read_score.WORK, regress.out = data, omr/'work', omr/'regression'
    import bench as B, clockread as R, evidence, experiments as X
    evidence.ROOT = R.ROOT = data
    evidence.CACHE = R.CACHE = omr/'clock/evidence'
    evidence.OLIMPIC = R.OLIMPIC = omr/'olimpic/x/olimpic-1.0-scanned'
    R.GEOMETRY = omr/'clock'/(R.GEOMETRY.name+('' if copies else '-plain'))
    for name in ('WORDS', 'ENDS'):
        if hasattr(R, name):
            setattr(R, name, omr/'clock'/getattr(R, name).name)
    if not copies:
        R.twins.missed_heads = lambda *a: []
        R.twins.missed_signs = lambda *a: []


def names():
    return [*X.pieces, *X.dev, *('ol:'+s for s in R.olimpic_songs())]


def exact(per):
    """The reference bars read one to one with every attack in its place."""
    return [i for i, a, j, b, notes, read, _, tight in per if a == b == 1 and notes == read == tight]


def score(name):
    """(name, reference bars, exact ones). Songs are compared one printed line at a time."""
    pngs = R.sources(name)
    if not pngs or not all(R.cached(p).exists() for p in pngs):
        return name, None, []
    bars, L, info = R.read(pngs, piano=name.startswith('ol:'))
    if not name.startswith('ol:'):
        C, _, per = B.compare(X.reference(name), (bars, L), name == 'op25no5')
        return name, C['bars'], [str(i) for i in exact(per)]
    count, found, n = 0, [], 0
    for line, (page, (r, rl)) in enumerate(zip(info['pages'], R.song_truth(name[3:]))):
        m = sum(len(sy.bars)-1 for sy in page.systems)
        C, _, per = B.compare((R.clean(r), rl), (bars[n:n+m], L[n:n+m]))
        count += C['bars']
        found += [f'{line}.{i}' for i in exact(per)]
        n += m
    return name, count, found


def changes(old, new):
    """{score: (won, lost)} over the scores both runs hold."""
    out = {}
    for name in old:
        if name in new:
            a, b = set(old[name]['exact']), set(new[name]['exact'])
            if a != b:
                out[name] = sorted(b-a), sorted(a-b)
    return out


def report(old, new):
    diff = changes(old, new)
    for name, (won, lost) in sorted(diff.items()):
        print(name, 'won', won, 'lost', lost)
    for name in sorted(old.keys() ^ new.keys()):
        print(name, 'is in one run only')
    won, lost = (sum(len(d[k]) for d in diff.values()) for k in (0, 1))
    total = [sum(len(v['exact']) for v in run.values()) for run in (old, new)]
    print(f'{total[0]} -> {total[1]} exact bars, {won} won, {lost} lost')
    return lost


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('out', nargs='?', type=Path)
    ap.add_argument('--compare', nargs=2, type=Path, metavar=('OLD', 'NEW'))
    ap.add_argument('--reader', type=Path, default=HERE)
    ap.add_argument('--data')
    ap.add_argument('--no-copies', action='store_true')
    ap.add_argument('--workers', type=int, default=4)
    args = ap.parse_args()
    if args.compare:
        return 1 if report(*(json.loads(p.read_text()) for p in args.compare)) else 0
    if not args.out:
        ap.error('name a file for the result')
    setup = args.reader.resolve(), data_root(args.data), not args.no_copies
    prepare(*setup)
    done, missing = {}, []
    with ProcessPoolExecutor(args.workers, initializer=prepare, initargs=setup) as pool:
        for name, count, found in pool.map(score, names()):
            if count is None:
                missing.append(name)
                continue
            done[name] = dict(bars=count, exact=found)
            print(name, len(found), 'of', count, flush=True)
    args.out.write_text(json.dumps(done, indent=1))
    print(sum(len(v['exact']) for v in done.values()), 'of', sum(v['bars'] for v in done.values()), 'bars exact in', len(done), 'scores')
    if missing:
        print('No stored pages for', *missing)
    return 0


if __name__ == '__main__':
    sys.exit(main())
