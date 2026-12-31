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


def refine(ink, page):
    """Correct heights beyond the staff, and drop heads that belong to something this page's systems do not hold."""
    keep = []
    others = {}
    for h in page.heads:
        beyond = max(0, (abs(h.pos)-4)//2)
        if beyond >= 4 and h.ledger < .5 or beyond >= 6 and h.ledger < .85:
            continue                                         # no ladder of ledger lines leads here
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
    page.heads = keep
    return page
