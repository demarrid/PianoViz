"""Evaluator-only candidate recall proxy. Exact interpretation coverage is NOT inferred from pitch bags."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import argparse,json
from pathlib import Path
import exact_bars,census

def max_match(reference,candidates):
    """One observation can satisfy at most one reference attack; maximum bipartite pitch coverage."""
    owners={}
    def assign(i,seen):
        for k,possible in enumerate(candidates):
            if k in seen or reference[i] not in possible:continue
            seen.add(k)
            if k not in owners or assign(owners[k],seen):
                owners[k]=i;return True
        return False
    for i in range(len(reference)):assign(i,set())
    return len(owners)

def audit(path):
    import ambiguity,yardstick
    R=exact_bars.R
    r=R.evidence.load(path)
    info=r['info'];out=Counter()
    lookup=[(p,i,j) for p,page in enumerate(info['pages']) for i,sy in enumerate(page.systems)
            for j in range(len(sy.bars)-1)]
    alt=yardstick.expanded_bars(r)
    for label,ref,hyp,first,_ in census.groups_of(r,True):
        C,why,per=yardstick.compare(ref,hyp,alt[first:first+len(hyp[0])],r['name']=='op25no5')
        seen=set()
        for i,a,j,b,n,m,pitch,strict in per:
            seen.update(range(i,i+a))
            if a!=1 or b!=1:
                out['merged_or_split']+=a;continue
            if not ref[0][i]:
                out['silent']+=1;continue
            if n==m==strict:
                out['exact']+=1;continue
            out['failed_aligned']+=1
            expected=[x.pitch for x in ref[0][i]]
            out['required_attacks']+=len(expected)
            out['selected_pitch_matched']+=pitch
            k=first+j;pg,sy,bar=lookup[k];page=info['pages'][pg]
            observed=[h for e in info['events'][k] for h in e.heads]
            reserves=[h for h in page.reserve if h.system==sy and h.bar==bar]
            groups={}
            for h in observed+reserves:
                key=tuple(h.box)
                groups.setdefault(key,set()).update(ambiguity.candidate_pitches(page,h))
            cov=max_match(expected,list(groups.values()))
            out['candidate_pitch_matched']+=cov
            out['complete_candidate_pitch_bag']+=cov==len(expected)
            out['pitch_bag_missing']+=cov<len(expected)
        out['unaligned']+=sum(bool(ref[0][i]) for i in set(range(len(ref[0])))-seen)
        out['silent_unaligned']+=sum(not ref[0][i] for i in set(range(len(ref[0])))-seen)
    return r['name'],dict(out)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('folder',type=Path);ap.add_argument('--workers',type=int,default=4)
    args=ap.parse_args()
    run=json.loads((args.folder/'run.json').read_text())
    setup=(Path(run['reader']),run['data'],True)
    with ProcessPoolExecutor(args.workers,initializer=exact_bars.prepare,initargs=setup) as pool:
        by=dict(pool.map(audit,sorted(args.folder.glob('*.pkl'))))
    held=census.held_out(by)
    splits={s:dict(sum((Counter(v) for n,v in by.items() if s=='all' or (n in held)==(s=='held')),Counter()))
            for s in ('all','learn','held')}
    out=dict(schema='candidate-recall-1',metric='optically supported pitch bag upper proxy among one-to-one failures; NOT full interpretation recall; possible competing sign hypotheses and edition differences remain',splits=splits,scores=by)
    (args.folder/'candidate-recall.json').write_text(json.dumps(out,indent=2),encoding='utf8')
    print(json.dumps(splits,indent=2))

if __name__=='__main__':main()
