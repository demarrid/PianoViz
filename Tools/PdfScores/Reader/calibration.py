"""Composition-separated calibration of *reference-agreement* confidence, not optical truth.

Use numpy only. Train and temperature-calibrate on disjoint development compositions;
the protected set is evaluated once after parameters freeze. Known ambiguous edition
bars, silent bars and unalignable bars do not become negative labels.
"""
import argparse,json,hashlib
from pathlib import Path
from collections import Counter
import numpy as np

SCHEMA='vision-reference-agreement-calibration-1'
FEATURES=('log_cost','cost_per_event','event_count','min_conf','mean_conf','weak_fraction','log_margin','margin_missing','truncated','log_offers')

def composition(name):
    return 's139-studies' if name.startswith('s139_') else name

def split(rows):
    groups=sorted({composition(r['score']) for r in rows},key=lambda n:hashlib.sha256(('round3-calibration-fixed:'+n).encode()).hexdigest())
    pivot=max(1,int(.7*len(groups)));train=set(groups[:pivot])
    return [r for r in rows if composition(r['score']) in train],[r for r in rows if composition(r['score']) not in train]

def vector(r):
    m=r.get('margin')
    return [np.log1p(max(0,r['cost'])),r['cost']/max(1,r['n']),r['n'],r['minimum_conf'],r['mean_conf'],
            r['weak']/max(1,r['heads']),np.log1p(max(0,m or 0)),float(m is None),
            float(r['stats'].get('truncated',False)),np.log1p(r['stats'].get('offers',0))]

def x_y(rows,columns):
    return np.array([vector(r) for r in rows],float)[:,columns],np.array([r['exact'] for r in rows],float)

def sigmoid(v):
    return 1/(1+np.exp(-np.clip(v,-35,35)))

def predict(model,rows):
    X=np.array([vector(r) for r in rows],float)[:,model['columns']]
    Z=(X-np.array(model['mean']))/np.array(model['scale'])
    logits=np.c_[np.ones(len(X)),Z]@np.array(model['weights'])
    return sigmoid(logits/model['temperature'])

def fit(train,cal,columns):
    X,y=x_y(train,columns);mean=X.mean(0);scale=np.maximum(X.std(0),1e-8)
    Z=np.c_[np.ones(len(X)),(X-mean)/scale]
    w=np.zeros(Z.shape[1]);ridge=np.diag([0.]+[1.]*(Z.shape[1]-1))
    for _ in range(60):
        p=sigmoid(Z@w)
        grad=Z.T@(p-y)+ridge@w
        hess=(Z.T*(p*(1-p)))@Z+ridge+np.eye(len(w))*1e-8
        delta=np.linalg.solve(hess,grad);w-=delta
        if np.max(abs(delta))<1e-7:break
    model=dict(schema=SCHEMA,columns=columns,mean=mean.tolist(),scale=scale.tolist(),weights=w.tolist(),temperature=1.)
    # Fixed small grid, chosen only on held-development calibration groups.
    yy=np.array([r['exact'] for r in cal],float)
    def loss(t):
        q={**model,'temperature':float(t)};p=np.clip(predict(q,cal),1e-7,1-1e-7)
        return float(-np.mean(yy*np.log(p)+(1-yy)*np.log(1-p)))
    model['temperature']=float(min(np.linspace(.5,2.5,41),key=loss))
    return model

def metrics(rows,p):
    y=np.array([r['exact'] for r in rows],float);p=np.clip(p,1e-7,1-1e-7)
    bins=[];ece=0.
    for i in range(10):
        keep=(p>=i/10)&(p<((i+1)/10 if i<9 else 1.00001))
        if not keep.any():bins.append(dict(lo=i/10,hi=(i+1)/10,n=0));continue
        a=float(p[keep].mean());b=float(y[keep].mean());n=int(keep.sum())
        ece+=n/len(y)*abs(a-b);bins.append(dict(lo=i/10,hi=(i+1)/10,n=n,mean=a,observed=b))
    risk=[]
    for t in (.5,.7,.8,.9,.95):
        keep=p>=t
        risk.append(dict(threshold=t,n=int(keep.sum()),coverage=float(keep.mean()),error=float(1-y[keep].mean()) if keep.any() else None))
    return dict(n=len(y),prevalence=float(y.mean()),brier=float(np.mean((p-y)**2)),
                nll=float(-np.mean(y*np.log(p)+(1-y)*np.log(1-p))),ece10=ece,reliability=bins,coverage_error=risk)

def bootstrap(rows,p):
    by={}
    for j,r in enumerate(rows):by.setdefault(composition(r['score']),[]).append(j)
    groups=sorted(by);rng=np.random.default_rng(20270101);brier=[];ece=[]
    for _ in range(300):
        ids=[j for g in rng.choice(groups,len(groups),replace=True) for j in by[g]]
        m=metrics([rows[j] for j in ids],p[ids]);brier.append(m['brier']);ece.append(m['ece10'])
    return dict(compositions=len(groups),resamples=300,brier_95=[float(x) for x in np.percentile(brier,[2.5,97.5])],
                ece_95=[float(x) for x in np.percentile(ece,[2.5,97.5])])

def calibrate(folder):
    dat={s:json.loads((folder/f'nbest-audit-{s}.json').read_text(encoding='utf8')) for s in ('learn','held')}
    valid={s:[r for r in d['rows'] if r['label']=='reference_agreement'] for s,d in dat.items()}
    train,cal=split(valid['learn']);held=valid['held']
    if set(composition(r['score']) for r in train)&set(composition(r['score']) for r in cal):
        raise ValueError('Train/calibration composition overlap')
    models={name:fit(train,cal,columns) for name,columns in [('cost_only',[0]),('joint',list(range(len(FEATURES))))]}
    chose=min(models,key=lambda n:metrics(cal,predict(models[n],cal))['brier'])
    selected=models[chose]
    report={}
    for name,model in models.items():
        report[name]={s:metrics(rows,predict(model,rows)) for s,rows in [('train',train),('calibration',cal),('protected',held)]}
        ps=predict(model,held);report[name]['protected_ci']=bootstrap(held,ps)
        report[name]['protected_by_weakness_proxy']={group:metrics([r for r in held if pred(r)],ps[[pred(r) for r in held]]) for group,pred in
            [('weak_head_present',lambda r:r['weak']>0),('no_weak_head',lambda r:r['weak']==0)]
            if any(pred(r) for r in held)}
    selected.update(name=chose,features=list(FEATURES),label='reference agreement in aligned supplied bars, not probability of printed truth',
                    trained_compositions=sorted({composition(r['score']) for r in train}),
                    calibration_compositions=sorted({composition(r['score']) for r in cal}),
                    protected_metrics=report[chose]['protected'],limitations='historically inspected holdout; no truly unseen corpus; unverified edition differences remain label noise; no per-head probability calibration.')
    (folder/'calibration-model.json').write_text(json.dumps(selected,indent=2),encoding='utf8')
    out=dict(schema=SCHEMA,chosen_on_calibration=chose,excluded={s:dict(Counter(r['label'] for r in d['rows'] if r['label']!='reference_agreement')) for s,d in dat.items()},
             report=report)
    (folder/'calibration-report.json').write_text(json.dumps(out,indent=2),encoding='utf8')
    for n,v in report.items():
        print(n,'cal',v['calibration']['n'],v['calibration']['brier'],v['calibration']['ece10'],
              'protected',v['protected']['n'],v['protected']['brier'],v['protected']['ece10'],v['protected']['nll'])
    print('chosen',chose,'train',len(train),'cal',len(cal),'held',len(held))

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('folder',type=Path)
    calibrate(ap.parse_args().folder)
