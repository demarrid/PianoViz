"""The arithmetic of written values, as a check on a decoded bar.

A beam usually fills whole beats. When the decoder spaces the notes of a beam in a way their own written values
cannot give, something small was missed: a faint dot, or the 3 that old prints leave out once a figure is going.
A note whose written value fills the bar starts with the bar, however far to the side a suspension pushes it.

Each finding proposes onsets, and the bar is decoded again with them as a prior. The proposal is kept only if the
decoder then follows it and the whole bar reads clearly better. Nothing here knows the piece, an edition or a bar number.
"""
from collections import defaultdict
import itertools
import numpy as np
from clock import Q

GAIN = 3.                                     # how much better the corrected bar must read
LEAD = .97                                    # weight of the proposed onset in the decoder's prior
BINS = 768
TRACE = .03
PLAUSIBLE = .2                                # a value the classifier gives at least this much may be the printed one


THREE = 'triplet without its number'


def written(e):
    return max(e.values, key=e.values.get)


def interlocked(ev, length):
    """Two beats shared between the hands. A long outer note sounds with the first of six
    eighths. The middle pair passes to the other hand. An independent pickup may overlap."""
    if length < 2*Q or length % (2*Q):
        return []
    notes = sorted((e for e in ev if e.heads and not e.skipped), key=lambda e: e.x)
    # A chord can be detected as several stems. Count its column once
    # but require the search to retain and place every constituent.
    columns = defaultdict(list)
    unique = []
    for e in notes:
        same = next((a for a in reversed(unique) if e.x-a.x <= 6 and e.staff == a.staff
                     and written(e) == written(a)), None)
        if same is None:
            unique.append(e)
        else:
            columns[id(same)].append(e)
    notes = unique
    anchors = [e for e in notes if written(e) >= Q]
    if len(anchors) != length//(2*Q) or len({e.staff for e in anchors}) != 1:
        return []
    side = anchors[0].staff
    line = [e for e in notes if written(e) == Q//2]
    if len(line) != 6*len(anchors):
        return []
    result = []
    for k, a in enumerate(anchors):
        group = line[6*k:6*k+6]
        if [e.staff == side for e in group] != [False, False, False, True, True, False]:
            return []
        gaps = [y.x-x.x for x, y in zip(group, group[1:])]
        if min(gaps) <= 0 or max(gaps) > 2.4*min(gaps) or abs(a.x-group[0].x) > min(gaps)*.55:
            return []
        start = 2*k*Q
        result.append((a, start, False))
        result.extend((e, start+j*Q//3, True) for j, e in enumerate(group))
    for e in notes:
        if written(e) < Q//2:
            if written(e) != Q//4 or e.staff != side:
                return []
            near = [k for k, end in enumerate(line[5::6]) if abs(end.x-e.x) < 1.7*(end.x-line[6*k+4].x)]
            if len(near) != 1:
                return []
            result.append((e, (near[0]+1)*2*Q-Q//4, False))
    return [(member, tick, tri) for e, tick, tri in result for member in [e, *columns[id(e)]]]


def alone(ev, length):
    """[(event, tick, value)] for a staff whose certain values, one after another, fill the bar exactly.

    Not where the decoder found a triplet, whose 3 may be missing, or strikes two of the columns together."""
    out = []
    for staff in {e.staff for e in ev}:
        columns = []
        for e in sorted((e for e in ev if e.staff == staff and not e.skipped), key=lambda e: e.x):
            if columns and e.x-columns[-1][0].x < 8:
                columns[-1].append(e)
            else:
                columns.append([e])
        v = [{written(e) for e in c} for c in columns]
        if len(columns) < 2 or any(len(s) > 1 for s in v) or any(e.values[written(e)] < .8 for c in columns for e in c):
            continue
        v = [s.pop() for s in v]
        starts = [sum(v[:k]) for k in range(len(v))]
        now = [c[0].on for c in columns]
        if len(set(now)) < len(now) or sum(e.on % (Q//8) != 0 for c in columns for e in c) > 1:
            continue
        if sum(v) == length and any(e.on != t for c, t in zip(columns, starts) for e in c):
            out.append([(e, t, n) for c, t, n in zip(columns, starts, v) for e in c])
    return out


def halved(ev, length, beat):
    """[(event, tick, value)] for beams that leave the beat because the rest beside them was read twice too long.

    A missed hook doubles a rest. With half its length, beam and rest fill a beat, or half a one, together."""
    out = []
    for g in runs(ev):
        if len({e.staff for e in g}) > 1 or any(not e.heads or e.ratio != 'none' for e in g):
            continue
        v = [written(e) for e in g]
        unit = beat//2 if sum(v) < beat//2 else beat
        rests = [e for e in ev if not e.heads and not e.skipped and e.staff == g[0].staff]
        before = max((r for r in rests if r.x < g[0].x), key=lambda r: r.x, default=None)
        after = min((r for r in rests if r.x > g[-1].x), key=lambda r: r.x, default=None)
        for r, line in ((before, lambda r: [r, *g]), (after, lambda r: [*g, r])):
            if r is None or sum(v)+written(r)//2 != unit or any(r is e for places in out for e, *_ in places):
                continue
            line = line(r)
            if any(o.heads and o.staff == r.staff and o.stem == g[0].stem and not any(o is e for e in g)
                   and line[0].x < o.x < line[-1].x for o in ev):
                continue
            n = [written(r)//2 if e is r else written(e) for e in line]
            start = int(round(line[0].on/unit))*unit
            if r is before and r.on != start:                      # it stands where it should already
                continue
            places = [(e, start+sum(n[:k]), m) for k, (e, m) in enumerate(zip(line, n))]
            if start+unit <= length and any(e.heads and e.on != t for e, t, _ in places):
                out.append(places)
                break
    return out


def runs(ev):
    """Notes under one beam, left to right, with the rests the decoder put under it."""
    groups = defaultdict(list)
    for e in ev:
        if e.group >= 0 and not e.skipped:
            groups[e.group].append(e)
    out = []
    for g in groups.values():
        g.sort(key=lambda e: e.x)
        # Notes struck together under opposite stems belong to two beams, one in each staff.
        if any(a.staff != b.staff and a.stem*b.stem < 0 and a.on == b.on for a in g for b in g):
            parts = defaultdict(list)
            for e in g:
                parts[e.staff, e.stem].append(e)
            out += parts.values()
        else:
            out.append(g)
    return [g for g in out if len(g) > 1 and any(e.heads for e in g)]


def dotted(g, beat):
    """Offsets and values of a long note and one or two equal short ones that fill a beat only if the long one is dotted."""
    v = [written(e) for e in g]
    if len(v) in (2, 3) and len(set(v[1:])) == 1 and v[1] < v[0] and sum(v)+v[0]//2 == beat and len({e.staff for e in g}) == 1:
        v[0] += v[0]//2
        return [sum(v[:k]) for k in range(len(v))], v
    return None


def filled(g, beat):
    """Offsets and values of a beam whose likeliest plausible values, one a note, fill a beat with unequal notes."""
    if len(g) > 4 or len({e.staff for e in g}) != 1 or len(g) > 2 and any(e.ratio != 'none' for e in g):
        return None
    best = None
    for pick in itertools.product(*([(p, v) for v, p in e.values.items() if p >= PLAUSIBLE] for e in g)):
        v = [x for _, x in pick]
        if sum(v) == beat and len(set(v)) > 1:
            p = float(np.prod([q for q, _ in pick]))
            if best is None or p > best[0]:
                best = p, v
    if best is None:
        return None
    v = best[1]
    return [sum(v[:k]) for k in range(len(v))], v


def counted(g, k):
    """The value the beams on either side of a note give it. A beam between two notes belongs to both."""
    lines = [next((h.line for h in e.heads if getattr(h, 'line', None)), None) for e in g]
    def link(i):
        if not 0 <= i < len(g)-1 or not lines[i] or not lines[i+1]:
            return 0
        return max(getattr(lines[i], 'right', 0), getattr(lines[i+1], 'left', 0))
    n = max(link(k-1), link(k))
    return Q >> n if 0 < n < 5 else None


def inferred(g, beat, even=True):
    """Values that fill the beat when what the beams say counts too, and one note may have lost its dot.

    Four equal notes are no evidence (even=False) where another voice strikes between them."""
    if not 2 < len(g) < 6 or any(a.on >= b.on for a, b in zip(g, g[1:])):        # notes struck together do not add up
        return None
    options = []
    for k, e in enumerate(g):
        o = {v: p for v, p in e.values.items() if p >= PLAUSIBLE}
        n = counted(g, k)
        if n:
            o[n] = max(o.get(n, 0.), PLAUSIBLE)
        options.append(list(o.items()))
    best = None
    for pick in itertools.product(*options):
        v, p = [x for x, _ in pick], float(np.prod([q for _, q in pick]))
        tries = [(v, p)]
        for k in range(len(v)-1):
            rest = itertools.accumulate(v[k+1:])
            # The short notes after it complete the dot, and the page shows at least a trace of one.
            if v[k] in (Q, Q//2, Q//4) and v[k]//2 in rest and g[k].values.get(v[k]*3//2, 0.) >= TRACE:
                tries.append(([*v[:k], v[k]*3//2, *v[k+1:]], p*PLAUSIBLE))
        for w, q in tries:
            if sum(w) == beat and (len(set(w)) > 1 or even and len(w) == 4) and (best is None or q > best[0]):
                best = q, w
    return best and ([sum(best[1][:k]) for k in range(len(g))], best[1])


def lean(e, tick):
    prior = np.full(BINS, (1-LEAD)/BINS, np.float32)
    k = int(round(tick*48/Q))
    if 0 <= k < BINS:
        prior[k] += LEAD
    e.onset = prior


def torn(g):
    """A note of the beam starts only after the one before it has ended, or before that, with no rest between."""
    return any(a.on+a.duration != b.on for a, b in zip(g, g[1:]))


def seat(ev, moving, tick):
    """Where a note of this onset would be printed, by the notes that stay."""
    at = {}
    for e in ev:
        if not e.skipped and e.heads and not any(e is m for m in moving):
            at[e.on] = min(at.get(e.on, 1e9), e.x)
    t = sorted(at)
    if len(t) < 2:
        return None
    k = min(max(1, sum(x <= tick for x in t)), len(t)-1)
    a, b = t[k-1], t[k]
    return at[a]+(tick-a)/(b-a)*(at[b]-at[a])


def taken(ev, g, start, beat):
    """Another beam of this staff, printed before this one, already begins on that beat."""
    return any(o[0].staff == g[0].staff and o[0].stem == g[0].stem and o[-1].x < g[0].x and o[0].on//beat*beat == start
               for o in runs(ev) if o[0] is not g[0])


def uneven_pairs(ev, beat):
    """A lost beam connection can hide a dotted pair inside a beat.
    Require a shorter written second note and either a trace of the dot
    or an incomplete beamed pair with a gap where the dot belongs.
    The pair must leave its neighbours in place.
    """
    for staff in {e.staff for e in ev}:
        line = sorted((e for e in ev if not e.skipped and e.staff == staff), key=lambda e: e.on)
        for a, b in zip(line, line[1:]):
            unit = written(a)
            if not (a.heads and b.heads and a.ratio == b.ratio == 'none'
                    and a.duration == unit and 0 < 2*unit <= beat
                    and a.on % (2*unit) == 0 and b.on == a.on+unit and a.x < b.x
                    and written(b)*2 == unit and b.values[written(b)] > .5
                    and ((b.duration == unit and a.values.get(unit+unit//2, 0) >= TRACE)
                         or (b.duration*2 == unit and a.beams & b.beams))):
                continue
            if any(o is not a and o is not b and o.on < b.on+unit and o.on+o.duration > a.on for o in line):
                continue
            yield [(a, a.on, unit+unit//2), (b, b.on+unit//2, unit//2)]


def pattern(ev, places=()):
    """Exact event multiset, including rests. Keep enharmonic spelling when available."""
    change = {id(e): (t, d) for e, t, d in places}
    # A chord may be split across voices in only one occurrence.
    return tuple(sorted((e.staff, *change.get(id(e), (e.on, e.duration)), pitch)
                        for e in ev if not e.skipped
                        for pitch in ([(h.midi, h.step, h.alter) for h in e.heads] or [()])))


def repeated_dot(ev, length, beat, originals):
    """Resolve a local duration ambiguity only if the entire resulting bar
    already occurs independently. Never replace an existing repeated reading.
    The two attacks keep their voice and cannot move another event.
    """
    if len(ev) < 4 or originals[length, pattern(ev)] > 1:
        return False
    for places in uneven_pairs(ev, beat):
        (a, _, _), (b, _, _) = places
        if a.voice != b.voice or a.on+2*a.duration > length:
            continue
        if originals[length, pattern(ev, places)]:
            for e, tick, value in places:
                # The exporter takes type and dots from the written distribution.
                e.values = {value: 1.}
                e.on, e.duration = tick, value
            return True
    return False


def crossing_run(ev, length):
    """Groups of three written eighths against quarters. The final beam
    crosses staff, and the quarter columns confirm the division throughout.
    """
    if length < 2*Q or length % Q or any(not e.heads and not e.skipped for e in ev):
        return []
    notes = sorted((e for e in ev if not e.skipped), key=lambda e: e.x)
    run = [e for e in notes if written(e) == Q//2]
    anchors = [e for e in notes if written(e) == Q]
    if len(run) != 3*(length//Q) or len(run)+len(anchors) != len(notes):
        return []
    if not (run[-2].beams & run[-1].beams and run[-2].staff != run[-1].staff
            and all(e.staff == run[0].staff for e in run[:-1])):
        return []
    gaps = [b.x-a.x for a, b in zip(run, run[1:])]
    if min(gaps) <= 0 or max(gaps) > 2.4*min(gaps):
        return []
    if {a.on for a in anchors} != set(range(0, length, Q)) or any(
            a.staff != run[-1].staff or abs(a.x-run[3*(a.on//Q)].x) > .55*min(gaps) for a in anchors):
        return []
    if all(e.on == j*Q//3 for j, e in enumerate(run)):
        return []
    return [(e, j*Q//3, Q//2) for j, e in enumerate(run)]


def displaced_rest(line, beat):
    """Two runs of three sixteenths after rests. One rest has been
    attached to the preceding quarter, leaving a hole inside the beam.
    """
    if beat != Q or len(line) < 9:
        return []
    step = beat//4
    line = sorted(line, key=lambda e: (e.on, not e.heads, e.x))
    for i in range(len(line)-8):
        a, r, b, c, d, s, f, g, h = line[i:i+9]
        if (a.on%beat or a.on != r.on or not a.heads or r.heads or s.heads
                or written(a) != beat or a.duration != beat or not b.beams & c.beams & d.beams
                or not all(e.heads for e in (b,c,d,f,g,h))
                or not all(written(e) == step for e in (r,b,c,d,s,f,g,h))):
            continue
        start = a.on+beat
        if (b.on == start and [e.on for e in (c,d,s,f,g,h)] == [start+k*step for k in range(2,8)]
                and a.x < b.x < c.x < d.x < s.x < f.x < g.x < h.x):
            return [(a,a.on,beat), (r,start,step), (b,start+step,step)]
    return []


def proposals(ev, length, beat, threes=()):
    """[(what, [(event, tick, value)])] for notes whose place contradicts their written values."""
    out = []
    for g in runs(ev):
        # A stem split into several events can masquerade as a longer beam.
        # Its coincident notes cannot be counted as successive attacks.
        if any(a.on == b.on and abs(a.x-b.x) < 10 and a.staff == b.staff
               for a, b in zip(g, g[1:])):
            continue
        if g[0].staff in threes and beat == Q and len(g) == 3 and [written(e) for e in g] == [Q//2]*3 and len({e.staff for e in g}) == 1:
            start = int(round(g[0].on/beat))*beat
            if [e.on-start for e in g] != [0, Q//3, 2*Q//3] and start+beat <= length:
                out.append((THREE, [(e, start+k*Q//3, Q//2) for k, e in enumerate(g)]))
            continue
        v = [written(e) for e in g]
        if len(set(v)) == 1 and sum(v) == beat and len(g) >= 4 and len({e.ratio for e in g}) > 1:
            start = int(round(g[0].on/beat))*beat
            if start+beat <= length:
                out.append(('one beam in two divisions', [(e, start+sum(v[:k]), v[k]) for k, e in enumerate(g)]))
            continue
        even = inferred(g, beat) if len(g) == 4 and g[0].on % (beat//4) and all(e.ratio == 'none' for e in g) else None
        if even and len(set(even[1])) == 1 and sum(counted(g, k) == even[1][0] for k in range(4)) > 2:
            start = g[0].on//beat*beat                              # no such beam starts between its own steps
            out.append(('an even beam cut short', [(e, start+o, n) for e, o, n in zip(g, *even)]))
            continue
        most = max(set(v), key=v.count)
        if len(v) >= 4 and v.count(most) == len(v)-1 and most*len(v) == beat and torn(g):
            start = int(round(g[0].on/beat))*beat
            if start+beat <= length:
                out.append(('one odd value in an even beam', [(e, start+k*most, most) for k, e in enumerate(g)]))
            continue
        want = filled(g, beat)
        whole = not torn(g)                                        # alone, a beam that runs on is no evidence
        beside = [e for e in ev if not e.heads and not e.skipped and e.staff == g[0].staff
                  and g[0].on//beat*beat <= e.on < g[0].on//beat*beat+beat]
        # With a rest in the beat, the notes do not have to fill it.
        if want and (beside or whole and g[0].on % beat == 0 and [e.duration for e in g] == want[1]):
            want = None
        if want is None and torn(g) and all(e.ratio == 'none' for e in g):
            other = any(e.heads and not e.skipped and e.staff == g[0].staff and not any(e is o for o in g)
                        and g[0].x+6 < e.x < g[-1].x-6 and all(abs(e.x-o.x) > 6 for o in g) for e in ev)
            want = dotted(g, beat) or not beside and inferred(g, beat, not other)
        if not want:
            continue
        offsets, values = want
        near = {(g[0].on//beat+k)*beat for k in (0, 1)}
        for start in sorted((t for t in near if abs(t-g[0].on) < beat), key=lambda t: abs(t-g[0].on)):
            if start+offsets[-1] < length and not taken(ev, g, start, beat):
                out.append(('beside another' if whole else 'dot missed under the beam', [(e, start+o, v) for e, o, v in zip(g, offsets, values)]))
    crossing = crossing_run(ev, length) if beat == Q else []
    if crossing:
        out.insert(0, (THREE, crossing))
    for staff in {e.staff for e in ev}:
        moved = displaced_rest([e for e in ev if e.staff == staff and not e.skipped], beat)
        if moved:
            out.append(('rest before a repeated beam', moved))
    rests = halved(ev, length, beat)
    if len(rests) > 1:
        out.append(('rests read too long', [p for places in rests for p in places]))
    out += [('a rest read too long', places) for places in rests]
    out += [('values that fill the bar', places) for places in alone(ev, length)]
    # Two beams of one bar can be wrong together, each in the other's way.
    pairs = [places for what, places in out if what in ('dot missed under the beam', 'beside another')]
    solid = [what for what, _ in out if what == 'dot missed under the beam']
    out = [o for o in out if o[0] != 'beside another']
    tiled = any(sorted(places[0][1] for places in pairs if places[0][0].staff == staff) == list(range(0, length, beat))
                for staff in {places[0][0].staff for places in pairs})
    if (solid or tiled) and len(pairs) > 1:
        whole, used = [], set()
        for places in sorted(pairs, key=lambda q: min(e.x for e, *_ in q)):
            start = places[0][1]
            if not {id(e) for e, *_ in places} & {id(e) for e, *_ in whole} and (places[0][0].staff, start) not in used:
                whole += places
                used.add((places[0][0].staff, start))
        if len(whole) > max(map(len, pairs)):
            out.insert(0, ('dots missed under the beams', whole))
    for e in ev:
        if e.heads and not e.skipped and e.on and written(e) == length and e.values[length] > .8:
            # Do not pull a later attack across a full beat when its staff
            # already has a distinct downbeat well to its left.
            if e.on >= beat and any(o.heads and not o.skipped and o.staff == e.staff and o.on == 0
                                    and o.x < e.x-12 for o in ev):
                continue
            out.append(('a note as long as the bar', [(e, 0, length)]+
                        [(o, 0, length) for o in ev if o is not e and o.heads and o.staff == e.staff and
                         written(o) == length and abs(o.x-e.x) < 12 and not o.skipped]))
    return out


def correct(ev, length, sp, C, cost, beat, settle, snapshot, restore, threes=()):
    """Apply what holds. threes: the staves that play triplets in this passage. Returns (cost, [what was changed])."""
    done = []
    for _ in range(4):
        for what, places in proposals(ev, length, beat, threes):
            base = snapshot(ev)
            values = [(e, e.values, e.x) for e in ev]
            moving = [e for e, *_ in places]
            seats = [seat(ev, moving, tick) for _, tick, _ in places]
            for (e, tick, value), x in zip(places, seats):
                lean(e, tick)
                if x is not None:
                    e.x = x
                e.values = {value: 1.}
                e.tuplet = {'none': .03, '3/2': .97} if what == THREE else {'none': 1.}
            c = settle(ev, length, sp, C, True)
            if c <= cost-GAIN and all(not e.skipped and e.on == tick for e, tick, _ in places):
                cost = c
                done.append(what)
                break
            restore(base)
            for e, v, x in values:
                e.values, e.x = v, x
        else:
            break
    return cost, done
