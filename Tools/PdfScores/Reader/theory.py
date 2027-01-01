"""What a piece means musically: keys, chords, Roman numerals, non-chord tones, cadences, figuration, tuplets and hemiolas.

The same analysis serves two readers. A player sees it under the sheet music (the game has its own port in
Source/Vision/Notation/Harmony.cpp, checked against this file by test_theory.py). The PDF reader uses its
structural half as a prior: a variation written in continuous triplets is triplets in every bar, and a right hand
that plays one line does not suddenly play two notes at once (theory_repair.py).

Plain Python and numpy. Times are in quarter notes from the start of the piece. Nothing here reads a piece name,
a reference or a bar number: every conclusion comes from the notes, the bar lines and the signatures.
See THEORY.md for the design and MusicTheoryPrompt.md for the brief.
"""
import bisect, math
from collections import Counter, defaultdict
from dataclasses import dataclass, field
import numpy as np

GRID = 48                                     # positions per quarter when onsets are compared
EPS = 1e-6
NAMES = ['C', 'C#', 'D', 'Eb', 'E', 'F', 'F#', 'G', 'Ab', 'A', 'Bb', 'B']
FLAT_NAMES = ['C', 'Db', 'D', 'Eb', 'E', 'F', 'Gb', 'G', 'Ab', 'A', 'Bb', 'B']


@dataclass(eq=False)
class Tone:
    on: float                                 # quarters from the start of the piece
    dur: float
    pitch: int
    staff: int = 0                            # 0 upper, 1 lower
    bar: int = -1
    conf: float = 1.                          # how sure the reader is of this head, 1 for a file
    ref: object = None                        # whatever the caller wants back (a head, an event)

    @property
    def end(self):
        return self.on + self.dur


@dataclass
class Measure:
    start: float
    length: float
    fifths: int = 0                           # key signature in force
    meter: tuple = None                       # (numerator, denominator) in force, None when nothing was printed
    line: str = 'plain'                       # at its right edge: plain, double, end, repeat
    ending_stop: bool = False


# ---------------------------------------------------------------------------------------------------------- keys

# Krumhansl and Kessler (1982), tonic first.
MAJOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MINOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
SCALE = {'major': (0, 2, 4, 5, 7, 9, 11), 'minor': (0, 2, 3, 5, 7, 8, 10, 11)}   # minor with both sevenths
KEYS = [(t, 'major') for t in range(12)] + [(t, 'minor') for t in range(12)]


def key_name(key):
    t, mode = key
    names = FLAT_NAMES if (mode == 'major' and t in (1, 3, 5, 6, 8, 10)) or (mode == 'minor' and t in (0, 2, 5, 7, 10, 3)) else NAMES
    n = names[t]
    return n if mode == 'major' else n.lower()


def signature_keys(fifths):
    """The major and minor key a signature names."""
    t = (7*fifths) % 12
    return (t, 'major'), ((t+9) % 12, 'minor')


def related(a, b):
    """Keys a classical piece moves between easily: dominant, subdominant, relative, parallel."""
    if a == b:
        return 0
    (ta, ma), (tb, mb) = a, b
    d = (tb-ta) % 12
    if ma == mb and d in (5, 7):
        return 1
    if ma != mb and ((ma == 'major' and d == 9) or (ma == 'minor' and d == 3) or d == 0):
        return 1
    return 2


def profile(weights):
    v = np.asarray(weights, float)
    if v.sum() <= EPS:
        return None
    out = []
    for t, mode in KEYS:
        p = np.roll(MAJOR if mode == 'major' else MINOR, t)
        out.append(np.corrcoef(v, p)[0, 1] if v.std() > EPS else 0.)
    return np.array(out)


STAY, NEAR, FAR, SIGNED = 0., 2.5, 5., .35


def keys(tones, measures):
    """Local key of every bar: a hidden Markov path over the 24 keys. Bars vote with their own notes and half of
    their neighbours', the signature leans towards its two keys, and moving away costs more than staying."""
    n = len(measures)
    if not n:
        return []
    pcs = np.zeros((n, 12))
    for t in tones:
        if 0 <= t.bar < n:
            pcs[t.bar, t.pitch % 12] += t.dur*(1.5 if t.staff == 1 else 1.)
    fit = np.zeros((n, len(KEYS)))
    for i in range(n):
        w = pcs[i] + .5*(pcs[i-1] if i and measures[i-1].fifths == measures[i].fifths else 0) + .5*(pcs[i+1] if i+1 < n and measures[i+1].fifths == measures[i].fifths else 0)
        c = profile(w)
        fit[i] = 0 if c is None else -4*c
        signed = signature_keys(measures[i].fifths)
        fit[i] += [0 if k in signed else SIGNED for k in KEYS]
    move = np.array([[(STAY, NEAR, FAR)[related(a, b)] for b in KEYS] for a in KEYS])
    score = fit[0].copy()
    back = []
    for i in range(1, n):
        total = score[:, None] + move
        take = total.argmin(0)
        score = total[take, np.arange(len(KEYS))] + fit[i]
        back.append(take)
    k = int(score.argmin())
    path = [k]
    for take in reversed(back):
        k = int(take[k])
        path.append(k)
    return [KEYS[k] for k in path[::-1]]


# -------------------------------------------------------------------------------------------------------- chords

# Intervals above the root. Required tones must sound; the fifth may be left out.
QUALITY = {
    'maj': ((0, 4, 7), (0, 4)), 'min': ((0, 3, 7), (0, 3)), 'dim': ((0, 3, 6), (0, 3, 6)), 'aug': ((0, 4, 8), (0, 4, 8)),
    'dom7': ((0, 4, 7, 10), (0, 4, 10)), 'maj7': ((0, 4, 7, 11), (0, 4, 11)), 'min7': ((0, 3, 7, 10), (0, 3, 10)),
    'hdim7': ((0, 3, 6, 10), (0, 3, 6, 10)), 'dim7': ((0, 3, 6, 9), (0, 3, 6, 9)), 'sus4': ((0, 5, 7), (0, 5, 7)),
}
SEVENTHS = {'dom7', 'maj7', 'min7', 'hdim7', 'dim7'}
SYMBOL = dict(maj='', min='m', dim='dim', aug='+', dom7='7', maj7='maj7', min7='m7', hdim7='m7b5', dim7='dim7', sus4='sus4')
EXTENSION = {1: 'b9', 2: '9', 3: '#9', 5: '11', 6: '#11', 8: 'b13', 9: '13'}


@dataclass
class Chord:
    start: float
    end: float
    bar: int
    root: int = -1                            # pitch class, -1 for silence
    quality: str = ''
    bass: int = -1                            # pitch class of the lowest note
    inversion: int = 0
    extensions: tuple = ()                    # '9', 'b13' ...
    key: tuple = (0, 'major')
    roman: str = ''                           # 'V', 'vii°', 'V/V', 'It+6', 'N'
    figure: str = ''                          # '', '6', '64', '7', '65', '43', '42'
    function: str = ''                        # tonic, predominant, dominant, secondary, chromatic
    cadence: str = ''                         # PAC, IAC, HC, DC, PC at the chord that ends a phrase
    tags: tuple = ()                          # cadential64, borrowed, neapolitan, augmented sixth
    fit: float = 0.
    fifth: bool = True                        # the fifth above the root sounds
    sure: float = 0.                          # how well the notes say this chord and no other
    tension: float = 0.                       # 0 at rest on the tonic, 1 where it most wants to go on

    @property
    def symbol(self):
        """Chord symbol as on a lead sheet: G7/B, Dm, F#dim7."""
        if self.root < 0:
            return ''
        s = NAMES[self.root] + SYMBOL.get(self.quality, '')
        if self.extensions:
            s += '(' + ','.join(self.extensions) + ')'
        return s + ('/' + NAMES[self.bass] if self.bass >= 0 and self.bass != self.root else '')

    @property
    def numeral(self):
        """Roman numeral with its inversion figures, as a theory class writes it: V65/V, I64, vii°7."""
        if not self.roman:
            return ''
        main, _, target = self.roman.partition('/')
        return main + self.figure + ('/' + target if target else '')


def beat_of(m):
    """The counted beat of a bar, in quarters: a dotted quarter in 6/8, 9/8 and 12/8."""
    if m.meter:
        a, b = m.meter
        if b == 8 and a % 3 == 0 and a > 3:
            return 1.5
        return 4/b
    return 1. if abs(m.length-round(m.length)) < EPS else .5


def salience(tones, a, b):
    """Weight of each pitch class in [a, b), the pitch classes that start there, and the bass."""
    w = np.zeros(12)
    lowest, low_w = None, 0.
    for t in tones:
        ov = min(t.end, b) - max(t.on, a)
        if ov <= EPS:
            continue
        starts = a-EPS <= t.on < b
        x = ov*(1.25 if starts else 1.)*t.conf
        w[t.pitch % 12] += x
        if ov >= .2*(b-a) or starts:
            if lowest is None or t.pitch < lowest:
                lowest = t.pitch
    return w, (lowest % 12 if lowest is not None else -1)


def diatonic(root, quality, key):
    t, mode = key
    d = (root-t) % 12
    expected = DIATONIC[mode].get(d)
    return expected is not None and quality in expected


DIATONIC = {
    'major': {0: ('maj', 'maj7'), 2: ('min', 'min7'), 4: ('min', 'min7'), 5: ('maj', 'maj7'), 7: ('maj', 'dom7', 'sus4'),
              9: ('min', 'min7'), 11: ('dim', 'hdim7')},
    'minor': {0: ('min', 'min7'), 2: ('dim', 'hdim7'), 3: ('maj', 'maj7', 'aug'), 5: ('min', 'min7'), 7: ('maj', 'dom7', 'sus4'),
              8: ('maj', 'maj7'), 10: ('maj', 'dom7'), 11: ('dim', 'dim7')},
}


def label(w, bass, key, skip=-1):
    """Best (score, root, quality) for a salience vector. Chord tones count for, others against, missing thirds
    and sevenths that are not there make a label impossible, and diatonic chords win ties."""
    W = w.sum()
    if W <= EPS:
        return None
    best = None
    for root in range(12):
        if root == skip:                                                  # to find the next best reading
            continue
        for q, (tones, need) in QUALITY.items():
            pcs = {(root+i) % 12 for i in tones}
            if any(w[(root+i) % 12] < .08*W for i in need if i):          # a third or seventh has to be heard
                continue
            if w[root] < .05*W and q != 'dim7':
                continue
            if q == 'sus4' and bass != root:                             # otherwise a suspension over a plain chord
                continue
            inside = sum(w[p] for p in pcs)
            s = inside - 1.1*(W-inside)
            if q in SEVENTHS:
                s -= .06*W
            if q in ('aug', 'sus4'):
                s -= .12*W
            if bass == root:
                s += .15*W
            elif bass in pcs:
                s += .04*W
            elif bass >= 0:
                s -= .08*W
            if diatonic(root, q, key):
                s += .1*W
            if best is None or s > best[0]:
                best = (s, root, q)
    if best is None and skip < 0:                                        # an open fifth or a single line
        root = bass if bass >= 0 else int(w.argmax())
        t, mode = key
        q = 'min' if (mode == 'minor' and (root-t) % 12 in (0, 5)) or (mode == 'major' and (root-t) % 12 in (2, 4, 9)) else 'maj'
        if mode == 'major' and (root-t) % 12 == 11 or mode == 'minor' and (root-t) % 12 == 2:
            q = 'dim'
        inside = sum(w[(root+i) % 12] for i in QUALITY[q][0])
        best = (inside - 1.1*(W-inside) - .2*W, root, q)
    return best


CHANGE, OFFBEAT, SPAN = .3, .25, 4


def chords(tones, measures, local=None, fine=False):
    """Harmony as a sequence of spans. Each bar is cut at its beats; a dynamic program chooses which consecutive beats
    share one chord, so a broken chord over a whole bar is one chord and a new harmony on every beat is several.
    fine: in compound time a beat may be cut in three, at the usual price of a change, because a cadence often fits into one."""
    local = local or keys(tones, measures)
    by_bar = defaultdict(list)
    for t in tones:
        by_bar[t.bar].append(t)
    out = []
    for i, m in enumerate(measures):
        beat = beat_of(m)
        parts = 3 if fine and abs(beat-1.5) < EPS else 1
        cuts = [m.start+k*beat/parts for k in range(int(math.ceil((m.length-EPS)*parts/beat)))] + [m.start+m.length]
        near = by_bar[i] + [t for t in by_bar[i-1] if t.end > m.start+EPS]
        n = len(cuts)-1
        if n <= 0:
            continue
        best = [0.] + [float('inf')]*n
        back = [None]*(n+1)
        cache = {}
        for j in range(1, n+1):
            for k in range(max(0, j-SPAN*parts), j):
                a, b = cuts[k], cuts[j]
                w, bass = salience(near, a, b)
                lab = label(w, bass, local[i])
                score = lab[0] if lab else 0.
                cost = best[k] - score + CHANGE*beat + (.12*beat if k % parts else OFFBEAT*beat if k//parts % 2 else 0)
                if cost < best[j]:
                    best[j], back[j] = cost, k
                    cache[k, j] = (lab, bass, w)
        spans = []
        j = n
        while j:
            k = back[j]
            spans.append((k, j))
            j = k
        for k, j in reversed(spans):
            lab, bass, w = cache[k, j]
            c = Chord(cuts[k], cuts[j], i, key=local[i])
            if lab:
                c.fit, c.root, c.quality = lab
                c.bass = bass
                c.inversion = inversion(c.root, c.quality, bass)
                c.extensions = extensions(w, c.root, c.quality, near, cuts[k], cuts[j])
                c.fifth = bool(w[(c.root+7) % 12] >= .08*w.sum())
            out.append(c)
    # A short upper neighbour over a dominant bass can spell iii65 on
    # paper. When the dominant bass resolves to tonic, hear the underlying V.
    for a, b in zip(out, out[1:]):
        tonic = a.key[0]
        if (a.key == b.key and a.quality == 'min7' and (a.root-tonic) % 12 == 4
                and a.bass == (tonic+7) % 12 and b.root == b.bass == tonic
                and b.quality == 'maj' and b.bar == a.bar+1):
            w, _ = salience(by_bar[a.bar], a.start, a.end)
            if w[(tonic+2) % 12] > w[a.root] and 0 < w[a.root] < .5*w[a.bass]:
                a.root, a.quality, a.inversion, a.extensions = a.bass, 'maj', 0, ()
                a.fifth = bool(w[(a.root+7) % 12])
    out = merge(out, {b for a, b in sections(measures)})
    for c in out:
        roman(c)
    context(out)
    return out


def inversion(root, quality, bass):
    if bass < 0:
        return 0
    d = (bass-root) % 12
    tones = QUALITY[quality][0]
    return tones.index(d) if d in tones else 0


def extensions(w, root, quality, near, a, b):
    """Pitches above a chord that are held like chord tones, not passing through: ninths, elevenths, thirteenths."""
    W = w.sum()
    chord = {(root+i) % 12 for i in QUALITY[quality][0]}
    out = []
    for d, name in EXTENSION.items():
        p = (root+d) % 12
        if p in chord or w[p] < .22*W:
            continue
        held = [t for t in near if t.pitch % 12 == p and t.on <= a+EPS and t.end >= b-EPS]
        if held:
            out.append(name)
    return tuple(out)


def merge(seq, starts=()):
    """Neighbouring spans with the same chord, also across a bar line, are one chord. A new section starts anew."""
    out = []
    for c in seq:
        if out and c.bar not in starts and out[-1].root == c.root and out[-1].quality == c.quality and out[-1].bass == c.bass and out[-1].key == c.key \
                and abs(out[-1].end-c.start) < EPS:
            out[-1].end = c.end
            continue
        out.append(c)
    return out


ROMAN = ['I', 'bII', 'II', 'bIII', 'III', 'IV', '#IV', 'V', 'bVI', 'VI', 'bVII', 'VII']
ROMAN_MINOR = ['I', 'bII', 'II', 'III', '#III', 'IV', '#IV', 'V', 'VI', '#VI', 'VII', '#VII']
TRIAD_FIG = ['', '6', '64']
SEVENTH_FIG = ['7', '65', '43', '42']


def numeral_of(degree, quality, mode):
    r = (ROMAN if mode == 'major' else ROMAN_MINOR)[degree % 12]
    acc = ''
    while r[0] in 'b#':
        acc += r[0]
        r = r[1:]
    if quality in ('min', 'min7', 'dim', 'hdim7', 'dim7'):
        r = r.lower()
    r += {'dim': '°', 'dim7': '°', 'hdim7': 'ø', 'aug': '+'}.get(quality, '')
    return acc + r


def figure_of(c):
    if c.quality in SEVENTHS:
        return SEVENTH_FIG[min(c.inversion, 3)]
    return TRIAD_FIG[min(c.inversion, 2)]


def roman(c):
    """Numeral in the local key. A chromatic major or dominant chord a fifth above a diatonic degree is its dominant,
    a diminished chord a semitone below is its leading-tone chord."""
    if c.root < 0:
        return
    t, mode = c.key
    d = (c.root-t) % 12
    c.figure = figure_of(c)
    if diatonic(c.root, c.quality, c.key) or (mode == 'minor' and d == 7 and c.quality in ('maj', 'dom7')):
        c.roman = numeral_of(d, 'maj' if c.quality == 'sus4' else c.quality, mode) + ('sus4' if c.quality == 'sus4' else '')
        tonic = (0, 9, 4) if mode == 'major' else (0, 8, 3)
        c.function = 'tonic' if d in tonic else 'dominant' if d in (7, 11) or (mode == 'minor' and d == 10) else 'predominant'
        return
    scale = SCALE[mode]
    # Neapolitan: major chord on the lowered second degree.
    if d == 1 and c.quality == 'maj':
        c.roman, c.function, c.tags = 'N', 'predominant', c.tags + ('neapolitan',)
        c.figure = TRIAD_FIG[min(c.inversion, 2)]
        return
    if c.quality in ('maj', 'dom7'):
        target = (d-7) % 12
        if target in scale and target != 0 and DIATONIC[mode].get(target) and 'dim' not in DIATONIC[mode][target][0]:
            c.roman = 'V/' + numeral_of(target, DIATONIC[mode][target][0], mode)
            c.function = 'secondary'
            return
    if c.quality in ('dim', 'dim7', 'hdim7'):
        target = (d+1) % 12
        if target in scale and target != 0 and DIATONIC[mode].get(target) and 'dim' not in DIATONIC[mode][target][0]:
            base = 'vii' + {'dim': '°', 'dim7': '°', 'hdim7': 'ø'}[c.quality]
            c.roman = base + '/' + numeral_of(target, DIATONIC[mode][target][0], mode)
            c.function = 'secondary'
            if c.quality != 'dim':
                c.figure = figure_of(c)
            return
    # Mixture from the parallel key.
    other = 'minor' if mode == 'major' else 'major'
    if diatonic(c.root, c.quality, (t, other)):
        c.roman = numeral_of(d, c.quality, other if mode == 'major' else mode)
        if mode == 'major' and d in (3, 8, 10):
            c.roman = 'b' + numeral_of(d, c.quality, other).lstrip('b#')
        c.function, c.tags = 'chromatic', c.tags + ('borrowed',)
        return
    c.roman = numeral_of(d, c.quality, mode)
    c.function = 'chromatic'


def augmented_sixth(c, nxt):
    """Italian and German sixths before a dominant or a cadential six-four. By pitch class alone a German sixth is a
    dominant seventh on the lowered sixth degree, and an Italian one the same without its fifth."""
    t, mode = c.key
    if c.root < 0 or not nxt or nxt.root < 0 or c.quality != 'dom7':
        return
    goes = (nxt.root-t) % 12 == 7 or ((nxt.root-t) % 12 == 0 and nxt.inversion == 2)
    b6 = (t+8) % 12
    if goes and c.root == b6 and c.bass == b6:
        c.roman, c.figure = ('Ger+6' if c.fifth else 'It+6'), ''
        c.function, c.tags = 'predominant', c.tags + ('augmented sixth',)


def context(seq):
    """What a chord does next to its neighbours: cadential six-fours and augmented sixths."""
    for a, b in zip(seq, seq[1:]):
        if a.root >= 0 and b.root >= 0:
            t = a.key[0]
            if (a.root-t) % 12 == 0 and a.inversion == 2 and a.quality in ('maj', 'min') and (b.root-t) % 12 == 7:
                a.tags += ('cadential64',)
                a.function = 'dominant'
            augmented_sixth(a, b)


# ------------------------------------------------------------------------------------------------ non-chord tones

def chord_at(seq, time):
    """The chord sounding at a time. seq is in time order; an index is kept on it for long pieces."""
    import bisect
    starts = getattr(chord_at, 'cache', (None, None))
    if starts[0] is not seq or len(starts[1]) != len(seq):
        chord_at.cache = starts = (seq, [c.start for c in seq])
    k = bisect.bisect_right(starts[1], time+EPS)-1
    if 0 <= k < len(seq) and seq[k].start-EPS <= time < seq[k].end-EPS:
        return seq[k]
    return None


def lines(tones):
    """Per staff, the notes in the order they start. A chord counts as several simultaneous notes."""
    by = defaultdict(list)
    for t in tones:
        by[t.staff].append(t)
    return {k: sorted(v, key=lambda t: (t.on, t.pitch)) for k, v in by.items()}


class Line:
    """The notes of one staff grouped by onset, to find a note's melodic neighbours quickly."""
    def __init__(self, seq):
        self.at = defaultdict(list)
        for x in seq:
            self.at[round(x.on*GRID)].append(x)
        self.ons = sorted(self.at)
        self.index = {g: k for k, g in enumerate(self.ons)}

    def around(self, t, skip=()):
        k = self.index[round(t.on*GRID)]
        prev = [x for x in self.at[self.ons[k-1]] if x not in skip] if k else []
        nxt = [x for x in self.at[self.ons[k+1]] if x not in skip] if k+1 < len(self.ons) else []
        return prev, nxt


def melodic(line, t):
    """Previous and next note of the same line: nearest in pitch among the notes that start just before and after."""
    if not isinstance(line, Line):
        line = Line(line)
    prev, nxt = line.around(t)
    p = min(prev, key=lambda x: abs(x.pitch-t.pitch), default=None)
    n = min(nxt, key=lambda x: abs(x.pitch-t.pitch), default=None)
    return p, n


def step(a, b):
    return a is not None and b is not None and 1 <= abs(a-b) <= 2


def nonchord(tones, seq):
    """{id(tone): kind}. Chord tones are 'chord'. The rest are named after how they are approached and left."""
    out = {}
    for staff, seq_t in lines(tones).items():
        line = Line(seq_t)
        for t in seq_t:
            c = chord_at(seq, t.on)
            if c is None or c.root < 0:
                out[id(t)] = 'chord'
                continue
            pcs = {(c.root+i) % 12 for i in QUALITY[c.quality][0]}
            ext = {(c.root+d) % 12 for d, n in EXTENSION.items() if n in c.extensions}
            if t.pitch % 12 in pcs:
                out[id(t)] = 'chord'
                continue
            if t.pitch % 12 in ext:
                out[id(t)] = 'extension'
                continue
            p, n = melodic(line, t)
            pp, np_ = (p.pitch if p else None), (n.pitch if n else None)
            nc = chord_at(seq, n.on) if n else None
            held = p is not None and p.pitch == t.pitch and abs(p.end-t.on) < EPS
            strong = abs((t.on-c.start)) < EPS
            if held and step(t.pitch, np_) and np_ < t.pitch:
                kind = 'suspension'
            elif held and step(t.pitch, np_):
                kind = 'retardation'
            elif step(pp, t.pitch) and step(t.pitch, np_) and (t.pitch-pp)*(np_-t.pitch) > 0:
                kind = 'passing'
            elif step(pp, t.pitch) and np_ == pp:
                kind = 'neighbor'
            elif pp is not None and abs(t.pitch-pp) > 2 and step(t.pitch, np_) and strong:
                kind = 'appoggiatura'
            elif step(pp, t.pitch) and np_ is not None and abs(np_-t.pitch) > 2 and (t.pitch-pp)*(np_-t.pitch) < 0:
                kind = 'escape'
            elif nc is not None and nc is not c and nc.root >= 0 and t.pitch % 12 in {(nc.root+i) % 12 for i in QUALITY[nc.quality][0]} \
                    and np_ == t.pitch:
                kind = 'anticipation'
            elif step(t.pitch, np_) and pp is None:
                kind = 'appoggiatura'
            elif step(pp, t.pitch) or step(t.pitch, np_):
                kind = 'incomplete neighbor'
            else:
                kind = 'unexplained'
            out[id(t)] = kind
    return out


# -------------------------------------------------------------------------------------------------------- phrases

def sections(measures):
    """[(first, last+1)] of bars: a new section after a backward repeat, double or final bar line, and where meter or key changes."""
    out, first = [], 0
    for i, m in enumerate(measures):
        end = m.line in ('double', 'end', 'heavy', 'repeat')
        change = i+1 < len(measures) and ((measures[i+1].meter and m.meter and measures[i+1].meter != m.meter)
                                           or measures[i+1].fifths != m.fifths)
        if end or change or i+1 == len(measures):
            out.append((first, i+1))
            first = i+1
    return out


def phrase_ends(measures, spans):
    """Bars that close a phrase: the last bar of a section, the bar before a repeat, and every fourth bar in a
    section of regular four-bar phrases. A pickup bar is not counted."""
    ends = set()
    for a, b in spans:
        ends.add(b-1)
        first = a+1 if measures[a].meter and measures[a].length < 4*measures[a].meter[0]/measures[a].meter[1]-EPS else a
        for i in range(a, b):
            if measures[i].line == 'repeat':
                ends.add(i)
        if (b-first) % 4 == 0 or (b-first) % 4 == 1 and first != a:
            for i in range(first+3, b, 4):
                ends.add(i)
    return ends


DOM = ('V', 'V7', 'vii°', 'vii°7', 'viiø')


def cadences(seq, measures, spans):
    """Mark the chord where a phrase ends. Perfect: root-position V to I with the tonic on top. Imperfect: V to I
    otherwise. Half: ends on V. Deceptive: V to vi. Plagal: IV to I."""
    ends = phrase_ends(measures, spans)
    tones_top = {}
    for i, c in enumerate(seq):
        if c.bar not in ends or c.root < 0:
            continue
        nxt = seq[i+1] if i+1 < len(seq) else None
        if nxt is not None and nxt.bar == c.bar and nxt.root >= 0:
            continue                                                     # the last chord of the bar closes it
        prev = next((p for p in reversed(seq[:i]) if p.root >= 0 and p.roman != c.roman), None)
        t = c.key[0]
        d = (c.root-t) % 12
        base = lambda ch: ch.roman.split('/')[0] if ch else ''
        if d == 0 and c.quality in ('maj', 'min') and 'cadential64' not in c.tags and prev is not None:
            pd = (prev.root-t) % 12
            if pd in (7, 11) and '/' not in prev.roman:
                c.cadence = 'PAC' if c.inversion == 0 and prev.inversion == 0 and pd == 7 and c.__dict__.get('top', t) == t else 'IAC'
            elif pd == 5:
                c.cadence = 'PC'
        elif d == 7 and '/' not in c.roman and c.quality in ('maj', 'dom7'):
            c.cadence = 'HC'
        elif prev is not None and (prev.root-t) % 12 == 7 and d in (9, 8) and c.quality in ('min', 'maj'):
            c.cadence = 'DC'
    return seq


# ------------------------------------------------------------------------------------ certainty, tension, closes

def clamp01(x):
    return min(1., max(0., float(x)))


def key_certainty(tones, measures, local):
    """Of every bar, how much better its key fits the bars around than any other key does."""
    n = len(measures)
    pcs = np.zeros((n, 12))
    for t in tones:
        if 0 <= t.bar < n:
            pcs[t.bar, t.pitch % 12] += t.dur*(1.5 if t.staff == 1 else 1.)
    out = []
    for i in range(n):
        c = profile(pcs[max(0, i-2):i+3].sum(0))
        if c is None:
            out.append(0.)
            continue
        own = KEYS.index(local[i])
        rival = max(c[k]-(.1 if related(KEYS[k], local[i]) == 1 else 0) for k in range(len(KEYS)) if k != own)      # neighbours share most of their notes
        out.append(clamp01(.75+2*(c[own]-rival))*clamp01((c[own]-.45)/.35))
    return out


def tension(c, home):
    """How much a chord wants to go on, from its place in the key and how far that key is from home."""
    d = (c.root-c.key[0]) % 12
    plain = diatonic(c.root, c.quality, c.key)
    if 'cadential64' in c.tags:
        t = .6
    elif '/' in c.roman:
        t = .7
    elif c.function == 'predominant' and not plain:                      # augmented sixths and the Neapolitan
        t = .7
    elif d == 0:
        t = (0, .15, .35, .35)[c.inversion]
    elif d == 7:
        t = .75 if c.quality == 'dom7' else .62
    elif d == 11:
        t = .75
    elif not plain:
        t = .55
    elif d in (5, 2):
        t = .42
    elif d in (9, 8, 4, 3):
        t = .25
    else:
        t = .4
    return clamp01(t+(.05 if d == 7 and c.inversion else 0)+.04*min(2, len(c.extensions))+.08*related(home, c.key))


def certainty(seq, tones, measures, local, spans):
    by_bar = defaultdict(list)
    for t in tones:
        by_bar[t.bar].append(t)
    home = {}
    for a, b in spans:
        most = max(local[a:b], key=lambda k: (local[a:b].count(k), -local[a:b].index(k)))
        home.update({i: most for i in range(a, b)})
    for c in seq:
        if c.root < 0:
            continue
        near = [t for i in range(c.bar-1, len(measures)) if i <= c.bar or measures[i].start < c.end-EPS for t in by_bar[i]]
        w, bass = salience(near, c.start, c.end)
        W = w.sum()
        if W <= EPS:
            continue
        inside = sum(w[(c.root+i) % 12] for i in QUALITY[c.quality][0])
        own = (inside-1.1*(W-inside))/W+(.1 if diatonic(c.root, c.quality, c.key) else 0)+(.15 if c.bass == c.root else .04)
        other = label(w, bass, c.key, c.root)
        c.sure = clamp01(.25+.65*own)*clamp01(.5+(own-(other[0]/W if other else -1)))
        c.tension = tension(c, home[c.bar])


@dataclass
class Close:
    """Where a phrase closes, or turns away from closing. PAC, IAC, HC, DC, PC, or EC for a cadence evaded."""
    kind: str
    chord: int                                # the arrival
    dominant: int                             # where its dominant begins, and what prepares that
    prepare: int
    sure: float
    weight: float


def closes(seq, tones, measures, spans, local, key_sure):
    """Judged from the harmony together with what the notes do: a long last note, silence, the bar, the end of a section."""
    upper = any(t.staff == 0 for t in tones)
    top = {}
    for t in tones:
        if not upper or t.staff == 0:
            g = round(t.on*GRID)
            if g not in top or t.pitch > top[g].pitch:
                top[g] = t
    attacks = sorted({round(t.on*GRID) for t in tones})
    row = [top[g] for g in sorted(top)]
    wait = [b.on-a.on for a, b in zip(row, row[1:])]+[row[-1].dur if row else 0]
    ons = [t.on for t in row]
    opening = defaultdict(list)                                          # a phrase that begins like the section did has one before it that closed
    for t in row:
        opening[t.bar].append((round((t.on-measures[t.bar].start)*GRID), t.pitch))
    section = {i: (a, b) for a, b in spans for i in range(a, b)}
    found = []
    for i, c in enumerate(seq):
        if c.root < 0:
            continue
        j = next((j for j in range(i-1, -1, -1) if seq[j].root >= 0 and (seq[j].root, seq[j].quality) != (c.root, c.quality)), None)
        if j is None:
            continue
        p, bar = seq[j], measures[c.bar]
        t, beat = c.key[0], beat_of(bar)
        d, pd = (c.root-t) % 12, (p.root-t) % 12
        if c.start-p.end > 2*beat:
            continue
        five, seven = pd == 7 and p.quality in ('maj', 'dom7'), pd == 11 and p.quality in ('dim', 'hdim7', 'dim7')
        triad = c.quality in ('maj', 'min')
        if d == 0 and triad and (five or seven) and c.inversion < 2:
            if c.inversion:
                kind, s = 'EC', .1
            elif five and p.inversion == 0 and c.__dict__.get('top', t) == t:
                kind, s = 'PAC', .3
            else:
                kind, s = 'IAC', .2
        elif d == 0 and pd == 5 and c.inversion == 0 and p.inversion == 0 and triad:
            kind, s = 'PC', .1
        elif five and p.inversion == 0 and ((d, c.key[1], c.quality) in ((9, 'major', 'min'), (8, 'minor', 'maj'))):
            kind, s = 'DC', .25
        elif d == 7 and c.inversion == 0 and not seven and c.quality in ('maj', 'dom7') and '/' not in c.roman:
            kind, s = 'HC', .05 if c.quality == 'maj' else 0.
        else:
            continue
        end = min(c.start+max(c.end-c.start, beat), c.start+bar.length)
        first = bisect.bisect_left(ons, c.start-EPS)
        waits = []
        k = first
        while k > 0 and ons[k-1] > c.start-4*bar.length:
            k -= 1
            waits.append(wait[k])
        k = first
        while k < len(row) and ons[k] < c.start+4*bar.length:
            waits.append(wait[k])
            k += 1
        usual = max(.05, sorted(waits)[len(waits)//2]) if waits else 1.
        rest, long = (beat if first == len(row) else 0.), 0.
        k = first
        while k < len(row) and ons[k] < end-EPS:
            rest, long = max(rest, wait[k]-row[k].dur), max(long, wait[k]/usual)
            k += 1
        if first < len(row) and ons[first] > c.start+EPS and first and row[first-1].end < c.start+EPS:
            rest = max(rest, ons[first]-c.start)
        s += .3*clamp01(rest/beat)+(.3*clamp01(math.log2(long)/1.5) if long > 1.01 else -.15 if rest < .25*beat else 0)
        k = bisect.bisect_right(attacks, round(c.start*GRID))
        if k == len(attacks) or attacks[k]/GRID-c.start > 1.5*beat:
            s += .1
        a, b = section[c.bar]
        pickup = measures[a].meter and measures[a].length < 4*measures[a].meter[0]/measures[a].meter[1]-EPS
        counted = c.bar-a-(1 if pickup else 0)+1
        ends = c.end > bar.start+bar.length-EPS                            # nothing else follows in its bar
        last = c.bar == b-1 or c.bar == b-2 and c.end > measures[b-1].start+EPS
        s += (.12 if abs(c.start-bar.start) < EPS else 0)+(.1 if ends and counted > 0 and counted % 4 == 0 else 0)+(.35 if last else 0)
        begins = a+(1 if pickup else 0)
        again = lambda x: begins < x < b and len(opening[begins]) > 2 and opening[x] == opening[begins]
        s += ((.65 if long <= 1.01 and rest < .25*beat else .5) if ends and again(c.bar+1) else 0)-(.4 if again(c.bar) else 0)
        dominant = prepare = i if kind == 'HC' else j
        k = dominant-1
        if k >= 0 and 'cadential64' in seq[k].tags:
            dominant = prepare = k
            k -= 1
            s += .12
        if k >= 0 and seq[k].root >= 0 and seq[k].key == c.key and seq[k].function == 'predominant':
            prepare = k
            if dominant == j or kind == 'HC':
                s += .12
        in_key = max([key_sure[c.bar]]+[key_sure[x] for x in (c.bar-1, c.bar+1) if 0 <= x < len(measures) and local[x] == c.key])      # a half close sounds like the key it stops on
        sure = clamp01(s)*in_key*math.sqrt(c.sure*p.sure)
        if sure >= .3:
            found.append(Close(kind, i, dominant, prepare, sure, clamp01(.5+(.3 if last else 0)+(.2 if kind == 'PAC' else 0))))
    out = []
    for x in found:                                                      # of several within a bar only the clearest is the close
        if out and seq[x.chord].start-seq[out[-1].chord].start < measures[seq[x.chord].bar].length-EPS:
            if x.sure > out[-1].sure:
                out[-1] = x
            continue
        out.append(x)
    return out


def soprano(seq, tones):
    """The highest note sounding where each chord starts, for telling perfect from imperfect cadences."""
    by_bar = defaultdict(list)
    for t in tones:
        by_bar[t.bar].append(t)
    for c in seq:
        top = [t for t in by_bar[c.bar-1]+by_bar[c.bar] if t.on <= c.start+EPS and t.end > c.start+EPS]
        if top:
            c.top = max(top, key=lambda t: t.pitch).pitch % 12


# -------------------------------------------------------------------------------------------------------- rhythm

def onsets(tones, a, b):
    return sorted({round((t.on-a)*GRID) for t in tones if a-EPS <= t.on < b-EPS})


def beat_patterns(tones, m, staff):
    """For each beat of the bar, the onsets inside it in grid units from its start."""
    beat = beat_of(m)
    mine = [t for t in tones if t.staff == staff]
    out = []
    x = m.start
    while x < m.start+m.length-EPS:
        out.append(tuple(onsets(mine, x, min(x+beat, m.start+m.length))))
        x += beat
    return out


def division(pattern, beat):
    """'triplet', 'duplet' or 'mixed' for the onsets of one beat, '' when they say nothing."""
    q = round(beat*GRID)
    inner = [o for o in pattern if o]
    if not inner:
        return ''
    third = all(o % (q//3) == 0 for o in inner) and q % 3 == 0 and any(o % (q//2) for o in inner)
    half = all(o % (q//4) == 0 for o in inner) if q % 4 == 0 else False
    if third and not half:
        return 'triplet'
    if half and not third:
        return 'duplet'
    return 'mixed'


@dataclass
class Figuration:
    section: tuple
    staff: int
    beat: float
    pattern: tuple                            # onsets of the usual beat
    share: float                              # of the beats of the section that are printed so
    texture: int                              # notes struck together, usually
    texture_share: float
    division: str                             # triplet, duplet
    name: str = ''


def figurations(tones, measures, spans=None):
    """The rhythmic habit of each staff in each section: the beat pattern most beats share, and how many notes sound
    together. A variation in continuous triplets has pattern (0, 16, 32) in 48ths and texture 1."""
    spans = spans or sections(measures)
    by_bar = defaultdict(list)
    for t in tones:
        by_bar[t.bar].append(t)
    out = []
    for a, b in spans:
        for staff in (0, 1):
            beats = Counter()
            sizes = Counter()
            beat = beat_of(measures[a])
            total = 0
            for i in range(a, b):
                full = measures[i].meter is None or measures[i].length >= 4*measures[i].meter[0]/measures[i].meter[1]-EPS
                pats = beat_patterns(by_bar[i], measures[i], staff)
                if full:
                    beats.update(pats)
                    total += len(pats)
                at = Counter(round(t.on*GRID) for t in by_bar[i] if t.staff == staff)
                sizes.update(at.values())
            if not total or not beats:
                continue
            pattern, n = beats.most_common(1)[0]
            size, k = sizes.most_common(1)[0] if sizes else (0, 0)
            f = Figuration((a, b), staff, beat, pattern, n/total, size, k/max(1, sum(sizes.values())),
                           division(pattern, beat))
            f.name = describe(f)
            out.append(f)
    return out


LEAST, GAIN = 6, .3                           # bars in a passage, and how much more of it a split must explain


def passages(tones, measures, spans=None):
    """The sections, split again where the figuration itself changes. Old prints often have a plain bar line where a
    variation begins. Used to judge a reading, not to name its form."""
    spans = spans or sections(measures)
    by_bar = defaultdict(list)
    for t in tones:
        by_bar[t.bar].append(t)
    beats = [[beat_patterns(by_bar[i], m, staff) for staff in (0, 1)] for i, m in enumerate(measures)]

    def usual(a, b, staff):
        """Beats that follow the commonest moving pattern. One note a beat is the absence of a figure."""
        c = Counter(p for i in range(a, b) for p in beats[i][staff] if len(p) > 1)
        return c.most_common(1)[0][1] if c else 0

    def split(a, b):
        best = (0, None)
        for c in range(a+LEAST, b-LEAST+1):
            gain = 0.
            for staff in (0, 1):
                both = usual(a, c, staff)+usual(c, b, staff)-usual(a, b, staff)
                gain += both
            gain += .5*((c-a) % 4 == 0)                          # variations begin after whole phrases
            best = max(best, (gain, c), key=lambda g: g[0])
        gain, c = best
        few = min(sum(len(beats[i][0]) for i in range(a, c)), sum(len(beats[i][0]) for i in range(c, b))) if c else 0
        return split(a, c)+split(c, b) if c and gain >= max(4, GAIN*few) else [(a, b)]
    out = [p for a, b in spans for p in split(a, b)]
    for k in range(1, len(out)):
        (a, c), (e, b) = out[k-1], out[k]
        new = [Counter(p for i in range(e, b) for p in beats[i][staff] if len(p) > 1).most_common(1) for staff in (0, 1)]
        # A bar that moves, but not as the new passage does, still belongs to the one before.
        s = max((0, 1), key=lambda s: new[s][0][1] if new[s] else 0)
        while c == e and e not in {a for a, _ in spans} and b-e > LEAST-2 and any(len(p) > 1 for p in beats[e][s]) \
                and new[s][0][0] not in beats[e][s]:
            c = e = e+1
        out[k-1], out[k] = (a, c), (e, b)
    return out


def describe(f):
    q = round(f.beat*GRID)
    n = len(f.pattern)
    if not n:
        return 'rests'
    if n == 1:
        return 'offbeat entries' if f.pattern[0] else 'one note a beat'
    even = all((f.pattern[k+1]-f.pattern[k]) == q//n for k in range(n-1)) and f.pattern[0] == 0
    kind = {2: 'duplets', 3: 'triplets', 4: 'four to a beat', 6: 'sextuplets', 8: 'eight to a beat'}.get(n, f'{n} to a beat')
    if f.beat == 1. and even:
        kind = {2: 'eighths', 3: 'triplet eighths', 4: 'sixteenths', 6: 'triplet sixteenths', 8: 'thirty-seconds'}.get(n, kind)
    if f.beat == 1.5 and even:
        kind = {3: 'eighths', 6: 'sixteenths'}.get(n, kind)
    if not even:
        kind = 'dotted or mixed rhythm'
    return kind + ('' if f.texture <= 1 else f', {f.texture} notes at a time')


def hemiolas(tones, measures, seq=None, spans=None):
    """[(first bar, last bar)] where two bars of triple meter move as three bars of duple: notes of two beats, or
    changes of harmony, on beats 1 and 3 of the first bar and 2 of the second, and nothing new on the downbeat
    between them. In 6/8 a single bar moving in three quarters is one too."""
    out = []
    spans = spans or sections(measures)
    by_bar = defaultdict(list)
    for t in tones:
        by_bar[t.bar].append(t)
    for a, b in spans:
        for i in range(a, b):
            m = measures[i]
            if not m.meter:
                continue
            near = by_bar[i-1] + by_bar[i] + by_bar[i+1]
            num, den = m.meter
            beat = 4/den
            if num == 3 and i+1 < b and measures[i+1].meter == m.meter:
                t0 = m.start
                grid = [t0 + k*beat for k in range(6)]
                accent = [0.]*6
                for t in near:
                    for k, g in enumerate(grid):
                        if abs(t.on-g) < EPS:
                            accent[k] += 1 + 2*(t.dur >= 2*beat-EPS)
                for c in seq or []:
                    for k, g in enumerate(grid):
                        if abs(c.start-g) < EPS and c.root >= 0 and k != 3:
                            accent[k] += 1.5          # a new chord on the downbeat between is no evidence against
                long = [t for t in near if t.dur >= 2*beat-EPS and any(abs(t.on-grid[k]) < EPS for k in (0, 2, 4))]
                crossing = any(abs(t.on-grid[2]) < EPS and t.end > grid[3]+EPS for t in long)
                if crossing and accent[3] <= 1 and min(accent[0], accent[2], accent[4]) >= 2:
                    out.append((i, i+1))
            if den == 8 and num == 6:
                notes = by_bar[i]
                ons = sorted({round((t.on-m.start)*GRID) for t in notes})
                if ons == [0, GRID, 2*GRID] and all(abs(t.dur-1) < EPS for t in notes if t.staff == 0):
                    out.append((i, i))
    return out


# -------------------------------------------------------------------------------------------------------- analysis

@dataclass
class Analysis:
    keys: list
    chords: list
    nonchord: dict
    sections: list
    figurations: list
    hemiolas: list
    cadences: list = field(default_factory=list)
    key_sure: list = field(default_factory=list)
    closes: list = field(default_factory=list)


def shared_triplets(tones, measures):
    """A continuous triplet line whose offbeats need both staves.
    Staff 2 is descriptive only. It is never a target for single-staff repair."""
    by = defaultdict(list)
    for t in tones:
        by[t.bar].append(t)
    out = []
    start = None
    for i, m in enumerate(measures):
        n = round(m.length)
        pulse = set(range(0, n*GRID, GRID//3))
        off = {x for x in pulse if x % GRID}
        hands = [set(onsets([t for t in by[i] if t.staff == s], m.start, m.start+m.length)) for s in (0, 1)]
        shared = (2 <= n <= 12 and abs(n-m.length) < EPS and abs(beat_of(m)-1) < EPS
                  and pulse <= hands[0] | hands[1] and all(not off <= h for h in hands)
                  and len((hands[0] | hands[1])-pulse) <= n//2)
        if shared and start is None:
            start = i
        if start is not None and (not shared or i+1 == len(measures)):
            end = i+int(shared)
            if end-start >= 2:
                out.append(Figuration((start, end), 2, 1, (0, GRID//3, 2*GRID//3),
                                      1., 0, 0., 'triplet', 'cross-staff triplets'))
            start = None
    return out


def analyse(tones, measures, fine=False):
    """fine: as the performer hears it. The sheet and the reader keep to whole beats."""
    spans = sections(measures)
    local = keys(tones, measures)
    seq = chords(tones, measures, local, fine)
    soprano(seq, tones)
    cadences(seq, measures, spans)
    sure = key_certainty(tones, measures, local)
    certainty(seq, tones, measures, local, spans)
    return Analysis(local, seq, nonchord(tones, seq), spans, figurations(tones, measures, spans)+shared_triplets(tones, measures),
                    hemiolas(tones, measures, seq, spans), [c for c in seq if c.cadence], sure, closes(seq, tones, measures, spans, local, sure))


def to_json(an, measures):
    """What the game draws: one record per chord, the section habits and the hemiolas."""
    return dict(
        keys=[key_name(k) for k in an.keys],
        chords=[dict(bar=c.bar, beat=round(c.start-measures[c.bar].start, 4), length=round(c.end-c.start, 4), symbol=c.symbol,
                     roman=c.numeral, key=key_name(c.key), function=c.function, cadence=c.cadence, tags=list(c.tags))
                for c in an.chords if c.root >= 0],
        figurations=[dict(bars=list(f.section), staff=f.staff, pattern=list(f.pattern), share=round(f.share, 3), texture=f.texture,
                          division=f.division, name=f.name) for f in an.figurations],
        hemiolas=[list(h) for h in an.hemiolas],
    )


# ------------------------------------------------------------------------------------------- consistency findings

@dataclass
class Finding:
    bar: int
    staff: int
    kind: str                                 # extra onset, missing onset, division, extra note, spike, harmony, overfull
    detail: str
    severity: float                           # 0 to 1
    tones: list = field(default_factory=list)  # the notes it is about, the likely culprit first
    beat: int = -1


HABIT, SOLID = .6, .85


def findings(tones, measures, an=None):
    """Places where a reading contradicts the piece's own habits. These are questions, not verdicts: a cadence is
    allowed to stop a figuration, and a composer may break a pattern on purpose. Severity says how odd it is."""
    an = an or analyse(tones, measures)
    ends = phrase_ends(measures, an.sections)
    by_bar = defaultdict(list)
    for t in tones:
        by_bar[t.bar].append(t)
    out = []
    for f in an.figurations:
        if f.staff == 2 or f.share < HABIT or len(f.pattern) < 2:
            continue
        a, b = f.section
        q = round(f.beat*GRID)
        for i in range(a, b):
            m = measures[i]
            mine = [t for t in by_bar[i] if t.staff == f.staff]
            for k, pat in enumerate(beat_patterns(by_bar[i], m, f.staff)):
                if pat == f.pattern:
                    continue
                start = m.start + k*f.beat
                here = [t for t in mine if start-EPS <= t.on < start+f.beat-EPS]
                last = i in ends and k >= len(beat_patterns(by_bar[i], m, f.staff))-2
                have, want = set(pat), set(f.pattern)
                if have > want:
                    kind = 'extra onset'
                    bad = [t for t in here if round((t.on-start)*GRID) in have-want]
                    sev = .9
                    # A longer note held over the moving ones is another voice.
                    if all(any(t.on+EPS < x.on < t.end-EPS for x in mine) for t in bad):
                        continue
                elif have < want:
                    kind = 'missing onset'
                    bad = here
                    sev = .35 if have else .2
                else:
                    d = division(pat, f.beat)
                    kind = 'division' if d and d != f.division else 'rhythm'
                    bad = [t for t in here if round((t.on-start)*GRID) not in want]
                    sev = .8 if kind == 'division' else .6
                if last:
                    sev *= .3
                out.append(Finding(i, f.staff, kind, f'beat {k+1} has onsets {list(pat)} where the {f.name} habit has {list(f.pattern)}',
                                   sev*f.share, sorted(bad, key=lambda t: t.conf), k))
        if f.texture_share >= SOLID:
            for i in range(a, b):
                at = defaultdict(list)
                for t in by_bar[i]:
                    if t.staff == f.staff:
                        at[round(t.on*GRID)].append(t)
                for g, group in at.items():
                    if len({t.pitch for t in group}) > f.texture:          # one pitch in two voices is one note
                        culprit = suspect(group, lines_of(tones, f.staff), an)
                        # A passage may open or close on a full chord.
                        arrival = (i == a or i in ends or i == b-1) and abs(g/GRID-measures[i].start) < EPS and len({round(t.dur, 3) for t in group}) == 1
                        out.append(Finding(i, f.staff, 'extra note', f'{len(group)} notes struck together where this staff plays {f.texture}',
                                           (.3 if arrival else .85)*f.texture_share, culprit, int((g/GRID - measures[i].start)//f.beat)))
    staves = {k: Line(v) for k, v in lines(tones).items()}
    for staff, line in staves.items():
        for t in (x for g in line.ons for x in line.at[g]):
            p, n = melodic(line, t)
            if p and n and abs(t.pitch-p.pitch) >= 9 and abs(t.pitch-n.pitch) >= 9 and abs(p.pitch-n.pitch) <= 4 \
                    and (t.pitch-p.pitch)*(t.pitch-n.pitch) > 0:
                # An explicitly doubled octave is not a lone displaced head.
                if any(abs(x.pitch-t.pitch) == 12 for x in line.at[round(t.on*GRID)]):
                    continue
                # A chord is not a solo leap. Ignore a chord member if another
                # voice carries the previous register through this onset.
                if any(abs(x.pitch-p.pitch) <= 5 and abs(x.pitch-n.pitch) <= 5
                       for x in line.at[round(t.on*GRID)]):
                    continue
                # A note held while others on its staff move on belongs to another voice than theirs.
                if n.on < t.end-EPS and p.end <= t.on+EPS and t.end-t.on >= 2*(n.end-n.on)-EPS:
                    continue
                # A leap across a repeat or a change of section is not continuous.
                if any(measures[j].ending_stop or measures[j].line in ('repeat','double','end','heavy')
                       or measures[j].meter != measures[j+1].meter or measures[j].fifths != measures[j+1].fifths
                       for j in range(p.bar, n.bar)):
                    continue
                # Octave-displaced tonic basses articulate arrivals on a downbeat.
                if (staff == 1 and t.bar != p.bar and abs(t.on-measures[t.bar].start) < EPS
                        and t.pitch % 12 == an.keys[t.bar][0] and t.pitch+12 == n.pitch):
                    continue
                # An octave alternating with itself is common bass writing. Require
                # another adjacent octave in the same pattern, not just one leap.
                if p.pitch == n.pitch and abs(t.pitch-p.pitch) == 12:
                    k = line.index[round(t.on*GRID)]
                    if any(0 <= j < len(line.ons) and any(x.pitch == t.pitch for x in line.at[line.ons[j]])
                           for j in (k-2, k+2)):
                        continue
                # A recurring high or low strand is not an isolated octave error.
                # Look for another leap in the same direction and rhythmic role.
                k = line.index[round(t.on*GRID)]
                strand = False
                for j in range(max(1,k-12), min(len(line.ons)-1,k+13)):
                    if abs(j-k) < 2:
                        continue
                    for other in line.at[line.ons[j]]:
                        if abs(other.bar-t.bar) > 2 or abs(other.pitch-t.pitch) > 5:
                            continue
                        u, v = melodic(line, other)
                        sign = 1 if t.pitch > p.pitch else -1
                        if (u and v and min(sign*(other.pitch-u.pitch), sign*(other.pitch-v.pitch)) >= 7
                                and abs((other.on-u.on)-(t.on-p.on)) < EPS
                                and abs((v.on-other.on)-(n.on-t.on)) < EPS):
                            strand = True
                            break
                    if strand:
                        break
                if strand:
                    continue
                out.append(Finding(t.bar, t.staff, 'spike', f'{t.pitch} leaps away from {p.pitch} and straight back to {n.pitch}', .5, [t]))
    for t in tones:
        kind = an.nonchord.get(id(t))
        if kind == 'unexplained':
            key = an.keys[t.bar] if 0 <= t.bar < len(an.keys) else (0, 'major')
            chromatic = (t.pitch-key[0]) % 12 not in SCALE[key[1]]
            if chromatic:
                out.append(Finding(t.bar, t.staff, 'harmony', f'{t.pitch} fits neither the chord nor the key {key_name(key)}', .4, [t]))
    for i, m in enumerate(measures):
        for t in by_bar[i]:
            if t.on >= m.start+m.length-EPS:
                out.append(Finding(i, t.staff, 'overfull', 'a note starts after the bar has ended', 1., [t]))
    return sorted(out, key=lambda f: (f.bar, f.staff, -f.severity))


def lines_of(tones, staff, cache={}):
    key = (id(tones), len(tones), staff)
    if key not in cache:
        cache.clear()
        cache[key] = Line([t for t in tones if t.staff == staff])
    return cache[key]


def suspect(group, line, an):
    """Of notes struck together, the one least likely to be printed: least sure, then outside the harmony, then
    furthest from the line around it."""
    def badness(t):
        kind = an.nonchord.get(id(t), 'chord')
        prev, nxt = line.around(t)
        p = max((x.pitch for x in prev if x not in group), default=None)
        n = min((x.pitch for x in nxt if x not in group), default=None)
        gap = sum(abs(t.pitch-v) for v in (p, n) if v is not None)
        return (-(1-t.conf)*10, kind == 'chord', -gap)
    return sorted(group, key=badness)


# -------------------------------------------------------------------------------------------------------- inputs

def from_bars(bars, lengths, fifths=None, meters=None, lines_=None):
    """Tones and measures from bench bars (one list of notes per bar, onsets from its bar line)."""
    tones, measures, t = [], [], 0.
    for i, (bar, L) in enumerate(zip(bars, lengths)):
        m = Measure(t, L, (fifths[i] if fifths else 0), (meters[i] if meters else guess_meter(L)), (lines_[i] if lines_ else 'plain'))
        measures.append(m)
        for n in bar:
            staff = n.staff[1] if isinstance(n.staff, tuple) else n.staff
            try:
                staff = int(staff) - (1 if isinstance(n.staff, tuple) and str(n.staff[1]).isdigit() and int(n.staff[1]) >= 1 else 0)
            except (TypeError, ValueError):
                staff = 0
            tones.append(Tone(t+n.on, n.dur, n.pitch, min(1, max(0, staff)), i))
        t += L
    if not any(x.staff for x in tones):
        split_hands(tones)
    return tones, measures


def guess_meter(L):
    for a, b in ((2, 4), (3, 4), (4, 4), (6, 8), (3, 8), (2, 2), (9, 8), (12, 8), (5, 4), (3, 2)):
        if abs(4*a/b - L) < EPS:
            return (a, b)
    return None


def split_hands(tones):
    """A file with one staff: the lower notes of each moment to the left hand, around middle C."""
    for t in tones:
        t.staff = 1 if t.pitch < 60 else 0


def read_xml_measures(path):
    """Tones and measures of a MusicXML file with its signatures, bar lines and staves."""
    import xml.etree.ElementTree as ET
    from bench import STEP
    root = ET.parse(path).getroot()
    part = root.find('part')
    tones, measures = [], []
    div, fifths, meter, t = 1., 0, None, 0.
    for mi, m in enumerate(part.findall('measure')):
        at = struck = 0.
        end = 0.
        line = 'plain'
        for c in m:
            if c.tag == 'attributes':
                div = float(c.findtext('divisions') or div)
                if c.find('key/fifths') is not None:
                    fifths = int(c.findtext('key/fifths'))
                if c.find('time/beats') is not None:
                    meter = (int(c.findtext('time/beats')), int(c.findtext('time/beat-type')))
            elif c.tag == 'backup':
                at -= float(c.findtext('duration'))/div
            elif c.tag == 'forward':
                at += float(c.findtext('duration'))/div
            elif c.tag == 'note' and c.find('grace') is None:
                d = float(c.findtext('duration') or 0)/div
                if c.find('chord') is not None:
                    at = struck
                p = c.find('pitch')
                if p is not None and not any(x.get('type') == 'stop' for x in c.findall('tie')):
                    pitch = STEP[p.findtext('step').strip()] + 12*(int(p.findtext('octave'))+1) + round(float(p.findtext('alter') or 0))
                    staff = int(c.findtext('staff') or 1)-1
                    tones.append(Tone(t+at, d, pitch, min(1, staff), mi))
                elif p is not None:
                    pitch = STEP[p.findtext('step').strip()] + 12*(int(p.findtext('octave'))+1) + round(float(p.findtext('alter') or 0))
                    prev = [x for x in tones if x.pitch == pitch and abs(x.end-(t+at)) < 1e-3]
                    if prev:
                        prev[-1].dur += d
                struck = at
                at += d
            elif c.tag == 'barline' and c.get('location', 'right') == 'right':
                style = c.findtext('bar-style') or ''
                line = 'repeat' if c.find('repeat') is not None else 'end' if style == 'light-heavy' else 'double' if style == 'light-light' else line
            end = max(end, at)
        ending_stop = any(x.get('type') in ('stop','discontinue') for x in m.findall('barline/ending'))
        measures.append(Measure(t, end, fifths, meter, line, ending_stop))
        t += end
    return tones, measures
