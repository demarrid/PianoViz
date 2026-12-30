"""Diagnostic overlays and page-level error counts, never used in inference."""
import cv2
import numpy as np
from experiments import *
from bench import align, join, pair, load, TIGHT
from collections import defaultdict
from diagnose import cache

dest = ROOT/'Saved/Omr/final-audit'
dest.mkdir(exist_ok=True)


def inspect(n):
    d = cache(n)
    records = [(int(f.stem),bar) for f in sorted(d.glob('*.json')) for bar in json.loads(f.read_text())]
    R,rl = reference(n)
    H,hl = load(out/f'consensus-{n}.notes')
    A,al = load(out/f'app-{n}.notes')
    app = {i:join(A,al,j,b) for i,a,j,b in align(R,A) if a==1}
    matched = {j:(i,a,b) for i,a,j,b in align(R,H)}
    errors = defaultdict(Counter)
    colors = defaultdict(list)
    bins = defaultdict(list)
    for j,(i,a,b) in matched.items():
        ra = join(R,rl,i,a)
        hb = join(H,hl,j,b)
        pitch = {k for _,k in pair(ra,hb,1e9)}
        strict = {k:r for r,k in pair(ra,hb,TIGHT)}
        old = {r for r,_ in pair(ra,app.get(i,[]),TIGHT)}
        p = records[j][0]
        errors[p].update(dict(ref=len(ra),lost=len(ra)-len(pitch),timing=len(pitch)-len(strict)))
        for k,(m,note) in enumerate(hb):
            page,heads = records[m]
            choices = [h for h in heads if h['midi']==note.pitch and not h['grace'] and not h['stop']]
            if not choices:
                continue
            h = min(choices,key=lambda h:abs(h['on']+sum(hl[j:m])-note.on))
            state = 'new' if k in strict and a==1 and i in app and strict[k] not in old else 'ok' if k in strict else 'late' if k in pitch else 'wrong'
            colors[page].append((h,state))
            bins[min(9,int(h['conf']*10))].append((h['conf'],k in pitch,k in strict))
    print(n,'unmatched reference',[(i+1,len(r)) for i,r in enumerate(R) if not any(a<=i<a+c for a,c,b in matched.values()) and r])
    print('page, reference, pitch misses, timing misses',[(p,c['ref'],c['lost'],c['timing']) for p,c in errors.items()])
    print('confidence N, mean detector, pitch, joint',[(len(v),np.mean(v,0).round(3).tolist()) for k,v in sorted(bins.items())])
    for p,heads in colors.items():
        img = cv2.imread(str(WORK/f'omr/pages/{n}/{p:03}.png'))
        for page,bar in records:
            if page!=p:
                continue
            for h in bar:
                cv2.circle(img,(round(h['x']),round(h['y'])),13,(170,120,80),2)
        for det in json.loads((WORK/f'omr/pages/{n}/{p:03}.fused.json').read_text()):
            if det['cls'].startswith('note_') and det['conf']>.3:
                x0,y0,x1,y1 = map(round,det['xyxy'])
                cv2.rectangle(img,(x0,y0),(x1,y1),(205,205,205),1)
        for h,state in heads:
            color = dict(new=(210,60,155),ok=(70,160,0),late=(0,140,255),wrong=(30,25,230))[state]
            x,y = round(h['x']),round(h['y'])
            cv2.circle(img,(x,y),15,color,3,cv2.LINE_AA)
            if h['shift']:
                cv2.putText(img,str(h['shift']*8),(x-10,y-18),0,.55,color,2)
        cv2.imwrite(str(dest/f'{n}-{p:03}.jpg'),img)
        if n=='op13no8' and p==5:
            cv2.imwrite(str(dest/'tremolo.jpg'),img[125:625,40:1500])
        if n=='s144no3' and p==7:
            cv2.imwrite(str(dest/'cadenza.jpg'),cv2.resize(img[1370:2020],None,fx=.52,fy=.52,interpolation=cv2.INTER_AREA))
        if n=='s144no3' and p==7 or n=='op13no8' and p==1 or n=='s141no6' and p==1:
            cv2.imwrite(str(dest/f'{n}-preview.jpg'),cv2.resize(img,None,fx=.35,fy=.35,interpolation=cv2.INTER_AREA))


if __name__=='__main__':
    for n in pieces:
        inspect(n)
    base = cache('s137')
    for p in (107,108):
        img = cv2.imread(str(WORK/f'omr/pages/s137/{p}.png'))
        for bar in json.loads((base/f'{p}.json').read_text()):
            for h in bar:
                cv2.circle(img,(round(h['x']),round(h['y'])),15,[(220,90,0),(0,170,40),(0,0,230)][h['staff']],3)
        cv2.imwrite(str(dest/f's137-{p}.jpg'),cv2.resize(img,None,fx=.31,fy=.31,interpolation=cv2.INTER_AREA))

