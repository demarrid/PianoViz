"""Explain one saved census bar, using only the supplied optical evidence.

python explain.py RUN SCORE READ_INDEX output.json [--overlay output.png]
A read index is the physical zero-based bar position, not a reference label.
"""
import argparse,json
from pathlib import Path
import exact_bars

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('folder',type=Path);ap.add_argument('score');ap.add_argument('index',type=int)
    ap.add_argument('output',type=Path);ap.add_argument('--overlay',type=Path)
    ap.add_argument('--no-replay',action='store_true');ap.add_argument('--k',type=int,choices=range(0,6),default=3)
    ap.add_argument('--calibration',type=Path,help='Optional reference-agreement model created by calibration.py; never affects export.')
    args=ap.parse_args()
    if args.calibration and args.k!=5: ap.error('--calibration requires --k 5 (the measured search)')
    run=json.loads((args.folder/'run.json').read_text())
    exact_bars.prepare(exact_bars.HERE,run['data'],True)
    import ambiguity
    reading=exact_bars.R.evidence.load(args.folder/(args.score.replace(':','_')+'.pkl'))
    if args.index<0 or args.index>=len(reading['bars']):raise ValueError('Read bar index outside score')
    trace=ambiguity.capture(reading,args.index,not args.no_replay,args.k)
    if args.calibration:
        import calibration
        model=json.loads(args.calibration.read_text(encoding='utf8'))
        if model.get('schema')!=calibration.SCHEMA: raise ValueError('Unsupported calibration schema')
        h=[float(h.conf) for e in reading['info']['events'][args.index] for h in e.heads]
        search=trace['nbest_final_events']
        row=dict(cost=trace['chosen_cost'],n=len(trace['chosen']),heads=len(h),
                 minimum_conf=min(h,default=1.),mean_conf=sum(h)/len(h) if h else 1.,
                 weak=sum(v<.5 for v in h),margin=search.get('margin'),stats=search['stats'])
        trace['reference_agreement_confidence']=dict(probability=float(calibration.predict(model,[row])[0]),
                    scope=model['label'],limitations=model['limitations'])
    args.output.write_text(json.dumps(trace,indent=2,allow_nan=False),encoding='utf8')
    if args.overlay:ambiguity.overlay(reading['pngs'][trace['page']],trace,args.overlay)

if __name__=='__main__':main()
