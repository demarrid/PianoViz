"""K-best evaluator audit on final retained events. Never used by production ranking."""
import argparse,json
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from collections import Counter
from pathlib import Path
import numpy as np
import exact_bars,census,bench,clock,yardstick

EDITION={
'op25no5': {'45','48','56','84','92'},'s139_3':{'17','27','55'},
's139_4':{'140','112','113','114'},'s139_5':{'26','37','59','110'},
's139_10':{'2','5','7','28','29','169','171','173'},'s141no6':{'116'},
'ol:5026077':{'6.0'},'ol:5077917':{'6.0','9.0','12.0'},
'ol:5986599':{'4.5','5.0','12.3'},'ol:6001354':{'14.0'},'ol:6505088':{'5.3','14.1'}
}

def variant(events,path,tied,small):
    rows={}
    for e,p in zip(sorted(events,key=lambda e:e.x),path['events']):
        if p['skipped']:continue
        for h in e.heads:
            if id(h) in tied:continue
            n=bench.Note(p['on']/clock.Q,p['duration']/clock.Q,h.midi,
                         (p['staff'],str(p['voice'])),(0,str(p['staff'])))
            key=round(n.on*48),n.pitch
            if key not in rows or rows[key].dur<n.dur:rows[key]=n
    out=bench.Bar(sorted(rows.values()));out.small=small
    return out

def exact(ref,hyp,L):
    C,_,_=bench.compare(([ref],[L]),([hyp],[L]),aligned=[(0,1,0,1)])
    return bool(C['exact'])

def audit(path,k=5,beam=120,max_offers=200000,only_failed=False):
    R=exact_bars.R;reading=R.evidence.load(path);name=reading['name'];info=reading['info']
    tied={id(z.head) for _,z,_ in info['ties']}
    where=[(p,i,j) for p,page in enumerate(info['pages']) for i,sy in enumerate(page.systems) for j in range(len(sy.bars)-1)]
    alternatives=yardstick.expanded_bars(reading);rows=[]
    for label,ref,hyp,first,_ in census.groups_of(reading,True):
        _,_,per=yardstick.compare(ref,hyp,alternatives[first:first+len(hyp[0])],name=='op25no5')
        seen=set()
        for i,a,j,b,n,m,pitch,strict in per:
            seen.update(range(i,i+a))
            if a!=1 or b!=1:
                for q in range(i,i+a):rows.append(dict(score=name,bar=f'{label}{q}',label='unalignable'))
                continue
            if not ref[0][i]:rows.append(dict(score=name,bar=f'{label}{i}',label='silent'));continue
            tag=f'{label}{i}'; baseline=n==m==strict
            if only_failed and baseline:continue
            idx=first+j;events=info['events'][idx]
            page,sy,bar=where[idx];sp=info['pages'][page].systems[sy].staves[0].space
            search=clock.decode_alternatives(events,round(hyp[1][j]*clock.Q),sp,k=k,beam=beam,max_offers=max_offers)
            supported=not any(e.shake for e in events)
            hits=[exact(ref[0][i],variant(events,p,tied,hyp[0][j].small),ref[1][i]) for p in search['paths']] if supported else []
            conf=[float(h.conf) for e in events for h in e.heads]
            rows.append(dict(score=name,bar=tag,label='edition_ambiguous' if tag in EDITION.get(name,set()) or info.get('habits',{}).get(idx,{}).get('kind')=='paired visible octave free span' else 'reference_agreement',
                             exact=baseline,n=len(events),heads=len(conf),cost=float(info['cost'][idx]),margin=search.get('margin'),
                             minimum_conf=min(conf,default=1.),mean_conf=float(np.mean(conf)) if conf else 1.,
                             weak=sum(v<.5 for v in conf),stats=search['stats'],variant_supported=supported,
                             exact_in_paths=hits,path_costs=[p['cost'] for p in search['paths']]))
        for i in set(range(len(ref[0])))-seen:
            rows.append(dict(score=name,bar=f'{label}{i}',label='unalignable' if ref[0][i] else 'silent'))
    return rows

def summary(rows):
    eligible=[r for r in rows if r['label']=='reference_agreement']
    failed=[r for r in eligible if not r['exact'] and r['variant_supported']]
    timings=[r['stats'].get('search_seconds',0.) for r in eligible]
    return dict(labels=dict(Counter(r['label'] for r in rows)),eligible=len(eligible),failed=len(failed),
                failed_k1=sum(any(r['exact_in_paths'][:1]) for r in failed),
                failed_k3=sum(any(r['exact_in_paths'][:3]) for r in failed),
                failed_k5=sum(any(r['exact_in_paths'][:5]) for r in failed),
                exact_diagnostic_k1=sum(bool(r['exact_in_paths'] and r['exact_in_paths'][0]) for r in eligible),
                truncated=sum(bool(r['stats'].get('truncated')) for r in eligible),
                work_limit_hit=sum(bool(r['stats'].get('work_limit_hit')) for r in eligible),
                ordinary_pruning=sum(bool(r['stats'].get('ordinary_pruning')) for r in eligible),
                invalid_limit=sum(bool(r['stats'].get('invalid_limit')) for r in eligible),
                time_seconds=sum(timings),time_quantiles=[float(v) for v in np.percentile(timings,[50,95,99])] if timings else [],
                peak_nodes=max((r['stats'].get('peak_nodes',0) for r in eligible),default=0),
                peak_offers=max((r['stats'].get('offers',0) for r in eligible),default=0))

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('folder',type=Path);ap.add_argument('--set',choices=('learn','held','all'),default='learn')
    ap.add_argument('--workers',type=int,default=2);ap.add_argument('--only-failed',action='store_true')
    ap.add_argument('--k',type=int,default=5);ap.add_argument('--beam',type=int,default=120);ap.add_argument('--max-offers',type=int,default=200000)
    args=ap.parse_args()
    run=json.loads((args.folder/'run.json').read_text())
    setup=Path(run['reader']),run['data'],True
    files=sorted(args.folder.glob('*.pkl'));names=[p.stem.replace('ol_','ol:',1) for p in files]
    held=census.held_out(names)
    files=[p for p,n in zip(files,names) if args.set=='all' or (n in held)==(args.set=='held')]
    rows=[]
    with ProcessPoolExecutor(args.workers,initializer=exact_bars.prepare,initargs=setup) as pool:
        for p,rr in zip(files,pool.map(partial(audit,k=args.k,beam=args.beam,max_offers=args.max_offers,only_failed=args.only_failed),files)):
            rows.extend(rr);print(p.stem,len(rr),flush=True)
    sums=summary(rows);print(json.dumps(sums,indent=2))
    out=dict(schema='nbest-audit-2',scope=args.set,parameters=dict(k=args.k,beam=args.beam,max_offers=args.max_offers,only_failed=args.only_failed),
             limitations='Final retained event re-search, frozen tie/grace, no tremolo path scoring. Reference agreement is noisy; known edition disagreements separate.',summary=sums,rows=rows)
    (args.folder/f'nbest-audit-{args.set}.json').write_text(json.dumps(out,allow_nan=False),encoding='utf8')

if __name__=='__main__':main()
