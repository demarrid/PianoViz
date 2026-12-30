"""Review aligned disagreements against the rendered source and verify page coverage."""
from pulse import *
from regress import out
from read_score import WORK
import cv2, re
import xml.etree.ElementTree as ET

def coverage():
    log=(out/'pulse-s137.log').read_text(encoding='utf8',errors='replace')
    counts=[tuple(map(int,m)) for m in re.findall(r'Visual page (\d+): (\d+) bars, (\d+) heads',log)]
    assert [k for k,_,_ in counts]==list(range(1,117))
    systems=empty=0
    staves=Counter()
    bars=bench.load(out/'pulse-s137.notes')[0]
    index=0
    for k,size,heads in counts:
        file=source('s137')/f'{k:03}.musicxml'
        ms=ET.parse(file).findall('part/measure')
        assert size==len(ms) and heads
        active=[]
        for m in ms:
            if m.find('print') is not None:
                active.append(0)
                staves[int(m.findtext('attributes/staves'))]+=1
            active[-1]+=len(bars[index])
            index+=1
        systems+=len(active)
        empty+=active.count(0)
        if k in (107,108): print(k,active)
    print('coverage',len(counts),index,systems,empty,staves)

def summarize(tag):
    data=json.loads((work/(tag+'target.json')).read_text())
    rows=[row for x in data.values() for row in x['calibration']]
    ece=sum(abs(sum(p-y for p,y in rows if min(9,int(10*p))==i)) for i in range(10))/len(rows)
    print(tag,len(rows),round(ece,4),round(np.mean([(p-y)**2 for p,y in rows]),4))
    for key in ('counts','cause','single_family'):
        print(key,sum((Counter(x['stats'][key]) for x in data.values()),Counter()))
    for n,x in data.items():
        s=x['stats']
        print(n,*[round(s[key],2) for key in ('absolute','boundary','peak','onset_recall','voice','runs')],s['systems'],s['pages'])

def overlay(n):
    before,after=[json.loads((work/('five'+s+'.json')).read_text())[n] for s in ('source','target')]
    ref=truth(n)[0]
    files=sorted(target(n).glob('???.musicxml'))
    loc=[(pg,bar) for pg,f in enumerate(files,1) for bar in json.loads(f.with_suffix('.json').read_text())]
    hits=[]
    for j,i in after['links'].items():
        if before['links'].get(j)!=i: continue
        gain=before['errors'][i]-after['errors'][i]
        hits.append((gain,int(j),i))
    for name,(gain,j,i) in [('gain',max(hits)),('loss',min(hits))]:
        pg,bar=loc[j]
        heads=[h for h in bar if not h['stop'] and not h['grace']]
        if not heads: continue
        notes=[bench.Note(h['on'],h['dur'],h['midi'],None,None) for h in heads]
        pairs=bench.pair(list(enumerate(ref[i])),list(enumerate(notes)),bench.TIGHT)
        matched={b for a,b in pairs}
        img=cv2.imread(str(WORK/f'omr/pages/{n}/{pg:03}.png'))
        X,Y=[],[]
        for k,h in enumerate(heads):
            x,y=round(h['x']),round(h['y'])
            X.append(x)
            Y.append(y)
            cv2.circle(img,(x,y),16,(70,165,0) if k in matched else (0,65,235),3,cv2.LINE_AA)
        crop=img[max(0,min(Y)-120):max(Y)+120,max(0,min(X)-95):max(X)+95]
        if crop.shape[1]>1150:
            crop=cv2.resize(crop,None,fx=1150/crop.shape[1],fy=1150/crop.shape[1],interpolation=cv2.INTER_AREA)
        cv2.imwrite(str(work/f'{n}-{name}.jpg'),crop)
        print(n,name,pg,j+1,i+1,before['errors'][i],after['errors'][i])

if __name__=='__main__':
    coverage()
    summarize('five')
    summarize('validation')
    for n in pieces: overlay(n)
