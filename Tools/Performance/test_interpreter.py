"""Regression tests of the interpreter: every control moves what it names, and nothing else goes wrong.

  python test_interpreter.py"""
import sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from scipy import ndimage
import engine, score as sc

MODEL = Path(__file__).resolve().parents[2]/'Private/Content/Performance/Interpretation.model'      # learned from recordings, so never in the repository
key = lambda name: sc.digest(sc.SHEETS/f'{name}.pdf')


class Take:
    """One performance, pulled apart into what can be measured."""
    def __init__(self, k, folder, name, *options, F=None):
        ev, ck = Path(folder)/f'{name}.txt', Path(folder)/f'{name}.clock'
        self.said = engine.play(k, ev, f'-model={MODEL}', f'-clock={ck}', *options)
        e = np.loadtxt(ev, ndmin=2)
        self.raw = e
        self.clock = np.loadtxt(ck)
        self.F = F
        kind = e[:, 1].astype(int) & 0xf0
        on, off = kind == 0x90, kind == 0x80
        self.cc = {c: e[(kind == 0xB0) & (e[:, 2] == c)][:, [0, 3]] for c in np.unique(e[kind == 0xB0][:, 2]).astype(int)}
        # Strikes in order, each with the release that follows it.
        open_, rows = {}, []
        for t, s, p, v, n in e[on | off]:
            q = (int(s) & 15, int(p))
            if int(s) & 0xf0 == 0x90:
                open_[q] = len(rows); rows.append([t, t, p, v, n])
            elif q in open_:
                rows[open_.pop(q)][1] = t
        self.dangling = len(open_)
        self.notes = np.array(rows)
        self.time = np.interp(F['beat'], self.clock[:, 0], self.clock[:, 1])
        place = np.full(F['id'].max()+2, -1); place[F['id']] = np.arange(len(F['id']))
        ids = self.notes[:, 4].astype(int)
        row = np.where((ids >= 0) & (ids < len(place)), place[np.clip(ids, 0, len(place)-1)], -1)
        first = np.full(len(F['id']), -1)
        for i in range(len(row)-1, -1, -1):
            if row[i] >= 0:
                first[row[i]] = i
        self.first = first                                             # stroke of each written note
        self.graces = self.notes[row < 0]
        ok = first >= 0
        self.ok = ok
        g = lambda c: np.where(ok, self.notes[np.maximum(first, 0), c], np.nan)
        self.on, self.off, self.vel = g(0), g(1), g(3)
        self.lag = self.on-self.time[F['event']]
        self.length = self.off-self.on

    def slow(self):
        """Log of played over printed time at each attack."""
        d, n = np.diff(self.time), np.diff(self.F['seconds'])
        return np.log(d/np.maximum(n, 1e-6))

    def rubato(self, sigma=0):
        s = self.slow()
        return s if not sigma else ndimage.gaussian_filter1d(s, sigma)

    def level(self):
        m = np.bincount(self.F['event'], np.nan_to_num(self.vel), len(self.F['beat']))/np.maximum(1, np.bincount(self.F['event'], self.ok, len(self.F['beat'])))
        return m

    def down(self, c=64, at=64):
        """Share of the time a pedal is down, and each press."""
        x = self.cc.get(c)
        if x is None:
            return 0., np.zeros((0, 2))
        t = np.append(x[:, 0], max(x[-1, 0], self.time[-1])); held = x[:, 1] >= at
        return float((np.diff(t)*held).sum()/self.time[-1]), x


def measures(T, base):
    F = T.F
    role, ev = F['role'], F['event']
    n = np.bincount(ev, minlength=len(F['beat']))
    chord = n[ev] > 1
    marks = F['nx']
    phrase = np.r_[False, np.diff(F['phrase']) > 0]
    last = np.r_[phrase[1:], False]
    piece = np.r_[False, np.diff(F['piece']) > 0]
    slow, slowb = T.slow(), base.slow()
    lev = T.level()
    rel = lambda a: np.nanmean(T.vel[a])-np.nanmean(T.vel[~a])
    inner = (role == 0) & chord
    arch = F['ex'][:, 14]
    spread = np.full(len(n), np.nan)
    lo, hi = np.full(len(n), np.inf), np.full(len(n), -np.inf)
    np.minimum.at(lo, ev, np.nan_to_num(T.on, nan=np.inf)); np.maximum.at(hi, ev, np.nan_to_num(T.on, nan=-np.inf))
    spread = (hi-lo)[n > 2]
    share, press = T.down()
    beats = np.diff(T.time)
    gap = np.interp(F['beat'][piece], T.clock[:, 0], T.clock[:, 1])-T.time[np.flatnonzero(piece)-1]
    same = {}
    order = np.argsort(T.notes[:, 0], kind='stable')
    again = []
    for i in order:
        p = T.notes[i, 2]
        if p in same and T.notes[i, 0]-T.notes[same[p], 0] < .6:
            again.append(T.notes[i, 0]-T.notes[same[p], 1])
        same[p] = i
    ups = np.array([b[0]-a[0] for a, b in zip(press, press[1:]) if a[1] < 20 and b[1] > 20 and b[0]-a[0] < .4])
    mid = press[(press[:, 1] > 0)][:, 1] if len(press) else np.zeros(1)
    low = np.array([b[1] for a, b, c in zip(press, press[1:], press[2:]) if b[1] < a[1] and b[1] < c[1] and c[0]-b[0] < .3])
    lifts = np.array([b[0] for a, b in zip(press, press[1:]) if b[1] < a[1]])
    T.lifts = lifts
    late = np.mean(lifts-base.lifts) if T is not base and len(lifts) == len(base.lifts) else 0
    lead = [np.nanmean(T.on[(ev == e) & (role != 1)])-np.nanmean(T.on[(ev == e) & (role == 1)]) for e in np.flatnonzero(n > 1)[:900] if ((role == 1) & (ev == e)).any() and ((role != 1) & (ev == e)).any()]
    return dict(tempo_sd=np.std(ndimage.gaussian_filter1d(slow, 2)), fine=np.std(slow-ndimage.gaussian_filter1d(slow, 6))/np.std(ndimage.gaussian_filter1d(slow, 12)), slow_max=np.quantile(abs(slow), .97),
                breath=np.mean(slow[last[:-1]])-np.mean(slow[~last[:-1]]), ending=np.mean([slow[max(0, i-8):i-1].mean() for i in np.r_[np.flatnonzero(piece), len(slow)]]), lag_sd=np.nanstd(T.lag), press_on=np.mean(slow*(arch[:-1] > .75))-np.mean(slow*(arch[:-1] < .4)),
                rise=np.mean(slow[F['ex'][:-1, 12] < .45])-np.mean(slow[F['ex'][:-1, 12] > .6]), lead=1000*np.nanmean(lead), spread=1000*np.nanmedian(spread), rolled=float(np.mean(spread > .07)), gap=float(np.mean(gap)) if len(gap) else 0,
                level_sd=np.nanstd(T.vel), contrast=np.std(lev-ndimage.gaussian_filter1d(lev, 4)), shape=np.corrcoef(lev, arch)[0, 1]*np.std(lev), melody=rel(role == 1), bass=rel(role == 2), inner=np.nanmean(T.vel[inner])-np.nanmean(T.vel[role == 1]),
                others=np.nanmean(T.vel[role != 1])-np.nanmean(T.vel[role == 1]), mean_length=np.nanmean(np.log(T.length/base.length)), repeat_gap=1000*np.median(again) if again else 0, pedal=share, depth=np.mean(mid), changes=int(np.sum(press[:, 1] > 20)) if len(press) else 0,
                up=1000*np.quantile(ups, .2) if len(ups) else 0, lift=1000*late, half=np.mean((mid > 20) & (mid < 100)), blur=np.mean(low) if len(low) else 0, soft=T.down(67, 30)[0], grace=np.mean(T.graces[:, 3]) if len(T.graces) else 0, quick=1000*np.median(T.graces[:, 1]-T.graces[:, 0]) if len(T.graces) else 0,
                phrase_off=np.nanmean((T.off-np.interp(np.r_[F['beat'][1:], F['beat'][-1]+1][ev], T.clock[:, 0], T.clock[:, 1]))[last[ev]]), length=T.time[-1])


# control: (quantity, direction when it goes up, least change between its ends)
EXPECT = dict(strength=('tempo_sd', 1, .03), rubato=('tempo_sd', 1, .03), rubato_scale=('fine', -1, .1), breath=('breath', 1, .05), elasticity=('slow_max', 1, .01), cadence=('ending', 1, .1), precision=('lag_sd', -1, .001), micro=('lag_sd', 1, .001),
              hands=('lag_sd', 1, .001), melody_lead=('lead', 1, 60), chord_spread=('spread', 1, 20), rolling=('rolled', 1, .05), pause=('gap', 1, 1), range=('level_sd', 1, 5), contrast=('contrast', 1, 2), phrase_shape=('shape', 1, 1.5),
              accents=('contrast', 1, .3), melody=('melody', 1, 10), bass=('bass', 1, 8), softness=('others', -1, 8), inner=('inner', 1, 10), legato=('mean_length', 1, .15), staccato=('mean_length', -1, .002), note_length=('mean_length', 1, .3),
              overlap=('mean_length', 1, .02), release=('mean_length', 1, .1), phrase_gap=('phrase_off', -1, .02), repeat_gap=('repeat_gap', 1, 15), pedal_depth=('depth', 1, 60), pedal_length=('pedal', 1, .4), pedal_clear=('up', 1, 40), half_pedal=('half', 1, .1),
              harmony=('changes', 1, 100), blur=('blur', 1, 10), pedal_timing=('lift', 1, 60), fermata=('length', 1, 1), ornament_level=('grace', 1, 5), ornament_speed=('quick', -1, 20), soft_pedal=('soft', 1, .02))
INSTRUMENT = dict(brightness=74, hammer=73, resonance=71, sympathy=75, damper=72, noise=76, width=77, ambience=78, reverb=91, distance=79)


def main():
    bad = []
    def check(good, what):
        print(('ok    ' if good else 'FAIL  ')+what)
        if not good:
            bad.append(what)
    names = [l.split('"')[1] for l in (sc.ROOT/'Source/Vision/Performance/InterpretationStyles.cpp').read_text(encoding='utf8').splitlines() if l.startswith('\t{"') and 'G::' in l]
    ranges = {l.split('"')[1]: [float(v) for v in l.split('G::')[1].split(',')[1:4]] for l in (sc.ROOT/'Source/Vision/Performance/InterpretationStyles.cpp').read_text(encoding='utf8').splitlines() if l.startswith('\t{"') and 'G::' in l}
    presets = [l.split('"')[1] for l in (sc.ROOT/'Source/Vision/Performance/InterpretationStyles.cpp').read_text(encoding='utf8').splitlines() if l.startswith('\t\t{"')]
    k = key('op13no8')
    F = engine.features(k)
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(8) as pool:
        make = lambda name, *o: pool.submit(Take, k, tmp, name, *o, F=F)
        base = make('base').result()
        ends = {(n, i): make(f'{n}{i}', f'-set={n}:{ranges[n][i]}') for n in names for i in (0, 1)}
        ends = {q: f.result() for q, f in ends.items()}
        ref = measures(base, base)
        got = {q: measures(T, base) for q, T in ends.items()}

        print('--- every control')
        for n in names:
            a, b = ends[n, 0], ends[n, 1]
            if n in INSTRUMENT:
                last = [T.cc[INSTRUMENT[n]][-1, 1] if INSTRUMENT[n] in T.cc else None for T in (a, b)]
                check(INSTRUMENT[n] not in base.cc and b.cc.get(INSTRUMENT[n]) is not None and last[1] > (last[0] if last[0] is not None else 0), f'{n}: controller {INSTRUMENT[n]} {last}')
            elif n in EXPECT:
                q, d, least = EXPECT[n]
                lo, hi = got[n, 0][q], got[n, 1][q]
                check((hi-lo)*d >= least, f'{n}: {q} {lo:.4g} .. {ref[q]:.4g} .. {hi:.4g}')
            elif n not in ('reference', 'variation'):                 # these two need a recording or a second take, below
                same = len(a.raw) == len(b.raw) and np.allclose(a.raw, b.raw, atol=1e-4)
                move = max(np.nanmean(abs(a.lag-b.lag))*1000, abs(np.nan_to_num(a.vel)-np.nan_to_num(b.vel)).mean(), abs(np.interp(F['beat'], a.clock[:, 0], a.clock[:, 1])-b.time).mean()*10)
                check(not same, f'{n}: changes the performance ({move:.2f})')

        print('--- presets')
        P = {p: make(f'p_{p}', f'-preset={p}') for p in presets}
        P = {p: f.result() for p, f in P.items()}
        def vector(T):
            m = measures(T, base)
            tone = [T.cc[c][-1, 1]-64 if c in T.cc else 0 for c in INSTRUMENT.values()]
            return np.array([m['tempo_sd']*40, m['level_sd']/3, m['melody']/4, m['bass']/4, m['mean_length']*6, m['pedal']*6, m['spread']/12, m['lead']/10, m['length']/F['seconds'][-1]*20, *(np.array(tone)/20)])
        V = {p: vector(T) for p, T in P.items()}
        near = min((np.linalg.norm(V[a]-V[b]), a, b) for i, a in enumerate(presets) for b in presets[:i])
        check(len(presets) == 18 and near[0] > .8, f'{len(presets)} presets, the nearest pair {near[1]} and {near[2]} differ by {near[0]:.2f}')
        for p, T in P.items():
            m = measures(T, base)
            print(f"      {p:18} {T.time[-1]:7.1f} s  tempo sd {m['tempo_sd']:.3f}  level sd {m['level_sd']:4.1f}  mean {np.nanmean(T.vel):4.1f}  melody {m['melody']:+5.1f}  length {np.exp(m['mean_length']):.2f}  pedal {m['pedal']:.2f}  lead {m['lead']:4.0f}  spread {m['spread']:4.0f}  peak {np.nanmax(T.vel):.0f}")

        print('--- what must hold for all of them')
        everything = list(ends.items())+[(p, T) for p, T in P.items()]
        gone = sorted({(round(float(F['beat'][F['event'][i]]), 3), int(F['pitch'][i]), str(q)) for q, T in everything for i in np.flatnonzero(~T.ok)})
        check(not gone, f'no written note is lost {len(gone)} {gone[:4]}')
        check(all(T.dangling == 0 for _, T in everything), 'every key comes up again')
        check(all((np.diff(T.raw[:, 0]) >= 0).all() and T.raw[0, 0] >= 0 for _, T in everything), 'events are in order and start at zero or later')
        check(all((np.diff(T.clock[:, 1]) > 0).all() and (np.diff(T.clock[:, 0]) > 0).all() for _, T in everything), 'the clock only runs forward')
        worst = max(np.nanmax(abs(T.lag)[np.isfinite(T.lag)]) for _, T in everything)
        far = max(np.nanquantile(abs(T.lag), .999) for _, T in everything)
        check(far < .35, f'attacks stay with the page: 99.9% within {1000*far:.0f} ms, farthest {1000*worst:.0f} ms')
        check(all(0 <= T.raw[:, 3].min() and T.raw[:, 3].max() <= 127 for _, T in everything), 'all values fit in MIDI')
        starts = [F['seconds'][-1]]
        for q, T in everything:
            if 64 in T.cc:
                x = T.cc[64]
                for b in np.flatnonzero(np.r_[False, np.diff(F['piece']) > 0]):
                    before = x[x[:, 0] < T.time[b]-.02]
                    if len(before) and before[-1, 1] > 0:
                        starts.append(q)
        check(len(starts) == 1, f'the pedal is up between movements {starts[1:4]}')
        check(all(T.cc.get(67) is None or T.cc[67][-1, 1] == 0 for _, T in everything), 'the soft pedal is up at the end')

        print('--- plain, repeatable, free of drift')
        q = P['precise']
        check(abs(q.lag).max() < .001 or np.nanquantile(abs(q.lag), .99) < .001, f'mechanical precision keeps the printed rhythm ({1e6*np.nanquantile(abs(q.lag), .99):.0f} us)')
        plain = make('plain', '-set=strength:0', '-set=markings:0', '-set=pause:100', '-set=fermata:0', '-set=learned:0').result()
        drift = np.interp(F['beat'], plain.clock[:, 0], plain.clock[:, 1])-F['seconds']
        inside = [np.ptp(drift[F['piece'] == p]) for p in np.unique(F['piece'])]
        check(max(inside) < 1e-3, f'without expression the clock is the printed one, largest drift {1e6*max(inside):.1f} us')
        a, b, c = make('s1', '-seed=7').result(), make('s2', '-seed=7').result(), make('s3', '-seed=8').result()
        check(np.array_equal(a.raw, b.raw), 'the same seed gives the same performance')
        check(not np.array_equal(a.raw, c.raw), 'another seed gives another')
        still = [make(f'v{s}', f'-seed={s}', '-set=variation:0', '-set=freedom:60') for s in (1, 5)]
        x, y = (f.result() for f in still)
        wide = np.mean(abs(a.time-c.time)); narrow = np.mean(abs(x.time-y.time))
        check(narrow < .25*wide+1e-3, f'take variation 0 makes takes alike ({1000*narrow:.1f} ms against {1000*wide:.1f} ms)')

        print('--- following a recording')
        k2 = key('op25no5')
        F2 = engine.features(k2)
        prof = next(p for p in (sc.HOME/'profiles').glob('*.pvp') if f'score\t{k2}' in p.read_text(encoding='utf8')[:400])
        rows = np.array([[float(v) for v in l.split('\t')[1].split()] for l in prof.read_text(encoding='utf8').splitlines() if l.startswith('t\t')])
        follow = [Take(k2, tmp, f'r{w}', f'-profile={prof}', f'-set=reference:{w}', F=F2) for w in (0, 50, 100)]
        want = rows[:, 2]
        err = []
        for T in follow:
            pace = np.log(np.diff(T.time)/np.maximum(1e-6, np.diff(F2['beat'])))
            m = min(len(pace), len(want))
            err.append(float(np.sqrt(np.mean((ndimage.gaussian_filter1d(pace[:m], 1)-ndimage.gaussian_filter1d(want[:m], 1))**2))))
        check(err[2] < .25*err[0] and err[2] < err[1] < err[0], f'tempo error against the recording at 0, 50 and 100%: {np.round(err, 3)}')
    print(f'{len(bad)} failed' if bad else 'all passed')
    return len(bad)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf8', errors='replace')
    sys.exit(main())
