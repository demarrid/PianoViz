"""Pages with the signs of old editions, for tuning and checking: heavy double bars, segno, Fine, D.C., D.S. and endings.

  python old_signs.py make [test] [plate|punch|small]        draws the signs into scanned lines of the labelled songs and reads their symbols
  python old_signs.py audit [test] [plate|punch|small]

plate: as on engraved plates of the 18th century, with thick strokes on each staff alone and engraved italics.
punch: the same with words whose letters were struck or cut one by one, so that no two stand alike.
small: the same with fin in small letters instead of Fine, always at a thick bar line and never where lyrics stand.

The labelled songs hardly have these signs. So each page here is a real scan with signs drawn into free places, worn like the
print around them, in the typefaces of the time. The same songs without the signs show what is found where nothing is printed.
Pages of the development songs are for tuning. Those of the test songs, drawn from other choices, are only for checking."""
import json, random, sys, time
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import clockread as R, evidence, sweep

HOME = R.ROOT/'Saved/Omr/clock/round-trip/oldsigns'
MUSIC = str(R.ROOT/'Content/Fonts/Bravura.otf')
FONTS = Path('C:/Windows/Fonts')
UPRIGHT = 'times.ttf timesbd.ttf BOD_R.TTF BOD_B.TTF CENTURY.TTF SCHLBKB.TTF BASKVILL.TTF GARA.TTF BOOKOS.TTF CALIST.TTF georgia.ttf palab.ttf'.split()
SLANTED = 'timesi.ttf timesbi.ttf BOD_I.TTF BOD_BI.TTF SCHLBKI.TTF SCHLBKBI.TTF GARAIT.TTF BOOKOSI.TTF CALISTI.TTF georgiai.ttf palai.ttf'.split()
ENGRAVED = 'BELLI.TTF BELLI.TTF MTCORSVA.TTF MTCORSVA.TTF GARAIT.TTF ITCEDSCR.TTF KUNSTLER.TTF PALSCRI.TTF FRSCRIPT.TTF LCALLIG.TTF timesi.ttf SCHLBKI.TTF palai.ttf BOD_I.TTF BASKVILL.TTF'.split()
FAINT = {'ITCEDSCR.TTF', 'KUNSTLER.TTF', 'PALSCRI.TTF', 'FRSCRIPT.TTF', 'VIVALDII.TTF', 'VLADIMIR.TTF'}    # an engraved plate prints their hairlines
SAID = dict(fine=['Fine.', 'Fine.', 'Fine', 'FINE.', 'FINE', 'Fin.'],
            dacapo=['D. C.', 'D. C.', 'D.C.', 'D.C.', 'Da Capo.', 'Da Capo', 'D. C. al Fine.', 'D.C. al Fine', 'Da Capo al Fine.', 'D. C. al Fine'],
            dalsegno=['D. S.', 'D.S.', 'Dal Segno.', 'Dal Segno', 'D. S. al Fine.', 'D.S. al Fine', 'Dal Segno al Fine.'])
NUMBERS = {1: ['1.', '1.', '1.', '1', '1ma', '1a', 'I.', '1ma Volta.'], 2: ['2.', '2.', '2.', '2', '2da', '2a', 'II.', '2da Volta.']}


def punched(text, face, rng, high=120):
    """A word (0 to 1) whose letters were cut by hand: each has its own height, turn, foot and distance, and all lean."""
    lean = rng.uniform(-.05, .2) if face in SLANTED+ENGRAVED else rng.uniform(.0, .5)
    wide, loose = rng.uniform(.85, 1.25), rng.uniform(.3, 1.)
    parts, x = [], 0.
    for c in text:
        f = ImageFont.truetype(str(FONTS/face), max(8, round(high*(1+loose*rng.uniform(-.08, .08)))))
        if c != ' ':
            l, t, r, b = f.getbbox(c)
            im = Image.new('L', (int(r-l)+24, int(b-t)+24), 0)
            ImageDraw.Draw(im).text((12-l, 12-t), c, 255, font=f)
            im = im.rotate(loose*rng.uniform(-5, 5), Image.BICUBIC)
            parts.append((x+l-12, t-12+loose*rng.uniform(-.05, .05)*high, np.asarray(im, np.float32)/255))
        x += f.getlength(c)*(rng.uniform(.5, 1.3) if c == ' ' else 1)+loose*rng.uniform(-.01, .12)*high
    l, t = min(p[0] for p in parts), min(p[1] for p in parts)
    a = np.zeros((int(max(p[1]-t+p[2].shape[0] for p in parts))+2, int(max(p[0]-l+p[2].shape[1] for p in parts))+2), np.float32)
    for px, py, m in parts:
        y0, x0 = int(py-t), int(px-l)
        a[y0:y0+m.shape[0], x0:x0+m.shape[1]] = np.maximum(a[y0:y0+m.shape[0], x0:x0+m.shape[1]], m)
    q = rng.choice((0, 0, 3, 5, 8)) if face not in FAINT else 6
    a = cv2.dilate(a, np.ones((q, q))) if q else a
    h, w = a.shape
    a = cv2.warpAffine(a, np.float32([[wide, -lean, lean*h], [0, 1, 0]]), (int(wide*w+lean*h)+2, h))
    ys, xs = np.nonzero(a > .3)
    return a[ys.min():ys.max()+1, xs.min():xs.max()+1]


class Sheet:
    """A scanned line that signs are drawn into. Places are staff spaces and points of the measured page."""
    def __init__(self, png, rng, plate=''):
        self.rng, self.plate = rng, plate
        self.raw = cv2.imread(str(png), 0)
        low = np.percentile(self.raw, 1)
        self.paper, self.ink = float(np.median(self.raw)), float(np.median(self.raw[self.raw <= low]))
        self.gray = np.unique(self.raw).size > 8
        self.page = R.page_of(png, R.cached(png))[0]
        self.zoom = getattr(self.page, 'zoom', 1.) or 1.
        self.sy = self.page.systems[0]
        self.sp = float(np.median([s.space for s in self.sy.staves]))
        self.dark = cv2.resize(np.uint8(self.raw < 128), None, fx=self.zoom, fy=self.zoom, interpolation=cv2.INTER_NEAREST)
        self.bare = sweep.bare(self.dark, self.sy.staves, self.sp) > 0
        self.wear = rng.uniform(.05, .11), rng.uniform(.0, .28)              # blur and roughness

    def free(self, l, t, r, b, mask=None):
        m = self.dark if mask is None else mask
        l, t, r, b = map(int, (l, t, r, b))
        return l >= 0 and t >= 0 and r < m.shape[1] and b < m.shape[0] and not m[t:b+1, l:r+1].any()

    def put(self, shape, l, t, press=.5):
        """Presses a drawing (0 to 1, at the size of the measured page) on the paper, with worn edges."""
        blur, rough = self.wear
        k = 1/self.zoom
        a = cv2.GaussianBlur(np.pad(shape, 6).astype(np.float32), (0, 0), max(.4, blur*self.sp))
        noise = np.random.default_rng(self.rng.randrange(2**31)).normal(0, 1, a.shape).astype(np.float32)
        noise = cv2.GaussianBlur(noise, (0, 0), max(.5, .07*self.sp))
        a = a+rough*noise/max(1e-6, noise.std())*(cv2.dilate(a, np.ones((5, 5))) > .1)*.5
        a = cv2.resize(a, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k != 1 else a
        x, y = round((l-6)*k), round((t-6)*k)
        h, w = self.raw.shape
        x0, y0, x1, y1 = max(0, x), max(0, y), min(w, x+a.shape[1]), min(h, y+a.shape[0])
        part = a[y0-y:y1-y, x0-x:x1-x]
        here = self.raw[y0:y1, x0:x1]
        if self.gray:
            part = np.clip((part-press*.4)/(1-press), 0, 1)
            here[:] = np.minimum(here, np.uint8(np.clip(self.paper*(1-part)+self.ink*part, 0, 255)))
        else:
            here[part > press] = self.ink
        n = shape.shape
        self.dark[max(0, int(t)):int(t)+n[0], max(0, int(l)):int(l)+n[1]] |= np.uint8(shape[max(0, -int(t)):, max(0, -int(l)):][:max(0, self.dark.shape[0]-max(0, int(t))), :max(0, self.dark.shape[1]-max(0, int(l)))] > .3)

    def lettered(self, text, font, high):
        """A word whose capitals are this many staff spaces high."""
        if self.plate in ('punch', 'small') and font != MUSIC:
            a = punched(text, Path(font).name, self.rng)
            k = high*self.sp/a.shape[0]
            return np.pad(cv2.resize(a, None, fx=k, fy=k, interpolation=cv2.INTER_AREA), 3)
        f = ImageFont.truetype(font, 100)
        box = f.getbbox('F' if text[0].isalnum() else text)
        f = ImageFont.truetype(font, max(8, round(100*high*self.sp/max(1, box[3]-box[1]))))
        l, t, r, b = f.getbbox(text)
        step = self.rng.uniform(0, .3)*(b-t) if self.plate else 0          # letters set apart
        im = Image.new('L', (int(r-l+8+step*len(text)), b-t+8), 0)
        d, x = ImageDraw.Draw(im), 4-l
        if not step:
            d.text((x, 4-t), text, 255, font=f)
        for c in text if step else '':
            d.text((x, 4-t), c, 255, font=f)
            x += f.getlength(c)+step
        im = im.rotate(self.rng.uniform(-.6, .6), Image.BICUBIC)
        a = np.asarray(im, np.float32)/255
        q = max(2, round(.09*self.sp)) if Path(font).name in FAINT else 0
        return cv2.dilate(a, np.ones((q, q))) if q else a

    def upright(self, x):
        """A bar line can lean. How far it is from x at a height is taken from the staves."""
        return x

    def heavy(self, k, dots):
        """Two thick strokes in place of the bar line, with the dots of a repeat on neither, either or both sides."""
        s, sp = self.sy.staves, self.sp
        x = self.sy.bars[k]
        a, b, gap = self.rng.uniform(.34, .62), self.rng.uniform(.34, .62), self.rng.uniform(.16, .42)
        if self.rng.random() < .25:
            b = a
        side = self.rng.uniform(.3, .55)
        reach = [(a+gap/2)+(side+.45 if dots & 1 else 0)+.15, (b+gap/2)+(side+.45 if dots & 2 else 0)+.15]
        top, low = s[0].y(x, 4), s[-1].y(x, -4)
        # nothing but the bar line and the staves may stand there
        seen = self.bare[int(top-.2*sp):int(low+.2*sp), int(x-reach[0]*sp):int(x+reach[1]*sp)+1].copy()
        mid = seen.shape[1]*reach[0]/(reach[0]+reach[1])
        seen[:, int(mid-.45*sp):int(mid+.45*sp)] = False
        if seen.size == 0 or seen.mean() > .004:
            return False
        z = 1/self.zoom
        l, r = round((x-reach[0]*sp)*z), round((x+reach[1]*sp)*z)
        t, q = round((top-.25*sp)*z), round((low+.25*sp)*z)
        patch = self.raw[t:q, l:r]
        patch[:] = self.paper
        yy = np.arange(t, q)/z
        for st in s:                                     # the staff lines go on under it
            for p in range(-4, 5, 2):
                for c in range(l, r):
                    at = st.y(c/z, p)
                    self.raw[t:q, c][np.abs(yy-at) < .065*sp] = self.ink
        h = int(low-top)
        lean = self.sy.staves[0].y(x, 4)
        for left, width in ((-gap/2-a, a), (gap/2, b)):
            for y0, y1 in [(st.y(x, 4), st.y(x, -4)) for st in s] if self.plate else [(top, low)]:
                self.put(np.ones((int(y1-y0)+max(1, round(.1*sp)), max(1, round(width*sp))), np.float32), x+left*sp, y0-.05*sp)
        if self.plate and dots and self.rng.random() < .5:                  # flourishes at both ends
            for st in s:
                for y0 in (st.y(x, 4)-1.1*sp, st.y(x, -4)+.1*sp):
                    n = max(6, int(sp))
                    for off in (-.45, .05):
                        if self.free(x+off*sp, y0, x+off*sp+n, y0+n):
                            self.put(cv2.line(np.zeros((n, n), np.float32), (1, n-2), (n-2, 1), 1, max(1, round(.1*sp))), x+off*sp, y0)
        spots = (1, -1) if self.rng.random() < .8 else (3, 1, -1, -3)
        for bit, at in ((1, x-(gap/2+a+side)*sp), (2, x+(gap/2+b+side)*sp)):
            if dots & bit:
                rad = self.rng.uniform(.18, .25)*sp
                for st in s:
                    for p in spots:
                        d = np.zeros((int(2*rad)+3, int(2*rad)+3), np.float32)
                        cv2.circle(d, (int(rad)+1, int(rad)+1), int(round(rad)), 1, -1)
                        self.put(d, at-rad-1, st.y(at, p)-rad-1)
        return True

    def place(self, shape, xs, spans):
        """Puts a drawing in the first free place out of many tries. xs gives a left edge, spans the staff and side."""
        h, w = shape.shape
        m = .22*self.sp
        for _ in range(60):
            l = xs(w)
            row, above, off = spans()
            s = self.sy.staves[row]
            at = float(np.clip(l+w/2, s.x0, s.x1))
            t = s.y(at, 4)-off*self.sp-h if above else s.y(at, -4)+off*self.sp
            if self.free(l-m, t-m, l+w+m, t+h+m):
                self.put(shape, l, t, self.rng.uniform(.22, .36))         # thin strokes gain ink in print
                return [float(v) for v in (l, t, l+w, t+h)]
        return None

    def side(self):
        """Above the upper staff, between the staves or under the lower one."""
        last = len(self.sy.staves)-1
        row, above = self.rng.choice([(0, True), (0, True), (0, False), (last, False), (last, False), (last, True)])
        return row, above, self.rng.uniform(.5, 4.5)

    def line(self, x0, x1, y, hooks, width):
        sp = self.sp
        n, h = int(x1-x0), int(1.7*sp)
        a = np.zeros((h, max(2, n)), np.float32)
        w = max(2, round(width*sp))
        a[:w] = 1
        if hooks & 1:
            a[:, :w] = 1
        if hooks & 2:
            a[:, -w:] = 1
        self.put(a, x0, y, .3)


def drawn(png, seed, folds=False, plate=''):
    """(picture, what was drawn) with one to five signs, as an old edition would have them together."""
    rng = random.Random(f'{seed}-{png.parent.name}-{png.stem}')
    S = Sheet(png, rng, plate)
    sy, sp = S.sy, S.sp
    n = len(sy.bars)-1
    out = []
    inner = list(range(1, n))
    rng.shuffle(inner)
    kinds = 'part' if folds else rng.choices(['part', 'plain'], [3, 1])[0]
    k = None
    if kinds == 'part':
        dots = 1 if folds else rng.choices([0, 1, 2, 3], [5, 3, 1, 1])[0]
        for q in inner:
            if S.heavy(q, dots):
                k = q
                out.append(('heavy', k))
                if dots & 1:
                    out.append(('repeat end', k-1))
                if dots & 2:
                    out.append(('repeat start', k))
                break
    if k is not None and any(o[0] == 'repeat end' for o in out) and (folds or rng.random() < .5):
        first = rng.choice([k-1, k-1, k-2]) if k > 1 else k-1
        style = rng.choice(['full', 'line', 'line', 'none', 'none', 'none'])
        font = str(FONTS/rng.choice(ENGRAVED if plate else UPRIGHT+SLANTED))
        high, up, width = rng.uniform(1.1, 1.7), rng.uniform(.8, 3.), rng.uniform(.08, .16)
        which = rng.randrange(8)
        marks = []
        for number, a, b in ((1, first, k-1), (2, k, k)):
            shape = S.lettered(NUMBERS[number][which], font, high)
            l, r = sy.bars[a], sy.bars[b+1]
            s = sy.staves[0]
            for extra in np.arange(0, 2.5, .4):
                t = min(s.y(v, 4) for v in np.linspace(l, r, 5))-(up+extra)*sp-shape.shape[0]
                box = (l+.1*sp, t-.7*sp, r-.1*sp, t+shape.shape[0]+.2*sp) if style != 'none' else (l-1.5*sp, t-.2*sp, l+.7*sp+shape.shape[1]+2*sp, t+shape.shape[0]+.2*sp)
                if S.free(*box):
                    marks.append((number, a, b, shape, l, r, t))
                    break
        if len(marks) == 2:
            for number, a, b, shape, l, r, t in marks:
                S.put(shape, l+rng.uniform(.3, .7)*sp, t, rng.uniform(.22, .36))
                if style != 'none':
                    S.line(l+.1*sp, r-.1*sp, t-.55*sp, (1 if style == 'full' else rng.choice([0, 1])) | (2 if number == 1 and style == 'full' else 0), width)
                out.append(('ending', number, a, b))
    if rng.random() < .5:
        at = k if k is not None and rng.random() < .7 else rng.choice(range(n))
        shape = S.lettered('\ue047', MUSIC, 4.)
        want = rng.uniform(2., 3.1)*sp/shape.shape[0]
        shape = cv2.resize(shape, None, fx=want*rng.uniform(.85, 1.15), fy=want, interpolation=cv2.INTER_AREA)
        bend = rng.uniform(-.2, .2)
        h, w = shape.shape
        shape = cv2.warpAffine(shape, np.float32([[1, bend, max(0, -bend*h)], [0, 1, 0]]), (int(w+abs(bend)*h)+1, h))
        left = sy.bars[at] if at else sy.bars[0]+rng.uniform(3, 6)*sp
        if S.place(shape, lambda w: left+rng.uniform(-w/2, 1.5*sp), lambda: (0, True, rng.uniform(.4, 5.)) if rng.random() < .85 else (len(sy.staves)-1, False, rng.uniform(.4, 4.))):
            out.append(('segno', at))
    def words(kind, bar):
        slanted = rng.random() < .4
        font = str(FONTS/rng.choice(ENGRAVED if plate else SLANTED if slanted else UPRIGHT))
        text = rng.choice(SAID[kind])
        while plate and text.isupper() and kind == 'fine':
            text = rng.choice(SAID[kind])
        if plate == 'small' and kind == 'fine':
            text = rng.choice(['fin', 'fin.', 'fin', 'fine'])
        shape = S.lettered(text, font, rng.uniform(1.1, 1.9) if plate else rng.uniform(1., 1.75))
        right = sy.bars[bar+1]
        if S.place(shape, lambda w: right-w+rng.uniform(-2.2, .8)*sp, S.side if plate != 'small' or kind != 'fine' else lambda: (rng.choice([(0, False), (1, False)]))+(rng.uniform(.5, 4.5),)):
            out.append((kind, bar))
    if plate == 'small':
        if k is not None:
            words('fine', k-1)
    elif rng.random() < .5:
        words('fine', k-1 if k is not None and rng.random() < .7 else rng.randrange(n))
    if rng.random() < .7:
        jump = rng.choices(['dacapo', 'dalsegno'], [2, 1])[0]
        taken = {o[1] for o in out if o[0] == 'fine'}
        bar = n-1 if rng.random() < .7 else k-1 if k is not None else rng.randrange(n)
        if bar not in taken:
            words(jump, bar)
    return S.raw, out


def make(split, plate=''):
    """The pages, one from every other line of the songs, and the symbols the detector sees on them."""
    folder = HOME/f'oldsigns-{split}{plate}'
    folder.mkdir(parents=True, exist_ok=True)
    songs = R.olimpic_songs(split)
    rng = random.Random(f'old-{split}{plate}')
    pool = [R.OLIMPIC/(s+'.png') for v in songs.values() for s in v]
    rng.shuffle(pool)
    truth = {}
    for png in pool:
        if len(truth) >= (100 if plate else 200 if split == 'dev' else 140):
            break
        page = R.page_of(png, R.cached(png))[0]
        if len(page.systems) != 1 or len(page.systems[0].staves) != 2 or len(page.systems[0].bars) < 4:
            continue
        folds = len(truth) >= (80 if plate else 150 if split == 'dev' else 100)       # the last pages all have endings
        im, said = drawn(png, split+plate, folds, plate)
        if not said or folds and not any(s[0] == 'ending' for s in said):
            continue
        name = f'{len(truth)+1:03}'
        cv2.imwrite(str(folder/f'{name}.png'), im)
        truth[name] = dict(source=str(png.relative_to(R.OLIMPIC)).replace('\\', '/'), signs=said)
    (folder/'truth.json').write_text(json.dumps(truth, indent=1))
    print(split, len(truth), 'pages', dict(Counter(s[0] for t in truth.values() for s in t['signs'])))
    return folder


def read_symbols(folder):
    """The detector sees the new pages. The voices of the notes are taken from the scan, whose notes are the same."""
    engine = evidence.Engine()
    engine.tokens = lambda gray, passes: []
    truth = json.loads((folder/'truth.json').read_text())
    t = time.monotonic()
    for i, (name, q) in enumerate(truth.items()):
        p = folder/f'{name}.png'
        seen = engine.page(cv2.imread(str(p), 0), None)
        evidence.save(R.cached(p), {**seen, 'tokens': evidence.load(R.cached(R.OLIMPIC/q['source']))['tokens']})
        if i % 20 == 19:
            print(f'{i+1} of {len(truth)}, {time.monotonic()-t:.0f} s', flush=True)


def meant(text):
    """What printed words tell the player, in the terms of the truth."""
    t = ''.join(c for c in text.lower() if c.isalpha())
    return 'dacapo' if t.startswith(('dc', 'dacapo')) else 'dalsegno' if t.startswith(('ds', 'dalsegno')) else 'fine' if t in ('fine', 'fin') else None


def signs_in(root):
    """[(kind, place, ...)] of a written page. Lines between bars are numbered from the left edge of the staff."""
    out, open_, shown = [], {}, []
    for b, m in enumerate(root.find('part').findall('measure')):
        for c in m:
            if c.tag == 'barline':
                left = c.get('location') == 'left'
                r, style = c.find('repeat'), c.findtext('bar-style')
                if r is not None:
                    out.append(('repeat start' if r.get('direction') == 'forward' else 'repeat end', b))
                elif style == 'heavy-heavy':
                    out.append(('heavy', b+(not left)))
                for e in c.findall('ending'):
                    if e.get('type') == 'start':
                        open_[e.get('number')] = b
                    else:
                        out.append(('ending', int(e.get('number').split(',')[0]), open_.pop(e.get('number'), b), b))
            for d in ([c] if c.tag == 'sound' else c.findall('sound')):
                out += [(k, b) for k in ('dacapo', 'dalsegno', 'fine') if d.get(k)]
            for d in c.findall('direction-type/*'):
                if d.tag in ('segno', 'coda'):
                    out.append((d.tag, b))
                elif d.tag == 'words' and meant(d.text or ''):
                    shown.append((meant(d.text), b))
    return out, shown


def reading(png):
    import clock_score, tempfile
    _, L, info = R.read([png])
    with tempfile.TemporaryDirectory() as temp:
        clock_score.document(L, info, Path(temp), [png])
        return info, ET.parse(Path(temp)/'001.musicxml').getroot()


def plain(source):
    """A line without the signs: its notes, and the signs that the scan prints anyway."""
    info, root = reading(R.OLIMPIC/source)
    return dict(notes=notes(info), signs=signs_in(root)[0])


def notes(info):
    return [sorted([h.midi, e.staff, round(float(e.on))] for e in ev for h in e.heads) for ev in info['events']]


def one(arg):
    """Signs drawn and read, and how many notes changed against the same line without them."""
    folder, name, t, before = arg
    info, root = reading(folder/f'{name}.png')
    source = R.OLIMPIC/t['source']
    old, new = R.page_of(source, R.cached(source))[0].systems[0], info['pages'][0].systems[0]       # reading can join bars
    sp = old.staves[0].space
    line = [min(range(len(new.bars)), key=lambda k: abs(new.bars[k]-x)) if min(abs(v-x) for v in new.bars) < 2*sp else None for x in old.bars]
    place = lambda kind, b: line[b] if kind in ('heavy', 'segno', 'repeat start') else None if line[b+1] is None else line[b+1]-1
    truth = []
    for kind, *at in t['signs']:
        if kind == 'heavy' and any(o[0] in ('repeat end', 'repeat start') and o[1] in (at[0], at[0]-1) for o in t['signs']):
            continue                                                         # written as a repeat
        truth.append((kind, at[0], line[at[1]], place('fine', at[2])) if kind == 'ending' else (kind, place(kind, at[0])))
    a, b = before['notes'], notes(info)
    changed = sum(x != y for x, y in zip(a, b)) if len(a) == len(b) else max(len(a), len(b))
    found, shown = signs_in(root)
    return name, truth, found, shown, [tuple(q) for q in before['signs']], changed, len(b), len(old.bars) == len(new.bars)


def spoken(pngs, pool):
    """Reads the words of many pages with few starts of the text recognizer."""
    import jumps, marks, words
    pages = [q[0] for q in pool.map(R.page_of, pngs, [R.cached(p) for p in pngs], chunksize=8)]
    kept = lambda folder: lambda p: folder/R.cached(p).relative_to(R.CACHE).with_suffix('.json')
    words.recognize(pngs, pages, kept(R.WORDS), marks.ink_of)
    jumps.recognize(pngs, pages, kept(R.ENDS), marks.ink_of)


def audit(split, plate=''):
    folder = HOME/f'oldsigns-{split}{plate}'
    truth = json.loads((folder/'truth.json').read_text())
    t0 = time.monotonic()
    said, got, right, extra, words = Counter(), Counter(), Counter(), Counter(), Counter()
    bars = moved = split_ = 0
    kept = folder/'plain.json'
    with ProcessPoolExecutor(10) as pool:
        if not kept.exists():
            spoken([R.OLIMPIC/t['source'] for t in truth.values()], pool)
            kept.write_text(json.dumps(dict(zip(truth, pool.map(plain, [t['source'] for t in truth.values()])))))
        before = json.loads(kept.read_text())
        spoken([folder/f'{n}.png' for n in truth], pool)
        rows = list(pool.map(one, [(folder, n, t, before[n]) for n, t in truth.items()]))
    faults = []
    for name, want, found, shown, stood, changed, n, same in rows:
        want, found = Counter(want), Counter(found)
        hit = want & found
        more = found-want-Counter(stood)
        faults += [(name, 'missed', k) for k in want-found]+[(name, 'extra', k) for k in more]+[(name, 'notes', changed)]*(changed > 0)
        for k, v in want.items(): said[k[0]] += v
        for k, v in hit.items(): right[k[0]] += v
        for k, v in more.items(): extra[k[0]] += v
        for k, v in (want & Counter(shown)).items(): words[k[0]] += v
        bars += n; moved += changed; split_ += not same
    (folder/'faults.json').write_text(json.dumps(faults))
    for k in sorted(said | extra):
        print(f'{k:14} drawn {said[k]:4}  found {right[k]:4}  extra {extra[k]:3}  recall {right[k]/max(1, said[k]):.3f}'+(f'   its words shown {words[k]}' if words[k] else ''))
    print(f'{len(rows)} pages, {moved} of {bars} bars read other notes than without the signs, {split_} pages other bar lines, {time.monotonic()-t0:.0f} s')
    return rows


if __name__ == '__main__':
    split = 'test' if 'test' in sys.argv else 'dev'
    plate = next((a for a in sys.argv if a in ('plate', 'punch', 'small')), '')
    if sys.argv[1] == 'make':
        folder = make(split, plate)
        if 'only' not in sys.argv:
            read_symbols(folder)
    else:
        audit(split, plate)
