"""Contact sheets and changed-bar diagnostics from local images, kept outside Git."""
from joint import *
from variants import root as vr
import pymupdf

def sheets():
    for first in range(1,117,24):
        canvas=np.full((4*292,6*188),255,np.uint8)
        for k in range(first,min(117,first+24)):
            img=cv2.imread(str(WORK/f'omr/pages/s137/{k:03}.png'),0)
            x=(k-first)%6*188
            y=(k-first)//6*292
            canvas[y+22:y+290,x:x+186]=cv2.resize(img,(186,268),interpolation=cv2.INTER_AREA)
            cv2.putText(canvas,str(k),(x+5,y+16),0,.53,0,1,cv2.LINE_AA)
        cv2.imwrite(str(root/f'systems{first}.png'),canvas)

def example(n):
    f=vr/(n+'_pulse')
    R=bench.load(vr/(n[:-1]+'.mid'))[0]
    with pymupdf.open(vr/(n+'.pdf')) as doc:
        rows=[]
        idx=0
        for k,file in enumerate(sorted(f.glob('*.musicxml'))):
            old,new=[json.loads((folder/file.with_suffix('.json').name).read_text()) for folder in (f,destination(n))]
            for a,b in zip(old,new):
                def miss(h):
                    z=[(i,bench.Note(x['on'],x['dur'],x['midi'],None,None)) for i,x in enumerate(h) if not x['stop'] and not x['grace']]
                    hits=bench.pair(list(enumerate(R[idx])),z,bench.TIGHT)
                    return {z[j][0] for _,j in hits},max(len(z),len(R[idx]))-len(hits)
                rows.append((miss(a)[1]-miss(b)[1],miss(b)[1],k,idx,a,b,miss(a)[0],miss(b)[0]))
                idx+=1
        for name,row in [('gain',max(rows)),('remaining',max(rows,key=lambda r:r[1]))]:
            _,_,k,idx,a,b,hit1,hit2=row
            p=doc[k]
            z=3508/max(p.rect.width,p.rect.height)
            pix=p.get_pixmap(matrix=pymupdf.Matrix(z,z),colorspace=pymupdf.csGRAY)
            img=np.frombuffer(pix.samples,np.uint8).reshape(pix.height,pix.width)
            x=max(0,int(min(h['x'] for h in a))-55)
            y=max(0,int(min(h['y'] for h in a))-100)
            panels=[]
            for label,hits,heads in [('Pulse',hit1,a),('Joint',hit2,b)]:
                panel=cv2.cvtColor(img[y:int(max(h['y'] for h in a))+120,x:int(max(h['x'] for h in a))+55],cv2.COLOR_GRAY2BGR)
                for i,h in enumerate(heads):
                    if h['grace'] or h['stop']: continue
                    cv2.circle(panel,(round(h['x'])-x,round(h['y'])-y),16,(60,150,0) if i in hits else (0,60,240),3)
                cv2.putText(panel,f'{label}   bar {idx+1}',(10,28),0,.8,(155,60,0),2)
                panels.append(panel)
            cv2.imwrite(str(root/f'{n}-{name}.jpg'),np.vstack(panels))

if __name__=='__main__':
    example('58a')
    sheets()
