"""A second look at heads beyond the staff.

Old plates space ledger lines unlike the staff, so counting half spaces outward drifts by a step. Here each
nearby height is weighed by the ledger lines it needs and by where the head sits against the outermost line that
is really there."""
import numpy as np
from pitch import THICK, ledgers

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


GAP, FIRST, THROUGH, BESIDE = (.72, 1.5), .62, .24, (.34, .7)    # staff spaces: between two lines, from the staff to the first, and from a line to a head's middle


def rungs(ink, x, half, edge, end, y, side, sp):
    """Ledger lines between two heights, seen where they stick out of a column of heads. The line a head sits on may be
    cut short on one side, but then it runs on under the head."""
    lo, hi = max(0, int(min(edge, end))), min(ink.h, int(max(edge, end))+1)
    if hi <= lo:
        return []

    def share(a, b):
        a, b = max(0, int(round(a))), min(ink.w, int(round(b)))
        return (ink.row[lo:hi, b]-ink.row[lo:hi, a])/(b-a) if b > a else np.zeros(hi-lo)
    left = np.maximum(share(x-half-.3*sp, x-half-.06*sp), share(x-half-.18*sp, x-half-.03*sp))
    right = np.maximum(share(x+half+.06*sp, x+half+.3*sp), share(x+half+.03*sp, x+half+.18*sp))
    before = (np.arange(lo, hi)-y)*side/sp                       # how far the head lies beyond this row

    def strokes(on):
        turns = np.flatnonzero(np.diff(np.concatenate([[False], on, [False]]).astype(int)))
        return [(a, b) for a, b in zip(turns[::2], turns[1::2]) if b-a < THICK*sp]
    # a head of the same chord on the other side of the stem is no line, so the line has to be thin where it sticks out
    alone = np.zeros(hi-lo, bool)
    for out in (left, right):
        for a, b in strokes(out > .8):
            alone[a:b] = 0 < a and b < hi-lo
    sat = alone & (share(x-.35*half, x+.35*half) > .9) & (before > .3) & (before < .75)
    return [lo+(a+b-1)/2 for a, b in strokes((np.minimum(left, right) > .6) | sat)]


def counted(ink, staff, h, side):
    """The height a head must have by the ledger lines that lead to it, or None where they do not say so clearly.

    Counting does not drift, however wide the plate spaces these lines. Every line from the staff outward has to be there,
    and the head has to lie on the last one, right beside it or right before it."""
    sp = staff.at(h.x)[1]
    edge = staff.y(h.x, 4*side)
    ladder = [edge]
    for y in sorted(rungs(ink, h.x, max(h.w, .7*sp)/2, edge-.45*side*sp, h.y-.75*side*sp, h.y, side, sp), key=lambda y: -side*y):
        if not (GAP[0] if len(ladder) > 1 else FIRST) < (ladder[-1]-y)*side/sp < GAP[1]:
            return None
        ladder.append(y)
    beyond = (ladder[-1]-h.y)*side/sp
    k = 4+2*(len(ladder)-1)
    if k == 6 and abs(ladder[1]-edge) < GAP[0]*sp and beyond < .45:
        return None                                              # so near to the staff it may be the edge of a head on it
    if abs(beyond) < THROUGH:
        return side*k
    if BESIDE[0] < abs(beyond) < BESIDE[1] and (beyond > 0 or k > 4):
        return side*(k+(1 if beyond > 0 else -1))
    return None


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


MARGIN = 4                                    # staff spaces from the picture's edge where a neighbouring staff may be cut off


def cut(ink, staff, side, reach=22):
    """Heights beyond this staff with a line along nearly all of it. At the edge of a picture that is the last line of a
    staff the picture does not hold, such as the singer's."""
    sp = staff.space
    xs = np.arange(staff.x0+sp, staff.x1-2*sp, 2*sp)
    drift = int(.35*sp)
    return [k for k in range(6*side, (reach+1)*side, side) if len(xs) > 5 and
            np.mean([max(ink.across(staff.y(x, k)+d, x, x+2*sp) for d in range(-drift, drift+1)) > .8 for x in xs]) > .85]


def doubt(heads, page):
    """Two heads of one column cannot be neighbours, so where counting says so it was wrong about one of them."""
    sure = [h for h in heads if getattr(h, 'sure', False)]
    for h in sure:
        sp = page.systems[h.system].staves[h.staff].space
        h.clash = any(o is not h and (o.system, o.staff, o.grace) == (h.system, h.staff, h.grace) and abs(o.x-h.x) < .4*sp
                      and abs(o.pos-h.pos) == 1 for o in sure)
    for h in sure:
        if h.clash:
            h.sure, h.pos = False, h.before


def stacked(h, heads, page):
    """Two heads in one column are at least a third apart: a second is printed side by side."""
    if abs(h.pos) < 5 or getattr(h, 'sure', False):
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
        if getattr(h, 'sure', False):
            continue
        sp = page.systems[h.system].staves[h.staff].space
        mates = [o for o in far if o is not h and (o.system, o.staff, o.pos > 0) == (h.system, h.staff, h.pos > 0)
                 and abs(o.x-h.x) < 8*sp and abs(abs(o.pos)-abs(h.pos)) <= 2]
        near = [raw(o)-o.pos for o in mates]
        # Two will do when they stand on either side and agree closely.
        flanked = len(near) == 2 and abs(near[0]-near[1]) < .3 and (mates[0].x-h.x)*(mates[1].x-h.x) < 0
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
    others, edges = {}, {}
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
            s, side = page.systems[h.system].staves[h.staff], 1 if h.pos > 0 else -1
            if (h.y if side > 0 else ink.h-h.y) < MARGIN*s.space:
                if (h.system, h.staff, side) not in edges:
                    edges[h.system, h.staff, side] = cut(ink, s, side)
                away = min((abs(abs(k)-abs(h.pos)) for k in edges[h.system, h.staff, side]), default=99)
                beyond = any(abs(k) < abs(h.pos) for k in edges[h.system, h.staff, side])
                # On or right beside that line, or near it with no full ladder from here: a head of the other staff.
                if away < 2 or away < 6 and h.ledger < (.95 if beyond else .8):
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
        k = counted(ink, s, h, side)
        h.sure = k is not None
        if h.sure:
            h.pos, h.before = k, h.pos
    doubt(keep, page)
    for h in keep:
        stacked(h, keep, page)
    level(keep, page)
    page.heads = keep
    return page


def screened_candidates(page):
    """Find confident recognized solid heads absent from geometry, but sharing
    the measured endpoint of an already accepted stem.

    This cheap screen does not read the image. The later ledger and line
    checks decide whether the rejected symbol can really be a chord head.
    """
    if not page.systems:
        return
    from collections import defaultdict
    existing = {tuple(h.box) for h in [*page.heads, *getattr(page, 'reserve', [])]}
    sp = float(np.median([s.space for sy in page.systems for s in sy.staves]))
    columns = defaultdict(list)
    for h in page.heads:
        if not h.grace and h.line and h.conf >= .75 and h.kind in ('quarter','eighth','16th','32nd','64th','128th'):
            columns[round(h.x/sp)].append(h)
    for d in page.dets:
        if (d['conf'] < .75 or d['cls'] not in ('note_quarter','note_eighth','note_16th','note_32nd','note_64th','note_128th')
                or tuple(d['xyxy']) in existing or d.get('twin')
                or d.get('attrs', {}).get('grace', '<na>') != '<na>'):
            continue
        l,t,r,b = d['xyxy']
        x,y = (l+r)/2, (t+b)/2
        for a in (h for k in range(round(x/sp)-1,round(x/sp)+2) for h in columns[k]):
            s = page.systems[a.system].staves[a.staff]
            unit = s.at(x)[1]
            line = a.line
            if (a.kind != d['cls'][5:] or abs(x-a.x) > .28*unit
                    or not 1.5*unit <= abs(y-a.y) <= 4.5*unit
                    or not .32*unit <= (line.x-x)*line.way <= .92*unit
                    or (y-a.y)*line.way <= 0
                    or abs(y-(line.low if line.way > 0 else line.top)) > .65*unit
                    or abs(s.pos(x,y)) < 7):
                continue
            yield d,a
            break


def restore_screened(page, gray):
    """Two long beam strokes can look like a foreign staff in dense passages.

    Re-admit a confidently detected ledger head only when the ink supports its
    height, two (not a full set of) long rules were responsible for screening,
    it shares an actual stem with a known head, and no nearby staff owns it.
    Neither missing pitches nor noteheads are inferred from music context.
    """
    found = list(screened_candidates(page))
    if not found:
        return 0
    from layout import Ink
    from pitch import heads
    import cv2
    im = gray()
    if im is None:
        return 0
    zoom = getattr(page,'zoom',1) or 1
    if zoom != 1:
        im = cv2.resize(im,None,fx=zoom,fy=zoom,interpolation=cv2.INTER_CUBIC)
    ink = Ink(im)
    others = {}
    recovered = []
    for d,a in found:
        hs = heads(ink,page.systems,[d],floor=.75)
        if not hs:
            continue
        h = hs[0]
        if ((h.system,h.staff,h.bar) != (a.system,a.staff,a.bar) or h.grace or h.ledger < .95
                or abs(h.off) > .3 or not 7 <= abs(h.pos) <= 14):
            continue
        st = page.systems[h.system].staves[h.staff]
        sp = st.at(h.x)[1]
        if any(s is not st and abs(s.pos(h.x,h.y)) < 7 for sy in page.systems for s in sy.staves+sy.ossia):
            continue
        key = h.system,h.staff
        if key not in others:
            others[key] = foreign(ink,st)
        if sum(0 < k*np.sign(h.pos) <= abs(h.pos)+2 for k in others[key]) != 2:
            continue
        w,q = max(1.,.24*h.w),max(1.,.2*h.h)
        core = ink.m[max(0,int(h.y-q)):int(h.y+q)+1,max(0,int(h.x-w)):int(h.x+w)+1]
        if not core.size or core.mean() < .85:
            continue
        if any(abs(o.x-h.x)<.45*sp and abs(o.y-h.y)<.42*sp for o in page.heads+recovered):
            continue
        h.line = a.line
        h.core = float(core.mean())
        h.stem = 'up' if a.line.way>0 else 'down'
        h.line.heads += 1
        recovered.append(h)
    page.heads = sorted(page.heads+recovered,key=lambda h:(h.system,h.bar,h.x))
    return len(recovered)
