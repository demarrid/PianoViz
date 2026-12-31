"""Follow a recording note by note: when every written note sounds, how loud it is, how long it rings.

  python hear.py AUDIO ...       measure recordings that match.py has identified
  python hear.py -teach          learn to judge loudness from synthetic performances
  python hear.py -check          measure synthetic performances with a known answer
  python hear.py -foot           judge the pedal again in everything that was heard

The score says which notes to look for, the match says roughly where. For every written attack the search weighs new energy
at the right pitches against the pace of the notes around it. Each measurement carries a confidence. The sound of the room,
the instrument and the microphone is estimated across the whole recording and taken out before loudness means anything."""
import json, os, subprocess, sys, time
from pathlib import Path
import numpy as np
from scipy import ndimage, optimize
import listen, score as sc, match

VERSION = 2
OUT = sc.HOME/'heard'
FRAME = listen.HOP/listen.RATE
NOTE = np.dtype([('index', 'i4'), ('bar', 'i4'), ('beat', 'f8'), ('length', 'f4'), ('pitch', 'i2'), ('staff', 'i1'), ('visit', 'i2'), ('event', 'i4'),
                 ('time', 'f8'), ('event_time', 'f8'), ('sure', 'f4'), ('level', 'f4'), ('level_sure', 'f4'), ('ring', 'f4'), ('foot', 'f4')])       # ring: written length in seconds. foot: share of the time until the next attack with the pedal down


def onsets(x, detune):
    """Rise of every semitone, 100 frames a second. Short windows above middle C, longer below, where pitch needs them."""
    out = None
    for size, lo, hi in ((1024, 45, 88), (2048, 0, 45)):
        e = listen.spectrum(x, size, detune)
        ref = np.percentile(e, 99, axis=0)+1e-9
        loud = np.percentile(e, 99.5)+1e-9
        ref = np.maximum(ref, .02*loud)
        L = np.log1p(60*e/ref)
        rise = np.maximum(0, L[2:]-L[:-2])
        rise = np.pad(rise, ((1, 1), (0, 0)))
        if out is None:
            out = np.zeros((len(rise), 88), 'f')
        out[:len(rise), lo:hi] = rise[:len(out), lo:hi]
    # A thump rises everywhere at once and says nothing about pitch, only about time.
    common = np.median(out, axis=1)
    return np.maximum(0, out-common[:, None]), common


def weights():
    """How strongly each partial speaks for a key when looking for its attack."""
    p = listen.partials()
    p = p/p.sum(1, keepdims=True)
    return p.astype('f')


def events_of(score, bars, passes=0):
    """Written attacks in a stretch of bars, chords together: [(beat, [rows])]."""
    rows = [r for r in sc.sounding(score) if bars[0] <= score.notes['bar'][r[4]] <= bars[1]]
    rows.sort(key=lambda r: (r[0], r[2]))
    out = []
    for r in rows:
        if out and r[0]-out[-1][0] < .02:
            out[-1][1].append(r)
        else:
            out.append((r[0], [r]))
    return out


def follow(rise, common, events, guess, W, lead=.35, reach=60):
    """Time of every event in frames. `guess` holds rough frames. Viterbi over time with the local pace as prior."""
    N, T = len(events), len(rise)
    guess = np.asarray(guess, float)
    gap = np.diff(guess, prepend=guess[0]-30, append=guess[-1]+30)
    span = np.clip(np.maximum(np.minimum(gap[:-1], gap[1:])*1.6, 22), 22, reach).astype(int)
    span = np.maximum(span, ndimage.maximum_filter1d(span, 9)*0+span)
    ref = np.percentile(rise, 99)+1e-6
    thump = common/(np.percentile(common, 99)+1e-6)
    grid, emit = [], []
    for (beat, rows), g, s in zip(events, guess, span):
        ts = np.clip(np.arange(int(round(g))-s, int(round(g))+s+1), 0, T-1)
        w = np.zeros(88, 'f')
        for r in rows:
            k = r[2]-listen.LOW
            if 0 <= k < 88:
                w = np.maximum(w, W[k]/W[k].max())
        e = (rise[ts]@w)/max(1e-6, w.sum())/ref*6+.35*thump[ts]
        e -= .0004*(np.arange(-s, s+1)*22/s)**2
        grid.append(ts); emit.append(np.minimum(e, 4))
    best = [emit[0]]
    back = [np.zeros(len(grid[0]), int)]
    for i in range(1, N):
        want = max(1.5, guess[i]-guess[i-1])
        d = grid[i][:, None]-grid[i-1][None, :]
        cost = np.where(d > 0, .9*np.log(np.maximum(d, .5)/want)**2*np.minimum(2.5, want/12), 60)
        c = best[-1][None, :]-cost
        b = c.argmax(1)
        best.append(c[np.arange(len(b)), b]+emit[i]); back.append(b)
    at = np.zeros(N, int); strength = np.zeros(N)
    j = int(best[-1].argmax())
    for i in range(N-1, -1, -1):
        at[i] = grid[i][j]; strength[i] = emit[i][j]-np.median(emit[i])
        j = back[i][j]
    return at.astype(float), strength


def single(rise, t, k, W, reach):
    """When one key of a chord really spoke, and how clearly."""
    a, b = max(0, int(t)-reach), min(len(rise), int(t)+reach+1)
    w = W[k]*(W[k] > .25*W[k].max())
    e = rise[a:b]@w/w.sum()
    x = np.arange(a, b)-t
    e = e*np.exp(-.5*(x/(reach*.8))**2)
    if not len(e) or e.max() <= 0:
        return t, 0.
    j = int(e.argmax())
    lo, hi = max(0, j-2), min(len(e), j+3)
    c = np.average(np.arange(lo, hi), weights=e[lo:hi]+1e-9)
    return a+float(c), float(e.max()/(np.median(e)+.25*e.max()+1e-6)-1)


def loudness(level, notes, W):
    """Energy each note adds, in decibels, after sharing the spectrum among the notes that start together."""
    P = listen.partials()
    out = np.zeros(len(notes)); sure = np.zeros(len(notes))
    order = np.argsort(notes['event'], kind='stable')
    T = len(level)
    cut = np.flatnonzero(np.diff(notes['event'][order], prepend=-1))
    for a, b in zip(cut, np.append(cut[1:], len(order))):
        idx = order[a:b]
        t = int(round(notes['event_time'][idx[0]]/FRAME))
        late = int(max(0, round((notes['time'][idx].max()-notes['event_time'][idx[0]])/FRAME)))
        after = level[min(T-1, t+3):min(T, t+11+late)]
        before = level[max(0, t-9):max(1, t-3)]
        if not len(after) or not len(before):
            continue
        y = after.max(0).astype('f8')
        old = before.min(0).astype('f8')
        new = np.sqrt(np.maximum(0, y**2-old**2))
        keys = sorted({int(notes['pitch'][i])-listen.LOW for i in idx})
        A = P[keys].T.astype('f8')
        # Partials shared by several notes weigh less, those far below the sound that was there already hardly at all.
        trust = 1/(.05*y.max()+.3*y+.5*old+1e-9)
        x, _ = optimize.nnls(A*trust[:, None], new*trust)
        fit = {k: v for k, v in zip(keys, x)}
        total = max(x.max(), 1e-9)
        for i in idx:
            k = int(notes['pitch'][i])-listen.LOW
            v = fit[k]
            out[i] = 20*np.log10(max(v, total*.01)+1e-9)
            mine = P[k] > .3
            sure[i] = float(np.clip((new[mine]/(y[mine]+1e-9)).mean(), 0, 1))*(1 if v > .02*total else .2)
    return out, sure


def clues(level, rise, notes):
    """What the sound around each attack looks like, relative to the recording: inputs of the loudness model."""
    P = listen.partials()
    T = len(level)
    L = 20*np.log10(level.astype('f8')+1e-9)
    typical = np.median(np.sort(L, axis=0)[int(.6*T):], axis=0)          # the loud half of the time, per semitone
    typical = ndimage.gaussian_filter1d(typical, 2.5)
    whole = 20*np.log10(np.linalg.norm(level, axis=1)+1e-9)
    base = np.percentile(whole, 70)
    out = np.zeros((len(notes), 26), 'f')
    count = np.bincount(notes['event'], minlength=int(notes['event'].max())+1)
    chord = {}
    for i, e in enumerate(notes['event']):
        chord.setdefault(int(e), []).append(i)
    for i, n in enumerate(notes):
        k = int(n['pitch'])-listen.LOW
        t = int(round(n['time']/FRAME))
        a, b = min(T-1, t+2), min(T, t+10)
        aft = L[a:b] if b > a else L[a:a+1]
        bef = L[max(0, t-9):max(1, t-2)]
        row = []
        for h in (0, 12, 19, 24, 28, 31):
            q = min(87, k+h)
            hi = aft[:, q].max()
            row += [hi-typical[q], hi-bef[:, q].min()]
        r = rise[max(0, t-3):t+4]
        row += [r[:, k].max(), r[:, min(87, k+12)].max(), r[:, min(87, k+19)].max(), whole[a:b].max()-base if b > a else 0,
                (whole[a:b].max() if b > a else whole[a])-whole[max(0, t-9):max(1, t-2)].min()]
        mates = notes['pitch'][chord[int(n['event'])]]
        row += [n['level'], n['level_sure'], k, count[n['event']], (mates > n['pitch']).sum(), (mates < n['pitch']).sum(),
                max([notes['level'][j] for j in chord[int(n['event'])]])-n['level'],
                min([abs(int(p)-int(n['pitch'])) for p in mates if p != n['pitch']] or [40]), aft[-1, k]-aft[:, k].max()]
        out[i] = row
    return out


MODEL = sc.HOME/'loudness.pkl'


def flatten(notes):
    """Loudness against pitch belongs to the instrument, the room and the microphone. Remove the smooth part of it.
    The rest is in MIDI velocity steps around the ordinary loudness of the recording."""
    ok = notes['level_sure'] > .15
    p = notes['pitch'].astype(float)
    y = notes['level'].astype(float)
    grid = np.arange(21, 109)
    curve = np.zeros(88)
    for i, g in enumerate(grid):
        w = np.exp(-.5*((p-g)/5)**2)*ok*notes['level_sure']
        if w.sum() > 3:
            o = np.argsort(y); c = np.cumsum(w[o])
            curve[i] = y[o][np.searchsorted(c, .5*c[-1])]
        else:
            curve[i] = np.nan
    good = np.isfinite(curve)
    if not good.any():
        return np.zeros(88)
    curve = np.interp(grid, grid[good], curve[good])
    # Bass and treble do differ musically. Only what bends faster than a gentle slope is blamed on the recording.
    slope = np.polyval(np.polyfit(grid[good], curve[good], 1), grid)
    curve = curve-np.clip(slope-np.median(y[ok]) if ok.any() else 0, -8, 8)
    notes['level'] = y-curve[np.clip(p.astype(int)-21, 0, 87)]
    return curve


def measure(x, score, info, parts, detune=None, raw=None):
    """Structured array of NOTE for all parts of one recording."""
    detune = listen.tuning(x) if detune is None else detune
    rise, common = onsets(x, detune)
    level = listen.spectrum(x, 4096, detune)
    W = weights()
    rows, event_no = [], 0
    for visit, part in enumerate(parts):
        beats, frames = np.array(part['beats']), np.array(part['times'])/FRAME
        ev = events_of(score, part['bars'])
        ev = [e for e in ev if beats[0]-1e-6 <= e[0] <= beats[-1]+1e-6]
        if len(ev) < 4:
            continue
        b = np.array([e[0] for e in ev])
        at = np.interp(b, beats, frames)
        for turn in range(3):
            at, strength = follow(rise, common, ev, at, W, reach=(60, 30, 16)[turn])
            if turn < 2:                                  # smooth the pace over neighbours before looking again
                sm = np.interp(b, b[::1], ndimage.gaussian_filter1d(at-np.interp(b, beats, frames), 2.))+np.interp(b, beats, frames)
                at = .5*at+.5*sm
                at = np.maximum.accumulate(at+np.arange(len(at))*1e-3)
        gaps = np.diff(at, prepend=at[0]-40, append=at[-1]+40)
        for (beat, group), t, s, g0, g1 in zip(ev, at, strength, gaps[:-1], gaps[1:]):
            reach = int(np.clip(min(g0, g1)*.6, 3, 7))
            rate = 0
            for r in group:
                k = r[2]-listen.LOW
                if not 0 <= k < 88:
                    continue
                own, clear = single(rise, t, k, W, reach) if len(group) > 1 else (t, s)
                rows.append((r[4], score.notes['bar'][r[4]], r[0], r[1]-r[0], r[2], r[3], visit, event_no, own*FRAME, t*FRAME, np.clip(s/1.2, 0, 1)*np.clip(clear, 0, 1) if len(group) > 1 else np.clip(s/1.2, 0, 1), 0, 0, 0, 0))
            event_no += 1
    notes = np.array(rows, NOTE)
    if not len(notes):
        return notes, {}
    times = np.unique(notes[['visit', 'beat', 'event_time']])
    for v in np.unique(notes['visit']):
        m = notes['visit'] == v
        t = times[times['visit'] == v]
        end = np.interp(notes['beat'][m]+notes['length'][m], t['beat'], t['event_time'])
        notes['ring'][m] = np.maximum(.05, end-notes['event_time'][m])
    notes['level'], notes['level_sure'] = loudness(level, notes, W)
    if raw is not None:
        raw.append(clues(level, rise, notes))
    elif MODEL.exists():
        import pickle
        model = pickle.loads(MODEL.read_bytes())          # written by this script only
        notes['level'] = model['trees'].predict(clues(level, rise, notes))
        notes['level_sure'] = np.maximum(notes['level_sure'], .35)*np.clip(notes['sure']+.4, 0, 1)
    curve = flatten(notes)
    if raw is None:
        import pedal
        notes['foot'] = pedal.judge(x, notes, detune) if pedal.MODEL.exists() else np.nan
    return notes, dict(detune=float(detune), curve=[round(float(c), 2) for c in curve])


def parts_from(m, score, info):
    """Anchor points for `measure` out of a saved match."""
    out = []
    starts = np.array([b['start'] for b in score.bars]+[score.bars[-1]['start']+score.bars[-1]['length']])
    for rows in m['curve']:
        bars = [r[0] for r in rows]
        if len(rows) < 2:
            continue
        inside = [q for q in m['parts'] if q['start']-.3 <= rows[0][1] and rows[-1][1] <= q['end']+.3]
        if not inside:
            continue
        q = inside[0]
        beats = [starts[b] for b in bars]; times = [r[1] for r in rows]
        # The rest of the first and last bar, at the pace next to it.
        if times[0]-q['start'] > .15 and bars[0] > 0:
            pace = (beats[1]-beats[0])/max(.05, times[1]-times[0])
            beats.insert(0, max(starts[bars[0]-1], beats[0]-pace*(times[0]-q['start']))); times.insert(0, q['start'])
        if q['end']-times[-1] > .15 and bars[-1] < len(starts)-1:
            pace = (beats[-1]-beats[-2])/max(.05, times[-1]-times[-2])
            beats.append(min(starts[bars[-1]+1], beats[-1]+pace*(q['end']-times[-1]))); times.append(q['end'])
        out.append(dict(bars=[max(0, bars[0]-1), min(len(score.bars)-1, bars[-1])], beats=beats, times=times))
    return out


def recording(path):
    key = listen.identity(path)
    m = json.loads((match.OUT/f'{key}.json').read_text('utf8'))
    score, info = sc.load(m['score']), match.companion(m['score'])
    x = listen.samples(path)
    notes, extra = measure(x, score, info, parts_from(m, score, info), m['detune'])
    save(key, notes, extra, m)
    return notes, m


def save(key, notes, extra, m):
    OUT.mkdir(parents=True, exist_ok=True)
    tmp = OUT/f'{key}.tmp.npz'
    np.savez_compressed(tmp, notes=notes, version=VERSION, meta=json.dumps({**extra, 'score': m['score'], 'source': m['source'], 'name': m['name'], 'release': m['release']}))
    os.replace(tmp, OUT/f'{key}.npz')


def foot():
    """The rest of what was heard stays as it is."""
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(8) as pool:
        for name, share in pool.map(_foot, [p for p in sorted(match.AUDIO.iterdir()) if p.is_file()]):
            if name:
                print(f'{name}: pedal down {share:.2f} of the time', flush=True)


def _foot(path):
    import pedal
    key = listen.identity(path)
    if not (OUT/f'{key}.npz').exists():
        return None, 0
    with np.load(OUT/f'{key}.npz') as f:
        old, meta = f['notes'], json.loads(str(f['meta']))
    notes = np.zeros(len(old), NOTE)
    for k in NOTE.names:
        if k in old.dtype.names:
            notes[k] = old[k]
    notes['foot'] = pedal.judge(listen.samples(path), notes, meta['detune'])
    save(key, notes, {k: v for k, v in meta.items() if k not in ('score', 'source', 'name', 'release')}, meta)
    return meta['name'], pedal.share(notes, notes['foot'])


# --- A known answer ---------------------------------------------------------------------------------------------------

def invent(score, bars, seed, bpm):
    """A performance with wandering tempo, shaped loudness, spread chords, a leading melody and a pedal."""
    rng = np.random.default_rng(seed)
    ev = events_of(score, bars)
    b = np.array([e[0] for e in ev])
    b0, b1 = score.bars[bars[0]]['start'], score.bars[bars[1]]['start']+score.bars[bars[1]]['length']
    fine = np.arange(b0, b1+.25, .125)
    wander = ndimage.gaussian_filter1d(rng.normal(size=len(fine)), 14); wander /= wander.std()+1e-9
    quick = ndimage.gaussian_filter1d(rng.normal(size=len(fine)), 3); quick /= quick.std()+1e-9
    pace = bpm*np.exp(.13*wander+.05*quick)
    clock = np.concatenate([[0], np.cumsum(.125*60/pace[:-1])])+1.
    when = lambda q: np.interp(q, fine, clock)
    swell = ndimage.gaussian_filter1d(rng.normal(size=len(fine)), 20); swell /= swell.std()+1e-9
    truth, midi = [], []
    for beat, rows in ev:
        top = max(r[2] for r in rows)
        for r in rows:
            v = 62+15*np.interp(beat, fine, swell)+(12 if r[2] == top else -4)+rng.normal(0, 5)
            v = int(np.clip(v, 18, 118))
            t = when(beat)+(rng.normal(0, .007) if len(rows) > 1 else 0)+(-.016 if r[2] == top and len(rows) > 1 else 0)
            end = max(t+.05, when(beat+(r[1]-r[0])*rng.uniform(.75, 1.0)))
            truth.append((r[4], beat, r[2], t, v))
            midi += [(t, 0x91, r[2], v), (end, 0x81, r[2], 0)]
    for q in np.arange(b0, b1, 2.):
        midi += [(when(q)+.06, 0xb1, 64, 110), (when(q+2.)-.02, 0xb1, 64, 0)]
    return np.array(truth, [('index', 'i4'), ('beat', 'f8'), ('pitch', 'i2'), ('time', 'f8'), ('velocity', 'f4')]), sorted(midi), fine, clock


def spoil(x, seed):
    """What a real recording does to a piano: a microphone, a room, a leveller, noise."""
    rng = np.random.default_rng(seed)
    n = len(x)
    F = np.fft.rfft(x)
    hz = np.fft.rfftfreq(n, 1/listen.RATE)
    pts = np.geomspace(40, 8000, 8)
    F *= 10**(np.interp(np.log(hz+1), np.log(pts), rng.normal(0, 5, 8))/20)
    x = np.fft.irfft(F, n)
    t = np.arange(int(1.6*listen.RATE))/listen.RATE
    ir = rng.normal(size=len(t))*10**(-3*t/rng.uniform(.9, 2.2)); ir *= rng.uniform(.08, .3)/np.sqrt((ir**2).sum()); ir[0] = 1
    from scipy.signal import fftconvolve
    x = fftconvolve(x, ir)[:n]
    env = np.sqrt(ndimage.uniform_filter1d(x**2, 3200))+1e-4
    x = x*(env/env.max())**(-rng.uniform(0, .4))
    return (x/np.abs(x).max()*.6+rng.normal(0, 10**(-rng.uniform(52, 66)/20), n)).astype('f')


def lesson(job):
    """One synthetic excerpt, spoiled, measured and paired with the truth."""
    i, (name, a, b, bpm), raw = job
    S = Path(os.environ.get('TEMP', '.'))/'pianoviz-hear'
    S.mkdir(exist_ok=True)
    key = sc.digest(sc.SHEETS/f'{name}.pdf')
    score, info = sc.load(key), match.companion(key)
    truth, midi, fine, clock = invent(score, (a, b), 100+i, bpm)
    wav, txt = S/f'{name}-{a}-{b}-{i}.wav', S/f'{name}-{a}-{b}-{i}.txt'
    if not wav.exists():
        txt.write_text('\n'.join(f'{t:.6f} {s} {x} {y}' for t, s, x, y in midi))
        subprocess.run([str(sc.ROOT/'Instrument/Bin/PianoHost.exe'), '--render', str(txt), str(wav)], check=True, capture_output=True)
    x = spoil(listen.samples(wav), i)
    starts = [score.bars[k]['start'] for k in range(a, b+1)]
    rng = np.random.default_rng(i)
    rough = np.interp(starts, fine, clock)+ndimage.gaussian_filter1d(rng.normal(0, .25, len(starts)), .7)
    kept = [] if raw else None
    notes, _ = measure(x, score, info, [dict(bars=(a, b), beats=starts, times=list(np.maximum.accumulate(rough)))], raw=kept)
    T = {int(r['index']): r for r in truth}
    d = np.array([(n['time']-T[int(n['index'])]['time'], n['event_time']-T[int(n['index'])]['time'], n['level'], T[int(n['index'])]['velocity'], n['sure'], n['level_sure'], n['pitch']) for n in notes])
    return name, a, b, d, kept[0] if raw else None


def passages(names, each, seed):
    """Excerpts of about fifty seconds from the given scores."""
    rng = np.random.default_rng(seed)
    out = []
    for name in names:
        key = sc.digest(sc.SHEETS/f'{name}.pdf')
        score, info = sc.load(key), match.companion(key)
        at, _ = match.layout(score, info)
        for _ in range(each):
            a = int(rng.integers(0, max(1, len(score.bars)-12)))
            b = int(min(len(score.bars)-2, np.searchsorted(at, at[a]+45)))
            p = next(p for p in info['structure']['pieces'] if p['bar'] <= a < p['end'])
            if b > a+3:
                out.append((name, a, min(b, p['end']-1), float(p['tempo']*rng.uniform(.75, 1.1))))
    return [j for j in out if j[2] > j[1]+3]


def teach():
    """Learn loudness from sound on synthetic performances. Whole scores are held out."""
    from concurrent.futures import ProcessPoolExecutor
    from scipy.stats import spearmanr
    from sklearn.ensemble import HistGradientBoostingRegressor
    import pickle
    train = passages(['s139', 'op13no8', 'op35book1', 's137', 'op39no6', 'v331'], 7, 1)
    test = passages(['op23no5', 'op25no5', 'op10no4', 'op35book2', 's541no3'], 2, 2)
    with ProcessPoolExecutor(8) as pool:
        got = list(pool.map(lesson, [(i, j, True) for i, j in enumerate(train+test)]))
    keep = lambda d: abs(d[:, 0]-np.median(d[:, 0])) < .06
    X = np.concatenate([g[4][keep(g[3])] for g in got[:len(train)]]); y = np.concatenate([g[3][keep(g[3]), 3] for g in got[:len(train)]])
    trees = HistGradientBoostingRegressor(max_iter=260, learning_rate=.06, max_leaf_nodes=24, min_samples_leaf=40, l2_regularization=2.).fit(X, y)
    a, b, c = [], [], []
    for g in got[len(train):]:
        k = keep(g[3])
        p = trees.predict(g[4][k])
        a.append(spearmanr(g[4][k][:, 17], g[3][k, 3])[0]); b.append(spearmanr(p, g[3][k, 3])[0]); c.append(np.abs(p-p.mean()-g[3][k, 3]+g[3][k, 3].mean()).mean())
        print(f'  held out {g[0]} {g[1]}-{g[2]}: energy r {a[-1]:.2f}, model r {b[-1]:.2f}, error {c[-1]:.1f} velocity steps')
    print(f'{len(y)} notes. Held-out scores: rank correlation {np.mean(a):.2f} from energy alone, {np.mean(b):.2f} with the model, mean error {np.mean(c):.1f}')
    MODEL.write_bytes(pickle.dumps(dict(version=VERSION, trees=trees, held_out=float(np.mean(b)))))


def check():
    from concurrent.futures import ThreadPoolExecutor
    from scipy.stats import spearmanr
    jobs = [('s139', 0, 22, 150), ('s139', 126, 160, 80), ('op10no4', 0, 30, 160), ('op25no5', 0, 60, 150), ('op23no5', 34, 48, 60), ('s139', 1299, 1325, 70), ('op13no8', 313, 340, 60)]
    with ThreadPoolExecutor(4) as pool:
        for name, a, b, d, _ in pool.map(lesson, [(i, j, False) for i, j in enumerate(jobs)]):
            e = abs(d[:, 0]-np.median(d[:, 0]))
            ok = d[:, 5] > .3
            print(f'{name} {a}-{b}: {len(d)} notes, bias {1000*np.median(d[:, 0]):+.0f} ms, median error {1000*np.median(e):.0f} ms, within 30 ms {np.mean(e < .03):.3f}, 50 ms {np.mean(e < .05):.3f}, 100 ms {np.mean(e < .1):.3f}; '
                  f'loudness r {spearmanr(d[:, 2], d[:, 3])[0]:.2f}, sure ones {spearmanr(d[ok, 2], d[ok, 3])[0]:.2f} ({ok.mean():.2f})', flush=True)


if __name__ == '__main__':
    if '-teach' in sys.argv:
        teach()
    if '-check' in sys.argv:
        check()
    if '-foot' in sys.argv:
        foot()
    for a in sys.argv[1:]:
        if a.startswith('-'):
            continue
        t = time.time()
        n, m = recording(a)
        print(f"{m['name']}: {len(n)} notes, clear attacks {np.mean(n['sure'] > .4):.2f}, clear loudness {np.mean(n['level_sure'] > .3):.2f}, loudness spread {np.std(n['level'][n['level_sure'] > .3]):.1f} dB ({time.time()-t:.0f} s)", flush=True)
