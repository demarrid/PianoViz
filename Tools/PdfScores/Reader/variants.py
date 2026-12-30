"""Matched layouts. Keep a composition in one split, even across source revisions."""
import hashlib, json, re, sys
import corpus, bench, pymupdf
from pulse import refine

root = corpus.root.parent/'variants'
splits = {'validation':[58,67], 'blind':[55,61,62,59,174]}

def acquire(k,split):
    url=f'https://www.mutopiaproject.org/cgibin/piece-info.cgi?id={k}'
    page=corpus.fetch(url).decode()
    if not all(s in page for s in ('Source:</b> Bach-Gesellschaft</td>', '#publicdomain">Public Domain</a>', '<title>Invention ')):
        print('excluded',k)
        return
    base=re.search(r'href="(https://www.mutopiaproject.org/ftp/BachJS/BWV\d+/bach-invention-\d+/bach-invention-\d+)\.mid"',page)[1]
    row=dict(id=k,composer='J.S. Bach',work=base.split('/')[-3],movement='single',split=split,
             edition='Bach-Gesellschaft',source=url,license='Mutopia Public Domain',
             quality='clean LilyPond',difficulty='two independent voices',truth='symbolic MIDI')
    for suffix,name in [('-a4.pdf',f'{k}a.pdf'),('-let.pdf',f'{k}l.pdf'),('.mid',f'{k}.mid'),('.ly',f'{k}.ly')]:
        link=base+suffix
        if '"'+link+'"' not in page:
            raise ValueError(link)
        data=corpus.fetch(link)
        path=root/name
        path.write_bytes(data)
        rec=row[name]=dict(url=link,sha256=hashlib.sha256(data).hexdigest())
        if name.endswith('.pdf'):
            with pymupdf.open(path) as doc:
                rec['pages']=len(doc)
        if name.endswith('.mid'):
            rec['grid_bars']=len(bench.load(path)[0])
    print(k,row['work'],flush=True)
    return row

if __name__=='__main__':
    root.mkdir(exist_ok=True)
    if sys.argv[1]=='fetch':
        rows=[acquire(k,s) for s,ids in splits.items() for k in ids]
        (root/'inventory.json').write_text(json.dumps(list(filter(None,rows)),indent=2))
    else:
        corpus.root=root
        corpus.ids={str(r['id'])+size:r['split'] for r in json.loads((root/'inventory.json').read_text()) for size in 'al'}
        for split in sys.argv[1:]:
            corpus.prepare(split)
            for n,s in corpus.ids.items():
                if s==split:
                    refine(root/n,root/(n+'_pulse'))
