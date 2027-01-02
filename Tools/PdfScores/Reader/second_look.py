"""Challenge uncertain symbols only after the surrounding bars have established a meter."""
from collections import defaultdict
from copy import copy
from dataclasses import replace
import clock
from clock import Q


def supported(n, lengths, signs, fit, meters):
    """Require independent evidence. Avoid pickups, isolated signatures and contested runs."""
    length = lengths[n]
    if length not in meters or signs[n][0] not in (None, length):
        return False
    col = meters.index(length)
    votes = 0
    for step in (-1, 1):
        for d in range(1, 6):
            j = n + step*d
            if not 0 <= j < len(lengths) or lengths[j] != length or signs[j][0] not in (None, length):
                break
            if signs[max(j, j-step)][1] and signs[j][0] != signs[j-step][0]:
                break
            row = fit[j]
            low = min(row)
            if low < 16 and max(row)-low > 2:
                votes += 1 if row[col] <= low+1 else -1 if row[col] > low+4 else 0
    return votes >= (1 if signs[n][0] else 2)


def beam_ends(events, beams, sp):
    """A stroke may continue into another voice. A beam end can meet it before its tip.

    Require the opposite end on a hollow partner, on the same staff, with both stems
    pointing towards the beam. A beam already accounted for by two tips stays put.
    """
    owners = defaultdict(list)
    for e in events:
        for k in e.beams:
            if k >= 0:
                owners[k].append(e)
    for k, group in owners.items():
        if len(group) != 1:
            continue
        a = group[0]
        if not a.heads or not all(clock.hollow(h) for h in a.heads):
            continue
        anchor = next((h.line for h in a.heads if h.line), None)
        if not anchor:
            continue
        l, t, r, b = beams[k]
        start, end = (l, r) if anchor.x < (l+r)/2 else (r, l)
        if abs(anchor.x-start) > .5*sp:
            continue
        for e in events:
            if e is a or e.staff != a.staff or e.stem != a.stem or e.beams or not e.heads:
                continue
            if not all(clock.hollow(h) for h in e.heads):
                continue
            line = next((h.line for h in e.heads if h.line), None)
            if not line or abs(line.x-end) > .5*sp:
                continue
            if not (line.top <= (t+b)/2 <= line.low):
                continue
            if not all((h.y-(t+b)/2)*e.stem > sp for h in e.heads):
                continue
            # As in clock.tremolo, a stroke shared with a different note value on
            # this staff is not a free tremolo stem. Recheck after each staff change.
            if any(o is not e and o.staff == e.staff and not clock.hollow(h) and h.line
                   and abs(h.line.x-line.x) < .38*sp and line.top <= h.y <= line.low
                   for o in events for h in o.heads):
                continue
            yield e, k


def rebuild(heads, rests, system, beams):
    """Reuse the same measured stems, votes, dots and token evidence as clock.events."""
    by = defaultdict(list)
    for h in sorted(heads, key=lambda h: h.x):
        by[h.staff].append(h)
    ev = []
    for row, hs in by.items():
        sp = system.staves[row].space
        ev.extend(clock.chord(g, row, sp, beams) for g in clock.stems(hs, sp))
    ev.extend(replace(e, free=(), group=-1, skipped=False) for e in rests)
    for e, k in beam_ends(ev, beams, system.staves[0].space):
        e.beams = e.beams | {k}
    clock.tremolo(ev)
    return ev


def alternatives(events, heads, rests, faint, missing, length, sp, used):
    for h in heads:
        if h.box in used:
            continue
        shared = h.line and any(g is not h and g.line is h.line and g.staff == h.staff for g in heads)
        for row, pos, diff in h.others:
            if diff <= 2. and not shared:
                other = copy(h)
                other.staff, other.pos = row, pos
                yield 'staff', h, 2.5+3*diff, [other if g is h else g for g in heads], rests
        # A cheap deletion is not evidence. Require a competing rest on the very same ink.
        if (len(heads) > 1 and not h.line and h.conf < .55 and
                any(r.staff == h.staff and r.rest_box and r.rest_box[0] < h.x < r.rest_box[2]
                    and r.rest_box[1] < h.y < r.rest_box[3] for r in rests + missing)):
            yield 'drop', h, 2+5*h.conf, [g for g in heads if g is not h], rests
    # Two quick notes a step apart can stand as close as the two heads of a second.
    for h in heads:
        g = next((g for g in heads if g is not h and h.line and g.line is h.line and g.staff == h.staff), None)
        if (g is None or h.box in used or h.grace or sum(o.line is h.line for o in heads) != 2 or abs(g.pos-h.pos) != 1
                or not {g.kind, h.kind} <= {'16th', '32nd', '64th'} or abs(g.x-h.x) < 1.2*sp or (h.line.x-h.x)*h.line.way > 0):
            continue
        other = copy(h)
        other.line, other.apart = None, True
        yield 'part', h, 2., [other if o is h else o for o in heads], rests
    for h in faint:
        if not h.line or h.box in used or any(abs(h.x-g.x) < .5*sp and abs(h.y-g.y) < .4*sp for g in heads):
            continue
        yield 'restore', h, 4-5*h.conf, heads+[h], rests
    for e in rests:
        if e.conf < .7 and e not in used:
            yield 'drop-rest', e, 1+2*e.conf, heads, [r for r in rests if r is not e]
    for e in missing:
        if e not in used:
            yield 'restore-rest', e, 3-4*e.conf, heads, rests+[e]
    # One continuous opposing voice supplies a beat for each hollow chord.
    # A pair with its own tremolo beam already has its expansion. Never erase it.
    for row in {e.staff for e in events}:
        own = sorted((e for e in events if e.staff == row), key=lambda e: e.x)
        other = sorted((e for e in events if e.staff != row and not e.skipped), key=lambda e: e.x)
        if len(own) < 2 or len(own) != len(other) or len(own)*Q != length:
            continue
        if not all(e.heads and not e.shake and not e.beams and all(h.kind == 'half' and h.box not in used for h in e.heads)
                   for e in own):
            continue
        if not all(abs(e.x-z.x) < sp and max(z.values, key=z.values.get) == Q for e, z in zip(own, other)):
            continue
        changed = []
        for h in heads:
            g = copy(h)
            if h.staff == row:
                g.kind, g.dist, g.shell = 'quarter', {'quarter': 1.}, False
            changed.append(g)
        yield 'quarters', own[0].heads[0], 5., changed, rests


def review(system, beams, ev, heads, faint, missing, length, cost, sp, C, settle):
    rests = [e for e in ev if not e.heads]
    edits, used = [], set()
    for _ in range(3):
        if cost <= C.get('strain', 6.):
            break
        best, win = cost, None
        # Rebuilding alone can repair a missed endpoint. Price that interpretation
        # even when a staff change is also needed before the pair becomes visible.
        if not edits and any(beam_ends(ev, beams, sp)):
            trial = rebuild(heads, rests, system, beams)
            c = settle(trial, length, sp, C, tentative=True)
            if c+2 < best:
                best = c+2
                win = trial, heads, rests, c, next(beam_ends(ev, beams, sp))[0], 'beam', 2.
        proposals = alternatives(ev, heads, rests, faint, missing, length, sp, used)
        if C.get('joint_presence',False) or C.get('joint_pitch',False): proposals=list(proposals)
        for kind, symbol, price, hs, rs in proposals:
            if price >= best:
                continue
            trial = rebuild(hs, rs, system, beams)
            if sum(bool(e.shake) for e in trial) > sum(bool(e.shake) for e in ev):
                price += 2.
            # Reject edits that would themselves need the wide search.
            c = settle(trial, length, sp, C, tentative=True)
            if c+price < best:
                best = c+price
                win = trial, hs, rs, c, symbol, kind, price
        if C.get('joint_presence',False):
            from joint_candidates import supported_pairs
            for pair,hs,rs in supported_pairs(proposals,heads,rests):
                if pair.price>=best:
                    continue
                trial=rebuild(hs,rs,system,beams)
                if sum(bool(e.shake) for e in trial)!=sum(bool(e.shake) for e in ev):
                    continue
                c=settle(trial,length,sp,C,tentative=True)
                if c+pair.price<best:
                    best=c+pair.price
                    win=trial,hs,rs,c,pair,'joint-presence',pair.price
        if C.get('joint_pitch',False):
            from joint_candidates import staff_pairs
            for pair,hs,rs in staff_pairs(proposals,heads,rests,sp):
                if pair.price>=best:
                    continue
                trial=rebuild(hs,rs,system,beams)
                if sum(bool(e.shake) for e in trial)!=sum(bool(e.shake) for e in ev):
                    continue
                c=settle(trial,length,sp,C,tentative=True)
                if c+pair.price<best:
                    best=c+pair.price
                    win=trial,hs,rs,c,pair,'joint-staff',pair.price
        if win is None:
            break
        ev, heads, rests, c, symbol, kind, price = win
        edits.append((kind, round(symbol.x), round(cost, 2), round(c, 2), round(price, 2)))
        if kind in ('joint-presence','joint-staff'):
            used.update(getattr(x,'box',x) for x in symbol.members)
        else: used.add(getattr(symbol, 'box', symbol))
        cost = c
    return ev, heads, cost, edits


def revisit(pages, spare, items, lengths, costs, signs, fit, meters, C, settle, known, tell):
    n, changes = 0, {}
    for page, missing in zip(pages, spare):
        by, faint = defaultdict(list), defaultdict(list)
        beams = [d['xyxy'] for d in page.dets if d['cls'] == 'beam' and d['conf'] > .3]
        for h in page.heads:
            if not h.grace:
                by[h.system, h.bar].append(h)
        for h in getattr(page, 'reserve', []):
            faint[h.system, h.bar].append(h)
        changed = False
        for i, sy in enumerate(page.systems):
            for j in range(len(sy.bars)-1):
                tell(.8+.2*n/len(items))
                ev, sp = items[n]
                if (costs[n] > C.get('strain', 6.) and by[i, j] and
                        (known or supported(n, lengths, signs, fit, meters))):
                    result = review(sy, beams, ev, by[i, j], faint[i, j], missing[i, j],
                                    round(lengths[n]*Q), costs[n], sp, C, settle)
                    if result[3]:
                        items[n] = result[0], sp
                        by[i, j], costs[n], changes[n] = result[1:]
                        changed = True
                n += 1
        if changed:
            page.heads = sorted([h for h in page.heads if h.grace] + [h for hs in by.values() for h in hs],
                                key=lambda h: (h.system, h.bar, h.x))
    return changes
