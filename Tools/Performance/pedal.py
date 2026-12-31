"""When the pedal is down in a recording, and what is only the hall.

  python pedal.py -teach         learn it from synthetic performances with a known pedal, in rooms from dead to cathedral
  python pedal.py -check         what a hall added to a real recording changes in the answer (nothing should)
  python pedal.py                measure every recording that hear.py has followed

After the keys come up three things can go on sounding: strings without dampers, the last of a damped note, and the room.
The room answers every note alike, whatever the pianist does. It gives back a fixed share of each note and then falls at its own
rate. Strings held by the pedal start from the full note and fall as slowly as that pitch falls on a piano. So each released note
is compared with what the same recording does at its driest, and with how fast an open string of that pitch would fall."""
import json, os, pickle, subprocess, sys
from pathlib import Path
import numpy as np
from scipy import ndimage, signal
import listen, score as sc, match, hear

VERSION = 1
MODEL = sc.HOME/'pedal.pickle'
RATE, FRAME, LOW = listen.RATE, hear.FRAME, listen.LOW
GROUPS = ((.0, .2), (.2, .5), (.5, 1.1), (1.1, 2.4))       # seconds since the key came up


def picture(x, detune):
    """Decibels of each semitone, 100 times a second. The window is as short as the pitch allows, so that a release has an edge."""
    out = None
    for size, lo, hi in ((4096, 0, 24), (2048, 24, 42), (1024, 42, 88)):
        e = listen.spectrum(x, size, detune)
        if out is None:
            out = np.zeros((len(e), 88), 'f')
        out[:len(e), lo:hi] = e[:len(out), lo:hi]
    return 20*np.log10(out+1e-7)


def string(pitch):
    """How fast an open string falls in its first second or two, in decibels a second."""
    return 5.5*2**((np.asarray(pitch, 'f8')-48)/17.)


def falls(D):
    """How fast sound dies away wherever it does, by register: decibels a second at several quantiles."""
    out = []
    S = ndimage.uniform_filter1d(D, 5, axis=0)
    floor = np.percentile(S, 2, axis=0)
    for lo, hi in ((15, 33), (33, 51), (51, 75)):
        s = S[:, lo:hi]
        rate = (s[:-20]-s[20:])/.2
        steady = (np.diff(s, axis=0).max(0) < 99) & (s[20:] > floor[lo:hi]+8)
        # Falling all the way through, without a new note in between.
        up = ndimage.maximum_filter1d(np.diff(s, axis=0, prepend=s[:1]), 20, axis=0, origin=-10)[:-20]
        ok = steady & (up < .3) & (rate > 2)
        r = rate[ok]
        out += list(np.quantile(r, [.25, .5, .75, .9, .97])) if len(r) > 200 else [np.nan]*5
    return np.array(out, 'f')


def signs(D, on, off, pitch, event, times):
    """One row per attack about the notes whose keys are up by then: what is left of them, set against string and room."""
    n = len(times)
    T = len(D)
    f = lambda s: int(np.clip(round(s/FRAME), 0, T-1))
    P = listen.partials() > .3
    peak = np.full((len(on), 88), -140, 'f')
    for i in range(len(on)):
        a = f(on[i])
        peak[i] = D[a+2:a+11].max(0) if a+3 < T else -140
    floor = np.percentile(D, 1, axis=0)+3
    order = np.argsort(on)
    ends = np.append(times[1:], times[-1]+1.)
    rows, own = np.full((n, 4*len(GROUPS)+7), np.nan, 'f'), []
    first = np.searchsorted(on[order], times-6.)
    last = np.searchsorted(on[order], times+.03)
    for e in range(n):
        gap = ends[e]-times[e]
        a, b = times[e]+max(.05, .3*gap), max(times[e]+.09, ends[e]-.03)
        b = min(b, a+1.2)
        near = order[first[e]:last[e]]
        if not len(near):
            continue
        held = near[off[near] > a-.02]
        free = np.ones(88, bool)
        for i in held:                                     # what a held key could be sounding by itself
            free &= ~P[int(pitch[i])-LOW]
        # New notes spill into their neighbours for as long as the window lasts.
        for i in near[on[near] > times[e]-.05]:
            k = int(pitch[i])-LOW
            free[max(0, k-1):k+2] = False
        now = D[f(a):f(b)+1]
        quiet = now.mean(0)
        got = [[] for _ in GROUPS]
        for i in near[(off[near] <= a-.02) & (off[near] > a-2.4)]:
            k = int(pitch[i])-LOW
            mine = P[k] & free & (peak[i] > floor+14)
            # Struck again since: the sound is not this note's any more.
            if not mine.any() or ((pitch[near] == pitch[i]) & (on[near] > on[i]+.02)).any():
                continue
            mid = .5*(a+b)
            left = float((quiet[mine]-peak[i][mine]).mean())
            since, age = mid-off[i], mid-on[i]
            open_ = -float(string(pitch[i]))*age           # what an open string would have left
            w = float(mine.sum())**.5
            g = next((j for j, (lo, hi) in enumerate(GROUPS) if lo <= since < hi), None)
            if g is not None:
                got[g].append((left, left-open_, pitch[i], w, since))
                own.append((e, g, pitch[i], left, left-open_, since, w))
        for g, r in enumerate(got):
            if r:
                r = np.array(r)
                w = r[:, 3]/r[:, 3].sum()
                rows[e, 4*g:4*g+4] = r[:, 0]@w, r[:, 1]@w, r[:, 2]@w, len(r)
        # What sounded just before this attack, on pitches nobody plays now: a change of pedal cuts it, a hall does not.
        t = f(times[e])
        old = free & (D[max(0, t-6):max(1, t-2)].mean(0) > floor+16)
        if old.any() and t+20 < T:
            was = D[max(0, t-6):t-1][:, old].mean() if t > 6 else np.nan
            for j, d in enumerate((8, 14, 20)):
                rows[e, 4*len(GROUPS)+j] = D[t+d-1:t+d+2][:, old].mean()-was
        rows[e, 4*len(GROUPS)+3:4*len(GROUPS)+7] = gap, len(near), len(held), old.sum()
    return rows, np.array(own, 'f') if own else np.zeros((0, 7), 'f')


def inputs(D, on, off, pitch, event, times):
    """Everything the judge sees: the signs around each attack, and the same recording's habits as the measure of its room."""
    rows, own = signs(D, on, off, pitch, event, times)
    habits = []
    for g in range(len(GROUPS)):
        for c in (3, 4):
            v = own[own[:, 1] == g, c]
            habits += list(np.quantile(v, [.05, .2, .5, .8, .95])) if len(v) > 20 else [np.nan]*5
    # Where this moment stands within the recording.
    place = np.full((len(rows), 2*len(GROUPS)), np.nan, 'f')
    for g in range(len(GROUPS)):
        for c in (0, 1):
            v = rows[:, 4*g+c]; ok = np.isfinite(v)
            if ok.sum() > 20:
                place[ok, 2*g+c] = v[ok]-np.quantile(v[ok], .1)
    habits = np.concatenate([habits, falls(D)])
    x = np.concatenate([rows, place], 1)
    near = [x]
    for d in (-4, -2, -1, 1, 2, 4):
        near.append(np.roll(x, -d, axis=0)[:, [0, 1, 4, 5, 8, 9, 16, 17, 18, 23, 25]])
    return np.concatenate([*near, np.tile(habits, (len(x), 1))], 1).astype('f')


# --- Known answers ----------------------------------------------------------------------------------------------------

def hall(x, rng, wet=None, long=None):
    """The same playing in another room. Wet is the energy of the room against the direct sound in decibels, long its decay in seconds."""
    wet = rng.uniform(-22, 7) if wet is None else wet
    long = float(np.exp(rng.uniform(np.log(.25), np.log(3.6)))) if long is None else long
    t = np.arange(int(min(5., 1.3*long)*RATE))/RATE
    out = np.zeros(len(x)+len(t))
    dark = rng.uniform(.35, .9)
    edges = [40, 250, 700, 2000, 5000]
    for j, (lo, hi) in enumerate(zip(edges, edges[1:]+[7900])):
        band = signal.sosfilt(signal.butter(2, [lo, hi], 'band', fs=RATE, output='sos'), rng.normal(size=len(t)))
        fall = long*(1.1, 1, .95, .75, .5)[j]**(2*(1-dark)+.4)
        out[:len(t)] += band*10**(-3*t/fall)
    ir = out[:len(t)]
    ir[:int(rng.uniform(.002, .03)*RATE)] *= .1
    for _ in range(6):                                     # the first few walls
        ir[int(rng.uniform(.004, .06)*RATE)] += rng.normal()*np.abs(ir).max()*1.5
    ir *= 10**(wet/20)/np.sqrt((ir**2).sum())
    ir[0] += 1
    return signal.fftconvolve(x, ir)[:len(x)], wet, long


def feet(rng, ev, when, b0, b1):
    """A pianist's foot: stretches without it, touches on the beat, changes with every beat, half bar or bar."""
    t, q = [], b0
    ways = rng.choice(['none', 'mixed', 'much'], p=[.25, .5, .25])
    while q < b1:
        way = 'none' if ways == 'none' else rng.choice(['none', 'touch', 'legato', 'late'], p=[.4, .25, .2, .15] if ways == 'mixed' else [.05, .1, .65, .2])
        end = min(b1, q+rng.uniform(4, 20))
        step = float(rng.choice([.5, 1, 1.5, 2, 4], p=[.1, .3, .15, .3, .15]))
        while q < end-1e-6:
            a, b = when(q), when(q+step)
            deep = int(rng.choice([127, 110, 75], p=[.6, .3, .1]))
            if way == 'touch':
                t += [(a+.01, deep), (a+(b-a)*rng.uniform(.25, .7), 0)]
            elif way == 'legato':
                t += [(a+rng.uniform(.03, .12), deep), (b+rng.uniform(-.02, .03), 0)]
            elif way == 'late':
                t += [(a+(b-a)*rng.uniform(.2, .5), deep), (b-.01, 0)]
            q += step
    return t


def example(job):
    """A synthetic excerpt in two rooms: what is heard, and the share of each moment with the pedal down."""
    i, (name, a, b, bpm) = job
    S = Path(os.environ.get('TEMP', '.'))/'pianoviz-hear'; S.mkdir(exist_ok=True)
    score, info = sc.load(sc.digest(sc.SHEETS/f'{name}.pdf')), None
    rng = np.random.default_rng(5000+i)
    truth, midi, fine, clock = hear.invent(score, (a, b), 5000+i, bpm)
    when = lambda q: float(np.interp(q, fine, clock))
    b0, b1 = score.bars[a]['start'], score.bars[b]['start']+score.bars[b]['length']
    foot = feet(rng, None, when, b0, b1)
    touch = rng.uniform(.45, 1.)                           # some pianists let go early
    keys = [m for m in midi if m[1] != 0xb1]
    downs, notes = {}, []
    for m in keys:
        if m[1] == 0x91:
            downs[m[2]] = m
        elif m[2] in downs:
            d = downs.pop(m[2]); notes.append((d[0], max(d[0]+.05, d[0]+(m[0]-d[0])*touch), d[2], d[3]))
    events = [(0., 0xb1, 91, 0), (0., 0xb1, 78, 0), (0., 0xb1, 72, int(rng.integers(40, 90))), (0., 0xb1, 71, int(rng.integers(44, 84)))]
    events += [(t0, 0x91, p, v) for t0, _, p, v in notes]+[(t1, 0x81, p, 0) for _, t1, p, _ in notes]+[(t, 0xb1, 64, v) for t, v in foot]
    wav, txt = S/f'foot-{i}.wav', S/f'foot-{i}.txt'
    txt.write_text('\n'.join(f'{t:.6f} {s} {x} {y}' for t, s, x, y in sorted(events)))
    if not wav.exists():
        subprocess.run([str(sc.ROOT/'Instrument/Bin/PianoHost.exe'), '--render', str(txt), str(wav)], check=True, capture_output=True)
    dry = listen.samples(wav)
    wav.unlink()
    # What the score lets us know about the keys: where a written note ends, not when the finger left it.
    beat = truth['beat']; times, at = np.unique(np.round(beat, 3), return_index=True)
    ts = np.array([when(q) for q in times])
    length = {r[4]: r[1]-r[0] for e in hear.events_of(score, (a, b)) for r in e[1]}
    on = np.array([when(q) for q in beat]); off = np.array([when(q+length[int(i)]) for q, i in zip(beat, truth['index'])])
    foot = sorted(foot) or [(0., 0)]
    ft, fv = np.array([f[0] for f in foot]), np.array([f[1] for f in foot], 'f')/127
    grid = np.arange(0, ts[-1]+2, .005)
    k = np.searchsorted(ft, grid, side='right')-1
    down = np.where(k >= 0, fv[np.maximum(k, 0)], 0) > .3
    ends = np.append(ts[1:], ts[-1]+1)
    y = np.array([down[int((s+.3*(e-s))/.005):max(int((s+.3*(e-s))/.005)+1, int((e-.02)/.005))].mean() for s, e in zip(ts, ends)], 'f')
    out = []
    for r in range(2):
        x, wet, long = hall(dry, rng)
        F = np.fft.rfft(x); hz = np.fft.rfftfreq(len(x), 1/RATE); pts = np.geomspace(40, 8000, 8)
        x = np.fft.irfft(F*10**(np.interp(np.log(hz+1), np.log(pts), rng.normal(0, 5, 8))/20), len(x))
        env = np.sqrt(np.maximum(0, ndimage.uniform_filter1d(x**2, 3200)))+1e-4
        x = x*(env/env.max())**(-rng.uniform(0, .4))
        x = (x/np.abs(x).max()*.6+rng.normal(0, 10**(-rng.uniform(50, 70)/20), len(x))).astype('f')
        shake = ndimage.gaussian_filter1d(rng.normal(0, .02, len(ts)), 1.)
        tt = ts+shake
        move = lambda s: s+np.interp(s, ts, shake)
        out.append((name, wet, long, inputs(picture(x, 0.), move(on), move(off), truth['pitch'], None, np.maximum.accumulate(tt)), y, np.diff(ts, append=ts[-1]+1)))
    return out


def teach(each=26):
    from concurrent.futures import ProcessPoolExecutor
    from sklearn.ensemble import HistGradientBoostingRegressor
    learn = ['s139', 'op13no8', 'op35book1', 's137', 'op39no6', 'v331', 'k265', 'op10no1']
    test = ['op23no5', 'op25no5', 'op10no4', 'op35book2', 's541no3']
    known = {n for n, _ in match.known()}
    jobs = hear.passages([n for n in learn if n in known], each, 11), hear.passages([n for n in test if n in known], 10, 12)
    cache = sc.HOME/'pedal-lessons.pickle'
    if cache.exists() and '-again' not in sys.argv:
        got = pickle.loads(cache.read_bytes())
    else:
        with ProcessPoolExecutor(8) as pool:
            got = [list(sum(part, [])) for part in (list(pool.map(example, list(enumerate(jobs[0])))), list(pool.map(example, [(1000+i, j) for i, j in enumerate(jobs[1])])))]
        cache.write_bytes(pickle.dumps(got))
    stack = lambda rows, k: np.concatenate([r[k] for r in rows])
    w = lambda rows: np.clip(stack(rows, 5), .05, 1.)
    trees = HistGradientBoostingRegressor(max_iter=500, learning_rate=.05, max_leaf_nodes=24, min_samples_leaf=80, l2_regularization=5., max_features=.4, random_state=0).fit(stack(got[0], 3), stack(got[0], 4), sample_weight=w(got[0]))
    old, rows = [], []
    for name, wet, long, x, y, gap in got[1]:
        p = np.clip(trees.predict(x), 0, 1)
        g = np.clip(gap, .05, 1.)
        damp = x[:, 0]                                     # what was measured before: how much is left when the note is over
        ok = np.isfinite(damp)
        r = np.corrcoef(p, y)[0, 1] if y.std() > .05 else np.nan
        r0 = np.corrcoef(damp[ok], y[ok])[0, 1] if y[ok].std() > .05 and ok.sum() > 20 else np.nan
        rows.append((wet, long, np.average(y, weights=g), np.average(p, weights=g), r, r0, np.average((p > .5) == (y > .5), weights=g)))
    R = np.array(rows)
    print(f'{len(got[0])} lessons, {len(got[1])} tests on scores never seen. Share of time the foot is down: true and heard, by room')
    for lo, hi, what in ((-30, -12, 'dry'), (-12, -4, 'room'), (-4, 2, 'hall'), (2, 9, 'far away')):
        k = (R[:, 0] >= lo) & (R[:, 0] < hi)
        none = k & (R[:, 2] < .05)
        print(f'  {what:9} {k.sum():3d}  true {R[k, 2].mean():.2f} heard {R[k, 3].mean():.2f}, error per excerpt {abs(R[k, 2]-R[k, 3]).mean():.2f}, moments right {R[k, 6].mean():.2f}, r {np.nanmean(R[k, 4]):.2f} (level alone {np.nanmean(R[k, 5]):.2f}); '
              f'without pedal: heard {R[none, 3].mean() if none.any() else np.nan:.2f} ({none.sum()})')
    MODEL.write_bytes(pickle.dumps(dict(version=VERSION, trees=trees)))


def judge(x, notes, detune=0.):
    """Share of the time after each attack with the pedal down, one value per row of `notes`."""
    trees = pickle.loads(MODEL.read_bytes())['trees']      # written by this script only
    D = picture(x, detune)
    out = np.full(len(notes), np.nan, 'f')
    for v in np.unique(notes['visit']):
        m = np.flatnonzero(notes['visit'] == v)
        n = notes[m]
        times, at = np.unique(n['event_time'], return_inverse=True)
        out[m] = np.clip(trees.predict(inputs(D, n['event_time'].astype('f8'), n['event_time']+n['ring'].astype('f8'), n['pitch'], None, times)), 0, 1)[at]
    return out


def share(notes, p):
    """How much of the time the foot is down."""
    v, at = np.unique(notes[['visit', 'event_time']], return_index=True)
    gap = np.clip(np.diff(v['event_time'], append=v['event_time'][-1]+.5), .02, 1.5)
    return float(np.average(p[at], weights=gap))


def tried(job):
    """One recording as it is, and the same with a hall around it."""
    path, rooms = job
    key = listen.identity(path)
    with np.load(hear.OUT/f'{key}.npz') as f:
        notes, meta = f['notes'], json.loads(str(f['meta']))
    x = listen.samples(path)
    p = [judge(x, notes, meta['detune'])]
    for i, (wet, long) in enumerate(rooms):
        p.append(judge(hall(x, np.random.default_rng(i), wet, long)[0].astype('f'), notes, meta['detune']))
    return Path(path).stem, [share(notes, q) for q in p], [float(np.corrcoef(p[0], q)[0, 1]) for q in p[1:]]


def check():
    from concurrent.futures import ProcessPoolExecutor
    rooms = ((-6, 1.2), (0, 2.2), (4, 3.))
    print('share of time the pedal is down: as recorded, then with a room, a hall and a church added; how alike the moments stay')
    with ProcessPoolExecutor(8) as pool:
        for name, s, r in pool.map(tried, [(p, rooms) for p in sorted(match.AUDIO.glob('*.m4a'))]):
            print(f'  {name:20} '+' '.join(f'{v:.2f}' for v in s)+'   r '+' '.join(f'{v:.2f}' for v in r), flush=True)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf8', errors='replace')
    if '-teach' in sys.argv:
        teach()
    if '-check' in sys.argv:
        check()
