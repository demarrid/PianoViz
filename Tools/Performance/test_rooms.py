"""Does a room pass for pedal? Felt plays real performances dry, so the pedal is known. Then the same playing is put into three rooms,
once with an impulse response that Felt has never seen and once with the rooms of the instrument, and pedal.py listens again.

  python test_rooms.py [NAME...]"""
import json, sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from scipy import signal
import bench, match, pedal, replay
from recordings import of

ADDED = (('living room', -6, 1.2), ('hall', 0, 2.2), ('church', 4, 3.))
OWN = (('living room', '1 room=0.22 distance=2.6'), ('concert hall', '1 room=0.68 distance=14'), ('church', '1 room=1 distance=11'))
LONG = 75.


def truth(notes, rows, lead):
    """Share of the time after each attack with the foot down, from the events themselves."""
    foot = sorted((t-lead, v) for t, s, a, v in rows if s >> 4 == 11 and a == 64)
    times = np.array([f[0] for f in foot]+[1e9]); down = np.array([v >= 64 for _, v in foot]+[False])
    fine = np.arange(0, LONG+2, .01); at = np.searchsorted(times, fine, 'right')-1
    on = np.where(at >= 0, down[np.maximum(at, 0)], False).astype(float); sums = np.concatenate([[0], np.cumsum(on)])
    starts = np.unique(notes['event_time']); ends = np.append(starts[1:], starts[-1]+.5)
    i = np.clip((starts*100).astype(int), 0, len(on)-1); j = np.clip((ends*100).astype(int), i+1, len(on))
    return ((sums[j]-sums[i])/(j-i))[np.searchsorted(starts, notes['event_time'])]


def one(stem):
    notes, _ = replay.heard(next(match.AUDIO.glob(stem+'.m4a')))
    a = float(notes['event_time'].min()); n = notes[(notes['event_time'] >= a) & (notes['event_time'] < a+LONG)].copy()
    rows = replay.events(notes, a, a+LONG+.5, 0.)
    n['event_time'] -= a; n['time'] -= a
    ev = replay.write(rows, bench.HOME/f'replays/rooms-{stem}.txt')
    e = bench.Bench('rooms-'+stem); hear = lambda s: signal.resample_poly(e.render(ev, s).mean(0), 1, 3).astype('f4')
    dry = hear('1 level=-36'); real = truth(n, rows, 0.)
    heard = [('dry', dry)]+[('+ '+k, pedal.hall(dry, np.random.default_rng(3), w, t)[0].astype('f4')) for k, w, t in ADDED]+[('Felt, '+k, hear(s)) for k, s in OWN]
    e.close()
    out, first = [], None
    for k, x in heard:
        p = pedal.judge(x, n); first = p if first is None else first
        out.append((k, pedal.share(n, p), float(np.corrcoef(first, p)[0, 1]), float(np.mean((p > .5) == (real > .5)))))
    return stem, pedal.share(n, real), out


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf8', errors='replace')
    want = sys.argv[1:] or [of(p) for p in ('v331', 'op10no4', 's139no12', 'op25no5', 's139no4', 'op35book1')]
    (bench.HOME/'replays').mkdir(parents=True, exist_ok=True)
    off = {}
    with ProcessPoolExecutor(3) as pool:
        for stem, real, rows in pool.map(one, want):
            print(f'{stem}: the pedal is down {real:.2f} of the time')
            for k, s, r, right in rows:
                print(f'   {k:20} reads {s:.2f}   alike {r:.2f}   right {right:.0%} of the moments'); off.setdefault(k, []).append(s-rows[0][1])
            sys.stdout.flush()
    print('moved by the room, on average and at most:', '; '.join(f'{k} {np.mean(v):+.2f} ({max(v, key=abs):+.2f})' for k, v in off.items() if k != 'dry'))
