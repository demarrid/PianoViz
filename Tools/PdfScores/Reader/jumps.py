"""The short words that tell a player where to go: Fine, D.C., D.S. and the numbers of first and second endings.

The text recognizer of Windows reads lines of text and passes over two letters that stand alone. So every word that ends at a
bar line, and every one over the upper staff that begins at one, is cut out, set on a clean sheet before a word it knows, and
read there. Nothing leaves the computer."""
import difflib, json, os, re, subprocess, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import cv2
import numpy as np
import pdfpages
import sweep

HIGH, WIDE, ROW = 64, 1800, 166                                 # letters, sheet and row in pixels
_beside = []


JUMPS = dict(dacapo=('dacapo', 'dacapoalfine', 'dcalfine', 'dacapoalcoda', 'dcalcoda', 'dacapoalsegno', 'dcalsegno', 'dacaposenzareplica', 'dcsenzareplica', 'dacaposinalfine'),
             dalsegno=('dalsegno', 'dalsegnoalfine', 'dsalfine', 'dsalcoda', 'dalsegnoalcoda'))
FINE = {'fine', 'fin', 'fix', 'finc', 'fiue', 'finm', 'fime', 'fme', 'flne', 'fune', 'fint', 'finl', 'fino', 'finco', 'ftne', 'fmne'}


def meaning(text):
    """('dacapo', 'dalsegno' or 'fine', how it is set) of a printed phrase, or None. Lyrics may stand before it."""
    raw = text.strip()
    for _ in range(3):
        d = re.sub(r"^\W*(?:[IlL1|!it\[(]{1,2}\s?[)1](?=\W|[cCsS(])|Ð|I\)|l\)|1\))", 'D', raw)     # the bow of a worn D stands apart
        d = re.sub(r"\(\s?['‘’`]?\s?(?=[ad]p?)", 'C', d)
        if re.match(r"^\W*D\W{0,3}[CG(]\W*$", d) or d != raw and re.match(r"^\W*D\W{0,3}c\W*$", d):
            return 'dacapo', 'short'
        if re.match(r"^\W*D\W{0,3}[S5$]\W*$", d):
            return 'dalsegno', 'short'
        plain = ''.join(c for c in d.lower().translate(str.maketrans('àáâäèéêëìíòóôöùúûü10', 'aaaaeeeeiioooouuuulo')) if c.isalpha() and c.isascii())
        cut = re.match(r"^\W*(C|S|[Cc]?apo|[Ss]?[ae]?gno)\W{1,3}[au]\W?[lt1i/]?\W{0,2}F[il1]n\w{0,2}\W*$", d)            # the first letters were lost
        if cut:
            return 'dacapo' if cut[1] == 'C' or cut[1].endswith('apo') else 'dalsegno', ('short' if len(cut[1]) == 1 else 'long')+' al fine'
        if plain in FINE and re.match(r"^\W*F", d):
            return 'fine', ('capitals' if re.sub(r'\W', '', d)[:3].isupper() else 'plain')+(' fin' if plain in ('fin', 'fix') else '')
        best = max((difflib.SequenceMatcher(None, plain, q).ratio(), k, q) for k, v in JUMPS.items() for q in v) if len(plain) > 4 else (0, '', '')
        if best[0] >= .8 and plain[0] in 'dbo' or plain in ('capo', 'capoalfine'):
            kind, name = (best[1], best[2]) if best[0] >= .8 else ('dacapo', plain)
            full = 'al fine' if name.endswith('alfine') else 'al coda' if name.endswith('alcoda') else 'al segno' if name.endswith('dcalsegno') or name.endswith('capoalsegno') else ''
            return kind, ('long ' if 'capo' in name or 'dalsegno' in name else 'short ')+full
        rest = raw.split(None, 1)                                # words of the song before it
        if len(rest) < 2:
            return None
        if re.match(r'^[au]\W?[lt1i/]?\W*$', rest[0]):           # cresc. al Fine is no Fine
            return None
        raw = rest[1]
    return None


KINDS = 'fine', 'dacapo', 'dalsegno'
UNLIKE = .45
SURE = .97                                                      # a word this surely another one is not read


def resembles(text, kind):
    """How far the letters read agree with a phrase of that kind, or None if too few were read."""
    text = re.sub(r"\(['‘’`]", 'c', re.sub(r'[lI1it]\s?\)', 'd', text))
    plain = re.sub('[^a-z]', '', text.lower())
    if len(plain) < 4:
        return None
    return max(difflib.SequenceMatcher(None, plain, q).ratio() for q in (('fine', 'fin') if kind == 'fine' else JUMPS[kind]+('dc', 'ds', 'dcal')))


def ending_word(said, q):
    """How sure a word in small letters is the Fine of old French prints (fin). It only counts where its bar line ends a section and no
    lyrics can stand, as both words are common in songs."""
    letters = [v for v in (resembles(t, 'fine') for t in said) if v is not None]
    return q[7] if len(q) > 7 and q[7] >= .6 and not (letters and max(letters) < UNLIKE) else 0


def told(said, box, q, stop=False):
    """(what a printed phrase tells the player as meaning() gives it, how sure). Its letters and its look have to agree unless its
    look is certain. stop: it stands at a bar line where such words are usual, a double one or a repeat."""
    heard = next((m for m in map(meaning, said) if m), None)
    best = max(range(3), key=lambda k: q[k+1])
    if heard and q[6] < .5 and (q[1+KINDS.index(heard[0])] > .2 or stop and q[0] < .9 and q[best+1] < .5):
        return heard, q[1+KINDS.index(heard[0])]
    if q[best+1] < (.6 if stop else .9):
        return None, 0
    likeness = [v for v in (resembles(t, KINDS[best]) for t in said) if v is not None]
    if likeness and max(likeness) < UNLIKE:
        return None, 0                                          # its letters are clear and say something else
    kind, wide = KINDS[best], (box[2]-box[0])/max(1, box[3]-box[1])
    if kind == 'fine':
        return (kind, 'plain'), q[best+1]
    return (kind, 'short ' if wide < 3.6 else 'long ' if wide < 6 else 'short al fine' if wide < 8.6 else 'long al fine'), q[best+1]


def music(page, box):
    """Whether a note, rest or clef that is already known stands there. Then the ink is no lettering."""
    for d in getattr(page, 'dets', ()):
        l, t, r, b = d['xyxy']
        if d['conf'] > .5 and d['cls'].startswith(('note_', 'rest_', 'clef_')) and box[0] < (l+r)/2 < box[2] and box[1] < (t+b)/2 < box[3]:
            return True
    return False


def dynamic(page, box, sure):
    """Whether the detector is certain of a dynamic there, and surer than the look of the word is. Hand-cut "mf" and "fin" look alike."""
    return any(d['conf'] > max(.8, sure) and d['cls'].startswith('dynam') and box[0] < (d['xyxy'][0]+d['xyxy'][2])/2 < box[2]
               and box[1] < (d['xyxy'][1]+d['xyxy'][3])/2 < box[3] for d in getattr(page, 'dets', ()))


def phrases(rows, page, stops):
    """[((kind, form), box, line of music, bar line)] of the phrases on a page. Of the runs of words that share letters one is taken.
    stops(line, bar line) says whether that bar line ends a section."""
    found = []
    for said, box, i, what, q in rows:
        k = place(page, i, box, what) if what == 'end' else None
        if k is None or music(page, box):
            continue
        if q[6] > .5 or any(re.match(r'^\W*[au]\W?[lt1i/]\W*\s*F', t) for t in said) and q[6] > .05:
            found.append((None, q[6], box, i, k))               # al Fine: the word before it was not read
            continue
        tale, sure = told(said, box, q, stops(i, k))
        if not tale and stops(i, k):
            s, x = page.systems[i].staves[0], (box[0]+box[2])/2
            sure = ending_word(said, q) if (box[1]+box[3])/2 > s.y(float(np.clip(x, s.x0, s.x1)), -4) and not dynamic(page, box, q[7] if len(q) > 7 else 0) else 0
            tale = ('fine', 'plain fin') if sure else None
        if tale:
            found.append((tale, sure, box, i, k))
    rank = lambda f: (f[0] is not None and f[0][0] != 'fine', f[0] is None, f[1] > .9, f[2][2]-f[2][0] if f[1] > .9 else f[1])
    out, taken = [], []
    for tale, sure, box, i, k in sorted(found, key=rank, reverse=True):
        if any(min(box[2], b[2]) > max(box[0], b[0]) and min(box[3], b[3]) > max(box[1], b[1]) for b in taken):
            continue
        taken.append(box)
        if tale:
            out.append((tale, box, i, k))
    return out


def number(text):
    """1 or 2 for the number of an ending, however it is set."""
    t = re.sub(r"[\s.,:;'’‘`)(*]+", '', text)
    if re.match(r'^[1lIi](ma|mo|a|ra|re|er|o|mavolta|avolta|movolta)?$', t, re.I):
        return 1
    if re.match(r'^(2|II|11|ll)(da|do|a|de|e|nda|o|davolta|avolta|dovolta)?$', t, re.I):
        return 2
    return None


TEXTS = {('dacapo', 'short'): 'D.C.', ('dacapo', 'long'): 'Da Capo', ('dalsegno', 'short'): 'D.S.', ('dalsegno', 'long'): 'Dal Segno',
         ('fine', 'plain'): 'Fine', ('fine', 'capitals'): 'FINE'}


def spelled(kind, form):
    """The phrase as it is set again."""
    how, _, more = form.partition(' ')
    if more == 'fin':
        return 'FIN' if how == 'capitals' else 'Fin'
    return TEXTS[kind, how]+(' '+more.replace('fine', 'Fine').replace('coda', 'Coda').replace('segno', 'Segno') if more else '')


def beside():
    """The known word that follows every cutting."""
    if not _beside:
        from PIL import Image, ImageDraw, ImageFont
        f = ImageFont.truetype(str(Path(os.environ.get('WINDIR', 'C:/Windows'))/'Fonts/times.ttf'), 97)     # capitals of HIGH pixels
        l, t, r, b = f.getbbox('al Fine.')
        im = Image.new('L', (r-l+2, b-t+2), 0)
        ImageDraw.Draw(im).text((1-l, 1-t), 'al Fine.', 255, font=f)
        _beside.append(np.asarray(im, np.float32)/255)
    return _beside[0]


_net = {}


def view(part):
    """A word as the network sees it: 24 pixels high, a long one narrowed to 168."""
    h, w = part.shape
    a = cv2.resize(part.astype(np.float32), (min(164, max(2, round(w*22/h))), 22), interpolation=cv2.INTER_AREA if h > 22 else cv2.INTER_LINEAR)
    out = np.zeros((24, 168), np.float32)
    out[1:23, 2:2+a.shape[1]] = a
    return out


def likely(views):
    """[share of (other, fine, dacapo, dalsegno, one, two, al Fine)] for [(view, width by height)]."""
    if not views:
        return np.zeros((0, 7))
    if not Path(__file__).with_name('jumps.npz').exists():             # as for the segno: every word is then some other word
        return np.tile(np.eye(1, 8, dtype=np.float32), (len(views), 1))
    if not _net:
        with np.load(Path(__file__).with_name('jumps.npz')) as f:
            _net.update({k: f[k].astype(np.float32) for k in f.files})
    out = []
    for at in range(0, len(views), 64):
        x = np.stack([v for v, _ in views[at:at+64]])[:, None]
        for k in range(3):
            c = _net[f'c{k}']
            n = c.shape[2]//2
            x = np.pad(x, ((0, 0), (0, 0), (n, n), (n, n)))
            x = np.lib.stride_tricks.sliding_window_view(x, c.shape[2:], (2, 3))[:, :, ::2, ::2]
            x = np.maximum(0, np.tensordot(x, c, ((1, 4, 5), (1, 2, 3))).transpose(0, 3, 1, 2)+_net[f'd{k}'][:, None, None])
        x = np.c_[x.reshape(len(x), -1), [min(8., w)/4 for _, w in views[at:at+64]]]
        x = np.maximum(0, x@_net['a'].T+_net['a0'])@_net['b'].T+_net['b0']
        x = np.exp(x-x.max(1, keepdims=True))
        out.append(x/x.sum(1, keepdims=True))
    return np.concatenate(out)


def groups(mask, page):
    """[(box, letters, picture)] of everything outside the staves that has the size and spacing of a printed word. The tiny letters
    of an engraved script, and words whose letters have run into one, are taken along in a second round, as specks of a rough print
    would otherwise join its words."""
    out = {}
    for tiny in (False, True):
        for box, n, part in gathered(mask, page, tiny):
            out.setdefault(box, (box, n, part))
    return list(out.values())


def gathered(mask, page, tiny):
    staves = [s for sy in page.systems for s in sy.staves]
    sp = float(np.median([s.space for s in staves]))
    clear = sweep.bare(mask, staves, sp).astype(np.uint8)
    n, label, stat, _ = cv2.connectedComponentsWithStats(clear, connectivity=8)
    l, t, w, h = (stat[:, k].astype(float) for k in range(4))
    r, b = l+w, t+h
    fits = ((h >= .5*sp) | tiny & (h >= .3*sp) & (w >= .36*sp)) & (h <= 2.6*sp) & (w <= 3.4*sp) & (stat[:, 4] >= .03*sp*sp)
    if tiny:
        filled = stat[:, 4]/np.maximum(1, w*h)
        fits |= (h >= .8*sp) & (h <= 2.6*sp) & (w > 3.4*sp) & (w <= 9*sp) & (filled > .25) & (filled < .85)
    fits[0] = False
    big = np.nonzero(fits)[0]
    small = np.nonzero((np.maximum(w, h) >= .1*sp) & (h < .5*sp) & (w < 1.2*sp) & ~fits)[0]
    root = {k: k for k in big}

    def top(k):
        while root[k] != k:
            root[k] = root[root[k]]; k = root[k]
        return k
    for k in big:                                               # the nearest letter to the right on the same line
        gap = l[big]-r[k]
        shared = np.minimum(b[k], b[big])-np.maximum(t[k], t[big])
        low = np.minimum(h[k], h[big])
        next_ = big[(big != k) & (l[big] > l[k]) & (gap > -.5*sp) & (gap < np.maximum(1.5*sp, 1.35*np.maximum(h[k], h[big]))) & (shared >= .6*low) & ((np.maximum(h[k], h[big]) < 2.1*low) | tiny & (np.maximum(h[k], h[big]) < 4*low) & (abs(b[k]-b[big]) < .25*np.maximum(h[k], h[big])))]
        if len(next_):
            root[top(next_[np.argmin(l[next_])])] = top(k)
    by = {}
    for k in big:
        by.setdefault(top(k), []).append(k)
    cx, cy = l[small]+w[small]/2, t[small]+h[small]/2
    def dotted(ks):
        x0, y0, x1, y1 = l[ks].min(), t[ks].min(), r[ks].max(), b[ks].max()
        return x0, y0, x1, y1, small[(cx > x0-.5*sp) & (cx < x1+.9*sp) & (cy > y0-.2*sp) & (cy < y1+.35*sp)]
    lots = sorted(by.values(), key=lambda ks: l[ks].min())
    for i, ks in enumerate(lots):                               # letters set far apart: the dot after one leads on to the next
        if not ks:
            continue
        for more in lots[i+1:]:
            x0, y0, x1, y1, dots = dotted(ks)
            low = dots[(cy[np.searchsorted(small, dots)] > y1-.45*(y1-y0)) & (l[dots] > x1-.2*sp)]
            if more and len(low) and len(ks) < 4 and 0 < l[more].min()-r[low].max() < 1.35*(y1-y0) and l[more].min() > x1 \
                    and abs(b[more].max()-y1) < .3*(y1-y0) and abs(t[more].min()-y0) < .4*(y1-y0):
                ks += more
                more.clear()
                break
    out = []
    for ks in filter(None, lots):
        x0, y0, x1, y1, dots = dotted(ks)
        x0, y0 = min([x0, *l[dots]]), min([y0, *t[dots]])
        x1, y1 = max([x1, *r[dots]]), max([y1, *b[dots]])
        box = int(x0), int(y0), int(x1), int(y1)
        if .7*sp < y1-y0 < 3.2*sp and .25*sp < x1-x0 < 24*sp:
            out.append((box, len(ks), np.isin(label[box[1]:box[3], box[0]:box[2]], [*ks, *dots])))
    return out


def place(page, i, box, what):
    """The bar line a word ends at, or begins at, on its line of music. None if there is none beside it."""
    sy, (l, _, r, _) = page.systems[i], box
    sp = sy.staves[0].space
    if what == 'end':
        k = next((k for k in range(1, len(sy.bars)) if sy.bars[k] > r-2.2*sp), None)
        if k is None:                                           # behind the last bar line
            k = len(sy.bars)-1
            return k if l-sy.bars[k] < 3*sp and r-sy.bars[k] < 12*sp else None
        return k if r-l > 1.1*sp and sy.bars[k]-r < 9*sp else None
    j = min(range(len(sy.bars)-1), key=lambda j: abs(sy.bars[j]-l))
    return j if r-l < 9*sp and (-.7*sp < l-sy.bars[j] < 3*sp or j == 0 and 0 < l-sy.bars[0] < 9*sp) else None


def runs(box, part, most=5):
    """[(box, picture)] of every row of up to five neighbouring words in a group."""
    high = part.shape[0]
    full = part.any(0)
    edge = np.flatnonzero(np.diff(np.r_[False, full, False].astype(np.int8)))
    out = {}
    for apart in (.3, .5):                                      # letters of a word can stand far apart
        words = []
        for x0, x1 in zip(edge[::2], edge[1::2]):
            if words and x0-words[-1][1] < apart*high:
                words[-1][1] = x1
            else:
                words.append([x0, x1])
        for i in range(len(words)):
            for j in range(i, min(len(words), i+most)):
                span = words[i][0], words[j][1]
                if span not in out:
                    cut = part[:, span[0]:span[1]]
                    rows = np.flatnonzero(cut.any(1))
                    y0, y1 = rows[0], rows[-1]+1
                    out[span] = (box[0]+int(span[0]), box[1]+int(y0), box[0]+int(span[1]), box[1]+int(y1)), cut[y0:y1]
        if len(words) < 3:
            break
    return list(out.values())


def cuttings(mask, page):
    """[(box, line of music, 'end' or 'begin', picture)] of the words that stand at a bar line."""
    if not page.systems:
        return []
    out = []
    known = set()
    for whole, _, picture in groups(mask, page):
        x, y = (whole[0]+whole[2])/2, (whole[1]+whole[3])/2
        best = None                                             # the staff it belongs to
        for i, sy in enumerate(page.systems):
            for s in sy.staves:
                at = float(np.clip(x, s.x0, s.x1))
                gap = max(s.y(at, 4)-y, y-s.y(at, -4))/s.space
                if .4 < gap < 9 and (best is None or gap < best[0]):
                    best = gap, i, s
        if best is None:
            continue
        _, i, s = best
        over = s.row == 0 and y < s.y(float(np.clip(x, s.x0, s.x1)), 4)
        for box, part in runs(whole, picture):
            if (i, box) not in known and .7*s.space < box[3]-box[1] and .25*s.space < box[2]-box[0] < 24*s.space:
                out += [(box, i, what, part) for what in ('end', 'begin') if (what == 'end' or over) and place(page, i, box, what) is not None]
                known.add((i, box))
    return out


def looked(cuts):
    """likely() of cuttings."""
    return likely([(view(c[3]), c[3].shape[1]/c[3].shape[0]) for c in cuts])


def sheet(cuts):
    """(picture, [[places of the known word] for each row]). Every cutting stands there twice."""
    word, rows, where = beside(), [], []
    for *_, part, _ in cuts:
        a = part.astype(np.float32)
        k = min(HIGH/a.shape[0], (WIDE/2-word.shape[1]-120)/a.shape[1])
        a = cv2.resize(a, None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC if k > 1 else cv2.INTER_AREA)
        row, x, mine = np.zeros((ROW, WIDE), np.float32), 50, []
        for _ in range(2):
            y = 40+HIGH-a.shape[0]
            row[y:y+a.shape[0], x:x+a.shape[1]] = a
            x += a.shape[1]+28
            row[40:40+word.shape[0], x:x+word.shape[1]] = word
            mine.append((x, x+word.shape[1]))
            x += word.shape[1]+70
        rows.append(row); where.append(mine)
    return np.uint8(255*(1-np.clip(np.vstack(rows), 0, 1))), where


def spoken(lines, where):
    """The two readings of every cutting, without the known word."""
    out = [['', ''] for _ in where]
    for line in lines:
        for text, l, t, r, b in line:
            k, x = int((t+b)/2//ROW), (l+r)/2
            if not 0 <= k < len(where):
                continue
            (a0, a1), (b0, b1) = where[k]
            if a0-6 < x < a1+6 or b0-6 < x < b1+6:
                continue
            side = int(x > a1)
            out[k][side] = (out[k][side]+' '+text).strip()
    return out


def recognize(pngs, pages, cache, ink):
    """[[(two readings, box, line of music, 'end' or 'begin', shares of likely())]] for each page. Read once and kept."""
    script = Path(__file__).with_name('words.ps1')
    new = [(p, page) for p, page in zip(pngs, pages) if page.systems and not cache(p).exists()]

    def keep(p, rows):
        dst = cache(p)
        dst.parent.mkdir(parents=True, exist_ok=True)
        spare = dst.with_suffix(f'.{os.getpid()}.tmp')
        spare.write_text(json.dumps(rows), encoding='utf-8')
        spare.replace(dst)

    def pick(at):
        """The words of a page that may be one of the sought."""
        p, page = at
        cuts = cuttings(ink(p, page), page)
        cuts = [(*c, [round(float(v), 3) for v in q]) for c, q in zip(cuts, looked(cuts)) if q[0] < SURE or c[2] == 'begin' and q[4]+q[5] > .005]
        if not cuts:
            keep(p, [])
        return p, cuts

    def run(part):
        with tempfile.TemporaryDirectory() as temp:
            files, sheets = [], []
            for i, (p, cuts) in enumerate(part):
                for k in range(0, len(cuts), 55):                  # pictures higher than 10000 are not read
                    im, where = sheet(cuts[k:k+55])
                    files.append(str(Path(temp)/f'{i}-{k}.png')); sheets.append((p, cuts[k:k+55], where))
                    pdfpages.keep(files[-1], im)
            try:
                r = subprocess.run(['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(script), *files],
                                   capture_output=True, timeout=30+5*len(files), creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                read = [json.loads(q)['lines'] for q in r.stdout.decode('utf-8-sig').splitlines() if q.startswith('{')]
            except (OSError, subprocess.TimeoutExpired, ValueError, KeyError):
                read = []
            if len(read) != len(files):
                read = [[] for _ in files]                         # without the recognizer their look has to do
        by = {p: [] for p, _ in part}
        for (p, some, where), lines in zip(sheets, read):
            by[p] += [(said, *cut[:3], cut[4]) for said, cut in zip(spoken(lines, where), some)]
        for p, rows in by.items():
            keep(p, rows)
    if new:
        with ThreadPoolExecutor(6) as pool:
            some = [q for q in pool.map(pick, new) if q[1]]
            size = max(1, min(40, -(-len(some)//6)))
            list(pool.map(run, [some[i:i+size] for i in range(0, len(some), size)]))
    kept = []
    for p in pngs:
        try:
            kept.append(json.loads(cache(p).read_text(encoding='utf-8')))
        except (OSError, ValueError):
            kept.append([])
    return kept
