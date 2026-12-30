"""Rebuild cached page experiments with the experimental staff support check."""
from multiprocessing import Pool
from select_score import prepare
from read_score import WORK, ROOT, publish, document
from experiments import directory, dev, ranges, pieces, reference
from regress import out, engine, run
from pathlib import Path
from pitch import read_page
import json
import cv2
import sys
import bench
from collections import Counter


def one(path):
    cv2.setNumThreads(1)
    return read_page(cv2.imread(str(path),0),json.loads(path.with_suffix('.fused.json').read_text()),True)


def build(names):
    with Pool(4) as pool:
        for n in names:
            src = 's139' if n in dev else n
            paths = sorted((WORK/'omr/pages'/src).glob('???.png'))
            if n in dev:
                a,b = ranges[int(n[5:])]
                paths = paths[a-1:b]
            pages = pool.map(one,paths)
            if n in dev:
                from select_score import choose
                import tempfile
                with tempfile.TemporaryDirectory(dir=ROOT/'Saved') as tmp:
                    stock = sorted((WORK/'omr/cop'/src).glob('*.musicxml'))[a-1:b]
                    schedule = choose(pages,stock,Path(tmp))
                    document(pages,directory(n)/'consensus',schedule=schedule)
                continue
            pdf = Path('C:/Real/Piano/sheets')/(n+'.pdf')
            if n=='s137':
                publish(pdf,pages)
            else:
                prepare(pdf,pages,sorted((WORK/'omr/cop'/n).glob('*.musicxml')))
            print(n,len(pages),flush=True)


def verify(names):
    for n in names:
        pdf = Path('C:/Real/Piano/sheets')/(n+'.pdf')
        label = 'consensus-' if n in pieces else 'final-'
        notes,events,_ = run(engine,pdf,out,label+n,['-VisualScore'])
        print(n,len(notes.splitlines()),len(events.splitlines()),flush=True)


if __name__=='__main__':
    if sys.argv[1]=='dev':
        build(dev)
        from experiments import evaluate
        evaluate(dev,['dp','consensus'])
    elif sys.argv[1]=='build':
        build(pieces+['s137'])
    elif sys.argv[1]=='verify':
        verify(pieces+['s137','op25no6'])
        from experiments import evaluate
        evaluate(pieces,['consensus'])

