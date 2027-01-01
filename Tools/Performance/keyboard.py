"""Plays every key at eight strengths and measures what comes out: level, brightness, pitch, attack, decay and the steps between keys.

  python keyboard.py [OUT.json] [-sound="1 ..."] [-before=EARLIER.json]

Dry and without chance, so the numbers belong to the strings. Uses the engine as bench.py builds it, or the one named by FELT_BENCH."""
import json, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
import bench

RATE, GAP = 48000, 1.6
TOUCH = (12, 28, 44, 60, 76, 92, 108, 124)
KEYS = range(21, 109)


def play(engine, velocity, folder, sound='1'):
    rows = [(0, 0xb0, 112, 127), (0, 0xb0, 91, 0), (0, 0xb0, 78, 0)]
    for i, key in enumerate(KEYS):
        t = .1+i*GAP
        rows += [(t, 0x90, key, velocity), (t+1.2, 0x80, key, 0)]
    path = Path(folder)/f'v{velocity}.txt'
    path.write_text(''.join(f'{t:.6f} {s} {a} {b}\n' for t, s, a, b in rows))
    return engine.render(path, sound)


def db(x):
    return 10*np.log10(np.maximum(x, 1e-14))


def describe(x, key):
    """x: stereo from the strike on."""
    f0 = 440*2**((key-69)/12)
    power = (x**2).mean(0)
    peak = power.max()
    env = np.convolve(power, np.ones(96)/96, 'same')
    first = int(np.argmax(env > env.max()*10**-2)); top = int(np.argmax(env[:RATE//5]))
    def spectrum(a, b):
        part = x[:, int(a*RATE):int(b*RATE)]; w = np.hanning(part.shape[1])
        return (abs(np.fft.rfft(part*w, 4*part.shape[1]))**2).sum(0), np.fft.rfftfreq(4*part.shape[1], 1/RATE)
    early, f = spectrum(0, .06); late, g = spectrum(.25, .9)
    def centre(p, f):
        band = (f > 30) & (f < 16000); return float((p[band]*f[band]).sum()/p[band].sum())
    # Pitch: the strongest of the first partials, each against a stiff string.
    found = []
    for n in range(1, 9):
        at = f0*n*np.sqrt(1+1e-4*n*n) if key > 40 else f0*n*np.sqrt(1+2.5e-4*n*n)
        near = (g > at*.965) & (g < at*1.045)
        if at < 9000 and near.any():
            k = np.flatnonzero(near)[np.argmax(late[near])]; found.append((n, float(g[k]), float(late[k])))
    low = next((q for q in found if q[2] > .02*max(r[2] for r in found)), found[0])
    a, b = db((x[:, int(.15*RATE):int(.25*RATE)]**2).mean()), db((x[:, int(1.0*RATE):int(1.1*RATE)]**2).mean())
    return dict(level=float(db((x[:, :int(.5*RATE)]**2).mean())), early=centre(early, f), late=centre(late, g), first=first/RATE*1000, rise=max(0, top-first)/RATE*1000,
                cents=1200*np.log2(low[1]/low[0]/f0), partial=low[0], fade=float(a-b)/.85, left=float(db((x[0]**2).mean())-db((x[1]**2).mean())))


def measure(sound='1'):
    with tempfile.TemporaryDirectory() as folder, ThreadPoolExecutor(4) as pool:
        def one(v):
            engine = bench.Bench(f'k{v}'); x = play(engine, v, folder, sound); engine.close()
            return [describe(x[:, int((.1+i*GAP)*RATE):int((.1+i*GAP+1.15)*RATE)], k) for i, k in enumerate(KEYS)]
        rows = list(pool.map(one, TOUCH))
    return {name: np.array([[r[name] for r in row] for row in rows]) for name in rows[0][0]}


def report(M):
    """One number for each thing that an ear would notice."""
    L, E = M['level'], np.log2(M['early'])
    step = np.abs(np.diff(L, axis=1)); bright = np.abs(np.diff(E, axis=1))
    loud = np.diff(L, axis=0)
    out = dict(
        range_db=float(np.median(L[-1]-L[0])), softer_when_struck_harder=int((loud < 0).sum()), smallest_step_db=float(loud.min()), largest_step_db=float(loud.max()),
        key_step_db=float(np.sqrt((step**2).mean())), worst_key_step_db=float(step.max()),
        brighter_octaves=float(np.median(E[-1]-E[0])), darker_when_struck_harder=int((np.diff(E, axis=0) < -.02).sum()), key_step_brightness=float(np.sqrt((bright**2).mean())), worst_key_step_brightness=float(bright.max()),
        out_of_tune_cents=float(np.sqrt(np.mean((M['cents'][3]-np.convolve(np.pad(M['cents'][3], 6, 'edge'), np.ones(13)/13, 'valid'))**2))),
        attack_ms=float(np.median(M['rise'])), starts_late_ms=float(np.quantile(M['first'], .95)), fade_step_db=float(np.sqrt((np.diff(M['fade'][3])**2).mean())))
    return {k: round(v, 3) if isinstance(v, float) else v for k, v in out.items()}


if __name__ == '__main__':
    option = {a[1:].split('=', 1)[0]: a.split('=', 1)[1] for a in sys.argv[1:] if a.startswith('-') and '=' in a}
    M = measure(option.get('sound', '1')); R = report(M)
    files = [a for a in sys.argv[1:] if not a.startswith('-')]
    if files:
        Path(files[0]).write_text(json.dumps(dict(report=R, keys=list(KEYS), touch=TOUCH, **{k: np.round(v, 4).tolist() for k, v in M.items()})))
    old = json.loads(Path(option['before']).read_text())['report'] if 'before' in option else {}
    for k, v in R.items():
        print(f'{k:28} {old.get(k, "")!s:>10} {v:>10}')
