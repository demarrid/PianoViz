"""Re-run existing synthetic scan protocol on verified validation layouts only."""
from joint import prepare,bench,root
import variants,corpus,stress
from verify_variants import verify
from collections import Counter

if __name__=='__main__':
    clean=variants.root
    ids={}
    from shutil import copyfile
    for k in variants.splits['validation']:
        verify(k)
        for n in (str(k)+'a',str(k)+'l'):
            ids[n]='validation'
            copyfile(clean/f'{k}.mid',clean/f'{n}.mid')
    stress.root=clean
    stress.ids=corpus.ids=ids
    stress.stress()
    variants.root=clean/'stress'
    import joint
    joint.root=root/'stress'
    totals=[Counter(),Counter()]
    for n in ids:
        new=prepare(n)
        for aggregate,folder in zip(totals,[variants.root/(n+'_pulse'),new]):
            c=bench.compare(bench.load(clean/(n+'.mid')),bench.load(sorted(folder.glob('*.musicxml'))))[0]
            aggregate.update(c)
            print(bench.line(folder.name,c),flush=True)
    for label,c in zip(['pulse','joint'],totals):
        print(bench.line(label,c),c['exact'],c['bars'])
