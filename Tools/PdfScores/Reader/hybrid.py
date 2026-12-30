"""Experimental bar selector. Only the development compositions supply labels."""
from experiments import *
import numpy as np
from bench import pair, TIGHT, align, load, compare
from collections import defaultdict

model = Path(__file__).with_name('selector.json')


def groups(bar):
    by = defaultdict(list)
    for h in bar:
        by[round(h.on,5)].append(h)
    return list(by.values())


def transfer(a, b, length):
    """Monotone column alignment. Keep every visual pitch, transfer only times."""
    x,y = groups(a),groups(b)
    m,n = len(x),len(y)
    S = np.zeros((m+1,n+1))
    path = {}
    for i, col in enumerate(x,1):
        for j, alt in enumerate(y,1):
            same = len({h.pitch for h in col} & {h.pitch for h in alt})
            reward = 2*same + .55 - abs(col[0].on-alt[0].on)/max(length,.25)
            S[i,j],path[i,j] = max((S[i-1,j],1),(S[i,j-1],2),(S[i-1,j-1]+reward,3))
    link = {}
    while m and n:
        step = path[m,n]
        if step==3:
            link[m-1] = n-1
        m -= step!=2
        n -= step!=1
    result = []
    for i,col in enumerate(x):
        if i not in link:
            result.extend(col)
            continue
        alt = y[link[i]]
        for h in col:
            z = min(alt,key=lambda u:abs(u.pitch-h.pitch))
            result.append(h._replace(on=z.on,dur=z.dur if h.pitch==z.pitch else h.dur))
    return result


def stats(a, length):
    cols = groups(a)
    gap = np.diff([c[0].on for c in cols]+[length])
    return [min(2,len(a)/32),len(cols)/32,len(cols)/max(1,len(a)),
            len(set(np.round(gap,4)))/max(1,len(cols)),
            np.mean([abs(t*4-round(t*4))<.001 for t in gap]) if len(gap) else 0,
            np.mean([abs(t*3-round(t*3))<.001 for t in gap]) if len(gap) else 0,
            np.mean([abs(t-min(h.dur for h in c))<.001 for t,c in zip(gap,cols)]) if len(gap) else 0]


def matches(a,b,tol=TIGHT):
    return len(pair(list(enumerate(a)),list(enumerate(b)),tol))


def candidates(n):
    src = 's139' if n in dev else n
    files = sorted((WORK/'omr/cop'/src).glob('*.musicxml'))
    if n in dev:
        start,end = ranges[int(n[5:])]
        files = files[start-1:end]
    yield from candidates_from(directory(n),files)


def candidates_from(folder,files):
    def read(mode):
        return load(sorted((folder/mode).glob('*.musicxml')))
    a,l = read('dp')
    eq,_ = read('equal')
    val,_ = read('values')
    b,bl = load(files)
    links = {i:j for i,u,j,v in align(a,b) if u==v==1}
    for i,bar in enumerate(a):
        j = links.get(i)
        other = b[j] if j is not None else []
        duration = bl[j] if j is not None else 0
        alt = transfer(bar,other,l[i])
        opts = [bar,eq[i],val[i],alt]
        norm = max(1,len(bar))
        features = [1,min(l[i],8)/4,min(duration,8)/4,abs(l[i]-duration)<.001,
                    matches(bar,other,1e9)/norm,min(2,len(other)/norm)]
        features += stats(bar,l[i])+stats(other,duration)
        features += [matches(o,other)/norm for o in opts]
        features += [matches(o,p)/norm for k,o in enumerate(opts) for p in opts[:k]]
        yield opts,features,l[i]


def train():
    X,Y = [],[]
    for n in dev:
        r,_ = reference(n)
        data = list(candidates(n))
        for i,a,j,b in align(r,[c[0][0] for c in data]):
            if a!=1 or b!=1:
                continue
            opts,f,_ = data[j]
            X.append(f)
            Y.append([matches(r[i],o)/max(1,len(r[i])) for o in opts])
    x = np.array(X)
    w = np.linalg.solve(x.T@x + np.eye(x.shape[1]),x.T@np.array(Y))
    model.write_text(json.dumps(dict(train=dev,bars=len(X),weights=w.tolist()),indent=2))


def test():
    w = np.array(json.loads(model.read_text())['weights'])
    totals = defaultdict(Counter)
    print(bench.HEAD)
    for n in pieces:
        data = list(candidates(n))
        r = reference(n)
        choices = [int(np.argmax(f@w)) for o,f,l in data]
        print(n,Counter(choices))
        for mode,ids in [('transfer',[3]*len(data)),('selector',choices)]:
            h = ([o[k] for (o,f,l),k in zip(data,ids)],[l for o,f,l in data])
            c,why,per = compare(r,h,n=='op25no5')
            print(bench.line(n+' '+mode,c))
            totals[mode].update(c)
    for mode,c in totals.items():
        print(bench.line('ALL '+mode,c))


if __name__=='__main__':
    if '--train' in sys.argv:
        train()
    test()

