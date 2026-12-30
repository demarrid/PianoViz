"""Composition-separated experiments. Run from the project root."""
from collections import Counter
import json
from pathlib import Path
import sys
import bench
from read_score import ROOT, WORK, document, publish, recognize
from regress import pieces, out

refs = dict(zip(pieces, [['op25no5.xml'], [f'op13no8_{k}.xml' for k in (1,2,3)],
                         ['s141no6.xml'], ['sospiro.mid'], ['liebestraum.xml']]))
ranges = {1:(3,4),3:(11,14),4:(15,28),5:(29,39),9:(72,84),10:(85,96),11:(97,105)}
dev = [f's139_{k}' for k in ranges]
refs.update({n:[n+'.xml'] for n in dev})


def reference(n):
    return bench.load([WORK/'refs'/r for r in refs[n]])


def directory(n):
    return ROOT/'Saved/Omr/experiments'/n


def generate(n, quick=False):
    import cv2
    from pitch import read_page
    src = 's139' if n in dev else n
    cache = WORK/'omr/pages'/src
    numbers = range(1,len(list(cache.glob('???.png')))+1)
    if n in dev:
        a,b = ranges[int(n[5:])]
        numbers = range(a,b+1)
    pages = []
    for i in numbers:
        if quick:
            import pickle
            with (WORK/f'v/geometry/{src}/{i:03}.pkl').open('rb') as f:
                pages.append(pickle.load(f))
        else:
            pages.append(read_page(cv2.imread(str(cache/f'{i:03}.png'),0),
                                   json.loads((cache/f'{i:03}.fused.json').read_text())))
    if n not in dev:
        publish(Path('C:/Real/Piano/sheets')/(n+'.pdf'),pages)
    for mode in ['equal','values','no_ties','dp']:
        document(pages,directory(n)/mode,mode,mode!='no_ties')


def evaluate(names, modes):
    totals = {mode:Counter() for mode in modes}
    print(bench.HEAD)
    for n in names:
        ref = reference(n)
        for mode in modes:
            if n not in dev and mode in ['app','rules','raw','visual','hybrid','final','consensus']:
                files = [out/f'{mode}-{n}.notes']
            else:
                base = WORK/'omr/cop'/n if mode=='cop' else directory(n)/mode
                files = sorted(base.glob('*.musicxml'))
            assert files, (mode,n)
            hyp = bench.load(files)
            c,why,per = bench.compare(ref,hyp,n=='op25no5')
            print(bench.line(n+' '+mode,c),dict(why),c['ref'],c['read'],c['outside'],flush=True)
            totals[mode].update(c)
    for mode,c in totals.items():
        print(bench.line('ALL '+mode,c), 'voice pairs',c['voice_ok'],c['voice_pairs'],flush=True)


if __name__ == '__main__':
    names = dev if sys.argv[1]=='dev' else pieces
    if sys.argv[2]=='generate':
        for n in names:
            generate(n,'--local-geometry' in sys.argv)
    else:
        evaluate(names,sys.argv[2:])

