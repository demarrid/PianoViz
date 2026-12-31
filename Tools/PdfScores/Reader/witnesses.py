"""Judge a reading of the historical works against every edition there is, and say what each comparison can prove.

  python witnesses.py [joint|clock ...]

No reference is preferred. A bar counts as
  agrees with all        equal to every witness that has it
  editions differ        the witnesses contradict each other here, and the reading equals one of them
  editions differ, other the witnesses contradict each other and the reading equals none
  against all            two or more witnesses agree and the reading differs: probably a reading error
  single witness         only one witness has the bar. A difference here proves nothing about the print
Listening verdicts on the original evidence are printed apart and never converted into a score."""
import json, sys
from collections import Counter, defaultdict
from pathlib import Path
import bench, editions
from edition_review import ids, midi_grid, base as MUTOPIA
from experiments import reference

ROOT = Path(__file__).resolve().parents[3]
WORKS = 'op25no5 op13no8 s141no6 s144no3 s541no3'.split()
KINDS = ['agrees with all', 'editions differ', 'editions differ, other', 'against all', 'single witness equal', 'single witness different']


def exact(a, b):
    """{bar of a: (bar of b, equal)} for bars that align one to one."""
    rows = bench.compare(a, b)[2]
    return {i: (j, x == y == hits) for i, p, j, q, x, y, _, hits in rows if p == q == 1}


def witnesses(work):
    """{name: [(first legacy bar, bars, lengths)]} besides the legacy reference."""
    if work == 'op25no5':
        return {f.stem: [(0, None, *editions.read_kern(f))] for f in sorted((editions.BASE/work).glob('*.krn'))}
    if work == 'op13no8':
        out, first = [], 0
        for m, k in enumerate(ids, 1):
            n = len(bench.load(ROOT/f'Saved/Omr/work/refs/op13no8_{m}.xml')[0])
            out.append((first, n, *midi_grid(k)))
            first += n
        return {'mutopia': out}
    return {}


def judge(work, reading):
    """Per legacy bar: what the witnesses say about each other and about the reading."""
    ref = reference(work)
    n = len(ref[0])
    read = exact(ref, reading)
    others = {}
    for name, parts in witnesses(work).items():
        says = {}
        for first, count, bars, L in parts:
            part = (ref[0][first:first+(count or n)], ref[1][first:first+(count or n)])
            to_ref = exact(part, (bars, L))
            # the reading against this witness, joined through its own alignment
            H = [read[i][0] for i in range(first, first+len(part[0])) if i in read]
            if not H:
                continue
            lo, hi = min(H), max(H)+1
            direct = exact((bars, L), (reading[0][lo:hi], reading[1][lo:hi]))
            for i, (k, same) in to_ref.items():
                if first+i in read and k in direct:
                    if direct[k][0]+lo == read[first+i][0]:
                        says[first+i] = (same, direct[k][1])
        others[name] = says
    kinds = []
    for i in range(n):
        if i not in read:
            kinds.append('not aligned')
            continue
        mine = read[i][1]
        votes = [s[i] for s in others.values() if i in s]
        if not votes:
            kinds.append('single witness equal' if mine else 'single witness different')
        elif mine and all(b for _, b in votes):
            kinds.append('agrees with all')
        elif mine or any(b for _, b in votes):
            kinds.append('editions differ')
        elif all(a for a, _ in votes):
            kinds.append('against all')
        else:
            kinds.append('editions differ, other')
    return kinds, read


def load(work, kind):
    f = ROOT/f'Saved/Omr/regression/{kind}-{work}.notes'
    return bench.load(f)


if __name__ == '__main__':
    review = json.loads(Path(__file__).with_name('historical_review.json').read_text())['reviews']
    keep = {}
    for kind in sys.argv[1:] or ['joint', 'clock']:
        total = Counter()
        print('\n'+kind)
        for w in WORKS:
            kinds, read = judge(w, load(w, kind))
            keep[kind, w] = kinds
            c = Counter(kinds)
            total.update(c)
            print(f'  {w:9}{len(kinds):5} bars ', ', '.join(f'{k} {c[k]}' for k in [*KINDS, 'not aligned'] if c[k]))
        n = sum(total.values())
        two = sum(total[k] for k in KINDS[:4])
        print(f'  ALL      {n:5} bars ', ', '.join(f'{k} {total[k]}' for k in [*KINDS, 'not aligned'] if total[k]))
        print(f'  two or more witnesses for {two} of {n} bars. Of those: equal to at least one {total[KINDS[0]]+total[KINDS[1]]}, against all {total[KINDS[3]]}, unresolved {total[KINDS[2]]}')
        print(f'  equal to at least one witness: {sum(total[k] for k in (KINDS[0], KINDS[1], KINDS[4]))} of {n}')
    print('\nListening ledger (verdicts are about the original evidence)')
    for r in review:
        print(f"  {r['example']:2} {r['work']:8} bar {r['reference_bar']:3} {r['discrepancy']:13}{r['verdict']:13}",
              ' | '.join(f"{k}: {keep[k, r['work']][r['reference_bar']-1]}" for k in dict.fromkeys(k for k, _ in keep)))
    (ROOT/'Saved/Omr/clock/witnesses.json').write_text(json.dumps({f'{k} {w}': v for (k, w), v in keep.items()}))
