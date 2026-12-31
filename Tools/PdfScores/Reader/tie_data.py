"""Labelled tie candidates from real scans: which curve really holds which pair of heads.

Truth is the transcription's own tie marks. A candidate counts as a tie when the second head falls on a printed
continuation of the same pitch at the same moment."""
import sys, time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import xml.etree.ElementTree as ET
import numpy as np
import clockread as R
import bench, clock, curves


def tie_truth(path):
    """Per bar {(48ths, pitch): is a continuation}, all printed heads."""
    out = []
    root = ET.parse(path).getroot()
    div = 1.
    for m in root.find('part').findall('measure'):
        t = on = 0.
        bar = {}
        for c in m:
            if c.tag == 'attributes':
                div = float(c.findtext('divisions') or div)
            elif c.tag == 'backup':
                t = max(0., t-float(c.findtext('duration'))/div)
            elif c.tag == 'forward':
                t += float(c.findtext('duration'))/div
            elif c.tag == 'note' and c.find('grace') is None and c.find('cue') is None:
                d = float(c.findtext('duration') or 0)/div
                if c.find('chord') is None:
                    on = t
                    t += d
                p = c.find('pitch')
                if p is None:
                    continue
                key = bench.STEP[p.findtext('step').strip()]+12*(int(p.findtext('octave'))+1)+round(float(p.findtext('alter') or 0))
                kinds = {x.get('type') for x in c.findall('tie')+c.findall('notations/tied')}
                k = (round(on*48), key)
                bar[k] = bar.get(k, False) or 'stop' in kinds
        out.append(bar)
    return out


def rows(song):
    pngs = R.sources('ol:'+song)
    if not all(R.cached(p).exists() for p in pngs):
        return []
    truth = [tie_truth(p.with_suffix('.musicxml')) for p in pngs]
    lengths = [l for _, l in R.song_truth(song)]
    data = [R.page_of(p, R.cached(p)) for p in pngs]
    pages = [d[0] for d in data]
    R.name_all(pages)
    out = []
    for q, ((p, tokens, ends), bars, L) in enumerate(zip(data, truth, lengths)):
        if sum(len(sy.bars)-1 for sy in p.systems) != len(bars) or min(L, default=0) <= 0:
            continue
        ev = clock.events(p, tokens)
        evs = []
        n = 0
        for i, sy in enumerate(p.systems):
            for j in range(len(sy.bars)-1):
                e = ev.get((i, j), [])
                if e:
                    clock.decode(e, round(L[n]*clock.Q), sy.staves[0].space)
                evs.append([x for x in e if not x.skipped])
                n += 1
        held, arcs, spaces, edges = curves.gather([p], [ends], L, evs)
        where = {}
        for h in held:
            at = round((h.at-sum(L[:h.bar]))*48)
            for d in (0, 1, -1):
                v = bars[h.bar].get((at+d, h.head.midi))
                if v is not None:
                    where[id(h)] = v
                    break
        for f, c, a, z in curves.candidates(held, arcs, spaces, edges):
            if id(z) in where and id(a) in where:
                out.append((int(song), q, c, id(z), where[id(z)], f))
        out.append((int(song), q, -1, 0, sum(v for b in bars for v in b.values()), None))
    return out


if __name__ == '__main__':
    t = time.monotonic()
    names = list(R.olimpic_songs())
    with ProcessPoolExecutor(5) as pool:
        data = [r for x in pool.map(rows, names) for r in x]
    X = [r for r in data if r[2] >= 0]
    print('candidates', len(X), 'ties among them', sum(r[4] for r in X), 'distinct ends', len({(r[0], r[1], r[3]) for r in X if r[4]}),
          'printed ties', sum(r[4] for r in data if r[2] < 0), round(time.monotonic()-t))
    R.evidence.save(R.ROOT/'Saved/Omr/clock/tuning/ties.pkl', data)
