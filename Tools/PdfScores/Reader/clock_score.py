"""Write a clock reading as the page files Vision imports.

  python clock_score.py PDF ...        read the PDF (detections and evidence are cached), then publish
  python clock_score.py -progress PDF  also print "@share|step" lines, as the game reads them
  python clock_score.py PIECE ...      the same for a work whose page images are already cached"""
import hashlib, json, math, re, sys, tempfile, time
import xml.etree.ElementTree as ET
from concurrent.futures import ProcessPoolExecutor, as_completed
from fractions import Fraction
from pathlib import Path
import numpy as np
import clock, clockread, evidence, jumps, words
import marks as signs
from read_score import tag

ROOT = evidence.ROOT
DIV = 10080                                              # 64ths and tuplets of 3, 5, 6, 7, 9 and 10 stay whole
SHEETS = Path('C:/Real/Piano/sheets')
NAMES = {clock.Q*8 >> k: n for k, n in enumerate(('breve', 'whole', 'half', 'quarter', 'eighth', '16th', '32nd', '64th', '128th'))}


def printed(e):
    """Name and dots of an event's written value."""
    v = max(e.values, key=e.values.get)
    for t, name in NAMES.items():
        for dots in range(4):
            if v == 2*t-(t >> dots):
                return name, dots
    return None, 0


def printed_meter(shown, length):
    """Preserve the majority sign even over pickups. Break ties with the decoded duration."""
    return max(dict.fromkeys(shown), key=lambda m: (shown.count(m), abs(4*m[0]/m[1]-length) < 1e-6))


def sign(length, meter):
    if meter and abs(4*meter[0]/meter[1]-length) < 1e-6:
        return meter
    f = Fraction(length).limit_denominator(64)/4
    d = max(4, f.denominator)
    return int(f*d), d


def symbol(page, sy, left, right, meter):
    """C and its cut form stand for figures but take up half the height."""
    name = {(4, 4): 'common', (2, 2): 'cut'}.get(tuple(meter))
    s = sy.staves[0]
    here = [d for d in page.dets if d['cls'] == f'meterSig_{meter[0]}_{meter[1]}' and left <= (d['xyxy'][0]+d['xyxy'][2])/2 < right
            and s.mid()-3*s.space < (d['xyxy'][1]+d['xyxy'][3])/2 < s.mid()+3*s.space]
    best = max(here, key=lambda d: d['conf'], default=None)
    return {'symbol': name} if name and best and best['xyxy'][3]-best['xyxy'][1] < 3*s.space else {}


SIGNS = {-2: 'flat-flat', -1: 'flat', 0: 'natural', 1: 'sharp', 2: 'double-sharp'}
CLEFS = {'G2': ('G', 2, 0), 'F4': ('F', 4, 0), 'C3': ('C', 3, 0), 'C4': ('C', 4, 0), 'C1': ('C', 1, 0), 'F3': ('F', 3, 0)}


def where(above):
    return {'placement': 'above' if above else 'below'}


class Writer:
    """One bar. Every note knows where it starts, the cursor moves there."""
    def __init__(self, m):
        self.m, self.at, self.last = m, 0, None

    def move(self, at):
        if at != self.at:
            tag(tag(self.m, 'forward' if at > self.at else 'backup'), 'duration', abs(at-self.at))
            self.at = at
            self.last = None

    def note(self, at, duration, voice, staff, x, head=None, small=None, chord=False, value=(None, 0), ratio='none', ties=(), stem=0,
             whole=False, signs=None, shown=True):
        """small is the Chord of a grace note. signs are the marks of the whole chord, written on its first note."""
        key = (at, duration, voice, staff)
        chord = chord or head is not None and key == self.last and small is None
        if not chord:
            self.move(at)
        place = {'relative-y': str(10*signs.place)} if head is None and signs is not None and signs.place is not None and not whole else {}
        n = tag(self.m, 'note', **({'default-x': str(round(x, 2))} if shown else {'print-object': 'no'}), **place)
        if small is not None:
            tag(n, 'grace', **({'slash': 'yes'} if small.slash else {}))
        if chord:
            tag(n, 'chord')
        if head is None:
            tag(n, 'rest', **({'measure': 'yes'} if whole else {}))
        else:
            p = tag(n, 'pitch')
            tag(p, 'step', 'CDEFGAB'[head.step % 7])
            if head.alter:
                tag(p, 'alter', head.alter)
            tag(p, 'octave', head.step//7+head.shift)
        if small is None:
            tag(n, 'duration', duration)
        for t in ties:
            tag(n, 'tie', type=t)
        tag(n, 'voice', voice)
        name, dots = value
        if name and not whole:
            tag(n, 'type', name)
            for _ in range(dots):
                tag(n, 'dot')
        if head is not None and getattr(head, 'printed', None) in SIGNS:
            tag(n, 'accidental', SIGNS[head.printed])
        if ratio != 'none' and small is None:
            actual, normal = ratio.replace(':', '/').split('/')
            r = tag(n, 'time-modification')
            tag(r, 'actual-notes', actual)
            tag(r, 'normal-notes', normal)
        if stem and head is not None:
            tag(n, 'stem', 'up' if stem > 0 else 'down')
        tag(n, 'staff', staff+1)
        if signs is not None:
            for k, word in enumerate(signs.beams, 1):
                tag(n, 'beam', word, number=str(k))
        self.notations(n, ties, signs)
        self.last = None if small is not None or head is None else key
        self.at = at if small is not None else at+duration

    def notations(self, n, ties, c):
        if not ties and c is None:
            return
        box = ET.Element('notations')
        for t in ties:
            tag(box, 'tied', type=t)
        if c is not None:
            for number, kind, above in sorted(c.slurs, key=lambda s: s[1] == 'start'):
                tag(box, 'slur', number=str(number), type=kind, **where(above))
            for kind, bracket in c.tuplet:
                tag(box, 'tuplet', type=kind, **({'bracket': 'yes' if bracket else 'no'} if kind == 'start' else {}))
            if c.strokes or c.ornaments:
                o = tag(box, 'ornaments')
                if c.strokes:
                    tag(o, 'tremolo', c.strokes, type=c.shaken or 'single')
                for name, more, above in c.ornaments:
                    tag(o, name, **where(above), **more)
            if c.artic:
                o = tag(box, 'articulations')
                for name, above in c.artic.items():
                    tag(o, name, **where(above))
            if c.fermata:
                tag(box, 'fermata', type='upright' if c.fermata > 0 else 'inverted')
            if c.arpeggio is not None:
                tag(box, 'arpeggiate', number=str(c.arpeggio % 16+1))
        if len(box):
            n.append(box)

    def direction(self, at, staff, kind, value, above, height, number=1):
        self.move(at)
        d = tag(self.m, 'direction', **where(above))
        t = tag(d, 'direction-type')
        more = {'default-y': str(round(10*height, 1))}
        if kind == 'dynamics':
            known = {'pppp', 'ppp', 'pp', 'p', 'mp', 'mf', 'f', 'ff', 'fff', 'ffff', 'fp', 'fz', 'sf', 'sfp', 'sfz', 'rf', 'rfz', 'sfpp', 'sffz', 'pf', 'sfzp'}
            o = tag(t, 'dynamics', **more)
            tag(o, value) if value in known else tag(o, 'other-dynamics', value)
        elif kind == 'wedge':
            tag(t, 'wedge', type=value, number=str(number), **more)
        elif kind == 'pedal':
            tag(t, 'pedal', type=value, line='no', sign='yes', **more)
        elif kind == 'words':
            text, slant, heavy, size, shift = value          # five points to a staff space, as on a common score
            tag(t, 'words', text, **more, **{'relative-x': str(round(10*shift, 1)), 'font-style': 'italic' if slant else 'normal',
                                             'font-weight': 'bold' if heavy else 'normal', 'font-size': str(round(5*size, 1))})
        elif kind == 'octave-shift':
            tag(t, 'octave-shift', type=value, number=str(number), size='8')
        elif kind == 'fermata':
            tag(t, 'symbol', 'fermataAbove' if above else 'fermataBelow', **more)
        elif kind == 'segno':
            tag(t, kind, **more)
        elif kind == 'way':
            text, slant, heavy, size, shift, _, _ = value
            tag(t, 'words', text, **more, **{'relative-x': str(round(10*shift, 1)), 'font-style': 'italic' if slant else 'normal',
                                             'font-weight': 'bold' if heavy else 'normal', 'font-size': str(round(5*size, 1))})
        tag(d, 'staff', staff+1)
        if kind == 'segno' and value == 'begin':
            tag(d, 'sound', segno='segno')

    def clef(self, at, staff, name):
        self.move(at)
        sign, line, octave = CLEFS.get(name, ('G' if name[0] == 'G' else 'F', 2 if name[0] == 'G' else 4, 0))
        a = self.m.findall('attributes')[-1] if at == 0 and len(self.m) and self.m[-1].tag == 'attributes' else tag(self.m, 'attributes')
        c = tag(a, 'clef', number=str(staff+1))
        tag(c, 'sign', sign)
        tag(c, 'line', line)
        if octave:
            tag(c, 'clef-octave-change', octave)


def joins(info, L):
    """{head: ties} and {head: (start, end)} for notes whose written end had to give way to the tie."""
    marks, ends = {}, {}
    start = np.cumsum([0]+list(L))
    for a, z, _ in info['ties']:
        if a.event.shake or z.event.shake:
            continue
        stop = z.at if z.bar == a.bar else start[a.bar+1] if abs(z.at-start[a.bar+1]) < 1e-6 and z.bar == a.bar+1 else None
        if stop is None or stop <= a.at:
            continue
        ends[id(a.head)] = stop-start[a.bar]
        marks.setdefault(id(a.head), set()).add('start')
        marks.setdefault(id(z.head), set()).add('stop')
    return marks, ends


def tremolos(events):
    """Preserve the distinction between written positions and expanded strokes for review."""
    pairs = sorted((e for e in events if e.shake), key=lambda e: (e.staff, e.x))
    for a, b in zip(pairs, pairs[1:]):
        if a.shake[0] == 0 and b.shake[0] == 1 and b.on > a.on:
            yield a, b, clock.shaken(a, b)


def shorthand(events):
    return [dict(staff=a.staff+1, strokes=len(strokes), unit=2**(2+min(5, a.shake[1])),
                 printed=[dict(on=e.on/clock.Q, duration=e.duration/clock.Q,
                               pitches=[h.midi for h in e.heads]) for e in (a, b)])
            for a, b, strokes in tremolos(events)]


def written(e):
    """What the page shows for an event. Either chord of a tremolo is printed with the length of both."""
    if not e.shake:
        return printed(e)
    name, dots = printed(e)
    names = list(NAMES.values())
    return (names[max(0, names.index(name)-1)] if name else None), dots


def value_of(c):
    """The printed note value of a marks.Chord."""
    return c.heads[0].kind if c.small else written(c.event)[0]


def bar(m, chords, length, marks, ends, B):
    """Chords, signs and changes of clef in the order they are read."""
    unit = clock.Q//DIV
    full = round(length*DIV)
    w = Writer(m)
    paired = {}
    for a, b, _ in tremolos([c.event for c in chords if c.event]):
        paired[id(a)] = 'start'
        paired[id(b)] = 'stop'
    entries = []
    for at, staff, name in B.clefs:
        entries.append((min(full, round(at/unit)), -2, 0, staff, lambda at, staff=staff, name=name: w.clef(at, staff, name)))
    for k, (at, staff, kind, value, above, height, *number) in enumerate(B.directions):
        first = kind == 'octave-shift' and value == 'stop' or kind == 'wedge' and value == 'stop' or kind == 'pedal' and value == 'stop'
        entries.append((min(full, round(at/unit)), -1.5 if first else -1, 0, k, lambda at, q=(staff, kind, value, above, height, *number): w.direction(at, *q)))
    for c in chords:
        if c.small:
            at = min(full, round(c.on/unit))
            voice = 8*c.staff+((c.main.event.voice+1) if c.main else 1)
            def small(at, c=c, voice=voice):
                for k, h in enumerate(c.heads):
                    w.note(at, 0, voice, h.staff, c.x, h, c, k > 0, (h.kind, 0), stem=c.way, signs=None if k else c)
            entries.append((at, 0, voice, c.x, small))
            continue
        e = c.event
        at = min(full-1, round(e.on/unit))
        stop = min(full, max(at+1, round((e.on+e.duration)/unit)))
        voice = 8*e.staff+e.voice+1
        if e.shake:
            c.shaken = paired.get(id(e), '')
            c.strokes = min(5, e.shake[1]) if c.shaken else 0
        else:
            c.shaken = ''
        def full_size(at, c=c, e=e, stop=stop, voice=voice):
            rows = []
            for h in e.heads or [None]:
                if h is not None and not 0 <= h.midi <= 127:
                    continue
                until = stop if h is None else max(at+1, min(full, round(ends.get(id(h), stop/DIV)*DIV)))
                rows.append((h, until-at))
            rows.sort(key=lambda r: (-r[1], r[0].midi if r[0] else 0))
            for k, (h, d) in enumerate(rows):
                w.note(at, d, voice, e.staff, e.x, h, value=written(e), ratio='2/1' if c.shaken else e.ratio,
                       ties=sorted(marks.get(id(h), ()), reverse=True), stem=e.stem, whole=h is None and e.whole and d == full,
                       signs=None if k else c)
        entries.append((at, 1, voice, c.x, full_size))
    for staff in sorted(B.blank):                            # the page leaves the staff empty, so no rest is set there either
        entries.append((0, 1, 8*staff+1, 0, lambda at, staff=staff: w.note(at, full, 8*staff+1, staff, 0, whole=True, shown=False)))
    for at, _, _, _, write in sorted(entries, key=lambda r: r[:4]):
        write(at)
    if w.at < full:
        tag(tag(m, 'forward'), 'duration', full-w.at)
    elif w.at > full:
        tag(tag(m, 'backup'), 'duration', w.at-full)


def edge(m, side, B, below):
    """Bar line on one side of a bar, if it says anything. below is the bar to the left."""
    left = side == 'left'
    words = [(n, k) for n, k in B.ending if (k == 'start') == left]
    repeat = B.repeat_start if left else B.repeat_end
    style = 'heavy-light' if left and repeat else 'light-heavy' if repeat else '' if left else B.style
    if not words and not repeat and not style:
        return
    b = tag(m, 'barline', location=side)
    if style:
        tag(b, 'bar-style', style)
    for numbers, kind in words:
        tag(b, 'ending', number=','.join(map(str, numbers)), type=kind)
    if repeat:
        tag(b, 'repeat', direction='forward' if left else 'backward')


def numbered(P):
    """Slurs and hairpins that overlap get different numbers, from 1. Bars tell what overlaps."""
    spans = {}
    for p in P:
        for i, L in p.chords.items():
            for c in L:
                for k, kind, _ in c.slurs:
                    spans.setdefault(k, [c.bar, c.bar])[kind == 'stop'] = c.bar
    busy, name = {}, {}
    for k, (a, z) in sorted(spans.items(), key=lambda s: (s[1][0], s[1][1])):
        a, z = min(a, z), max(a, z)
        number = next((q for q in range(1, 17) if busy.get(q, -1) < a), 16)
        busy[number], name[k] = z, number
    for p in P:
        for L in p.chords.values():
            for c in L:
                c.slurs = [(name[k], kind, above) for k, kind, above in c.slurs]


def silences(page, system, j, events, length):
    """Rests the clock had no need of: the detector saw one where a staff is silent between two chords or at an edge of the
    bar, and its printed length fills that silence. The notes stay as they are."""
    left, right = system.bars[j:j+2]
    full, out = round(length*clock.Q), []
    played = [e for e in events if not e.skipped]
    for k, staff in enumerate(system.staves):
        own = sorted((e for e in played if e.staff == k), key=lambda e: e.on)
        if not any(e.heads for e in own):
            continue
        sp, at = staff.space, 0
        for e in own+[None]:
            until = e.on if e else full
            if until-at >= clock.Q//16:
                before = max((o for o in own if o.on < at), key=lambda o: o.x, default=None)
                a, b = before.x if before else left, e.x if e else right
                found = []
                for d in page.dets:
                    x, y = (d['xyxy'][0]+d['xyxy'][2])/2, (d['xyxy'][1]+d['xyxy'][3])/2
                    if (d['cls'].startswith('rest_') and d['conf'] > .1 and a+.3*sp < x < b-.3*sp and abs(y-staff.y(x, 0)) < 5*sp and
                            not any(o.rest_box and abs(o.x-x) < .7*sp for o in played)):
                        found.append((d['conf'], x, d['xyxy'], clock.VALUE.get(d['cls'][5:], 0)))
                conf, x, box, value = max(found, key=lambda f: f[0], default=(0, 0, (), 0))
                # Rests side by side are more than one, and none of them fills the silence.
                if value and any(2*value-(value >> n) == until-at for n in range(2)) and all(abs(f[1]-x) < .7*sp for f in found):
                    beside = before or e
                    out.append(clock.Event(x, k, [], {until-at: 1.}, {'none': 1.}, on=at, duration=until-at, voice=beside.voice, conf=min(.999, conf), rest_box=tuple(box)))
            if e:
                at = max(at, e.on+e.duration)
    return out


def free_tempo_marks(B):
    """Retain explicit direction provenance, not an invented performance tempo."""
    return [dict(text=value[0], beat=float(at), staff=staff+1, source='printed words',
                 timing='not specified; no BPM substitution')
            for at, staff, kind, value, *_ in B.directions
            if kind == 'words' and re.fullmatch(r'\s*(?:cadenza|ad\s+lib(?:itum)?)\.?\s*', value[0], re.I)]


def document(L, info, out, pngs=None, looks=None):
    """One file per page, a list of how sure the reader was of every bar, and what kind of page each one is."""
    out.mkdir(parents=True, exist_ok=True)
    marks, ends = joins(info, L)
    where = [(page, sy, j) for page in info['pages'] for sy in page.systems for j in range(len(sy.bars)-1)]
    info = dict(info, events=[[*ev, *silences(*at, ev, l)] for at, ev, l in zip(where, info['events'], L)])
    lines = words.recognize(pngs, info['pages'], lambda p: clockread.WORDS/clockread.cached(p).relative_to(clockread.CACHE).with_suffix('.json'), signs.ink_of) if pngs else None
    short = jumps.recognize(pngs, info['pages'], lambda p: clockread.ENDS/clockread.cached(p).relative_to(clockread.CACHE).with_suffix('.json'), signs.ink_of) if pngs else None
    P = signs.collect(info, L, value_of, pngs, lines=lines, looks=looks, short=short)
    numbered(P)
    n, meter = 0, None
    sure, kinds = [], []
    before = None
    for number, (page, drawn) in enumerate(zip(info['pages'], P), 1):
        root = ET.Element('score-partwise', version='4.0')
        area = tag(tag(root, 'defaults'), 'page-layout')
        tag(area, 'page-height', page.height)
        tag(area, 'page-width', page.width)
        tag(tag(tag(root, 'part-list'), 'score-part', id='P1'), 'part-name', 'Piano')
        part = tag(root, 'part', id='P1')
        bottom = 0
        start = n
        ways = {}                                        # of the bar at whose end they stand, wherever their letters begin
        for B in drawn.bars.values():
            for d in B.directions:
                if d[2] == 'way':
                    ways.setdefault(d[3][6], set()).add(d[3][5])
        for i, sy in enumerate(page.systems):
            sp = sy.staves[0].space
            by = {}
            for c in drawn.chords[i]:
                by.setdefault(c.bar, []).append(c)
            for j, (left, right) in enumerate(zip(sy.bars, sy.bars[1:])):
                shown = [(a, b) for x, a, b, _ in page.meters.get(i, []) if left-sp <= x < right-sp]
                if shown:
                    meter = printed_meter(shown, L[n])
                B = drawn.bars[n]
                m = tag(part, 'measure', number=str(n+1), width=str(round(10*B.width, 1)))
                if j == 0:
                    pr = tag(m, 'print', **{'new-system': 'yes'})
                    top = sy.staves[0].mid()-2*sp
                    tag(tag(pr, 'system-layout'), 'system-distance' if i else 'top-system-distance', round(top-bottom))
                    bottom = sy.staves[-1].mid()+2*sp
                    if len(sy.staves) > 1:
                        tag(tag(pr, 'staff-layout', number='2'), 'staff-distance', round(bottom-top-40*len(sy.staves)))
                edge(m, 'left', B, before)
                a = tag(m, 'attributes')
                tag(a, 'divisions', DIV)
                tag(tag(a, 'key'), 'fifths', [v for x, v in page.keys[i] if x < right][-1])
                # A printed sign is written as it stands, even over a pickup. The notes decide how long a bar is.
                t = tag(a, 'time', **(symbol(page, sy, left-sp, right-sp, meter) if shown else {'print-object': 'no'}))
                beats, unit = meter if shown else sign(L[n], meter)
                tag(t, 'beats', beats)
                tag(t, 'beat-type', unit)
                tag(a, 'staves', len(sy.staves))
                bar(m, by.get(n, []), L[n], marks, ends, B)
                for way in sorted(ways.get(n, ())):
                    tag(m, 'sound', **{way: 'segno' if way == 'dalsegno' else 'yes'})
                edge(m, 'right', B, before)
                before = B
                sure.append(dict(bar=n+1, page=number, system=i+1, length=L[n], events=len(info['events'][n]), cost=round(float(info['cost'][n]), 2),
                                 box=[round(left), round(sy.staves[0].mid()-5*sp), round(right), round(sy.staves[-1].mid()+5*sp)]))
                if n in info.get('edits', {}):
                    sure[-1]['edits'] = info['edits'][n]
                if n in info.get('habits', {}):
                    sure[-1]['habit'] = info['habits'][n]     # theory_repair.py: read again after the piece's own habits
                free = free_tempo_marks(B)
                if free:
                    sure[-1]['free_tempo'] = free
                pairs = shorthand(info['events'][n])
                if pairs:
                    sure[-1]['tremolos'] = pairs
                n += 1
        kinds.append(dict(page=number, kind=kind_of(page, n-start), systems=len(page.systems), bars=n-start))
        ET.indent(root)
        ET.ElementTree(root).write(out/f'{number:03}.musicxml', encoding='utf-8', xml_declaration=True)
    (out/'bars.json').write_text(json.dumps(sure))
    (out/'pages.json').write_text(json.dumps(kinds))
    return n


def kind_of(page, bars):
    """'music', 'other' for a cover or a page of text, or 'failed' where symbols were seen but no bars came out of them."""
    if bars and any(not h.grace for h in page.heads):
        return 'music'
    seen = sum(d['conf'] > .5 for d in page.dets if d['cls'].startswith(('note_', 'clef_', 'measure', 'barLine', 'rest_', 'beam')))
    return 'failed' if seen > 3 or bars else 'other'


STEPS = ('Drawing the pages', 'Finding the symbols', 'Measuring staves and notes', 'Working out the rhythm', 'Writing the score')
ENDS = (0, .04, .45, .75, .94, .97)                      # where each step begins and ends in the whole
progress = False


def tell(step, share, count=''):
    if progress:
        print(f'@{ENDS[step]+(ENDS[step+1]-ENDS[step])*share:.3f}|Step {step+1} of {len(STEPS)}: {STEPS[step]}{count}', flush=True)


def paged(step, n, total, part=0.):
    tell(step, (n+part)/total, f' (page {min(n+1, total)} of {total})')


def render(pdf):
    """Page images of a PDF at the size the evidence was made for."""
    import pdfpages
    digest = hashlib.md5(pdf.read_bytes()).hexdigest()
    folder = ROOT/'Saved/Omr/clock/pdf'/digest
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    with pdfpages.Pages(pdf) as doc:
        for i in range(1, len(doc)+1):
            f = folder/f'{i:03}.png'
            paged(0, i-1, len(doc))
            if not f.exists():
                pdfpages.keep(f, doc.grey(i-1))
            out.append(f)
    return out


def collect(pngs):
    """Detections and symbol evidence for pages that have none yet."""
    import pdfpages
    todo = [p for p in pngs if not clockread.cached(p).exists()]
    if todo:
        tell(1, 0)
        engine = evidence.Engine()
        for i, p in enumerate(todo):
            paged(1, i, len(todo))
            engine.tell = lambda part: paged(1, i, len(todo), part)
            evidence.save(clockread.cached(p), engine.page(pdfpages.picture(p), None))


def measure(pngs):
    """Staves, heads and stems for pages that have none yet, several at a time."""
    todo = [p for p in pngs if not (clockread.GEOMETRY/clockread.cached(p).relative_to(clockread.CACHE)).exists()]
    if not todo:
        return
    tell(2, 0)
    with ProcessPoolExecutor(min(len(todo), 8)) as pool:
        for n, job in enumerate(as_completed([pool.submit(measured, p) for p in todo]), 1):
            job.result()
            paged(2, n, len(todo))


def looked(pngs, pages):
    """The drawn shapes of every page, several pages at a time."""
    if len(pngs) < 5:
        return None
    with ProcessPoolExecutor(min(len(pngs), 8)) as pool:
        return list(pool.map(signs.look, pngs, pages))


def measured(png):
    clockread.page_of(png, clockread.cached(png))


def publish_pages(out, L, info, release, pngs=None, looks=None):
    """Build all pages before retiring an older reading. Keep it available for comparison."""
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        ready = Path(temp)/'score'
        n = document(L, info, ready, pngs, looks) if looks else document(L, info, ready, pngs)
        (ready/'release.txt').write_text(release, encoding='ascii')
        (ready/'count.txt').write_text(str(len(info['pages'])))
        previous = None
        if out.exists():
            archive = ROOT/'Saved/Omr/clock/previous-readings'
            archive.mkdir(parents=True, exist_ok=True)
            previous = archive/f'{out.name}-{time.time_ns()}'
            out.rename(previous)
        try:
            ready.rename(out)
        except OSError:
            if previous and not out.exists():
                previous.rename(out)
            raise
    return n


def reset_preparation(out, digest):
    """Retire only the active, content-addressed intermediate caches for a UI reset.

    A pending marker persists until each stage has been moved. A second marker
    then allows an interrupted fresh read to resume. Both are removed from the
    active result when publish_pages successfully replaces the old directory.
    Nothing is deleted: keep the old stage data and output for inspection.
    """
    if len(digest) != 32 or any(c not in '0123456789abcdef' for c in digest):
        raise ValueError('Invalid Clock cache identity')
    saved = ROOT/'Saved'
    expected = saved/'PdfScores'/(digest+'_clock')
    if out != expected:
        raise ValueError('Unexpected Clock reading directory')
    pending = out/'reset-requested.txt'
    if not pending.exists() and not pending.is_symlink():
        return

    def checked(path):
        # Never move data through a symlink/junction to another location.
        # ROOT itself may be selected by the player; all descendants must resolve
        # to their exact expected location under that Saved directory.
        relative = path.relative_to(saved)
        if path.resolve() != saved.resolve()/relative:
            raise ValueError('Clock cache path points outside its expected directory')
        return path

    in_progress = checked(out/'reset-in-progress.txt')
    checked(pending)
    checked(out)
    clock_folder = saved/'Omr/clock'
    stages = ['pdf', clockread.CACHE.name, clockread.GEOMETRY.name, clockread.WORDS.name, clockread.ENDS.name]
    found = []
    for stage in dict.fromkeys(stages):
        path = checked(clock_folder/stage/digest)
        if path.exists():
            if not path.is_dir():
                raise ValueError('Unexpected file in Clock cache')
            found.append((stage, path))

    if found:
        archive = checked(clock_folder/'previous-readings'/f'{digest}_clock-reset-{time.time_ns()}')
        archive.mkdir(parents=True)
        for stage, source in found:
            source.rename(archive/stage)

    # Failed moves leave the original invalidation marker so the next attempt
    # also retires any remaining old cache. Already moved directories stay safe.
    pending.replace(in_progress)


def publish(what):
    t = time.monotonic()
    release = Path(__file__).with_name('clock-release.txt').read_text(encoding='ascii').strip()
    if not release:
        raise ValueError('Missing Clock release name')
    pdf = Path(what) if what.lower().endswith('.pdf') else SHEETS/(what+'.pdf')
    digest = hashlib.md5(pdf.read_bytes()).hexdigest()
    out = ROOT/'Saved/PdfScores'/(digest+'_clock')
    # An explicit reset also takes precedence over the developer's named-piece
    # shortcuts: read the real PDF, not a separate precomputed benchmark cache.
    reset = any((out/name).exists() for name in ('reset-requested.txt', 'reset-in-progress.txt'))
    if reset:
        reset_preparation(out, digest)
    pngs = render(pdf) if what.lower().endswith('.pdf') or reset else clockread.sources(what)
    collect(pngs)
    measure(pngs)
    tell(3, 0)
    _, L, info = clockread.read(pngs, tell=lambda share: tell(3, share))
    tell(4, 0)
    if hashlib.md5(pdf.read_bytes()).hexdigest() != digest:
        raise ValueError('PDF changed during reading; reopen it')
    if len(info['pages']) != len(pngs) or not pngs:
        raise ValueError('Incomplete Clock reading')
    n = publish_pages(out, L, info, release, pngs, looked(pngs, info['pages']))
    print(pdf.name, len(pngs), 'pages', n, 'bars', round(time.monotonic()-t, 1), 's', out.name, flush=True)
    return out


if __name__ == '__main__':
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    progress = '-progress' in sys.argv
    for name in sys.argv[1:]:
        if name != '-progress':
            publish(name)
