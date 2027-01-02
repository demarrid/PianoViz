"""Evaluator-only missing-head triage against existing printed source crops.
A reference mismatch is not proof that the ink is missing. Approximate
reference-to-page position restricts a search; no guessed note reaches reader.
"""
from collections import Counter
from pathlib import Path
import argparse,json
import math
import exact_bars,census
from pitch import CLEF

def area(row,ref,reading):
    info=reading['info'];p=info['pages'][row['page']]
    sy=p.systems[row['system']];left,right=sy.bars[row['place']:row['place']+2]
    staff=min(ref.get('staff',0),len(sy.staves)-1); st=sy.staves[staff]
    heads=census.heads_of(info['events'][row['read']],set(),__import__('clock').Q)
    spots=[(h['on'],h['x']) for h in heads]
    at=[x for on,x in spots if abs(on-ref['on'])<.05]
    before=[x for on,x in spots if on<ref['on']]
    after=[x for on,x in spots if on>ref['on']]
    lo,hi=(min(at)-1.6*st.space,max(at)+1.6*st.space) if at else (max(before,default=left),min(after,default=right))
    lo,hi=max(left,lo),min(right,hi)
    same=[h for h in heads if h['staff']==staff]
    keys=set((h['clef'],h['shift']) for h in same if h['clef'] in CLEF) or {('G2' if staff==0 else 'F4',0)}
    if lo>hi or 'step' not in ref:
        return None
    pos={ref['step']-7*shift-CLEF[clef] for clef,shift in keys}
    return p,st,lo,hi,pos,heads

def inspect(row,ref,reading,trace):
    q=area(row,ref,reading)
    if q is None:
        return dict(category='uncertain alignment')
    page,st,lo,hi,positions,heads=q
    gray=__import__('pdfpages').picture(Path(reading['pngs'][row['page']]))
    zoom=page.width/gray.shape[1]
    def dist(d):
        x,y=(d['box'][0]+d['box'][2])/2*zoom,(d['box'][1]+d['box'][3])/2*zoom
        dx=max(lo-x,x-hi,0)/st.space
        dy=min(abs(st.pos(x,y)-p) for p in positions)/2
        return math.hypot(dx,dy)
    accepted=[]; raw=[]
    for variant, result in trace.items():
        for scale, item in enumerate(result['trace']):
            for type_, target in (('accepted',accepted),('raw',raw)):
                target.extend(dict(d,scale=scale,variant=variant,distance=dist(d)) for d in item[type_] if 'box' in d)
    nearby=[d for d in raw if d['distance']<.55 and d.get('cls','').startswith('note_')]
    nearest=sorted(raw,key=lambda d:d['distance'])[:4]
    if nearby:
        category='nearby suppressed head hypothesis'
    elif nearest and nearest[0]['distance']<.55:
        category='nearby suppressed other-class hypothesis'
    elif any(d['distance']<.55 and d.get('cls','').startswith('note_') for d in accepted):
        category='nearby fresh accepted head; geometry/edition unresolved'
    else:
        category='not represented in bounded collision windows'
    return dict(category=category,nearest=nearest,matching=sorted(nearby,key=lambda d:(d['distance'],-d['score']))[:4])

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('folder',type=Path);ap.add_argument('trace',type=Path);ap.add_argument('out',type=Path)
    args=ap.parse_args()
    run=json.loads((args.folder/'run.json').read_text())
    exact_bars.prepare(Path(run['reader']),Path(run['data']),True)
    import evidence,clockread
    data=json.loads((args.folder/'census-round2.json').read_text())
    held=census.held_out(data['scores'])
    records=[];summary=Counter()
    current=None;reading=None
    for r in data['rows']:
        if not r['kinds'].get('not a head'):
            continue
        for item in r['found']:
            if item['kind']!='not a head':
                continue
            if r['read'] is None or item['ref'] is None:
                category=dict(category='unaligned')
            else:
                if current!=r['score']:
                    current=r['score'];reading=evidence.load(args.folder/(current.replace(':','_')+'.pkl'))
                p=Path(reading['pngs'][r['page']])
                t=args.trace/clockread.cached(p).relative_to(clockread.CACHE).with_suffix('.json')
                category=inspect(r,item['ref'],reading,json.loads(t.read_text())) if t.exists() and current not in held else dict(category='not fresh traced (including protected)')
            summary[category['category']]+=1
            records.append(dict(score=r['score'],bar=r['bar'],page=r.get('page'),read=r['read'],**category))
    args.out.write_text(json.dumps(dict(schema='missing-head-triage-1',counts=summary,records=records),indent=2,default=lambda x:x.item()))
    print(dict(summary))
if __name__=='__main__':
    main()

