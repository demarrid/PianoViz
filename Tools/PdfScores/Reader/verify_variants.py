"""Independent symbolic render for simple two-voice relative LilyPond sources.
Never use agreement of two renders as evidence of independent editions.
"""
import re, struct, hashlib, json
from pathlib import Path
from collections import Counter
from variants import root, bench

def voice(anchor,text,beats):
    step=21+7*len(anchor)
    t=0
    events=[]
    tie=False
    text=re.sub(r'\|?\s*%\s*bar\s+\d+[^\n]*','|',text)
    text=re.sub(r'%[^\n]*','',text)
    text=re.sub(r'\\(?:set|key|time)\b[^\n|]*','',text)
    text=re.sub(r'\\bar\s+"[^"]*"','',text)
    scale=1
    for line in text.split('|'):
        if not line.strip(): continue
        line=line.replace('!','')

        line=line.split('%')[0]
        line=re.sub(r'\\clef\s+"?\w+"?|\\bar\s+"[^"]+"|\\[a-zA-Z]+',' ',line)
        line=re.sub(r'[\[\]()|_!^]',' ',line)
        if '~' in line: line=line.replace('~',' ~ ')
        # Expand a chord into simultaneous starts, advancing once at its last head.
        line=re.sub(r'<([^<>]+)>(\d+)',lambda m:' '.join(x+m[2]+('+' if i+1<len(m[1].split()) else '') for i,x in enumerate(m[1].split())),line)
        start=t
        for token in line.split():
            if token=='TRIPLET':
                scale=2/3
                continue
            if token=='END':
                scale=1
                continue
            if token=='~':
                tie=True
                continue
            simultaneous=token.endswith('+')
            token=token.rstrip('+')
            m=re.fullmatch(r"([a-gRr])(is|es|s)?([,']*)(\d+)?(\.?)",token)
            if not m: raise ValueError(token)
            note,acc,shift,num,dot=m.groups()
            if num: dur=1920//int(num)*(3 if dot else 2)//2
            ticks=round(scale*dur)
            if note.lower()!='r':
                delta='cdefgab'.index(note)-step%7
                step+=(delta+3)%7-3+7*(shift.count("'")-shift.count(','))
                pitch=12*(step//7+1)+[0,2,4,5,7,9,11][step%7]+{None:0,'s':-1,'es':-1,'is':1}[acc]
                if tie:
                    if events[-1][2]!=pitch or events[-1][1]!=t: raise ValueError('tie mismatch')
                    events[-1][1]+=ticks
                    tie=False
                else: events.append([t,t+ticks,pitch])
            if not simultaneous: t+=ticks
        if t-start!=beats: raise ValueError((line,t-start,beats))
    if not events or tie: raise ValueError('incomplete voice')
    return events

def delta(n):
    out=[n&127]
    while n>127:
        n>>=7
        out.insert(0,128|(n&127))
    return bytes(out)

def render(k):
    text=(root/f'{k}.ly').read_text(encoding='utf8')
    a,b=map(int,re.search(r'\\time\s+(\d+)/(\d+)',text).groups()) if '\\time' in text else (4,4)
    # Unmeasured grace groups have zero score duration. This renderer is
    # rejected unless both parts agree with the complete published MIDI.
    text=re.sub(r'\\grace\s*\{[^{}]*\}','',text)
    text=re.sub(r'\\times\s+2/3\s*\{([^{}]*)\}',r' TRIPLET \1 END ',text)
    voices=re.findall(r"\\relative\s+c('*)\s*\{([^{}]+)\}",text)
    if len(voices)!=2: raise ValueError('unsupported voice syntax')
    data=b'MThd'+struct.pack('>IHHH',6,1,2,480)
    for ch,(anchor,body) in enumerate(voices):
        track=b'\0\xff\x58\x04'+bytes([a,b.bit_length()-1,24,8])
        time=0
        stream=[]
        for on,end,pitch in voice(anchor,body,1920*a//b):
            stream.extend([(on,144+ch,pitch,76),(end,128+ch,pitch,0)])
        for stamp,status,pitch,velocity in sorted(stream):
            track+=delta(stamp-time)+bytes([status,pitch,velocity])
            time=stamp
        track+=b'\0\xff\x2f\0'
        data+=b'MTrk'+struct.pack('>I',len(track))+track
    path=root/f'{k}-check.mid'
    path.write_bytes(data)
    return path

def verify(k):
    row=next(r for r in json.loads(Path(__file__).with_name('joint_inventory.json').read_text()) if str(r['id'])==str(k))
    for file in (f'{k}.mid',f'{k}.ly',f'{k}a.pdf',f'{k}l.pdf'):
        if hashlib.sha256((root/file).read_bytes()).hexdigest()!=row[file]['sha256']:
            raise ValueError('source hash mismatch '+file)
    src=root/f'{k}.mid'
    alt=render(k)
    def signature(path):
        bars,lengths=bench.read_midi(path)
        return lengths,[Counter((x.pitch,round(x.on*480),round(x.dur*480)) for x in bar) for bar in bars]
    a,b=signature(src),signature(alt)
    # Mutopia 55 has a written unmeasured grace in voice one before
    # the last bar. The published render steals time from its predecessor.
    if str(k)=='55' and a!=b:
        written=bench.read_midi(alt)[0]
        printed=bench.read_midi(src)[0]
        previous=[x for x in written[-2] if x.voice[0]==0][-1]
        normal,grace=[x for x in printed[-2] if x.voice[0]==1][-2:]
        if (previous.pitch==normal.pitch==grace.pitch and previous.on==normal.on
                and abs(normal.on+normal.dur-grace.on)<1/96 and abs(grace.on+grace.dur-4)<1/96):
            for x in (normal,grace):
                a[1][-2].subtract([(x.pitch,round(x.on*480),round(x.dur*480))])
            a[1][-2].update([(previous.pitch,round(previous.on*480),round(previous.dur*480))])
    if a!=b:
        alt.unlink()
        raise ValueError(('quarantine',k,len(a[1]),len(b[1]),[i+1 for i,(x,y) in enumerate(zip(a[1],b[1])) if x!=y]))
    print(k,'verified',len(a[1]),sum(map(lambda c:c.total(),a[1])),hashlib.sha256(alt.read_bytes()).hexdigest())
    dest=root/f'{k}-piano.mid'
    alt.replace(dest)
    return src,dest

if __name__=='__main__':
    import sys
    from joint import destination
    for k in sys.argv[1:]:
        for midi in verify(k):
            for size in 'al':
                n=k+size
                for folder in [root/(n+'_pulse'),destination(n)]:
                    c=bench.compare(bench.load(midi),bench.load(sorted(folder.glob('*.musicxml'))))[0]
                    print(bench.line(midi.stem+' '+folder.name,c))
