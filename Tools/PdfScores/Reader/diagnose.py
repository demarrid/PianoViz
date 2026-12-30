"""Trace coverage, stage loss and parser parity without changing decoding."""
from experiments import *
import hashlib
import cv2
from layout import Ink,find_staves
from collections import Counter
from hybrid import candidates, matches


def cache(n):
    path = Path('C:/Real/Piano/sheets')/(n+'.pdf')
    with path.open('rb') as f:
        return ROOT/'Saved/PdfScores'/(hashlib.file_digest(f,'md5').hexdigest()+'_visual')


def parity(n, mode):
    d = cache(n)
    files = sorted(d.glob('*.musicxml'))
    assert len(files)==int((d/'count.txt').read_text())
    def keys(bars):
        return Counter((i,round(h.on*192),h.pitch) for i,b in enumerate(bars) for h in b)
    bars,_ = bench.load(files)
    ue,_ = bench.load(out/f'{mode}-{n}.notes')
    x,y = keys(bars),keys(ue)
    print('parity',n,len(files),len(bars),len(ue),x.total(),y.total(),(x-y).total(),(y-x).total(),
          'small',sum(len(b.small) for b in bars))
    paired = [(a,b) for xbar,ybar in zip(bars,ue) for i,j in bench.pair(list(enumerate(xbar)),list(enumerate(ybar)),.001) for a,b in [(xbar[i],ybar[j])]]
    print('within .001',len(paired),'durations',sum(abs(a.dur-b.dur)<.001 for a,b in paired))
    print('coverage',n, sum(1 for f in files if any(json.loads(f.with_suffix('.json').read_text()))),len(files))


def inspect(n,p):
    folder = WORK/'omr/pages'/n
    dets = json.loads((folder/f'{p:03}.fused.json').read_text())
    ink = Ink(cv2.imread(str(folder/f'{p:03}.png'),0))
    rows = find_staves(ink,dets)
    bars = json.loads((cache(n)/f'{p:03}.json').read_text())
    heads = [h for bar in bars for h in bar]
    print(n,p,'staff mid, space, grey, width',[(round(s.mid()),round(s.space,1),round(s.grey),round(s.x1-s.x0)) for s in rows])
    print('detected',sum(d['cls'].startswith('note_') and d['conf']>.3 for d in dets),'assigned',len(heads),
          'small',sum(h['grace'] for h in heads),'tied',sum(h['stop'] for h in heads),'shifts',Counter(h['shift'] for h in heads))
    if n=='op13no8':
        print('largest gaps in aligned bars')
        r,_ = reference(n)
        a,_ = bench.load(sorted((directory(n)/'dp').glob('*.musicxml')))
        offset = sum(len(json.loads(f.read_text())) for f in sorted((directory(n)/'dp').glob('*.json'))[:p-1])
        gaps = []
        for i,u,j,v in bench.align(r,a):
            if u==v==1 and offset<=j<offset+len(bars):
                miss = Counter(h.pitch for h in r[i])-Counter(h.pitch for h in a[j])
                gaps.append((miss.total(),i+1,j-offset+1,miss.most_common(4)))
        print(sorted(gaps,reverse=True)[:4])


def oracle(n):
    r,_ = reference(n)
    data = list(candidates(n))
    counts = Counter()
    for i,u,j,v in bench.align(r,[opts[0] for opts,_,_ in data]):
        if u!=1 or v!=1:
            continue
        opts = data[j][0]
        counts['ref']+=len(r[i])
        counts['pitch']+=matches(r[i],opts[0],1e9)
        counts['best']+=max(matches(r[i],o) for o in opts)
        counts['visual']+=matches(r[i],opts[0])
    print('oracle',n,counts)


if __name__=='__main__':
    for n in pieces:
        parity(n,'consensus')
        oracle(n)
    parity('s137','final')
    for n,nums in [('s144no3',[7]),('op13no8',[2,5,6,15]),('s137',[107,108])]:
        for p in nums:
            inspect(n,p)

