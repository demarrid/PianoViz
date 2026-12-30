"""Experimental stem graph and structured measure ranking. No reference at inference."""
from pathlib import Path
from collections import defaultdict, Counter
import json, sys, time, hashlib
import xml.etree.ElementTree as ET
import cv2
import numpy as np
import bench, pulse
from read_score import WORK, DIV, tag
from experiments import ranges
from layout import Ink, staff_space

root=pulse.work.parent/'joint'
weights=root/'rank.npz'
modes=['pulse','chord','voice','beam','cross','joint']

def graph(m,meta,img,space,beams):
    # Reconcile document order and optical order by printed position and pitch.
    pool=defaultdict(list)
    for h in meta:
        pool[round(h['x'],2),h['midi'],h['staff'],h['grace']].append(h)
    nodes=[]
    for c in m.findall('note'):
        key=bench.STEP[c.findtext('pitch/step')]+12*(1+int(c.findtext('pitch/octave')))+int(c.findtext('pitch/alter','0'))
        staff=int(c.findtext('staff'))-1
        group=pool[float(c.get('default-x')),key,staff,c.find('grace') is not None]
        if not group: return []
        h=min(group,key=lambda q:abs(q['dur']-int(c.findtext('duration','0'))/DIV))
        group.remove(h)
        stem={'up':1,'down':-1}.get(c.findtext('stem'),0)
        x,y=h['x'],h['y']
        sx=x+.55*space*stem
        links=[]
        for j,(l,t,r,b) in enumerate(beams):
            mid=(t+b)/2
            if not (l-.35*space<=sx<=r+.35*space and 1.3*space<abs(y-mid)<11*space): continue
            if stem and (y-mid)*stem<0: continue
            a,z=sorted((mid,y))
            patch=img[max(0,round(a)):round(z),max(0,round(sx-.29*space)):round(sx+.29*space)+1]
            if patch.size and (patch<158).mean(axis=0).max()>.72:
                links.append(j)
        v=pulse.VALUES.get(c.findtext('type'),h['dur'])*(2-.5**len(c.findall('dot')))
        nodes.append(dict(c=c,h=h,x=x/space,y=y/space,sx=sx/space,p=key,
                          voice=int(c.findtext('voice')),stem=stem,links=links,v=v))
    return nodes

def options(nodes,L):
    t=np.array([a['h']['on'] for a in nodes])
    voices=np.array([a['voice'] for a in nodes])
    yield 'pulse',t,voices
    if len(t)<2 or any(a['h']['grace'] or a['c'].find('tie') is not None for a in nodes): return
    # Group heads by stem axis, allowing seconds on the opposite side.
    groups=[]
    for i in sorted(range(len(t)),key=lambda i:nodes[i]['x']):
        a=nodes[i]
        joined=False
        for g in reversed(groups):
            b=nodes[g[0]]
            if a['x']-b['x']>1.45: break
            if (a['stem'] and a['stem']==b['stem'] and a['h']['staff']==b['h']['staff']
                and a['v']==b['v'] and (abs(a['sx']-b['sx'])<.32 or
                abs(abs(a['y']-b['y'])-.5)<.17 and abs(a['x']-b['x']-1.1)<.25)):
                g.append(i)
                joined=True
                break
        if not joined: groups.append([i])
    u=t.copy()
    w=voices.copy()
    for g in groups:
        u[g]=np.min(t[g])
        w[g]=voices[g[0]]
    yield 'chord',u,w
    for split in (False,True):
        lanes=defaultdict(list)
        for g in groups:
            a=nodes[g[0]]
            lanes[a['h']['staff'],a['stem'] if split else a['voice']].append(g)
        q=u.copy()
        z=w.copy()
        for lane in lanes.values():
            values=[nodes[g[0]]['v'] for g in lane]
            if len(lane)<2 or abs(sum(values)-L)>.001: continue
            for g,on in zip(lane,np.cumsum([0]+values)):
                q[g]=on
                if split: z[g]=1+8*nodes[g[0]]['h']['staff']+int(nodes[g[0]]['stem']<0)
        yield 'voice',q,z
    # Let staggered voices share an attack, and let successive stems leave a merged column.
    columns=[]
    for g in groups:
        a=nodes[g[0]]
        if columns and a['x']-nodes[columns[-1][0]]['x']<.5 and not any(
                nodes[i]['voice']==a['voice'] for i in columns[-1]):
            columns[-1].extend(g)
        else:
            columns.append(g.copy())
    values=np.array([min(nodes[i]['v'] for i in col) for col in columns])
    if len(columns)>1 and .5*L<=sum(values)<=2*L:
        for steps in (values,np.ones(len(values))):
            q=u.copy()
            for col,on in zip(columns,np.cumsum(np.r_[0,steps[:-1]])*L/steps.sum()):
                q[col]=on
            yield 'chord',q,w
    runs=defaultdict(list)
    for g in groups:
        for link in set(j for i in g for j in nodes[i]['links']):
            runs[link].append(g)
    for cross in (False,True):
        q=u.copy()
        z=w.copy()
        used=set()
        for lane in sorted(runs.values(),key=len,reverse=True):
            if len(lane)<3 or any(g[0] in used for g in lane): continue
            if len({nodes[g[0]]['h']['staff'] for g in lane})>1 and not cross: continue
            start=min(u[g[0]] for g in lane)
            end=min([L]+[u[g[0]] for g in groups if nodes[g[0]]['x']>nodes[lane[-1][0]]['x']+.65 and u[g[0]]>start])
            vals=np.array([nodes[g[0]]['v'] for g in lane])
            if not .4*vals.sum()<=end-start<=1.6*vals.sum(): continue
            for g,on in zip(lane,start+np.cumsum(np.r_[0,vals[:-1]])*(end-start)/vals.sum()):
                q[g]=on
                z[g]=w[lane[0][0]]
                used.add(g[0])
        yield 'cross' if cross else 'beam',q,z

def features(nodes,t,w,L):
    x=np.array([a['x'] for a in nodes])
    v=np.array([a['v'] for a in nodes])
    orig=np.array([a['h']['on'] for a in nodes])
    order=np.argsort(x)
    dt=np.diff(t[order])
    dx=np.diff(x[order])
    gaps=[]
    for voice in set(w):
        ids=np.flatnonzero(w==voice)
        on=np.unique(t[ids])
        gaps.extend(b-a-max(v[ids[t[ids]==a]]) for a,b in zip(on,np.r_[on[1:],L]))
    gap=np.array(gaps)
    return [len(t),L,len(set(t)),len(set(w)),len(set(orig)),np.mean(t!=orig),
            abs(t-orig).mean(),abs(t-orig).max(),np.mean((dt<0)&(dx>.5)),
            np.mean((dt==0)&(dx>.75)),np.mean((dt!=0)&(dx<.35)),
            np.mean(gap<-.01),np.mean(abs(gap)<.01),abs(gap).mean(),
            np.mean([bool(a['links']) for a in nodes]),np.mean(w!=[a['voice'] for a in nodes]),
            *[np.mean(abs(t*k-np.round(t*k))<.005) for k in (1,2,3,4,6,8,12)]]

def candidates(nodes,L):
    seen=set()
    result=[]
    for kind,t,w in options(nodes,L):
        ticks=np.rint(t*DIV).astype(int)
        sig=(tuple(ticks),tuple(w))
        if sig in seen: continue
        seen.add(sig)
        if kind!='pulse' and (min(ticks)<0 or max(ticks)>=round(L*DIV) or
            len(set(zip(ticks,[a['p'] for a in nodes])))!=len(nodes)): continue
        t=ticks/DIV
        row=features(nodes,t,w,L)
        if not result: base=row
        result.append((kind,t,w,[*row,*base,*np.subtract(row,base),*[int(kind==k) for k in modes]]))
    return result

def pixel_beams(img,space):
    # Require a thick continuous ink strip. Thin staff lines fail the vertical opening.
    mask=(img<165).astype(np.uint8)
    thick=cv2.morphologyEx(mask,cv2.MORPH_OPEN,np.ones((max(3,round(.31*space)),1),np.uint8))
    for slope in (-.18,0,.18):
        width=round(2.7*space)
        kernel=np.zeros((2*round(width*.1)+1,width),np.uint8)
        col=np.arange(width)
        kernel[len(kernel)//2+np.rint((col-width/2)*slope).astype(int),col]=1
        strips=cv2.morphologyEx(thick,cv2.MORPH_OPEN,kernel)
        for contour in cv2.findContours(strips,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]:
            x,y,w,h=cv2.boundingRect(contour)
            if w>=width and h<=.24*w+space:
                yield x,y,x+w,y+h

def pdf_cache(n,suffix):
    with Path(n).open('rb') as f:
        digest=hashlib.file_digest(f,'md5').hexdigest()
    return pulse.ROOT/'Saved/PdfScores'/(digest+suffix)

def pages(n):
    if n.lower().endswith('.pdf'):
        import pymupdf
        folder=pdf_cache(n,'_pulse')
        doc=pymupdf.open(n)
    elif n.endswith(('a','l')) and n[:-1].isdigit():
        from variants import root as vr
        folder=vr/(n+'_pulse')
        import pymupdf
        doc=pymupdf.open(vr/(n+'.pdf'))
    else:
        folder=pulse.target(n)
        doc=None
    files=sorted(folder.glob('*.musicxml'))
    if not files or len(files)!=int((folder/'count.txt').read_text()): raise ValueError(folder)
    if doc is not None and len(doc)!=len(files): raise ValueError('page count mismatch')
    for k,file in enumerate(files):
        if doc is None:
            src='s139' if n in pulse.dev else n
            idx=k+(ranges[int(n[5:])][0] if n in pulse.dev else 1)
            path=WORK/'omr/pages'/src/f'{idx:03}.png'
            img=cv2.imread(str(path),0)
            det=json.loads(path.with_suffix('.fused.json').read_text())
        else:
            p=doc[k]
            z=3508/max(p.rect.width,p.rect.height)
            pix=p.get_pixmap(matrix=pymupdf.Matrix(z,z),colorspace=pymupdf.csGRAY)
            img=np.frombuffer(pix.samples,np.uint8).reshape(pix.height,pix.width)
            det=[]
        space=staff_space(Ink(img)) or 20
        beams=[a['xyxy'] for a in det if a['cls']=='beam' and a['conf']>.5]
        beams.extend(pixel_beams(img,space))
        tree=ET.parse(file)
        meta=json.loads(file.with_suffix('.json').read_text())
        bars=[]
        for m,heads in zip(tree.findall('part/measure'),meta,strict=True):
            nodes=graph(m,heads,img,space,beams)
            L=4*int(m.findtext('attributes/time/beats'))/int(m.findtext('attributes/time/beat-type'))
            opts=candidates(nodes,L) if len(nodes)>1 else []
            bars.append((m,nodes,L,opts))
        yield file,tree,meta,bars
    if doc is not None: doc.close()

def train():
    from sklearn.ensemble import ExtraTreesRegressor
    X,Y=[],[]
    for n in pulse.dev:
        R,_=pulse.truth(n)
        H,_=bench.load(sorted(pulse.target(n).glob('*.musicxml')))
        links={j:i for i,a,j,b in bench.align(R,H) if a==b==1}
        j=-1
        for *_,bars in pages(n):
            for _,nodes,L,opts in bars:
                j+=1
                if j not in links or len(opts)<2: continue
                for kind,t,w,row in opts:
                    bar=[bench.Note(o,a['h']['dur'],a['p'],int(v),a['h']['staff']) for a,o,v in zip(nodes,t,w)]
                    y=np.array(pulse.labels(R[links[j]],bar))
                    if kind=='pulse': base=y
                    X.append(row)
                    Y.append([*(y-base),y[2]])
        print(n,len(X),flush=True)
    model=ExtraTreesRegressor(n_estimators=72,max_features=.7,min_samples_leaf=6,random_state=23,n_jobs=3).fit(X,Y)
    trees=[a.tree_ for a in model.estimators_]
    np.savez_compressed(weights,**{k:np.concatenate([getattr(a,k) for a in trees]) for k in
        ('children_left','children_right','feature','threshold','value')},
        starts=np.cumsum([0]+[a.node_count for a in trees[:-1]]))




def emit(m,nodes,L,t,w):
    for c in list(m):
        if c.tag in ('note','backup','forward'): m.remove(c)
    cursor=0
    last=None
    for i in sorted(range(len(nodes)),key=lambda i:(t[i],w[i],nodes[i]['h']['staff'],-nodes[i]['h']['dur'])):
        a=nodes[i]
        c,h=a['c'],a['h']
        at=round(t[i]*DIV)
        d=min(int(c.findtext('duration')),round(L*DIV)-at)
        key=(at,w[i],h['staff'],d)
        if c.find('chord') is not None: c.remove(c.find('chord'))
        if key==last: c.insert(0,ET.Element('chord'))
        elif cursor!=at: tag(tag(m,'forward' if at>cursor else 'backup'),'duration',abs(cursor-at))
        c.find('voice').text=str(w[i])
        c.find('duration').text=str(d)
        h.update(on=at/DIV,dur=d/DIV)
        m.append(c)
        last=key
        cursor=at+d
    if cursor<round(L*DIV): tag(tag(m,'forward'),'duration',round(L*DIV)-cursor)

def destination(n):
    if n.lower().endswith('.pdf'): return pdf_cache(n,'_joint')
    if n.endswith(('a','l')) and n[:-1].isdigit(): return root/n
    f=pulse.target(n)
    return f.with_name(f.name.removesuffix('_pulse')+'_joint')

def prepare(n,mode='joint'):
    if mode not in modes or (mode!='joint' and n not in pulse.pieces): raise ValueError((mode,n))
    start=time.monotonic()
    dest=destination(n) if mode=='joint' else root/mode/n
    dest.mkdir(exist_ok=True,parents=True)
    marker=dest/'count.txt'
    marker.unlink(missing_ok=True)
    decisions={}
    j=0
    files=[]
    for file,tree,meta,bars in pages(n):
        files.append(file.name)
        rows=[o[-1] for *_,opts in bars if len(opts)>1 for o in opts]
        if rows:
            pred=iter(pulse.predict(rows,weights))
        for m,nodes,L,opts in bars:
            if len(opts)>1:
                y=np.array([next(pred) for _ in opts])
                utility=y[:,:3]@[.45,.15,.40]
                allowed=[i for i,o in enumerate(opts) if modes.index(o[0])<=modes.index(mode)]
                k=max(allowed,key=lambda i:utility[i])
                if utility[k]<=0: k=0
                kind,t,w,_=opts[k]
                if k: emit(m,nodes,L,t,w)
                decisions[j]=(kind,float(y[k,3]))
            j+=1
        tree.write(dest/file.name,encoding='utf-8',xml_declaration=True)
        (dest/file.with_suffix('.json').name).write_text(json.dumps(meta))
    if sorted(p.name for p in dest.glob('*.musicxml'))!=files: raise ValueError('stale pages')
    (dest/'choices.json').write_text(json.dumps(decisions))
    marker.write_text(str(len(files)))
    print(n,mode,len(files),j,Counter(k for k,p in decisions.values()),round(time.monotonic()-start,2),flush=True)
    return dest

if __name__=='__main__':
    root.mkdir(exist_ok=True)
    if sys.argv[1]=='train': train()
    elif sys.argv[1]=='prepare':
        for n in sys.argv[2:]: prepare(n)
    else: raise SystemExit('train | prepare NAME ...')
