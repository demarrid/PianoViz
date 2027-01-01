"""Measures the grand of Felt.bank note by note and writes Instrument/Voicing.h: what evens out neighbouring keys and turns three
recorded strengths into a continuous touch. Like a technician who voices and tunes an instrument, it does not add anything to the notes.

  python voice_bank.py [BANK]        needs numpy"""
import struct, sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
RATE = 32000
EDGES = np.array([40, 180, 360, 720, 1440, 2880, 5760, 14000.])
CENTRE = np.sqrt(EDGES[1:]*EDGES[:-1])
CORNERS = 300., 1100., 3500.                # of the three shelves, as in Piano.h
TURN = .35                                  # how far up the next recording takes over, as in Piano.h
NAMES = 'level bands fade cents start'.split()


def notes(path):
    with open(path, 'rb') as f:
        assert f.read(8) == b'FELTPCM1'
        rate, count = struct.unpack('<II', f.read(8))
        for _ in range(count):
            program, key, layer, _, frames, loop, trim = struct.unpack('<BBBBIIf', f.read(16))
            if program:
                f.seek(frames*4, 1); continue
            yield key, layer, np.frombuffer(f.read(frames*4), '<i2').reshape(-1, 2).T*(trim/32768), frames


db = lambda p: 10*np.log10(np.maximum(p, 1e-12))


def pitch(x, key):
    """Cents against equal temperament, from the partials of a stiff string."""
    f0 = 440*2**((key-69)/12)
    part = x[:, int(.12*RATE):int(1.1*RATE)]
    n = 2**18
    P = (abs(np.fft.rfft(part*np.hanning(part.shape[1]), n))**2).sum(0)
    def peak(f):
        a, b = int(f*2**(-45/1200)*n/RATE), int(f*2**(45/1200)*n/RATE)+2
        if b >= len(P)-2:
            return None
        k = a+int(np.argmax(P[a:b])); l, m, r = np.log(P[k-1:k+2]+1e-20); s = .5*(l-r)/(l-2*m+r)
        return (k+s)*RATE/n, P[k]
    rows = [(h, *q) for h in range(1, 13) if f0*h < 9000 for q in [peak(f0*h*np.sqrt(1+(3e-4 if key < 40 else 1.5e-4 if key < 70 else 4e-4)*h*h))] if q]
    rows = [r for r in rows if r[2] > 1e-4*max(q[2] for q in rows)]
    # f_h = h f sqrt(1 + B h^2): a straight line in h^2.
    h, f, w = (np.array(c) for c in zip(*rows)); y = (f/h)**2; w = w**.25
    A = np.stack([np.ones(len(h)), h*h], 1)
    if len(h) > 2:
        for _ in range(4):
            c = np.linalg.lstsq(A*w[:, None], y*w, rcond=None)[0]; w = w/(1+(abs(y-A@c)/y*400)**2)
        f1 = np.sqrt(max(1, c[0]))*np.sqrt(1+max(0, c[1]/c[0]))
    else:
        f1 = f[0]/h[0]
    return 1200*np.log2(f1/f0)


def measure(key, x):
    part = x[:, :int(.16*RATE)]; P = (abs(np.fft.rfft(part*np.hanning(2*part.shape[1])[part.shape[1]:], 2**14))**2).sum(0); f = np.fft.rfftfreq(2**14, 1/RATE)
    bands = db(np.array([P[(f >= a) & (f < b)].sum() for a, b in zip(EDGES, EDGES[1:])])/P.sum())
    at = lambda a, b: db((x[:, int(a*RATE):int(b*RATE)]**2).mean())
    end = min(1.6, .6*x.shape[1]/RATE)
    env = (x**2).mean(0); env = np.convolve(env, np.ones(32)/32, 'same')
    return dict(level=at(0, .5), bands=bands, fade=(at(.25, .35)-at(end-.1, end))/(end-.3), cents=pitch(x, key), start=np.argmax(env > .05*env.max())/RATE*1000)


def smooth(keys, y, wide):
    """A line through the neighbours of every key, with less say for those that stand out."""
    y = np.asarray(y, float); out = np.zeros_like(y); trust = np.ones(len(keys))
    for _ in range(3):
        for i, k in enumerate(keys):
            w = np.exp(-.5*((keys-k)/wide)**2)*trust
            A = np.stack([np.ones(len(keys)), (keys-k)/wide], 1)
            out[i] = np.linalg.lstsq(A*np.sqrt(w)[:, None], y*np.sqrt(w), rcond=None)[0][0]
        r = y-out; trust = 1/(1+(r/(2.5*np.median(abs(r))+1e-9))**2)
    return out


def shelf(gain, corner, f):
    g = 10**(gain/20); w = f/corner
    return 10*np.log10((1+(g*w)**2)/(1+w*w))


def bend(gains):
    return sum(shelf(g, c, CENTRE) for g, c in zip(gains, CORNERS))


def fit(want, weight):
    """Overall gain and three shelves, in dB, that come closest to a change of the seven bands."""
    best, keep, W = np.zeros(4), np.array([.01, .2, .2, .2]), np.sqrt(weight)
    for _ in range(25):
        now = best[0]+bend(best[1:])
        J = np.stack([np.ones(len(CENTRE))]+[(bend(best[1:]+.1*e)-bend(best[1:]))/.1 for e in np.eye(3)], 1)
        best = best+.7*np.linalg.lstsq(np.vstack([J*W[:, None], np.diag(keep)]), np.r_[(want-now)*W, -keep*best], rcond=None)[0]
    return best[1:]


def main():
    bank = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT/'Instrument/Felt.bank'
    data, frames = {}, {}
    for key, layer, x, n in notes(bank):
        data[key, layer] = measure(key, x); frames[key, layer] = n
    keys = np.array(sorted({k for k, _ in data}))
    M = {name: np.array([[data[k, l][name] for k in keys] for l in range(3)]) for name in NAMES}
    bands = M['bands']
    even = np.stack([[smooth(keys, bands[l, :, b], 6) for b in range(bands.shape[2])] for l in range(3)]).transpose(0, 2, 1)     # layer, key, band
    tune = smooth(keys, np.median(M['cents'], 0), 9)
    level = np.stack([smooth(keys, M['level'][l], 8) for l in range(3)]).mean(0)
    fade = smooth(keys, np.median(M['fade'], 0), 7)
    rows, after = [], bands.copy()
    for i, k in enumerate(keys):
        for l in range(3):
            # A band counts for as much as it is heard. One 45 dB down is mostly noise, and stays as it is.
            weight = 1/(1+10**(-(even[l, i]+32)/10))
            shape = np.clip(fit(.85*(even[l, i]-bands[l, i]), weight), -12, 12)
            after[l, i] += bend(shape)
            g = .95*(level[i]-M['level'][l, i])                    # the shelves change the level too. Piano.h takes that out for every touch
            rows.append([k, l, frames[k, l], np.clip(g, -8, 8), *shape, np.clip(tune[i]-M['cents'][l, i], -15, 15), np.clip(.7*(M['fade'][l, i]-fade[i]), -5, 5), *bands[l, i]])
    # From one recorded strength to the next. The softer one is opened and the stronger one is closed until they meet where one takes over.
    after -= db((10**(after/10)).sum(2, keepdims=True))
    steps = np.zeros((2, 2, 3, len(keys)))                                                       # which step, opened or closed, shelf, key
    for l in range(2):
        for i in range(len(keys)):
            change, weight = after[l+1, i]-after[l, i], 10**(np.maximum(after[l, i], after[l+1, i]-6)/25)
            steps[l, 0, :, i], steps[l, 1, :, i] = fit(TURN*change, weight), fit((TURN-1)*change, weight)
    steps = np.clip(steps, -24, 15)
    out = ['#pragma once', '// Made by Tools/Performance/voice_bank.py from the CC0 notes of the Steinway in Felt.bank. Do not edit.',
           '// What each recording needs to fit its neighbours, and how the colour of a key changes from one recorded strength to the next.',
           'namespace felt {', 'struct Voicing { int key, layer, frames; float gain, shape[3], cents, fade, band[7]; };       // dB, dB at three shelves, cents, dB per second, and the share of seven bands in dB', 'inline const Voicing voicings[] = {']
    out += ['    {%d, %d, %d, %.2ff, {%.2ff, %.2ff, %.2ff}, %.2ff, %.2ff, {%.1ff, %.1ff, %.1ff, %.1ff, %.1ff, %.1ff, %.1ff}},' % tuple(r) for r in rows]
    out += ['};', 'inline const float voicingBands[] = {%s};       // the middle of each, in Hz' % ', '.join(f'{c:.1f}f' for c in CENTRE), '// The three shelves where the softer recording of a step gives way, and where the stronger one takes over.',
            'struct VoicingStep { int key; float open[2][3], close[2][3]; };', 'inline const VoicingStep voicingSteps[] = {']
    three = lambda v: '{%.2ff, %.2ff, %.2ff}' % tuple(v)
    out += ['    {%d, {%s, %s}, {%s, %s}},' % (k, *(three(steps[l, w, :, i]) for w in (0, 1) for l in (0, 1))) for i, k in enumerate(keys)]
    out += ['};', '}', '']
    (ROOT/'Instrument/Voicing.h').write_text('\n'.join(out))
    R = np.array(rows, float)
    for name, c in zip(('gain', 'low', 'middle', 'high', 'cents', 'fade'), range(3, 9)):
        print(f'{name:6} rms {np.sqrt((R[:, c]**2).mean()):.2f}, largest {abs(R[:, c]).max():.2f}')
    print('steps', np.round(steps[:, :, :, ::8], 1).tolist()); print('starts', np.round(np.quantile(M['start'], [0, .5, .9, 1]), 2), 'tuning', np.round(tune[::6], 1))


if __name__ == '__main__':
    main()
