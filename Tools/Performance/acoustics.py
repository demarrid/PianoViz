"""How the piano sounds in a recording, apart from how it is played.

  python acoustics.py -teach     learn to judge a room from the lessons of pedal.py, whose rooms are known
  python acoustics.py            measure every recording; writes Saved/Performance/acoustics.json and prints a table

Everything here is an estimate from finished recordings. The room comes from a model taught on synthetic rooms, tested on scores it
never saw. The rest is read straight from the signal. Recordings are only read."""
import json, pickle, re, subprocess, sys
import numpy as np
from scipy import ndimage, signal
import listen, score as sc, match, hear, pedal

ROOMS = sc.HOME/'rooms.pickle'
OUT = sc.HOME/'acoustics.json'
BANDS = (63, 125, 250, 500, 1000, 2000, 4000, 8000, 12000)
HABITS = 40+15                                             # the last inputs of pedal.py: what the whole recording does


def teach():
    from sklearn.ensemble import ExtraTreesRegressor
    train, test = pickle.loads((sc.HOME/'pedal-lessons.pickle').read_bytes())      # written by pedal.py only
    X = lambda rows: np.nan_to_num(np.stack([r[3][0, -HABITS:] for r in rows]), nan=-99.)
    Y = lambda rows: np.array([(r[1], np.log(r[2])) for r in rows])
    trees = ExtraTreesRegressor(600, min_samples_leaf=2, max_features=.4, random_state=0, n_jobs=6).fit(X(train), Y(train))
    p, y = trees.predict(X(test)), Y(test)
    loud = y[:, 0] > -12                                   # the length of a room nobody can hear means nothing
    print(f'{len(train)} rooms learned, {len(test)} tested. Room against direct sound: error {np.median(abs(p[:, 0]-y[:, 0])):.1f} dB, r {np.corrcoef(p[:, 0], y[:, 0])[0, 1]:.2f}. '
          f'Length where the room is heard: within a factor of {np.exp(np.median(abs(p[loud, 1]-y[loud, 1]))):.2f}, r {np.corrcoef(p[loud, 1], y[loud, 1])[0, 1]:.2f}')
    ROOMS.write_bytes(pickle.dumps(dict(trees=trees, wet_error=float(np.median(abs(p[:, 0]-y[:, 0]))), long_error=float(np.exp(np.median(abs(p[loud, 1]-y[loud, 1])))))))


def db(v):
    return 10*np.log10(np.maximum(v, 1e-14))


def band_levels(P, hz):
    return np.array([db(P[(hz >= f/2**.5) & (hz < f*2**.5)].sum()) for f in BANDS])


def tune(x, notes, detune, rate):
    """Cents of single strings against equal temperament, key by key, from notes heard clearly and long enough."""
    size = 1 << 16
    order = np.argsort(notes['event_time'])
    got = {}
    for i in order:
        n = notes[i]
        if n['level_sure'] < .3 or n['ring'] < .22 or not 33 <= n['pitch'] <= 96:
            continue
        a = int((n['event_time']+.06)*rate); b = a+int(min(.6, n['ring']+.1)*rate)
        if b > len(x):
            continue
        w = x[a:b]*np.hanning(b-a)
        S = np.abs(np.fft.rfft(w, size)); step = rate/size
        others = [int(p) for p in notes['pitch'][(notes['event_time'] > n['event_time']-.6) & (notes['event_time'] < b/rate) & (notes['pitch'] != n['pitch'])]]
        for h in (1, 2, 3):
            f = 440*2**((n['pitch']-69+detune)/12)*h
            if any(abs(12*np.log2(f/(440*2**((p-69+detune)/12)*k))) < .8 for p in others for k in (1, 2, 3, 4)) or f > 3500:
                continue
            lo, hi = int(f*2**(-.45/12)/step), int(f*2**(.45/12)/step)+1
            k = lo+int(S[lo:hi].argmax())
            if k in (lo, hi-1) or S[k] < 12*np.median(S[int(lo*.9):int(hi*1.1)]):
                continue
            l, c, r = np.log(S[k-1:k+2]+1e-12)
            got.setdefault((int(n['pitch']), h), []).append(1200*np.log2((k+.5*(l-r)/(l-2*c+r))*step/f))
    keys = {k: (np.median(v), len(v), 1.48*np.median(abs(np.array(v)-np.median(v)))) for k, v in got.items() if len(v) >= 2}
    # Fundamentals first; where they are never alone, the octave above them speaks for the string.
    gap = np.median([keys[p, 2][0]-keys[p, 1][0] for p, h in keys if h == 1 and (p, 2) in keys] or [0])
    first = {p: (v[0]-(gap if h == 2 else 0), v[1]) for (p, h), v in sorted(keys.items(), key=lambda kv: -kv[0][1]) if h < 3}
    if len(first) < 12:
        return None
    p = np.array(sorted(first)); c = np.array([first[k][0] for k in p]); w = np.sqrt([first[k][1] for k in p])
    curve = np.polyval(np.polyfit(p-60., c, 2, w=np.minimum(w, 5)), p-60.)        # stretched octaves are part of a good tuning
    rest = c-curve
    return dict(keys=len(p), scatter=float(1.48*np.median(abs(rest-np.median(rest)))), worst=float(np.quantile(abs(rest), .9)))


def decays(x, rate, times):
    """The recording's own silences: wherever nothing new sounds for a while, how fast each band dies away. Seconds for 60 dB.

    Strings held by the pedal fall more slowly than most rooms, so the quickest of the clean decays say most about the room."""
    out = {}
    hop = rate//100
    first, last = times.min(), times.max()
    for f in (250, 500, 1000, 2000, 4000):
        y = signal.sosfiltfilt(signal.butter(3, [f/2**.5, f*2**.5], 'band', fs=rate, output='sos'), x)
        e = db(ndimage.uniform_filter1d(y[:len(y)//hop*hop].reshape(-1, hop).__pow__(2).mean(1), 3))
        inside = e[int(first*100):int(last*100)+300]
        floor = np.quantile(inside, .003)+6
        got, i, n = [], int(first*100), min(len(e), int(last*100)+500)
        while i < n-20:
            if e[i] < max(e[max(0, i-10):i+1].max()-.5, floor+18):
                i += 1; continue
            k, low = i, e[i]
            while k+1 < n and e[k+1] < low+1.2 and e[k+1] > floor:
                k += 1; low = min(low, e[k])
            # Leave out the first moment, which belongs to the direct sound and the dampers.
            top = i+np.argmax(e[i:k+1] < e[i]-5) if (e[i:k+1] < e[i]-5).any() else k
            if k-top >= 18 and e[top]-e[k] >= 12:
                t = np.arange(top, k+1)/100
                c, r = np.polyfit(t, e[top:k+1], 1, full=True)[:2]
                if np.sqrt(r[0]/len(t) if len(r) else 0) < 1.6 and c[0] < -8:
                    got.append((-60/c[0], (k-top)/100, i/100))
                i = k
            i += 1
        out[f] = got
    return out


def returned(D, notes):
    """What is left of a note .06, .15, .27, .47 and .8 seconds after its key came up, with the foot up and with it down.

    With the foot up that is the room and the dampers. The two rows against each other are what a listener calls pedal."""
    t, first = np.unique(notes['event_time'], return_index=True)
    foot = notes['foot'][first]
    own = pedal.signs(D, notes['event_time'].astype('f8'), notes['event_time']+notes['ring'].astype('f8'), notes['pitch'], None, t)[1]
    f, middle = foot[own[:, 0].astype(int)], (own[:, 2] >= 48) & (own[:, 2] <= 84)
    out = []
    for lo, hi in ((0, .35), (.75, 1.01)):
        k = (f >= lo) & (f < hi) & middle
        row = [own[k & (own[:, 5] >= a) & (own[:, 5] < b), 3] for a, b in ((.03, .1), (.1, .2), (.2, .35), (.35, .6), (.6, 1.))]
        out.append([round(float(np.quantile(v, .3)), 1) if len(v) > 15 else None for v in row])
    return out


def measure(path):
    key = listen.identity(path)
    info = json.loads(subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'a:0', '-show_entries', 'stream=codec_name,sample_rate,channels,bit_rate', '-of', 'json', str(path)], capture_output=True, text=True).stdout)['streams'][0]
    rate = 48000
    x = listen.samples(path, rate, 2).astype('f8')
    size, hop = 8192, 4096
    w = np.hanning(size)
    m = min(1500, (x.shape[1]-size)//hop)
    at = np.linspace(0, x.shape[1]-size-1, m).astype(int)
    hz = np.fft.rfftfreq(size, 1/rate)
    L, R = (np.fft.rfft(np.stack([c[a:a+size] for a in at])*w) for c in x)
    E = (abs(L)**2+abs(R)**2)
    loud = db(E.sum(1))
    top = np.quantile(loud, .95)
    play = loud > top-30
    P = E[play].mean(0)
    levels = band_levels(P, hz)
    # The highest pitch that still moves with the music: codecs and old tapes stop earlier.
    fine = db(ndimage.uniform_filter1d(E[loud > top-6].mean(0), 9)); quiet = db(ndimage.uniform_filter1d(E[loud > top-6].mean(0), 9)[hz > 21500].mean()+1e-14)
    reach = hz[np.flatnonzero(fine > max(quiet+6, fine.max()-95))[-1]]
    def pair(lo, hi):
        k = (hz >= lo) & (hz < hi)
        l, r = L[play][:, k], R[play][:, k]
        c = np.real((l*np.conj(r)).sum())/np.sqrt((abs(l)**2).sum()*(abs(r)**2).sum()+1e-20)
        side, mid = (abs(l-r)**2).sum(), (abs(l+r)**2).sum()
        return float(c), float(db(side/(mid+1e-20)))
    wide = {n: pair(*b) for n, b in (('low', (60, 250)), ('middle', (250, 2000)), ('high', (2000, 8000)))}
    cross = np.fft.irfft((L[play]*np.conj(R[play])/(abs(L[play]*np.conj(R[play]))+1e-9))[:, :].mean(0))
    lag = np.concatenate([cross[-96:], cross[:97]]); shift = (int(abs(lag).argmax())-96)/rate*1000
    said = subprocess.run(['ffmpeg', '-nostdin', '-hide_banner', '-i', str(path), '-af', 'ebur128=peak=true', '-f', 'null', '-'], capture_output=True, text=True, errors='replace').stderr
    tail = said[said.rfind('Summary:'):]
    num = lambda k: float(re.search(k+r':\s*(-?[\d.]+|-inf)', tail).group(1))
    # The quietest twentieth of the music, against the loudest, and what they are made of.
    with np.load(hear.OUT/f'{key}.npz') as f:
        notes, meta = f['notes'], json.loads(str(f['meta']))
    within = (at/rate > notes['event_time'].min()) & (at/rate < notes['event_time'].max()) & (loud > -110+db(size))
    low = np.quantile(loud[within], .05); hush = E[within & (loud <= low+1)].mean(0)
    mono16 = listen.samples(path)
    D = pedal.picture(mono16, meta['detune'])
    v = notes['visit'] == np.bincount(notes['visit']).argmax()
    n = notes
    times = np.unique(n['event_time'])
    X = pedal.inputs(D, n['event_time'].astype('f8'), n['event_time']+n['ring'].astype('f8'), n['pitch'], None, times)
    model = pickle.loads(ROOMS.read_bytes())               # written by this script only
    every = np.array([t.predict(np.nan_to_num(X[:1, -HABITS:], nan=-99.))[0] for t in model['trees'].estimators_])
    wet, long = every[:, 0].mean(), np.exp(every[:, 1].mean())
    left = returned(D, n)
    fallen = decays(x.mean(0), rate, n['event_time'])
    quick = {str(f): round(float(np.quantile([g[0] for g in v], .2)), 2) if len(v) >= 5 else None for f, v in fallen.items()}
    # After the last chord there is time to hear the room alone.
    # Attacks: how much of a stroke is hammer, and how clearly it stands out of what is ringing.
    mono = x.mean(0)
    hp = signal.sosfiltfilt(signal.butter(4, 3000, 'high', fs=rate, output='sos'), mono)
    env = np.sqrt(ndimage.uniform_filter1d(mono**2, 240)+1e-14); henv = np.sqrt(ndimage.uniform_filter1d(hp**2, 240)+1e-14)
    ev = np.unique(n['event_time'][(n['sure'] > .5)])
    ev = ev[(ev > .1) & (ev < x.shape[1]/rate-.4)]; k = (ev*rate).astype(int)
    peak = np.array([env[i-960:i+2400].max() for i in k]); hpeak = np.array([henv[i-960:i+2400].max() for i in k])
    before = np.array([env[i-3360:i-1200].mean() for i in k]); after = np.array([henv[i+4800:i+9600].mean() for i in k])
    strong = peak > np.quantile(peak, .5)
    held = (n['ring'] > .9) & (n['pitch'] >= 48) & (n['pitch'] <= 76)
    P1 = listen.partials() > .8
    fall = []
    for r in n[held]:
        t = int(r['event_time']/hear.FRAME); c = int(r['pitch'])-listen.LOW
        if t+95 < len(D):
            q = D[t:t+95, c]; q0 = q[8:18].mean(); q1 = q[70:90].mean()
            if q0-q1 > 0: fall.append((q0-q1)/.67)
    return dict(name=path.stem, who=next((m.get('who') for m in [json.loads((match.OUT/f'{key}.json').read_text('utf8'))]), ''), codec=info['codec_name'], source_rate=int(info['sample_rate']), channels=int(info['channels']), kbps=round(int(info.get('bit_rate', 0))/1000),
                loudness=num('I'), range=num('LRA'), peak=num('Peak'), reach=float(reach), bands={str(f): round(float(v-levels[4]), 1) for f, v in zip(BANDS, levels)}, tilt=float(np.polyfit(np.log2(BANDS[2:7]), levels[2:7], 1)[0]),
                noise=float(low-top), noise_bands={str(f): round(float(v), 1) for f, v in zip(BANDS, band_levels(hush, hz)-levels)}, wide={k: [round(c, 2), round(s, 1)] for k, (c, s) in wide.items()}, shift=round(shift, 2),
                left_foot_up=left[0], left_foot_down=left[1], decay=quick, decays={str(f): len(v) for f, v in fallen.items()}, wet=float(wet), wet_spread=float(np.std(every[:, 0])), long=float(long), long_spread=float(np.exp(np.std(every[:, 1]))), a4=float(440*2**(meta['detune']/12)), tuning=tune(mono, n, meta['detune'], rate),
                hammer=float(np.median(20*np.log10(hpeak[strong]/peak[strong]))), clear=float(np.median(20*np.log10(peak/before))), dry=float(np.median(20*np.log10(hpeak[strong]/after[strong]))), fall=float(np.median(fall)) if len(fall) > 7 else None,
                pedal=pedal.share(n, n['foot']) if 'foot' in n.dtype.names and np.isfinite(n['foot']).any() else None)


def main():
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(6) as pool:
        rows = list(pool.map(measure, sorted(match.AUDIO.glob('*.m4a'))))
    OUT.write_text(json.dumps(rows, indent=1), encoding='utf8')
    print(f"{'':19}{'room dB':>8}{'length s':>9}{'left, foot up/down':>19}{'decay 500/1k/2k/4k':>22}{'reach k':>8}{'tilt':>6}{'63':>6}{'8k':>6}{'noise':>7}{'LUFS':>7}{'LRA':>5}{'corr low/mid/high':>19}{'side':>6}{'A4':>7}{'scatter':>8}{'hammer':>7}{'clear':>6}{'dry':>6}{'fall':>6}{'pedal':>6}")
    for r in rows:
        t = r['tuning']
        print(f"{r['name']:19}{r['wet']:+8.1f}{r['long']:9.2f}{r['left_foot_up'][0] or float('nan'):11.1f} /{r['left_foot_down'][0] or float('nan'):6.1f}  {' '.join(f"{r['decay'][f] or float('nan'):4.1f}" for f in ('500', '1000', '2000', '4000'))} {r['reach']/1000:8.1f}{r['tilt']:6.1f}{r['bands']['63']:6.0f}{r['bands']['8000']:6.0f}{r['noise']:7.0f}{r['loudness']:7.1f}{r['range']:5.1f}{r['wide']['low'][0]:7.2f}{r['wide']['middle'][0]:6.2f}{r['wide']['high'][0]:6.2f}{r['wide']['middle'][1]:6.1f}"
              f"{r['a4']:7.1f}{t['scatter'] if t else float('nan'):8.1f}{r['hammer']:7.1f}{r['clear']:6.1f}{r['dry']:6.1f}{r['fall'] or float('nan'):6.1f}{r['pedal'] or float('nan'):6.2f}")


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf8', errors='replace')
    teach() if '-teach' in sys.argv else main()
