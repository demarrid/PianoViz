"""Which faint heads are real? Counts them against known bars by what supports them. Prints the table the reader's rule rests on."""
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import cv2
import clockread as R
from heights import refine
from layout import ink_of, layout
from pitch import heads, name_all
from stemlines import attach


def one(song):
    out = []
    pages = []
    for png in R.sources('ol:'+song):
        gray = cv2.imread(str(png), 0)
        page = R.page_of(png, R.cached(png))[0]
        ink = layout(gray, page.dets, True)[0]
        page.heads = heads(ink, page.systems, page.dets, floor=.08)
        attach(ink_of(gray), refine(ink, page))
        pages.append(page)
    name_all(pages, R.BLANK)
    for page, (truth, _) in zip(pages, R.song_truth(song)):
        if sum(len(y.bars)-1 for y in page.systems) != len(truth) or len(page.systems) != 1:
            continue
        rests = [d['xyxy'] for d in page.dets if d['cls'].startswith('rest_') and d['conf'] > .3]
        for j, b in enumerate(truth):
            left = Counter(n.pitch for n in b)
            hs = sorted((h for h in page.heads if h.bar == j), key=lambda h: -h.conf)
            for h in hs:
                if h.grace:
                    continue
                real = left[h.midi] > 0
                if real:
                    left[h.midi] -= 1
                elif h.conf > .5 and h.line:
                    continue                                 # ties and misread heights blur strong heads
                mates = sum(o.line is h.line and o.conf > .5 for o in hs if o is not h) if h.line else 0
                rest = any(l < h.x < r and t < h.y < q for l, t, r, q in rests)
                out.append((int(song), real, h.conf, h.kind in ('whole', 'breve'), h.kind == 'half', bool(h.line), mates, rest, h.ledger))
    return out


if __name__ == '__main__':
    with ProcessPoolExecutor(5) as pool:
        rows = [r for o in pool.map(one, list(R.olimpic_songs())) for r in o]
    R.evidence.save(R.ROOT/'Saved/Omr/clock/tuning/weak.pkl', rows)
    t = {}
    for _, real, c, whole, half, line, mates, rest, ledger in rows:
        band = next(b for b in (.95, .8, .65, .5, .4, .3, .2, .14, 0) if c >= b)
        k = (band, 'whole' if whole else 'stem+mates' if line and mates else 'stem' if line else 'no stem', 'on rest' if rest else '')
        a = t.setdefault(k, [0, 0]); a[0] += real; a[1] += 1
    for k in sorted(t, reverse=True):
        print(k, t[k], round(t[k][0]/t[k][1], 2))
