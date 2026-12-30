"""Learn a whole-bar utility over monotone attack lattices and document templates."""
from collections import Counter, defaultdict
import json, hashlib, sys
from pathlib import Path
import numpy as np
import bench
from rhythm import VALUES
from experiments import reference, dev, pieces, directory, ROOT
from read_score import DIV

work = ROOT/'Saved/Omr/pulse'
weights = Path(__file__).with_name('pulse.npz')

def source(n):
    if n in dev:
        return directory(n)/'consensus'
    if n.isdigit():
        return work.parent/'mutopia'/n
    pdf=Path('C:/Real/Piano/sheets')/(n+'.pdf')
    with pdf.open('rb') as f:
        return ROOT/'Saved/PdfScores'/(hashlib.file_digest(f,'md5').hexdigest()+'_visual')

def truth(n):
    return bench.load(source(n).with_suffix('.mid')) if n.isdigit() else reference(n)

def lattice(x,v,L,unit):
    """Shortest path. A horizontal gap can span multiple ticks, including silence."""
    N=round(L*unit)
    m=len(v)
    if N<m or N>128 or abs(N-L*unit)>.001: return
    k=np.arange(N+1)
    diff=k[None,:]-k[:,None]
    d=np.maximum(1,diff)/unit
    anchor=.13*(k%unit!=0)
    cost=np.full(N+1,np.inf)
    cost[0]=0
    back=[]
    for i in range(m):
        z=np.abs(np.log2(d/v[i]))
        step=np.minimum(z,2)+.26*(diff!=1)
        if i<m-1:
            step+=.8*np.minimum(2,np.abs(np.log2(d/x[i])))
        a=cost[:,None]+step
        a[diff<=0]=np.inf
        back.append(a.argmin(0))
        cost=a.min(0)+anchor
    path=[]
    for row in reversed(back):
        N=row[N]
        path.append(N/unit)
    return path[::-1]

def columns(bar,meta):
    by=defaultdict(list)
    for h in meta:
        if not h['grace'] and not h['stop']:
            by[round(h['on']*DIV)].append(h)
    return [by[round(t*DIV)] for t in sorted(set(round(n.on*DIV)/DIV for n in bar))]

def describe(bar,meta,L):
    cols=columns(bar,meta)
    t=np.array(sorted(set(round(n.on*DIV)/DIV for n in bar)))
    x=np.array([np.median([h['x'] for h in c]) for c in cols])
    v=np.array([min(VALUES.get(max(h['values'],key=h['values'].get,default='quarter'),1) for h in c) for c in cols])
    return t,x,v,cols,L

def candidates(info,peers):
    t,x,v,cols,L=info
    m=len(t)
    choices={}
    def add(kind,y):
        if y is None: return
        y=np.rint(np.asarray(y)*DIV)/DIV
        if y[0]>=0 and y[-1]<L and np.all(np.diff(y)>.021):
            choices.setdefault(tuple(y),kind)
    add('base',t)
    if not choices or m<2 or m>96:
        return choices
    gaps=np.maximum(1,np.diff(x))
    spacing=gaps/gaps.mean()*L/m
    add('equal',np.arange(m)*L/m)
    raw=np.r_[0,np.cumsum(v)[:-1]]
    add('values',raw*L/v.sum())
    add('literal',raw)
    add('backfill',raw+L-v.sum())
    for u in (1,2,3,4,5,6,7,8,9,11,12,16):
        if m<=L*u<=2.5*m:
            add('path',lattice(spacing,v,L,u))
            add('snap',np.round(t*u)/u)
    # Union of two independent periodic voices, including unequal subdivisions.
    for a in range(2,m):
        for b in range(max(a,m-a+1),m):
            if a+b-np.gcd(a,b)==m:
                add('union',np.union1d(np.arange(a)/a,np.arange(b)/b)*L)
    for staff in {h['staff'] for c in cols for h in c}:
        indices=[i for i,c in enumerate(cols) if any(h['staff']==staff for h in c)]
        if len(indices)<2 or indices[0]!=0: continue
        dur=[min(VALUES.get(max(h['values'],key=h['values'].get,default='quarter'),1)
                 for h in cols[i] if h['staff']==staff) for i in indices]
        for steps in (np.ones(len(dur)),np.array(dur)):
            add('lane',np.interp(np.arange(m),indices+[m],np.r_[0,np.cumsum(steps)]*L/sum(steps)))
    for p in peers:
        add('repeat',p)
    return choices

def features(info,choices,peers):
    t,x,v,cols,L=info
    m=len(t)
    gaps=np.maximum(1,np.diff(x))
    lanes=defaultdict(dict)
    for i,c in enumerate(cols):
        for h in c:
            slot=max(h['slots'],key=h['slots'].get,default='1')
            lanes[h['staff'],slot][i]=VALUES.get(max(h['values'],key=h['values'].get,default='quarter'),1)
    def metrics(y):
        d=np.diff(np.r_[y,L])
        err=np.abs(np.log2(d/v))
        r=np.abs(np.log2(gaps/gaps.mean()/(d[:-1]/d[:-1].mean()))) if m>1 else np.zeros(1)
        voice=[]
        for lane in lanes.values():
            keys=list(lane)
            voice.extend(abs(y[b]-y[a]-lane[a])<.002 for a,b in zip(keys,keys[1:]))
        return [np.mean(err<.002),err.mean(),err.max(),np.mean(np.abs(err-.585)<.005),
                r.mean(),r.max(),np.mean(voice or [0]),np.std(d)/d.mean(),
                len(set(np.round(d,3)))/m,y[0],d[-1],d.min(),d.max(),
                *[np.mean(abs(y*u-np.rint(y*u))<.002) for u in (1,2,3,4,6,8,12,16)]]
    base=metrics(t)
    for seq,kind in choices.items():
        y=np.array(seq)
        f=metrics(y)
        yield [L,m,m/L,v.sum()/L,np.std(v),sum(map(len,cols))/m,len(lanes),
               np.mean([h['conf'] for c in cols for h in c]),np.mean(abs(t-y)<.002),
               np.mean(abs(t-y)),len(peers),peers[seq]/max(1,peers.total()),
               *[kind==k for k in ('base','equal','values','literal','backfill','path','snap','repeat','lane','union')],
               *base,*f,*(np.subtract(f,base))]

def dataset(folder):
    files=sorted(folder.glob('*.musicxml'))
    bars,lengths=bench.load(files)
    metas=[m for f in files for m in json.loads(f.with_suffix('.json').read_text())]
    info=[describe(a[0],a[1],round(a[2]*DIV)/DIV) for a in zip(bars,metas,lengths,strict=True)]
    peers=defaultdict(Counter)
    for t,x,v,c,L in info:
        peers[len(t),L][tuple(t)]+=1
    for j,(t,x,v,c,L) in enumerate(info):
        if not len(t): continue
        counts=peers[len(t),L].copy()
        counts.subtract([tuple(t)])
        p=Counter(dict((+counts).most_common(5)))
        opts=candidates(info[j],p)
        if opts:
            yield j,t,opts,list(features(info[j],opts,p))

def change(bar,t,seq):
    mapping=dict(zip(t,seq))
    return [h._replace(on=mapping[round(h.on*DIV)/DIV]) for h in bar]

def labels(ref,bar):
    a,b=map(lambda s:list(enumerate(s)),(ref,bar))
    strict=len(bench.pair(a,b,bench.TIGHT))
    loose=len(bench.pair(a,b,bench.LOOSE))
    return [strict/max(1,len(a)),loose/max(1,len(a)),int(strict==len(a)==len(b))]

def train():
    from sklearn.ensemble import ExtraTreesRegressor
    X,Y,G=[],[],[]
    for n in dev:
        r,_=truth(n)
        h,_=bench.load(sorted(source(n).glob('*.musicxml')))
        links={j:i for i,a,j,b in bench.align(r,h) if a==b==1}
        for j,t,opts,rows in dataset(source(n)):
            if j not in links: continue
            y=np.array([labels(r[links[j]],change(h[j],t,s)) for s in opts])
            X.extend(rows)
            Y.extend(np.c_[y-y[0],y[:,2]])
            G.extend([(n,j,len(r[links[j]]))]*len(y))
    X,Y=np.array(X),np.array(Y)
    def fit(x,y):
        return ExtraTreesRegressor(n_estimators=80,min_samples_leaf=5,max_features=.65,
                    n_jobs=3,random_state=12).fit(x,y)
    for n in dev:
        mask=np.array([g[0]==n for g in G])
        pred=fit(X[~mask],Y[~mask]).predict(X[mask])
        gains=np.zeros((4,3))
        pos=0
        from itertools import groupby
        for (_,j,size),group in groupby(g for g in G if g[0]==n):
            end=pos+len(list(group))
            q=pred[pos:end,:3]
            y=Y[mask][pos:end,:3]
            for row,w in enumerate([[1,0,0],[0,0,1],[.55,.2,.25]]):
                gains[row]+=y[(q@w).argmax()]*[size,size,1]
            gains[3]+=y.max(0)*[size,size,1]
            pos=end
        print(n,gains.round().astype(int).tolist(),flush=True)
    model=fit(X,Y)
    trees=[a.tree_ for a in model.estimators_]
    np.savez_compressed(weights,**{k:np.concatenate([getattr(a,k) for a in trees]) for k in
        ('children_left','children_right','feature','threshold','value')},
        starts=np.cumsum([0]+[a.node_count for a in trees[:-1]]))
    print(len(Y),len(set(G)),weights.stat().st_size)

def predict(X, weights=weights):
    with np.load(weights) as f:
        a=dict(f)
    starts=a['starts']
    i=np.tile(starts,(len(X),1))
    x=np.asarray(X,np.float32)
    while True:
        left=a['children_left'][i]
        if (left<0).all(): break
        less=x[np.arange(len(x))[:,None],np.maximum(0,a['feature'][i])]<=a['threshold'][i]
        i=np.where(left<0,i,starts+np.where(less,left,a['children_right'][i]))
    return a['value'][i].mean(1)[:,:,0]

if __name__=='__main__' and 'train' in sys.argv:
    train()

def decide(folder):
    data=list(dataset(folder))
    if not data: return {}
    scores=predict([row for _,_,_,rows in data for row in rows])
    decisions={}
    offset=0
    for j,t,opts,rows in data:
        block=scores[offset:offset+len(opts)]
        offset+=len(opts)
        gain=block[:,:3]@[.55,.20,.25]
        gain[0]=0.
        k=int(gain.argmax())
        seq=list(opts)[k]
        decisions[j]=(dict(zip(np.rint(t*DIV).astype(int),np.rint(np.array(seq)*DIV).astype(int))),
                      opts[seq],float(block[k,3]))
    return decisions

def rewrite(m,mapping):
    """Operate only on reader XML. Keep chords, ties and grace notes."""
    from read_score import tag
    cursor=old=at=0
    length=round(DIV*4*int(m.findtext('attributes/time/beats'))/int(m.findtext('attributes/time/beat-type')))
    for c in list(m):
        if c.tag not in ('forward','backup','note'): continue
        m.remove(c)
        d=int(c.findtext('duration') or 0)
        if c.tag!='note':
            old+=d if c.tag=='forward' else -d
            continue
        chord=c.find('chord') is not None
        if not chord:
            at=old
            old+=d
        u=mapping.get(at,at)
        if not chord and u!=cursor:
            tag(tag(m,'forward' if u>cursor else 'backup'),'duration',abs(u-cursor))
        if d and u!=at:
            d=max(1,min(length-u,d))
            c.find('duration').text=str(d)
        m.append(c)
        cursor=u+d
    if cursor<length:
        tag(tag(m,'forward'),'duration',length-cursor)

def tie_guard(files,decisions):
    """Keep the parser's eligible tie pairs invariant, including across pages."""
    import xml.etree.ElementTree as ET
    from copy import deepcopy
    def timeline(m):
        cursor=at=end=0
        notes=[]
        for c in m:
            d=int(c.findtext('duration') or 0)
            if c.tag=='forward': cursor+=d
            elif c.tag=='backup': cursor-=d
            elif c.tag=='note':
                if c.find('chord') is None:
                    at=cursor
                    cursor+=d
                if d:
                    key=tuple(c.findtext('pitch/'+k) for k in ('step','alter','octave'))
                    notes.append((at,at+d,key,{t.get('type') for t in c.findall('tie')}))
            end=max(end,cursor)
        return end,notes
    def edges(left,right,offset):
        return {(a,b) for a,(_,end,key,ties) in enumerate(left)
                for b,(t,_,other,flags) in enumerate(right)
                if key==other and ('start' in ties or 'stop' in flags) and abs(t+offset-end)<=.02*DIV}
    prev=[]
    offset=0
    blocked=set()
    j=0
    for file in files:
        for m in ET.parse(file).findall('part/measure'):
            length,notes=timeline(m)
            mapping,kind,_=decisions.get(j,({},'skip',0))
            alt=notes
            if kind not in ('base','skip'):
                copy=deepcopy(m)
                rewrite(copy,mapping)
                newlength,alt=timeline(copy)
                if length!=newlength or edges(notes,notes,0)!=edges(alt,alt,0):
                    blocked.add(j)
            if j:
                expected=edges(prev,notes,offset)
                if edges(prev,alt,offset)!=expected: blocked.add(j)
                if edges(last,notes,offset)!=expected: blocked.add(j-1)
                if edges(last,alt,offset)!=expected: blocked.update([j-1,j])
            prev,last,offset=notes,alt,length
            j+=1
    for i in blocked:
        if i in decisions and decisions[i][1]!='base':
            del decisions[i]

def refine(folder,dest,pickup=False):
    import xml.etree.ElementTree as ET
    import time
    start=time.monotonic()
    decisions=decide(folder)
    dest.mkdir(exist_ok=True,parents=True)
    marker=dest/'count.txt'
    marker.unlink(missing_ok=True)
    files=sorted(folder.glob('*.musicxml'))
    if any(p.name not in {q.name for q in files} for p in dest.glob('*.musicxml')):
        raise ValueError('Stale pages in '+str(dest))
    if not files or (folder/'count.txt').exists() and len(files)!=int((folder/'count.txt').read_text()):
        raise ValueError(folder)
    tie_guard(files,decisions)
    j=0
    for file in files:
        doc=ET.parse(file)
        meta=json.loads(file.with_suffix('.json').read_text())
        for m,heads in zip(doc.findall('part/measure'),meta,strict=True):
            mapping,kind,prob=decisions.get(j,({},'skip',0))
            if kind not in ('skip','base'):
                rewrite(m,mapping)
                for h in heads:
                    at=round(h['on']*DIV)
                    if at in mapping and mapping[at]!=at:
                        h['on']=int(mapping[at])/DIV
                        h['dur']=min(h['dur'],4*int(m.findtext('attributes/time/beats'))/int(m.findtext('attributes/time/beat-type'))-h['on'])
            j+=1
        doc.write(dest/file.name,encoding='utf-8',xml_declaration=True)
        (dest/file.with_suffix('.json').name).write_text(json.dumps(meta))
    (dest/'choices.json').write_text(json.dumps({i:[k,p] for i,(_,k,p) in decisions.items()}))
    if pickup:
        from pickup import apply
        print('opening length',apply(dest))
    marker.write_text(str(len(files)))
    print(folder.name,round(time.monotonic()-start,2),Counter(k for _,k,_ in decisions.values()),flush=True)

def target(n):
    f=source(n)
    return f.with_name(f.name.removesuffix('_visual')+'_pulse')

if __name__=='__main__' and sys.argv[1]=='prepare':
    use_pickup='--pickup' in sys.argv
    for n in sys.argv[2:]:
        if n=='--pickup': continue
        if n.lower().endswith('.pdf'):
            n=Path(n)
            with n.open('rb') as f:
                key=hashlib.file_digest(f,'md5').hexdigest()
            folder=ROOT/'Saved/PdfScores'
            refine(folder/(key+'_visual'),folder/(key+'_pulse'),use_pickup)
        else:
            refine(source(n),target(n),use_pickup)
