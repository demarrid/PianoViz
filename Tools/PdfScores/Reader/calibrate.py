"""Calibrate detector confidence as a pitch reliability estimate on S.139 only."""
from diagnose import cache
from experiments import *
from bench import load, align, join, pair, TIGHT
import numpy as np


def observations(n,folder):
    r,rl = reference(n)
    h,hl = load(sorted(folder.glob('*.musicxml')))
    meta = [bar for f in sorted(folder.glob('???.json')) for bar in json.loads(f.read_text())]
    pitch,strict = set(),set()
    for i,a,j,b in align(r,h):
        left,right = join(r,rl,i,a),join(h,hl,j,b)
        for tol,target in [(1e9,pitch),(TIGHT,strict)]:
            for _,k in pair(left,right,tol):
                m,z = right[k]
                target.add((m,z.pitch,round((z.on-sum(hl[j:m]))*10080)))
    for m,bar in enumerate(h):
        for z in bar:
            key = (m,z.pitch,round(z.on*10080))
            rows = [s for s in meta[m] if s['midi']==z.pitch and not s['grace'] and not s['stop']]
            if rows:
                s = min(rows,key=lambda s:abs(s['on']-z.on))
                yield s['conf'],key in pitch,key in strict


def ece(prob,y):
    bucket = np.clip((prob*10).astype(int),0,9)
    return sum(abs((prob-y)[bucket==k].sum()) for k in range(10))/len(y)


if __name__=='__main__':
    train = np.array([v for n in dev for v in observations(n,directory(n)/'dp')])
    test = np.array([v for n in pieces for v in observations(n,cache(n))])
    bins = np.clip((train[:,0]*10).astype(int),0,9)
    means = np.array([(train[bins==i,1:].sum(0)+1)/((bins==i).sum()+2) for i in range(10)])
    Path(__file__).with_name('calibration.json').write_text(json.dumps(means.tolist(),indent=2))
    print(len(train),len(test))
    for i,name in enumerate(['pitch','joint']):
        raw,y = test[:,0],test[:,i+1]
        est = means[np.clip((raw*10).astype(int),0,9),i]
        print(name,'ECE',ece(raw,y),ece(est,y),'Brier',np.mean((raw-y)**2),np.mean((est-y)**2))

