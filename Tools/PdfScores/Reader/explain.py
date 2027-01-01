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
    args=ap.parse_args()
    run=json.loads((args.folder/'run.json').read_text())
    exact_bars.prepare(exact_bars.HERE,run['data'],True)
    import ambiguity
    reading=exact_bars.R.evidence.load(args.folder/(args.score.replace(':','_')+'.pkl'))
    if args.index<0 or args.index>=len(reading['bars']):raise ValueError('Read bar index outside score')
    trace=ambiguity.capture(reading,args.index,not args.no_replay,args.k)
    args.output.write_text(json.dumps(trace,indent=2,allow_nan=False),encoding='utf8')
    if args.overlay:ambiguity.overlay(reading['pngs'][trace['page']],trace,args.overlay)

if __name__=='__main__':main()
