"""Visual rhythm inference. All times are in quarter notes. Pitch is never an input to timing."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from math import log
import numpy as np
from pitch import nearest, unique

VALUES = dict(breve=8, whole=4, half=2, quarter=1, eighth=.5,
              **{'16th': .25, '32nd': .125, '64th': .0625, '128th': .03125})


@dataclass
class Symbol:
    x: float
    row: int
    voice: int
    value: float
    head: object = None
    on: float = 0
    duration: float = 0
    start: bool = False
    stop: bool = False


def symbols(page):
    bars = defaultdict(list)
    for h in page.heads:
        slot = max(h.slot, key=h.slot.get, default='1')
        voice = int(slot) if slot.isdigit() else 1
        value = VALUES.get(h.kind, 1) * (2 - .5 ** h.dots)
        bars[h.system, h.bar].append(Symbol(h.x, h.staff, voice, value, h))
    rests = unique([d for d in page.dets if d['cls'].startswith('rest_') and d['conf'] > .55], .4)
    for d in rests:
        l, t, r, b = d['xyxy']
        x = (l+r)/2
        loc = nearest(page.systems, x, (t+b)/2, 10)
        if not loc:
            continue
        i, row, _ = loc
        j = np.searchsorted(page.systems[i].bars, x)-1
        attrs = d.get('attrs', {})
        slot = attrs.get('voice_slot', '1')
        dots = attrs.get('dots', '')
        value = VALUES.get(d['cls'][5:], 1) * (2-.5**(int(dots) if dots.isdigit() else 0))
        bars[i, j].append(Symbol(x, row, int(slot) if slot.isdigit() else 1, value))
    return bars


def columns(items, space):
    out = []
    for s in sorted(items, key=lambda s: s.x):
        if s.head and s.head.grace:
            continue
        # Adjacent seconds on the same stem are displaced by one head.
        if out and s.x-out[-1][0].x < 1.38*space:
            a = out[-1][0]
            if s.x-a.x < .69*space or (a.head and s.head and a.row == s.row
                    and a.head.stem == s.head.stem and abs(a.head.pos-s.head.pos) == 1
                    and a.value == s.value and s.x-a.x < 1.16*space):
                out[-1].append(s)
                continue
        out.append([s])
    return out


def decode(items, space, meter, mode='dp'):
    cols = columns(items, space)
    if not cols:
        return
    # An exactly filled voice supplies anchors independently of horizontal stretching.
    lanes = defaultdict(dict)
    for i, c in enumerate(cols):
        for s in c:
            lanes[s.row, s.voice][i] = s.value
    anchors = defaultdict(list)
    for lane in lanes.values():
        if abs(sum(lane.values())-meter) < .001 and len(lane) >= 2:
            t = 0
            for i, v in lane.items():
                anchors[i].append(t)
                t += v
    values = [min(s.value for s in c) for c in cols]
    total = sum(values)
    ratio = meter/total
    n = len(cols)
    uniform = Counter(values).most_common(1)[0][1] >= .85*n
    times = [0.]
    if mode == 'equal':
        times = [meter*i/n for i in range(n+1)]
    elif mode == 'values' or abs(total-meter) < .001 or uniform:
        for v in values:
            times.append(times[-1]+(meter/n if uniform and abs(total-meter) > .001 else ratio*v))
    else:
        times = path(cols, values, anchors, meter)
    for i, c in enumerate(cols):
        for s in c:
            s.on = times[i]
            step = times[i+1]-s.on
            s.duration = min(meter-s.on, step if s.value == values[i] else s.value)
    for s in items:
        if s.head and s.head.grace:
            s.on = next((c[0].on for c in cols if c[0].x >= s.x), cols[-1][0].on)


def path(cols, values, anchors, meter):
    """Shortest path over onset candidates, with hard endpoints and soft voice constraints."""
    n = len(cols)
    x = np.array([c[0].x for c in cols])
    end = x[-1] + np.median(np.diff(x)) if n > 1 else x[0]+1
    geom = (x-x[0]) * meter / (end-x[0])
    cum = np.cumsum([0]+values)
    prior = cum*meter/cum[-1]
    # Include equal subdivisions, tuplets and exact printed runs from both ends.
    grid = np.unique(np.round(np.concatenate([np.arange(0, meter, 1/12), cum, meter-cum[-1]+cum,
                        np.linspace(0, meter, n+1), prior]), 7))
    previous, cost, history = np.array([0.]), np.array([0.]), []
    for i in range(1, n+1):
        if i == n:
            now = np.array([meter])
        else:
            now = grid[(grid > 0) & (grid < meter)]
        delta = now[:, None]-previous
        rel = np.maximum(delta, .00001)/values[i-1]
        penalty = np.minimum(4., 2.3*np.abs(np.log2(rel)))
        penalty = np.minimum(penalty, .62+3*np.abs(np.log2(rel*1.5)))
        trial = np.where(delta > 1e-6, penalty+cost, np.inf)
        take = trial.argmin(1)
        cost = trial[np.arange(len(now)), take]
        if i < n:
            cost += .45*abs(now-prior[i]) + .55*abs(now-geom[i])
            for target in anchors[i]:
                cost += np.minimum(3., 9*abs(now-target))
        history.append((previous, take))
        previous = now
    if not np.isfinite(cost[0]):
        return prior.tolist()
    times, k = [meter], 0
    for prev, take in reversed(history):
        k = take[k]
        times.append(float(prev[k]))
    return times[::-1]


def ties(page, items):
    """Only pair adjacent repetitions with a short curve touching both endpoints."""
    by_pitch = defaultdict(list)
    for s in items:
        if s.head and not s.head.grace:
            by_pitch[s.head.system, s.row, s.head.midi].append(s)
    edges = [(a,b) for seq in by_pitch.values() for a,b in zip(seq, seq[1:])]
    for d in page.dets:
        if d['cls'] != 'curve' or d['conf'] < .6:
            continue
        l,t,r,b = d['xyxy']
        candidates = []
        for u,v in edges:
            a,z = u.head,v.head
            if u.start or v.stop or z.bar-a.bar > 1:
                continue
            sp = page.systems[a.system].staves[u.row].space
            if b-t > 1.6*sp or abs(a.y-z.y) > .55*sp:
                continue
            err = abs(l-a.x-.5*sp)+abs(r-z.x+.5*sp)+abs(abs((t+b)/2-a.y)-.9*sp)
            if err < 1.35*sp:
                candidates.append((err,u,v))
        if candidates:
            _,u,v = min(candidates, key=lambda q:q[0])
            u.start = v.stop = True

