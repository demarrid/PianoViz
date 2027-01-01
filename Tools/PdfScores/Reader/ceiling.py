"""Evaluator-only upper bounds from matched observed heads; not a reader or training rule.

Run after round-two census on frozen readings. Only failed one-to-one, non-silent bars
are eligible; edition differences and ambiguous head correspondences remain untreated.
No notes, reference data, or corrected scores are written.
"""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import json
from pathlib import Path

import bench
import census
import exact_bars


def key(on, pitch):
    return round(on * 48), pitch


def unique(rows, field):
    grouped = defaultdict(list)
    for r in rows:
        grouped[(round(r['on']*48), r[field])].append(r)
    return {k: g[0] for k,g in grouped.items() if len(g) == 1}


def ideal_heads(written, heads, ref, mode):
    """Modify only observed head positions' attack status or pitch where a unique reference matches."""
    attacks = {key(n.on,n.pitch): n for n in written}
    if ref is not None:
        ref = [r for r in ref if not r['rest'] and not r['small']]
        if mode in ('ties','combined'):
            R, H = unique(ref,'midi'), unique(heads,'midi')
            for k in R.keys() & H.keys():
                r, h = R[k], H[k]
                if r['stop'] and not h['stop']:
                    attacks.pop(k,None)
                elif not r['stop'] and h['stop'] and k not in attacks:
                    attacks[k] = bench.Note(h['on'], h['dur'], h['midi'], (h['staff'], h['voice']), (0,h['staff']))
        if mode in ('signs','combined'):
            R, H = unique(ref,'step'), unique(heads,'step')
            for k in R.keys() & H.keys():
                r,h=R[k],H[k]
                old=key(h['on'],h['midi'])
                new=key(h['on'],r['midi'])
                if old in attacks and old != new and new not in attacks:
                    attacks[new]=attacks.pop(old)._replace(pitch=r['midi'])
    out=bench.Bar(sorted(attacks.values()))
    out.small=getattr(written,'small',())
    return out


def ideal_time(reference, written):
    """Optimistic onset oracle: assign same-pitch observed attacks in chronological order.
    No change to pitch or attack count, and no new events. It includes timing errors
    beyond meter alone (voice allocation, rests, flags, dots, tuplets)."""
    pairs=bench.pair(list(enumerate(reference)),list(enumerate(written)),float('inf'))
    out=bench.Bar(written)
    out.small=getattr(written,'small',())
    for i,j in pairs:
        out[j]=out[j]._replace(on=reference[i].on)
    return out


def recover(ref, hyp):
    C, _, _ = bench.compare(([ref],[1]), ([hyp],[1]), aligned=[(0,1,0,1)])
    return bool(C['exact'])


def examine(path, failed):
    from clock import Q
    reading=exact_bars.R.evidence.load(path)
    info=reading['info']; name=reading['name']; out=Counter()
    tied={id(z.head) for _,z,_ in info['ties']}
    for label,ref,hyp,first,spelling in census.groups_of(reading, True):
        for i,bar in enumerate(ref[0]):
            f=failed.get((name,f'{label}{i}'))
            if not f or f['read'] is None or 'bar lines' in f['kinds'] or not bar:
                continue
            j=f['read']-first
            if not 0<=j<len(hyp[0]):
                continue
            written=hyp[0][j]
            heads=census.heads_of(info['events'][first+j],tied,Q)
            written_ref=spelling[i] if spelling is not None and i<len(spelling) else None
            out['eligible']+=1
            for mode in ('ties','signs','timing','combined'):
                changed=ideal_heads(written,heads,written_ref,mode)
                if mode in ('timing','combined'):
                    changed=ideal_time(bar,changed)
                if recover(bar,changed):
                    out[mode]+=1
    return name,out


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('folder',type=Path)
    ap.add_argument('--workers',type=int,default=4)
    args=ap.parse_args()
    data=json.loads((args.folder/'census-round2.json').read_text())
    failed={(r['score'],r['bar']):r for r in data['rows']}
    run=json.loads((args.folder/'run.json').read_text())
    setup=Path(run['reader']),run['data'],True
    held=census.held_out(data['scores'],True)
    with ProcessPoolExecutor(args.workers,initializer=exact_bars.prepare,initargs=setup) as pool:
        by=dict(pool.map(partial(examine,failed=failed),sorted(args.folder.glob('*.pkl'))))
    for split in ('all','learn','held'):
        scores=[v for n,v in by.items() if split=='all' or (n in held)==(split=='held')]
        print(split,len(scores),dict(sum(scores,Counter())))
    (args.folder/'ceiling-round2.json').write_text(json.dumps(by,indent=2))

if __name__=='__main__':
    main()
