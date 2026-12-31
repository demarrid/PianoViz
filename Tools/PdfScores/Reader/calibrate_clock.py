"""Set the prices of the clock decoder on real scans with transcribed truth (OLiMPiC dev, whole songs held out).

The five historical works are never opened here."""
import json, sys, time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import clockread as R
import bench, clock

OUT = R.ROOT/'Saved/Omr/clock/tuning'
DATA = None


def fold(song):
    return int(song) % 5


def songs():
    return [s for s, v in R.olimpic_songs().items() if all(R.cached(R.OLIMPIC/(x+'.png')).exists() for x in v)]


def prepare(song):
    """Events and truth of every line whose bar count was read correctly."""
    data = [R.page_of(p, R.cached(p)) for p in R.sources('ol:'+song)]
    R.name_all([d[0] for d in data])
    rows = []
    for (p, tokens, _), (r, rl) in zip(data, R.song_truth(song)):
        if sum(len(sy.bars)-1 for sy in p.systems) != len(r):
            continue
        ev = clock.events(p, tokens)
        n = 0
        r = R.clean(r)
        for i, sy in enumerate(p.systems):
            for j in range(len(sy.bars)-1):
                e = ev.get((i, j), [])
                if e and r[n] and rl[n] > 0:
                    rows.append((e, sy.staves[0].space, rl[n], r[n]))
                n += 1
    return rows


def start(names):
    global DATA
    DATA = {s: prepare(s) for s in names}


def score(args):
    """Attacks placed right and bars placed right, over pitches that were read at all."""
    cost, names = args
    C = {**clock.COST, **cost}
    out = {}
    for s in names:
        c = Counter()
        for e, sp, L, truth in DATA[s]:
            clock.decode(e, round(L*clock.Q), sp, C, 60)
            notes = [bench.Note(x.on/clock.Q, x.duration/clock.Q, h.midi, None, None) for x in e if not x.skipped for h in x.heads]
            a, b = list(enumerate(truth)), list(enumerate(notes))
            anyw = bench.pair(a, b, 1e9)
            hit = bench.pair(a, b, bench.TIGHT)
            c['pitch'] += len(anyw); c['strict'] += len(hit)
            c['bars'] += 1; c['right'] += len(hit) == len(anyw)
        out[s] = c
    return out


class Pool:
    """Songs are loaded once and stay with their worker."""
    def __init__(self, names, workers=5):
        size = {s: sum(1 for _ in R.songs_of(s)) for s in names}
        self.parts = [[] for _ in range(workers)]
        for s in sorted(names, key=lambda s: -size[s]):
            min(self.parts, key=lambda p: sum(size[x] for x in p)).append(s)
        self.pools = [ProcessPoolExecutor(1, initializer=start, initargs=(p,)) for p in self.parts]

    def run(self, cost):
        jobs = [q.submit(score, (cost, p)) for q, p in zip(self.pools, self.parts)]
        out = {}
        for j in jobs:
            out.update(j.result())
        return out


def value(rows, keep):
    c = sum((v for s, v in rows.items() if keep(s)), Counter())
    return c['strict']/max(1, c['pitch'])+c['right']/max(1, c['bars']), c


def search(rounds=60, seed=4):
    rng = np.random.default_rng(seed)
    names = songs()
    pool = Pool(names)
    keys = [k for k in clock.COST if k not in ('prune',)]
    held = lambda s: fold(s) == 0
    train = lambda s: not held(s)
    best = {}
    t = time.monotonic()
    rows = pool.run(best)
    top, c = value(rows, train)
    print(len(names), 'songs', 'start', round(top, 4), dict(c), 'held', round(value(rows, held)[0], 4), round(time.monotonic()-t, 1), 's', flush=True)
    for n in range(rounds):
        trial = dict(best)
        for k in rng.choice(keys, 1 if n % 3 else 3, replace=False):
            trial[k] = float({**clock.COST, **best}[k]*np.exp(rng.normal(0, .45)))
        rows = pool.run(trial)
        v, c = value(rows, train)
        if v > top+1e-5:
            top, best = v, trial
            print(n, round(v, 4), 'held', round(value(rows, held)[0], 4), {k: round(x, 2) for k, x in best.items()}, round(time.monotonic()-t), flush=True)
            OUT.mkdir(parents=True, exist_ok=True)
            (OUT/f'costs-{seed}.json').write_text(json.dumps(best, indent=1))
    print('seconds', round(time.monotonic()-t))


if __name__ == '__main__':
    search(int(sys.argv[1]) if len(sys.argv) > 1 else 60, int(sys.argv[2]) if len(sys.argv) > 2 else 4)
