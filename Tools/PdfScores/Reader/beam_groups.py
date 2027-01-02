"""Repeated beamed divisions and the octave brackets printed over them."""
from collections import Counter
import numpy as np
import beam_sums
from clock import Q


def columns(events, staff, space):
    """Count simultaneous chord fragments once. Never discard a head."""
    groups = []
    for e in sorted((e for e in events if e.staff == staff and not e.skipped), key=lambda e: e.x):
        if groups and e.heads and groups[-1][0].heads and e.x-groups[-1][0].x < .32*space:
            groups[-1].append(e)
        else:
            groups.append([e])
    return groups


def division(groups, length, space):
    """An even beam with three written units for every two that fit."""
    n = len(groups)
    if n < 6 or n % 6 or not any(g[0].heads for g in groups):
        return
    if any(not g[0].heads for g in groups[1:]):
        return
    d = round(length*Q)
    value = 3*d//(2*n)
    if value not in (Q//2, Q//4) or 2*n*value != 3*d:
        return
    if sum(beam_sums.written(g[0]) == value for g in groups) < .75*n:
        return
    gaps = np.diff([g[0].x for g in groups])
    if min(gaps) < .45*space or max(gaps) > 2.6*np.median(gaps):
        return
    beams = Counter(g[0].group for g in groups if g[0].group >= 0)
    if sum(beams.values()) < .7*n or max(beams.values()) < 5:
        return
    return value


def timing(groups, value, ev, length, space, C, cost, settle, snapshot, restore):
    """Ask the search for the repeated division, keeping all competing voices."""
    step = value*2//3
    places = [(e, k*step, '6/4') for k, g in enumerate(groups) for e in g]
    return offer(places, ev, length, space, C, cost, settle, snapshot, restore, value)


def offer(places, ev, length, space, C, cost, settle, snapshot, restore, value=None):
    """Reject any partial repair and restore the search inputs as well as its output."""
    def fits():
        for e, tick, ratio in places:
            a,b = (1,1) if ratio == 'none' else map(int, ratio.split('/'))
            if e.skipped or e.on != tick or e.duration*a != (value or beam_sums.written(e))*b:
                return False
        return True
    if fits() or not np.isfinite(cost):
        return
    base = snapshot(ev)
    old = [(e, e.values, e.group, e.free) for e in ev]
    for e, tick, ratio in places:
        beam_sums.lean(e, tick)
        e.tuplet = {'none': 1.} if ratio == 'none' else {ratio: .999, 'none': .001}
        if value:
            e.values = {value: 1.}
    trial = settle(ev, round(length*Q), space, C)
    if trial <= cost-beam_sums.GAIN and fits() and all(e.skipped == state['skipped'] for e, state in base):
        return trial
    restore(base)
    for e, values, group, free in old:
        e.values, e.group, e.free = values, group, free


def intervening_staff(mask, x, y, top, space):
    """Five equally spaced rules between an octave sign and the proposed staff
    mean that a smaller, excluded staff owns the sign."""
    if top-y < 4.5*space:
        return False
    strip = mask[max(0, round(y+.6*space)):round(top-.5*space),
                 max(0, round(x-3*space)):round(x+3*space)]
    if not strip.size:
        return False
    rows = np.flatnonzero(strip.mean(axis=1) > .76)
    if len(rows) < 5:
        return False
    centres = [float(np.mean(r)) for r in np.split(rows, np.flatnonzero(np.diff(rows)>1)+1)]
    for i in range(len(centres)-4):
        gaps = np.diff(centres[i:i+5])
        if min(gaps) > .52*space and max(gaps) < 1.13*space and max(gaps)-min(gaps) < .16*space:
            return True
    return False


def centre(group):
    xs = [h.x for e in group for h in e.heads]
    return (min(xs)+max(xs))/2 if xs else group[0].x


def span(groups, left, right, space):
    """An 8 starts before its note. The terminal hook usually extends
    beyond the final stem. Do not include the next column by proximity."""
    covered = [k for k,g in enumerate(groups) if g[0].heads and left-.15*space < centre(g) < right-.23*space]
    return (min(covered), max(covered)) if covered else None


def opposed_middle(events, space, length):
    """Aligned outer beams and an overlapping, opposite-stem chord on both staves.

    When two independent voices are printed without extra rests, serializing
    their values forces the un-beamed notes to become spurious tuplets. Require
    independent evidence from *both* staves: identical written divisions,
    visible three-note beams on each side, a longer single stem followed by
    an opposite-stem chord, and a final rest that closes the known meter.
    No pitches or reference data are used.
    """
    parts = []
    for staff in (0, 1):
        cells = columns(events, staff, space)
        if len(cells) != 9 or any(len(c) != 1 for c in cells):
            return
        line = [c[0] for c in cells]
        if any(not e.heads for e in line[:-1]) or line[-1].heads:
            return
        values = [beam_sums.written(e) for e in line]
        a, b, c = values[0], values[3], values[4]
        d, rest = values[5], values[8]
        if (values[:3] != [a]*3 or values[5:8] != [d]*3
                or b != 2*c or a != 2*d or b != 4*a or rest != a
                or a not in (Q//2, Q//4, Q//8)):
            return
        # The two ends are regular triplet groups, not a single free beam.
        for run in (line[:3], line[5:8]):
            if not run[0].beams & run[-1].beams:
                return
        long, short = line[3:5]
        if (long.beams or short.beams or not long.stem or short.stem != -long.stem
                or len(long.heads) != 1 or len(short.heads) < 2
                or any(e.stem != long.stem for e in line[:3]+line[5:8])):
            return
        if any(e.tuplet.get('none', 0) < .65 for e in (long, short)):
            return
        if 2*a+b+2*d+rest != round(length*Q):
            return
        parts.append((line, values))
    left, right = parts
    if left[1] != right[1] or any(abs(x.x-y.x) >= .65*space for x,y in zip(left[0],right[0])):
        return
    # The ink beams must agree on each staff; the learned tuplet hint may
    # be missed on one of the two visually aligned copies.
    if not all(any(e.tuplet.get('3/2', 0) >= .5 for line,_ in parts for e in line[a:b])
               for a,b in ((0,3),(5,8))):
        return
    placements = []
    for line, values in parts:
        a,b,c,d,rest = values[0],values[3],values[4],values[5],values[8]
        start = 2*a
        end = start+b
        placements.extend((e,k*2*a//3,'3/2') for k,e in enumerate(line[:3]))
        placements.extend(((line[3],start,'none'), (line[4],end-c,'none')))
        placements.extend((e,end+k*2*d//3,'3/2') for k,e in enumerate(line[5:8]))
        placements.append((line[8],end+2*d,'none'))
    return placements



def nine_over_eight(events, space, length):
    """Two separately printed 32nd-note beams fill the same initial quarter beat.

    Count actual visible heads, not a prediction of the missing pitches. Require
    both starts and the following beat's independent attacks to align in space.
    """
    if length < 2:
        return
    parts=[]
    for staff in (0,1):
        ordered=sorted((e for e in events if e.staff==staff and not e.skipped), key=lambda e:e.x)
        if not ordered or ordered[0].group < 0:
            return
        group=[e for e in ordered if e.group==ordered[0].group]
        if len(group) not in (8,9) or any(len(e.heads)!=1 or beam_sums.written(e)!=Q//8
                                         or not e.beams or not e.beams & group[0].beams for e in group):
            return
        if any(b.x-a.x < .4*space for a,b in zip(group,group[1:])):
            return
        after=[e for e in ordered if e.x > group[-1].x+.3*space and e not in group]
        if not after or not after[0].heads:
            return
        parts.append((group,after[0]))
    (a,x),(b,y)=parts
    if len(a)==len(b) or a[0].group==b[0].group or a[0].beams & b[0].beams:
        return
    if abs(a[0].x-b[0].x)>.5*space or abs(x.x-y.x)>.5*space:
        return
    places=[]
    for line,anchor in parts:
        ratio='9/8' if len(line)==9 else 'none'
        places.extend((e,k*Q//len(line),ratio) for k,e in enumerate(line))
        places.append((anchor,Q,'none'))
    return places, a if len(a)==9 else b


def explicit_nine(places, events, length):
    """A visibly numbered, independently aligned 9 against 8 fills exactly one beat.

    Unlike a learned optical cost, the independently verified ratio is a written
    constraint. Do not move either following anchor, other voices, or any head.
    The caller must require a current printed numeral and recurring geometry.
    """
    if length < 2 or not places:
        return False
    groups = {staff: [(e,t,r) for e,t,r in places if e.staff == staff and t < Q] for staff in (0,1)}
    anchors = [(e,t,r) for e,t,r in places if t == Q]
    if sorted(map(len,groups.values())) != [8,9] or len(anchors) != 2 or {e.staff for e,_,_ in anchors} != {0,1}:
        return False
    if any(e.skipped or e.on != Q or not e.heads for e,_,_ in anchors):
        return False
    members = {id(e) for group in groups.values() for e,_,_ in group}
    if any(not e.skipped and e.staff in groups and e.on < Q and id(e) not in members for e in events):
        return False
    updates = []
    for group in groups.values():
        n = len(group); unit = Q//n; ratio = '9/8' if n == 9 else 'none'
        if n*unit != Q:
            return False
        voice = group[0][0].voice
        for k,(e,t,r) in enumerate(group):
            if e.skipped or len(e.heads) != 1 or beam_sums.written(e) != Q//8 or r != ratio or t != k*unit:
                return False
            updates.append((e,t,unit,ratio,voice))
    if all(e.on == t and e.duration == d and e.ratio == r for e,t,d,r,_ in updates):
        return False
    for e,t,d,r,v in updates:
        e.on,e.duration,e.ratio,e.voice = t,d,r,v
    return True


def numbered_nine(page, group, space):
    """A visible tuplet-number candidate lies above/below this printed group.

    The detector is not a numeral classifier. Its weak indication is enough only
    with the independent nine-versus-eight geometry and a recurring identical run.
    """
    xs=[e.x for e in group]
    ys=[h.y for e in group for h in e.heads]
    for d in page.dets:
        if d['cls']!='tupletNum' or d['conf']<.15:
            continue
        a,b,c,f=d['xyxy']; x,y=(a+c)/2,(b+f)/2
        if min(xs)<x<max(xs) and min(ys)-6*space<y<max(ys)+6*space:
            return True
    return False

def revise(pages, pngs, items, lengths, costs, C, settle, snapshot, restore):
    from marks import ink_of
    from functools import lru_cache
    @lru_cache(maxsize=2)
    def ink(pg):
        return ink_of(pngs[pg], pages[pg])

    edits = {}
    def record(n, why, new=None):
        old = costs[n]
        if new is not None:
            costs[n] = new
        edit = edits.setdefault(n, dict(kind='beam grouping', old=round(old, 2), new=round(costs[n], 2),
                                        cost=round(costs[n], 2), why=[], pitch=None))
        edit['why'].append(why)

    where = [(pg, i, j) for pg,p in enumerate(pages) for i,sy in enumerate(p.systems)
             for j in range(len(sy.bars)-1)]
    if len(where) != len(items):
        return edits
    candidates = {}
    nines = {n: found for n,(ev,sp) in enumerate(items)
             if (found := nine_over_eight(ev,sp,lengths[n]))}
    numbered = {n for n,(_,g) in nines.items() if numbered_nine(pages[where[n][0]],g,items[n][1])}
    for n,(ev,sp) in enumerate(items):
        if n in nines and any(abs(n-k)==1 for k in nines) and any(abs(n-k)<=5 for k in numbered):
            trial = offer(nines[n][0], ev, lengths[n], sp, C, costs[n], settle, snapshot, restore)
            if trial is not None:
                record(n, 'aligned nine-to-eight beams with recurring printed tuplet number', trial)
                continue
            if C.get('round5_explicit_nine', True) and n in numbered and explicit_nine(nines[n][0], ev, lengths[n]):
                record(n, 'explicit printed 9 against 8; independent exact spans, following anchors unchanged')
                continue
        overlap = opposed_middle(ev, sp, lengths[n]) if len(ev) == 18 else None
        if overlap:
            trial = offer(overlap, ev, lengths[n], sp, C, costs[n], settle, snapshot, restore)
            if trial is not None:
                record(n, 'aligned opposite-stem middle voice', trial)
                continue
        if len(ev) >= 12 and any(e.heads and beam_sums.written(e) == Q for e in ev if not e.skipped):
            tree = nested(ev, sp, lengths[n])
            if tree:
                trial = offer(tree, ev, lengths[n], sp, C, costs[n], settle, snapshot, restore)
                if trial is not None:
                    record(n, 'triplets within aligned outer triplets', trial)
                    continue
        for staff in (0, 1):
            groups = columns(ev, staff, sp)
            value = division(groups, lengths[n], sp)
            if value:
                candidates[n,staff] = (groups, value)
    votes = {}
    for (n,staff),(groups,value) in candidates.items():
        pg, i, j = where[n]
        p = pages[pg]
        sp = items[n][1]
        for si,r,a,b,o,score in p.lines:
            if (si,r,o) != (i,staff,1) or score < 1.2:
                continue
            seen = span(groups,a,b,sp)
            if seen and 0 < seen[0] <= seen[1] < len(groups)-1:
                votes[n,staff] = seen

    for (n,staff),(groups,value) in candidates.items():
        near = [(k,staff) for k in range(n-5,n+6) if k != n and (k,staff) in candidates
                and len(candidates[k,staff][0]) == len(groups) and candidates[k,staff][1] == value]
        if not any(abs(k-n) == 1 for k,_ in near):
            continue
        ev, sp = items[n]
        trial = timing(groups, value, ev, lengths[n], sp, C, costs[n], settle, snapshot, restore)
        if trial is not None:
            record(n, 'equal sextuplets under repeated beams', trial)
        pg,i,j = where[n]
        p = pages[pg]
        sy = p.systems[i]
        if staff >= len(sy.staves):
            continue
        s = sy.staves[staff]
        lo, hi = sy.bars[j:j+2]
        boxes = [d['xyxy'] for d in p.dets if d['cls'] == 'octave_8a' and d['conf'] >= .04
                 and lo < d['xyxy'][0] < hi and 5 < s.pos(d['xyxy'][0], d['xyxy'][1]) < 34]
        for line in list(p.lines):
            si,r,a,b,o,score = line
            if (si,r,o) != (i,staff,1) or not lo < a < b < hi:
                continue
            for x,y,z,_ in boxes:
                if abs(a-x) < 2*sp and abs(b-z) < 2*sp and pngs and intervening_staff(
                        ink(pg), (x+z)/2, y, s.at((x+z)/2)[0], sp):
                    p.lines.remove(line)
                    record(n, 'octave sign belongs to a separate staff')
                    break
        # A beam can end with its own two-note octave excursion. Require
        # the actual digit and hook, even if neighbouring beats do the same.
        if pngs and staff == 0 and not any(q[:2] == (i, staff) and q[2] < hi and q[3] > lo for q in p.lines):
            for k in range(5, len(groups), 6):
                pair = groups[k-1:k+1]
                if (not all(g[0].heads for g in pair) or pair[0][0].group < 0
                        or pair[0][0].group != pair[1][0].group):
                    continue
                a,b = (centre(g) for g in pair)
                if hooked_eight(ink(pg), s, a, b):
                    p.lines.append((i,staff,a,b,1,1.2))
                    record(n, 'digit and hook over beam ending')
        counts = Counter(votes[k] for k in near if k in votes)
        if not counts:
            continue
        (first,last), support = counts.most_common(1)[0]
        if support < 2 or support <= sum(counts.values())/2:
            continue
        x0,x1 = centre(groups[first]), centre(groups[last])
        old = [q for q in p.lines if q[:2] == (i,staff) and q[4] == 1 and abs(q[2]-x0)<1.7*sp
               and abs(q[3]-x1)<2*sp]
        if not old and not any(abs(x-x0)<1.7*sp and abs(z-x1)<2*sp for x,y,z,_ in boxes) and not (
                pngs and hooked_eight(ink(pg), s, x0, x1)):
            continue
        if len(old)>1 or any(q[:2]==(i,staff) and q not in old and q[2]<x1 and q[3]>x0 for q in p.lines):
            continue
        if old:
            line = old[0]
            covered = [k for k,g in enumerate(groups) if any(line[2]-.5*sp < h.x < line[3]+.3*sp for e in g for h in e.heads)]
            if line[5] > .96 and covered == list(range(first,last+1)):
                continue
            p.lines.remove(line)
        p.lines.append((i,staff,x0,x1,1,1.2))
        record(n, 'short octave bracket confirmed by adjacent beams')
    return edits


def hooked_eight(mask, staff, x0, x1):
    """Verify a very short 8va by its two counters, dashed rule and downward hook.
    Adjacent dashes sometimes touch the digit or the hook in low resolution."""
    import cv2
    top, sp = staff.at(x0)
    left = max(0, round(x0-2*sp))
    start = max(0, round(top-11*sp))
    area = mask[start:round(top-2*sp), left:round(x1+1.4*sp)]
    if not area.size:
        return False
    contours, tree = cv2.findContours(area, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    if tree is None:
        return False
    for idx, contour in enumerate(contours):
        a,b,w,h = cv2.boundingRect(contour)
        if tree[0,idx,2] < 0 or not .8*sp <= h <= 2*sp or not .4*sp <= w < 2.4*sp:
            continue
        holes = sorted((y+hh/2, x+ww/2) for k, child in enumerate(contours)
                       if tree[0,k,3] == idx for x,y,ww,hh in [cv2.boundingRect(child)]
                       if ww > .15*sp and hh > .15*sp)
        if len(holes) != 2:
            continue
        (y,x),(v,u) = holes
        if not (abs(x-u) < .25*sp and .3*sp < v-y < sp and -.2*sp < x0-left-x < 1.5*sp):
            continue
        for row in range(max(0,b-2), round(y)):
            for col in range(round(x1-left), min(area.shape[1],round(x1-left+1.2*sp))):
                dashes = area[row,round(x+.6*sp):col]
                if len(dashes) < sp or not .3 < dashes.mean() < .94:
                    continue
                if np.count_nonzero(np.diff(dashes)) < 3:
                    continue
                if area[row:row+round(.8*sp),col].mean() > .7:
                    return True
    return False


def nested(events, space, length):
    """An outer quarter triplet can contain its own eighth triplet.
    Both staves must independently mark the same outer pulses."""
    beats = round(length*1.5)
    if beats < 3 or beats % 3 or abs(beats-length*1.5) > 1e-6:
        return
    parts = []
    for staff in (0, 1):
        cells = []
        for group in columns(events, staff, space):
            if any(beam_sums.written(e) not in (Q, Q//2) for e in group):
                return
            if any(beam_sums.written(e) == Q for e in group) or sum(len(e.heads) for e in group) >= 2:
                cells.append([])
            if not cells:
                return
            cells[-1].append(group)
        if len(cells) != beats:
            return
        parts.append(cells)
    places = []
    incomplete = 0
    for k, pair in enumerate(zip(*parts)):
        if abs(pair[0][0][0].x-pair[1][0][0].x) > .6*space:
            return
        start = k*2*Q//3
        for hand, cell in enumerate(pair):
            outer = [e for e in cell[0] if beam_sums.written(e) == Q]
            inner = [e for group in cell for e in group if e not in outer]
            if not outer:
                if len(cell) != 2 or any(e.heads for e in cell[1]):
                    return
                places.extend((e,start+j*Q//3,'3/2') for j,g in enumerate(cell) for e in g)
                continue
            if len(outer) != 1 or len(cell[0]) != 2 or any(not e.heads for e in inner):
                return
            places.append((outer[0],start,'3/2'))
            if len(inner) == 3:
                positions = range(3)
            elif len(inner) == 2 and len(pair[1-hand]) == 3:
                # The other staff can locate a missing attack, never supply its pitch.
                other = pair[1-hand]
                hits = [j for j in (1,2) if abs(inner[1].x-other[j][0].x) < .55*space]
                if len(hits) != 1 or incomplete:
                    return
                positions = (0,hits[0])
                incomplete += 1
            else:
                return
            places.extend((e,start+j*2*Q//9,'9/4') for j,e in zip(positions,inner))
    if sum(r == '9/4' for _,_,r in places) >= 6:
        return places
