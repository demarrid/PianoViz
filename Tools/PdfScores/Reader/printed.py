"""Secondary diagnostic. Rebar raw MIDI at source-declared pickup, without editing predicted notes."""
from pulse_audit import *
from corpus import ids

def printed(n):
    bars,lengths=truth(n)
    pickup={'70':.5,'358':1}.get(n)
    if not pickup: return bars,lengths
    assert len(set(lengths))==1
    length=lengths[0]
    result=[bench.Bar()]
    for _,note in bench.join(bars,lengths,0,len(bars)):
        idx=max(0,1+int((note.on-pickup+1e-7)//length))
        while len(result)<=idx: result.append(bench.Bar())
        result[idx].append(note._replace(on=note.on-(pickup+(idx-1)*length if idx else 0)))
    return result,[pickup]+[length]*(len(result)-1)

def score():
    print(bench.HEAD)
    for split in ('validation','blind'):
        for f in (source,target):
            total=Counter()
            for k,s in ids.items():
                if s!=split: continue
                n=str(k)
                ref=printed(n)
                h=bench.load(sorted(f(n).glob('*.musicxml')))
                c=bench.compare(ref,h)[0]
                total.update(c)
                if n in ('70','358'):
                    a,b=flat(ref),flat(h)
                    print(bench.line(n+' '+f.__name__,c),len(ref[0]),len(h[0]),'global',round(200*absolute(a,b)/(len(a)+len(b)),2))
            print(bench.line(split+' '+f.__name__,total))

def oracle():
    for n in pieces:
        h=bench.load(sorted(source(n).glob('*.musicxml')))
        r=reference(n)
        opts={j:(t,list(o)) for j,t,o,_ in dataset(source(n))}
        totals=np.zeros(6)
        for i,a,j,b in bench.align(r[0],h[0]):
            if a!=1 or b!=1:continue
            x=r[0][i]
            z=h[0][j]
            t,o=opts.get(j,([],[]))
            scores=np.array([labels(x,z)]+[labels(x,change(z,t,y)) for y in o])
            totals+=[len(x),scores[0,0]*len(x),scores[:,0].max()*len(x),1,scores[0,2],scores[:,2].max()]
        print(n,totals)

if __name__=='__main__':
    score()
    if '--oracle' in sys.argv: oracle()
