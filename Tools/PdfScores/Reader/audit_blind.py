"""Random blind bars that differ from their transcription, drawn for inspection against the print.

  python audit_blind.py N SEED OUT.png"""
import random, sys
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import bench, clockread as R
from concurrent.futures import ProcessPoolExecutor


def differing(song):
    out = []
    bars, L, info = R.read(R.sources('ol:'+song))
    n = 0
    for name, p, (r, rl) in zip(R.songs_of(song), info['pages'], R.song_truth(song)):
        m = sum(len(sy.bars)-1 for sy in p.systems)
        H = bars[n:n+m]
        where = [(sy, j) for sy in p.systems for j in range(len(sy.bars)-1)]
        for i, a, j, b, x, y, _, hits in bench.compare((R.clean(r), rl), (H, L[n:n+m]))[2]:
            if (a, b) == (1, 1) and x == y == hits:
                continue
            pairs = bench.pair(bench.join(r, rl, i, a), bench.join(H, L[n:n+m], j, b), bench.TIGHT)
            ra, hb = bench.join(r, rl, i, a), bench.join(H, L[n:n+m], j, b)
            u, v = {q for q, _ in pairs}, {q for _, q in pairs}
            sy, k = where[j]
            box = (sy.bars[k], sy.staves[0].mid()-6*sy.staves[0].space, where[j+b-1][0].bars[where[j+b-1][1]+1], sy.staves[-1].mid()+6*sy.staves[0].space)
            show = lambda z: f'{round(float(z[1].on), 2):g}:{NAMES[z[1].pitch % 12]}{z[1].pitch//12-1}'
            out.append((name, i, (a, b), box, [show(z) for q, z in enumerate(ra) if q not in u], [show(z) for q, z in enumerate(hb) if q not in v], sy.staves[0].space))
        n += m
    return out


NAMES = 'C C# D Eb E F F# G Ab A Bb B'.split()

if __name__ == '__main__':
    n, seed, dst = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
    with ProcessPoolExecutor(5) as pool:
        rows = [r for o in pool.map(differing, list(R.olimpic_songs('test'))) for r in o]
    print(len(rows), 'bars or groups of bars differ')
    random.Random(seed).shuffle(rows)
    font = ImageFont.truetype('arial.ttf', 17)
    cells = []
    for k, (name, i, size, box, a, b, sp) in enumerate(rows[:n], 1):
        img = Image.open(R.OLIMPIC/(name+'.png')).convert('RGB')
        img = img.crop([int(max(0, box[0]-1.5*sp)), int(max(0, box[1])), int(box[2]+1.5*sp), int(box[3])])
        z = min(620/img.width, 300/img.height)
        img = img.resize((int(img.width*z), int(img.height*z)), Image.LANCZOS)
        c = Image.new('RGB', (640, 365), 'white'); c.paste(img, (5, 60))
        d = ImageDraw.Draw(c)
        d.text((5, 2), f'{k}. {name[8:]} bar {i+1} {size if size != (1, 1) else ""}', font=font, fill='black')
        d.text((5, 21), 'ref  '+' '.join(a)[:75], font=font, fill='#a05a00')
        d.text((5, 40), 'read '+' '.join(b)[:75], font=font, fill='#b00020')
        cells.append(c)
        print(k, name, i, size, 'ref', a[:12], 'read', b[:12])
    W = 3
    sheet = Image.new('RGB', (640*W, 365*((len(cells)+W-1)//W)), 'white')
    for k, c in enumerate(cells):
        sheet.paste(c, (640*(k % W), 365*(k//W)))
    sheet.save(dst)
