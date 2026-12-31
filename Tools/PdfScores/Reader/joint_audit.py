"""Historical comparisons, paired MIDI cross-checks and independent line counts."""
from joint import *
from pulse_audit import audit
from regress import engine,run,out,pieces
from verify_variants import verify
from variants import root as variants
import re

def coverage():
    log=(out/'joint-s137.log').read_text(encoding='utf8',errors='replace')
    counts=[tuple(map(int,m)) for m in re.findall(r'Visual page (\d+): (\d+) bars, (\d+) heads',log)]
    assert [k for k,_,_ in counts]==list(range(1,117))
    written=bench.load(out/'joint-s137.notes')[0]
    original=bench.load(out/'pulse-s137.notes')[0]
    assert [Counter(x.pitch for x in b) for b in written]==[Counter(x.pitch for x in b) for b in original]
    index=systems=0
    rows=[]
    for k,size,heads in counts:
        file=destination('s137')/f'{k:03}.musicxml'
        ms=ET.parse(file).findall('part/measure')
        assert size==len(ms) and heads
        active=[]
        for m in ms:
            if m.find('print') is not None:
                active.append(0)
                assert int(m.findtext('attributes/staves'))==2
            active[-1]+=len(written[index])
            index+=1
        assert min(active)>0
        if k in (107,108): assert len(active)==5
        systems+=len(active)
        img=cv2.imread(str(WORK/f'omr/pages/s137/{k:03}.png'),0)
        # Long horizontal lines in multiple narrow vertical slices, independent of recognition.
        traces=[]
        for strip in np.array_split(img,10,axis=1)[1:-1]:
            strength=(strip<175).mean(1)
            lines=np.flatnonzero(strength>.58)
            runs=np.split(lines,np.flatnonzero(np.diff(lines)>3)+1)
            ys=[np.mean(r) for r in runs if len(r)]
            tops=[]
            for j,y in enumerate(ys[:-4]):
                d=np.diff(ys[j:j+5])
                if min(d)>8 and max(d)<32 and max(d)-min(d)<4 and (not tops or y-tops[-1]>5*np.mean(d)):
                    tops.append(y)
            traces.append(len(tops))
        rows.append([k,len(active),traces])
    print('pages bars systems',len(rows),index,systems,'line count exceptions',[(k,c,t) for k,c,t in rows if 2*c!=Counter(t).most_common(1)[0][0]])
    # Visual count of primary piano systems from joint_review sheets, checking
    # ambiguous page margins at higher resolution. Exclude alternate ossia.
    manual=list(map(int,'45555565665545455545555555555554555555545445445555556455555555555556555566665555555666555555565666655555555555555544'))
    assert [c for k,c,t in rows]==manual
    (root/'coverage.json').write_text(json.dumps(rows))

def historical():
    total=Counter()
    data={}
    for n in pieces:
        folder=prepare(n)
        label='joint-'+n
        notes,events,_=run(engine,Path('C:/Real/Piano/sheets')/(n+'.pdf'),out,label,['-JointScore'])
        c,data[n]=audit(n,folder,ue=out/(label+'.notes'))
        total.update(c)
    print(bench.HEAD,bench.line('UE joint',total),sep='\n')
    (root/'ue.json').write_text(json.dumps(data,indent=1))
    from historical_review import report
    report()
    coverage()

def clean():
    for row in json.loads((variants/'inventory.json').read_text()):
        k=str(row['id'])
        try: refs=verify(k)
        except (ValueError,UnboundLocalError) as e:
            print('review',k,e)
            continue
        for size in 'al':
            n=k+size
            dest=prepare(n)
            for f in (variants/(n+'_pulse'),dest):
                C=[bench.compare(bench.load(r),bench.load(sorted(f.glob('*.musicxml'))))[0] for r in refs]
                for midi,c in zip(refs,C):
                    print(bench.line(f.name+' '+midi.stem,c),c['exact'],c['bars'],flush=True)

def ablate():
    totals=defaultdict(Counter)
    oracle=np.zeros(4)
    for n in pieces:
        R,_=pulse.truth(n)
        H,_=bench.load(sorted(pulse.target(n).glob('*.musicxml')))
        links={j:i for i,a,j,b in bench.align(R,H) if a==b==1}
        j=-1
        for *_,bars in pages(n):
            for _,nodes,L,opts in bars:
                j+=1
                if len(opts)<2 or j not in links: continue
                ref=R[links[j]]
                scores=np.array([pulse.labels(ref,[bench.Note(o,a['h']['dur'],a['p'],int(v),a['h']['staff']) for a,o,v in zip(nodes,t,w)]) for _,t,w,_ in opts])
                oracle+=[1,len(opts),len(ref)*(max(scores[:,0])-scores[0,0]),max(scores[:,2])-scores[0,2]]
        for mode in modes:
            f=pulse.target(n) if mode=='pulse' else destination(n) if mode=='joint' else prepare(n,mode)
            c=bench.compare(pulse.truth(n),bench.load(sorted(f.glob('*.musicxml'))),n=='op25no5')[0]
            totals[mode].update(c)
            print(bench.line(n+' '+mode,c),c['exact'],c['strict'],flush=True)
    print('Oracle bars options strict gain exact gain',oracle)
    print(bench.HEAD)
    for mode,c in totals.items(): print(bench.line(mode,c),c['exact'],c['strict'])

def regression():
    for n in [*pieces,'s137']:
        pdf=Path('C:/Real/Piano/sheets')/(n+'.pdf')
        run(engine,pdf,out,'jointbaseline-'+n,['-PulseScore'])
    run(engine,Path('C:/Real/Piano/sheets/s137.pdf'),out,'joint-s137',['-JointScore'])
    for mode in ['Pulse','Joint','Visual']:
        a,b,_=run(engine,Path('C:/Real/Piano/sheets/s137.pdf'),out,'stroke-'+mode,['-'+mode+'Score','-StrokeAudit'])
        print(mode,len(a.splitlines()),len(b.splitlines()))
        print([s for s in (out/f'stroke-{mode}.log').read_text(encoding='utf8',errors='replace').splitlines() if 'StrokeAudit written' in s])

if __name__=='__main__':
    for arg in sys.argv[1:]: {'regression':regression,'historical':historical,'clean':clean,'ablate':ablate,'coverage':coverage}[arg]()
