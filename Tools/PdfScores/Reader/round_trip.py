"""Compare a scanned page with the sheet that the game draws from its reading.

  python round_trip.py HASH|NAME CAPTURE OUT [page=1] [first=0]     CAPTURE is a folder of -ProbeSheet: line000.png ... and
                                                                lines.txt, first its line that opens the page

The systems are aligned by staff lines and bar lines, and inside a bar by a small stretch of the columns, so a different
spacing is not an error but a missing sign is. What is left over is measured both ways in square staff spaces:
printed ink that the drawing has nowhere near, and drawn ink that the page has nowhere near. Bars that cannot be aligned
count as wholly wrong. Writes system*.png, worst.png and residual.json."""
import json, sys
from pathlib import Path
import cv2
import numpy as np
import clockread as R, marks

SP = 16                                                     # pixels for a staff space in the comparison
NEAR = .55                                                  # ink this close to other ink, in staff spaces, is explained


def lines_of(folder):
    out = []
    for row in (folder/'lines.txt').read_text().split('\n'):
        w = row.split()
        if w and w[0] == 'line':
            q = dict(zip(w[5::2], map(float, w[6::2])))
            out.append(dict(q, first=int(w[3]), last=int(w[4]), image=folder/f'line{int(w[1]):03}.png'))
    return out


def drawn(line):
    im = cv2.imread(str(line['image']), cv2.IMREAD_UNCHANGED)
    ink = (im[:, :, :3].mean(2) < 128).astype(np.uint8)
    k = SP/line['space']
    return cv2.resize(ink, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k != 1 else ink


def bar_lines(ink, top, low, want):
    """Columns where ink runs from the top of the upper staff to the foot of the lower one, thick lines as one."""
    full = ink[int(top)+2:int(low)-1].mean(0) > .97
    x = np.flatnonzero(full)
    groups = np.split(x, np.flatnonzero(np.diff(x) > .9*SP)+1) if len(x) else []
    return [(int(g[0]), int(g[-1])) for g in groups]


def unwarp(m, sy, edges, height, treble, bass, width):
    """The page's system in the frame of the drawing: staves level, bars as wide as the drawn ones."""
    xs = np.arange(width, dtype=np.float32)
    sx = np.interp(xs, [e[0] for e in edges], [e[1] for e in edges])
    k = np.median(np.diff([e[1] for e in edges])/np.maximum(1, np.diff([e[0] for e in edges])))
    sx = np.where(xs < edges[0][0], edges[0][1]+(xs-edges[0][0])*k, np.where(xs > edges[-1][0], edges[-1][1]+(xs-edges[-1][0])*k, sx))
    mid = []
    for s in (sy.staves[0], sy.staves[-1]):
        mid.append((np.interp(sx, s.x, s.top)+2*np.interp(sx, s.x, np.broadcast_to(s.sp, np.shape(s.x))), np.interp(sx, s.x, np.broadcast_to(s.sp, np.shape(s.x)))))
    ys = np.arange(height, dtype=np.float32)[:, None]
    (t, a), (b, c) = mid
    foot, head = treble+2*SP, bass-2*SP                      # the staves keep their size and the space between them gives
    f = (ys-foot)/(head-foot)
    y = np.where(f < 0, t+(ys-treble)/SP*a, np.where(f > 1, b+(ys-bass)/SP*c, t+2*a+f*(b-2*c-t-2*a)))
    return (cv2.remap((m > 0).astype(np.float32), np.broadcast_to(sx.astype(np.float32), y.shape).copy(), y.astype(np.float32), cv2.INTER_LINEAR) > .4).astype(np.uint8)


def without_lines(ink, treble, bass):
    out = ink.copy()
    for mid in (treble, bass):
        for k in range(-2, 3):
            y = int(round(mid+k*SP))
            zone = slice(max(0, y-4), y+5)
            above, below = ink[max(0, y-5)], ink[min(len(ink)-1, y+5)]
            keep = (above | below).astype(bool)
            keep = cv2.dilate(keep.astype(np.uint8)[None], np.ones((1, 3), np.uint8))[0].astype(bool)
            out[zone][:, ~keep] = 0
    return out


def stretch(a, b, reach=int(1.6*SP)):
    """For each column of b, the column of a that lines up with it. Moves by a pixel a time and stays within reach."""
    def print_of(m):
        q = cv2.resize(m.astype(np.float32), (m.shape[1], max(1, m.shape[0]//8)), interpolation=cv2.INTER_AREA)
        return cv2.GaussianBlur(q, (0, 0), 1.6)
    A, B = print_of(a), print_of(b)
    n = b.shape[1]
    shift = np.arange(-reach, reach+1)
    cost = np.full((n, len(shift)), 0., np.float32)
    for j, d in enumerate(shift):
        x = np.clip(np.arange(n)+d, 0, a.shape[1]-1)
        cost[:, j] = np.abs(A[:, x]-B).sum(0)+.002*abs(d)
    best = np.empty_like(cost); back = np.zeros(cost.shape, np.int8)
    best[0] = cost[0]+.05*np.abs(shift)
    for i in range(1, n):
        p = best[i-1]
        left, right = np.r_[np.inf, p[:-1]]+.12, np.r_[p[1:], np.inf]+.12
        back[i] = np.where((p <= left) & (p <= right), 0, np.where(left < right, -1, 1))
        best[i] = cost[i]+np.minimum(p, np.minimum(left, right))
    j = int(np.argmin(best[-1]+.05*np.abs(shift))); out = np.zeros(n, int)
    for i in range(n-1, -1, -1):
        out[i] = np.clip(i+shift[j], 0, a.shape[1]-1)
        j = np.clip(j+back[i][j], 0, len(shift)-1)
    return out


def left_over(a, b):
    """Ink of a that has no ink of b within NEAR."""
    far = cv2.distanceTransform(1-b, cv2.DIST_L2, 5) if b.any() else np.full(a.shape, 9999, np.float32)
    return ((a > 0) & (far > NEAR*SP)).astype(np.uint8)


def compare(h, capture, out, page=1, first=0):
    out.mkdir(parents=True, exist_ok=True)
    png = (sorted((R.ROOT/'Saved/Omr/clock/pdf'/h).glob('*.png')) if len(h) == 32 else R.sources(h))[page-1]
    p = R.page_of(png, R.cached(png))[0]
    m = marks.ink_of(png, p)
    rows, cells = [], []
    for n, (sy, line) in enumerate(zip(p.systems, lines_of(capture)[first:])):
        ink = drawn(line)
        k = SP/line['space']
        treble, bass = (line['top']+line['treble']*line['space'])*k, (line['top']+line['bass']*line['space'])*k
        found = bar_lines(ink, treble-2*SP, bass+2*SP, len(sy.bars))
        want = [float(b) for b in sy.bars]
        while len(want) > max(2, len(found)) and min(np.diff(want)) < 2*sy.staves[0].space:      # two thick strokes are one line
            del want[int(np.argmin(np.diff(want)))+1]
        starts = [g[0] for g in found]
        if len(found) != len(want):                          # keep the drawn lines that fit the printed ones best
            print(f'system {n+1}: page has {len(want)} bar lines, drawing {len(found)}')
            if len(found) < len(want):
                rows += [dict(system=n+1, bar=line['first']+i+1, aligned=False) for i in range(len(want)-1)]
                continue
            scale = (starts[-1]-starts[0])/(want[-1]-want[0])
            starts = [min(starts, key=lambda s: abs(s-starts[0]-(w-want[0])*scale)) for w in want]
        source = unwarp(m, sy, list(zip(starts, want)), ink.shape[0], treble, bass, ink.shape[1])
        a, b = without_lines(source, treble, bass), without_lines(ink, treble, bass)
        # a neighbouring system or the words of a title are not this system's
        columns = np.arange(ink.shape[1])
        for i in range(len(want)-1):
            l, r = starts[i]+3, starts[i+1]-2
            if i == 0:
                l = starts[0]+3
            q = stretch(a[:, l:r], b[:, l:r], int((3.2 if i == 0 else 1.6)*SP))
            columns[l:r] = l+q
        a, shown = a[:, columns], source[:, columns]
        gap = [abs((sy.staves[0].top.mean())-(o.staves[-1].top.mean()+4*o.staves[-1].space)) for o in p.systems if o is not sy and o.staves[-1].top.mean() < sy.staves[0].top.mean()]
        under = [abs((o.staves[0].top.mean())-(sy.staves[-1].top.mean()+4*sy.staves[-1].space)) for o in p.systems if o is not sy and o.staves[0].top.mean() > sy.staves[0].top.mean()]
        reach = lambda g: int((min(g)/sy.staves[0].space*.5 if g else 7)*SP)
        lo, hi = max(0, int(treble-2*SP)-min(reach(gap), 8*SP)), min(ink.shape[0], int(bass+2*SP)+min(reach(under), 8*SP))
        a[:lo] = 0; a[hi:] = 0
        lost, more = left_over(a, b), left_over(b, a)
        overlay = np.full(ink.shape+(3,), 255, np.uint8)
        overlay[(ink > 0) | (shown > 0)] = (205, 205, 205)
        overlay[(a > 0) & (b > 0)] = (120, 120, 120)
        overlay[lost > 0] = (40, 40, 230)
        overlay[more > 0] = (230, 120, 30)
        top, low = max(0, lo-4), min(ink.shape[0], hi+4)
        pad = np.full((26, ink.shape[1], 3), 235, np.uint8)
        block = []
        for title, q in (('Page', cv2.cvtColor(255-255*source, cv2.COLOR_GRAY2BGR)), ('PianoViz', cv2.cvtColor(255-255*ink, cv2.COLOR_GRAY2BGR)),
                         ('Difference: red is missing from the drawing, blue is not on the page', overlay)):
            head = pad.copy()
            cv2.putText(head, title, (8, 18), cv2.FONT_HERSHEY_SIMPLEX, .5, (40, 40, 40), 1, cv2.LINE_AA)
            block += [head, q[top:low]]
        cv2.imwrite(str(out/f'system{n+1}.png'), np.vstack(block))
        for i in range(len(want)-1):
            l, r = starts[i], starts[i+1]
            row = dict(system=n+1, bar=line['first']+i+1, aligned=True, missing=round(float(lost[:, l:r].sum())/SP**2, 2),
                       extra=round(float(more[:, l:r].sum())/SP**2, 2), ink=round(float(a[:, l:r].sum())/SP**2, 2))
            rows.append(row)
            cells.append((row['missing']+row['extra'], row, np.vstack([cv2.cvtColor(255-255*source, cv2.COLOR_GRAY2BGR)[top:low, l:r],
                                                                       cv2.cvtColor(255-255*ink, cv2.COLOR_GRAY2BGR)[top:low, l:r], overlay[top:low, l:r]])))
    cells.sort(key=lambda c: -c[0])
    sheet, x, tall = [], 0, max([c[2].shape[0] for c in cells[:16]] or [1])+24
    for _, row, im in cells[:16]:
        cell = np.full((tall, im.shape[1]+10, 3), 235, np.uint8)
        cv2.putText(cell, f"{row['bar']}: -{row['missing']} +{row['extra']}", (2, 16), cv2.FONT_HERSHEY_SIMPLEX, .42, (0, 0, 0), 1, cv2.LINE_AA)
        cell[24:24+im.shape[0], :im.shape[1]] = im
        sheet.append(cell)
    if sheet:
        cv2.imwrite(str(out/'worst.png'), np.hstack(sheet))
    good = [r for r in rows if r['aligned']]
    total = dict(bars=len(rows), aligned=len(good), printed=round(sum(r['ink'] for r in good), 1), missing=round(sum(r['missing'] for r in good), 1),
                 extra=round(sum(r['extra'] for r in good), 1), clean=sum(r['missing']+r['extra'] < .35 for r in good))
    (out/'residual.json').write_text(json.dumps(dict(total=total, bars=rows), indent=1))
    print(total)
    return rows


if __name__ == '__main__':
    more = dict(a.split('=') for a in sys.argv[4:])
    rows = compare(sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]), int(more.get('page', 1)), int(more.get('first', 0)))
    for r in sorted((r for r in rows if r['aligned']), key=lambda r: -r['missing']-r['extra'])[:14]:
        print(r)
