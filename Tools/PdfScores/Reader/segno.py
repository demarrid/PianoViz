"""The segno, which the detector often passes over in old print. segno.npz holds a small network for one shape at a time."""
from pathlib import Path
import cv2
import numpy as np
import sweep

SIDE = 32
_net = {}


def view(part):
    """A shape as the network sees it: in a square, without its size, a little soft."""
    h, w = part.shape
    k = (SIDE-4)/max(h, w)
    a = cv2.resize(part.astype(np.float32), (max(1, round(w*k)), max(1, round(h*k))), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_LINEAR)
    out = np.zeros((SIDE, SIDE), np.float32)
    t, l = (SIDE-a.shape[0])//2, (SIDE-a.shape[1])//2
    out[t:t+a.shape[0], l:l+a.shape[1]] = a
    return cv2.GaussianBlur(out, (0, 0), .8)


def shapes(m, page, reach=(-2.6, 2.8)):
    """[(box, line of music, bar line, picture)] of shapes of the right size that stand alone over or under a bar line."""
    staves = [s for sy in page.systems for s in sy.staves]
    if not staves:
        return []
    sp = float(np.median([s.space for s in staves]))
    clear = sweep.bare(m, staves, sp).astype(np.uint8)
    out = []
    for grow in (0, .17, .3):                                # its two dots may stand free
        n = max(1, round(2*grow*sp))
        joined = cv2.dilate(clear, np.ones((n, n), np.uint8)) if n > 1 else clear
        count, label, stat, _ = cv2.connectedComponentsWithStats(joined, connectivity=8)
        for k in np.nonzero((stat[:, 3] > 1.5*sp) & (stat[:, 3] < 4.4*sp) & (stat[:, 2] > .7*sp) & (stat[:, 2] < 4.2*sp))[0]:
            l, t, w, h, _ = stat[k]
            if k == 0:
                continue
            part = clear[t:t+h, l:l+w]*(label[t:t+h, l:l+w] == k)
            ys, xs = np.nonzero(part)
            if not len(ys):
                continue
            l, t, part = l+xs.min(), t+ys.min(), part[ys.min():ys.max()+1, xs.min():xs.max()+1]
            h, w = part.shape
            if not 1.5*sp < h < 4*sp or not .4 < w/h < 1.35 or not .15 < part.mean() < .75:
                continue
            # letters and figures have others of their height beside them
            m0, m1 = max(0, int(l-.8*sp)), int(l+w+.8*sp)
            beside = clear[t:t+h, m0:m1].copy()
            beside[:, max(0, l-m0-1):l-m0+w+1] = 0
            if reach and beside.any(1).mean() > .5:
                continue
            x, y = l+w/2, t+h/2
            for i, sy in enumerate(page.systems):
                a, b = sy.staves[0], sy.staves[-1]
                if not (a.y(x, 4)-9*sp < y < b.y(x, -4)+7*sp) or any(abs(s.pos(x, y)) < 4 for s in sy.staves):
                    continue
                j = min(range(len(sy.bars)), key=lambda j: abs(sy.bars[j]-x))
                first = j == 0 and 0 < x-sy.bars[0] < 9*sp    # on the first bar of a line it stands after the signature
                if not reach or first or reach[0]*sp < x-sy.bars[j] < reach[1]*sp:
                    out.append(((float(l), float(t), float(l+w), float(t+h)), i, j, part))
                break
    return out


def like(parts):
    """How sure the network is that each picture is a segno."""
    # The download for players comes without this network until its training prints are cleared. No segno is found then.
    if not parts or not Path(__file__).with_name('segno.npz').exists():
        return np.zeros(len(parts))
    if not _net:
        with np.load(Path(__file__).with_name('segno.npz')) as f:
            _net.update({k: f[k].astype(np.float32) for k in f.files})
    x = np.stack([np.r_[view(p).ravel(), p.shape[1]/p.shape[0]] for p in parts])
    x = (x-_net['mean'])/_net['scale']
    x = np.maximum(0, x@_net['a']+_net['b'])
    x = np.maximum(0, x@_net['c']+_net['d'])
    return 1/(1+np.exp(-np.clip(x@_net['e']+_net['f'], -30, 30))).ravel()


def find(m, page, least=.5):
    """[(box, line of music, bar line, how sure)], one for every place."""
    seen = shapes(m, page)
    rows = sorted(((float(p), *s[:3]) for p, s in zip(like([s[3] for s in seen]), seen) if p > least), key=lambda r: -r[0])
    out = []
    for p, box, i, j in rows:
        if all(min(box[2], o[0][2]) <= max(box[0], o[0][0]) or min(box[3], o[0][3]) <= max(box[1], o[0][1]) for o in out):
            out.append((box, i, j, p))
    return out
