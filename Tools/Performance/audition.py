"""The listening page for sounds: Saved/Sound/Listening/index.html. It stays on this computer.

  python audition.py NAME ...    passages of some recordings, by a part of their file name
  python audition.py -all        every recording with a fitted sound
  python audition.py -sweeps     each main control from one end to the other

Felt plays the recording's own notes, timing, loudness and pedal (replay.py). Everything is set to the same loudness. The page hides which
of the two is Neutral and which is the fitted sound until the listener has chosen."""
import base64, json, random, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from scipy import signal
from scipy.io import wavfile
import bench, listen, match, replay, sounds

OUT = bench.HOME/'Listening'
RATE, SECONDS, LOUDNESS = 48000, 24., -20.


def lufs(x):
    """Integrated loudness after ITU-R BS.1770, gates included. x is (2, n) at 48 kHz."""
    y = signal.lfilter([1.53512485958697, -2.69169618940638, 1.19839281085285], [1, -1.69065929318241, .73248077421585], x, axis=1)
    y = signal.lfilter([1, -2, 1], [1, -1.99004745483398, .99007225036621], y, axis=1)
    n, hop = int(.4*RATE), int(.1*RATE)
    c = np.cumsum(np.pad((y.astype('f8')**2).sum(0), (1, 0)))
    at = np.arange(0, max(1, len(c)-n), hop); e = (c[np.minimum(at+n, len(c)-1)]-c[at])/n
    level = lambda v: -.691+10*np.log10(v.mean()+1e-15)
    e = e[e > 10**((-70+.691)/10)]
    return level(e[e > 10**((level(e)-10+.691)/10)]) if len(e) else -70.


def same(x, fade=.25):
    """The loudness of all the others, faded at both ends. Nothing is limited: a passage that would clip is an error."""
    x = x*10**((LOUDNESS-lufs(x))/20)
    w = np.ones(x.shape[1]); k = int(fade*RATE); w[:k] = np.linspace(0, 1, k); w[-k:] = np.linspace(1, 0, k)
    return x*w


def packed(x, kbps=192):
    """AAC in a data address, so the page needs no server."""
    peak = np.abs(x).max()
    if peak > .99:
        raise RuntimeError(f'A passage peaks at {20*np.log10(peak):.1f} dBFS')
    OUT.mkdir(parents=True, exist_ok=True)
    wav = OUT/f'{random.randrange(1 << 40):x}.wav'; m4a = wav.with_suffix('.m4a')
    wavfile.write(wav, RATE, (x.T*32767).astype('<i2'))
    subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', str(wav), '-c:a', 'aac', '-b:a', f'{kbps}k', str(m4a)], check=True)
    data = base64.b64encode(m4a.read_bytes()).decode(); wav.unlink(); m4a.unlink()
    return 'data:audio/mp4;base64,'+data


def places(path, fit):
    """Where to listen: once in the half the fit has heard, twice in the other, the last time with the end of the piece."""
    notes, _ = replay.heard(path)
    first, last = float(notes['event_time'].min()), float(notes['event_time'].max())
    end = len(listen.samples(path, 8000))/8000
    mid = (first+min(last+1.5, end))/2
    t = np.unique(notes['event_time'])
    start = lambda s: float(t[np.searchsorted(t, s)])-.15
    return [('From the half the fit was made on', start(first+(mid-first)*.45)), ('From the half the fit never heard', start(mid+(last-mid)*.3)), ('The end, which the fit never heard', start(max(mid+1, last+4-SECONDS)))], end


def passage(path, fit, engine, title, a, end):
    notes, _ = replay.heard(path)
    b = min(end, a+SECONDS); lead = min(3., a)
    ev = replay.write(replay.events(notes, a-lead, b+.5), bench.HOME/f'replays/listen-{path.stem}-{a:.0f}.txt')
    need = int((b-a)*RATE)
    cut = lambda x: np.pad(x[:, int(lead*RATE):int(lead*RATE)+need], ((0, 0), (0, max(0, need-(x.shape[1]-int(lead*RATE))))))
    return dict(title=title, at=f'{int(a)//60}:{int(a)%60:02d}', recording=packed(same(listen.samples(path, RATE, 2)[:, int(a*RATE):int(b*RATE)])),
                neutral=packed(same(cut(engine.render(ev, '1')))), fitted=packed(same(cut(engine.render(ev, fit['sound'])))))


def recording(path):
    fit = json.loads((sounds.FITS/f'{path.stem}.json').read_text('utf8'))
    tags = json.loads((match.OUT/f'{listen.identity(path)}.json').read_text('utf8'))
    engine = bench.Bench(f'listen-{path.stem}')
    spots, end = places(path, fit)
    shown = [passage(path, fit, engine, title, a, end) for title, a in spots]
    engine.close()
    e = fit['error']
    about = dict(id=path.stem, who=fit['who'] or tags.get('who', ''), piece=sounds.PIECES.get(path.stem, path.stem), sound=fit['sound'], better=sounds.better(fit),
                 neutral=e['neutral unseen']['total'], fitted=e['fitted unseen']['total'], passages=shown)
    (OUT/f'{path.stem}.js').write_text(f'window.PAGES.push({json.dumps(about, ensure_ascii=False)});\n', 'utf8')
    print('ready', path.stem, flush=True)
    return path.stem


SWEEPS = [('age', 'Age', 'New to worn out', 0, 1), ('lid', 'Lid', 'Closed to removed', 0, 1), ('room', 'Room', 'Practice room to church', 0, 1), ('distance', 'Distance', 'Keyboard to back row', .6, 30),
          ('era', 'Recording', 'Modern to 78', 0, 1)]


def sweeps():
    """The same few bars, the control moving from one end to the other while they sound."""
    path = next(p for p in match.AUDIO.glob('*.m4a') if 'volodos' in p.stem)
    notes, _ = replay.heard(path)
    a = float(notes['event_time'].min()); ev = replay.write(replay.events(notes, a, a+22, .3), bench.HOME/'replays/sweep.txt')
    engine = bench.Bench('sweeps'); out = []
    for name, label, hint, lo, hi in SWEEPS:
        x = engine.render(ev, f'~{name} {lo} {hi}')
        out.append(dict(name=label, hint=hint, sound=packed(same(x), 160)))
    engine.close()
    (OUT/'sweeps.js').write_text(f'window.SWEEPS = {json.dumps(out)};\n', 'utf8')
    print('ready sweeps', flush=True)


PAGE = r"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Which one sounds like the recording?</title>
<style>
:root{--ink:#1e181d;--panel:#2b222a;--line:#4b3d49;--ivory:#f2eadd;--mist:#b9aab1;--brass:#e0b36a;--jade:#8fc9ae;color-scheme:dark}
*{box-sizing:border-box}body{margin:0;background:var(--ink);color:var(--ivory);font:16px/1.5 system-ui,sans-serif}
main{max-width:860px;margin:auto;padding:36px 20px 90px}h1{font:400 34px/1.15 Georgia,serif;margin:0 0 8px;text-wrap:balance}h2{font:400 25px Georgia,serif;margin:44px 0 4px}h3{font-weight:600;font-size:15px;margin:0}
p{margin:4px 0;max-width:68ch}.soft{color:var(--mist);font-size:14px}
.card{background:var(--panel);border-radius:3px 18px 3px 18px;padding:16px 18px;margin:12px 0}
.row{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-top:12px}
button{font:inherit;font-size:15px;min-height:44px;padding:8px 16px;border:1px solid var(--line);border-radius:3px 14px 3px 14px;background:#473447;color:var(--ivory);cursor:pointer}
button:hover{border-color:var(--brass)}button:focus-visible{outline:2px solid var(--brass);outline-offset:2px}button[aria-pressed=true]{background:#673948;color:var(--brass);border-color:var(--brass)}
input[type=range]{width:100%;accent-color:var(--brass);margin-top:12px}.answer{color:var(--jade);margin-top:10px;min-height:24px}code{font-size:13px;color:var(--mist);overflow-wrap:anywhere}
nav{display:flex;flex-wrap:wrap;gap:6px;margin:18px 0}table{border-collapse:collapse;font-size:14px;font-variant-numeric:tabular-nums}td,th{padding:4px 16px 4px 0;text-align:left;font-weight:400}th{color:var(--mist)}
</style><main><h1>Which one sounds like the recording?</h1>
<p>Listen to the recording, then to A and B. Switching keeps the place in the music. A and B play the same notes, at the same loudness, on the same piano. One is Neutral, the other was fitted to the recording.</p>
<p class="soft">This page stays on this computer. Your answers are kept in this browser. Keys: 1 recording, 2 A, 3 B, space to stop or go on.</p>
<nav id="nav"></nav><div id="body"></div><div id="sweeps"></div><div id="sum"></div></main>
<script>window.PAGES=[];window.SWEEPS=[]</script>SCRIPTS
<script>
const $=(t,a={},...k)=>{const e=document.createElement(t);for(const[n,v]of Object.entries(a))n.startsWith('on')?e[n]=v:n==='text'?e.textContent=v:e.setAttribute(n,v);e.append(...k);return e}
const KEY='piano-sound-answers';let said={};try{said=JSON.parse(localStorage.getItem(KEY))||{}}catch{}
const keep=()=>{try{localStorage.setItem(KEY,JSON.stringify(said))}catch{}}
let ac,now=null;const cache=new Map();
async function load(u){ac??=new AudioContext();await ac.resume();if(!cache.has(u))cache.set(u,fetch(u).then(r=>r.arrayBuffer()).then(b=>ac.decodeAudioData(b)));return cache.get(u)}
const place=()=>now?Math.min(now.len,now.at+(now.src?ac.currentTime-now.t0:0)):0;
function halt(){if(!now?.src)return;now.at=place();const{src,gain}=now;gain.gain.setTargetAtTime(0,ac.currentTime,.012);src.onended=null;src.stop(ac.currentTime+.08);now.src=null;now.paint()}
async function play(card,url,which,paint){
  const from=now&&now.card===card?place():0;const all=Object.values(card.urls);const [b]=await Promise.all([load(url),...all.map(load)]);
  const at=now&&now.card===card?place():from;halt();const old=now;
  const src=ac.createBufferSource(),gain=ac.createGain();src.buffer=b;src.connect(gain).connect(ac.destination);gain.gain.setValueAtTime(0,ac.currentTime);gain.gain.linearRampToValueAtTime(1,ac.currentTime+.03);
  const s=at>b.duration-.3?0:at;src.start(0,s);now={card,which,url,src,gain,t0:ac.currentTime,at:s,len:b.duration,paint};src.onended=()=>{now.at=0;now.src=null;paint()};if(old&&old.card!==card)old.paint();paint()}
setInterval(()=>{if(now)now.paint(true)},100);
function player(urls,names,extra){
  const card={urls},buttons={},bar=$('input',{type:'range',min:0,max:1000,value:0,'aria-label':'Place in the passage'});
  const paint=()=>{const me=now&&now.card===card;for(const k in buttons)buttons[k].setAttribute('aria-pressed',!!(me&&now.src&&now.which===k));if(document.activeElement!==bar||!bar.matches(':active'))bar.value=me?1000*place()/now.len:0};
  const row=$('div',{class:'row'});card.go=k=>me(k)?halt():play(card,urls[k],k,paint);const me=k=>now&&now.card===card&&now.src&&now.which===k;
  for(const k in urls){buttons[k]=$('button',{text:names[k],onclick:()=>card.go(k),'aria-pressed':'false'});row.append(buttons[k])}
  bar.onchange=()=>{if(!now||now.card!==card)return;const k=now.which,on=now.src;halt();now.at=bar.value/1000*now.len;if(on)play(card,urls[k],k,paint)};
  const el=$('div',{class:'card',onpointerenter:()=>{card.near=1;last=card}},...extra,row,bar);card.el=el;return card}
let last=null;
addEventListener('keydown',e=>{if(e.target.tagName==='INPUT')return;const c=now?.card||last;if(e.key===' '){e.preventDefault();if(now?.src)halt();else if(now)play(now.card,now.url,now.which,now.paint)}else if(c&&'123'.includes(e.key)){const k=Object.keys(c.urls)[e.key-1];if(k)play(c,c.urls[k],k,now?.card===c?now.paint:()=>c.go)}});
function flip(id){said[id]??={first:Math.random()<.5?'neutral':'fitted'};keep();return said[id].first}
function show(p){
  halt();const body=document.getElementById('body');body.replaceChildren($('h2',{text:`${p.who}, ${p.piece}`}));
  p.passages.forEach((q,i)=>{const id=`${p.id}/${i}/${p.sound}`,a=flip(id),b=a==='neutral'?'fitted':'neutral';const answer=$('div',{class:'answer','aria-live':'polite'});
    const c=player({recording:q.recording,a:q[a],b:q[b]},{recording:'Recording',a:'A',b:'B'},[$('h3',{text:q.title}),$('p',{class:'soft',text:`From ${q.at}`})]);
    const row=$('div',{class:'row'},$('span',{class:'soft',text:'Closer to the recording:'}));const marks={};
    const tell=()=>{const s=said[id].said;for(const k in marks)marks[k].setAttribute('aria-pressed',s===k);answer.textContent=s?`A was ${a==='neutral'?'Neutral':'the fitted sound'}, B was ${b==='neutral'?'Neutral':'the fitted sound'}.`:''};
    for(const[k,n]of[['a','A'],['b','B'],['same','No difference']]){marks[k]=$('button',{text:n,onclick:()=>{said[id].said=k;said[id].won=k==='a'?a:k==='b'?b:'same';said[id].name=p.who;keep();tell();sum()}});row.append(marks[k])}
    c.el.append(row,answer);tell();body.append(c.el)});
  const d=$('details',{class:'soft'},$('summary',{text:'What was measured (look after listening)'}),$('p',{text:`Difference from the recording on the half the fit never heard: Neutral ${p.neutral.toFixed(2)}, fitted ${p.fitted.toFixed(2)}. At 1 a listener begins to mind.`+(p.better?'':' The fit is not clearly better, so it is not offered as a match.')}),$('code',{text:p.sound}));body.append(d);
  for(const b of document.querySelectorAll('#nav button'))b.setAttribute('aria-pressed',b.dataset.id===p.id)}
function sum(){const n={};for(const v of Object.values(said))if(v.won){const r=n[v.name]??={neutral:0,fitted:0,same:0};r[v.won]++}
  const t=$('table',{},$('tr',{},...['','Fitted','Neutral','No difference'].map(x=>$('th',{text:x}))));for(const[k,r]of Object.entries(n))t.append($('tr',{},...[k,r.fitted,r.neutral,r.same].map(x=>$('td',{text:x}))));
  document.getElementById('sum').replaceChildren(...(Object.keys(n).length?[$('h2',{text:'Your answers so far'}),t,$('div',{class:'row'},$('button',{text:'Copy answers',onclick:e=>navigator.clipboard.writeText(JSON.stringify(Object.entries(said).filter(([,v])=>v.won).map(([k,v])=>[k.split('/').slice(0,2).join(' '),v.won]))).then(()=>e.target.textContent='Copied')}))]:[]))}
if(PAGES.length>1)for(const p of PAGES)document.getElementById('nav').append($('button',{text:p.who+(PAGES.filter(q=>q.who===p.who).length>1?' '+p.piece.replace(/^.*?(No\.? ?\d+|Book \d)$/,'$1'):''),'data-id':p.id,onclick:()=>show(p)}));
if(PAGES.length)show(PAGES.find(p=>p.id.includes('volodos'))||PAGES[0]);
if(SWEEPS.length){const s=document.getElementById('sweeps');s.append($('h2',{text:'The main controls'}),$('p',{class:'soft',text:'In each passage the control moves from one end to the other and back, while the notes sound.'}));for(const w of SWEEPS)s.append(player({sweep:w.sound},{sweep:'Play'},[$('h3',{text:w.name}),$('p',{class:'soft',text:w.hint})]).el)}
sum();
</script></html>"""


def page():
    have = sorted(p.name for p in OUT.glob('*.js'))
    (OUT/'index.html').write_text(PAGE.replace('SCRIPTS', ''.join(f'<script src="{n}"></script>' for n in have)), 'utf8')
    print(OUT/'index.html')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf8', errors='replace')
    bench.build(); (bench.HOME/'replays').mkdir(exist_ok=True); OUT.mkdir(parents=True, exist_ok=True)
    want = [a for a in sys.argv[1:] if not a.startswith('-')]
    todo = [p for p in sorted(match.AUDIO.glob('*.m4a')) if (sounds.FITS/f'{p.stem}.json').exists() and ('-all' in sys.argv or any(w in p.stem for w in want))]
    with ThreadPoolExecutor(5) as pool:
        work = [pool.submit(recording, p) for p in todo]+([pool.submit(sweeps)] if '-sweeps' in sys.argv else [])
        for w in work:
            w.result()
    page()
