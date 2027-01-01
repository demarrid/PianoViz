"""Everything a printed page says beyond its notes: text, marks, and where pieces and movements begin.

  python pages.py PDF ...      write Saved/Performance/scores/<hash>.json
  python pages.py -progress PDF

The Clock reading stays as it is. This file sits beside it, in the same bar numbering, and is made again
whenever the reading or VERSION changes. Corrections made by the player live in their own file (see ScoreMap.h)."""
import json, re, subprocess, sys, tempfile, time
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np
import score as sc

VERSION = 2
OUT = sc.HOME/'scores'
progress = False


def tell(share, step):
    if progress:
        print(f'@{share:.3f}|{step}', flush=True)


# --- Text -------------------------------------------------------------------------------------------------------------

def images(pdf, key, name):
    """The page images the reading was made from, or fresh ones."""
    for d in (sc.ROOT/'Saved/Omr/clock/pdf'/key, sc.ROOT/'Saved/Omr/work/omr/pages'/name):
        found = sorted(d.glob('???.png')) if d.is_dir() else []
        if found:
            return found
    import cv2, pymupdf
    d = sc.HOME/'pages'/key
    d.mkdir(parents=True, exist_ok=True)
    with pymupdf.open(pdf) as doc:
        for i, p in enumerate(doc, 1):
            f = d/f'{i:03}.png'
            if not f.exists():
                z = 3508/max(p.rect.width, p.rect.height)
                pix = p.get_pixmap(matrix=pymupdf.Matrix(z, z), colorspace=pymupdf.csGRAY)
                cv2.imwrite(str(f), np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.stride)[:, :pix.width])
    return sorted(d.glob('???.png'))


def recognise(pngs, key):
    """Lines of text per page: [[(word, x, y, width, height), ...], ...]. Windows reads them, nothing leaves the computer."""
    cache = sc.HOME/'text'/f'{key}.json'
    if cache.exists():
        kept = json.loads(cache.read_text('utf8'))
        if len(kept) == len(pngs):
            return kept
    cache.parent.mkdir(parents=True, exist_ok=True)
    parts = [pngs[i::6] for i in range(6) if pngs[i::6]]
    with tempfile.TemporaryDirectory() as t:
        jobs = []
        for i, part in enumerate(parts):
            (Path(t)/f'{i}.txt').write_text('\n'.join(str(p) for p in part), 'utf-8-sig')
            jobs.append(subprocess.Popen(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(Path(__file__).with_name('ocr.ps1')),
                                          '-List', f'{t}/{i}.txt', '-Out', f'{t}/{i}.json'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                         creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)))
        found = {}
        for i, j in enumerate(jobs):
            said = j.communicate()[0]
            if j.returncode:
                print('No text recognition:', said.decode('utf8', 'replace')[-300:], flush=True)
                return [[] for _ in pngs]
            found.update(json.loads((Path(t)/f'{i}.json').read_text('utf8')))
    out = [[line for line in found.get(str(p)) or [] if line] for p in pngs]
    cache.write_text(json.dumps(out), 'utf8')
    return out


class Line:
    def __init__(self, words, page, scale):
        self.words = [(w, x*scale, y*scale, a*scale, b*scale) for w, x, y, a, b in words]
        self.page = page
        self.text = ' '.join(w[0] for w in words).strip()
        self.left = min(w[1] for w in self.words)
        self.right = max(w[1]+w[3] for w in self.words)
        self.top = min(w[2] for w in self.words)
        self.bottom = max(w[2]+w[4] for w in self.words)
        self.tall = float(np.median([w[4] for w in self.words if len(w[0]) > 1] or [w[4] for w in self.words]))
        self.middle = (self.left+self.right)/2


def lines_of(text, pngs, score):
    import cv2
    out = []
    for page, rows, png in zip(score.pages, text, pngs):
        h = cv2.imread(str(png), 0).shape[0] if page.height else 0
        scale = page.height/h if h else 1
        out.append(merge([Line(r, page.number, scale) for r in rows]))
    return out


def merge(lines):
    """A number and its title are often reported as two lines beside each other."""
    lines = sorted(lines, key=lambda l: (l.top, l.left))
    out = []
    for l in lines:
        near = next((o for o in out if abs((o.top+o.bottom)-(l.top+l.bottom)) < .8*max(o.tall, l.tall)
                     and -.5*l.tall < l.left-o.right < 1.6*max(l.tall, o.tall) and .6 < l.tall/max(1, o.tall) < 1.7), None)
        if near:
            near.__init__([(w, x, y, a, b) for w, x, y, a, b in near.words+l.words], l.page, 1)
        else:
            out.append(l)
    return out


def plain(s):
    return re.sub(r'[^a-z0-9]+', '', s.lower())


# --- Words that say how fast ------------------------------------------------------------------------------------------

# Beats a minute for the beat the meter counts in, the middle of common use.
SPEEDS = [('prestissimo', 184), ('presto', 168), ('vivacissimo', 160), ('vivace', 144), ('allegrissimo', 160), ('allegretto', 108),
          ('allegro', 132), ('moderato', 100), ('andantino', 80), ('andante', 72), ('larghetto', 60), ('adagietto', 66), ('adagio', 56),
          ('lento', 52), ('largo', 46), ('grave', 42), ('egualmente', 104), ('mosso', 0), ('animato', 0), ('maestoso', 84), ('tempo di marcia', 108),
          ('tempo di valse', 160), ('scherzo', 152), ('rondo', 126), ('stretto', 0), ('stretta', 0), ('alla marcia', 108)]
SHIFT = [(r'molto pi. mosso|assai pi. mosso', 1.25), (r'pi. (mosso|animato|presto|vivo|allegro)', 1.14), (r'poco pi. mosso', 1.08),
         (r'meno mosso|pi. (lento|moderato|tranquillo)', .86), (r'un poco animato|poco animato|animato il tempo|animando', 1.08),
         (r'stretto|stretta', 1.15)]
RAMP = [(r'^(poco )?rit(\b|\.|ard|en)|^rall|rallentando|ritenuto|ritardando|slargando|allargando|smorzando|estinto|calando', .78),
        (r'^accel|accelerando|stringendo|^string\b|precipitat|affrettando', 1.22)]
GROW = [(r'cresc|rinforz', 1), (r'\bdim|decresc|diminuendo|perdendo|morendo', -1)]
FEEL = {'dolcissimo': 1., 'dolce': 2.3, 'sotto voce': 1.5, 'mezza voce': 2.6, 'leggierissimo': 1.6, 'leggerissimo': 1.6}


def speed(text):
    t = text.lower()
    for name, bpm in SPEEDS:
        if name in t:
            return bpm
    return None


def metronome(text):
    """The number after an equals sign. Text recognition reads the note as noise and a closing bracket as a 1.

    Where the sign itself is lost, only a word for a tempo beside it makes a number a speed. Page numbers such as "72 (104)" and
    fingerings such as "3 [5]" look just the same."""
    if not re.search(r'=|\b[Jj]\s*-', text) and not speed(text):
        return None
    m = re.search(r'[\[\(].{0,6}?[=\-:]?\s*(\d{2,4})(?:\s*[-–]\s*(\d{2,4}))?\s*\.?\s*[\]\)]?\s*$', text) or \
        re.search(r'(?:=|[Jj]\s*[-=])\s*(\d{2,4})(?:\s*[-–]\s*(\d{2,4}))?', text) or \
        re.search(r'[A-Za-z]\s+(\d{2,3})(?:\s*[-–]\s*(\d{2,4}))\s*$', text) or re.search(r'^[A-Z][a-z]+\s+(\d{2,3})\s+1$', text)
    if not m:
        return None
    values = []
    for v in m.groups():
        if v:
            if len(v) == 4 or (len(v) == 3 and int(v) > 220 and v[-1] == '1'):
                v = v[:-1]
            values.append(int(v))
    values = [v for v in values if 30 <= v <= 220]
    return sum(values)/len(values) if values else None


def equals(gray, word, scale):
    """The equals sign standing right before a number, from its ink, as a word of its own. Text recognition often leaves it out."""
    import cv2
    x0, y0, h = word[1]/scale, word[2]/scale, word[4]/scale
    left = max(0, int(x0-1.3*h))
    crop = gray[max(0, int(y0)):int(y0+h), left:int(x0+.1*h)]
    if crop.size == 0:
        return None
    n, _, st, _ = cv2.connectedComponentsWithStats((crop < 140).astype(np.uint8), connectivity=8)
    bars = [st[i] for i in range(1, n) if .3*h < st[i][2] < .95*h and st[i][3] < .2*h and st[i][2] > 3*st[i][3]]
    for a in bars:
        for b in bars:
            if .08*h < b[1]-a[1] < .45*h and abs(a[0]-b[0]) < .1*h and abs(a[2]-b[2]) < .12*h:
                return ('=', (left+a[0])*scale, word[2], a[2]*scale, word[4])
    return None


def unit_of(gray, line, scale):
    """The length of the note printed in a metronome mark, in quarters, from its ink. None when it cannot be told."""
    import cv2
    word = next((w for w in line.words if re.search(r'[\[\(=]', w[0])), None) or line.words[-1]
    x0, y0, x1, y1 = word[1]/scale, line.top/scale, (word[1]+word[3])/scale, line.bottom/scale
    h = y1-y0
    crop = gray[max(0, int(y0-.35*h)):int(y1+.35*h), max(0, int(x0-1.6*h)):int(x1)]
    if crop.size == 0:
        return None
    mask = (crop < 140).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    best = None
    for i in range(1, n):
        x, y, w, t, area = st[i]
        if t < .55*h or w > 1.3*h or w < .18*h or t > 1.6*h:
            continue
        part = lab[y:y+t, x:x+w] == i
        low, high = part[int(.68*t):], part[:int(.6*t)]
        wide = low.any(0).mean()
        stem = high.any(0).mean()
        if wide < .55:                                    # a bracket or a letter without a head at its foot
            continue
        fill = low.sum()/max(1, low.any(1).sum()*low.any(0).sum())
        right = high[:, int(.62*w):].any(0).mean() if w > 4 else 0
        kind = 2. if fill < .5 else .5 if stem > .45 and right > .5 else 1.
        after = [st[j] for j in range(1, n) if j != i and st[j][2] < .3*h and st[j][3] < .3*h and st[j][4] > 8
                 and x+w-.1*h < st[j][0] < x+w+.4*h and st[j][1] > y+.55*t]
        best = kind*1.5 if len(after) == 1 else kind
        break
    return best


# --- Marks ------------------------------------------------------------------------------------------------------------

LEVELS = {'dynam_pppp': -.6, 'dynam_ppp': 0., 'dynam_pp': 1., 'dynam_p': 2., 'dynam_mp': 3., 'dynam_mf': 4., 'dynam_f': 5., 'dynam_ff': 6., 'dynam_fff': 7.}
TOUCH = {'artic_stacc': 'stacc', 'artic_stacciss': 'wedge', 'artic_ten': 'ten', 'artic_acc': 'acc', 'artic_marc': 'marc', 'fermata': 'ferm',
         'arpeg': 'arp', 'trill': 'trill', 'mordent': 'mordent'}


class Places:
    """Where a point on the page lies in the music."""
    def __init__(self, score):
        self.score = score
        self.at = defaultdict(list)
        for r in score.notes:
            if not r['grace']:
                self.at[int(r['bar'])].append((float(r['x']), float(r['beat'])-score.bars[r['bar']]['start'], int(r['staff']), int(r['pitch'])))
        for bar, beat, x in score.rests:
            self.at[bar].append((x, beat, -1, 0))

    def system(self, page, y):
        best = min(page.systems, key=lambda s: 0 if s['top'] <= y <= s['bottom'] else min(abs(y-s['top']), abs(y-s['bottom'])), default=None)
        return best

    def bar(self, system, x):
        a, b = system['bars']
        for n in range(a, b):
            if x < self.score.bars[n]['right']+.3*system['space']:
                return n
        return b-1

    def beat(self, n, x, space, staff=None, reach=1.6):
        """(beat, whether a note stands there)"""
        here = self.at.get(n, [])
        if not here:
            return 0., False
        rows = {}
        for px, beat, s, _ in here:
            if staff is None or s == staff:
                rows.setdefault(round(beat, 4), []).append(px)
        if not rows:
            return self.beat(n, x, space) if staff is not None else (0., False)
        pairs = sorted((b, float(np.median(v))) for b, v in rows.items())
        near = min(pairs, key=lambda p: abs(p[1]-x))
        if abs(near[1]-x) < reach*space:
            return near[0], True
        xs = np.maximum.accumulate([p[1] for p in pairs])
        return float(np.interp(x, xs, [p[0] for p in pairs])), False


def marks(score, where, places, joined):
    """Signs the detector saw, placed in bars and beats."""
    out = []
    for page in score.pages:
        f = where/f'{page.number:03}.pkl' if where else None
        if not f or not f.exists() or not page.systems:
            continue
        found = sc.findings(f)
        k = page.height/found['shape'][0]
        for d in found['dets']:
            c, conf = d['cls'], d['conf']
            if conf < .45 or not (c in LEVELS or c in TOUCH or c.startswith(('dynam_s', 'dynam_fp', 'hairpin', 'curve', 'pedal', 'barLine_f', 'barLine_d', 'barLine_r', 'meterSig'))):
                continue
            x0, y0, x1, y1 = (v*k for v in d['xyxy'])
            system = places.system(page, (y0+y1)/2)
            space = system['space']
            upper, lower = system['top']+5*space, system['bottom']-5*space
            y = (y0+y1)/2
            staff = 0 if system['staves'] < 2 or y < (upper+lower)/2 else 1
            n = places.bar(system, (x0+x1)/2)
            row = dict(bar=n, conf=round(conf, 2))
            if c in LEVELS:
                beat, _ = places.beat(n, x0+.5*space, space, reach=2.5)
                out.append({**row, 'k': 'dyn', 'beat': beat, 'v': LEVELS[c], 'staff': staff if y < upper-2*space or y > lower+2*space else -1})
            elif c.startswith('dynam_'):
                beat, _ = places.beat(n, x0+.6*space, space, reach=3)
                out.append({**row, 'k': 'sf', 'beat': beat, 'staff': staff})
                if c == 'dynam_fp':
                    out.append({**row, 'k': 'dyn', 'beat': beat+.05, 'v': 2., 'staff': -1})
            elif c.startswith('hairpin'):
                a, z = places.bar(system, x0+space), places.bar(system, x1-space)
                out.append({**row, 'k': 'pin', 'bar': a, 'beat': places.beat(a, x0, space)[0], 'bar2': z, 'beat2': places.beat(z, x1, space)[0],
                            'v': 1 if c.endswith('cres') else -1})
            elif c == 'pedal':
                beat, _ = places.beat(n, x0+space, space, reach=2.5)
                out.append({**row, 'k': 'ped', 'beat': beat})
            elif c.startswith('barLine'):
                last = (x0+x1)/2 > score.bars[n]['right']-2*space
                out.append({**row, 'k': c[8:], 'bar': n, 'beat': score.bars[n]['length'] if last else 0.})
            elif c.startswith('meterSig'):
                out.append({**row, 'k': 'meter', 'beat': 0., 'v': c[9:], 'x': round((x0-score.bars[n]['left'])/space, 1)})
            elif c == 'curve':
                a, z = places.bar(system, x0+.8*space), places.bar(system, x1-.8*space)
                (b0, on0), (b1, on1) = places.beat(a, x0, space, staff, 2.2), places.beat(z, x1, space, staff, 2.2)
                left, right = x0 < score.bars[system['bars'][0]]['left']+7*space, x1 > system['right']-1.2*space
                t0, t1 = score.bars[a]['start']+b0, score.bars[z]['start']+b1
                if t1 <= t0+.01 and not right:
                    continue
                if (a, round(b0, 3), staff) in joined and not right:   # a tie, or a slur no longer than one
                    between = [1 for m in range(a, z+1) for px, b, s, _ in places.at.get(m, ()) if s == staff and t0+.01 < score.bars[m]['start']+b < t1-.01]
                    if not between and x1-x0 < 14*space:
                        continue
                out.append({**row, 'k': 'slur', 'bar': a, 'beat': b0, 'bar2': z, 'beat2': b1, 'staff': staff,
                            'up': int(y < (upper if staff == 0 else lower)), 'open': int(right), 'from': int(left and not on0)})
            else:
                beat, sure = places.beat(n, (x0+x1)/2 if c != 'arpeg' else x1+1.2*space, space, None if c == 'arpeg' else staff)
                if sure:
                    out.append({**row, 'k': TOUCH[c], 'beat': beat, 'staff': -1 if c == 'arpeg' and y1-y0 > 9*space else staff,
                                'hi': int(y < (upper if staff == 0 else lower))})
    out.sort(key=lambda m: (m['bar'], m['beat']))
    return out


def ties(score):
    """Places where a tie begins, as (bar, beat, staff)."""
    return {(int(r['bar']), round(float(r['beat'])-score.bars[r['bar']]['start'], 3), int(r['staff'])) for r in score.notes if r['start']}


# --- Where the music divides ------------------------------------------------------------------------------------------

NUMBER = re.compile(r"^(?:(?:no|nr|n[°ºo])\s*[\.,:]?\s*)?(\d{1,2}|[IVXL]{1,5})\s*[\.,:](?!\d)\s*(.*)$", re.I)
VARIATION = re.compile(r"^var(?:iation|iatio|\b|\.|[il]\b)\s*\.?\s*([0-9]{1,2}|[ivxl1]{1,6})?", re.I)
ROMAN = dict(I=1, V=5, X=10, L=50)


def roman(s):
    s = s.upper().replace('1', 'I')
    if not s or set(s)-set(ROMAN):
        return None
    v = [ROMAN[c] for c in s]
    return sum(-a if a < b else a for a, b in zip(v, v[1:]+[0]))


def numbered(text):
    """(number, title) of a heading such as "4. MAZEPPA", "No. 4, in D Minor" or "2."."""
    text = re.sub(r'^[Ll1I]\s*\.?\s+(?=[A-Z]{4})', '1. ', text.strip())     # a misread "1."
    m = NUMBER.match(text)
    if not m:
        return None
    n = int(m[1]) if m[1].isdigit() else roman(m[1])
    return (n, m[2].strip(' .,-')) if n and n < 60 else None


KEYS = {'maj': 'major', 'min': 'minor'}


def bare(title):
    """Without the brackets around all of it, or one that never closes."""
    return re.sub(r'^\((.*)\)$', r'\1', re.sub(r'\s*\([^)]*$', '', title) or title)


def nice(title):
    """Titles are usually engraved in capitals."""
    small = {'du', 'de', 'des', 'la', 'le', 'les', 'et', 'and', 'of', 'the', 'in', 'da', 'di', 'von', 'der', 'die', 'das', 'a'}
    title = re.sub(r'\s+', ' ', re.sub(r'[|_~*®©"“”]+', '', title)).strip(' .,-')
    title = bare(title)
    if sum(c.isupper() for c in title) > .6*sum(c.isalpha() for c in title):
        title = ' '.join(w.lower() if w.lower() in small and i else w[:1].upper()+w[1:].lower() for i, w in enumerate(title.split()))
    return re.sub(r'\b([A-G])b (Major|Minor)', '\\1\u266d \\2', re.sub(r'\b([A-G])# (Major|Minor)', '\\1\u266f \\2', title))


def running(lines):
    """Headers and footers come back at the same height page after page."""
    seen = defaultdict(set)
    for rows in lines:
        for l in rows:
            seen[plain(re.sub(r'\d+', '', l.text)), round(l.top/60)].add(l.page)
    common = {k for k, v in seen.items() if len(v) >= 4 and len(k[0]) > 3}
    return lambda l: any((plain(re.sub(r'\d+', '', l.text)), round(l.top/60)+d) in common for d in (-1, 0, 1))


def measure_numbers(score, lines):
    """The printed bar number at the left of each system, where one was read."""
    out = {}
    k = 0
    for page, rows in zip(score.pages, lines):
        for s in page.systems:
            top = s['top']+3*s['space']
            near = [l for l in rows if re.fullmatch(r'\[?\d{1,3}\]?', l.words[0][0]) and abs(l.left-s['left']) < 4*s['space'] and top-6*s['space'] < l.bottom < top+.8*s['space']]
            if near:
                out[k] = int(re.sub(r'\D', '', min(near, key=lambda l: top-l.bottom).words[0][0]))
            k += 1
    return out


WEIGHTS = dict(title=3.4, number=1.6, indent=1.1, final=1.7, double=.5, reset=1.6, tempo=.8, key=.5, meter=.7, gap=.4, opening=9., tie=-2.5, page=0.)
BIAS = -3.6


def headings(score, lines):
    """Text standing above each system: [(system index, page, system, [lines])]."""
    skip = running(lines)
    k = 0
    for page, rows in zip(score.pages, lines):
        floor = 0.
        for s in page.systems:
            top = s['top']+3*s['space']
            above = [l for l in rows if floor < l.bottom < top+.5*s['space'] and l.top < top-.5*s['space'] and not skip(l)
                     and not re.fullmatch(r'[\W\d]{1,4}', l.text.replace('.', 'x'))]
            yield k, page, s, above, (top-floor)/s['space']
            floor = s['bottom']-3*s['space']
            k += 1


def boundaries(score, lines, signs):
    """Every system that could begin something, with its evidence. A new page is noted and counts for nothing."""
    printed = measure_numbers(score, lines)
    sig = defaultdict(list)
    ends = defaultdict(list)
    for m in signs:
        if m['k'] == 'meter' and m['x'] < 12:
            sig[m['bar']].append(m['v'])
        if m['k'] in ('final', 'double', 'repeat_end') and m['beat'] > 0:
            ends[m['bar']].append(m['k'])
    tied = {b for b, _, _ in ()}
    crossing = set()
    for r in score.notes:                                 # a tie running over the bar line keeps the music together
        b = score.bars[r['bar']]
        if r['start'] and abs(r['beat']+r['length']-b['start']-b['length']) < 1e-3:
            crossing.add(int(r['bar'])+1)
    rows = list(headings(score, lines))
    lefts = [s['left'] for _, _, s, _, _ in rows]
    margin = float(np.median(lefts)) if lefts else 0
    gaps = float(np.median([g for *_, g in rows])) if rows else 0
    out = []
    for i, (k, page, s, above, gap) in enumerate(rows):
        space, first = s['space'], s['bars'][0]
        e = {}
        best = None
        for l in above:
            number = numbered(l.text)
            central = abs(l.middle/page.width-.5) < (.06 if len(l.text) > 4 else .03)
            letters = sum(c.isalpha() for c in l.text)
            big = l.tall/space
            if VARIATION.match(l.text) or not central or (letters < 3 and not number):
                continue
            if speed(l.text) and not number and big < 2.4 and not page.number == score.pages[0].number:
                continue
            merit = big+(2 if number else 0)
            if big > (1.5 if number else 2.2) and (best is None or merit > best[0]):
                best = (merit, l, number)
        if best:
            e['title'] = 1.
            if best[2]:
                e['number'] = 1.
        if s['left']-margin > 3*space:
            e['indent'] = min(1.5, (s['left']-margin)/(6*space))
        if i:
            before = ends.get(first-1, [])
            if 'final' in before:
                e['final'] = 1.
            elif 'double' in before or 'repeat_end' in before:
                e['double'] = 1.
            if score.bars[first]['fifths'] != score.bars[first-1]['fifths']:
                e['key'] = 1.
            if first in crossing:
                e['tie'] = 1.
            past = next((printed[j] for j in range(k-1, max(-1, k-6), -1) if j in printed), None)
            after = next(((j, printed[j]) for j in range(k, k+4) if j in printed), None)
            if past and after and after[1] <= rows[after[0]][2]['bars'][0]-first+3 and past > after[1]:
                e['reset'] = 1.
        else:
            e['opening'] = 1.
        if first in sig:
            e['meter'] = 1.
        tempo = [l for l in above if speed(l.text) and l.left < s['left']+16*space and gapless(l, s)]
        if tempo:
            e['tempo'] = 1.
        if gap > 1.35*gaps and i:
            e['gap'] = min(1.5, gap/gaps-1)
        if s is page.systems[0]:
            e['page'] = 1.
        z = BIAS+sum(WEIGHTS[n]*v for n, v in e.items())
        solid = {n for n, v in e.items() if v > 0} & {'title', 'number', 'final', 'reset', 'indent', 'opening'}
        chance = 1/(1+np.exp(-z)) if len(solid) > 1 or e.get('opening') or e.get('number') else min(.45, 1/(1+np.exp(-z)))
        out.append(dict(system=k, bar=first, page=page.number, share=round(s['top']/page.height, 4), evidence={n: round(float(v), 2) for n, v in e.items()},
                        confidence=round(float(chance), 3), heading=[l.text for l in above if l.tall > 1.4*space], best=best,
                        tempo=[l.text for l in tempo]))
    return out


def gapless(l, s):
    return s['top']+3*s['space']-l.bottom < 9*s['space']


def variations(score, lines, places):
    """Headings such as VAR. III, which may stand over the middle of a system."""
    out = []
    for k, page, s, above, _ in headings(score, lines):
        for l in above:
            m = VARIATION.match(l.text)
            if not m or l.tall > 4*s['space']:
                continue
            a, b = s['bars']
            starts = [(abs(score.bars[n]['left']+(3 if n == a else 0)*s['space']-l.left), n) for n in range(a, b)]
            n = min(starts)[1]
            t = (m[1] or '')
            out.append(dict(bar=n, page=page.number, share=round(s['top']/page.height, 4), number=int(t) if t.isdigit() else roman(t), text=l.text))
    return out


def tempos(score, lines, pngs, places):
    """Tempo marks, gradual changes and words about loudness and color, with their place."""
    import cv2
    out = []
    grays = {}

    def ink(page):
        if page.number not in grays:
            g = cv2.imread(str(pngs[page.number-1]), 0)
            grays[page.number] = (g, page.height/g.shape[0])
        return grays[page.number]

    for k, page, s, above, clear in headings(score, lines):
        space = s['space']
        # A number alone is a page, a bar or a finger, unless an equals sign stands before it.
        for l in lines[page.number-1]:
            if l not in above and re.fullmatch(r'\W{0,3}\d{2,3}', l.text.strip()) and s['top']+(3-min(clear, 16))*space < l.bottom < s['top']+3.5*space and page.height:
                sign = equals(ink(page)[0], l.words[-1], ink(page)[1])
                if sign:
                    above.append(Line([sign, l.words[-1]], l.page, 1))
        inside = [l for l in lines[page.number-1] if s['top']+3*space <= (l.top+l.bottom)/2 <= s['bottom']+2*space]
        for l in above+inside:
            text = l.text.strip()
            low = text.lower()
            if len(low) < 3 or l.tall > 4*space:
                continue
            top = l in above
            n = places.bar(s, l.left+.5*space)
            if s['top']+3*space-l.bottom > 16*space:
                continue
            beat, _ = places.beat(n, l.left+(.5 if n > s['bars'][0] else 4)*space, space, reach=2.5)
            if l.left < score.bars[n]['left']+(9 if n == s['bars'][0] else 2)*space:
                beat = 0.
            row = dict(bar=n, beat=beat, text=text)
            bpm = metronome(text) if top else None
            word = speed(text)
            shift = next((v for p, v in SHIFT if re.search(p, low)), None)
            ramp = next((v for p, v in RAMP if re.search(p, low)), None)
            if re.search(r'\ba tempo\b|^tempo (i|1|l|primo|giusto)\b', low):
                out.append({**row, 'k': 'back', 'first': int(bool(re.search(r'tempo (i|1|l|primo)\b', low)))})
            elif top and (bpm or word) and not ramp:
                if bpm:
                    row['unit'] = unit_of(ink(page)[0], l, ink(page)[1])
                if shift and not bpm:
                    out.append({**row, 'k': 'shift', 'v': shift})
                else:
                    out.append({**row, 'k': 'tempo', 'bpm': bpm, 'word': word or 0})
            elif shift:
                out.append({**row, 'k': 'shift', 'v': shift})
            elif ramp:
                # Dashes show how far it goes.
                tail = [w for w in l.words if re.fullmatch(r'[-–—\.\s]+', w[0])]
                end = l.right+(3*space if tail else 0)
                z = places.bar(s, end) if tail else min(n+1, len(score.bars)-1)
                beat2 = places.beat(z, end, space)[0] if tail else score.bars[z]['length']
                out.append({**row, 'k': 'ramp', 'v': ramp, 'bar2': z, 'beat2': beat2})
            grow = next((v for p, v in GROW if re.search(p, low)), None)
            if grow:
                out.append({**row, 'k': 'grow', 'v': grow, 'span': 4. if 'molto' in low or 'poco a poco' in low else 2.})
            if 'una corda' in low or 'una corda'.replace(' ', '') in low.replace(' ', ''):
                out.append({**row, 'k': 'soft', 'v': 1})
            if 'tre corde' in low or 'tutte' in low:
                out.append({**row, 'k': 'soft', 'v': 0})
            feel = next((v for w, v in FEEL.items() if w in low), None)
            if feel is not None:
                out.append({**row, 'k': 'feel', 'v': feel})
    return sorted(out, key=lambda m: (m['bar'], m['beat']))


def meter_of(score, a, b, signs):
    """(beats, unit) a passage is written in. A pickup or a cadenza must not decide."""
    sig = [m['v'] for m in signs if m['k'] == 'meter' and m['bar'] == a and m['x'] < 14 and re.fullmatch(r'\d+_\d+', m['v'])]
    if sig:
        beats, unit = Counter(sig).most_common(1)[0][0].split('_')
        return int(beats), int(unit)
    c = Counter((round(r['meter']*r['unit']/4), r['unit']) for r in score.bars[a:min(b, a+24)])
    return c.most_common(1)[0][0]


def compound(meter):
    return meter[1] >= 8 and meter[0] % 3 == 0 and meter[0] > 3


def pace(word, meter, rate, text=''):
    """What a word alone means, in quarters a minute, with `rate` attacks a quarter in the busier hand.

    Checked against the followed recordings and the printed metronome marks: 15 % off on average."""
    if word >= 100 and re.search(r'non (tr?oppo|tanto)|ma non|\bq?uasi\b', text.lower()):
        word *= .75
    beat = 4/meter[1]*(3 if compound(meter) else 1)
    q = word*beat
    if beat > 1 and q*rate/60 > 14:                       # so many notes that the word can only mean the quarter
        q = word
    return float(min(q, 17*60/rate) if rate else q)       # no hand plays faster for long


def quarters(mark, meter, rate=0.):
    """Quarter notes a minute. The ink, the word beside it and the busiest passage all have a say in the unit."""
    word = mark.get('word') or 0
    beat = 4/meter[1]*(3 if compound(meter) else 1)
    if mark.get('bpm'):
        def cost(u):
            q = mark['bpm']*u
            ink = mark.get('unit')
            return ((abs(np.log(q/(word*beat))) if word else 0) + (0 if not ink or u == ink or (ink == 1. and u == 1.5) else .45)
                    + max(0, q*rate/60-15)*.2)
        return float(mark['bpm']*min((.5, 1.5, 3.) if compound(meter) else (.5, 1., 2.), key=cost))
    return pace(word, meter, rate, mark.get('text', '')) if word else None


def busy(score, a, b):
    """Attacks per quarter of the busier hand in a passage, the fastest that lasts."""
    n = score.notes[(score.notes['bar'] >= a) & (score.notes['bar'] < b) & ~score.notes['grace']]
    if not len(n):
        return 1.
    count = Counter()
    for bar, staff, beat in {(int(r['bar']), int(r['staff']) % 2, round(float(r['beat']), 3)) for r in n}:
        count[bar, staff] += 1
    rates = sorted(max(count[k, 0], count[k, 1])/score.bars[k]['length'] for k in {k for k, _ in count})
    return rates[int(.8*(len(rates)-1))]


def settle(score, a, b, words, meter):
    """The tempo a piece starts in, in quarters a minute, and where it came from."""
    opening = [m for m in words if m['k'] == 'tempo' and a <= m['bar'] <= a+1]
    first = next((m for m in opening if m.get('word')), opening[0] if opening else None)
    if first and not first.get('bpm'):                    # the number may stand apart from its word
        number = next((m for m in opening if m.get('bpm') and m['bar'] == first['bar']), None)
        first = {**first, 'bpm': number['bpm'], 'unit': number.get('unit')} if number else first
    rate = busy(score, a, min(b, a+40))
    q = quarters(first, meter, rate) if first else None
    if q:
        return q, 'metronome mark' if first.get('bpm') else 'word'
    q = 6.5*60/rate if rate > 5 else 96
    return float(np.clip(q, 40, 160)), 'guess'


def sections(score, a, b, words, signs):
    """Bars inside a piece where it changes: double bars, a new key, a new tempo."""
    cuts = defaultdict(set)
    for m in signs:
        if m['k'] in ('double', 'final') and a <= m['bar'] < b:
            n = m['bar']+(1 if m['beat'] > 0 else 0)
            cuts[n].add('double bar')
    for n in range(a+1, b):
        if score.bars[n]['fifths'] != score.bars[n-1]['fifths']:
            cuts[n].add('key')
        if abs(score.bars[n]['meter']-score.bars[n-1]['meter']) > 1e-6 and any(m['k'] == 'meter' and m['bar'] == n for m in signs):
            cuts[n].add('meter')
    label = {}
    for m in words:
        if m['k'] in ('tempo', 'shift', 'back') and a < m['bar'] < b and (m['k'] != 'back' or m['first']):
            n = m['bar']+(1 if m['beat'] > .5*score.bars[m['bar']]['length'] else 0)
            cuts[n].add('tempo')
            label.setdefault(n, m['text'])
    strong = sorted(n for n, why in cuts.items() if a+2 < n < b-2 and ('tempo' in why or len(why) > 1))
    kept = [a]
    for n in strong:
        if n-kept[-1] >= 4:
            kept.append(n)
    if len(kept) < 2:
        return []
    return [dict(bar=n, end=(kept+[b])[i+1], title=clean(label.get(n, '')) or f'Section {i+1}', why=sorted(cuts.get(n, []))) for i, n in enumerate(kept)]


def clean(text):
    text = re.sub(r'[\[\(].*$', '', text)
    text = re.sub(r'\s*\d.*$', '', text)
    text = text.replace('Pii', 'Pi\u00f9').replace('pii', 'pi\u00f9').replace('Pi\ufffd', 'Pi\u00f9').replace('pi\ufffd', 'pi\u00f9')
    return re.sub(r'\s+', ' ', re.sub(r'[^\w\s\.\'\u00c0-\u024f-]', '', text)).strip(' .-')


DEDICATION = re.compile(r"^(a|à|an|to|dem|der|für|pour)\s+(m\.|mr|mme|monsieur|madame|frau|herrn?|f[iü]+rst|charles|son)|gewidmet|dedicated|dédié|komponiert|herausgegeben|fingersatz|composed|edited|^(franz|frédéric|johannes|ludwig|sergei|w\. ?a\.) ", re.I)


def catalogue(name):
    """op10no4 and s139no4 read better as Op. 10 No. 4 and S. 139 No. 4."""
    m = re.fullmatch(r'(op|s|k|bwv|v|d|hob)(\d+)(?:(no|book)(\d+))?(.*)', name.lower())
    if not m:
        return name.replace('_', ' ')
    head = {'op': 'Op.', 's': 'S.', 'k': 'K.', 'bwv': 'BWV', 'v': 'V.', 'd': 'D.', 'hob': 'Hob.'}[m[1]]
    return f"{head} {m[2]}"+(f" {'No.' if m[3] == 'no' else 'Book'} {m[4]}" if m[3] else '')+(f' ({m[5]})' if m[5] else '')


def structure(score, lines, signs, words, places, name):
    found = boundaries(score, lines, signs)
    starts = [f for f in found if f['confidence'] >= .5]
    named = {v['bar'] for v in variations(score, lines, places)}
    maybe = [f for f in found if .3 <= f['confidence'] < .5 and f['bar'] not in named and set(f['evidence']) != {'title'}]
    if not starts:
        return dict(title=name, kind='piece', pieces=[]), []
    # What the headings have in common tells a collection from the movements of one work.
    numbers = [f['best'][2] for f in starts if f['best'] and f['best'][2]]
    titled = [n for n in numbers if n[1] and not speed(n[1])]
    collection = len(numbers) >= 2 and (len(titled) >= .5*len(numbers) or len(numbers) >= 3)
    first = starts[0]
    top = [t for t in first['heading'] if not numbered(t) and sum(c.isalpha() for c in t) > 5 and not speed(t) and len(t) < 60]
    ranked = []
    for k, page, s, above, _ in headings(score, lines):
        if s['bars'][0] == first['bar']:
            ranked = [(l.tall*min(1, sum(c.isalpha() for c in l.text)/14), l) for l in above if l.text in top and abs(l.middle/page.width-.5) < .12
                      and not DEDICATION.search(l.text) and l.tall > 2.2*s['space']]
            break
    # Of several large lines the first is the title. The rest translate it or say more.
    whole = nice(next(l for m, l in ranked if m > .8*max(r[0] for r in ranked)).text) if ranked else catalogue(name)
    whole = re.sub(r',?\s*(part|book|heft|livre)\s*[I1l\d]+$', '', whole, flags=re.I) if len(starts) > 1 else whole
    var = variations(score, lines, places)
    pieces = []
    total = len(score.bars)
    for i, f in enumerate(starts):
        a, b = f['bar'], starts[i+1]['bar'] if i+1 < len(starts) else total
        meter = meter_of(score, a, b, signs)
        tempo, source = settle(score, a, b, words, meter)
        n = f['best'][2] if f['best'] else None
        title = ''
        if n:
            title = nice(n[1])
            title = f'No. {n[0]} {title}'.strip() if not title or title.startswith('in ') else f'{n[0]}. {title}'
        elif i and f['tempo']:
            title = f'{i+1}. {clean(f["tempo"][0])}'
        elif f['tempo'] and len(starts) > 1:
            title = f'1. {clean(f["tempo"][0])}'
        title = title or (whole if len(starts) == 1 else f'{i+1}')
        bar = score.bars[a]
        z = score.bars[b-1]
        kids = [v for v in var if a <= v['bar'] < b]
        inner = []
        if len(kids) >= 2:
            marks_ = [dict(bar=a, title='Theme', number=0)]*(kids[0]['bar'] > a+3)+kids
            inner = [dict(kind='variation', bar=v['bar'], end=(marks_[j+1]['bar'] if j+1 < len(marks_) else b), why=['heading'],
                          title=v.get('title') or f"Variation {v['number'] or j+(marks_[0].get('number') != 0)}") for j, v in enumerate(marks_)]
            inner = [v for v in inner if v['end'] > v['bar']]
        else:
            inner = [dict(kind='section', **v) for v in sections(score, a, b, words, signs)]
        pieces.append(dict(id=f'{i+1}', kind='piece' if collection or len(starts) == 1 else 'movement', title=title, number=n[0] if n else i+1, bar=a, end=b,
                           page=f['page'], share=f['share'], lastPage=z['page'], confidence=f['confidence'], evidence=f['evidence'],
                           tempo=round(tempo, 2), tempoFrom=source, tempoText=clean(f['tempo'][0]) if f['tempo'] else '',
                           meter=list(meter), fifths=bar['fifths'], sections=inner))
    head = dict(title=whole, kind='collection' if collection else 'work' if len(starts) > 1 else 'piece', pieces=pieces)
    return head, [dict(bar=f['bar'], page=f['page'], share=f['share'], confidence=f['confidence'], evidence=f['evidence'], heading=f['heading'][:3]) for f in maybe]


def make(pdf):
    pdf = Path(pdf)
    key = sc.digest(pdf)
    tell(.02, 'Opening the score')
    score = sc.load(key)
    pngs = images(pdf, key, pdf.stem)
    tell(.1, 'Reading titles and tempo marks')
    lines = lines_of(recognise(pngs, key), pngs, score)
    places = Places(score)
    tell(.6, 'Placing dynamics and phrasing')
    signs = marks(score, sc.evidence(key, pdf.stem), places, ties(score))
    words = tempos(score, lines, pngs, places)
    tell(.9, 'Finding pieces and sections')
    head, maybe = structure(score, lines, signs, words, places, pdf.stem)
    for p in head['pieces']:
        inner = [m for m in words if m['k'] == 'tempo' and p['bar'] <= m['bar'] < p['end']]
        for m, end in zip(inner, [m['bar'] for m in inner[1:]]+[p['end']]):
            m['quarters'] = quarters(m, p['meter'], busy(score, m['bar'], min(max(end, m['bar']+4), p['end'], m['bar']+40)))
        for m in inner:                                   # a number printed beside a word says what the word means
            number = next((o for o in inner if o.get('bpm') and o['bar'] == m['bar'] and abs(o['beat']-m['beat']) < 2), None)
            if number and not m.get('bpm'):
                m['quarters'] = number['quarters']
    keep = [m for m in signs if m['k'] not in ('meter', 'single')]
    data = tidy(dict(version=VERSION, release=sc.release(key), source=pdf.name, bars=len(score.bars), notes=int(len(score.notes)),
                pages=[dict(first=p.first, systems=[[s['bars'][0], round(s['top']/max(1, p.height), 4), round(s['bottom']/max(1, p.height), 4)] for s in p.systems]) for p in score.pages],
                structure=head, unsure=maybe, words=words, marks=keep))
    OUT.mkdir(parents=True, exist_ok=True)
    tmp = OUT/f'{key}.partial'
    tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')), 'utf8')
    tmp.replace(OUT/f'{key}.json')
    write_map(data, OUT/f'{key}.map')
    tell(1, 'Done')
    return data


def tidy(data):
    """Put right what the eye reads over: letters the scanner confuses, and numbers that cannot follow each other."""
    def words(text):
        text = re.sub(r"\b([Pp])i[uüúùhdlòó]\b", lambda m: m[1]+'iù', text)
        text = re.sub(r'^(\d+)(?=[A-Za-z]{4})', lambda m: m[1]+' ', text)
        text = re.sub(r"\bEtudes D'? ?Execution\b", "Études d'exécution", text, flags=re.I)
        return re.sub(r'\s+', ' ', text).strip()
    s = data['structure']
    s['title'] = bare(words(s['title']))
    if s['title'].split() and len(s['title'].split()) > 1 and s['title'].split()[1].islower() and s['title'].split()[0].isdigit():
        s['title'] = ' '.join(w.capitalize() if i == 1 else w for i, w in enumerate(s['title'].split()))
    if len(s['pieces']) == 1 and s['kind'] == 'piece':
        s['pieces'][0]['title'] = bare(words(s['pieces'][0]['title']))
    for p in s['pieces']:
        p['title'], p['tempoText'] = words(p['title']), words(p.get('tempoText', ''))
        if p['title'].isdigit():
            p['title'] = ('Movement ' if p['kind'] == 'movement' else 'No. ')+p['title']
        inner = p['sections']
        if inner and all(q['kind'] == 'variation' for q in inner):
            # The heads are in order on the page, so a number that breaks the order was misread.
            count = 0
            for q in inner:
                if q['title'].startswith('Variation'):
                    count += 1
                    q['title'] = f'Variation {count}'
        else:
            for n, q in enumerate(inner):
                q['title'] = words(q['title'])
                if q['title'].lower() in ('tempo', 'tempo primo', 'a tempo'):
                    q['title'] = 'Tempo I'
                if q['title'].startswith('Section '):
                    q['title'] = 'Opening' if n == 0 else f'Section {n+1}'
                q['title'] = q['title'][:1].upper()+q['title'][1:]
    return data


def write_map(data, path):
    """The same facts for the player, one line each. See ScoreMap.h."""
    s = data['structure']
    one = lambda x: re.sub(r'[\t\r\n]+', ' ', str(x))
    rows = [['pianoviz-map', VERSION, data['release'], data['bars'], s['title'], s['kind']]]
    # Where each system stands, so that a bar can be found on its page and a place on a page can be turned into a bar.
    for n, page in enumerate(data['pages']):
        rows += [['system', bar, n+1, k+1, top, bottom] for k, (bar, top, bottom) in enumerate(page['systems'])]
    systems = len(rows)-1
    for p in s['pieces']:
        rows.append(['piece', p['id'], p['number'], p['kind'], p['bar'], p['end'], p['page'], p['share'], p['lastPage'], p['confidence'], p['tempo'], p['tempoFrom'],
                     *p['meter'], p['fifths'], p['title'], p['tempoText'], ' '.join(p['evidence']), 0])
        rows += [['part', q['kind'], q['bar'], q['end'], q['title']] for q in p['sections']]
        for m in data['words']:
            if m['k'] == 'tempo' and p['bar'] <= m['bar'] < p['end'] and m.get('quarters') is None:
                m['quarters'] = quarters(m, p['meter'])
    for m in data['marks']+data['words']:
        v = m.get('quarters') if m['k'] == 'tempo' else m.get('first', 0) if m['k'] == 'back' else m.get('v', 0)
        rows.append(['m', m['k'], m['bar'], round(m['beat'], 4), m.get('staff', -1), int(bool(m.get('hi', m.get('up', 0)))), round(float(v or 0), 4), m.get('bar2', m['bar']),
                     round(m['span'] if m['k'] == 'grow' else m.get('beat2', m['beat']), 4), m.get('conf', 1)])
    order = sorted(rows[1+systems+len(s['pieces'])+sum(len(p['sections']) for p in s['pieces']):], key=lambda r: (r[2], r[3]))
    head = rows[:len(rows)-len(order)]
    tmp = path.with_suffix('.partial')
    tmp.write_text('\n'.join('\t'.join(one(x) for x in r) for r in head+order)+'\n', 'utf8')
    tmp.replace(path)


def show(data):
    s = data['structure']
    print(f"{data['source']}: {s['title']} ({s['kind']}), {data['bars']} bars, marks {dict(Counter(m['k'] for m in data['marks']))}, words {dict(Counter(m['k'] for m in data['words']))}")
    for p in s['pieces']:
        print(f"  {p['title'][:34]:34} p{p['page']}@{p['share']:.2f}-{p['lastPage']} bars {p['bar']+1}-{p['end']} {p['confidence']:.2f} {p['tempo']:.0f}q {p['tempoFrom']} '{p['tempoText']}' {p['meter']} {p['fifths']:+d}"
              f" [{' '.join(p['evidence'])}] {len(p['sections'])} inner")
    for m in data['unsure']:
        print('  ?', m)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf8', errors='replace')
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    progress = '-progress' in sys.argv
    if '-rewrite' in sys.argv:
        for f in OUT.glob('*.json'):
            d = tidy(json.loads(f.read_text('utf8')))
            f.write_text(json.dumps(d, ensure_ascii=False, separators=(',', ':')), 'utf8')
            write_map(d, f.with_suffix('.map'))
    for a in sys.argv[1:]:
        if a not in ('-progress', '-rewrite'):
            d = make(a)
            if not progress:
                show(d)
