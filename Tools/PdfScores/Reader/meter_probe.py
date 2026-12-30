"""Compare proposal quality before and after requiring a valid bar endpoint."""
from hybrid import *
from diagnose import cache


def consensus(data):
    # A single damaged measure cannot supply a new meter. Find a persistent
    # sequence of lengths supported by complete adjacent rhythm proposals.
    lengths = np.array([c[2] for c in data])
    evidence = np.array([f[2]*4 for _,f,l in data])
    states = np.unique(np.r_[lengths, np.arange(1,7,.5)])
    cost = np.zeros(len(states))
    back = []
    for i,v in enumerate(lengths):
        trial = cost[:,None]+3*(states[:,None]!=states[None,:])
        prev = trial.argmin(0)
        cost = trial.min(0)+(abs(states-v)>.001)+2*(abs(states-evidence[i])>.001)
        back.append(prev)
    j = cost.argmin()
    out = []
    for prev in reversed(back):
        out.append(float(states[j]))
        j = prev[j]
    return out[::-1]


def analyze(names):
    sums = Counter()
    w = np.array(json.loads(model.read_text())['weights'])
    for n in names:
        data = list(candidates(n))
        lengths = consensus(data)
        r,_ = reference(n)
        c = Counter()
        for i,a,j,b in align(r,[opts[0] for opts,f,l in data]):
            if a!=1 or b!=1:
                continue
            opts,f,l = data[j]
            best = opts[int(np.argmax(f@w))]
            ok = [z for z in best if z.on<l]
            alt = [z for z in best if z.on<lengths[j]]
            c.update(dict(ref=len(r[i]),all=matches(r[i],best),valid=matches(r[i],ok),
                          voted=matches(r[i],alt),over=len(best)-len(ok),changed=abs(lengths[j]-l)>.001))
        sums.update(c)
        print(n,c,flush=True)
    print('all',sums)


if __name__=='__main__':
    analyze(dev)
    analyze(pieces)

