"""Read the second (Mutopia) engraving of the Pathetique and compare it with its own MIDI.

  python engravings.py [299 295 296]"""
import sys
import bench, clock_score as S, clockread as R, joint
from edition_review import ids, midi_grid, base
from collections import Counter
if __name__=='__main__':
    T={'clock':Counter(),'joint':Counter()}
    for k in ([int(a) for a in sys.argv[1:]] or ids):
        pdf=base/f'{k}.pdf'; p=S.render(pdf); S.collect(p); b,L,i=R.read(p); out=base/f'{k}_clock'; S.document(L,i,out)
        for n,f in (('clock',out),('joint',joint.destination(str(pdf)))):
            c,w,_=bench.compare(midi_grid(k),bench.load(sorted(f.glob('*.musicxml')), True)); T[n].update(c); print(bench.line(f'{k} {n}',c),c['exact'],c['bars'],dict(w),flush=True)
    for n,c in T.items(): print(bench.line(n,c),c['exact'],c['bars'])
