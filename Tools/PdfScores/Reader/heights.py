"""A second look at heads beyond the staff.

Old plates space ledger lines unlike the staff, so counting half spaces outward drifts by a step. Here each
nearby height is weighed by the ledger lines it needs and by where the head sits against the outermost line that
is really there."""
import numpy as np
from pitch import ledgers

WEIGHT = np.array([-3.99, 2.08, -4.93, 1.25, -.67, -.32, -.52, -.13, -.81])


def reading(ink, staff, head, raw, side, k):
    sp = staff.at(head.x)[1]
    support, last = ledgers(ink, staff, head, side*k)
    n = max(0, (k-4)//2)
    miss = (1-support)*n
    near = abs(last[0])+side*(last[1]-head.y)/(sp/2)+.09*side if last else raw
    far = k-abs(last[0]) > 2 if last else True
    _, out = ledgers(ink, staff, head, side*(k+2))
    more = bool(out and abs(out[0]) > k and side*(head.y-out[1]) > -.35*sp)
    return np.array([miss, miss/n if n else 0, abs(near-k), (near-k)**2, abs(raw-k), (raw-k)**2, far, more, n])


def foreign(ink, staff, reach=16):
    """Heights beyond this staff where a line runs along most of it. That is another staff, not ledger lines."""
    sp = staff.space
    xs = np.arange(staff.x0+sp, staff.x1-2*sp, 2*sp)
    drift = int(.35*sp)
    out = set()
    for k in [*range(-reach, -5, 2), *range(6, reach+1, 2)]:
        seen = [max(ink.across(staff.y(x, k)+d, x, x+2*sp) for d in range(-drift, drift+1)) > .8 for x in xs]
        if len(seen) > 5 and np.mean(seen) > .6:
            out.add(k)
    return out


def stacked(h, heads, page):
    """Two heads in one column are at least a third apart: a second is printed side by side."""
    if abs(h.pos) < 5:
        return
    s = page.systems[h.system].staves[h.staff]
    sp = s.at(h.x)[1]
    off = lambda q: abs(s.pos(q.x, q.y)+.09-q.pos)
    for o in heads:
        if (o is h or (o.system, o.staff) != (h.system, h.staff) or o.grace != h.grace or abs(o.x-h.x) > .3*sp
                or abs(o.pos-h.pos) not in (0, 1, 4) or off(o) >= off(h)):
            continue
        apart = (o.y-h.y)/(sp/2)
        if 1.6 < abs(apart) < 2.5:
            h.pos = o.pos+(2 if apart > 0 else -2)
            return
    for o in heads:
        if (o is h or (o.system, o.staff) != (h.system, h.staff) or o.grace != h.grace or abs(o.pos-h.pos) == 1
                or not .8*sp < abs(o.x-h.x) < 1.5*sp or off(o) >= off(h)):
            continue
        apart = (o.y-h.y)/(sp/2)
        # A second is printed side by side, the lower head on the left. Two voices may do the reverse.
        opposed = {o.stem, h.stem} == {'up', 'down'} or o.kind != h.kind
        if .7 < abs(apart) < 1.4 and (opposed or (o.x < h.x) == (apart > 0)):
            h.pos = o.pos+(1 if apart > 0 else -1)
            return


def level(heads, page):
    """Ledger lines drift from the staff's spacing slowly along a line. A head that alone sits a step off what its
    neighbours on the same side show is moved to the step they agree on."""
    raw = lambda h: page.systems[h.system].staves[h.staff].pos(h.x, h.y)+.09
    far = [h for h in heads if abs(h.pos) >= 6 and not h.grace]
    moves = []
    for h in far:
        sp = page.systems[h.system].staves[h.staff].space
        mates = [o for o in far if o is not h and (o.system, o.staff, o.pos > 0) == (h.system, h.staff, h.pos > 0)
                 and abs(o.x-h.x) < 8*sp and abs(abs(o.pos)-abs(h.pos)) <= 2]
        near = [raw(o)-o.pos for o in mates]
        # Two will do when they stand on either side and agree closely.
        flanked = len(near) == 2 and abs(near[0]-near[1]) < .2 and (mates[0].x-h.x)*(mates[1].x-h.x) < 0
        if len(near) < 3 and not flanked or np.median(np.abs(np.array(near)-np.median(near))) > .25:
            continue
        rest = raw(h)-h.pos-float(np.median(near))
        if .65 < abs(rest) < 1.35:
            moves.append((h, h.pos+(1 if rest > 0 else -1)))
    for h, pos in moves:
        if abs(pos) >= 5:
            h.pos = pos


def refine(ink, page):
    """Correct heights beyond the staff, and drop heads that belong to something this page's systems do not hold."""
    keep = []
    others = {}
    for h in page.heads:
        beyond = max(0, (abs(h.pos)-4)//2)
        if beyond >= 4 and h.ledger < .5 or beyond >= 6 and h.ledger < .85:
            # No ladder of ledger lines leads here. One may lead to the next staff.
            near = [(diff, r, pos) for r, pos, diff in h.others if diff < 1. and abs(pos) < 12]
            if not near:
                continue
            _, r, pos = min(near)
            support = ledgers(ink, page.systems[h.system].staves[r], h, pos)[0]
            if support < .5:
                continue
            h.staff, h.pos, h.ledger = r, pos, support
        if abs(h.pos) > 6:
            if (h.system, h.staff) not in others:
                others[h.system, h.staff] = foreign(ink, page.systems[h.system].staves[h.staff])
            if sum(0 < k*np.sign(h.pos) <= abs(h.pos)+2 for k in others[h.system, h.staff]) > 1:
                continue
        keep.append(h)
        if abs(h.pos) < 5:
            continue
        s = page.systems[h.system].staves[h.staff]
        p = s.pos(h.x, h.y)+.09
        side = 1 if p > 0 else -1
        c = round(abs(p))
        ks = [k for k in range(c-2, c+3) if k >= 5]
        if ks:
            h.pos = side*max(ks, key=lambda k: float(reading(ink, s, h, abs(p), side, k) @ WEIGHT))
    for h in keep:
        stacked(h, keep, page)
    level(keep, page)
    page.heads = keep
    return page
