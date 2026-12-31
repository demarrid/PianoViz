"""How high is a head beyond the staff? An experiment that heights.py does not use.

Weights fitted on songs and etudes name more single heads right than the ones in heights.py, but give fewer exact
bars: 4,200 against 4,223 of 5,475 in songs, 442 against 444 of 916 in etudes.

  python train_heights.py [collect]"""
import sys
from concurrent.futures import ProcessPoolExecutor
import cv2
import numpy as np
import bench
import clockread as R
import heights
from experiments import dev, reference
from layout import Ink
from heights import reading
from pitch import CLEF, SEMI

STORE = R.ROOT/'Saved/Omr/clock/tuning/heights3.pkl'


def rungs(ink, staff, head, side):
    """Heights, in half spaces from the middle line, of the thin lines that really stick out beside this head's column."""
    sp = staff.at(head.x)[1]
    hw = max(head.w, sp)/2
    edge = staff.y(head.x, 4*side)
    ys = np.arange(int(min(edge, head.y)-1.2*sp), int(max(edge, head.y)+1.2*sp)+1)
    left = np.array([ink.across(y, head.x-hw-.32*sp, head.x-hw-.05*sp) for y in ys])
    right = np.array([ink.across(y, head.x+hw+.05*sp, head.x+hw+.32*sp) for y in ys])
    on = np.maximum(np.minimum(left, right)*1.3, np.maximum(left, right)*.75) > .55
    out = []
    i = 0
    while i < len(ys):
        if on[i]:
            j = i
            while j+1 < len(ys) and on[j+1]:
                j += 1
            y = (ys[i]+ys[j])/2
            d = side*(edge-y)/sp                          # spaces beyond the outer staff line
            if j-i+1 <= max(3, .4*sp) and d > .5:
                if out and d-out[-1] < .45 and side < 0 or out and out[-1]-d < .45 and side > 0:
                    pass
                else:
                    out.append(d)
            i = j+1
        else:
            i += 1
    return sorted(out)


def features(ink, staff, head, raw, side, ks):
    """One row per candidate height."""
    old = np.array([reading(ink, staff, head, raw, side, k) for k in ks])
    sp = staff.at(head.x)[1]
    lines = rungs(ink, staff, head, side)
    reach = side*(staff.y(head.x, 4*side)-head.y)/sp      # spaces from the outer staff line to the head
    under = [d for d in lines if d < reach+.3]
    n = len(under)
    onto = bool(under) and abs(under[-1]-reach) <= .3
    gap = reach-under[-1] if under else reach
    count = 4+2*n+(0 if onto else 1)
    pitch_ = np.median(np.diff([0]+under)) if n else 1.   # how far apart this plate's ledger lines stand
    scaled = 4+2*reach/pitch_ if n and .7 < pitch_ < 1.6 else raw
    new = [[k == count, min(3, abs(k-count)), (k % 2 == 0) == onto, abs(k-scaled), (k-scaled)**2,
            (k % 2 == 0)*abs(gap), (k % 2 == 1)*abs(gap-.5), abs((k-4)//2-n)] for k in ks]
    return np.hstack([old, np.array(new, float)])


def matched(name):
    """(page, ink, [(events, reference bar)]) for every page, where one bar of the reading answers to one of the reference."""
    src = R.sources(name)
    song = name.startswith('ol:')
    bars, L, info = R.read(src, piano=song)
    pairs = {}
    if song:
        n = 0
        for page, (truth, _) in zip(info['pages'], R.song_truth(name[3:])):
            m = sum(len(y.bars)-1 for y in page.systems)
            if m == len(truth) and len(page.systems) == 1:
                pairs.update({n+j: b for j, b in enumerate(truth)})
            n += m
    else:
        ref = reference(name)
        pairs = {j: ref[0][i] for i, a, j, b, *_ in bench.compare(ref, (R.clean(bars), L))[2] if a == b == 1}
    n = 0
    for png, page in zip(src, info['pages']):
        m = sum(len(y.bars)-1 for y in page.systems)
        gray = cv2.imread(str(png), 0)
        if page.zoom > 1:
            gray = cv2.resize(gray, None, fx=page.zoom, fy=page.zoom, interpolation=cv2.INTER_CUBIC)
        yield page, Ink(gray), [(info['events'][k], pairs[k]) for k in range(n, n+m) if k in pairs]
        n += m


def rows_of(name):
    out = []
    for page, ink, bars in matched(name):
        for events, bar in bars:
            for e in events:
                near = [x.pitch for x in bar if abs(x.on-e.on/R.clock.Q) < .05]
                if not near:
                    continue
                inner = {h.midi for h in e.heads if abs(h.pos) < 5}
                for h in e.heads:
                    if abs(h.pos) < 5 or h.printed not in (None, h.alter) or h.shift:
                        continue
                    staff = page.systems[h.system].staves[h.staff]
                    raw = staff.pos(h.x, h.y)+.09
                    side = 1 if raw > 0 else -1
                    c = round(abs(raw))
                    ks = [k for k in range(c-2, c+3) if k >= 5]
                    good = []
                    for k in ks:
                        step = CLEF[h.clef]+side*k
                        alter = h.alter if step == h.step else R_alter(page, h, step)
                        midi = 12*(step//7+1)+SEMI[step % 7]+alter
                        good.append(midi in near and midi not in inner)
                    if sum(good) == 1:
                        X = features(ink, staff, h, abs(raw), side, ks)
                        out.append((name, ks, good.index(True), ks.index(abs(h.pos)) if abs(h.pos) in ks else -1, X, staff.space/page.zoom))
    return out


def R_alter(page, h, step):
    from pitch import SHARPS, FLATS
    f = [v for x, v in page.keys[h.system] if x <= h.x][-1]
    return 1 if step % 7 in SHARPS[:max(0, f)] else -1 if step % 7 in FLATS[:max(0, -f)] else 0


def fit(rows, l2=1e-3, steps=600, etudes=1.):
    """Softmax over the candidate heights of each head, by plain gradient descent on scaled features."""
    n = max(len(r[1]) for r in rows)
    d = rows[0][4].shape[1]
    X, M = np.zeros((len(rows), n, d)), np.zeros((len(rows), n), bool)
    y = np.array([r[2] for r in rows])
    for i, r in enumerate(rows):
        X[i, :len(r[1])] = r[4]; M[i, :len(r[1])] = True
    s = X[M].std(0)+1e-6
    X /= s
    w, v = np.zeros(d), np.zeros(d)
    a = np.arange(len(rows))
    share = np.array([r[0].startswith('ol:') for r in rows])
    weight = np.where(share, 1/max(1, share.sum()), etudes/max(1, (~share).sum()))
    weight /= weight.sum()
    for _ in range(steps):
        z = np.where(M, X @ w, -1e9)
        p = np.exp(z-z.max(1, keepdims=True)); p /= p.sum(1, keepdims=True)
        g = weight @ (X[a, y]-(p[..., None]*X).sum(1))-l2*w
        v = .9*v+g
        w = w+.5*v
    return w/s


def right(rows, w):
    return np.array([int(np.argmax(r[4] @ w)) == r[2] for r in rows])


if __name__ == '__main__':
    if 'collect' in sys.argv or not STORE.exists():
        with ProcessPoolExecutor(14) as pool:
            R.evidence.save(STORE, [r for o in pool.map(rows_of, ['ol:'+s for s in R.olimpic_songs()]+list(dev)) for r in o])
    rows = R.evidence.load(STORE)
    songs = sorted({r[0] for r in rows})
    now = np.array([r[2] == r[3] for r in rows])
    held = np.zeros(len(rows), bool)
    for k in range(5):
        test = np.array([songs.index(r[0]) % 5 == k for r in rows])
        w = fit([r for r, t in zip(rows, test) if not t])
        held[test] = right([r for r, t in zip(rows, test) if t], w)
    song = np.array([r[0].startswith('ol:') for r in rows])
    small = np.array([r[5] < 16 for r in rows])
    for what, m in (('songs', song), ('small scans', small), ('etudes', ~song)):
        print(f'{what:12} {m.sum():6} heads beyond the staff, now right {now[m].mean():.4f}, held out {held[m].mean():.4f}')
    print('WEIGHT = np.array(['+', '.join(f'{v:.3g}' for v in fit(rows))+'])')
