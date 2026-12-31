"""Compare the signs of a reading with the transcription, sign by sign.

  python marks_audit.py [test] [keep] [show=KIND]     labelled songs of the development set, or of the test set

Every sign is found by its bar and the moment it stands at. A sign on the wrong chord counts as one missed and one extra.
Bars whose number of notes or rhythm differ from the transcription keep their signs in the totals."""
import json, sys, tempfile, time
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
import cv2
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import clock_score, clockread as R, evidence

KEEP = R.ROOT/'Saved/Omr/clock/round-trip/reads'
STEP = dict(C=0, D=2, E=4, F=5, G=7, A=9, B=11)
ARTIC = ('staccato', 'staccatissimo', 'accent', 'strong-accent', 'tenuto', 'detached-legato')
ORNAMENT = ('trill-mark', 'turn', 'inverted-turn', 'mordent', 'inverted-mordent')


LOOSE = {'dynamics': 1, 'pedal': 1, 'octave line': 1, 'hairpin': 2}      # placed by eye: a fifth of a bar either way is the same place


def agree(a, b):
    """Signs found in both, and the leftovers of each."""
    hit = Counter({k: v for k, v in (a & b).items() if k[0] not in LOOSE})
    a, b = a-hit, b-hit
    rest = [k for k, v in a.items() if k[0] in LOOSE for _ in range(v)]
    mine = [k for k, v in b.items() if k[0] in LOOSE for _ in range(v)]
    pairs = []
    for x in rest:
        for y in mine:
            n = LOOSE[x[0]]
            if x[0] == y[0] and x[1+2*n:] == y[1+2*n:]:
                off = max(abs(x[1+2*k]+x[2+2*k]/1000-y[1+2*k]-y[2+2*k]/1000) for k in range(n))
                if off < .2:
                    pairs.append((off, x, y))
    for _, x, y in sorted(pairs):
        if a[x] > 0 and b[y] > 0:
            a[x] -= 1; b[y] -= 1; hit[x] += 1
    return hit, +a, +b


def signs_of(root):
    """Counter of (kind, bar, moment, ...). Moments of notes in 1/12 quarters, of signs beside them in 1/1000 of a bar."""
    raw, long = positions(root)
    out = Counter()
    for k, v in raw.items():
        k = list(k)
        for i in range(LOOSE.get(k[0], 1 if k[0] == 'clef' else 0)):
            b, q = k[1+2*i:3+2*i]
            if b >= 0:
                full = max(1, long[b])
                if q >= full-.5 and b+1 < len(long):
                    b, q = b+1, 0
                elif k[0] in LOOSE:
                    q = round(1000*min(1, q/full))
                k[1+2*i:3+2*i] = b, q
        if k[0] == 'clef' and k[1] == len(long)-1 and k[2] >= long[-1]-.5:
            continue                                       # announces the next line
        out[tuple(k)] += v
    return out


def positions(root):
    out, long = Counter(), []
    for part in root.findall('part'):
        slurs, wedges, shifts, beam, chain = {}, {}, {}, {}, {}
        div = 1.
        for b, m in enumerate(part.findall('measure')):
            t = on = 0.
            q = lambda v: round(v*12)
            held = defaultdict(set)
            for c in m.findall('note'):
                held[c.findtext('staff') or '1'].add('note' if c.find('rest') is None else 'hidden' if c.get('print-object') == 'no' else 'rest')
            for staff in '12':
                if 'note' not in held[staff]:
                    out['empty staff', b, 0, staff, 'blank' if 'hidden' in held[staff] and 'rest' not in held[staff] else 'rest'] = 1
            long.append(0)
            for c in [*m, ET.Element('end')]:
                if c.tag == 'attributes':
                    div = float(c.findtext('divisions') or div)
                    for k in c.findall('clef'):
                        out['clef', b if t or b else -1, q(t), k.get('number', '1'), k.findtext('sign')] += 1
                long[-1] = max(long[-1], q(t))
                if c.tag == 'backup':
                    t -= float(c.findtext('duration'))/div
                elif c.tag == 'forward':
                    t += float(c.findtext('duration'))/div
                elif c.tag == 'barline':
                    for r in c.findall('repeat'):
                        out['repeat', b, 0, r.get('direction')] += 1
                    for r in c.findall('ending'):
                        out['ending', b, 0, r.get('type').replace('discontinue', 'stop'), r.get('number')] += 1
                    s = c.findtext('bar-style')
                    if s and c.find('repeat') is None and s in ('light-light', 'light-heavy'):
                        out['bar style', b, 0, s] += 1
                elif c.tag == 'direction':
                    staff = c.findtext('staff') or '1'
                    at = t+float(c.findtext('offset') or 0)/div
                    for k in c.findall('direction-type/*'):
                        if k.tag == 'words' and k.text:
                            text = ''.join(c for c in k.text.lower() if c.isalpha() and c.isascii())
                            if text:
                                out['words', b, 0, text] = 1
                        if k.tag == 'dynamics':
                            for v in k:
                                out['dynamics', b, q(at), v.tag if v.tag != 'other-dynamics' else v.text] += 1
                        elif k.tag == 'wedge':
                            n = k.get('number', '1')
                            if k.get('type') == 'stop':
                                if n in wedges:
                                    kind, b0, t0 = wedges.pop(n)
                                    out['hairpin', b0, t0, b, q(at), kind] += 1
                            elif k.get('type') != 'continue':
                                wedges[n] = k.get('type'), b, q(at)
                        elif k.tag == 'pedal':
                            out['pedal', b, q(at), k.get('type')] += 1
                        elif k.tag == 'octave-shift':
                            out['octave line', b, q(at), staff, k.get('type')] += 1
                elif c.tag == 'note':
                    d = float(c.findtext('duration') or 0)/div
                    small = c.find('grace') is not None
                    first = c.find('chord') is None
                    if first:
                        on = t
                        t += d
                    staff = c.findtext('staff') or '1'
                    p = c.find('pitch')
                    key = STEP[p.findtext('step').strip()]+12*(int(p.findtext('octave'))+1)+round(float(p.findtext('alter') or 0)) if p is not None else 0
                    here = b, q(on)
                    if small:
                        out['grace', *here, key, c.findtext('type')] += 1
                        if c.find('grace').get('slash') == 'yes':
                            out['grace slash', *here, key] += 1
                    if p is not None:
                        if not small:
                            out['note', *here, key] += 1
                            out['stem', *here, key, c.findtext('stem')] += 1
                            out['value', *here, key, c.findtext('type'), len(c.findall('dot'))] += 1
                        if c.find('accidental') is not None:
                            out['accidental', *here, key, c.findtext('accidental')] += 1
                    if first and p is not None:
                        v = c.findtext('voice'), small
                        words = {k.get('number', '1'): k.text.strip() for k in c.findall('beam')}
                        for k, w in words.items():
                            if w in ('begin', 'continue', 'end'):
                                if w != 'begin' and (v, k) in beam:
                                    out['beam' if not small else 'grace beam', *here, staff, k, beam[v, k]] += 1
                                if w == 'end':
                                    beam.pop((v, k), None)
                                else:
                                    beam[v, k] = here
                    for nn in c.findall('notations'):
                        for k in nn:
                            if k.tag == 'slur':
                                n = k.get('number', '1')
                                if k.get('type') == 'start':
                                    slurs[n] = here
                                elif k.get('type') == 'stop' and n in slurs:
                                    out['slur', *slurs.pop(n), *here] += 1
                            elif k.tag == 'tuplet' and k.get('type') == 'start' and k.get('show-number') != 'none':
                                out['tuplet', *here, staff] = 1
                                if k.get('bracket') == 'yes':
                                    out['tuplet bracket', *here, staff] = 1
                            elif k.tag == 'fermata':
                                out['fermata', *here] = 1
                            elif k.tag == 'arpeggiate':
                                out['arpeggio', *here, staff] = 1
                            elif k.tag == 'articulations':
                                for v in k:
                                    if v.tag in ARTIC:
                                        out[v.tag, *here, staff] = 1
                            elif k.tag == 'ornaments':
                                for v in k:
                                    if v.tag.removeprefix('delayed-') in ORNAMENT:
                                        out['ornament', *here, v.tag.removeprefix('delayed-')] = 1
                                    elif v.tag == 'tremolo':
                                        out['tremolo '+('single' if v.get('type', 'single') == 'single' else 'pair'), *here, staff, v.get('type'), v.text.strip()] = 1
    return out, long


def song(arg):
    name, keep = arg
    path = KEEP/(name+'.pkl')
    pngs = R.sources('ol:'+name)
    if keep and path.exists():
        L, info = evidence.load(path)
    else:
        _, L, info = R.read(pngs, {}, piano=True)
        if keep:
            evidence.save(path, (L, info))
    good, truth, read, why = Counter(), Counter(), Counter(), []
    with tempfile.TemporaryDirectory() as t:
        clock_score.document(L, info, Path(t), pngs)
        for i, s in enumerate(R.songs_of(name), 1):
            a = signs_of(ET.parse(R.OLIMPIC/(s+'.musicxml')).getroot())
            b = signs_of(ET.parse(Path(t)/f'{i:03}.musicxml').getroot())
            if not any(k[0] == 'beam' for k in a):           # some transcriptions leave out their beams
                b = Counter({k: v for k, v in b.items() if k[0] != 'beam'})
            hit, left, more = agree(a, b)
            for c, to in ((hit, good), (a, truth), (b, read)):
                for k, v in c.items():
                    to[k[0]] += v
            why += [(s, 'missed', *k) for k in left]+[(s, 'extra', *k) for k in more]
    return good, truth, read, why


if __name__ == '__main__':
    t = time.monotonic()                                     # the longest songs go first, so no core waits for one at the end
    split = 'test' if 'test' in sys.argv else 'dev'
    show = next((a[5:] for a in sys.argv if a.startswith('show=')), None)
    good, truth, read, why = Counter(), Counter(), Counter(), []
    with ProcessPoolExecutor(16, initializer=cv2.setNumThreads, initargs=(1,)) as pool:
        for g, a, b, w in pool.map(song, [(n, 'keep' in sys.argv) for n in sorted(R.olimpic_songs(split), key=lambda n: -len(R.songs_of(n)))]):
            good += g; truth += a; read += b; why += w
    for k in sorted(truth | read):
        print(f'{k:16} printed {truth[k]:6}  read {read[k]:6}  right {good[k]:6}   recall {good[k]/max(1, truth[k]):.3f}  precision {good[k]/max(1, read[k]):.3f}')
    print(round(time.monotonic()-t, 1), 's')
    if show:
        for w in [w for w in why if w[2] == show][:4000]:
            print(*w)
