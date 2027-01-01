"""Old and new piano against old and new playing, on the same notes: numbers, and sounds to compare by ear.

  python evaluate.py [OUT_FOLDER]      default Saved/Performance/evaluation. Needs Instrument/Felt.bank

Four takes of every piece: both pianos (voicing=0 and 1) with Natural and with Natural shaped by harmony. Then each part of the
harmonic playing by itself. The pieces are written out here. Writes table.md, table.json, one wave file a take
and, with ffmpeg, listen.html: the takes without their names, to choose by ear first and look afterwards."""
import base64, csv, json, shutil, subprocess, sys, tempfile
from pathlib import Path
import numpy as np
from scipy.io import wavfile
from scipy.signal import lfilter, resample_poly
import bench, test_harmony, test_strokes as ts

RATE = 48000
PIANOS = {'old piano': '1', 'new piano': '1 voicing=1'}
PLAYING = {'as before': (), 'with harmony': ('-set=harmonic:100',)}
PARTS = {'cadences': ('tension:0', 'harmonic_voicing:0', 'harmonic_pedal:0'), 'tension': ('cadence_emphasis:0', 'harmonic_voicing:0', 'harmonic_pedal:0'),
         'voicing': ('cadence_emphasis:0', 'tension:0', 'harmonic_pedal:0'), 'pedal': ('cadence_emphasis:0', 'tension:0', 'harmonic_voicing:0')}

# J. S. Bach, Prelude in C major, BWV 846 (1722): the five notes of each bar, low to high, and its end.
BACH = '''60 64 67 72 76/60 62 69 74 77/59 62 67 74 77/60 64 67 72 76/60 64 69 76 81/60 62 66 69 74/59 62 67 74 79/59 60 64 67 72/57 60 64 67 72/50 57 62 66 72
55 59 62 67 71/55 58 64 67 73/53 57 62 69 74/53 56 62 65 71/52 55 60 67 72/52 53 57 60 65/50 53 57 60 65/43 50 55 59 65/48 52 55 60 64/48 55 58 60 64
41 53 57 60 64/42 48 57 60 63/44 53 59 60 62/43 53 55 59 62/43 52 55 60 64/43 50 55 60 65/43 50 55 59 65/43 51 57 60 66/43 52 55 60 67/43 50 55 60 65
43 50 55 59 65/36 48 55 58 64'''.replace('\n', '/').split('/')


def prelude():
    s = ts.Score(68, 35)
    for k, bar in enumerate(BACH):
        a, b, *c = map(int, bar.split())
        for half in (0, 2):
            s.note(4*k+half, 2, a, 1, 5); s.note(4*k+half+.25, 1.75, b, 1, 6)
            for i, p in enumerate(c+c):
                s.note(4*k+half+.5+.25*i, .25, p)
    for k, low, run in ((32, 48, (53, 57, 60, 65, 60, 57, 60, 57, 53, 57, 53, 50, 53, 50)), (33, 47, (67, 71, 74, 77, 74, 71, 74, 71, 67, 71, 62, 65, 64, 62))):
        s.note(4*k, 4, 36, 1, 5); s.note(4*k+.25, 3.75, low, 1, 6)
        for i, p in enumerate(run):
            s.note(4*k+.5+.25*i, .25, p)
    for p in (36, 48):
        s.note(136, 4, p, 1, 5)
    for p in (64, 67, 72):
        s.note(136, 4, p)
    s.rows += ['d 0 0 2.5', 'd 72 0 2']
    return s


def theme():
    s = test_harmony.score('theme in A', ('d 0 0 2', 'd 18 0 4', 'd 21 0 2'))
    s.rows = [r if r[0] != 't' else 't 0 60' for r in s.rows]
    return s


PIECES = {'Bach, Prelude BWV 846': prelude, 'Theme after Mozart K. 331': theme, 'Busy made-up music': lambda: ts.busy(2)}


def play(exe, score, folder, options):
    base = Path(folder)/'x'; base.with_suffix('.score').write_text(score.text())
    subprocess.run([str(exe), 'play', str(base.with_suffix('.score')), '-', f'{base}.ev', f'-why={base}.csv', f'-clock={base}.ck', *options], check=True, capture_output=True)
    return [l.split()[:4] for l in Path(f'{base}.ev').read_text().splitlines()], list(csv.DictReader(open(f'{base}.csv'))), np.loadtxt(f'{base}.ck')


def loudness(x):
    """Integrated loudness after ITU-R BS.1770-4, the largest true peak (four times oversampled), both in dB."""
    y = lfilter([1.53512485958697, -2.69169618940638, 1.19839281085285], [1, -1.69065929318241, .73248077421585], x)
    y = lfilter([1, -2, 1], [1, -1.99004745483398, .99007225036621], y)
    n, hop = int(.4*RATE), int(.1*RATE)
    e = np.concatenate([[0], np.cumsum((y**2).sum(0))]); p = (e[n::hop]-e[:-n:hop][:len(e[n::hop])])/n
    db = lambda v: -.691+10*np.log10(v+1e-20)
    p = p[db(p) > -70]; p = p[db(p) > db(p.mean())-10]
    return db(p.mean()), 20*np.log10(abs(resample_poly(x, 4, 1, axis=1)).max())


def measure(events, why, clock, x, engine):
    strikes = np.array([int(e[3]) for e in events if int(e[1]) & 0xf0 == 0x90 and int(e[3])])
    pedal = [int(e[3]) for e in events if int(e[1]) & 0xf0 == 0xb0 and e[2] == '64']
    lufs, peak = loudness(x)
    step = np.diff(clock[:, 1])/np.diff(clock[:, 0]); low, mid, high = np.quantile(step, [.05, .5, .95])
    return {'strikes': len(strikes), 'velocity': strikes.mean(), 'spread': strikes.std(), 'length s': clock[-1, 1], 'tempo range %': 100*(high-low)/mid,
            'pedals': sum(a <= 40 < b for a, b in zip([0]+pedal, pedal)), 'LUFS': lufs, 'true peak dB': peak, 'limiter %': 100*engine.limited}


PAGE = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width"><title>Which one plays better?</title>
<style>body{font:16px/1.5 system-ui;max-width:44rem;margin:2rem auto;padding:0 1rem;color-scheme:light dark}section{border-top:1px solid #8886;padding:1rem 0}.t{display:flex;gap:.8rem;align-items:center;margin:.4rem 0}audio{flex:1;min-width:0}b{min-width:1.5rem}output{display:block;min-height:1.5em}button{padding:.35rem .8rem}</style>
<h1>Which one plays better?</h1><p>The same notes each time, as loud as each other to within about 1 dB. The order is mixed anew whenever the page opens. Choose first, then look.</p><main></main>
<script>const D=__DATA__;const M=document.querySelector('main');for(const [name,takes] of Object.entries(D)){const s=document.createElement('section');s.innerHTML='<h2></h2>';s.firstChild.textContent=name;
const order=takes.map(x=>[Math.random(),x]).sort((a,b)=>a[0]-b[0]).map(x=>x[1]);order.forEach((x,i)=>{const r=document.createElement('label');r.className='t';r.innerHTML=`<input type=radio name="${name}"><b>${'ABCD'[i]}</b><audio controls preload=none></audio><span></span>`;r.querySelector('audio').src=x.sound;r.querySelector('audio').onplay=e=>document.querySelectorAll('audio').forEach(a=>a!==e.target&&a.pause());s.append(r)});
const b=document.createElement('button');b.textContent='Show which is which';b.onclick=()=>s.querySelectorAll('span').forEach((e,i)=>e.textContent=order[i].take);s.append(b);M.append(s)}</script>"""


def page(out, files):
    """A page that works by itself, offline. Nothing is sent anywhere."""
    data = {}
    for piece, take, path in files:
        r = subprocess.run(['ffmpeg', '-v', 'error', '-t', '40', '-i', str(path), '-af', 'volume=6dB,afade=t=out:st=38:d=2', '-b:a', '128k', '-f', 'mp3', '-'], capture_output=True, check=True)
        data.setdefault(piece, []).append(dict(take=take, sound='data:audio/mpeg;base64,'+base64.b64encode(r.stdout).decode()))
    (out/'listen.html').write_text(PAGE.replace('__DATA__', json.dumps(data)))


def main(out):
    out.mkdir(parents=True, exist_ok=True)
    exe, rows, files = ts.program(), [], []
    with tempfile.TemporaryDirectory() as tmp:
        engine = bench.Bench('evaluate')
        for piece, make in PIECES.items():
            score, notes = make(), None
            takes = [(f'{p}, {q}', s, o) for q, o in PLAYING.items() for p, s in PIANOS.items()]+[(f'new piano, only {k}', PIANOS['new piano'], ('-set=harmonic:100', *(f'-set={x}' for x in v))) for k, v in PARTS.items()]
            for k, (take, sound, options) in enumerate(takes):
                events, why, clock = play(exe, score, tmp, options)
                path = Path(tmp)/f'{len(rows)}.txt'; path.write_text(''.join(' '.join(e)+'\n' for e in events))
                x = engine.render(path, sound)
                rows.append(dict(piece=piece, take=take, **{k: int(v) if k in ('strikes', 'pedals') else round(float(v), 1) for k, v in measure(events, why, clock, x, engine).items()}))
                # The same notes in every take, whatever moves.
                struck = sorted((e['pitch'], e['bar'], e['visit'], e['beat']) for e in why if e['velocity'] != '0')
                assert notes in (None, struck), f'{piece}: {take} plays other notes'
                notes = struck
                if k < 4:
                    path = out/f'{piece.split(",")[0].split()[0].lower()}-{take.replace(", ", "-").replace(" ", "_")}.wav'
                    wavfile.write(path, RATE, (x.T*32767).astype('<i2')); files.append((piece, take, path))
        engine.close()
    if shutil.which('ffmpeg'):
        page(out, files[:8])
    (out/'table.json').write_text(json.dumps(rows, indent=1))
    heads = list(rows[0])
    (out/'table.md').write_text('\n'.join(['| '+' | '.join(heads)+' |', '| '+' | '.join('---' for _ in heads)+' |', *('| '+' | '.join(str(r[h]) for h in heads)+' |' for r in rows)])+'\n')
    print((out/'table.md').read_text())


if __name__ == '__main__':
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else bench.ROOT/'Saved/Performance/evaluation')
