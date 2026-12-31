"""Second engraving and symbolic MIDI for Beethoven. Historical evaluation only."""
import corpus, re, hashlib,json,bench,pymupdf
base=corpus.root.parent/'edition-review'
ids=[299,295,296]
def fetch():
    base.mkdir(exist_ok=True)
    rows=[]
    for k in ids:
        url=f'https://www.mutopiaproject.org/cgibin/piece-info.cgi?id={k}'
        page=corpus.fetch(url).decode()
        source=page.split('Source:</b> ')[1].split('</td>')[0]
        print(k,source,flush=True)
        if not ('#publicdomain">Public Domain</a>' in page and 'Pathétique' in page and '1908' in source and 'Berners' in source):
            raise ValueError(url)
        row=dict(id=k,source=source,url=url,license='Mutopia Public Domain',split='historical')
        for ext,suffix in [('pdf','-a4.pdf'),('mid','.mid')]:
            link=re.search(r'href="(https://www.mutopiaproject.org/ftp/[^"]+'+re.escape(suffix)+')"',page)[1]
            data=corpus.fetch(link)
            path=base/f'{k}.{ext}'
            path.write_bytes(data)
            row[ext]=dict(url=link,sha256=hashlib.sha256(data).hexdigest())
        with pymupdf.open(base/f'{k}.pdf') as doc: row['pages']=len(doc)
        row['bars']=len(bench.load(path)[0])
        rows.append(row)
    (base/'sources.json').write_text(json.dumps(rows,indent=2))


def midi_grid(k):
    bars,lengths=bench.load(base/f'{k}.mid')
    if k!=296: return bars,lengths
    # The Rondo opens with three eighths before the first printed barline.
    assert set(lengths)=={4.}
    out=[bench.Bar()]
    for _,x in bench.join(bars,lengths,0,len(bars)):
        i=max(0,1+int((x.on-1.5+1e-8)//4))
        while len(out)<=i: out.append(bench.Bar())
        out[i].append(x._replace(on=x.on-(1.5+4*(i-1) if i else 0)))
    return out,[1.5]+[4.]*(len(out)-1)

def match(ref,hyp):
    stats,_,rows=bench.compare(ref,hyp)
    return {i:(j,'exact' if x==y==hits else 'different') for i,a,j,b,x,y,_,hits in rows if a==b==1},stats

def compare():
    import joint
    from pathlib import Path
    manifest=json.loads(Path(__file__).with_name('beethoven_sources.json').read_text())
    old=bench.load(base.parent/'regression/joint-op13no8.notes')[0]
    baseline=json.loads((base.parent/'joint/ue.json').read_text())['op13no8']
    links={i:int(j) for j,i in baseline['links'].items()}
    rows=[]
    offset=0
    for m,k in enumerate(ids,1):
        for ext in ['mid','pdf']:
            if hashlib.sha256((base/f'{k}.{ext}').read_bytes()).hexdigest()!=manifest[m-1][ext]['sha256']:
                raise ValueError('Changed source')
        ref=symbolic_midi(m)
        alt=midi_grid(k)
        mapping,stats=match(ref,alt)
        print(k,'reference pair',stats['exact'],stats['bars'],flush=True)
        files=sorted(joint.destination(str(base/f'{k}.pdf')).glob('*.musicxml'))
        second={}
        if len(files)==manifest[m-1]['pages']:
            second,c=match(alt,bench.load(files))
            print(k,'second PDF vs matched MIDI',c['exact'],c['bars'])
        for i in range(len(ref[0])):
            j,agreement=mapping.get(i,(None,'unresolved'))
            h=links.get(offset+i)
            cross='unresolved'
            if j is not None and h is not None:
                notes=old[h]
                target=alt[0][j]
                pairs=bench.pair(list(enumerate(notes)),list(enumerate(target)),bench.TIGHT)
                cross='exact' if len(notes)==len(target)==len(pairs) else 'different'
            row=dict(bar=offset+i+1,movement=m,midi_bar=None if j is None else j+1,
                     legacy=baseline['primary'][offset+i],reference_pair=agreement,
                     old_reading_vs_midi=cross,new_pdf_vs_midi=second.get(j,(None,'unresolved'))[1])
            rows.append(row)
            if row['bar'] in (86,151,210,338,552): print(row)
        offset+=len(ref[0])
    assert offset==len(baseline['primary'])
    print(bench.Counter(r['reference_pair'] for r in rows if r['legacy']!='exact'))
    (base/'comparison.json').write_text(json.dumps(rows,indent=1))

def symbolic_midi(m):
    """Render the existing local XML attack grid for MIDI-to-MIDI QA only.
    Retain XML boundaries separately. This derivative is the original reference family.
    """
    import struct
    from verify_variants import delta
    ref=bench.load(base.parent/f'work/refs/op13no8_{m}.xml')
    ppq=10080
    expected=sorted((round(x.on*ppq),x.pitch,round(x.dur*ppq)) for _,x in bench.join(*ref,0,len(ref[0])))
    lanes=[]
    for start,p,dur in expected:
        if dur<=0: raise ValueError('zero duration')
        for held,events in lanes:
            if held.get(p,0)<=start: break
        else:
            held,events={},[]
            lanes.append((held,events))
        held[p]=start+dur
        events.extend([(start,144,p,72),(start+dur,128,p,0)])
    data=b'MThd'+struct.pack('>IHHH',6,1,len(lanes),ppq)
    for ch,(_,events) in enumerate(lanes):
        if ch>=9: raise ValueError('channel overflow')
        t=0
        track=bytearray()
        for stamp,status,p,vel in sorted(events):
            track.extend(delta(stamp-t)+bytes([status+ch,p,vel]))
            t=stamp
        track.extend(bytes([0,255,47,0]))
        data+=b'MTrk'+struct.pack('>I',len(track))+track
    path=base/f'xml-grid-{m}.mid'
    path.write_bytes(data)
    raw=bench.read_midi(path)
    actual=sorted((round(x.on*ppq),x.pitch,round(x.dur*ppq)) for _,x in bench.join(*raw,0,len(raw[0])))
    if actual!=expected: raise ValueError('MIDI round trip mismatch')
    print('Checked MIDI attacks',m,len(actual))
    # Use original grid and grace annotations after the lossless attack check.
    return ref

def recognize():
    import joint,pulse
    corpus.root=base
    corpus.ids={k:'historical' for k in ids}
    corpus.prepare('historical')
    for k in ids:
        pdf=base/f'{k}.pdf'
        pulse.refine(base/str(k),joint.pdf_cache(pdf,'_pulse'))
        joint.prepare(str(pdf))

if __name__=='__main__':
    import sys
    for action in sys.argv[1:] or ['compare']:
        {'fetch':fetch,'recognize':recognize,'compare':compare}[action]()
