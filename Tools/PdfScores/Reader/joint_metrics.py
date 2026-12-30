"""Additional relationship, drift and confidence diagnostics on local caches."""
from joint import *
from regress import out
from variants import root as vr
from itertools import combinations
from pulse_audit import absolute,flat

def relationships(R,H):
    c=Counter()
    for i,a,j,b in bench.align(R,H):
        if a!=1 or b!=1: continue
        pairs=bench.pair(list(enumerate(R[i])),list(enumerate(H[j])),bench.TIGHT)
        for (x,y),(u,v) in combinations(pairs,2):
            for k,test in [('voice',lambda l,r:l.voice==r.voice),
                           ('shared',lambda l,r:abs(l.on-r.on)<1/96),
                           ('chord',lambda l,r:l.voice==r.voice and abs(l.on-r.on)<1/96)]:
                actual=test(R[i][x],R[i][u])
                pred=test(H[j][y],H[j][v])
                c[k+'total']+=actual+pred
                c[k+'correct']+=2*int(actual and pred)
    return c

def summarize():
    data=json.loads((root/'ue.json').read_text())
    rows=[row for x in data.values() for row in x['calibration']]
    ece=sum(abs(sum(p-y for p,y in rows if min(9,int(10*p))==i)) for i in range(10))/len(rows)
    print('calibration',len(rows),ece,np.mean([(p-y)**2 for p,y in rows]))
    for key in ('counts','cause'):
        print(key,sum((Counter(x['stats'][key]) for x in data.values()),Counter()))
    for n,x in data.items():
        s=x['stats']
        print(n,*[round(s[key],2) for key in ('absolute','boundary','peak','onset_recall','runs')],
              next((i+1 for i,j,d in x['drift'] if abs(d)>bench.TIGHT),None))
    for split in ('validation','blind'):
        for mode in ('pulse','joint'):
            total=Counter()
            for r in json.loads(Path(__file__).with_name('joint_inventory.json').read_text()):
                if r['split']!=split: continue
                k=str(r['id'])
                ref=bench.load(vr/(k+'.mid'))
                for n in (k+'a',k+'l'):
                    dest=destination(n) if mode=='joint' else vr/(n+'_pulse')
                    score=bench.load(sorted(dest.glob('*.musicxml')))
                    total.update(bench.compare(ref,score)[0])
                    total.update(relationships(ref[0],score[0]))
                    total['absolute']+=absolute(flat(ref),flat(score))
            print(bench.line(split+' '+mode,total),total['exact'],total['bars'],
                  200*total['absolute']/(total['read']+total['ref']),
                  {k:100*total[k+'correct']/total[k+'total'] if total[k+'total'] else None for k in ('voice','shared','chord')})
    def attacks(mode):
        return Counter(int(p) for _,s,p,v in (line.split() for line in (out/f'{mode}-s137.ev').read_text().splitlines())
                       if int(s)>>4==9 and int(v)>0)
    a,b,c=map(attacks,('visual','jointbaseline','joint'))
    print('extra vs visual',b-a,a-b,'extra vs pulse',c-b,b-c)
if __name__=='__main__': summarize()


def concordance():
    """A score is robustly exact only where both layouts match both references.
    Keep disagreements visible. No choosing a more convenient edition per bar.
    """
    from verify_variants import verify
    result={}
    for r in json.loads(Path(__file__).with_name('joint_inventory.json').read_text()):
        k=str(r['id'])
        refs=[bench.load(f) for f in verify(k)]
        layouts=[bench.load(sorted(destination(k+size).glob('*.musicxml'))) for size in 'al']
        if len(refs[0][0])!=len(refs[1][0]): raise ValueError('review reference boundaries')
        exact=[]
        for ref in refs:
            for hyp in layouts:
                _,_,matches=bench.compare(ref,hyp)
                exact.append({i for i,a,j,b,n,m,_,hits in matches if a==b==1 and n==m==hits})
        both=set.intersection(*exact)
        any_good=set.union(*exact)
        reference_delta=[i+1 for i,(a,b) in enumerate(zip(refs[0][0],refs[1][0],strict=True))
                         if Counter((x.on,x.pitch,x.dur) for x in a)!=Counter((x.on,x.pitch,x.dur) for x in b)]
        result[k]=dict(work=r['work'],split=r['split'],bars=len(refs[0][0]),all_four=len(both),
                       reference_difference=reference_delta,variable=sorted(i+1 for i in any_good-both),
                       never_exact=sorted(i+1 for i in set(range(len(refs[0][0])))-any_good))
        print(result[k])
    (root/'concordance.json').write_text(json.dumps(result,indent=2))

if __name__=='__main__': concordance()
