"""Compare detector-derived printed repeat/ending locations with aligned reference.
Marks pass is the publication's actual marks.collect without image/OCR, so
ink-only number/repeat evidence is explicitly not measured. No source score
or reference is modified. Use actual MusicXML export for final manual check.
"""
import argparse,json,xml.etree.ElementTree as ET
from pathlib import Path
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import exact_bars,census,bench,severity,yardstick

def ref_marks(paths):
    marks={};offset=0
    for path in paths:
        if path.suffix.lower() not in ('.xml','.musicxml'):
            return None
        root=ET.parse(path).getroot()
        marks.update({offset+i:r for i,r in severity.repeat_marks(root).items()})
        offset+=max((len(p.findall('measure')) for p in root.findall('part')),default=0)
    return marks,offset

def read_marks(reading):
    import marks,clock_score
    out={}
    pp=marks.collect(reading['info'],reading['L'],clock_score.value_of)
    for p in pp:
        for i,b in p.bars.items():
            m=set()
            if b.repeat_start:m.add(('left','repeat','forward'))
            if b.repeat_end:m.add(('right','repeat','backward'))
            for ns,k in b.ending:
                m.add(('left' if k=='start' else 'right','ending',k,','.join(map(str,ns))))
            if m:out[i]=m
    return out

def examine(path):
    R,X=exact_bars.R,exact_bars.X
    reading=R.evidence.load(path);name=reading['name'];out=[]
    actual=read_marks(reading)
    songs=R.songs_of(name[3:]) if name.startswith('ol:') else None
    for gi,(label,ref,hyp,first,_) in enumerate(census.groups_of(reading,True)):
        filenames=[R.OLIMPIC/(songs[gi]+'.musicxml')] if songs is not None else [X.WORK/'refs'/f for f in X.refs[name]]
        a=ref_marks(filenames)
        if a is None or a[1]!=len(ref[0]):
            out.append(dict(group=label,available=False));continue
        b={k-first:v for k,v in actual.items() if first<=k<first+len(hyp[0])}
        result=severity.repeat_diff(a[0],b,bench.align(ref[0],hyp[0]))
        out.append(dict(group=label,available=True,reference=sum(map(len,a[0].values())),read=sum(map(len,b.values())),**result))
    return name,out

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path);p.add_argument('out',type=Path);p.add_argument('--workers',type=int,default=4)
    a=p.parse_args();run=json.loads((a.folder/'run.json').read_text())
    setup=(Path(run['reader']),Path(run['data']),True)
    with ProcessPoolExecutor(a.workers,initializer=exact_bars.prepare,initargs=setup) as pool:
        scores=dict(pool.map(examine,sorted(a.folder.glob('*.pkl'))))
    summary=Counter()
    for score in scores.values():
        for g in score:
            if not g['available']:
                summary['unavailable_groups']+=1;continue
            summary['available_groups']+=1
            for k in ('reference','read','unaligned_reference','unaligned_read'):summary[k]+=g[k]
            summary['potential_mismatched_measures']+=len(g['mismatch'])
    a.out.write_text(json.dumps(dict(schema='repeat-proxy-1',counts=summary,scores=scores),indent=2,default=lambda x:x.item()))
    print(dict(summary))
if __name__=='__main__':main()

