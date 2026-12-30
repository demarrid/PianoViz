"""Optional pickup inference, using only reader XML geometry and printed durations."""
import xml.etree.ElementTree as ET
import numpy as np
import json
from rhythm import VALUES
from read_score import DIV

def infer(doc):
    ms=doc.findall('part/measure')
    if len(ms)<3: return
    m=ms[0]
    def left(measure):
        return min((float(n.get('default-x')) for n in measure.findall('note')),default=None)
    # Compare opening attack span to the typical bar across this page.
    gaps=[]
    for a,b in zip(ms,ms[1:]):
        if b.find('print') is None and None not in (left(a),left(b)):
            gaps.append(left(b)-left(a))
    if len(gaps)<3 or ms[1].find('print') is not None or None in (left(m),left(ms[1])): return
    if not 0<left(ms[1])-left(m)<np.median(gaps)*.6: return
    meter=4*int(m.findtext('attributes/time/beats'))/int(m.findtext('attributes/time/beat-type'))
    cursor=at=0
    ends=[]
    edits=[]
    for c in m:
        d=int(c.findtext('duration') or 0)
        if c.tag=='backup': cursor-=d
        if c.tag=='forward': cursor+=d
        if c.tag!='note': continue
        if c.find('grace') is not None or c.findtext('type') not in VALUES: return
        if c.find('chord') is None:
            at=cursor
            cursor+=d
        printed=round(DIV*VALUES[c.findtext('type')]*(2-.5**len(c.findall('dot'))))
        ends.append(at+printed)
        edits.append((c,at,printed))
    if not edits or edits[0][1]!=0: return
    end=max(ends)
    if end>meter*DIV/2: return
    # Gaps might be rests. Require continuous written occupancy from beat zero.
    reach=0
    for _,at,d in edits:
        if at>reach: return
        reach=max(reach,at+d)
    if any(int(c.findtext('duration'))!=d for c,at,d in edits) and len(set(at for _,at,d in edits))>1: return
    if len(set(at for _,at,d in edits))==1 and len(set(ends))!=1: return
    if len(set(at for _,at,d in edits))==1 and any(c.tag=='backup' for c in m): return
    if m[-1].tag=='forward': m.remove(m[-1])
    for c,_,d in edits: c.find('duration').text=str(d)
    m.set('implicit','yes')
    return end/DIV

def apply(folder):
    f=folder/'001.musicxml'
    doc=ET.parse(f)
    length=infer(doc)
    if length is not None:
        doc.write(f,encoding='utf-8',xml_declaration=True)
        path=f.with_suffix('.json')
        meta=json.loads(path.read_text())
        for h in meta[0]:
            h['dur']=min(h['dur'],length-h['on'])
        path.write_text(json.dumps(meta))
    return length

if __name__=='__main__':
    from printed import printed,flat,absolute,ids
    from pulse import source,target,dev,pieces,bench
    import tempfile,shutil
    from pathlib import Path
    for n in dev+pieces+list(map(str,ids)):
        folder=source(n) if n in dev else target(n)
        with tempfile.TemporaryDirectory() as tmp:
            tmp=Path(tmp)
            for ext in ['musicxml','json']:
                shutil.copy(folder/('001.'+ext),tmp)
            l=apply(tmp)
            if l:
                ref=printed(n)
                files=sorted(folder.glob('*.musicxml'))
                a,b=flat(ref),flat(bench.load([tmp/files[0].name]+files[1:]))
                print(n,l,ref[1][0],round(200*absolute(a,b)/(len(a)+len(b)),2))
