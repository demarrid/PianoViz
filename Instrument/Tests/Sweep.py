"""What every control of the sound does, measured: does it move its own measurement, leave loudness alone, and move without clicks?

  python Sweep.py            every control at both ends, sweeps while notes sound, random combinations"""
import random, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from scipy import signal

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'Tools/Performance'))
from bench import Bench                                     # noqa: E402

SR = 48000


def music():
    """Chords with and without the foot, a scale, staccato, one long note, silence."""
    rows, t = [], .5
    for chord, foot in (((48, 55, 64, 72), 0), ((41, 60, 65, 69), 1), ((43, 59, 62, 67), 0), ((36, 52, 67, 84), 1)):
        if foot: rows += [(t+.05, 0xb1, 64, 127), (t+1.4, 0xb1, 64, 0)]
        for p in chord: rows += [(t, 0x91, p, 62+p//4), (t+.7, 0x81, p, 0)]
        t += 1.5
    for p in (60, 62, 64, 65, 67, 69, 71, 72, 74, 76, 79, 84):
        rows += [(t, 0x91, p, 80), (t+.09, 0x81, p, 0)]; t += .2
    long = t+.5
    return sorted(rows+[(long, 0x91, 57, 96), (long+2.5, 0x81, 57, 0)], key=lambda r: r[0]), long


def db(v):
    return float(20*np.log10(np.sqrt(np.mean(np.square(v)))+1e-9))


def loud(x):
    """BS.1770 loudness of everything that is not silence."""
    b, a = [1.53512485958697, -2.69169618940638, 1.19839281085285], [1, -1.69065929318241, .73248077421585]
    c, d = [1, -2, 1], [1, -1.99004745483398, .99007225036621]
    y = signal.lfilter(c, d, signal.lfilter(b, a, x, axis=1), axis=1)
    n = y.shape[1]//4800
    e = (y[:, :n*4800].reshape(2, n, 4800)**2).mean(2).sum(0)
    e = np.convolve(e, np.ones(4)/4, 'valid'); e = e[e > 1e-7]; e = e[e > .1*e.mean()]
    return float(-.691+10*np.log10(e.mean()))


def band(x, lo, hi):
    return signal.sosfilt(signal.butter(4, [lo, min(hi, 23000)], 'band', fs=SR, output='sos'), x, axis=1)


def measure(x, long):
    at = lambda a, b: x[:, int(a*SR):int(b*SR)]
    play = at(.5, long+2.5)
    corr = lambda y: float((y[0]*y[1]).sum()/np.sqrt((y[0]**2).sum()*(y[1]**2).sum()+1e-12))
    mid = band(x, 400, 3000)
    cut = lambda a, b: db(mid[:, int(a*SR):int(b*SR)])
    end = long+2.5
    env = np.array([cut(end+.1*k, end+.1*k+.1) for k in range(38)])
    k = np.flatnonzero((env < env[0]-25) | (env < -75)); k = max(4, k[0] if len(k) else 37)
    return dict(loudness=loud(x), treble=db(band(play, 3000, 9000))-db(band(play, 200, 1500)), low=db(band(play, 40, 120))-db(band(play, 200, 1500)), top=db(band(play, 9000, 16000))-db(band(play, 200, 1500)),
                attack=cut(long, long+.02)-cut(long+.15, long+.4), ring=cut(long+1.9, long+2.4)-cut(long+.1, long+.4), release=cut(1.24, 1.4)-cut(.7, 1.1), tail=cut(end+.9, end+1.3)-cut(end-.5, end-.1),
                fall=float(-60/np.polyfit(np.arange(1, k)/10, env[1:k], 1)[0]) if k > 2 else 0., stereo=corr(play), stereo_low=corr(band(play, 80, 400)), quiet=db(at(0, .45)), end=db(at(end+3.3, end+3.9)), peak=float(20*np.log10(abs(x).max()+1e-9)))


# Control, its two ends, what it must move, and by how much from the lower to the higher end.
WANT = [('age', 0, 1, 'ring', -3), ('hammers', -1, 1, 'treble', 2), ('singing', -1, 1, 'ring', 5), ('dampers', -1, 1, 'release', 3), ('brightness', -1, 1, 'treble', 8),
        ('lid', 0, 2/3, 'treble', 4), ('room', 0, 1, 'tail', 15), ('size', -1, 1, None, 0), ('length', -1, 1, 'tail', 8), ('level', -36, 18, 'tail', 20), ('tone', -1, 1, 'treble', .5), ('warmth', 0, 1, 'low', .2),
        ('distance', .6, 30, 'tail', 8), ('side', 0, 180, 'treble', -2), ('height', .8, 8, None, 0), ('spacing', .17, 3, 'stereo_low', -.1), ('width', -1, 1, 'stereo', -.3), ('bass', -18, 12, 'low', 8), ('air', -24, 12, 'top', 12),
        ('era', 0, 1, 'treble', -3), ('noise', 0, 1, 'end', 25), ('drive', 0, 1, None, 0), ('narrow', 0, 1, 'top', -20), ('mono', 0, 1, 'stereo', .1), ('levelling', 0, 1, 'ring', 5),
        ('uneven', 0, 1, None, 0), ('drift', 0, 1, None, 0), ('strings', 0, 1, None, 0), ('resonance', -1, 1, None, 0), ('action', 0, 1, None, 0), ('flutter', 0, 1, None, 0), ('a4', 415, 466, None, 0)]
RANGE = {n: (lo, hi) for n, lo, hi, *_ in WANT}; RANGE['lid'] = (0, 1)


def clicks(x, still):
    """Sudden energy above 9 kHz that the unmoved sounds at either end do not have, in decibels over their loudest."""
    hard = lambda y: np.sqrt((band(y, 9000, 20000)**2).sum(0).reshape(-1, 48).mean(1))
    n = x.shape[1]//48*48
    return float(20*np.log10(max(hard(x[:, :n]).max(), 1e-7)/max(1e-6, *(hard(s[:, :n]).max() for s in still))))


def main():
    rows, long = music()
    tmp = Path(tempfile.mkdtemp(prefix='felt-sweep-'))
    write = lambda r, n: ((tmp/n).write_text(''.join(f'{t:.6f} {s} {a} {b}\n' for t, s, a, b in r)), tmp/n)[1]
    plain = write(rows, 'music.txt')
    # Held notes with no attacks to hide behind: whatever clicks here is the control.
    hold = write([(.2, 0x91, p, 80) for p in (36, 48, 55, 60, 64)]+[(7, 0x81, p, 0) for p in (36, 48, 55, 60, 64)], 'hold.txt')
    r = random.Random(4)
    wild = ['1 '+' '.join(f'{n}={r.uniform(*q):.4g}' for n, q in RANGE.items() if r.random() < .6) for _ in range(36)]
    jobs = {'neutral': '1'}
    for n, lo, hi, *_ in WANT:
        with_room = ' level=18' if n in ('tone', 'warmth') else ''         # the colour of a room needs a room
        jobs[n, 0], jobs[n, 1] = f'1{with_room} {n}={lo}', f'1{with_room} {n}={hi}'
    for i, s in enumerate(wild): jobs['wild', i] = s
    got, limited, moved = {}, {}, {}
    queue = list(jobs.items()); sweeps = list(RANGE)
    def work(k):
        b = Bench(f'sweep{k}')
        while queue:
            try: name, s = queue.pop()
            except IndexError: break
            x = b.render(plain, s); got[name] = measure(x, long) | dict(fine=bool(np.isfinite(x).all())); limited[name] = b.limited
        while sweeps:
            try: n = sweeps.pop()
            except IndexError: break
            lo, hi = RANGE[n]
            ends = [b.render(hold, f'1 {n}={v}') for v in (lo, hi)]
            moved[n] = clicks(b.render(hold, f'~{n} {lo} {hi}'), ends)
        b.close()
    with ThreadPoolExecutor(8) as pool: list(pool.map(work, range(8)))
    base, bad = got['neutral'], 0
    print('neutral', {k: round(v, 2) for k, v in base.items()}, 'limiter', limited['neutral'])
    print(f"{'control':12}{'wanted':>12}{'moves':>8}  loudness low/high  limiter  clicks dB   other large moves")
    for n, lo, hi, what, least in WANT:
        a, b = got[n, 0], got[n, 1]
        d = b[what]-a[what] if what else 0
        ok = (d >= least if least > 0 else d <= least) if what else any(abs(b[k]-a[k]) > .4 for k in a if k != 'fine') or n in ('drift', 'uneven', 'a4', 'flutter', 'drive')
        even = max(abs(q['loudness']-base['loudness']) for q in (a, b)); quiet = moved[n] < 3
        bad += (not ok)+(even > 4)+(not quiet)
        print(f"{n:12}{what or '':>12}{d:8.1f}  {a['loudness']-base['loudness']:+5.1f} {b['loudness']-base['loudness']:+5.1f}      {max(limited[n, 0], limited[n, 1]):.2f} {moved[n]:9.1f}     {' '.join(f'{k} {b[k]-a[k]:+.1f}' for k in ('treble', 'attack', 'ring', 'release', 'tail', 'fall', 'stereo', 'stereo_low', 'end') if k != what and abs(b[k]-a[k]) > (.15 if 'stereo' in k else 2))}"
              +('' if ok else '   WEAK')+('' if even <= 4 else '   UNEVEN')+('' if quiet else '   CLICKS'))
    w = [got['wild', i] for i in range(len(wild))]
    peak, span = max(q['peak'] for q in w), [q['loudness']-base['loudness'] for q in w]
    stable = all(q['fine'] and q['end'] < -20 for q in w); bad += (not stable)+(peak > -.9)
    print(f"{len(w)} random combinations: loudness {min(span):+.1f} to {max(span):+.1f}, highest peak {peak:.1f} dBFS, limiter at work in up to {max(limited['wild', i] for i in range(len(w))):.0%} of blocks, {'stable' if stable else 'UNSTABLE'}")
    print('PASS' if not bad else f'{bad} PROBLEMS')
    return bad > 0


if __name__ == '__main__':
    sys.exit(main())
