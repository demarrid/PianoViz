"""How alike two sounds are when both play the same notes: a recording, and Felt replaying it.

The central measure is what a listener calls the hall: how full the gaps are. A completely dry Felt with the same notes, loudness and
pedal shows where the strings leave a gap in an octave band. Whatever sounds there in the recording is the room, or a leveller that
lifts it. Because the dry piano already has the pedal in it, pedal cannot be mistaken for hall, or hall for pedal. Used by sounds.py."""
import sys
import numpy as np
from scipy import ndimage, signal
import listen, replay

RATE, HOP, SIZE = 48000, 480, 2048
BANDS = np.array((63, 125, 250, 500, 1000, 2000, 4000, 8000))
MID = slice(2, 6)                                          # 250 Hz to 2 kHz, where a hall is heard best


def db(v):
    return 10*np.log10(np.maximum(v, 1e-13))


_hz = np.fft.rfftfreq(SIZE, 1/RATE)
_edge = [np.searchsorted(_hz, (f/2**.5, f*2**.5)) for f in BANDS]
_win = signal.windows.hann(SIZE).astype('f4')


def bands(x):
    """Energy of left, right and their product in octave bands, 100 times a second. x is (2, n) at 48 kHz."""
    n = 1+(x.shape[1]-SIZE)//HOP
    L, R, X = (np.empty((n, len(BANDS)), 'f8') for _ in range(3))
    for i in range(0, n, 1024):
        k = min(n, i+1024)
        F = [np.fft.rfft(np.lib.stride_tricks.sliding_window_view(c[i*HOP:(k-1)*HOP+SIZE], SIZE)[::HOP]*_win).astype('c8') for c in x]
        for j, (a, b) in enumerate(_edge):
            l, r = F[0][:, a:b], F[1][:, a:b]
            L[i:k, j] = (l.real**2+l.imag**2).sum(1); R[i:k, j] = (r.real**2+r.imag**2).sum(1)
            X[i:k, j] = (l.real*r.real+l.imag*r.imag).sum(1)
    return L, R, X


def depth(E):
    """Decibels below the loudest of the last second and a half, band by band."""
    S = ndimage.uniform_filter1d(E, 3, axis=0)
    return S-ndimage.maximum_filter1d(S, 150, axis=0, origin=74)


def gaps(dry, least=14):
    """Where the strings leave a gap: the dry piano is well below what it just played, and stays there for a while."""
    D = depth(dry)
    low = (D < -least) & (ndimage.maximum_filter1d(dry, 150, axis=0, origin=74) > np.quantile(dry, .6, axis=0)-6)
    return ndimage.binary_erosion(low, np.ones((7, 1), bool))      # a recording is followed to about 10 ms


def fullness(E, gap, dry):
    """How far the gaps are filled, in decibels above the dry piano, per band."""
    D, d = depth(E), depth(dry)
    return np.array([np.median(D[gap[:, j], j])-np.median(d[gap[:, j], j]) if gap[:, j].sum() > 40 else np.nan for j in range(len(BANDS))])


def line_up(E, dry, most=12):
    """Frames by which a recording is later than the replay."""
    a, b = (np.maximum(0, np.diff(ndimage.uniform_filter1d(v[:, 3:7].mean(1), 3), axis=0)) for v in (E, dry))
    n = min(len(a), len(b)); a, b = a[:n]-a[:n].mean(), b[:n]-b[:n].mean()
    c = [np.dot(a[most+k:n-most+k], b[most:n-most]) for k in range(-most, most+1)]
    return int(np.argmax(c))-most



def stops(E, least=.25, drop=12):
    """Moments when nothing new sounds and a band dies away undisturbed: rows of (band, start, end, seconds for 60 dB).

    The strings go first, in about a tenth of a second. What follows is a straight line, and that is the room."""
    S = ndimage.uniform_filter1d(E, 5, axis=0)
    out = []
    for j in range(1, 7):
        s, i, n = S[:, j], 0, len(S)
        while i < n-20:
            k, low = i, s[i]
            while k+1 < n and s[k+1] < low+.7:
                k += 1; low = min(low, s[k])
            if s[i]-s[k] >= drop and k-i >= least*100:
                seg = s[i:k+1]
                a = i+int(np.argmax(seg < seg[0]-1.5)); b = i+int(np.argmax(seg < seg[-1]+3)); c0 = min(a+12, k)
                if b-c0 >= 12:
                    t = np.arange(c0-a, b-a)/100; c = np.polyfit(t, s[c0:b], 1)
                    if c[0] < -5 and np.std(s[c0:b]-np.polyval(c, t)) < 1.3:
                        out.append((j, i, k, -60/c[0]))
                i = k
            i += 1
    return np.array(out, 'f8').reshape(-1, 4)


def middle(v, w, q=.5):
    o = np.argsort(v); c = np.cumsum(w[o])
    return float(v[o][min(len(v)-1, np.searchsorted(c, q*c[-1]))])


def hall(E, lo=2, hi=6):
    """What the ear calls the hall, from the music's own silences: how long it takes to die away.

    Longer falls count more. Strings held by key or foot fall more slowly than a room, so the length is taken from the quicker ones."""
    S = stops(E); S = S[(S[:, 0] >= lo) & (S[:, 0] <= hi)]
    if len(S) < 4:
        return dict(length=np.nan, stops=len(S))
    w = (S[:, 2]-S[:, 1])**1.5
    return dict(length=middle(S[:, 3], w, .35), stops=len(S))


# --- One excerpt against its replay -----------------------------------------------------------------------------------

DELAYS = ((.03, .1), (.1, .2), (.2, .35), (.35, .6), (.6, 1.))
# What is compared, how much of a difference a listener begins to mind, and how much it counts.
GROUPS = dict(spectrum=(3., 1.5), gaps=(4., 1.), falls=(2., 1.), release=(3., 1.), attack=(3., .7), stereo=(.2, 1.), noise=(6., .5), range=(2.5, .7), length=(.3, .7))


class Scene:
    """The notes of an excerpt, so that the recording and every replay are measured at the same places.

    notes: as hear.py wrote them, times counted from the start of the excerpt. dry: the replay without any room, (2, n) at 48 kHz."""
    def __init__(self, notes, dry):
        L, R, _ = bands(dry)
        self.dry = db(L+R)
        self.gap = gaps(self.dry)
        t, first = np.unique(notes['event_time'], return_index=True)
        seconds = len(self.dry)/100
        foot, sure = notes['foot'][first], np.array([notes['sure'][notes['event_time'] == q].max() for q in t])
        gap = np.diff(t, append=t[-1]+1)
        ok = (sure > .4) & (t > .2) & (t < seconds-.5) & (gap > .07)
        self.onsets = (t[ok]*100).round().astype(int); self.room = np.minimum(20, (gap[ok]*100).astype(int))
        # Notes that end with the foot up, and whose pitch nobody else touches for a while.
        P = listen.partials() > .2
        on, off, pitch = notes['event_time'].astype('f8'), notes['event_time'].astype('f8')+notes['ring'], notes['pitch'].astype(int)
        down = lambda s: foot[np.clip(np.searchsorted(t, s, side='right')-1, 0, len(foot)-1)]
        rows = []
        for i in range(len(notes)):
            if not 45 <= pitch[i] <= 88 or off[i] > seconds-1.1 or on[i] < .1 or down(off[i]+.01) > .35:
                continue
            k = pitch[i]-listen.LOW
            near = np.flatnonzero((off > on[i]) & (on < off[i]+1.) & (np.arange(len(on)) != i))
            near = near[P[pitch[near]-listen.LOW][:, max(0, k-1):k+2].any(1)]
            late = min([on[j] if on[j] > off[i] else off[i]-1 for j in near] or [99.])
            for d, (a, b) in enumerate(DELAYS):
                if off[i]+b < late-.03 and down(off[i]+b) <= .35:
                    rows.append((d, k, int(on[i]*100), int((off[i]+a)*100), int((off[i]+b)*100)))
        self.released = np.array(rows, int).reshape(-1, 5)

    def measure(self, x, detune=0., lag=None):
        import pedal
        L, R, X = bands(x)
        n = min(len(L), len(self.dry)); L, R, X = L[:n], R[:n], X[:n]
        E = db(L+R)
        lag = line_up(E, self.dry[:n]) if lag is None else lag
        E = np.roll(E, -lag, axis=0)
        mean = db((L+R).mean(0))
        out = dict(spectrum=mean-mean[MID].mean(), stereo=X.sum(0)/np.sqrt(L.sum(0)*R.sum(0)+1e-20), gaps=fullness(E, self.gap[:n], self.dry[:n])[1:7])
        S = ndimage.uniform_filter1d(E, 3, axis=0)
        loud = S[:-60] > np.quantile(S, .5, axis=0)
        out['falls'] = np.array([[np.quantile((S[:-60]-S[k:len(S)-60+k])[loud[:, j], j], q) for k in (8, 20, 50) for q in (.8, .95)] for j in range(1, 7)]).ravel()
        o, r = self.onsets, self.room
        o, r = o[o+22 < n], r[o+22 < n]
        late = r >= 14
        top = np.stack([E[o+k] for k in range(0, 6)]).max(0)
        out['attack'] = np.concatenate([np.median(top-np.stack([E[np.maximum(0, o-k)] for k in (3, 4, 5)]).mean(0), axis=0)[3:8],
                                        np.median((top-np.stack([E[o+k] for k in (11, 13)]).mean(0))[late], axis=0)[3:8] if late.sum() > 15 else np.full(5, np.nan)])
        hi = np.quantile(E, .95, axis=0)
        out['noise'] = np.quantile(E, .004, axis=0)-hi
        whole = db(ndimage.uniform_filter1d((L+R).sum(1), 40)[20::20])
        out['range'] = np.quantile(whole, .95)-np.quantile(whole, [.05, .25, .5])
        h = hall(E); out['length'] = np.array([np.log(h['length'])])
        small = signal.resample_poly(x.mean(0), 1, 3).astype('f4')
        D = pedal.picture(small, detune); D = np.roll(D, -lag, axis=0)
        left = [[] for _ in DELAYS]
        for d, k, a, b, c in self.released:
            if c < len(D): left[d].append(D[b:c, k].mean()-D[a+2:a+11, k].max())
        out['release'] = np.array([np.median(v) if len(v) > 7 else np.nan for v in left])
        out['lag'] = lag
        return out


def apart(a, b):
    """(total, per group): 1 is a difference a listener begins to mind, everywhere at once."""
    parts = {}
    for k, (fine, _) in GROUPS.items():
        d = (np.asarray(a[k], float)-np.asarray(b[k], float))/fine
        if k == 'noise': d = np.clip(d, -3, 3)
        d = d[np.isfinite(d)]
        parts[k] = float(np.sqrt(np.mean(np.minimum(d**2, 25)))) if len(d) else np.nan
    w = {k: GROUPS[k][1] for k in parts if np.isfinite(parts[k])}
    return float(np.sqrt(sum(w[k]*parts[k]**2 for k in w)/sum(w.values()))), parts
