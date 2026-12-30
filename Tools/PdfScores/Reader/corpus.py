"""Small composition-disjoint public-domain benchmark. No performances."""
import subprocess, re, json, hashlib, sys, time
from read_score import ROOT, TARGET, recognize, document
import bench, pymupdf
root = ROOT/'Saved/Omr/mutopia'
ids = {70:'validation',71:'validation',73:'validation',72:'blind',68:'blind',
       356:'blind',357:'blind',358:'blind'}

def fetch(url):
    return subprocess.check_output(['curl.exe','-fsSL','--retry','2','--max-time','45',url])

def acquire():
    root.mkdir(exist_ok=True)
    rows=[]
    for k,split in ids.items():
        url=f'https://www.mutopiaproject.org/cgibin/piece-info.cgi?id={k}'
        page=fetch(url).decode()
        bach=k<100
        edition='Bach-Gesellschaft' if bach else 'Schirmer, 1918, and Breitkopf &amp; Härtel, 1878'
        if 'Source:</b> '+edition+'</td>' not in page or '#publicdomain">Public Domain</a>' not in page:
            raise ValueError(url)
        row=dict(id=k,split=split,source=url,composer='J.S. Bach' if bach else 'W.A. Mozart',
                 work=page.split('<title>')[1].split(', by')[0],
                 movement='single' if bach else str(k-355),edition=edition.replace('&amp;','&'),
                 license='Mutopia Public Domain',quality='clean LilyPond',truth='symbolic MIDI, check repeats',
                 difficulty='two independent voices' if bach else 'Classical sonata, ornaments and repeats')
        for ext,suffix in [('pdf','-a4.pdf'),('mid','.mid')]:
            link=re.search(r'href="(https://www.mutopiaproject.org/ftp/[^"]+'+re.escape(suffix)+')"',page)[1]
            data=fetch(link)
            path=root/f'{k}.{ext}'
            path.write_bytes(data)
            row[ext]=link
            row[ext+'_sha256']=hashlib.sha256(data).hexdigest()
        with pymupdf.open(root/f'{k}.pdf') as doc:
            row['pages']=len(doc)
        row['midi_bars']=len(bench.load(path)[0])
        rows.append(row)
        print(k,row['pages'],row['midi_bars'],flush=True)
    (root/'inventory.json').write_text(json.dumps(rows,indent=2))

def prepare(split):
    import torch, tempfile
    from select_score import choose
    sys.path.insert(0,str(TARGET/'src'))
    from copisteria import read,pipeline
    from copisteria.paths import EVIDENCE
    torch.set_num_threads(3)
    model=read.load_model(EVIDENCE,'cuda')
    for k,s in ids.items():
        if s!=split: continue
        t=time.monotonic()
        pdf=root/f'{k}.pdf'
        pages=list(recognize(pdf,device='cuda'))
        with tempfile.TemporaryDirectory(dir=root) as tmp,pymupdf.open(pdf) as doc:
            from pathlib import Path
            folder=Path(tmp)
            files=[]
            for i,p in enumerate(doc):
                z=3508/max(p.rect.width,p.rect.height)
                png=folder/f'{i}.png'
                p.get_pixmap(matrix=pymupdf.Matrix(z,z),colorspace=pymupdf.csGRAY).save(str(png))
                xml=png.with_suffix('.musicxml')
                xml.write_text(pipeline.transcribe(png,model,device='cuda'),encoding='utf8')
                files.append(xml)
            document(pages,root/str(k),schedule=choose(pages,files,folder))
        print(k,len(pages),round(time.monotonic()-t,2),torch.cuda.max_memory_allocated()//2**20,flush=True)

if __name__=='__main__':
    for arg in sys.argv[1:]:
        acquire() if arg=='fetch' else prepare(arg)
