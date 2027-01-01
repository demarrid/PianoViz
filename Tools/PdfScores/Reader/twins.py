"""Printed symbols the detector passed over, found as copies of the ones it is sure of on the same page.

A plate repeats its own punches. A solid head standing on a stem, or a sign directly beside its head, that looks just
like the certain ones of its page is the same symbol. Nothing is taken from another bar: the ink at the place itself
has to match, and the stem or the head has to be there already."""
from functools import lru_cache
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from pitch import iou

FONTS = Path(__file__).resolve().parents[3]/'Content/Fonts'
SOLID = ('quarter', 'eighth', '16th', '32nd')
HEAD, SIGN = .87, .78                                # likeness asked of a head, and of an accidental
SURE, FEW = .9, 20                                   # what counts as a certain head, and how many a page must show
SIGNS = dict(sharp=(1.35, .5, 0.), natural=(1.45, .42, 0.), flat=(1.2, .45, -.55))     # half height, half width, rise


def smooth(gray, sp):
    return cv2.GaussianBlur(gray, (0, 0), .06*sp).astype(np.float32)


def likeness(g, places, w, h, least):
    """How much every point of the page looks like the median of these places."""
    crops = [g[y-h:y+h+1, x-w:x+w+1] for x, y in places]
    crops = [q for q in crops if q.shape == (2*h+1, 2*w+1)][:80]
    out = np.full(g.shape, -1., np.float32)
    if len(crops) >= least:
        r = cv2.matchTemplate(g, np.median(np.array(crops), 0).astype(np.float32), cv2.TM_CCOEFF_NORMED)
        out[h:h+r.shape[0], w:w+r.shape[1]] = r
    return out


def middle(d):
    l, t, r, b = d['xyxy']
    return (l+r)/2, (t+b)/2


def holds(stroke, x, y, others, sp):
    """Whether a head at this place can hang on the stroke, given the heads already seen on it.

    A hook or a short second beam is as black as a head, but it stands at the far end of a stem that has its head."""
    if not .38*sp < abs(stroke.x-x) < .9*sp or not stroke.top-.5*sp < y < stroke.low+.5*sp:
        return False
    if max(y-stroke.top, stroke.low-y) < 1.6*sp:
        return False
    on = [oy for ox, oy in others if .3*sp < abs(stroke.x-ox) < .95*sp and stroke.top-.6*sp < oy < stroke.low+.6*sp]
    return not on or min(abs(oy-y) for oy in on) < 1.7*sp


def missed_heads(gray, mask, systems, dets):
    """Detections for solid heads on a stem that the page's own heads vouch for."""
    from stemlines import lines, thin
    notes = [d for d in dets if d['cls'].startswith('note_') and d['conf'] > .08]
    sure = [d for d in notes if d['conf'] > SURE and d['cls'][5:] in SOLID and d['attrs'].get('grace', '<na>') == '<na>']
    if not systems or len(sure) < FEW:
        return []
    staves = [s for y in systems for s in y.staves]
    sp = float(np.median([s.space for s in staves]))
    g = smooth(gray, sp)
    # Heads on a line, in a space and off the staff have different surroundings.
    groups = {}
    for d in sure:
        x, y = middle(d)
        p = min((s.pos(x, y) for s in staves), key=abs)
        groups.setdefault(round(p) % 2 if abs(p) < 5 else 2, []).append((round(x), round(y)))
    best = np.max([likeness(g, v, int(.85*sp), int(.62*sp), 4) for v in groups.values()], 0)
    side = int(.5*sp) | 1
    peaks = (best == cv2.dilate(best, np.ones((side, side)))) & (best > HEAD)
    if not peaks.any():
        return []
    edges = [(b, min(s.mid() for s in y.staves)-3*sp, max(s.mid() for s in y.staves)+3*sp) for y in systems for b in y.bars]
    strokes = lines(thin(gray, mask, sp), sp, edges)
    seen = [middle(d) for d in notes]
    held = [middle(d) for d in notes if d['conf'] > .3]
    other = [d['xyxy'] for d in dets if d['conf'] > .3 and d['cls'].startswith(('accid_', 'keySig', 'clef', 'meter', 'rest', 'dyn'))]
    # The thick line of a repeat sign is as wide as a head, and its foot on the last staff line looks like one.
    bands = cv2.morphologyEx((mask > 0).astype(np.uint8), cv2.MORPH_OPEN, np.ones((int(2.4*sp), int(.7*sp)), np.uint8))
    out = []
    for y, x in zip(*np.nonzero(peaks)):
        if bands[y, x]:
            continue
        if any(abs(a-x) < sp and abs(b-y) < .42*sp for a, b in seen):
            continue
        if any(l-.1*sp < x < r+.1*sp and t-.1*sp < y < b+.1*sp for l, t, r, b in other):
            continue
        stroke = next((s for s in strokes if holds(s, x, y, held, sp)), None)
        if stroke is None:
            continue
        # The written value comes from a certain head on the same stem, or else from the nearest one.
        mates = [d for d in sure if .3*sp < abs(stroke.x-middle(d)[0]) < .95*sp and stroke.top-.6*sp < middle(d)[1] < stroke.low+.6*sp]
        near = min(mates or sure, key=lambda d: abs(middle(d)[0]-x)+2*abs(middle(d)[1]-y))
        box = [float(x-.625*sp), float(y-.6*sp), float(x+.625*sp), float(y+.6*sp)]
        attrs = {**near['attrs'], 'dots': '<na>', 'grace': '<na>', 'stem_dir': 'up' if stroke.x > x else 'down'}
        new = dict(cls=near['cls'], conf=float(best[y, x])-.3, xyxy=box, votes={near['cls']: 1.}, attrs=attrs, twin=True)
        if not any(iou(box, d['xyxy']) > .2 for d in out):
            out.append(new)
    return out


VOUCHED, UNLIKE, ENOUGH = .7, .8, 5                  # likeness asked of a place the detector did point to, if it may be a rest, and certain heads


def resemblance(gray, heads, sp, zoom=1):
    """How much every point of a page looks like its certain solid heads, or None where it has too few. The heads may be
    given on an enlarged page."""
    sure = [h for h in heads if h.conf > SURE and h.kind in SOLID and not h.grace]
    if len(sure) < ENOUGH:
        return None
    groups = {}
    for h in sure:                                   # on a line, in a space and off the staff they have other surroundings
        for k in ('all', h.pos % 2 if abs(h.pos) < 5 else 2):
            groups.setdefault(k, []).append((int(round(h.x/zoom)), int(round(h.y/zoom))))
    g = smooth(gray, sp/zoom)
    return np.max([likeness(g, v, int(.85*sp/zoom), int(.62*sp/zoom), ENOUGH) for v in groups.values()], 0)


def vouched(gray, ink, systems, heads, reserve):
    """The heads of a reserve that look just like the certain ones of the page, moved to where they look so.

    The detector sometimes sees a plain head at one scale only, or draws far too wide a box around it, most often on the
    middle line. Its doubt says little there. The ink does."""
    from pitch import place
    faint = [h for h in reserve if h.conf > .1 and h.kind in SOLID and not h.grace]
    if not faint:
        return []
    sp = float(np.median([s.space for y in systems for s in y.staves]))
    look = resemblance(gray, heads, sp)
    if look is None:
        return []
    out, r = [], int(round(.3*sp))
    for h in faint:
        x, y = max(0, int(round(h.x))-r), max(0, int(round(h.y))-r)
        near = look[y:y+2*r+1, x:x+2*r+1]
        # the bar of an old quarter rest comes close to a quarter's head
        if not near.size or near.max() < (UNLIKE if h.kind == 'quarter' else VOUCHED):
            continue
        dy, dx = np.unravel_index(int(near.argmax()), near.shape)
        h.x, h.y, h.w, h.h, h.look = float(x+dx), float(y+dy), 1.25*sp, sp, float(near.max())
        c = place(ink, systems[h.system], h)
        if c:
            cost, h.staff, h.pos, h.off, h.ledger = c[0]
            h.others = [(q[1], q[2], q[0]-cost) for q in c[1:]]
            out.append(h)
    return out


def missed_signs(gray, page):
    """Detections for accidentals directly beside a head, where the page's own signs show what they look like."""
    if not page.systems:
        return []
    sp = float(np.median([s.space for y in page.systems for s in y.staves]))
    known = [d['xyxy'] for d in page.dets if d['conf'] > .3 and d['cls'].startswith(('accid_', 'keySig', 'clef'))]
    heads = [h for h in page.heads if not h.grace]
    g, found = None, []
    for kind, (tall, wide, rise) in SIGNS.items():
        sure = [d for d in page.dets if d['cls'] == 'accid_'+kind and d['conf'] > .95]
        if len(sure) < 5:
            continue
        g = smooth(gray, sp) if g is None else g
        like = likeness(g, [tuple(map(round, middle(d))) for d in sure], int(wide*sp), int(tall*sp), 5)
        for h in heads:
            left, cy = h.x-h.w/2, h.y+rise*sp
            x0, x1, y0, y1 = int(left-1.9*sp), int(left-.25*sp), int(cy-.3*sp), int(cy+.3*sp)
            if x0 < 0 or y0 < 0:
                continue
            part = like[y0:y1+1, x0:x1+1]
            if not part.size or part.max() < SIGN:
                continue
            j, i = np.unravel_index(part.argmax(), part.shape)
            # Only a natural is printed before another sign. Anything else there is a stem crossing a staff line.
            if kind != 'natural' and any(x0+i < (l+r)/2 < left and t < h.y < b for l, t, r, b in known):
                continue
            found.append((float(part[j, i]), x0+int(i), y0+int(j), kind))
    out = []
    for v, x, y, kind in sorted(found, reverse=True):
        if any(l-.3*sp < x < r+.3*sp and t-.2*sp < y < b+.2*sp for l, t, r, b in known):
            continue
        if any(abs(h.x-x) < .75*sp and abs(h.y-y) < 1.1*sp for h in page.heads):
            continue
        tall, wide, _ = SIGNS[kind]
        box = [x-wide*sp, y-tall*sp, x+wide*sp, y+tall*sp]
        known.append(box)
        out.append(dict(cls='accid_'+kind, conf=v, xyxy=box, votes={'accid_'+kind: v}, attrs={}, twin=True))
    return out


GLYPHS = {1: ('sharp', '\ue262', 2.75), 0: ('natural', '\ue261', 2.75), -1: ('flat', '\ue260', 2.3)}     # drawn height in spaces
SECOND = .94                                         # likeness to the page's own sign and to a drawn one, added up


def worn(pages):
    """Whether the plates of this piece were worn: the detector doubts one sign in ten."""
    c = [d['conf'] for p in pages for d in p.dets if d['cls'].startswith('accid_') and d['conf'] > .15 and not d.get('twin')]
    return len(c) > 20 and sum(v < .7 for v in c) > .1*len(c)


def seconded(gray, page, old=True):
    """Detections for worn signs that an octave bears out.

    Where the other hand strikes the same note in another octave with a certain sign, what is left of a sign in front of
    this head is enough. Without any such trace the head keeps its reading, and on plates that are not `old` the detector
    must have half seen it too. Needs the names of pitch.name_all."""
    zoom = getattr(page, 'zoom', 1) or 1
    groups = {}
    for h in page.heads:
        if not h.grace:
            groups.setdefault((h.system, h.bar), []).append(h)
    asked = []
    for hs in groups.values():
        for h in hs:
            if h.printed is not None or getattr(h, 'echo', None) is not None:
                continue
            sp = page.systems[h.system].staves[h.staff].space
            said = {o.printed for o in hs if o is not h and o.printed is not None and o.conf > .9 and abs(o.x-h.x) < .8*sp
                    and (o.step-h.step) % 7 == 0}
            if len(said) == 1 and next(iter(said)) in GLYPHS and next(iter(said)) != h.alter:
                asked.append((h, next(iter(said)), sp))
    if not asked:
        return []
    g = smooth(gray(), asked[0][2]/zoom)
    out = []
    for h, alter, sp in asked:
        kind, char, height = GLYPHS[alter]
        tall, wide, rise = SIGNS[kind]
        if not old and not any(d['cls'] == 'accid_'+kind and d['conf'] >= .1 and abs(middle(d)[1]-h.y-rise*sp) < .6*sp
                               and .3*sp < h.x-h.w/2-middle(d)[0] < 2.1*sp for d in page.dets):
            continue
        sp, x, y = sp/zoom, (h.x-h.w/2)/zoom, (h.y+rise*sp)/zoom
        H, W = int(tall*sp), int(wide*sp)
        own = [tuple(int(round(v/zoom)) for v in middle(d)) for d in page.dets if d['cls'] == 'accid_'+kind and d['conf'] > .9]
        own = [g[b-H:b+H+1, a-W:a+W+1] for a, b in own if b >= H and a >= W]
        own = [q for q in own if q.shape == (2*H+1, 2*W+1)]
        figure = 255-255*np.pad(drawn(char, 'Bravura.otf', height*sp), int(.1*sp))
        if not own:
            continue
        score = []
        for t in (np.median(np.array(own), 0), figure):
            th, tw = t.shape
            part = g[max(0, int(y-.3*sp-th/2)):int(y+.3*sp+th/2), max(0, int(x-2.1*sp-tw/2)):int(x-.1*sp+tw/2)]
            score.append(float(cv2.matchTemplate(part, t.astype(np.float32), cv2.TM_CCOEFF_NORMED).max())
                         if part.shape[0] >= th and part.shape[1] >= tw else -1.)
        if max(score) > .58 and sum(score) > SECOND:
            box = [v*zoom for v in (x-1.1*sp-W, y-H, x-1.1*sp+W, y+H)]
            out.append(dict(cls='accid_'+kind, conf=.9, xyxy=box, votes={'accid_'+kind: .9}, attrs={}, twin=True))
    return out


def mirrored(q, axis):
    """How much a picture is like its own mirror image. The box may sit a little to one side."""
    q = np.moveaxis(q, axis, 0)
    parts = [q[k:] if k >= 0 else q[:k] for k in range(-5, 6)]
    return max((float(np.corrcoef(v.ravel(), v[::-1].ravel())[0, 1]) for v in parts if v.std() > 1e-3), default=None)


def drawn(sign, font, height):
    """A character of one of the game's fonts, this many pixels high."""
    f = ImageFont.truetype(str(FONTS/font), 200)
    l, t, r, b = f.getbbox(sign)
    im = Image.new('L', (r-l+40, b-t+40))
    ImageDraw.Draw(im).text((20-l, 20-t), sign, font=f, fill=255)
    k = height/(b-t)
    small = cv2.resize(np.array(im, np.float32)/255, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    return cv2.GaussianBlur(small, (0, 0), max(.3, .04*height))


def saltire(n):
    """The double sharp of old plates: four blunt arms and paper between them."""
    a = (np.arange(n)+.5)/n*2-1
    x, y = np.meshgrid(a, a)
    arm = (np.minimum(abs(x-y), abs(x+y)) < .28) | (np.maximum(abs(abs(x)-.72), abs(abs(y)-.72)) < .27)
    return cv2.GaussianBlur(arm.astype(np.float32), (0, 0), .05*n)


@lru_cache(4)
def shapes(sp):
    """What a double sharp looks like at this size of staff, and what the fingerings 1 to 5 look like."""
    digits = [(chr(0xED10+d), 'Bravura.otf') for d in range(1, 6)]+[(str(d), 'SourceSerif4-Semibold.ttf') for d in range(1, 6)]
    return ([saltire(max(8, round(k*sp))) for k in (.55, .65, .75, .85, .95, 1.05, 1.15, 1.25)]
            + [drawn('\ue263', 'Bravura.otf', max(8., k*sp)) for k in (.7, .85, 1., 1.15)],
            [drawn(c, f, k*sp) for c, f in digits for k in (1., 1.2, 1.4)])


def crossed(gray, box, sp):
    """How sure the ink in a box is a double sharp and not a fingering, above zero for a double sharp.

    It is nearer to one shape than to the other, and it is its own mirror image. Measured on 148 double sharps and 41
    fingerings in Chopin op. 25 nos. 5 and 6, Mazeppa and K. 265: 37 of the fingerings fall below zero and no sign does."""
    l, t, r, b = (int(round(v)) for v in box)
    q = gray[max(0, t):b+1, max(0, l):r+1].astype(np.float32)
    if min(q.shape) < 7:
        return 1.
    across, down = mirrored(q, 1), mirrored(q, 0)
    if across is None or down is None:
        return 1.
    m = int(.35*sp)
    wide = 255-gray[max(0, t-m):b+m+1, max(0, l-m):r+m+1].astype(np.float32)
    cross, digit = (max((float(cv2.matchTemplate(wide, s, cv2.TM_CCOEFF_NORMED).max()) for s in kind
                         if s.shape[0] <= wide.shape[0] and s.shape[1] <= wide.shape[1]), default=-1.) for kind in shapes(round(float(sp), 1)))
    return cross-digit+.3*across+.1*down-.29
