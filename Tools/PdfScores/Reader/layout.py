"""Where things are on a page: staves with their exact line positions, systems and bars.

Geometry only. The symbols come from the detector, the lines and strokes from the ink.
"""
from dataclasses import dataclass, field
import math
import numpy as np, cv2
from numba import njit

def ink_of(gray):
    """Ink mask that survives tinted paper and shading: darker than the paper around it."""
    g = gray.astype(np.float32); r = max(8, g.shape[0] // 60)
    mean = cv2.boxFilter(g, -1, (2 * r + 1, 2 * r + 1), borderType=cv2.BORDER_REFLECT_101)
    paper = float(np.percentile(gray[::7, ::7], 90))
    return (g < np.minimum(mean * .86, paper * .9)).astype(np.uint8)

class Ink:
    """Row and column sums of the ink mask, for quick 'how black is this stretch' questions."""
    def __init__(self, gray):
        self.gray = gray; self.m = ink_of(gray); self.h, self.w = self.m.shape
        self.row = np.zeros((self.h, self.w + 1), np.int32); np.cumsum(self.m, 1, out=self.row[:, 1:])
        self.col = np.zeros((self.h + 1, self.w), np.int32); np.cumsum(self.m, 0, out=self.col[1:])
    def across(self, y, x0, x1):
        y, x0, x1 = int(round(y)), max(0, int(round(x0))), min(self.w, int(round(x1)))
        return (self.row[y, x1] - self.row[y, x0]) / (x1 - x0) if 0 <= y < self.h and x1 > x0 else 0.
    def down(self, x, y0, y1):
        x, y0, y1 = int(round(x)), max(0, int(round(y0))), min(self.h, int(round(y1)))
        return (self.col[y1, x] - self.col[y0, x]) / (y1 - y0) if 0 <= x < self.w and y1 > y0 else 0.
    def stroke(self, x, y0, y1, reach=2):
        """The best vertical coverage near x, following a slight lean."""
        return max(self.down(x + d, y0, y1) for d in range(-reach, reach + 1))

    def leaning(self, x0, y0, x1, y1, parts=12):
        """How much of a straight line between two points is inked, give or take a pixel."""
        y = np.linspace(y0, y1, parts + 1); x = np.linspace(x0, x1, 2 * parts + 1)[1::2]
        return float(np.mean([self.stroke(u, a, b, max(1, int(abs(x1 - x0) / parts / 2) + 1)) for u, a, b in zip(x, y, y[1:])]))

@njit(cache=True)
def _comb(row, x0, x1, top, sp, h):
    """Ink on five lines less ink between them, for one window."""
    on = 0.; off = 0.; n = x1 - x0
    for k in range(5):
        y = int(top + k * sp + .5); b = 0
        for d in (-1, 0, 1):
            if 0 <= y + d < h: b = max(b, row[y+d, x1] - row[y+d, x0])
        on += b
    for k in range(4):
        y = int(top + (k + .5) * sp + .5)
        if 0 <= y < h: off += row[y, x1] - row[y, x0]
    return on / (5 * n) - .5 * off / (4 * n)

@njit(cache=True)
def _fit(row, x0, x1, top, sp, dy, ds, h):
    best = -9.; bt = top; bs = sp
    a = -ds
    while a <= ds + 1e-6:
        s = sp + a; d = -dy
        while d <= dy + 1e-6:
            t = top - 2 * a + d; v = _comb(row, x0, x1, t, s, h) - .004 * abs(d) - .01 * abs(a)
            if v > best: best = v; bt = t; bs = s
            d += .5
        a += .125
    return best, bt, bs

@dataclass(eq=False)
class Staff:
    x: np.ndarray                 # sample positions along the staff
    top: np.ndarray; sp: np.ndarray
    system: int = -1; row: int = -1
    quality: float = 0.           # how clearly five lines stand out along it
    grey: float = 0.
    @property
    def x0(self): return float(self.x[0])
    @property
    def x1(self): return float(self.x[-1])
    @property
    def space(self): return float(np.median(self.sp))
    def at(self, x): return float(np.interp(x, self.x, self.top)), float(np.interp(x, self.x, self.sp))
    def pos(self, x, y):
        """Half spaces above the middle line."""
        t, s = self.at(x); return (t + 2 * s - y) / (s / 2)
    def y(self, x, pos): t, s = self.at(x); return t + 2 * s - pos * s / 2
    def mid(self): return float(np.median(self.top + 2 * self.sp))

def trace(ink, box):
    """Follow five lines both ways from a bar the detector outlined."""
    x0, y0, x1, y1 = box; sp = (y1 - y0) / 4
    if sp < 5 or x1 - x0 < 3 * sp: return None
    w = int(3 * sp); c = int((x0 + x1) / 2); best = None
    for cx in {c, int(x0 + w), int(x1 - w), int((x0 + c) / 2), int((x1 + c) / 2)}:
        a, b = max(0, cx - w // 2), min(ink.w - 1, cx + w // 2)
        if b - a < sp: continue
        v = _fit(ink.row, a, b, y0, sp, sp * .8, sp * .12, ink.h)
        if best is None or v[0] > best[0]: best = (*v, cx)
    if best is None or best[0] < .35: return None
    pts = {best[3]: best[1:3]}; step = max(4, int(sp))
    for sign in (1, -1):
        cx, t, s = best[3], best[1], best[2]; lost = 0; slope = 0.
        while True:
            cx += sign * step; a, b = cx - w // 2, cx + w // 2
            if a < 0 or b >= ink.w: a, b = max(0, a), min(ink.w - 1, b)
            if b - a < w * .55 or not 0 <= cx < ink.w: break
            v, nt, ns = _fit(ink.row, a, b, t + slope, s, 2., .25, ink.h)
            if v < .3:
                lost += 1; t += slope
                if lost > 4: break
                continue
            lost = 0; slope = .8 * slope + .2 * (nt - t); t, s = nt, .8 * s + .2 * ns; pts[cx] = (nt, s)
    xs = sorted(pts)
    if len(xs) < 4: return None
    top = np.array([pts[x][0] for x in xs]); sps = np.array([pts[x][1] for x in xs])
    med = lambda v, k: np.array([np.median(v[max(0, i-k):i+k+1]) for i in range(len(v))])
    top, sps = med(top + 2 * sps, 2), med(sps, 6); top = top - 2 * sps
    # where the lines really begin and end
    def edge(x, sign):
        t, s = np.interp(x, xs, top), np.interp(x, xs, sps); last = x; gap = 0
        for k in range(int(3 * s)):
            q = x + sign * k
            if not 0 < q < ink.w - 1: break
            n = sum(any(ink.m[min(ink.h-1, max(0, int(t + i * s + .5 + d))), int(q)] for d in (-1, 0, 1)) for i in range(5))
            if n >= 4: last = q; gap = 0
            else:
                gap += 1
                if gap > s * .4: break
        return last
    a, b = edge(xs[0], -1), edge(xs[-1], 1)
    X = np.array([a] + xs + [b], np.float64); T = np.concatenate([top[:1], top, top[-1:]]); P = np.concatenate([sps[:1], sps, sps[-1:]])
    q = [_comb(ink.row, int(max(0, x - w // 2)), int(min(ink.w - 1, x + w // 2)), float(u), float(v), ink.h) for x, u, v in zip(xs, top, sps)]
    return Staff(X, T, P, quality=float(np.mean(q)))

@njit(cache=True)
def _scan(row, x0, x1, sp, h):
    v = np.zeros(h)
    for y in range(int(h - 4 * sp - 2)):
        for q in range(-1, 2):
            v[y] = max(v[y], _comb(row, x0, x1, float(y), sp * (1 + .02 * q), h))
    return v

@njit(cache=True)
def _periods(m, top):
    """How often a black run and the white run under it add up to each height, thin black runs only."""
    out = np.zeros(top, np.int64); h, w = m.shape
    for x in range(0, w, 2):
        y = 0
        while y < h:
            while y < h and not m[y, x]: y += 1
            a = y
            while y < h and m[y, x]: y += 1
            b = y; q = y
            while q < h and not m[q, x]: q += 1
            if q < h and b > a and 3 * (b - a) < q - b and q - a < top: out[q - a] += 1
    return out

def staff_space(ink):
    # A single line cut from a page is far wider than any page. Its staff is large next to its height.
    c = _periods(ink.m, max(ink.h, int(.7 * ink.w)) // 40).astype(float); c[:6] = 0
    if c.sum() < 200: return None
    s = np.convolve(c, [1, 1, 1], 'same'); k = int(s.argmax()); i = np.arange(max(0, k - 1), min(len(c), k + 2))
    return float((c[i] * i).sum() / c[i].sum())

def find_staves(ink, dets):
    boxes = sorted((d for d in dets if d['cls'] in ('measure', 'mRest_measure') and d['conf'] > .25), key=lambda d: -d['conf'])
    sp0 = staff_space(ink); out = []; size = [(d['xyxy'][3] - d['xyxy'][1]) / 4 for d in boxes if d['cls'] == 'measure' and d['conf'] > .5]
    two = [sp0] if sp0 else []
    if len(size) > 3 and (sp0 is None or abs(sp0 / np.median(size) - 1) > .2): two.append(float(np.median(size)))
    if not two: return []
    sp0 = max(two)
    for d in boxes:
        x0, y0, x1, y1 = d['xyxy']; c = (x0 + x1) / 2
        if any(s.x0 - 2 * sp0 <= c <= s.x1 + 2 * sp0 and abs(s.at(c)[0] + 2 * s.at(c)[1] - (y0 + y1) / 2) < 3 * sp0 for s in out): continue
        if d['cls'] != 'measure' or not .6 * min(two) < (y1 - y0) / 4 < 1.25 * sp0: continue
        s = trace(ink, d['xyxy'])
        # Around a staff that leans, the box is taller than the staff. Its lines are as far apart as on the rest of the page.
        for sp1 in two:
            if s is not None and s.quality < .6 and (y1 - y0) / 4 > 1.06 * sp1:
                o = trace(ink, (x0, (y0 + y1) / 2 - 2 * sp1, x1, (y0 + y1) / 2 + 2 * sp1))
                if o is not None and o.quality > s.quality + .05 and o.x1 - o.x0 > s.x1 - s.x0: s = o
        if s is None or s.x1 - s.x0 < 6 * sp0: continue
        if any(abs(s.mid() - o.mid()) < 3 * sp0 and min(s.x1, o.x1) - max(s.x0, o.x0) > 0 for o in out): continue
        out.append(s)
    # staves the detector outlined nowhere: five lines are visible without it
    more = []
    for sp1 in two:
        for cx in np.linspace(.12, .88, 12) * ink.w:
            a, b = int(cx - 3 * sp1), int(cx + 3 * sp1); v = _scan(ink.row, a, b, sp1, ink.h)
            while True:
                y = int(v.argmax())
                if v[y] < .6: break
                v[max(0, int(y - 3 * sp1)):int(y + 3 * sp1)] = 0
                if any(s.x0 - 2 * sp1 <= cx <= s.x1 + 2 * sp1 and abs(s.at(cx)[0] - y) < 3 * sp1 for s in out + more): continue
                s = trace(ink, (a, y, b, y + 4 * sp1))
                if s is not None and s.x1 - s.x0 > 12 * sp1 and abs(s.space / sp1 - 1) < .12 and s.quality > (.68 if s.x1 - s.x0 > .8 * ink.w else .75): more.append(s)
    for s in sorted(more, key=lambda s: -s.quality * min(1, (s.x1 - s.x0) / 40 / sp0)):
        if not any(abs(s.mid() - o.mid()) < 5.5 * min(s.space, o.space) and min(s.x1, o.x1) - max(s.x0, o.x0) > 0 for o in out): out.append(s)
    # two stretches of one staff
    out.sort(key=lambda s: (s.mid(), s.x0)); merged = []
    for s in out:
        o = next((o for o in merged if abs(o.at(o.x1)[0] - s.at(s.x0)[0]) < sp0 and -sp0 < s.x0 - o.x1 < 8 * sp0 or
                  abs(o.at(o.x0)[0] - s.at(s.x1)[0]) < sp0 and -sp0 < o.x0 - s.x1 < 8 * sp0), None)
        if o:
            a, b = (o, s) if o.x0 < s.x0 else (s, o)
            o.x, o.top, o.sp = np.concatenate([a.x, b.x]), np.concatenate([a.top, b.top]), np.concatenate([a.sp, b.sp])
        else: merged.append(s)
    for s in merged:                                             # how dark this staff is printed
        c = [int(ink.gray[min(ink.h-1, int(round(s.y(x, p)))), int(x)]) for x in s.x[1:-1] for p in (-4, -2, 0, 2, 4)]
        s.grey = float(np.percentile(c, 30))
    return sorted(merged, key=lambda s: s.mid())

@dataclass(eq=False)
class System:
    staves: list; bars: list = field(default_factory=list)       # x of every bar edge, first to last
    marks: list = field(default_factory=list)                    # bar line class at each edge
    ossia: list = field(default_factory=list)

def _joined(ink, a, b, dets):
    """How surely two staves, one above the other, start with a common line or brace, 0 to 1."""
    x = max(a.x0, b.x0); sp = a.space; y0, y1 = a.at(a.x0)[0] + 4 * sp + 2, b.at(b.x0)[0] - 2
    if y1 <= y0 or y1 - y0 > 24 * sp: return 0.
    best = 0.
    for d in np.arange(-1.2 * sp, 1.2 * sp + 1):                  # let the line lean with the page
        n = 8; ys = np.linspace(y0, y1, n + 1); lean = (b.x0 - a.x0) if abs(b.x0 - a.x0) < sp else 0
        c = sorted(ink.stroke(a.x0 + d + lean * (k + .5) / n, ys[k], ys[k+1], 1) for k in range(n)); best = max(best, .5 * c[0] + .5 * c[2])
    for d in dets:
        if d['cls'] in ('grpSym_brace', 'grpSym_bracket') and d['conf'] > .2:
            q = d['xyxy']
            if q[1] < a.mid() and q[3] > b.mid() and q[0] < x + 2 * sp: best = max(best, .5 + .5 * d['conf'])
    return best

def find_systems(ink, staves, dets):
    """The best way to part the staves into systems. Piano systems have two staves, now and then three, hardly ever four or one."""
    n = len(staves)
    if not n: return []
    J = [_joined(ink, a, b, dets) for a, b in zip(staves, staves[1:])]; gap = [b.mid() - a.mid() for a, b in zip(staves, staves[1:])]
    S = [0.] + [-1e9] * n; P = [None] * (n + 1); prior = {1: -2.5, 2: .8, 3: -.2, 4: -1.}
    for i in range(1, n + 1):
        if S[i-1] - 6 * max(.12, staves[i-1].quality - .55) > S[i]: S[i] = S[i-1] - 6 * max(.12, staves[i-1].quality - .55); P[i] = 0        # not a staff at all
        for k in range(1, min(4, i) + 1):
            v = S[i-k] + prior[k] + sum(2 * J[j] - 1 - .04 * max(0, gap[j] / staves[j].space - 14) for j in range(i - k, i - 1))
            if i - k: v -= 1.2 * max(0, J[i-k-1] - .5)                                         # parting two staves that are visibly joined
            if v > S[i]: S[i] = v; P[i] = k
    out, i = [], n
    while i:
        if P[i] == 0: i -= 1; continue
        out.append(System(staves[i-P[i]:i])); i -= P[i]
    out = out[::-1]
    for i, y in enumerate(out):
        for r, s in enumerate(y.staves): s.system, s.row = i, r
    return out

def find_bars(ink, system, dets):
    S = system.staves; sp = S[0].space; x0, x1 = max(s.x0 for s in S), min(s.x1 for s in S); cand = []
    for d in dets:
        if not d['cls'].startswith('barLine') or d['conf'] < .12: continue
        a, b, c, e = d['xyxy']; x = (a + c) / 2
        for s in S:
            t, q = s.at(x)
            if s.x0 - q < x < s.x1 + q and min(e, t + 4 * q) - max(b, t) > 2 * q: cand.append((x, d['conf'], s.row, d['cls']))
    cand.sort(); groups = []
    for c in cand:
        # on a page that leans the line stands apart from itself on the next staff
        if groups and (c[0] - groups[-1][-1][0] < .9 * sp or c[0] - groups[-1][-1][0] < 1.6 * sp and all(c[2] != o[2] for o in groups[-1])): groups[-1].append(c)
        else: groups.append([c])
    edges = []
    for g in groups:
        x = float(np.average([c[0] for c in g], weights=[c[1] for c in g])); hit = {}
        for c in g: hit[c[2]] = max(hit.get(c[2], 0), c[1])
        score = 0.; own = {}                                      # where the line stands on each staff, as it may lean with the page
        for s in S:
            w = [(c[0], c[1]) for c in g if c[2] == s.row]; own[s.row] = float(np.average([v for v, _ in w], weights=[k for _, k in w])) if w else x
        between = [ink.stroke(x, a.at(x)[0] + 4 * a.at(x)[1] + 1, b.at(x)[0] - 1, int(sp * .35)) > .85 or ink.leaning(own[a.row], a.at(x)[0] + 2 * a.at(x)[1], own[b.row], b.at(x)[0] + 2 * b.at(x)[1]) > .85 for a, b in zip(S, S[1:])]
        for s in S:
            t, q = s.at(x); st = max(ink.stroke(v, t + 2, t + 4 * q - 2, int(q * .35)) for v in (x, own[s.row]))
            score += .5 * hit.get(s.row, 0) + .5 * (st > (.75 if min(hit.get(o.row, 0) for o in S) > .95 and between and all(between) else .93))
        score = score / len(S) + (.35 * np.mean(between) if between else 0)
        kind = max(g, key=lambda c: c[1] + (.3 if c[3] != 'barLine_single' else 0))[3]
        if score > .62: edges.append([x, kind, score])
    out = [[x0, 'start', 1]]
    for e in edges:
        if e[0] - out[-1][0] < 2.2 * sp:
            if out[-1][1] == 'start' and e[0] - x0 < 1.2 * sp: continue
            if out[-1][1] != 'start' and (e[0] - out[-1][0] < 1.5 * sp or e[1] != 'barLine_single'): out[-1][1] = e[1] if e[1] != 'barLine_single' else out[-1][1]; continue
        out.append(e)
    if x1 - out[-1][0] > 4 * sp: out.append([x1, 'end', 0])       # an open end is kept only if it holds notes
    system.bars = [e[0] for e in out]; system.marks = [e[1] for e in out]

# A strict source-geometry signature, validated by isolated-corpus replay.
STAFF_ALIAS_CORRECTION = True


def staff_alias(ink, staff):
    """Resolve a one-space trace alias only when five long, independent lines
    replace four lines plus a weak phantom edge. Windows use the local traced
    slope/curvature and original raster; no page rotation or symbol movement.
    """
    if staff.x1-staff.x0 < 16*staff.space or staff.space<6 or staff.quality>=.87:
        return 0
    xs=np.linspace(staff.x0+2*staff.space,staff.x1-2*staff.space,24)
    strength=[]
    for k in range(-1,6):
        scores=[]
        for x in xs:
            top,space=staff.at(x)
            a,b=max(0,x-2*space),min(ink.w-1,x+2*space)
            y=top+k*space
            if not .3*space <= y <= ink.h-1-.3*space or b-a<space:
                scores.append(0.)
            else:
                parts=[]
                for aa,bb in zip(np.linspace(a,b,5)[:-1],np.linspace(a,b,5)[1:]):
                    u,v=staff.at((aa+bb)/2)
                    ys=np.rint(u+k*v+np.arange(-.25*v,.25*v+.1,1)).astype(int)
                    ys=ys[(ys>=0)&(ys<ink.h)]
                    aa,bb=int(round(aa)),int(round(bb))
                    parts.append(float(np.max(ink.row[ys,bb]-ink.row[ys,aa])/(bb-aa)) if ys.size and bb>aa else 0.)
                scores.append(float(np.mean(parts)))
        # A short beam or ledger cannot supply one of five almost continuous
        # tracks in virtually all windows over the staff's width.
        strength.append((float(np.mean(scores)),float(np.quantile(scores,.2))))
    for shift in (-1,1):
        proposed=strength[1+shift:6+shift]
        outgoing=strength[5 if shift<0 else 1]
        incoming=strength[0 if shift<0 else 6]
        if min(q for _,q in proposed)>.85 and incoming[0]>.92 and outgoing[0]<.55 and incoming[0]-outgoing[0]>.4:
            return shift
    return 0


def realign_staff(ink,staff):
    shift=staff_alias(ink,staff)
    if not shift:
        return False
    # Shift the centre only; retain traced endpoints and original page geometry.
    staff.top=staff.top+shift*staff.sp
    # Fit around the new five-line phase; a median suppresses local
    # note/accidental occlusion while adapting warped staff spacing.
    ts=[];ps=[]
    for x,t,sp in zip(staff.x,staff.top,staff.sp):
        a,b=int(max(0,x-1.3*sp)),int(min(ink.w-1,x+1.3*sp))
        if b-a<sp:
            ts.append(t);ps.append(sp);continue
        v,nt,ns=_fit(ink.row,a,b,t,sp,.16*sp,.08*sp,ink.h)
        ts.append(nt if v>.55 else t);ps.append(ns if v>.55 else sp)
    ts,ps=np.array(ts),np.array(ps)
    med=lambda v,k: np.array([np.median(v[max(0,i-k):i+k+1]) for i in range(len(v))])
    centre=med(ts+2*ps,2);staff.sp=med(ps,4);staff.top=centre-2*staff.sp
    return True

def supported_staves(ink, staves, dets):
    """Use notehead ink for shade, and independent evidence for lines inside beams."""
    signals = [[] for s in staves]
    framed = set()
    for d in dets:
        if d['conf'] < .5:
            continue
        l,t,r,b = d['xyxy']
        x,y = (l+r)/2,(t+b)/2
        if d['cls']=='measure':
            for i,s in enumerate(staves):
                if s.x0 <= x <= s.x1 and abs(s.pos(x,y))<2:
                    framed.add(i)
        if d['cls'].startswith('note_'):
            local = [(abs(s.pos(x,y)),i) for i,s in enumerate(staves) if s.x0<=x<=s.x1]
            if not local:
                continue
            distance,i = min(local)
            crop = ink.gray[max(0,int(t)):int(b),max(0,int(l)):int(r)]
            if distance<=6 and crop.size:
                signals[i].append(float(np.percentile(crop,10)))
    tone = [np.median(v) if v else s.grey for s,v in zip(staves,signals)]
    dark = min(tone,default=0.)
    out = []
    for i,s in enumerate(staves):
        # Five apparent tracks in a stack of beams can be traced as a
        # partial staff. Require actual staff evidence in that case.
        if i not in framed and not signals[i] and any(
            d['cls']=='beam' and d['conf']>.5 and
            abs(s.pos((d['xyxy'][0]+d['xyxy'][2])/2,(d['xyxy'][1]+d['xyxy'][3])/2))<=4
            for d in dets):
            continue
        if tone[i] < dark+90 or not signals[i]:
            out.append(s)
    return out


def layout(gray, dets, supported=False):
    ink = Ink(gray); staves = find_staves(ink, dets)
    if supported:
        staves = supported_staves(ink, staves, dets)
    elif staves:
        dark = min(s.grey for s in staves); staves = [s for s in staves if s.grey < dark + 90]
    big = max([s.space for s in staves if s.x1 - s.x0 > .5 * ink.w] or [0])
    small = [s for s in staves if s.space < .82 * big]; staves = [s for s in staves if s.space >= .82 * big]
    systems = find_systems(ink, staves, dets)
    for s in small:                                              # an ossia, printed small over or under the music it could replace, is not played
        if systems: min(systems, key=lambda y: min(abs(o.mid() - s.mid()) for o in y.staves)).ossia.append(s)
    # Staff membership is determined by the original system/brace
    # evidence; the phase correction cannot revive a rejected staff.
    if STAFF_ALIAS_CORRECTION:
        for y in systems:
            for staff in y.staves:
                realign_staff(ink,staff)
    for y in systems: find_bars(ink, y, dets)
    return ink, systems
