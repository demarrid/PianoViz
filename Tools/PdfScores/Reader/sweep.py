"""Long thin curves followed through the ink.

The detector sees short slurs well and often misses one that spans a bar or more, or that runs over beams. Such a curve
is the one thing on a page that stays thin, keeps going and bends one way all along."""
import numpy as np


_last = [None, None]                                        # the page looked at last, which every finder asks for


def bare(m, staves, sp):
    if _last[0] is not m:
        _last[:] = m, _bare(m, staves, sp)
    return _last[1].copy()


def _bare(m, staves, sp):
    """The ink without its staff lines. A stroke that crosses a line keeps its own part."""
    out = (m > 0).astype(np.uint8)
    h = out.shape[0]
    for s in staves:
        x = np.arange(max(0, int(s.x0)), min(out.shape[1], int(s.x1)+1))
        for k in (-4, -2, 0, 2, 4):
            y = np.array([s.y(v, k) for v in x[::16]])
            y = np.interp(x, x[::16], y)
            reach = max(1, int(round(.14*sp)))
            v = np.clip(np.round(y).astype(int)[None]+np.arange(-reach-1, reach+2)[:, None], 0, h-1)
            box = out[v, x[None]]
            free = (box[0] == 0) & (box[-1] == 0)               # nothing reaches out of the line on either side
            out[v[:, free], np.broadcast_to(x[None], v.shape)[:, free]] = 0
    return out


def follow(m, sp, thick=.42, hole=1.1):
    """[(xs, ys)] of thin strokes that go on from column to column."""
    w = m.shape[1]
    edge = np.diff(np.pad(m, ((1, 1), (0, 0))).astype(np.int8), axis=0)
    y0, x0 = np.nonzero(edge.T == 1)[::-1]
    y1, _ = np.nonzero(edge.T == -1)[::-1]
    size = y1-y0
    ok = size <= thick*sp+1
    x0, mid = x0[ok], ((y0+y1-1)/2)[ok]
    first = np.searchsorted(x0, np.arange(w+1))
    gap = int(hole*sp)
    active, done = [], []                                        # [y, slope, last x, xs, ys]
    for x in range(w):
        runs = mid[first[x]:first[x+1]]
        free = np.ones(len(runs), bool)
        rest = []
        for t in active:
            step = x-t[2]
            guess = t[0]+t[1]*step
            if len(runs):
                k = int(np.searchsorted(runs, guess))
                k = min((j for j in (k-1, k) if 0 <= j < len(runs)), key=lambda j: abs(runs[j]-guess))
                if free[k] and abs(runs[k]-guess) < (.1+.03*min(step, 8))*sp+1:
                    free[k] = False
                    t[3].append(x); t[4].append(runs[k])
                    n = min(len(t[3]), int(.9*sp))
                    back = -n
                    if n > 3:
                        t[1] = float(np.clip((t[4][-1]-t[4][back])/(t[3][-1]-t[3][back]), -2.5, 2.5))
                    t[0], t[2] = runs[k], x
                    rest.append(t)
                    continue
            if step <= min(gap, .5*len(t[3])+1):
                rest.append(t)
            elif len(t[3]) > 2.5*sp:
                done.append((np.array(t[3]), np.array(t[4])))
        for k in np.flatnonzero(free):
            rest.append([runs[k], 0., x, [x], [runs[k]]])
        active = rest
    done += [(np.array(t[3]), np.array(t[4])) for t in active if len(t[3]) > 2.5*sp]
    return done


def arcs(m, staves, sp, least=4.):
    """[(box, left height, right height, bow)] of strokes that bend one way over their whole length."""
    out = []
    for x, y in follow(bare(m, staves, sp), sp):
        long = (x[-1]-x[0])/sp
        if long < least or len(x) < .6*(x[-1]-x[0]):
            continue
        u = (x-x[0])/(x[-1]-x[0])
        a, b = float(np.median(y[:max(2, int(.15*sp))])), float(np.median(y[-max(2, int(.15*sp)):]))
        off = a+(b-a)*u-y                                        # above the straight line is positive
        bow = 1 if np.median(off) > 0 else -1
        rise = float(np.percentile(off*bow, 95))
        if rise < max(.4*sp, .022*long*sp) or np.percentile(off*bow, 4) < -.15*sp:
            continue
        # A curve bends evenly: a polynomial of low degree goes through it.
        fit = np.polyval(np.polyfit(u, y, 4), u)
        bend = np.polyval(np.polyder(np.polyfit(u, y, 3), 2), np.array([.15, .5, .85]))*bow
        if np.percentile(np.abs(fit-y), 92) > .16*sp or bend[1] < 0 or bend.min() < -.35*max(1e-6, bend.max()):
            continue
        out.append(((float(x[0]), float(y.min()), float(x[-1]), float(y.max())), a, b, bow))
    return out


def waves(m, staves, sp):
    """[(left, top, right, bottom)] of upright wavy lines: narrow, tall, and swinging from side to side all the way."""
    import cv2
    clear = bare(m, staves, sp)
    joined = cv2.morphologyEx(clear, cv2.MORPH_CLOSE, np.ones((max(3, int(.42*sp)) | 1, 1), np.uint8))
    n, label, stat, _ = cv2.connectedComponentsWithStats(joined, connectivity=8)
    out = []
    for k in range(1, n):
        l, t, w, h, area = stat[k]
        if h < 2.6*sp or not .3*sp < w < 1.25*sp or h < 3*w:
            continue
        part = label[t:t+h, l:l+w] == k
        rows = part.any(1)
        x = np.where(rows, (part*np.arange(w)).sum(1)/np.maximum(1, part.sum(1)), np.nan)
        x = np.interp(np.arange(h), np.flatnonzero(rows), x[rows])
        long = max(3, int(1.4*sp))
        mean = np.convolve(np.pad(x, long, mode='edge'), np.ones(long)/long, 'same')[long:-long]
        off = x-mean
        swing = float(np.percentile(np.abs(off), 80))/sp
        side = np.sign(np.where(np.abs(off) > .03*sp, off, 0))
        side = side[side != 0]
        turns = int((np.diff(side) != 0).sum())/(h/sp)
        if swing > .06 and 1.1 < turns < 4.2 and part.mean() < .75:
            out.append((float(l), float(t), float(l+w), float(t+h)))
    return out


def vees(m, staves, sp):
    """[(box, whether it points up)] of strong accents: two strokes that meet in a point."""
    import cv2
    clear = bare(m, staves, sp)
    n, label, stat, _ = cv2.connectedComponentsWithStats(clear, connectivity=8)
    out = []
    for k in range(1, n):
        l, t, w, h, area = stat[k]
        if not .6*sp < w < 1.5*sp or not .75*sp < h < 1.7*sp or not .15 < area/(w*h) < .62:
            continue
        part = label[t:t+h, l:l+w] == k
        for up in (True, False):
            q = part if up else part[::-1]                       # look at it with the point at the top
            rows = [np.flatnonzero(r) for r in q]
            if any(len(r) == 0 for r in rows):
                break
            wide = np.array([r[-1]-r[0]+1 for r in rows])/w
            mid = np.array([(r[-1]+r[0])/2 for r in rows])/w
            third = max(1, h//4)
            hole = np.array([1-len(r)/(r[-1]-r[0]+1) for r in rows])
            line = np.polyfit(np.linspace(0, 1, h), wide, 1)
            off = np.abs(np.polyval(line, np.linspace(0, 1, h))-wide).max()
            if wide[:third].mean() < .5 and wide[-third:].mean() > .8 and hole[-third:].mean() > .3 and hole[h//2] > .1 and off < .25 and abs(mid[:third].mean()-.5) < .16:
                out.append(((float(l), float(t), float(l+w), float(t+h)), up))
                break
    return out


_turns = []


def turns(m, staves, sp, least=.8):
    """[(box, name)] of turns, which the detector was never taught. turns.npz holds two engravers' drawings of the sign."""
    import cv2
    from pathlib import Path
    if not Path(__file__).with_name('turns.npz').exists():             # as for the segno
        return []
    if not _turns:
        with np.load(Path(__file__).with_name('turns.npz')) as kept:
            for name, other in (('turn', 'inverted-turn'), ('inverted-turn', 'turn')):
                _turns.append((name, kept[name]))
                _turns.append((other, kept[name][:, ::-1]))
    clear = bare(m, staves, sp)
    n, label, stat, _ = cv2.connectedComponentsWithStats(clear, connectivity=8)
    out = []
    for k in range(1, n):
        l, t, w, h, area = stat[k]
        if not 1.1*sp < w < 2.6*sp or not .5*sp < h < 1.3*sp or w <= 1.35*h or not .15 < area/(w*h) < .65:
            continue
        part = (label[t:t+h, l:l+w] == k).astype(np.float32)
        part = cv2.GaussianBlur(cv2.resize(part, (32, 32), interpolation=cv2.INTER_AREA), (0, 0), 1.6).ravel()
        like, name = max((float(np.corrcoef(part, q.ravel())[0, 1]), name) for name, q in _turns)
        if like > least:
            out.append(((float(l), float(t), float(l+w), float(t+h)), name))
    return out
