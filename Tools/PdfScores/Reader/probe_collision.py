"""Reproduce the bounded collision probe on already-authorized local images.
No new score/model retrieval. Independent evidence/geometry for each arm.
"""
import argparse, json, time, sys, shutil, statistics
from pathlib import Path
from collections import Counter
import exact_bars

def no_class_candidate(trace):
    """Upper bound from exact A expanded-context output.
    C/D use the identical radius-one cells and classifier pass; secondary
    score in A rounded to .001 so allow upper rounding error. A's ink or
    size failures cannot pass C's strictly stronger gate. Reconsider all
    duplicates because a C-only gate may reject their earlier A competitor. D's
    separate same-cell branch requires an anomalously short measure.
    """
    for t in trace:
        sp=t['staff_space']
        hs=[m['box'][3]-m['box'][1] for m in t['accepted'] if m['cls']=='measure' and m['score']>.4]
        full=[h for h in hs if h>2*sp]
        typical=statistics.median(full) if full else 4*sp
        if any(h<.5*typical for h in hs):
            return False
        if any(r['cls'].split('_')[0] in ('note','rest','accid') and r['reason'] in ('candidate','classifier-score','duplicate')
               and (r['score']+.00051)/max(r['objectness'],1e-6) >= .34949 for r in t['raw']):
            return False
    return True


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('output',type=Path)
    ap.add_argument('--data',type=Path,required=True)
    ap.add_argument('--only',required=True)
    ap.add_argument('--runtime',type=Path,required=True)
    ap.add_argument('--device',default='cuda')
    ap.add_argument('--pages-limit',type=int,default=0)
    ap.add_argument('--variants',default='A,B')
    ap.add_argument('--reuse-trace',type=Path,help='Previously fresh A evidence and trace; prove C/D has no eligible class-only or anomalous measure candidate before reusing identical base')
    args=ap.parse_args()
    sys.dont_write_bytecode=True
    import setup_reader
    setup_reader.TARGET=args.runtime
    exact_bars.prepare(exact_bars.HERE,args.data,True)
    import detector_collision as probe, evidence, pdfpages, clockread
    evidence.TARGET=args.runtime
    engine=evidence.Engine(args.device)
    names=args.only.split(',')
    pages=sorted(set(p for n in names for p in clockread.sources(n)),key=str)
    if args.pages_limit:
        pages=pages[:args.pages_limit]
    total=Counter(); start=time.monotonic()
    for i,p in enumerate(pages):
        relative=clockread.cached(p).relative_to(clockread.CACHE)
        trace_path=args.output/'trace'/relative.with_suffix('.json')
        if trace_path.exists() and all((args.output/f'evidence-{a}'/relative).exists() for a in ['base',*args.variants.split(',')]):
            continue
        if args.reuse_trace and args.variants=='C,D':
            original=args.reuse_trace/'trace'/relative.with_suffix('.json')
            oldbase=args.reuse_trace/'evidence-base'/relative
            if original.exists() and oldbase.exists():
                a=json.loads(original.read_text())['A']['trace']
                if no_class_candidate(a):
                    for arm in ('base','C','D'):
                        dst=args.output/f'evidence-{arm}'/relative
                        dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(oldbase,dst)
                    trace_path.parent.mkdir(parents=True,exist_ok=True)
                    trace_path.write_text(json.dumps({arm:dict(trace=a,added=[],seconds=0.,source='fresh A trace proves no eligible C/D candidate') for arm in ('C','D')}))
                    total['proved_same_base']+=1
                    print(f'{i+1}/{len(pages)} {relative} no eligible class-only or tiny-measure candidate in fresh A trace',flush=True)
                    continue
        gray=pdfpages.picture(p)
        result={}
        paired=None;start_pair=time.monotonic()
        if args.variants=='C,D':
            pair_base,paired=probe.paired_classes(engine,gray)
        for ai,a in enumerate(args.variants.split(',')):
            t=start_pair if paired is not None else time.monotonic()
            if paired is None:
                base, changed, trace, fused=probe.page(engine,gray,a)
            else:
                base=pair_base;changed,trace,fused=paired[a]
            old=args.output/'evidence-base'/relative
            if ai==0:
                evidence.save(old,base)
            elif evidence.load(old)['dets']!=base['dets']:
                raise RuntimeError('Base fresh detections differed between A and B')
            evidence.save(args.output/f'evidence-{a}'/relative,changed)
            result[a]=dict(trace=trace,added=fused,seconds=time.monotonic()-t)
            total[a+'_added']+=len(fused)
            total[a+'_raw']+=sum(len(q['raw']) for q in trace)
        trace_path.parent.mkdir(parents=True,exist_ok=True)
        trace_path.write_text(json.dumps(result))
        total['pages']+=1
        print(f'{i+1}/{len(pages)} {relative} added={[(a,len(v["added"])) for a,v in result.items()]} wall={time.monotonic()-start:.1f}s',flush=True)
    args.output.mkdir(parents=True,exist_ok=True)
    (args.output/'probe-summary.json').write_text(json.dumps(dict(scheme=probe.SCHEMA,counts=dict(total),wall=time.monotonic()-start,names=names),indent=2))
    print(dict(total),flush=True)

if __name__=='__main__':
    main()

