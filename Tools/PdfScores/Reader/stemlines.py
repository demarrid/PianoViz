"""Stems and beams read from the ink.

A head's stem says which chord it belongs to and which way its voice points. Thick strokes from tip to tip join stems
under one beam, and counting them beside a stem gives the written value again, independently of the detector."""
from dataclasses import dataclass
import cv2
import numpy as np


@dataclass(eq=False)
class Stem:
    x: float
    top: float
    low: float
    way: int = 0                                     # +1 above its heads, -1 below
    heads: int = 0
    beam: int = -1                                   # number shared by all stems under one beam
    left: int = 0                                    # strokes arriving from the stem before
    right: int = 0                                   # and leaving to the next

    @property
    def tip(self):
        return self.top if self.way > 0 else self.low


def thin(gray, mask, sp, contrast=.15):
    """The ink mask with faint stems put back and beams parted again.

    Next to a beam the paper looks dark on average, so an average hides a grey stem there and fills the gap between
    two beams. Both show against their direct neighbours."""
    paper = float(np.percentile(gray[::7, ::7], 90))
    wide, tall = (max(3, int(q*sp)) | 1 for q in (.45, .45))
    stroke = cv2.morphologyEx(gray, cv2.MORPH_BLACKHAT, np.ones((1, wide), np.uint8)) > contrast*paper
    gap = cv2.morphologyEx(gray, cv2.MORPH_TOPHAT, np.ones((tall, 1), np.uint8)) > contrast*paper
    return (((mask > 0) & ~gap) | stroke).astype(np.uint8)


def lines(mask, sp, edges, mend=False):
    """Thin upright strokes at least a space and a bit tall, bar lines left out."""
    m = (mask > 0).astype(np.uint8)
    slack = cv2.dilate(m, np.ones((1, 3), np.uint8))
    if mend:
        slack = cv2.morphologyEx(slack, cv2.MORPH_CLOSE, np.ones((max(3, int(.3*sp)) | 1, 1), np.uint8))
    tall = cv2.morphologyEx(slack, cv2.MORPH_OPEN, np.ones((max(3, int(1.9*sp)), 1), np.uint8))
    wide = cv2.morphologyEx(tall, cv2.MORPH_OPEN, np.ones((1, max(5, int(.5*sp)+3)), np.uint8))
    n, _, stat, centre = cv2.connectedComponentsWithStats(tall & ~wide & 1, connectivity=8)
    out = []
    for k in range(1, n):
        l, t, w, h, _ = stat[k]
        if h < 1.1*sp or w > .8*sp:
            continue
        x = float(centre[k][0])
        if any(abs(x-e) < .45*sp and y0-sp < t+h/2 < y1+sp and h > 3.3*sp for e, y0, y1 in edges):
            continue
        out.append(Stem(x, t, t+h))
    return out


def lengthen(m, s, sp):
    """Follow a worn stem over short gaps to its beam. A bare staff line is too thin to be its continuation."""
    y, most = int(s.tip), 3.5*sp
    side = slice(max(0, int(s.x)-1), int(s.x)+3)
    while 0 < y < m.shape[0]-1 and abs(y-s.tip) < most and m[y-s.way, side].any():
        y -= s.way
    while abs(y-s.tip) < most:
        reach = np.arange(1, int(1.1*sp))
        rows = np.round(y-reach*s.way).astype(int)
        rows = rows[(rows >= 0) & (rows < m.shape[0])]
        ink = m[rows, side].any(1)
        on = np.flatnonzero(ink)
        if not len(on) or on[0] > .5*sp:
            break
        off = np.flatnonzero(~ink[on[0]:])
        run = off[0] if len(off) else len(ink)-on[0]
        if run < .27*sp:
            break
        y -= s.way*int(on[0]+run)
    if s.way > 0:
        s.top = int(y)
    else:
        s.low = int(y)


def attach(mask, page, gray=None, reserve=()):
    """Set head.line for every head that hangs on a stroke. Heads on one stroke share the object."""
    all_heads = [*page.heads, *reserve]
    for h in all_heads:
        h.line = None
        h.core = 1.
    if not page.systems:
        return page
    sp = float(np.median([s.space for y in page.systems for s in y.staves]))
    edges = [(b, min(s.mid() for s in y.staves)-3*sp, max(s.mid() for s in y.staves)+3*sp) for y in page.systems for b in y.bars]
    core = mask > 0
    if gray is not None:
        mask = thin(gray, mask, sp)
    strokes = lines(mask, sp, edges)
    signs = [d['xyxy'] for d in page.dets if d['cls'].startswith(('accid_', 'keySig')) and d['conf'] > .3]
    n = len(strokes)
    strokes += [s for s in lines(mask, sp, edges, True) if not any(abs(s.x-o.x) < .4*sp and s.top < o.low and o.top < s.low for o in strokes)]
    broken = {id(s) for s in strokes[n:]}
    strokes = [s for s in strokes if not any(l-1 <= s.x <= r+1 and t-.4*sp <= s.top and s.low <= b+.4*sp for l, t, r, b in signs)]
    if not strokes:
        return page
    X = np.array([s.x for s in strokes]); T = np.array([s.top for s in strokes]); B = np.array([s.low for s in strokes])
    m = mask > 0

    def solid(x, a, b):
        """Whether ink runs down column x between two heights."""
        a, b = int(max(0, min(a, b))), int(max(a, b))
        if b-a < 3:
            return 1.
        c = m[a:b, max(0, int(x)-2):int(x)+3]
        return float(c.any(1).mean()) if c.size else 0.
    size = sp
    found, spare = {}, {}
    for h in all_heads:
        if h.kind in ('whole', 'breve'):
            continue
        l, t, r, b = h.box
        # A box drawn around several heads, with this one measured inside it. A faint box that also holds a grace note is
        # the chord beside it seen badly, and keeps that chord's stem.
        if getattr(h, 'look', 0) or r-l > 1.8*h.w and not any(o.grace and l < o.x < r and abs(o.y-h.y) < 1.6*size for o in all_heads):
            l, r = h.x-h.w/2, h.x+h.w/2
        unit = size*(.7 if h.grace else 1)
        near = []
        for side, edge in ((1, r), (-1, l)):
            for k in np.flatnonzero((np.abs(X-edge) < .38*unit) & (T < h.y+7*unit) & (B > h.y-7*unit)):
                above, below = h.y-T[k], B[k]-h.y                   # how far the stroke reaches either way
                gap = max(0., T[k]-h.y, h.y-B[k])                   # the thin part may begin beyond the chord
                if gap > .4*unit and solid(X[k], h.y, T[k] if T[k] > h.y else B[k]) < .85:
                    continue
                if max(above, below) < 1.6*unit:
                    continue
                usual = side == (1 if above > below else -1)
                near.append(((id(strokes[k]) in broken)*(9. if usual else 99.)+gap/unit*.15+abs(X[k]-edge)/unit+(0 if usual else .35), k))
        near = [q for q in near if q[0] < 90]
        if near:
            k = min(near)[1]
            h.line = strokes[k]
            target = spare if h in reserve else found
            target.setdefault(k, []).append(h)
    # A faint head can hang on an established stem, but only confirmed heads decide its direction.
    for k, hs in spare.items():
        found.setdefault(k, hs)
    for k, hs in found.items():
        s = strokes[k]
        way = 1 if min(h.y for h in hs)-s.top >= s.low-max(h.y for h in hs) else -1
        proper = [h for h in hs if (s.x-h.x)*way > 0]
        for h in [h for h in hs if h not in proper]:             # only a second goes to the far side of its stem
            if proper and not any(abs(abs(h.y-o.y)-size/2) < .3*size for o in proper):
                h.line = None
                hs.remove(h)
        up, down = min(h.y for h in hs)-s.top, s.low-max(h.y for h in hs)
        s.way = 1 if up >= down else -1
        s.heads = len(hs)
        lengthen(m, s, sp)
    for h in all_heads:
        w, q = max(1., .24*h.w), max(1., .2*h.h)
        c = core[int(h.y-q):int(h.y+q)+1, int(h.x-w):int(h.x+w)+1]
        h.core = float(c.mean()) if c.size else 1.
    for i in range(len(page.systems)):
        used = {id(h.line): h.line for h in page.heads if h.system == i and h.line and not h.grace}
        beams(m, sorted(used.values(), key=lambda s: s.x), sp, i*1000, page.systems[i].staves)
    return page


def runs(column, sp, least=.22):
    """Strokes stacked closely from the outer edge inwards. A head or a staff line further in is not one of them."""
    edge = np.flatnonzero(np.diff(np.concatenate([[0], column.astype(np.int8), [0]])))
    n, last = 0, None
    for a, b in zip(edge[::2], edge[1::2]):
        size = (b-a)/sp
        if size < least:
            continue
        if last is not None and (a-last)/sp > .48 or last is None and a/sp > 1.1:
            break
        if size > 1.9:                                   # a blot
            break
        n += 1 if size <= .85 else 2                      # two strokes run together
        last = b
    return n


def beams(m, stems, sp, first, staves=()):
    """Join neighbouring stems whose tips are connected by a thick stroke, and count the strokes on either side."""
    tall, wide = m.shape
    root = list(range(len(stems)))

    def find(k):
        while root[k] != k:
            k = root[k]
        return k

    def joined(a, b):
        n = max(4, int((b.x-a.x)/2))
        x = np.linspace(a.x+.15*sp, b.x-.15*sp, n)
        best = 0.
        for o in (.12, .25, .4):
            y0, y1 = a.tip+o*sp*a.way, b.tip+o*sp*b.way
            y = np.linspace(y0, y1, n)
            u, v = np.clip(x.astype(int), 0, wide-1), np.clip(np.round(y).astype(int), 0, tall-1)
            reach = max(1, int(.13*sp))
            thick = m[v, u] & (m[np.clip(v-reach, 0, tall-1), u] | m[np.clip(v+reach, 0, tall-1), u])
            best = max(best, float(thick.mean()))
        return best > .93

    def on_line(a, b):
        """Both stems end on one staff line and nothing as thick as a beam runs between them."""
        for s in staves:
            for k in (-4, -2, 0, 2, 4):
                if abs(s.y(a.x, k)-a.tip) < .7*sp and abs(s.y(b.x, k)-b.tip) < .7*sp:
                    return not any(strokes(a, b, at, .33) for at in (.3, .5, .7))
        return False

    def strokes(a, b, at, least=.22):
        """Beam strokes crossed when walking from the outer edge towards the heads, at a share of the way."""
        n = []
        for d in (-.12, 0, .12):
            x = a.x+at*(b.x-a.x)+d*sp
            y = a.tip+(b.tip-a.tip)*(x-a.x)/(b.x-a.x)
            if a.way == b.way:
                lo, hi = (y-.45*sp, y+3.1*sp) if a.way > 0 else (y-3.1*sp, y+.45*sp)
            else:
                lo, hi = y-1.8*sp, y+1.8*sp
            u = int(np.clip(x, 0, wide-1))
            c = m[int(max(0, lo)):int(max(0, hi)), u]
            n.append(runs(c[::-1] if a.way == b.way == -1 else c, sp, least))
        return int(np.median(n))
    for i, a in enumerate(stems):
        for j in range(i+1, len(stems)):
            b = stems[j]
            dx = b.x-a.x
            if dx > 15*sp:
                break
            if dx < .7*sp or abs(b.tip-a.tip) > .75*dx+.6*sp:
                continue
            if joined(a, b):
                if on_line(a, b):
                    break
                root[find(j)] = find(i)
                near = min(.4, .55*sp/dx)
                a.right = max(1, strokes(a, b, near))
                b.left = max(1, strokes(a, b, 1-near))
                a.across = max(1, strokes(a, b, .5))
                break
    size = {}
    for k in range(len(stems)):
        size[find(k)] = size.get(find(k), 0)+1
    for k, s in enumerate(stems):
        if size[find(k)] > 1:
            s.beam = first+find(k)
