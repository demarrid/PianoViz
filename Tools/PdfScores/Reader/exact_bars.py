"""Which reference bars a reader gets exactly right, and which a change won or lost.

  python exact_bars.py new.json                                    the 112 scores of THEORY.md and CLOCK.md
  python exact_bars.py old.json --reader FOLDER                    the same with the Reader folder of another checkout,
                                                                   after its own build_clock.py
  python exact_bars.py plain.json --no-copies                      without the heads and signs of twins.py
  python exact_bars.py part.json --scores s141no6                   one or more selected reference scores
  python exact_bars.py new.json --diagnostics failures.json       aggregate metrics and alignment-level failure counts
  python exact_bars.py new.json --geometry FOLDER                 use an isolated geometry cache
  python exact_bars.py --compare old.json new.json                 exit status 1 for a loss or different coverage

The pages and references are not in the repository. They are looked for under Saved here, then in the older project
folder. --data names another one. Reuse a geometry folder only for experiments that do not change page geometry.
The metric is one-to-one bars with all pitch/onset attacks within bench.TIGHT; note duration, spelling, ties, grace
notes and engraving are not fully measured by it."""
import argparse
import json
import sys
from collections import Counter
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


def prepare(reader, data, copies, geometry=None):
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
    geometry = Path(geometry) if geometry else omr/'clock'/R.GEOMETRY.name
    R.GEOMETRY = geometry if copies else geometry.with_name(geometry.name+'-plain')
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


def failure_rows(per, count, prefix=''):
    """Every non-exact bar alignment, with no score transcription in the report.

    This is a metric-level triage list: pitch or onset mismatches are not
    proof of a particular optical root cause. Review against the printed page.
    """
    rows, seen = [], set()
    for i,a,j,b,notes,read,pitch,tight in per:
        seen.update(range(i,i+a))
        if a == b == 1 and notes == read == tight:
            continue
        rows.append(dict(reference=prefix+str(i), reference_span=a, reading=prefix+str(j),
                         reading_span=b, reference_attacks=notes, read_attacks=read,
                         pitch_missing=notes-pitch, pitch_extra=read-pitch,
                         onset_unmatched=pitch-tight,
                         alignment='one-to-one' if a == b == 1 else 'split/merged'))
    rows.extend(dict(reference=prefix+str(i), reference_span=1, alignment='unmapped')
                for i in range(count) if i not in seen)
    return rows


def score(name):
    """Reference coverage, exact ids and metric-level failures from the same read."""
    pngs = R.sources(name)
    if not pngs or not all(R.cached(p).exists() for p in pngs):
        return name, None, [], None
    bars, L, info = R.read(pngs, piano=name.startswith('ol:'))
    count, found, n = 0, [], 0
    metrics, why, failures = Counter(), Counter(), []
    if not name.startswith('ol:'):
        C, issues, per = B.compare(X.reference(name), (bars, L), name == 'op25no5')
        count, found = C['bars'], [str(i) for i in exact(per)]
        metrics.update(C); why.update(issues)
        failures.extend(failure_rows(per,count))
    else:
        truth = R.song_truth(name[3:])
        if len(info['pages']) != len(truth):
            raise ValueError(f"{name}: read {len(info['pages'])} lines, expected {len(truth)}")
        for line, (page, (r, rl)) in enumerate(zip(info['pages'], truth)):
            m = sum(len(sy.bars)-1 for sy in page.systems)
            C, issues, per = B.compare((R.clean(r), rl), (bars[n:n+m], L[n:n+m]))
            count += C['bars']
            found += [f'{line}.{i}' for i in exact(per)]
            failures.extend(failure_rows(per,C['bars'],f'{line}.'))
            metrics.update(C); why.update(issues)
            n += m
        if n != len(bars) or n != len(L):
            raise ValueError(f'{name}: inconsistent page/bar counts')
    diagnostic = dict(metrics={k:int(v) for k,v in metrics.items()},
                      issues={k:int(v) for k,v in why.items()}, non_exact=failures)
    return name, count, found, diagnostic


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
    missing = old.keys() ^ new.keys()
    changed_counts = [name for name in old.keys() & new.keys() if old[name]['bars'] != new[name]['bars']]
    for name in sorted(missing):
        print(name, 'is in one run only')
    for name in sorted(changed_counts):
        print(name, 'reference bar count changed:', old[name]['bars'], '->', new[name]['bars'])
    won, lost = (sum(len(d[k]) for d in diff.values()) for k in (0, 1))
    total = [sum(len(v['exact']) for v in run.values()) for run in (old, new)]
    print(f'{total[0]} -> {total[1]} exact bars, {won} won, {lost} lost')
    if missing or changed_counts:
        print('Incomparable coverage: do not treat this as an exactness improvement.')
    return lost or bool(missing or changed_counts)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('out', nargs='?', type=Path)
    ap.add_argument('--compare', nargs=2, type=Path, metavar=('OLD', 'NEW'))
    ap.add_argument('--reader', type=Path, default=HERE)
    ap.add_argument('--data')
    ap.add_argument('--no-copies', action='store_true')
    ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--geometry', type=Path, help='Separate page geometry cache for an experiment')
    ap.add_argument('--scores', nargs='+', help='Run only the named reference scores')
    ap.add_argument('--diagnostics', type=Path, help='Write aggregate metrics and per-alignment failures separately')
    args = ap.parse_args()
    if args.compare:
        return 1 if report(*(json.loads(p.read_text()) for p in args.compare)) else 0
    if not args.out:
        ap.error('name a file for the result')
    setup = args.reader.resolve(), data_root(args.data), not args.no_copies, args.geometry.resolve() if args.geometry else None
    prepare(*setup)
    selected = names()
    if args.scores:
        unknown = set(args.scores) - set(selected)
        if unknown:
            ap.error('unknown scores: '+', '.join(sorted(unknown)))
        selected = [n for n in selected if n in args.scores]
    done, missing, diagnostics = {}, [], {}
    with ProcessPoolExecutor(args.workers, initializer=prepare, initargs=setup) as pool:
        for name, count, found, diagnostic in pool.map(score, selected):
            if count is None:
                missing.append(name)
                continue
            done[name] = dict(bars=count, exact=found)
            diagnostics[name] = diagnostic
            print(name, len(found), 'of', count, flush=True)
    args.out.write_text(json.dumps(done, indent=1))
    if args.diagnostics:
        totals = Counter()
        for d in diagnostics.values():
            totals.update(d['metrics'])
        args.diagnostics.write_text(json.dumps(dict(metrics=dict(totals), scores=diagnostics, missing=missing), indent=1))
    print(sum(len(v['exact']) for v in done.values()), 'of', sum(v['bars'] for v in done.values()), 'bars exact in', len(done), 'scores')
    if missing:
        print('No stored pages for', *missing)
    return int(bool(missing))


if __name__ == '__main__':
    sys.exit(main())
