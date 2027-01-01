"""Trains segno.npz. python train_segno.py [folder for the counterexamples]

The sign is drawn from two typefaces and cut from the one development song that prints it, then bent and worn. Counterexamples
are all other shapes of its size on the development songs and the S.139 studies, and worn letters, figures and music signs. No
test page is used."""
import pickle, random, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import clockread as R, marks, segno

PRINTS = {'samples/6085883/p1-s1', 'samples/6085883/p2-s3'}
STORE = R.ROOT/'Saved/Omr/clock/round-trip/oldsigns/segno-shapes-all.pkl'


def cut(png):
    page = R.page_of(png, R.cached(png))[0]
    if not page.systems:
        return []
    return [(np.packbits(p), p.shape, str(png), box) for box, _, _, p in segno.shapes(marks.ink_of(png, page), page, None)]


def counter():
    if not STORE.exists():
        songs = [R.OLIMPIC/(s+'.png') for v in R.olimpic_songs('dev').values() for s in v]
        with ProcessPoolExecutor(14) as pool:
            rows = [r for q in pool.map(cut, songs+R.sources('s139'), chunksize=8) for r in q]
        STORE.write_bytes(pickle.dumps(rows))
    return pickle.loads(STORE.read_bytes())


def drawings():
    out = []
    for font, letters in ((str(R.ROOT/'Content/Fonts/Bravura.otf'), '\ue047'), ('C:/Windows/Fonts/seguisym.ttf', '\U0001D10B')):
        f = ImageFont.truetype(font, 300)
        for c in letters:
            l, t, r, b = f.getbbox(c)
            if r-l < 10:
                continue
            im = Image.new('L', (r-l, b-t), 0)
            ImageDraw.Draw(im).text((-l, -t), c, 255, font=f)
            out.append(np.asarray(im, np.float32)/255)
    return out


def others():
    """Letters, figures and signs that are not a segno."""
    out = []
    signs = [chr(c) for a, b in ((0xE050, 0xE07F), (0xE080, 0xE08B), (0xE0A0, 0xE0A4), (0xE240, 0xE24F), (0xE260, 0xE269), (0xE4C0, 0xE4C9), (0xE4E0, 0xE4EE),
                                 (0xE520, 0xE54F), (0xE560, 0xE56F), (0xE610, 0xE61F), (0xE650, 0xE65F), (0xE048, 0xE049), (0xE4A0, 0xE4BF)) for c in range(a, b+1)]
    letters = list('ABCDEFGHJKLMNOPQRSTUVWXYZabcdefghkmnopqrstuvwxyz0123456789&$§%?!') + [str(n) for n in range(10, 100, 7)]
    import old_signs
    for font, text in [(str(R.ROOT/'Content/Fonts/Bravura.otf'), signs)]+[(str(old_signs.FONTS/f), letters) for f in old_signs.UPRIGHT+old_signs.SLANTED]:
        f = ImageFont.truetype(font, 200)
        for c in text:
            l, t, r, b = f.getbbox(c)
            if r-l > 10 and b-t > 10 and r-l < 2*(b-t):
                im = Image.new('L', (r-l, b-t), 0)
                ImageDraw.Draw(im).text((-l, -t), c, 255, font=f)
                out.append(np.asarray(im, np.float32)/255)
    return out


def worn(a, rng, high=(26, 90), hard=1.):
    """One print of a drawing: bent, bolder or finer, blurred, rough, at the size of a scan."""
    h = rng.uniform(*high)
    k = h/a.shape[0]
    a = cv2.resize(a, None, fx=k*rng.uniform(.8, 1.25), fy=k, interpolation=cv2.INTER_AREA)
    a = np.pad(a, 12)
    n = a.shape
    m = cv2.getRotationMatrix2D((n[1]/2, n[0]/2), rng.uniform(-9, 9)*(1 if hard == 1 else .15), 1)
    m[0, 1] += rng.uniform(-.18, .18)*hard
    a = cv2.warpAffine(a, m, (n[1]+int(.3*n[0])+16, n[0]+4))
    if rng.random() < .5:
        q = max(1, round(h*rng.uniform(.01, .05)))
        a = (cv2.dilate if rng.random() < .7 else cv2.erode)(a, np.ones((q, q)))
    a = cv2.GaussianBlur(a, (0, 0), max(.3, h*rng.uniform(.005, .035)))
    noise = cv2.GaussianBlur(np.random.default_rng(rng.randrange(2**31)).normal(0, 1, a.shape).astype(np.float32), (0, 0), max(.5, h*rng.uniform(.01, .04)))
    a = a+noise/max(1e-6, noise.std())*rng.uniform(0, .16)*(a > .05)
    a = a > rng.uniform(.25, .55)
    ys, xs = np.nonzero(a)
    if len(ys) < 30:
        return None
    return np.uint8(a[ys.min():ys.max()+1, xs.min():xs.max()+1])


def main():
    import torch
    rng = random.Random(1)
    np.random.seed(1); torch.manual_seed(1)
    rows = counter()
    real, other = [], []
    for bits, shape, png, box in rows:
        p = np.unpackbits(bits, count=shape[0]*shape[1]).reshape(shape)
        name = 'samples/'+Path(png).parent.name+'/'+Path(png).stem
        (real if name in PRINTS else other).append((p, png, box))
    # In the song that prints the sign, the shapes the drawings already resemble are the sign. They were looked at.
    draw = drawings()
    known = [p for p, png, box in real if any(abs(box[0]-x) < 40 and abs(box[1]-y) < 60 for q, x, y in SEEN if q in png.replace('\\', '/'))]
    print(len(other), 'counterexamples,', len(draw), 'drawings,', len(known), 'printed signs')
    pos = [w for _ in range(6000) if (w := worn(rng.choice(draw+[k.astype(np.float32) for k in known]), rng)) is not None and .3 < w.shape[1]/w.shape[0] < 1.5]
    neg = [p for p, _, _ in other]
    found = len(neg)
    shape = others()
    neg += [w for _ in range(2) for a in shape if (w := worn(a, rng)) is not None]
    print(len(neg)-found, 'letters and signs')
    feature = lambda p: np.r_[segno.view(p).ravel(), p.shape[1]/p.shape[0]]
    X = np.stack([feature(p) for p in pos+neg]).astype(np.float32)
    y = np.r_[np.ones(len(pos)), np.zeros(len(neg))].astype(np.float32)
    mean, scale = X.mean(0), X.std(0)+.05
    Z = torch.tensor((X-mean)/scale); T = torch.tensor(y)
    net = torch.nn.Sequential(torch.nn.Linear(Z.shape[1], 48), torch.nn.ReLU(), torch.nn.Dropout(.3), torch.nn.Linear(48, 16), torch.nn.ReLU(), torch.nn.Linear(16, 1))
    opt = torch.optim.AdamW(net.parameters(), 2e-3, weight_decay=3e-2)
    weight = torch.tensor([len(neg)/len(pos)]).clamp(max=20)
    for step in range(2500):
        i = torch.randint(0, len(Z), (512,))
        x = Z[i]+.25*torch.randn_like(Z[i])
        loss = torch.nn.functional.binary_cross_entropy_with_logits(net(x)[:, 0], T[i], pos_weight=weight)
        opt.zero_grad(); loss.backward(); opt.step()
    net.eval()
    w = [q.detach().numpy() for q in net.parameters()]
    np.savez_compressed(Path(segno.__file__).with_name('segno.npz'), mean=np.float16(mean), scale=np.float16(scale), a=np.float16(w[0].T), b=np.float16(w[1]),
                        c=np.float16(w[2].T), d=np.float16(w[3]), e=np.float16(w[4].T), f=np.float16(w[5]))
    segno._net.clear()
    s = segno.like(neg[:found])
    print('on the drawings', np.percentile(segno.like(pos), [1, 5, 50]).round(3), 'counterexamples over .5/.9:', int((s > .5).sum()), int((s > .9).sum()))
    for k in np.argsort(-s)[:12]:
        print(round(float(s[k]), 3), other[k][1][-40:], [round(v) for v in other[k][2]])


SEEN = [('6085883/p1-s1', 2494, 196), ('6085883/p1-s1', 2502, 933), ('6085883/p2-s3', 2745, 234), ('6085883/p2-s3', 2745, 1010)]

if __name__ == '__main__':
    main()
