"""Search the decoder's prices against whole readings. Half of the songs only watch."""
import json, random, sys, time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import clock, clockread as R
from experiments import dev

KEEP = {}
WORKERS = 16
PAGE = R.page_of


def one(args):
    name, cost = args
    if name not in KEEP:
        KEEP[name] = {p: PAGE(p, R.cached(p)) for p in R.sources(name)}
    R.page_of = lambda p, c, mine=KEEP[name]: mine[p]
    return R.job((name, cost))[:2]


def score(rows, names):
    """Songs and piano studies count the same, however many bars there are of each."""
    out = []
    for songs in (True, False):
        c = Counter()
        for n in names:
            if n.startswith('ol:') == songs:
                c.update(rows[n])
        out.append(100*c['exact']/max(1, c['bars']))
    return sum(out)/2


def main(minutes, seed):
    rng = random.Random(seed)
    songs = list(R.olimpic_songs())
    learn = ['ol:'+s for s in songs[::2]]
    watch = ['ol:'+s for s in songs[1::2]]
    etudes = [n for n in dev if n not in ('s139_9', 's139_4')]               # their references are out of step with the print
    learn += etudes[::2]
    watch += etudes[1::2]
    best = {k: v for k, v in clock.COST.items() if k != 'prune'}
    best.update(sums=R.SUMS, doubt=R.DOUBT)
    base = dict(best)
    end = time.monotonic()+60*float(minutes)
    keep = None
    # songs always go to the same worker, which holds their pages
    pools = [ProcessPoolExecutor(1) for _ in range(WORKERS)]
    names = learn+watch
    def run(cost, which):
        out = list(zip(which, [pools[names.index(n) % WORKERS].submit(one, (n, cost)) for n in which]))
        return {n: f.result()[1] for n, f in out}
    top = score(run(best, learn), learn)
    print('start', round(top, 2), 'watch', round(score(run(best, watch), watch), 2), flush=True)
    while time.monotonic() < end:
        trial = dict(best)
        for k in rng.sample(sorted(best), rng.choice((1, 1, 2, 3))):
            trial[k] = round(best[k]*rng.choice((.5, .7, .85, 1.2, 1.4, 1.9)), 3)
        s = score(run(trial, learn), learn)
        if s > top+.02:
            w = score(run(trial, watch), watch)
            print(round(s, 2), 'watch', round(w, 2), {k: v for k, v in trial.items() if v != base[k]}, flush=True)
            best, top = trial, s
            (R.ROOT/f'Saved/Omr/clock/tuning/end-{seed}.json').write_text(json.dumps(dict(learn=s, watch=w, cost=best)))


if __name__ == '__main__':
    main(*sys.argv[1:])
