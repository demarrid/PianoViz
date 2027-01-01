"""Find the sound of each recording: the piano, the room, the microphones, and what the recording did to them.

  python sounds.py NAME ...      fit some recordings, by a part of their file name
  python sounds.py -all          fit all of them

Felt plays the recording's own notes with its own timing, loudness and pedal (replay.py), so that whatever still differs is sound.
The numbers of a Sound are searched on one half of the recording and judged on the other, which the search never hears.
The result holds numbers only, nothing of the recording itself: Saved/Sound/fits/<name>.json."""
import json, sys, time
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor
from pathlib import Path
import numpy as np
import acoustics, bench, likeness as lk, listen, match, replay

FITS = bench.HOME/'fits'
LEAD, LONG = 3., 120.
# What is searched, between which ends, and where the search begins. Strings that beat against each other are kept near tune: they make a
# note fall in waves, and pedal.py takes the falls for dampers.
SPACE = dict(hammers=(-1, 1, 0), singing=(-1, 1, 0), dampers=(-.8, 1, 0), strings=(0, .12, .03), brightness=(-1, 1, 0), lid=(.1, 1, .62), size=(-1, 1, 0), level=(-12, 24, 8),
             tone=(-1, 1, 0), warmth=(0, 1, .2), distance=(1, 22, 4.2), spacing=(.17, 2.5, .3), width=(-1, 1, 0), bass=(-15, 9, 0), air=(-18, 9, 0), noise=(0, .9, .25), drive=(0, .4, .03), levelling=(0, 1, .2))
LOGS = ('distance', 'spacing')
PIECES = dict(op10no1ashekenazy='Chopin, Étude Op. 10 No. 1', op10no1nobuyuki='Chopin, Étude Op. 10 No. 1', op10no4pollini='Chopin, Étude Op. 10 No. 4', op23no5wang='Rachmaninoff, Prelude Op. 23 No. 5', op25no5him='Chopin, Étude Op. 25 No. 5',
              op35book1oppitz='Brahms, Op. 35 Book 1', op35book2oppitz='Brahms, Op. 35 Book 2', op39no6rousseau='Rachmaninoff, Étude-Tableau Op. 39 No. 6', s139no12lim='Liszt, S. 139 No. 12', s139no4lim='Liszt, S. 139 No. 4',
              s139no7lim='Liszt, S. 139 No. 7', s139no8lim='Liszt, S. 139 No. 8', s139no8pogolerich='Liszt, S. 139 No. 8', s144no6lubantsyev='Liszt, S. 141 No. 6', v331volodos='Mozart / Volodos, Turkish March')


def halves(path):
    """[(notes from the start of the excerpt, sound of the recording, rows of events)] for a passage in each half."""
    notes, meta = replay.heard(path)
    x = listen.samples(path, lk.RATE, 2)
    t0, t1 = notes['event_time'].min(), min(notes['event_time'].max()+1.5, x.shape[1]/lk.RATE)
    mid, out = (t0+t1)/2, []
    for lo, hi in ((t0, mid-1), (mid+1, t1)):
        # The busiest part with the most evidence is as good as any. The end of the piece belongs to the half that is never heard.
        a = lo if hi-lo <= LONG else (hi-LONG if hi == t1 else (lo+hi-LONG)/2)
        a = max(a, LEAD) if a > LEAD else a
        b = min(hi, a+LONG)
        lead = min(LEAD, a)
        rows = replay.events(notes, a-lead, b+.5, 0.)
        n = notes[(notes['event_time'] >= a) & (notes['event_time'] < b)].copy()
        n['event_time'] -= a; n['time'] -= a
        out.append(dict(all=x[:, int(lo*lk.RATE):int(hi*lk.RATE)], notes=n, sound=x[:, int(a*lk.RATE):int(b*lk.RATE)], rows=rows, lead=lead, a=a, b=b))
    return out, meta


def faults(r):
    """Why a fitted sound is no match. It must be clearly closer than Neutral on the half the search never heard, and the same feet must
    still sound like the same pedalling: a room that changes what pedal.py hears is standing in for the pedal."""
    out = []
    if not r['error']['fitted unseen']['total'] < .93*r['error']['neutral unseen']['total']: out.append('no closer than Neutral')
    there, plain, now = (r['pedal'][k] for k in ('recording', 'neutral', 'fitted'))
    if abs(now-there) > .12 and abs(now-there) > abs(plain-there): out.append('changes how the pedal reads')
    return out


def better(r):
    return not faults(r)


def text(v):
    return '1 '+' '.join(f'{k}={x:.4g}' for k, x in v.items())


def spoken(z, fixed):
    """Numbers between 0 and 1 as a sound."""
    v = {}
    for (k, (lo, hi, _)), q in zip(SPACE.items(), np.clip(z, 0, 1)):
        v[k] = float(lo*(hi/lo)**q) if k in LOGS else float(lo+(hi-lo)*q)
    return {**v, **fixed}


def scene(half, engine, folder, name):
    ev = replay.write(half['rows'], folder/f'{name}.txt')
    cut = lambda x: x[:, int(half['lead']*lk.RATE):int((half['lead']+half['b']-half['a'])*lk.RATE)]
    dry = cut(engine.render(ev, '1 level=-36 room=0 length=-1'))
    S = lk.Scene(half['notes'], dry)
    return S, lambda e, s: cut(e.render(ev, s))


def search(ask, start, sigma=.2, rounds=30, crowd=24, seed=1):
    """Covariance matrix adaptation: a cloud of guesses that learns which directions help. `ask` judges a whole round at once."""
    rng = np.random.default_rng(seed); n = len(start)
    mu = crowd//2; w = np.log(mu+.5)-np.log(np.arange(1, mu+1)); w /= w.sum(); me = 1/(w**2).sum()
    cc, cs = (4+me/n)/(n+4+2*me/n), (me+2)/(n+me+5)
    c1 = 2/((n+1.3)**2+me); cm = min(1-c1, 2*(me-2+1/me)/((n+2)**2+me)); ds = 1+2*max(0, np.sqrt((me-1)/(n+1))-1)+cs
    m, C, pc, ps, best = np.array(start, float), np.eye(n), np.zeros(n), np.zeros(n), (9e9, None)
    size = np.sqrt(n)*(1-1/(4*n)+1/(21*n*n))
    for g in range(rounds):
        D, B = np.linalg.eigh(C); D = np.sqrt(np.maximum(D, 1e-12))
        y = (rng.normal(size=(crowd, n))*D)@B.T
        x = m+sigma*y; inside = np.clip(x, 0, 1)
        f = np.array(ask(inside))+((x-inside)**2).sum(1)*4
        o = np.argsort(f)
        if f[o[0]] < best[0]: best = (float(f[o[0]]), inside[o[0]].copy())
        step = w@y[o[:mu]]; m = m+sigma*step
        ps = (1-cs)*ps+np.sqrt(cs*(2-cs)*me)*(B@((B.T@step)/D))
        h = np.linalg.norm(ps)/np.sqrt(1-(1-cs)**(2*g+2)) < (1.4+2/(n+1))*size
        pc = (1-cc)*pc+h*np.sqrt(cc*(2-cc)*me)*step
        C = (1-c1-cm)*C+c1*np.outer(pc, pc)+cm*(y[o[:mu]].T*w)@y[o[:mu]]
        sigma *= np.exp(cs/ds*(np.linalg.norm(ps)/size-1))
    return best


_state = {}


def _begin(ev, half, S, goal, fixed):
    import os
    _state.update(engine=bench.Bench(f'fit{os.getpid()}'), ev=ev, half=half, S=S, goal=goal, fixed=fixed)


def _judge(z):
    h = _state['half']; v = spoken(z, _state['fixed'])
    x = _state['engine'].render(_state['ev'], text(v))[:, int(h['lead']*lk.RATE):int((h['lead']+h['b']-h['a'])*lk.RATE)]
    total, _ = lk.apart(_state['S'].measure(x, 0., 0), _state['goal'])
    # Between two sounds that fit equally well, the one closer to an ordinary piano is believed.
    home = np.array([(s-lo)/(hi-lo) if k not in LOGS else np.log(s/lo)/np.log(hi/lo) for k, (lo, hi, s) in SPACE.items()])
    return total+.06*float(np.mean((z-home)**2))**.5+2*_state['engine'].limited


def fit(path, workers=12, rounds=30):
    began = time.time()
    FITS.mkdir(parents=True, exist_ok=True)
    (one, two), meta = halves(path)
    name = path.stem
    folder = bench.HOME/'replays'; folder.mkdir(exist_ok=True)
    e = bench.Bench(f'main-{name}')
    made = [scene(h, e, folder, f'{name}-{i}') for i, h in enumerate((one, two))]
    goal = [S.measure(h['sound'], meta['detune']) for (S, _), h in zip(made, (one, two))]
    # Tuning is read, not searched: the pitch of the whole piano, and how far single keys stand from a smooth curve.
    a4 = float(440*2**(meta['detune']/12))
    whole = listen.samples(path, lk.RATE, 2).mean(0)
    notes = replay.heard(path)[0]
    theirs = acoustics.tune(whole, notes, meta['detune'], lk.RATE)
    fixed = dict(a4=round(min(470, max(410, a4)), 2))
    # So is the length of the room, from the silences of the half the search may hear. Left free, the search trades a long room for a
    # loud one, and what the ear minds most in a hall is how long a chord stays after the hands have left.
    room = [lk.hall(lk.db(sum(lk.bands(h['all'])[:2]))) for h in (one, two)]
    if np.isfinite(room[0]['length']):
        fixed['length'] = round(float(np.clip(np.log2(room[0]['length']/1.9)/2, -1, 1)), 3)
    if theirs:
        fixed['drift'] = round(float(np.clip(np.sqrt(max(0, theirs['scatter']**2-1.5**2))/13, 0, 1)), 3)
    if lk.apart(dict(goal[0], stereo=np.ones(8)), goal[0])[1]['stereo'] < .15:
        fixed['mono'] = 1.
    home = [(s-lo)/(hi-lo) if k not in LOGS else np.log(s/lo)/np.log(hi/lo) for k, (lo, hi, s) in SPACE.items()]
    with ProcessPoolExecutor(workers, initializer=_begin, initargs=(folder/f'{name}-0.txt', {k: one[k] for k in ('lead', 'a', 'b')}, made[0][0], goal[0], fixed)) as pool:
        list(pool.map(_judge, [home]*workers))
        got, z = search(lambda X: list(pool.map(_judge, X)), home, rounds=rounds)
    v = spoken(z, fixed)
    v = {k: float(f'{x:.3g}') if k != 'a4' else x for k, x in v.items()}
    table = {}
    for what, s in (('neutral', '1'), ('fitted', text(v))):
        for i, half in enumerate(('seen', 'unseen')):
            total, parts = lk.apart(made[i][0].measure(made[i][1](e, s), 0., 0), goal[i])
            table[f'{what} {half}'] = dict(total=round(total, 3), **{k: round(p, 2) for k, p in parts.items()})
    # A sound must not pass for pedalling, nor the other way round.
    import pedal
    from scipy import signal
    notes = replay.heard(path)[0]; whole_ev = replay.write(replay.events(notes), folder/f'{name}-whole.txt')
    foot = dict(recording=pedal.share(notes, pedal.judge(listen.samples(path), notes, meta['detune'])))
    for what, s in (('neutral', '1'), ('fitted', text(v))):
        y = signal.resample_poly(e.render(whole_ev, s).mean(0), 1, 3).astype('f4')
        foot[what] = pedal.share(notes, pedal.judge(y, notes, meta['detune'] if what == 'fitted' else 0.))
    e.close()
    out = dict(name=name, pedal={k: round(float(q), 2) for k, q in foot.items()}, who=next((json.loads(p.read_text('utf8')).get('who', '') for p in [match.OUT/f'{listen.identity(path)}.json'] if p.exists()), ''), sound=text(v), error=table, room=[dict(length=None if np.isnan(h['length']) else round(h['length'], 2), stops=h['stops']) for h in room], seconds=[[round(h['a'], 1), round(h['b'], 1)] for h in (one, two)], took=round(time.time()-began))
    (FITS/f'{name}.json').write_text(json.dumps(out, indent=1, ensure_ascii=False), 'utf8')
    return out


def judge_again(path):
    """The same sound against notes that were heard anew, after the reader has read a score again. Nothing is searched."""
    r = json.loads((FITS/f'{path.stem}.json').read_text('utf8'))
    import pedal
    from scipy import signal
    (one, two), meta = halves(path); notes = replay.heard(path)[0]
    folder = bench.HOME/'replays'; e = bench.Bench(f'again-{path.stem}')
    ev = replay.write(replay.events(notes), folder/f'again-{path.stem}-whole.txt')
    for i, (h, half) in enumerate(((one, 'seen'), (two, 'unseen'))):
        S, cut = scene(h, e, folder, f'again-{path.stem}-{i}'); goal = S.measure(h['sound'], meta['detune'])
        for what, s in (('neutral', '1'), ('fitted', r['sound'])):
            total, parts = lk.apart(S.measure(cut(e, s), 0., 0), goal)
            r['error'][f'{what} {half}'] = dict(total=round(total, 3), **{k: round(p, 2) for k, p in parts.items()})
    r['pedal'] = dict(recording=round(pedal.share(notes, pedal.judge(listen.samples(path), notes, meta['detune'])), 2))
    for what, s in (('neutral', '1'), ('fitted', r['sound'])):
        y = signal.resample_poly(e.render(ev, s).mean(0), 1, 3).astype('f4')
        r['pedal'][what] = round(pedal.share(notes, pedal.judge(y, notes, meta['detune'] if what == 'fitted' else 0.)), 2)
    e.close()
    (FITS/f'{path.stem}.json').write_text(json.dumps(r, indent=1, ensure_ascii=False), 'utf8')
    return r


def show(r):
    print(f"{r['name']} ({r['took']} s): {r['sound']}")
    print('   the room lasts', ' and '.join(f"{h['length']} s ({h['stops']} silences)" for h in r['room']), 'in the two halves')
    print('   the pedal reads', ', '.join(f'{k} {v}' for k, v in r['pedal'].items()))
    for k, v in r['error'].items():
        print(f'   {k:15}'+' '.join(f'{q} {p:.2f}' for q, p in v.items()), flush=True)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf8', errors='replace')
    bench.build()
    rounds = next((int(a[8:]) for a in sys.argv if a.startswith('-rounds=')), 30)
    want = [a for a in sys.argv[1:] if not a.startswith('-')]
    for p in sorted(match.AUDIO.glob('*.m4a')):
        if '-all' in sys.argv or any(w in p.stem for w in want):
            show(judge_again(p) if '-judge' in sys.argv else fit(p, rounds=rounds))
