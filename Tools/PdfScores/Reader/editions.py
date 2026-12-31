"""Independent symbolic editions of the historical works. Evaluation only, never read by the importer.

An edition is a witness to what one print says. The PDF being read stays authoritative, so agreement between
editions marks a bar as worth inspecting and never as proof of a reader error."""
import re
from collections import Counter
from fractions import Fraction as F
from pathlib import Path
import bench

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT/'Saved/Omr/editions'
STEP = dict(c=0, d=2, e=4, f=5, g=7, a=9, b=11)


def pitch(token):
    m = re.search(r'([a-gA-G])\1*', token)
    if not m:
        return None
    s = m[0]
    octave = 3+len(s) if s[0].islower() else 4-len(s)
    after = token[m.end():]
    acc = re.match(r'(#+|-+|n)?', after)[0]
    alter = acc.count('#')-acc.count('-')
    return 12*(octave+1)+STEP[s[0].lower()]+alter


def length(token):
    m = re.search(r'(\d+)(?:%(\d+))?(\.*)', token)
    if not m:
        return None
    n = int(m[1])
    if n == 0:                                     # 0 is a breve, 00 a long
        v = F(8*2**(len(m[1])-1))
    else:
        v = F(4*int(m[2] or 1), n)
    return v*(2-F(1, 2**len(m[3])))


def read_kern(path):
    """Bars of written attacks. Every spine keeps its own clock; ties join, graces are listed apart."""
    spines, clock, staff = [], [], []
    bars, lengths = [bench.Bar()], []
    bars[0].small = []
    start = F(0)
    held = {}
    now = F(0)
    for line in Path(path).read_text(encoding='utf-8-sig').splitlines():
        if not line or line.startswith('!!'):
            continue
        cells = line.split('\t')
        if cells[0].startswith('**'):
            spines = list(cells)
            clock = [F(0)]*len(cells)
            kern = [i for i, c in enumerate(cells) if c == '**kern']
            staff = [kern.index(i) if i in kern else -1 for i in range(len(cells))]
            continue
        if line.startswith('*'):
            if any(c in ('*^', '*v', '*-', '*x', '*+') for c in cells):
                s, t, r = [], [], []
                i = 0
                while i < len(cells):
                    c = cells[i]
                    if c == '*-':
                        i += 1
                        continue
                    row = (spines[i], clock[i], staff[i])
                    if c == '*x':
                        for k in (i+1, i):
                            s.append(spines[k]); t.append(clock[k]); r.append(staff[k])
                        i += 2
                        continue
                    if c == '*v':
                        j = i
                        while j+1 < len(cells) and cells[j+1] == '*v' and staff[j+1] == staff[i] and spines[j+1] == spines[i]:
                            j += 1
                        row = (spines[i], max(clock[i:j+1]), staff[i])
                        i = j
                    for _ in range(2 if c == '*^' else 1):
                        s.append(row[0]); t.append(row[1]); r.append(row[2])
                    i += 1
                spines, clock, staff = s, t, r
            continue
        if line.startswith('!'):
            continue
        if line.startswith('='):
            end = max([c for c, s in zip(clock, spines) if s == '**kern'] or [now])
            clock = [end]*len(clock)
            if end > start:
                lengths.append(float(end-start))
                bars.append(bench.Bar()); bars[-1].small = []
                start = end
            now = end
            continue
        # A new token starts when its spine has run out. All of a data line sounds together.
        live = [i for i, c in enumerate(cells) if spines[i] == '**kern' and c != '.']
        timed = [i for i in live if 'q' not in cells[i].lower() and length(cells[i]) is not None]
        if timed:
            now = max(clock[i] for i in timed)
        for i in live:
            grace = 'q' in cells[i].lower()
            for token in cells[i].split():
                p = pitch(token) if 'r' not in token else None
                if p is None:
                    continue
                if grace:
                    bars[-1].small.append(p)
                    continue
                d = length(token) or length(cells[i])
                key = (staff[i], p)
                if ('_' in token or ']' in token) and key in held:
                    b, k = held[key]
                    bars[b][k] = bars[b][k]._replace(dur=bars[b][k].dur+float(d))
                else:
                    bars[-1].append(bench.Note(float(now-start), float(d), p, (staff[i], str(i)), (0, str(staff[i]))))
                    held[key] = (len(bars)-1, len(bars[-1])-1)
                if not ('[' in token or '_' in token):
                    held.pop(key, None)
        for i in timed:
            clock[i] = now+length(cells[i])
        for i in range(len(clock)):                # null tokens wait in place
            clock[i] = max(clock[i], now) if spines[i] == '**kern' else now
    if not bars[-1] and not bars[-1].small:
        bars.pop()
    else:
        lengths.append(float(max(clock)-start))
    return clean(bars), lengths


def clean(bars):
    out = []
    for bar in bars:
        d = {}
        for n in bar:
            k = (round(n.on*48), n.pitch)
            if k not in d or d[k].dur < n.dur:
                d[k] = n
        out.append(bench.Bar(sorted(d.values())))
        out[-1].small = bar.small
    return out


def crosscheck(path):
    """The same file through Verovio's own Humdrum reader. Tests our parser, adds no editorial vote."""
    import verovio
    verovio.enableLog(verovio.LOG_OFF)
    tk = verovio.toolkit()
    tk.setInputFrom('humdrum')
    assert tk.loadData(Path(path).read_text(encoding='utf-8-sig'))
    out = Path(path).with_suffix('.mid')
    tk.renderToMIDIFile(str(out))
    ours, L = read_kern(path)
    a = Counter((round(n.on, 2), n.pitch) for _, n in bench.join(ours, L, 0, len(ours)))
    m, ML = bench.read_midi(out)
    b = Counter((round(n.on, 2), n.pitch) for _, n in bench.join(m, ML, 0, len(m)))
    return a.total(), b.total(), (a & b).total()


if __name__ == '__main__':
    old = bench.load(ROOT/'Saved/Omr/work/refs/op25no5.xml')
    E = {}
    for f in sorted((BASE/'op25no5').glob('*.krn')):
        E[f.stem] = read_kern(f)
        print(f.stem, len(E[f.stem][0]), Counter(E[f.stem][1]).most_common(4), 'crosscheck', crosscheck(f))
    print('legacy', len(old[0]), Counter(old[1]).most_common(4))
    names = list(E)
    for a, b in [('legacy', n) for n in names]+[(names[0], names[1])]:
        c, why, _ = bench.compare(old if a == 'legacy' else E[a], E[b])
        print(a, b, bench.line('', c), c['exact'], c['bars'], dict(why))
