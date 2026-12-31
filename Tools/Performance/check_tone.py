"""Render the instrument with every tone control at both ends, and measure that each does what its name says.

  python check_tone.py [OLD_BIN]    with the folder of an earlier build, also prove that neutral settings sound the same"""
import subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from scipy.io import wavfile
import engine

NAMES = dict(sustain=71, release=72, hammer=73, bright=74, sympathy=75, noise=76, width=77, room=78, reverb=91, distance=79)


def passage(controls=(), soft=False, pedal=None):
    """Chords, a scale, staccato and a long note, in the format of --render."""
    rows = [(0, 0xB1, cc, v) for cc, v in controls]
    if soft:
        rows.append((0, 0xB1, 67, soft))
    t = .3
    for chord in ((48, 55, 64, 72), (41, 60, 65, 69), (43, 59, 62, 67)):
        for p in chord:
            rows += [(t, 0x91, p, 62+p//4), (t+.7, 0x81, p, 0)]
        if pedal is not None:
            rows += [(t+.05, 0xB1, 64, pedal), (t+1.3, 0xB1, 64, 0)]
        t += 1.5
    for i, p in enumerate((60, 62, 64, 65, 67, 69, 71, 72, 74, 76)):
        rows += [(t, 0x91, p, 80), (t+.09, 0x81, p, 0)]
        t += .2
    rows += [(t+.4, 0x91, 60, 100), (t+3.6, 0x81, 60, 0)]
    return sorted(rows, key=lambda r: r[0]), t+.4


def render(rows, host, folder, name):
    ev, wav = Path(folder)/f'{name}.txt', Path(folder)/f'{name}.wav'
    ev.write_text(''.join(f'{t:.6f} {s} {a} {b}\n' for t, s, a, b in rows))
    subprocess.run([str(host), '--render', str(ev), str(wav)], check=True, capture_output=True)
    sr, x = wavfile.read(wav)
    return sr, x.astype('f8')/(2**31 if x.dtype == np.int32 else 2**15)


def measure(sr, x, long):
    db = lambda v: 20*np.log10(np.sqrt(np.mean(v**2))+1e-9)
    at = lambda a, b: x[int(a*sr):int(b*sr)]
    f = np.fft.rfftfreq(len(at(.3, 6)), 1/sr); P = np.abs(np.fft.rfft(at(.3, 6).mean(1)))**2
    mid, side = x.mean(1), (x[:, 0]-x[:, 1])/2
    first = lambda t: db(at(t, t+.02))-db(at(t+.12, t+.3))
    return dict(level=db(at(.3, 6)), treble=10*np.log10(P[f > 2500].sum()/P[(f > 100) & (f < 1000)].sum()), side=db(side)-db(mid), decay=db(at(long+2, long+2.6))-db(at(long+.1, long+.4)),
                after=db(at(1.12, 1.35))-db(at(.5, .9)), tail=db(at(long+4.3, long+5))-db(at(long+.1, long+1)), attack=first(long), ring=db(at(1.5, 1.75))-db(at(.5, .9)), peak=20*np.log10(abs(x).max()+1e-9),
                quiet=db(at(.0, .28)), step=float(abs(np.diff(x, axis=0)).max()))


def main():
    host = engine.HOST
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(6) as pool:
        rows, long = passage()
        jobs = {'neutral': passage(), 'centred': passage([(c, 64) for n, c in NAMES.items() if n != 'reverb'])}
        for n, c in NAMES.items():
            jobs[n+' low'], jobs[n+' high'] = passage([(c, 0 if n == 'reverb' else 1)]), passage([(c, 127)])
        # Damping is hidden by the hall, and sympathetic strings need lifted dampers.
        for v, k in ((1, 'low'), (127, 'high'), (64, 'plain')):
            jobs[f'dry release {k}'] = passage([(72, v), (91, 0)])
            jobs[f'pedalled sympathy {k}'] = passage([(75, v), (91, 0)], pedal=127)
        for v in (127, 80, 0):
            jobs[f'soft {v}'] = passage(soft=v)
        for v in (0, 40, 64, 80, 127):
            jobs[f'pedal {v}'] = passage(pedal=v)
        done = dict(zip(jobs, pool.map(lambda kv: render(kv[1][0], host, tmp, kv[0].replace(' ', '_')), jobs.items())))
        got = {k: measure(*v, long) for k, v in done.items()}
        base = got['neutral']
        print('neutral', {k: round(v, 3) for k, v in base.items()})
        for k, m in got.items():
            print(f'{k:16}', '  '.join(f'{q} {m[q]-base[q]:+.1f}' for q in ('level', 'treble', 'side', 'attack', 'decay', 'after', 'ring', 'tail', 'peak')))
        ok = np.array_equal(done['neutral'][1], done['centred'][1])
        print('centred controls leave the sound untouched:', ok)
        if len(sys.argv) > 1:
            old = render(rows, Path(sys.argv[1])/'PianoHost.exe', tmp, 'old')
            most = abs(old[1][:len(done['neutral'][1])]-done['neutral'][1][:len(old[1])]).max()
            same = len(old[1]) == len(done['neutral'][1]) and most < 5e-7      # the last bit of 24
            print('same as the earlier build:', same, 'largest difference', most)
            ok &= same
        apart = lambda k, plain: 20*np.log10(np.sqrt(np.mean((done[k][1][:len(done[plain][1])]-done[plain][1][:len(done[k][1])])**2))+1e-9)-base['level']
        for k in ('dry release', 'pedalled sympathy'):
            print(k, 'against plain:', {q: round(got[f'{k} {q}']['after']-got[f'{k} plain']['after'], 1) for q in ('low', 'high')}, 'difference signal', [round(apart(f'{k} {q}', f'{k} plain'), 1) for q in ('low', 'high')], 'dB')
        for k, d in (('dry release low', -1), ('dry release high', 1)):
            v = got[k]['after']-got['dry release plain']['after']; ok &= v <= d if d < 0 else v >= d
        ok &= apart('pedalled sympathy high', 'pedalled sympathy plain') > -30
        want = [('bright high', 'treble', 2), ('bright low', 'treble', -2), ('hammer high', 'attack', 1), ('hammer low', 'attack', -1), ('sustain high', 'decay', 2), ('sustain low', 'decay', -3), ('release high', 'after', 1),
                ('width high', 'side', 3), ('width low', 'side', -5), ('room high', 'after', .5), ('reverb high', 'tail', 3), ('reverb low', 'tail', -10), ('distance high', 'tail', 5), ('distance low', 'tail', -5), ('soft 127', 'treble', -3), ('pedal 127', 'ring', 5)]
        for k, q, d in want:
            v = got[k][q]-base[q]
            good = v >= d if d > 0 else v <= d
            ok &= good
            if not good:
                print('WEAK', k, q, round(v, 2), 'wanted', d)
        half = [got[f'pedal {v}']['ring'] for v in (0, 40, 64, 80, 127)]
        print('pedal depth and ring', np.round(half, 1)); ok &= all(b >= a-.2 for a, b in zip(half, half[1:]))
        loud = max(m['step'] for m in got.values()); print('largest step between samples', loud)
        print('PASS' if ok else 'FAIL')
        return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
