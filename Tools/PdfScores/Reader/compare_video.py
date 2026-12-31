"""Synchronized comparison: the printed bar, then reference, earlier reading and new reading, heard and seen.

  python compare_video.py OUT.mp4 [--rhythm] [work:bar ...]      without bars: the ten reviewed examples, numbers kept"""
import hashlib, json, subprocess, sys, wave
from pathlib import Path
from functools import lru_cache
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import bench
from experiments import reference
from clock_score import ROOT, SHEETS

RATE, FPS, SIZE = 44100, 24, (1440, 860)
NAMES = dict(op25no5='Chopin   /   Op. 25 No. 5', op13no8='Beethoven   /   Pathétique', s141no6='Liszt   /   S.141 No. 6',
             s144no3='Liszt   /   Un sospiro', s541no3='Liszt   /   Liebestraum No. 3')
LANES = [('Reference', '#86dfce'), ('Earlier reader   /   Joint', '#b9a5ff'), ('New reader   /   Clock', '#ffd27d')]


def font(size, bold=False):
    return ImageFont.truetype('C:/Windows/Fonts/segoeui'+('b' if bold else '')+'.ttf', size)


@lru_cache(maxsize=10)
def material(work):
    """Keep the imported notes, but recover the written boundaries for ties."""
    digest = hashlib.md5((SHEETS/(work+'.pdf')).read_bytes()).hexdigest()
    folder = ROOT/'Saved/PdfScores'
    boxes = json.loads((folder/(digest+'_clock')/'bars.json').read_text())
    lengths = [bench.load(sorted((folder/(digest+'_joint')).glob('*.musicxml')))[1],
               [b['length'] for b in boxes]]
    readings = [bench.load(ROOT/f'Saved/Omr/regression/{k}-{work}.notes') for k in ('joint', 'clock')]
    ref = reference(work)
    return ref, readings, lengths, boxes, [bench.compare(ref, entry)[2] for entry in readings]


def group(ref, reading, bar, alignment=None):
    """Notes of the reading for one reference bar, however many bars it took."""
    for i, a, j, b, *_ in (bench.compare(ref, reading)[2] if alignment is None else alignment):
        if i <= bar < i+a:
            R = [n for _, n in bench.join(*ref, i, a)]
            return R, [n for _, n in bench.join(*reading, j, b)], sum(ref[1][i:i+a]), (j, b)
    return ref[0][bar], [], ref[1][bar], None


def held(notes, lengths, first):
    """[(pitch, how far into the bar it lasts)] for notes struck before this bar and still sounding."""
    out, back = {}, 0.
    for j in range(first-1, max(-1, first-9), -1):
        back += float(lengths[j])
        for n in notes[j]:
            left = float(n.on+n.dur)-back
            if left > .05:
                out[n.pitch] = max(left, out.get(n.pitch, 0))
    return sorted(out.items())


def wrong(a, b):
    pairs = bench.pair(list(enumerate(a)), list(enumerate(b)), bench.TIGHT)
    return {x for x, _ in pairs}, {y for _, y in pairs}


def tone(notes, seconds, speed):
    out = np.zeros(int(seconds*RATE)+1)
    for n in notes:
        first = round((.35+max(0, float(n.on))*speed)*RATE)
        t = np.arange(max(0, min(len(out)-first, round((float(n.dur)*speed+.3)*RATE))))/RATE
        hz = 440*2**((n.pitch-69)/12)
        s = sum(a*np.sin(2*np.pi*hz*m*(1+.00008*m*m)*t)*np.exp(-(1.45+m*.54)*t) for m, a in enumerate((0, 1, .48, .24, .12, .07, .03)) if a)
        out[first:first+len(t)] += s*(1-np.exp(-t*350))*np.exp(-18*np.maximum(0, t-float(n.dur)*speed*.94))
    return out


def as_quarters(notes, pairs):
    """Counterfactual: play each hollow position once, leaving the other staff untouched."""
    out = list(notes)
    for pair in pairs:
        a, b = pair['printed']
        if pair['unit'] != 8 or pair['strokes'] != 4 or any(x['duration'] != 1 for x in (a, b)):
            raise ValueError('Expected two quarter positions with four eighth strokes')
        for k in range(4):
            for pitch in (a, b)[k % 2]['pitches']:
                at = a['on'] + k/2
                n = next((n for n in out if n.pitch == pitch and abs(n.on-at) < bench.TIGHT), None)
                if n is None:
                    raise ValueError('The import does not contain the expected tremolo')
                out.remove(n)
        for x in (a, b):
            out.extend(bench.Note(x['on'], 1., p, None, None) for p in x['pitches'])
    return sorted(out)


def caption(pairs):
    hand = {1: 'Upper staff', 2: 'Lower staff'}.get(pairs[0]['staff'], 'Tremolo')
    count = sum(p['strokes'] for p in pairs)
    unit = {8: 'eighths', 16: 'sixteenths', 32: '32nds', 64: '64ths', 128: '128ths'}.get(pairs[0]['unit'], 'strokes')
    return f"{hand}   /   {2*len(pairs)} half notes beamed in pairs   /   Played as {count} {unit}"


def scene(number, work, bar, verdict, rhythm=False):
    ref, readings, lengths, boxes, alignment = material(work)
    R, J, L, before = group(ref, readings[0], bar-1, alignment[0])
    _, C, _, at = group(ref, readings[1], bar-1, alignment[1])
    over = [held(*ref, bar-1)] + [held(x[0], written, k[0]) if k else []
                                for x, written, k in zip(readings, lengths, (before, at))]
    lanes = [R, J, C]
    same = [None]+[len(R) == len(x) == len(wrong(R, x)[0]) for x in (J, C)]
    img = Image.new('RGB', SIZE, '#101922')
    d = ImageDraw.Draw(img)
    page, pairs = '?', []
    if at:
        b = boxes[at[0]:at[0]+at[1]]
        b = [q for q in b if (q['page'], q['system']) == (b[0]['page'], b[0]['system'])]
        page = b[0]['page']
        pairs = b[0].get('tremolos', []) if len(b) == 1 else []
        crop = Image.open(ROOT/f'Saved/Omr/work/omr/pages/{work}/{page:03}.png').convert('RGB')
        # Leave room for notes on ledger lines beyond the default five spaces.
        left, top, _, bottom = b[0]['box']
        pad = round((bottom-top)*.12)
        crop = crop.crop((max(0, left-12), max(0, top-pad),
                          min(crop.width, b[-1]['box'][2]+12), min(crop.height, bottom+pad)))
        crop.thumbnail((520, 560), Image.LANCZOS)
        d.rounded_rectangle((36, 190, 572, 766), 12, fill='white')
        img.paste(crop, (304-crop.width//2, 478-crop.height//2))
    d.text((40, 24), f'{number}      {NAMES[work]}      •      PDF page {page}      •      reference bar {bar}', font=font(23, True), fill='#80dbc9')
    status = 'Clock’s attacks match the reference' if same[2] else 'Clock’s attacks differ from the reference'
    if pairs:
        verdict = caption(pairs)
    if rhythm:
        if not pairs:
            raise ValueError('The aligned bar has no tremolo metadata')
        status = 'Two readings of the same printed bar'
        lanes, over = [as_quarters(C, pairs), C], [over[2], over[2]]
    d.text((40, 62), status, font=font(38, True), fill='white')
    d.text((40, 122), verdict, font=font(23), fill='#d3dee6')
    every = [n.pitch for x in lanes for n in x]+[p for x in over for p, _ in x]
    lo, hi = min(every), max(every)
    X = lambda t: round(620+770*float(t)/L)
    tops = [285, 560] if rhythm else [238+205*k for k in range(3)]
    labels = ['A    One quarter per hollow note', 'B    Clock   /   Alternating eighths'] if rhythm else [x[0] for x in LANES]
    good = [None, wrong(R, J), wrong(R, C)]
    for k, (notes, top) in enumerate(zip(lanes, tops)):
        d.text((616, top-44), labels[k], font=font(21, True), fill=LANES[k][1])
        if k and not rhythm:
            t = 'attacks match' if same[k] else f'{len(notes)-len(good[k][1])} unmatched attacks, {len(R)-len(good[k][0])} missing'
            d.text((1392, top-42), t, font=font(18), fill='#9fb4c4', anchor='ra')
        for beat in np.arange(0, L+.01, .25):
            d.line((X(beat), top-8, X(beat), top+134), fill='#40546a' if beat % 1 == 0 else '#223040')
        for p, left in over[k]:
            y = round(top+126*(hi-p)/max(1, hi-lo))
            d.rounded_rectangle((X(0), y-4, max(X(0)+3, X(min(L, left))-3), y+4), 3, outline='#7799b6', width=1)
        for q, n in enumerate(notes):
            y = round(top+126*(hi-n.pitch)/max(1, hi-lo))
            bad = not rhythm and k and q not in good[k][1]
            color = LANES[k][1] if rhythm else '#ff796d' if bad else '#7799b6'
            d.rounded_rectangle((X(max(0, n.on)), y-4, max(X(max(0, n.on))+3, X(min(L, float(n.on+n.dur)))-3), y+4), 3, fill=color)
            if bad:
                d.ellipse((X(max(0, n.on))-5, y-5, X(max(0, n.on))+5, y+5), fill=color)
        if k and not rhythm:
            for q, n in enumerate(R):
                if q not in good[k][0]:
                    y = round(top+126*(hi-n.pitch)/max(1, hi-lo))
                    d.ellipse((X(max(0, n.on))-6, y-6, X(max(0, n.on))+6, y+6), outline='#ffbd61', width=2)
    if rhythm:
        d.text((40, 800), 'Both readings fill the bar. The beams indicate alternating strokes. The other staff stays the same.',
               font=font(21), fill='#bbccda')
    else:
        d.text((40, 800), 'Coral marks extra attacks.   Gold rings mark missing attacks.   Outlines show notes held over from the previous bar.',
               font=font(18), fill='#9fb4c4')
    return img, lanes, L, tops


def main(out, wanted, rhythm=False):
    wav, clips = [], []
    for number, work, bar, verdict in wanted:
        img, lanes, L, tops = scene(number, work, bar, verdict, rhythm)
        img.save(out.with_name(f'{out.stem}-{number}.png'))
        speed = .8 if L <= 4 else .55
        frames = round((L*speed+1.)*FPS)
        sound = [tone(x, frames/FPS, speed)[:frames*RATE//FPS] for x in lanes]
        peak = max(1e-9, max(abs(s).max() for s in sound))
        for k, s in enumerate(sound):
            wav.append(s/peak)
            clips.append((img, frames, L, k, tops[k], speed))
        print(number, work, bar, flush=True)
    path = out.with_suffix('.wav')
    with wave.open(str(path), 'wb') as f:
        f.setparams((1, 2, RATE, 0, 'NONE', ''))
        f.writeframes((np.concatenate(wav)*29000).astype('<i2').tobytes())
    p = subprocess.Popen(['ffmpeg', '-loglevel', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '%dx%d' % SIZE, '-r', str(FPS), '-i', '-',
                          '-i', str(path), '-vcodec', 'libx264', '-threads', '4', '-preset', 'veryfast', '-crf', '19', '-pix_fmt', 'yuv420p',
                          '-c:a', 'aac', '-movflags', '+faststart', str(out)], stdin=subprocess.PIPE)
    for img, frames, L, k, top, speed in clips:
        base = img.copy()
        ImageDraw.Draw(base).rounded_rectangle((606, top-50, 1404, top+142), 9, outline=LANES[k][1], width=2)
        for j in range(frames):
            im = base.copy()
            x = round(620+770*np.clip((j/FPS-.35)/speed/L, 0, 1))
            ImageDraw.Draw(im).line((x, top-8, x, top+134), fill='white', width=2)
            p.stdin.write(im.tobytes())
    p.stdin.close()
    assert p.wait() == 0
    path.unlink()


if __name__ == '__main__':
    out = Path(sys.argv[1]).resolve()
    rhythm = '--rhythm' in sys.argv
    args = [a for a in sys.argv[2:] if a != '--rhythm']
    if args:
        wanted = [(chr(65+k), *a.split(':')[:1], int(a.split(':')[1]), 'The highlighted row plays as the cursor moves across the bar.') for k, a in enumerate(args)]
    else:
        ledger = json.loads(Path(__file__).with_name('historical_review.json').read_text())['reviews']
        wanted = [(r['example'], r['work'], r['reference_bar'], ('You accepted the earlier reading.' if r['verdict'] == 'accepted' else 'You marked the earlier reading as a reader error.')) for r in ledger]
    main(out, wanted, rhythm)
