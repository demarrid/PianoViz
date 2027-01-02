"""Original elementary notation object fixture, no borrowed composition.
Draw isolated glyphs near/far from the measure centre to test raw proposal
coverage and class/position; not a score-exactness or music benchmark.
"""
from pathlib import Path
import argparse,json,time
import numpy as np
import cv2

def draw():
    img=np.full((730,1500),255,np.uint8); targets=[]
    space=24
    for row,y in enumerate((150,350,550)):
        xs=[130,430,730,1030,1330]
        for k in range(-2,3):
            cv2.line(img,(xs[0],y+k*space),(xs[-1],y+k*space),30,2)
        for x in xs:
            cv2.line(img,(x,y-2*space),(x,y+2*space),20,2)
        for j,(a,b) in enumerate(zip(xs,xs[1:])):
            mid=(a+b)//2
            offset=(0,9,26,60)[j]
            x=mid+offset
            yy=y+(-12,0,12)[row]
            hollow=(row==1)
            cv2.ellipse(img,(x,yy),(14,9),-18,0,360,20,3 if hollow else -1)
            cv2.line(img,(x+12,yy),(x+12,yy-68),20,3)
            targets.append(dict(x=x,y=yy,near=abs(offset)<24,kind='note_half' if hollow else 'note_quarter'))
            # Additional unmistakable glyph away from center verifies normal peak.
            x=a+65;yy=y+24
            cv2.ellipse(img,(x,yy),(14,9),-18,0,360,20,-1)
            cv2.line(img,(x+12,yy),(x+12,yy-70),20,3)
            targets.append(dict(x=x,y=yy,near=False,kind='note_quarter'))
    return img,targets

def metrics(dets,targets):
    out={}
    for name, subset in [('near',[x for x in targets if x['near']]),('far',[x for x in targets if not x['near']])]:
        hits=cls=0
        for t in subset:
            match=[]
            for d in dets:
                if not d['cls'].startswith('note_'):continue
                x=(d['xyxy'][0]+d['xyxy'][2])/2;y=(d['xyxy'][1]+d['xyxy'][3])/2
                if (x-t['x'])**2+(y-t['y'])**2<12**2:
                    match.append(d)
            if match:hits+=1
            if any(d['cls']==t['kind'] for d in match):cls+=1
        out[name]=dict(targets=len(subset),location=hits,class_hits=cls)
    return out

def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('out',type=Path);a.add_argument('--runtime',type=Path,required=True)
    args=a.parse_args();args.out.mkdir(parents=True,exist_ok=True)
    import setup_reader
    setup_reader.TARGET=args.runtime
    import evidence,detector_collision as collision
    evidence.TARGET=args.runtime
    engine=evidence.Engine('cuda')
    image,targets=draw()
    rng=np.random.default_rng(14)
    worn=cv2.GaussianBlur(image,(3,3),.75);noise=rng.random(worn.shape)
    worn[(worn<160)&(noise<.13)]=230
    results={}
    for name,g in [('clean',image),('worn',worn)]:
        cv2.imwrite(str(args.out/(name+'.png')),g)
        base, arms=collision.paired_classes(engine,g)
        results[name]={'base':metrics(base['dets'],targets)}
        for variant,(dets,trace,added) in arms.items():
            results[name][variant]=dict(metrics(dets['dets'],targets),added=len(added))
    (args.out/'synthetic-collision.json').write_text(json.dumps(results,indent=2))
    print(results)
if __name__=='__main__':main()

