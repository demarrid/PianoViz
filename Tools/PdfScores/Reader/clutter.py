"""Find what touches, what is said twice and what changes for no reason in the sheets the game's engraver draws.
clutter.py a.sheet [b.sheet ...] [width=130] [show]      one line of counts for every score
Plain geometry on the engraver's own items: no game, no model and no score is built in."""
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
import sys
import engrave_view

FIELDS = ('beat length pitch step octave alter staff voice hand type dots actual normal rest grace whole tie continued source bar '
          'stem beam left right marks above tremolo shake printed slash shift order tuplet place roll').split()
GLYPHS = [(0xE0A2, 0xE0A4, 'head'), (0xE260, 0xE264, 'accidental'), (0xE240, 0xE247, 'flag'), (0xE4E3, 0xE4E9, 'rest'), (0xE1E7, 0xE1E7, 'dot'),
          (0xE4A0, 0xE4C1, 'sign'), (0xE566, 0xE56D, 'sign'), (0xE520, 0xE54F, 'dynamic'), (0xE880, 0xE889, 'number'), (0xE510, 0xE51D, 'octave'),
          (0xE220, 0xE224, 'tremolo'), (0xE050, 0xE062, 'clef'), (0xE080, 0xE08B, 'time')]
MARKS = {'number', 'bracket', 'octave', 'words', 'text', 'dynamic'}
SOLID = {'head', 'accidental', 'rest', 'flag', 'dot', 'sign'}


@lru_cache(None)
def ink(code):
    """Left, top, right and bottom of a glyph in staff spaces, from the music font itself."""
    size = 400
    box = engrave_view.font(size).getbbox(chr(code), anchor='ls')
    return [v*4/size for v in box]


def kind_of(item, width, mark):
    k = item['kind']
    if k == 0:
        return next((name for a, b, name in GLYPHS if a <= item['code'] <= b), 'other')
    if k == 1:
        across = abs(item['x2']-item['x']) > abs(item['y2']-item['y'])
        if mark and abs(item['size']-.12) < 1e-3 and abs(item['x2']-item['x']) < .8*width:
            return mark
        if across:
            return 'staff' if abs(item['x2']-item['x']) > .8*width else 'ledger'
        return 'stem' if item['size'] < .15 else 'bar'
    return {2: 'beam', 3: 'tie', 4: 'octave', 5: 'text', 6: 'slur', 7: 'roll', 8: 'words'}[k]


def shapes(system):
    """(kind, boxes, item) for everything on one line of music. Slanted and curved things become many small boxes."""
    out, mark = [], None
    for item in system['items']:
        kind = kind_of(item, system['width'], mark)
        if item['kind'] == 0:
            mark = 'bracket' if kind == 'number' else 'octave' if kind == 'octave' else None
        elif kind not in ('bracket', 'octave'):
            mark = None
        x, y, x2, y2, s = (item[k] for k in ('x', 'y', 'x2', 'y2', 'size'))
        if item['kind'] == 0:
            a = ink(item['code'])
            boxes = [(x+a[0]*s, y+a[1]*s, x+a[2]*s, y+a[3]*s)]
        elif item['kind'] in (1, 4):
            t = (s if item['kind'] == 1 else .12)/2
            boxes = [(min(x, x2)-t*(x == x2), min(y, y2)-t*(y == y2), max(x, x2)+t*(x == x2), max(y, y2)+t*(y == y2))]
        elif item['kind'] == 5:
            boxes = [(x, y, x+.62*len(str(item['code'])), y+.95)]
        elif item['kind'] == 8:
            boxes = [(x, y-.68*s, x+len(item['text'])*s*.46, y+.05*s)]
        elif item['kind'] == 7:
            boxes = [(x-.3, y, x+.3, y2)]
        else:
            curve = item['kind'] in (3, 6)
            n = max(4, int(abs(x2-x)*3))
            c = .14 if item['kind'] == 6 else .25
            lift = s if item['kind'] == 6 else s*max(.8, min(1.7, (x2-x)*.12))
            other = item['size2'] if item['kind'] == 6 else lift
            boxes = []
            before = None
            for i in range(n+1):
                t = i/n
                p, r = (3*t*(1-t)*(c*(1-t)+(1-c)*t)+t**3, 3*t*(1-t)) if curve else (t, 0)
                here = x+(x2-x)*p, y+(y2-y)*p+(lift*(1-t)+other*t)*r
                if before:
                    h = .1 if curve else s/2
                    boxes.append((before[0], min(before[1], here[1])-h, here[0], max(before[1], here[1])+h))
                before = here
        out.append((kind, boxes, item))
    return out


def touch(a, b, air=.06):
    return any(min(p[2], q[2])-max(p[0], q[0]) > air and min(p[3], q[3])-max(p[1], q[1]) > air for p in a for q in b)


def reach(boxes):
    return min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)


def collisions(system):
    """Pairs of things drawn over each other that have no business there."""
    L = sorted(((*reach(b), k, b, i) for k, b, i in shapes(system) if k not in ('staff', 'other')), key=lambda r: r[0])
    found = []
    for n, (a0, a1, a2, a3, kind, boxes, item) in enumerate(L):
        for b0, b1, b2, b3, other, more, second in L[n+1:]:
            if b0 > a2:
                break
            if b1 > a3 or b3 < a1:
                continue
            pair = {kind, other}
            wanted = pair & MARKS and len(pair) > 1 and not pair <= {'number', 'bracket'} or kind == other and kind in ('number', 'words', 'octave', 'dynamic', 'text') \
                or 'beam' in pair and pair & SOLID or kind == other == 'bracket' and item['note'] != second['note']
            if kind == other and kind in ('octave', 'dynamic') and abs(item['y']-second['y']) < 1:            # its own parts
                continue
            if wanted and touch(boxes, more):
                found.append((*sorted((kind, other)), item, second))
    return found


def beams(system):
    """{note: group} for the chords joined by beams, each chord named by the note its stem carries."""
    stems = {}
    for i in system['items']:
        if i['kind'] == 1 and i['note'] >= 0 and i['x'] == i['x2'] and abs(i['size']-.13) < 1e-3:
            stems[i['note']] = (i['x'], i['y2'])
    places = sorted((x, y, n) for n, (x, y) in stems.items())
    group = {n: n for n in stems}

    def top(n):
        while group[n] != n:
            n = group[n]
        return n
    joined = set()
    for i in system['items']:
        if i['kind'] != 2 or abs(i['size']-.5) > 1e-3 or i['note'] not in stems:
            continue
        ends = []
        for x, y in ((i['x']+.065, i['y']), (i['x2']-.065, i['y2'])):
            near = [(abs(y-py), n) for px, py, n in places if abs(px-x) < .03]
            ends.append(min(near, default=(9, None)))
        if ends[0][1] is not None and ends[1][1] is not None and max(ends[0][0], ends[1][0]) < 4 and ends[0][1] != ends[1][1]:
            group[top(ends[0][1])] = top(ends[1][1])
            joined |= {ends[0][1], ends[1][1]}
    return {n: top(n) for n in joined}


def read(path):
    bars, notes = [], []
    for line in Path(path).read_text(encoding='utf-8').splitlines():
        w = line.split()
        if w and w[0] == 'bar':
            bars.append([float(x) for x in w[1:]])
        elif w and w[0] == 'note':
            notes.append(dict(zip(FIELDS, map(float, w[1:]))))
            if notes[-1]['bar'] < 0:                     # a performance leaves it to the beat
                notes[-1]['bar'] = max(0, sum(b[0] < notes[-1]['beat']+.01 for b in bars)-1)
    return bars, notes


def twice(system):
    """Tuplet numbers over or under one place of one staff."""
    numbers = [i for i in system['items'] if i['kind'] == 0 and 0xE880 <= i['code'] <= 0xE889]
    middle = (system['treble']+system['bass'])/2
    numbers = sorted((i['y'] > middle, i['x'], i['y']) for i in numbers)
    return sum(a[0] == b[0] and abs(a[1]-b[1]) < .7 and abs(a[2]-b[2]) < 7 for k, a in enumerate(numbers) for b in numbers[k+1:])


def uneven(path, systems):
    """Bars of one staff that hold the same rhythm under the same signature but are beamed or numbered otherwise."""
    bars, notes = read(path)
    group, labels = {}, defaultdict(set)
    for s in systems:
        group.update({n: (s['first'], g) for n, g in beams(s).items()})
        previous = None
        for i in s['items']:
            if i['kind'] == 0 and 0xE880 <= i['code'] <= 0xE889 and i['note'] >= 0:
                n = notes[int(i['note'])]
                text = str(i['code']-0xE880)
                labels[int(n['bar']), int(n['staff'])].add(text if previous != i['note'] else '+'+text)
                previous = i['note']
    rows = defaultdict(dict)
    for k, n in enumerate(notes):
        if n['grace'] or n['whole']:
            continue
        rows[int(n['bar']), int(n['staff'])].setdefault((round(n['beat']-bars[int(n['bar'])][0], 3), n['voice'], round(n['length'], 3)), k)
    looks, tags = defaultdict(Counter), defaultdict(Counter)
    for (b, staff), row in rows.items():
        keys = sorted(row, key=lambda r: (r[0], -r[2]))
        rhythm = (bars[b][2], round(bars[b][4], 2), *((at, length, bool(notes[row[at, v, length]]['rest'])) for at, v, length in keys))
        seen, look = {}, []
        for key in keys:
            g = group.get(row[key])
            look.append(-1 if g is None else seen.setdefault(g, len(seen)))
        looks[rhythm][tuple(look)] += 1
        if labels[b, staff]:
            tags[rhythm][tuple(sorted(labels[b, staff]))] += 1
    odd = lambda table: sum(sum(c.values())-max(c.values()) for c in table.values())
    return odd(looks), odd(tags)


def measure(path, width=130):
    systems = engrave_view.layout(path, width)
    hits = [h for s in systems for h in collisions(s)]
    tuplet = sum(bool({h[0], h[1]} & {'number', 'bracket'}) for h in hits)
    beam = sum('beam' in h[:2] and not {h[0], h[1]} & MARKS for h in hits)
    groups, labels = uneven(path, systems)
    numbers = sum(i['kind'] == 0 and 0xE880 <= i['code'] <= 0xE889 for s in systems for i in s['items'])
    return dict(tuplet_hits=tuplet, beam_hits=beam, other_hits=len(hits)-tuplet-beam, doubled=sum(map(twice, systems)), beams_differ=groups, numbers_differ=labels,
                numbers=numbers), hits


if __name__ == '__main__':
    width = next((float(a[6:]) for a in sys.argv if a.startswith('width=')), 130)
    total = Counter()
    for name in [a for a in sys.argv[1:] if '=' not in a and a != 'show']:
        counts, hits = measure(name, width)
        total.update(counts)
        print(f'{Path(name).stem:40.40}', ' '.join(f'{k}={v}' for k, v in counts.items()))
        if 'show' in sys.argv:
            print('   ', dict(Counter(h[:2] for h in hits)))
    print(f'{"all":40}', ' '.join(f'{k}={v}' for k, v in total.items()))
