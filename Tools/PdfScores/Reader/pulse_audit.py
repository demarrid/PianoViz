"""Audit without changing bench.py or trimming any difficult bars."""
from pulse import *
from regress import out
import xml.etree.ElementTree as ET
from itertools import groupby
from collections import deque

def absolute(a,b,tol=bench.TIGHT):
    # Earliest admissible match is maximum cardinality for fixed tolerance.
    by=defaultdict(deque)
    for t,p in sorted(b):
        by[p].append(t)
    hits=0
    for t,p in sorted(a):
        q=by[p]
        while q and q[0]<t-tol-1e-9: q.popleft()
        if q and q[0]<=t+tol+1e-9:
            hits+=1
            q.popleft()
    return hits

def flat(score):
    return [(h.on,h.pitch) for _,h in bench.join(*score,0,len(score[0]))]

def audit(n,folder,ref=None,ue=None):
    files=sorted(folder.glob('*.musicxml'))
    r=ref or truth(n)
    h=bench.load(files)
    if ue:
        written=bench.load(ue)[0]
        assert len(written)<=len(h[1])
        h=(written+[bench.Bar() for _ in range(len(h[1])-len(written))],h[1])
    C,why,per=bench.compare(r,h,n=='op25no5')
    R,L=r
    H,M=h
    A,B=flat(r),flat(h)
    u,v=np.cumsum([0]+L),np.cumsum([0]+M)
    status=['unaligned']*len(R)
    counts=[None]*len(R)
    good=set()
    delta=[]
    links={}
    only=Counter()
    onset=0
    for i,a,j,b,nr,nh,p,s in per:
        delta.append([i,j,round(float(v[j]-u[i]),5)])
        if a!=1 or b!=1:
            status[i:i+a]=['segmentation']*a
            continue
        links[j]=i
        counts[i]=max(nr,nh)-s
        onset+=absolute([(x.on,0) for x in R[i]],[(x.on,0) for x in H[j]])
        if not counts[i]:
            status[i]='exact'
            good.add(j)
            continue
        if p==nr==nh:
            status[i]='onset'
        elif p==nh: status[i]='missing'
        elif p==nr: status[i]='extra'
        else:
            d=Counter(z.pitch for z in R[i])-Counter(z.pitch for z in H[j])
            e=Counter(z.pitch for z in H[j])-Counter(z.pitch for z in R[i])
            diff=abs(next(iter(d))-next(iter(e))) if d.total()==e.total()==1 else None
            status[i]={1:'semitone',12:'octave'}.get(diff,'pitch/mixed')
        if p==s or p==nr==nh: only[status[i]]+=1
    assert status.count('exact')==C['exact']
    units=defaultdict(list)
    j=0
    for pg,file in enumerate(files,1):
        system=0
        for m in ET.parse(file).findall('part/measure'):
            system+=int(m.find('print') is not None)
            units[pg,system].append(j)
            j+=1
    pages=[all(set(js)<=good for (p,_),js in units.items() if p==pg) for pg in range(1,len(files)+1)]
    choices=folder/'choices.json'
    calibration=[]
    if choices.exists():
        for key,(_,confidence) in json.loads(choices.read_text()).items():
            calibration.append([confidence,int(int(key) in good)])
    hist=Counter('structural' if k is None else str(min(k,3)) for k in counts)
    runs=[len(list(g)) for flag,g in groupby(s=='exact' for s in status) if flag]
    stats=dict(ref=sum(L),read=sum(M),absolute=200*absolute(A,B)/(len(A)+len(B)),
        boundary=200*absolute(zip(u[1:],np.zeros(len(L))),zip(v[1:],np.zeros(len(M))))/(len(L)+len(M)),
        onset_recall=100*onset/len(A),peak=max(abs(d) for i,j,d in delta),counts=hist,cause=Counter(status),
        single_family=only,runs=max(runs,default=0),systems=[sum(set(js)<=good for js in units.values()),len(units)],
        pages=[sum(pages),len(pages)],voice=100*C['voice_ok']/max(1,C['voice_pairs']))
    print(bench.line(n,C),json.dumps(stats,default=float),flush=True)
    return C,dict(stats=stats,historical=C,errors=counts,primary=status,drift=delta,calibration=calibration,links=links)

def report(names,label):
    work.mkdir(exist_ok=True)
    for f in [source,target]:
        data={}
        total=Counter()
        print(bench.HEAD)
        for n in names:
            c,data[n]=audit(n,f(n))
            total.update(c)
        print(bench.line('ALL '+f.__name__,total))
        (work/(label+f.__name__+'.json')).write_text(json.dumps(data,indent=1))
    if names==pieces:
        for mode in ['consensus','pulse']:
            total=Counter()
            for n in pieces:
                path=out/f'{mode}-{n}.notes'
                c=bench.compare(truth(n),bench.load(path),n=='op25no5')[0]
                print(bench.line(n+' '+mode,c))
                total.update(c)
            print(bench.line('UE '+mode,total))

if __name__=='__main__':
    from corpus import ids
    if 'detail' in sys.argv:
        from printed import printed
        for label,names in [('UE',pieces),('printed',[str(k) for k in ids])]:
            data={}
            for n in names:
                _,data[n]=audit(n,target(n),printed(n),out/f'pulse-{n}.notes' if label=='UE' else None)
            (work/(label+'target.json')).write_text(json.dumps(data,indent=1))
        sys.exit()
    for label in sys.argv[1:]:
        report(pieces if label=='five' else [str(k) for k,s in ids.items() if s==label],label)
