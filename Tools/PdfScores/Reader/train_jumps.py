"""Trains jumps.npz: Fine, D.C., D.S. and the numbers of endings, against every other word at a bar line.

  python train_jumps.py cut          cuts counterexamples out of the development songs and the S.139 studies: the words the
                                     last network was unsure of are added to the store. Cut and train by turns.
  python train_jumps.py [check]      trains. check leaves some typefaces out and measures on them

The words are set in many typefaces, then bent and worn. No test page is used."""
import pickle, random, sys, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import clockread as R, jumps, marks, old_signs, words
from train_segno import worn

STORE = R.ROOT/'Saved/Omr/clock/round-trip/oldsigns/jump-words.pkl'
MORE = ('cambriaz.ttf cambriab.ttf cambriai.ttf constan.ttf constani.ttf constanb.ttf timesbd.ttf CENTAUR.TTF CALIFR.TTF CALIFI.TTF CALIFB.TTF GARABD.TTF BOOKOSB.TTF '
        'BOOKOSBI.TTF CALISTB.TTF CALISTBI.TTF BOD_CR.TTF BOD_CB.TTF BOD_CI.TTF georgiab.ttf georgiaz.ttf pala.ttf palabi.ttf PERTILI.TTF PER_____.TTF PERI____.TTF PERB____.TTF '
        'ROCK.TTF ROCKB.TTF ELEPHNT.TTF ELEPHNTI.TTF GOUDOS.TTF GOUDOSI.TTF GOUDOSB.TTF HTOWERT.TTF HTOWERTI.TTF LBRITE.TTF LBRITEI.TTF FTLTLT.TTF').split()
FONTS = [f for f in dict.fromkeys(old_signs.UPRIGHT+old_signs.SLANTED+MORE+old_signs.ENGRAVED+['BRUSHSCI.TTF', 'VIVALDII.TTF', 'HARLOWSI.TTF', 'LHANDW.TTF', 'BELL.TTF', 'INFROMAN.TTF', 'VLADIMIR.TTF']) if (old_signs.FONTS/f).exists()]
TEXTS = dict(fine=['Fine.', 'Fine', 'FINE.', 'FINE', 'Fin.', 'Fine.', 'FIN.', 'Fine'],
             dacapo=['D. C.', 'D.C.', 'D. C', 'Da Capo.', 'Da Capo', 'da Capo', 'D. C. al Fine.', 'D.C. al Fine', 'Da Capo al Fine.', 'Da Capo al Fine', 'D. C. al Segno', 'Da capo', 'D. C. al Coda', 'DA CAPO', 'D.C. senza replica'],
             dalsegno=['D. S.', 'D.S.', 'D. S', 'Dal Segno.', 'Dal Segno', 'dal Segno', 'D. S. al Fine.', 'D.S. al Fine', 'Dal Segno al Fine.', 'Dal Segno al Fine', 'D. S. al Coda', 'Dal segno', 'DAL SEGNO'],
             al=['al Fine.', 'al Fine', 'C. al Fine', 'C. al Fine.', 'S. al Fine', 'Capo al Fine', 'Segno al Fine.', 'al Coda', 'al Segno', "sin'al Fine", 'cresc. al Fine', 'dim. al Fine', 'sino al Fine', 'a Fine', 'l Fine'],
             small=['fin', 'fin.', 'fine', 'fine.', 'fin', 'fin.'],
             one=['1.', '1.', '1', '1ma', '1a', 'I.', '1ma Volta.', '1ma volta', '1.a', '1mo', 'Ima'], two=['2.', '2.', '2', '2da', '2a', 'II.', '2da Volta.', '2da volta', '2.a', '2do', 'IIda'])
OTHER = ('Da Dal Dans Des Der Dir Den Do Die D. C. S. F. Fi Find Fire Film Fee Fein Finale Finger Five File Fini C S D B.C. D.O. O.S. P.S. D.D. C.C. J.S. M.D. M.G. m.d. m.g.|al fine|dim.|rit.|riten.|'
         'cresc.|decresc.|Ped.|Ped|ten.|sempre|segue|a tempo|dolce|legato|leggiero|Coda|Segno|Capo|Solo|Tutti|Trio|Var. I.|Var. II.|D.V.|D. & C.|E.C.|O.C.|D.G.|O. S.|G. C.|B. S.|U.S.|D. 1.|3.|4.|5.|6.|7.|8.|9.|3|4|5|6|7|8|0|10|11|12|I|'
         'l|i|!|?|ne|ner|fine|pine|line|wine|Pine|Line|Sine|Eine|Fuge|Forte|FOR|FIRE|TINE|DES|DOS|DU|Du|Doch|Dich|Dies|Dal|du|da|di|del|dal')
OTHER = [w for part in OTHER.split('|') for w in ([part] if part.count(' ') < 5 else part.split(' '))]
CLASSES = ('other', 'fine', 'dacapo', 'dalsegno', 'one', 'two', 'al', 'small')


def vocabulary():
    """The words that are printed in the development songs, as the text recognizer read them."""
    import json
    out = set()
    for v in R.olimpic_songs('dev').values():
        for name in v:
            f = R.WORDS/R.cached(R.OLIMPIC/(name+'.png')).relative_to(R.CACHE).with_suffix('.json')
            if f.exists():
                out |= {w[0].strip() for part in json.loads(f.read_text(encoding='utf-8')) for line in part for w in line}
    return sorted(w for w in out if 1 < len(w) < 12 and sum(c.isalpha() for c in w) > .7*len(w) and not jumps.meaning(w) and not jumps.number(w))


def cut(png):
    page = R.page_of(png, R.cached(png))[0]
    if not page.systems:
        return []
    rng = random.Random(str(png))
    cuts = jumps.cuttings(marks.ink_of(png, page), page)
    hard = jumps.looked(cuts)[:, 0] < .998                            # all that the last network was not sure of, and a sample of the rest
    return [(np.packbits(c[3]), c[3].shape, str(png), c[0], c[2]) for c, q in zip(cuts, hard) if q or rng.random() < .15]


def printed(arg):
    """Worn prints of words: [(class, picture)]."""
    seed, fonts, count, sung = arg
    rng = random.Random(seed)
    out = []
    names = list(CLASSES[1:])
    terms = sorted(words.TERMS)
    while len(out) < count:
        kind = rng.choices(['other']+names, [8, 3, 3, 3, 2, 2, 1.5, 1.5])[0]
        if kind == 'other':
            text = rng.choice(OTHER) if rng.random() < .6 else rng.choice(terms)
            text = text if rng.random() < .6 else text.capitalize() if rng.random() < .8 else text.upper()
            if rng.random() < .6:                                          # words of a song, and pieces of them
                text = ' '.join(rng.choice(sung) for _ in range(rng.choice((1, 1, 2, 2, 3))))
                if rng.random() < .3:
                    k = rng.randrange(len(text))
                    text = (text[k:k+rng.randrange(2, 9)].strip() or text)+rng.choice(('', '', '-', '.', ','))
                if any(map(jumps.meaning, (text, text.split()[-1]))) or jumps.number(text):
                    continue
            if text.strip('. ').lower() in ('fine', 'fin'):
                continue
        else:
            text = rng.choice(TEXTS[kind])
        plate = [f for f in fonts if f in old_signs.ENGRAVED]
        face = rng.choice(plate if plate and rng.random() < .33 else fonts)
        if rng.random() < .35:
            a = worn(old_signs.punched(text, face, rng), rng, (13, 70), .5)
            if a is not None:
                out.append((CLASSES.index(kind), jumps.view(a), a.shape[1]/a.shape[0]))
            continue
        f = ImageFont.truetype(str(old_signs.FONTS/face), 120)
        l, t, r, b = f.getbbox(text)
        if r-l < 5 or b-t < 5:
            continue
        im = Image.new('L', (r-l+4, b-t+4), 0)
        d = ImageDraw.Draw(im)
        if rng.random() < .3:                                           # letters set wide
            step = rng.uniform(4, 28 if len(text) < 8 else 18)
            im = Image.new('L', (int(r-l+4+step*len(text)), b-t+4), 0)
            d, x = ImageDraw.Draw(im), 2.
            for c in text:
                d.text((x, 2-t), c, 255, font=f)
                x += f.getlength(c)+step
        else:
            d.text((2-l, 2-t), text, 255, font=f)
        a = np.asarray(im, np.float32)/255
        a = worn(cv2.dilate(a, np.ones((9, 9))) if face in old_signs.FAINT else a, rng, (13, 70), .7)
        if a is not None:
            out.append((CLASSES.index(kind), jumps.view(a), a.shape[1]/a.shape[0]))
    return out


def main(check):
    import torch
    from torch import nn
    torch.manual_seed(1)
    t = time.monotonic()
    rng = random.Random(3)
    fonts, sung = FONTS[:], vocabulary()
    rng.shuffle(fonts)
    held = fonts[:len(fonts)//4] if check else []
    used = [f for f in fonts if f not in held]
    with ProcessPoolExecutor(14) as pool:
        made = [r for q in pool.map(printed, [(k, used, 1100, sung) for k in range(130)]) for r in q]
        far = [r for q in pool.map(printed, [(900+k, held, 1500, sung) for k in range(8)]) for r in q] if check else []
    real = []
    for bits, shape, png, box, what in pickle.loads(STORE.read_bytes()):
        p = np.unpackbits(bits, count=shape[0]*shape[1]).reshape(shape)
        if (Path(png).parent.name, Path(png).stem) not in PRINTS:
            real.append((0, jumps.view(p), p.shape[1]/p.shape[0], what, png, box))
    songs = [r for r in real if 's139' not in r[4]]
    print(len(FONTS), 'typefaces,', len(made), 'words set,', len(real), 'counterexamples', f'{time.monotonic()-t:.0f} s')
    # the counterexamples of every fifth song are kept back when checking
    back = lambda r: check and 's139' not in r[4] and int(Path(r[4]).parent.name) % 5 == 0
    train = made+[r[:3] for r in real if not back(r)]
    X = torch.tensor(np.stack([r[1] for r in train]))[:, None]
    A = torch.tensor([min(8., r[2]) for r in train], dtype=torch.float32)[:, None]/4
    y = torch.tensor([r[0] for r in train])
    dev = 'cuda' if torch.cuda.is_available() else 'cpu'

    class Net(nn.Module):
        def __init__(self):
            super().__init__()
            self.c = nn.ModuleList([nn.Conv2d(1, 16, 5, 2, 2), nn.Conv2d(16, 32, 3, 2, 1), nn.Conv2d(32, 40, 3, 2, 1)])
            self.a, self.b = nn.Linear(40*3*21+1, 96), nn.Linear(96, len(CLASSES))
            self.drop = nn.Dropout(.4)

        def forward(self, x, a):
            for c in self.c:
                x = torch.relu(c(x))
            return self.b(self.drop(torch.relu(self.a(torch.cat([self.drop(x.flatten(1)), a], 1)))))
    net = Net().to(dev)
    X, A, y = X.to(dev), A.to(dev), y.to(dev)
    opt = torch.optim.AdamW(net.parameters(), 2e-3, weight_decay=1e-2)
    steps = 24000
    plan = torch.optim.lr_scheduler.OneCycleLR(opt, 3e-3, steps)
    loss_of = nn.CrossEntropyLoss(weight=torch.tensor([3.]+[1]*(len(CLASSES)-1), device=dev))
    for _ in range(steps):
        i = torch.randint(0, len(X), (384,), device=dev)
        x = X[i]+.12*torch.randn_like(X[i])
        loss = loss_of(net(x, A[i]), y[i])
        opt.zero_grad(); loss.backward(); opt.step(); plan.step()
    net = net.eval().cpu()
    kept = {}
    for k, c in enumerate(net.c):
        kept[f'c{k}'], kept[f'd{k}'] = c.weight.detach().numpy(), c.bias.detach().numpy()
    for k, c in (('a', net.a), ('b', net.b)):
        kept[k], kept[k+'0'] = c.weight.detach().numpy(), c.bias.detach().numpy()
    jumps._net.clear()
    jumps._net.update({k: np.float16(v).astype(np.float32) for k, v in kept.items()})
    if not check:
        np.savez_compressed(Path(jumps.__file__).with_name('jumps.npz'), **{k: np.float16(v) for k, v in kept.items()})

    def report(name, rows):
        if not rows:
            return
        p = jumps.likely([(r[1], r[2]) for r in rows])
        k, top = p.argmax(1), p.max(1)
        y = np.array([r[0] for r in rows])
        for c, cls in enumerate(CLASSES):
            m = y == c
            if m.any():
                print(f'{name:9} {cls:9} {m.sum():5}  right {np.mean(k[m] == c):.3f}, surer than .9 {np.mean((k[m] == c) & (top[m] > .9)):.3f}, taken for something at .5/.9/.98:',
                      *(int(((k[m] != c) & (k[m] > 0) & (top[m] > q)).sum()) for q in (.5, .9, .98)))
        return p
    report('new faces', far)
    p = report('songs', [r for r in songs if not check or back(r)])
    if p is not None:
        rows = [r for r in songs if not check or back(r)]
        for i in np.argsort(p[:, 0])[:24]:
            print(CLASSES[int(p[i, 1:].argmax())+1], round(float(1-p[i, 0]), 3), rows[i][3], *Path(rows[i][4]).parts[-2:], rows[i][5])
    print(f'{time.monotonic()-t:.0f} s')


PRINTS = {('6218737', 'p2-s2'), ('6218737', 'p2-s3'), ('6247458', 'p1-s4')}   # these print Fine

if __name__ == '__main__':
    if 'cut' in sys.argv:
        songs = [R.OLIMPIC/(s+'.png') for v in R.olimpic_songs('dev').values() for s in v]
        with ProcessPoolExecutor(14) as pool:
            rows = [r for q in pool.map(cut, songs+R.sources('s139'), chunksize=8) for r in q]
        kept = {(r[2], tuple(r[3]), r[4]): r for r in (pickle.loads(STORE.read_bytes()) if STORE.exists() else [])}
        before = len(kept)
        kept.update({(r[2], tuple(r[3]), r[4]): r for r in rows})
        STORE.write_bytes(pickle.dumps(list(kept.values())))
        print(len(kept), 'words at bar lines,', len(kept)-before, 'new')
    else:
        main('check' in sys.argv)
