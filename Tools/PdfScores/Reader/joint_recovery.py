"""Offline ablation. Never insert a pitch without an actual multiscale detection."""
import pitch
from joint import *
from regress import pieces

def recover(n):
    folder=destination(n)
    files=sorted(folder.glob('*.musicxml'))
    pages=[]
    for i in range(1,len(files)+1):
        path=WORK/f'omr/pages/{n}/{i:03}.png'
        img=cv2.imread(str(path),0)
        det=json.loads(path.with_suffix('.fused.json').read_text())
        page=pitch.read_page(img,det,True)
        page.heads=pitch.heads(Ink(img),page.systems,det,floor=.1)
        pages.append(page)
    pitch.name_all(pages)
    ref=pulse.truth(n)
    H,L=bench.load(files)
    alt=[bench.Bar(b) for b in H]
    j=0
    for file,page in zip(files,pages):
        for heads in json.loads(file.with_suffix('.json').read_text()):
            if heads:
                for h in page.heads:
                    if h.conf>=.3 or h.grace or not 0<=h.midi<=127: continue
                    if (h.system,h.bar)!=(heads[0]['system'],heads[0]['bar']): continue
                    sp=page.systems[h.system].staves[0].space
                    if any(abs(a['x']-h.x)<.5*sp and abs(a['y']-h.y)<.35*sp for a in heads): continue
                    anchor=min(heads,key=lambda a:abs(a['x']-h.x))
                    if abs(anchor['x']-h.x)>.55*sp or anchor['grace']: continue
                    at=anchor['on']
                    if any(a.pitch==h.midi and abs(a.on-at)<1/48 for a in alt[j]): continue
                    alt[j].append(bench.Note(at,anchor['dur'],h.midi,None,None))
            j+=1
    # Freeze the alignment. Only newly matched previously missing pitches count.
    stats=Counter()
    stats['added']=sum(map(len,alt))-sum(map(len,H))
    R,RL=ref
    for i,a,j,b in bench.align(R,H):
        left=bench.join(R,RL,i,a)
        old=bench.join(H,L,j,b)
        new=bench.join(alt,L,j,b)
        for key,tol in [('pitch',1e9),('strict',bench.TIGHT)]:
            before=len(bench.pair(left,old,tol))
            after=len(bench.pair(left,new,tol))
            stats[key]+=after-before
            if key=='pitch': stats['missing']+=len(left)-before
            elif a==b==1:
                stats['exact_delta']+=int(after==len(left)==len(new))-int(before==len(left)==len(old))
    print(n,stats,flush=True)
    return stats

if __name__=='__main__':
    total=Counter()
    for n in pieces: total.update(recover(n))
    print(total)
