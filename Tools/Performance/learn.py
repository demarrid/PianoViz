"""Learn how the recorded pianists shape a score, and prove it on works the model has never seen.

  python learn.py -compare       leave one work out: averages, written marks, ridge, boosted trees, network
  python learn.py -train         train on everything, write the model and one profile for each recording

What is learned for every attack: how the tempo bends, how loud the moment is, how long it rings. For every note: how
it stands out from its chord. The recordings are few, so all models are small, and the simplest that wins is kept."""
import json, struct, sys, time
from pathlib import Path
import numpy as np
from scipy import ndimage
import engine, hear, match, score as sc

VERSION = 2
MODEL = Path(__file__).resolve().parents[2]/'Private/Content/Performance/Interpretation.model'      # learned from recordings, so never in the repository
PROFILES = sc.HOME/'profiles'
TRAITS, WIDTH, BLOCKS, HIDDEN = 4, 32, 5, 48
DROP, DECAY, STEPS = .5, 1., 700          # chosen on works left out
WIDE = 32              # half beats
TARGETS = ('tempo', 'loudness', 'pedal', 'voicing')


def bend(score, x, y, wide=.3):
    """Log of seconds per nominal second at each attack, from a line fitted to its neighbourhood."""
    n = len(x)
    out = np.zeros(n)
    for i in range(n):
        gap = (x[i+1] if i+1 < n else x[i]+wide)-x[i]
        c, h = x[i]+gap/2, max(wide, .75*gap)
        a, b = np.searchsorted(x, [c-2.2*h, c+2.2*h])
        a, b = min(a, i), max(b, i+2)
        a, b = max(0, a), min(n, b)
        if b-a < 2:
            out[i] = out[i-1] if i else 0
            continue
        w = np.exp(-.5*((x[a:b]-c)/h)**2)+1e-6
        mx, my = np.average(x[a:b], weights=w), np.average(y[a:b], weights=w)
        s = np.sum(w*(x[a:b]-mx)*(y[a:b]-my))/max(1e-9, np.sum(w*(x[a:b]-mx)**2))
        out[i] = np.log(np.clip(s, .12, 8))
    return out


def stored():
    for f in sorted(hear.OUT.glob('*.npz')):
        with np.load(f) as z:
            yield f.stem, z['notes'], json.loads(str(z['meta']))


def recordings(source=None):
    """One entry per unbroken stretch of a recording, aligned with the features of its score."""
    out, cache = [], {}
    for audio, notes, meta in source or stored():
        key = meta['score']
        if key not in cache:
            cache[key] = engine.features(key)
        F = cache[key]
        place = {int(i): k for k, i in enumerate(F['index'])}
        for visit in np.unique(notes['visit']):
            n = notes[notes['visit'] == visit]
            rows = np.array([place.get(int(i), -1) for i in n['index']])
            n, rows = n[rows >= 0], rows[rows >= 0]
            if len(n) < 60:
                continue
            ev = F['event'][rows]
            used, first = np.unique(ev, return_index=True)
            a, b = used[0], used[-1]+1
            t = np.interp(F['seconds'][a:b], F['seconds'][used], n['event_time'][first])
            x = F['seconds'][a:b]
            raw = bend(F, x, t)
            gap = np.maximum(.02, np.diff(x, append=x[-1]+F['gap'][b-1]*.5))
            # What lasts longer than a few phrases, or changes with a section, is the choice of a tempo and not a way of shaping one.
            base = np.zeros(b-a)
            for s in np.unique(F['section'][a:b]):
                k = F['section'][a:b] == s
                grid = np.arange(F['beat'][a:b][k][0], F['beat'][a:b][k][-1]+1, .5)
                base[k] = np.interp(F['beat'][a:b][k], grid, ndimage.gaussian_filter1d(np.interp(grid, F['beat'][a:b][k], np.clip(raw[k], *np.quantile(raw[k], [.05, .9]))), WIDE, mode='nearest'))
            bent = np.clip(raw-base, -.6, .6)
            # A steady pianist teaches as much as a free one.
            amount = np.clip(np.sqrt(np.average(bent**2, weights=gap)), .06, .3)
            size = b-a
            sure = np.clip(n['level_sure'], .02, 1)
            weight = np.bincount(ev-a, sure, size)
            loud = np.bincount(ev-a, sure*n['level'], size)/np.maximum(weight, 1e-9)
            known = weight > .05
            loud = loud-np.average(loud[known], weights=weight[known])
            foot = np.full(size, np.nan)
            foot[ev-a] = n['foot']                         # the same for all notes of an attack
            clear = np.bincount(ev-a, np.clip(n['sure'], .05, 1), size)/np.maximum(1, np.bincount(ev-a, minlength=size))
            mean = np.bincount(ev-a, sure*n['level'], size)/np.maximum(weight, 1e-9)
            out.append(dict(name=meta['name'], audio=audio, source=meta['source'], score=key, visit=int(visit), a=int(a), b=int(b), F=F, rows=rows, event=ev-a, heard=n,
                            raw=raw, tempo=bent, amount=amount, tempo_w=np.clip(gap, .05, 1.)**.5*(.2+clear)*(.15/amount)**1.5, loud=np.clip(loud, -45, 45), loud_w=np.minimum(weight, 2)*known,
                            foot=np.nan_to_num(foot, nan=.5)-.5, foot_w=np.where(np.isfinite(foot), np.clip(gap, .05, 1.)**.5, 0), voice=np.clip(n['level']-mean[ev-a], -45, 45), voice_w=sure*(np.bincount(ev-a, minlength=size)[ev-a] > 1), offset=np.clip(n['time']-n['event_time'], -.05, .05), times=t))
    names = sorted({r['name'] for r in out})
    for r in out:
        r['who'] = names.index(r['name'])
        r['work'] = 'op35' if r['source'].startswith('op35') else r['source']+(f"/{r['F']['piece'][r['a']]}" if r['source'] in ('s139', 's137') else '')
    return out, names


def score_of(pred, true, w):
    """Correlation and share of variance explained, inside one recording."""
    p, t = pred-np.average(pred, weights=w), true-np.average(true, weights=w)
    r = np.sum(w*p*t)/np.sqrt(np.sum(w*p*p)*np.sum(w*t*t)+1e-12)
    return float(r), float(1-np.sum(w*(pred-true)**2)/np.sum(w*t*t))


def heard_as(r, x):
    """The tempo curve as a listener feels it, over about a beat and a half."""
    beat = r['F']['beat'][r['a']:r['b']]
    grid = np.arange(beat[0], beat[-1]+.25, .25)
    return np.interp(beat, grid, ndimage.gaussian_filter1d(np.interp(grid, beat, x), 3, mode='nearest'))


def truth(r):
    return ((r['tempo'], r['tempo_w']), (r['loud'], r['loud_w']), (r['foot'], r['foot_w']), (r['voice'], r['voice_w']))


def frame(r):
    """Inputs for the models that see one attack at a time, with a window of neighbours."""
    ex = r['F']['ex'][r['a']:r['b']]
    out = [ex]
    for d in (-4, -2, -1, 1, 2, 4):
        out.append(np.roll(ex, -d, axis=0)[:, [0, 11, 20, 24, 27, 30, 35, 39]])
    return np.concatenate(out, 1)


def note_frame(r):
    return np.concatenate([r['F']['nx'][r['rows']], r['F']['ex'][r['a']:r['b']][r['event']]], 1)


def simple(train, tests, kind):
    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    make = (lambda: make_pipeline(StandardScaler(), Ridge(300.))) if kind == 'ridge' else (lambda: HistGradientBoostingRegressor(max_iter=120, learning_rate=.05, max_leaf_nodes=12, min_samples_leaf=150, l2_regularization=20.))
    out = [[] for _ in tests]
    X, XN = np.concatenate([frame(r) for r in train]), np.concatenate([note_frame(r) for r in train])
    # Every recording counts the same, however long it is.
    for k in range(4):
        y = np.concatenate([truth(r)[k][0] for r in train]); w = np.concatenate([truth(r)[k][1]/max(1e-6, truth(r)[k][1].sum()) for r in train])
        w = w/w.mean()
        m = make()
        XX = X if k < 3 else XN
        m.fit(XX, y, **({'ridge__sample_weight': w} if kind == 'ridge' else {'sample_weight': w}))
        for i, r in enumerate(tests):
            out[i].append(m.predict(frame(r) if k < 3 else note_frame(r)))
    return out


# --- The network ------------------------------------------------------------------------------------------------------

def network(ne, nn, people):
    import torch
    from torch import nn as N
    class Net(N.Module):
        def __init__(self):
            super().__init__()
            self.enter = N.Linear(ne, WIDTH)
            self.conv = N.ModuleList(N.Conv1d(WIDTH, WIDTH, 3, padding=2**b, dilation=2**b) for b in range(BLOCKS))
            self.film = N.ModuleList(N.Linear(TRAITS, 2*WIDTH) for _ in range(BLOCKS))
            self.mix = N.ModuleList(N.Linear(WIDTH, WIDTH) for _ in range(BLOCKS))
            self.event = N.Linear(WIDTH, 3)
            self.hidden = N.Linear(WIDTH+nn+TRAITS, HIDDEN)
            self.note = N.Linear(HIDDEN, 3)
            self.people = N.Embedding(people, TRAITS)
            self.drop = N.Dropout(DROP)
            N.init.normal_(self.people.weight, 0, .3)
            for m in self.film:
                N.init.zeros_(m.weight); N.init.zeros_(m.bias)
            for m in (self.event, self.note):
                N.init.normal_(m.weight, 0, .01); N.init.zeros_(m.bias)

        def forward(self, ex, nx, at, z, mask=None):
            """ex (batch, events, ne), nx (notes, nn), at (notes, 2) batch and event, z (batch, traits)."""
            h = self.enter(self.drop(ex))
            if mask is not None:
                h = h*mask
            for c, f, m in zip(self.conv, self.film, self.mix):
                y = c(h.transpose(1, 2)).transpose(1, 2)
                s, b = f(z)[:, None].chunk(2, -1)
                y = m(self.drop(N.functional.silu(y*(1+s)+b)))
                h = h+y
                if mask is not None:
                    h = h*mask
            e = self.event(h)
            n = self.note(N.functional.silu(self.hidden(torch.cat([h[at[:, 0], at[:, 1]], nx, z[at[:, 0]]], 1))))
            return e, n
    return Net()


def norms(train):
    E = np.concatenate([r['F']['ex'][r['a']:r['b']] for r in train]); X = np.concatenate([r['F']['nx'][r['rows']] for r in train])
    f = lambda a: (a.mean(0).astype('f'), (1/np.maximum(a.std(0), .05)).astype('f'))
    return f(E), f(X)


SCALE = np.array([.12, 12., .3, 10., .01, 1.], 'f')       # tempo, loudness, pedal, voicing, offset, unused


def fit(train, people, steps=None, seed=0, device='cuda', batch=12, crop=384, tell=None):
    import torch
    steps = steps or STEPS
    torch.manual_seed(seed); rng = np.random.default_rng(seed)
    (em, es), (nm, ns) = norms(train)
    net = network(len(em), len(nm), people).to(device)
    groups = [dict(params=[p for n, p in net.named_parameters() if 'people' not in n], weight_decay=DECAY), dict(params=net.people.parameters(), weight_decay=.3, lr=6e-3)]
    opt = torch.optim.AdamW(groups, lr=2.5e-3)
    plan = torch.optim.lr_scheduler.OneCycleLR(opt, [2.5e-3, 6e-3], total_steps=steps, pct_start=.15)
    data = []
    for r in train:
        order = np.argsort(r['event'], kind='stable')
        data.append(dict(ex=np.clip((r['F']['ex'][r['a']:r['b']]-em)*es, -6, 6), nx=np.clip((r['F']['nx'][r['rows']]-nm)*ns, -6, 6)[order], event=r['event'][order], who=r['who'], raw=r, order=order))
    # A long recording gives more examples, but not in proportion: a style is learned from a pianist, not from a page count.
    size = np.array([len(d['ex']) for d in data], float); odds = size**.6; odds /= odds.sum()
    t = lambda a: torch.as_tensor(np.asarray(a), device=device)
    average = lambda e, y, w: (w*torch.nn.functional.smooth_l1_loss(e, y, reduction='none', beta=1.)).sum()/w.sum().clamp_min(1e-6)
    for step in range(steps):
        pick = rng.choice(len(data), batch, p=odds)
        ex = np.zeros((batch, crop, len(em)), 'f'); mask = np.zeros((batch, crop, 1), 'f')
        ey = np.zeros((batch, crop, 3), 'f'); ew = np.zeros((batch, crop, 3), 'f')
        nx, at, ny, nw = [], [], [], []
        for j, d in enumerate(pick):
            d = data[d]; r = d['raw']
            n = len(d['ex']); a = int(rng.integers(0, max(1, n-crop+1))); b = min(n, a+crop)
            ex[j, :b-a] = d['ex'][a:b]; mask[j, :b-a] = 1
            for k, (v, w) in enumerate(((r['tempo'], r['tempo_w']), (r['loud'], r['loud_w']), (r['foot'], r['foot_w']))):
                ey[j, :b-a, k] = v[a:b]/SCALE[k]; ew[j, :b-a, k] = w[a:b]
            lo, hi = np.searchsorted(d['event'], [a, b])
            o = d['order'][lo:hi]
            nx.append(d['nx'][lo:hi]); at.append(np.stack([np.full(hi-lo, j), d['event'][lo:hi]-a], 1))
            ny.append(np.stack([r['voice'][o]/SCALE[3], r['offset'][o]/SCALE[4]], 1)); nw.append(r['voice_w'][o])
        who = t(np.array([data[d]['who'] for d in pick]))
        z = net.people(who)
        # Now and then nobody in particular plays, so that the average is a pianist too.
        z = torch.where(torch.rand(batch, 1, device=device) < .15, net.people.weight.mean(0, keepdim=True).detach().expand_as(z), z)
        z = z+.05*torch.randn_like(z)
        e, n = net(t(ex), t(np.concatenate(nx).astype('f')), t(np.concatenate(at)), z, t(mask))
        ey, ew, ny, nw = t(ey), t(ew), t(np.concatenate(ny).astype('f')), t(np.concatenate(nw).astype('f'))
        loss = sum(average(e[..., k], ey[..., k], ew[..., k]) for k in range(3))+average(n[:, 0], ny[:, 0], nw)+.2*average(n[:, 1], ny[:, 1], nw)+1e-3*(net.people.weight**2).sum()
        opt.zero_grad(); loss.backward()
        torch.nn.utils.clip_grad_norm_(net.parameters(), 1.)
        opt.step(); plan.step()
        if tell and step % 100 == 0:
            tell(step/steps)
    return net.eval(), (em, es, nm, ns)


def forward(net, stats, r, z=None, device='cuda'):
    import torch
    em, es, nm, ns = stats
    with torch.no_grad():
        z = net.people.weight.mean(0) if z is None else torch.as_tensor(z, device=device)
        ex = torch.as_tensor(np.clip((r['F']['ex'][r['a']:r['b']]-em)*es, -6, 6), device=device)[None]
        nx = torch.as_tensor(np.clip((r['F']['nx'][r['rows']]-nm)*ns, -6, 6), device=device)
        at = torch.as_tensor(np.stack([np.zeros(len(r['rows']), int), r['event']], 1), device=device)
        e, n = net(ex, nx, at, z[None])
        e, n = e[0].cpu().numpy(), n.cpu().numpy()
    return [e[:, 0]*SCALE[0], e[:, 1]*SCALE[1], e[:, 2]*SCALE[2], n[:, 0]*SCALE[3]], n[:, 1]*SCALE[4]


def rules(r):
    """What the page alone says: arches over phrases, written levels, the melody above the rest."""
    ex, nx = r['F']['ex'][r['a']:r['b']], r['F']['nx'][r['rows']]
    return [-.06*ex[:, 14]+.12*ex[:, 16]+.05*ex[:, 11], 13.4*2*ex[:, 30]+5*(ex[:, 14]-.45), .1*ex[:, 36], 10*(nx[:, 0]-.35)]


def fold(work):
    import torch
    torch.set_num_threads(2)
    data, names = recordings()
    train, tests = [r for r in data if r['work'] != work], [r for r in data if r['work'] == work]
    out = {'written marks': [rules(r) for r in tests], 'ridge': simple(train, tests, 'ridge'), 'trees': simple(train, tests, 'trees')}
    nets = [fit(train, len(names), seed=s) for s in range(3)]
    out['network'] = [forward(*nets[0], r)[0] for r in tests]
    out['three networks'] = [[np.mean(p, 0) for p in zip(*(forward(*n, r)[0] for n in nets))] for r in tests]
    out['trees + networks'] = [[(a+b)/2 for a, b in zip(x, y)] for x, y in zip(out['trees'], out['three networks'])]
    rows = []
    for name, pred in out.items():
        for r, p in zip(tests, pred):
            for k, (y, w) in enumerate(truth(r)):
                rows.append((name, work, r['name'], TARGETS[k], len(y), *(score_of(heard_as(r, p[k]), heard_as(r, y), w) if k == 0 else score_of(p[k], y, w))))
    return rows


def compare():
    from concurrent.futures import ProcessPoolExecutor
    import multiprocessing as mp
    data, names = recordings()
    works = sorted({r['work'] for r in data}, key=lambda w: -sum(r['b']-r['a'] for r in data if r['work'] == w))
    print(f"{len(names)} recordings of {len(works)} works, {sum(r['b']-r['a'] for r in data)} attacks, {sum(len(r['rows']) for r in data)} notes")
    rows = []
    with ProcessPoolExecutor(3, mp_context=mp.get_context('spawn')) as pool:
        for got in pool.map(fold, works):
            rows += got
    kinds = list(dict.fromkeys(r[0] for r in rows))
    print(f"{'left out work':18}"+''.join(f'{t:>18}' for t in TARGETS)+'   (correlation / variance explained, mean over works)')
    table = {}
    for kind in kinds:
        line = f'{kind:18}'
        for t in TARGETS:
            per = []
            for w in works:
                q = [r for r in rows if r[0] == kind and r[1] == w and r[3] == t]
                n = np.array([r[4] for r in q], float)
                per.append((np.average([r[5] for r in q], weights=n), np.average([r[6] for r in q], weights=n)))
            m = np.mean(per, 0); table[kind, t] = m
            line += f'{m[0]:11.3f}/{m[1]:+.3f}'
        print(line)
    for w in works:
        print(f'  {w:14}', ' '.join(f"{t} {np.average([r[5] for r in rows if r[0] == 'three networks' and r[1] == w and r[3] == t], weights=[r[4] for r in rows if r[0] == 'three networks' and r[1] == w and r[3] == t]):.2f}" for t in TARGETS))
    (sc.HOME/'evaluation.json').write_text(json.dumps([dict(model=k[0], target=k[1], correlation=float(v[0]), explained=float(v[1])) for k, v in table.items()], indent=1))


# --- What the game uses --------------------------------------------------------------------------------------------

def merged(nets):
    """Several small networks side by side as one wide network, which averages them. The traits lie side by side too."""
    k = len(nets)
    g = lambda w: w.detach().cpu().numpy().astype('f')
    def layer(parts, scale=1.):
        """parts: (matrix out x in, bias). Block diagonal."""
        O, I = sum(p[0].shape[0] for p in parts), sum(p[0].shape[1] for p in parts)
        W, B, o, i = np.zeros((O, I), 'f'), np.zeros(O, 'f'), 0, 0
        for w, b in parts:
            W[o:o+w.shape[0], i:i+w.shape[1]] = w*scale; B[o:o+w.shape[0]] = b*scale
            o += w.shape[0]; i += w.shape[1]
        return W, B
    linear = lambda m: (g(m.weight), g(m.bias))
    out = dict(width=k*WIDTH, blocks=BLOCKS, traits=k*TRAITS)
    out['enter'] = np.concatenate([g(n.enter.weight) for n in nets]), np.concatenate([g(n.enter.bias) for n in nets])
    out['event'] = np.concatenate([g(n.event.weight)/k for n in nets], 1), sum(g(n.event.bias)/k for n in nets)
    out['note'] = np.concatenate([g(n.note.weight)/k for n in nets], 1), sum(g(n.note.bias)/k for n in nets)
    ni = nets[0].hidden.in_features-WIDTH-TRAITS
    H = np.zeros((k*HIDDEN, k*WIDTH+ni+k*TRAITS), 'f')
    for j, n in enumerate(nets):
        w = g(n.hidden.weight); r = slice(j*HIDDEN, (j+1)*HIDDEN)
        H[r, j*WIDTH:(j+1)*WIDTH] = w[:, :WIDTH]; H[r, k*WIDTH:k*WIDTH+ni] = w[:, WIDTH:WIDTH+ni]
        H[r, k*WIDTH+ni+j*TRAITS:k*WIDTH+ni+(j+1)*TRAITS] = w[:, WIDTH+ni:]
    out['hidden'] = H, np.concatenate([g(n.hidden.bias) for n in nets])
    for b in range(BLOCKS):
        C, F = np.zeros((k*WIDTH, 3*k*WIDTH), 'f'), np.zeros((2*k*WIDTH, k*TRAITS), 'f')
        FB = np.zeros(2*k*WIDTH, 'f')
        for j, n in enumerate(nets):
            r = slice(j*WIDTH, (j+1)*WIDTH)
            for d in range(3):
                C[r, d*k*WIDTH+j*WIDTH:d*k*WIDTH+(j+1)*WIDTH] = g(n.conv[b].weight)[:, :, d]
            f, fb = linear(n.film[b])
            F[r, j*TRAITS:(j+1)*TRAITS], F[slice(k*WIDTH+j*WIDTH, k*WIDTH+(j+1)*WIDTH), j*TRAITS:(j+1)*TRAITS] = f[:WIDTH], f[WIDTH:]
            FB[r], FB[k*WIDTH+j*WIDTH:k*WIDTH+(j+1)*WIDTH] = fb[:WIDTH], fb[WIDTH:]
        out[f'conv{b}'] = C, np.concatenate([g(n.conv[b].bias) for n in nets])
        out[f'film{b}'] = F, FB
        out[f'mix{b}'] = layer([linear(n.mix[b]) for n in nets])
    return out


def write_model(net, stats, average, gain, path, release):
    em, es, nm, ns = stats
    out = [struct.pack('<iii', 0x4d495650, 2, len(release)), release.encode()]
    out.append(struct.pack('<5i', len(em), len(nm), net['width'], net['blocks'], net['traits']))
    f = lambda a: out.append(np.ascontiguousarray(a, '<f4').tobytes())
    for a in (em, es, nm, ns, SCALE*gain, average):
        f(a)
    def layer(name):
        w, b = net[name]
        out.append(struct.pack('<2i', w.shape[1], w.shape[0])); f(w.T); f(b)
    for name in ('enter', 'event', 'hidden', 'note'):
        layer(name)
    for b in range(net['blocks']):
        for name in ('conv', 'film', 'mix'):
            layer(f'{name}{b}')
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp'); tmp.write_bytes(b''.join(out)); tmp.replace(path)


def write_profile(rs, traits, release, match_=None, tail=''):
    """What one pianist did, attack by attack, in the words of the interpreter."""
    F, key = rs[0]['F'], rs[0]['score']
    starts = np.array([b['start'] for b in sc.load(key).bars])
    n = len(F['beat'])
    slope = np.interp(np.arange(n), np.arange(n-1)+.5, np.diff(F['seconds'])/np.maximum(1e-6, np.diff(F['beat'])))
    pace, loud, seen, foot, felt = np.zeros(n), np.zeros(n), np.zeros(n), np.zeros(n), np.zeros(n)
    touch = {}
    for r in rs:
        k = slice(r['a'], r['b'])
        w = np.minimum(r['loud_w'], 1)
        # Where a moment was not heard clearly, its neighbours speak for it.
        clear = ndimage.gaussian_filter1d(r['loud']*w, 1.2)/np.maximum(1e-6, ndimage.gaussian_filter1d(w, 1.2))
        pace[k] += r['raw']; loud[k] += w*r['loud']+(1-w)*clear; seen[k] += 1
        foot[k] += (r['foot']+.5)*(r['foot_w'] > 0); felt[k] += r['foot_w'] > 0
        for i, v, o, s in zip(r['rows'], r['voice'], r['offset'], r['heard']['sure']):
            touch.setdefault(int(i), []).append((v*min(1, 1.5*s), o*min(1, 1.5*s)))
    ok = seen > 0
    pace[ok] = pace[ok]/seen[ok]+np.log(np.maximum(slope[ok], 1e-3)); loud[ok] /= seen[ok]
    bar = np.searchsorted(starts, F['beat']+1e-4)-1
    source, audio, name = rs[0]['source'], rs[0]['audio'], Path(rs[0]['name']).stem
    match_ = match_ or (json.loads((match.OUT/f'{audio}.json').read_text(encoding='utf8')) if (match.OUT/f'{audio}.json').exists() else {})
    rows = ['pianoviz-profile\t1', f'id\t{audio}', f"name\t{match_.get('who', name)}", f'score\t{key}', f'bpm\t{60/np.exp(np.median(pace[ok])):.2f}', f"confidence\t{match_.get('confidence', 0):.3f}",
            'traits\t'+' '.join(f'{v:.5f}' for v in traits), f'model\t{release}', f'reading\t{sc.release(key)}', f"bars\t{bar[ok].min()} {bar[ok].max()}", f"pieces\t{' + '.join(p['title'] for p in match_.get('pieces', []))}"]
    rows += [f"t\t{bar[i]} {F['beat'][i]-starts[bar[i]]:.4f} {pace[i]:.4f} {loud[i]:.2f}" for i in np.flatnonzero(ok)]
    rows += [f"p\t{bar[i]} {F['beat'][i]-starts[bar[i]]:.4f} {foot[i]/felt[i]:.3f}" for i in np.flatnonzero(felt)]
    for i, v in sorted(touch.items()):
        e = F['event'][i]
        a, b = np.mean(v, 0)
        rows.append(f"n\t{bar[e]} {F['beat'][e]-starts[bar[e]]:.4f} {F['pitch'][i]} {a:.2f} {b:.4f}")
    # Where the sound itself is in the music, once a beat or so, repeats and all.
    for r in sorted(rs, key=lambda r: r['times'][0]):
        last = -9
        for k, at in zip(range(r['a'], r['b']), r['times']):
            if F['beat'][k]-last >= .95 or k == r['b']-1:
                rows.append(f"s\t{at:.3f} {bar[k]} {F['beat'][k]-starts[bar[k]]:.4f}")
                last = F['beat'][k]
    PROFILES.mkdir(parents=True, exist_ok=True)
    out = PROFILES/f'{audio}{tail}.pvp'
    tmp = out.with_suffix('.tmp'); tmp.write_text('\n'.join(rows)+'\n', encoding='utf8', newline='\n'); tmp.replace(out)
    return out


def gains(data, nets):
    """A mean of many pianists is flatter than any of them. How much wider they play, at a listener's scale."""
    out = []
    for r in data:
        p, _ = zip(*(forward(*n, r) for n in nets))
        p = [np.mean(q, 0) for q in zip(*p)]
        t = [heard_as(r, p[0]), heard_as(r, r['tempo'])]
        sd = lambda x, w: np.sqrt(np.average((x-np.average(x, weights=w))**2, weights=w))
        out.append([sd(t[1], r['tempo_w'])/sd(t[0], r['tempo_w'])]+[sd(y, w)/sd(q, w) for q, (y, w) in zip(p[1:], truth(r)[1:])])
    return np.median(out, 0)


def train(count=3):
    import torch
    data, names = recordings()
    torch.set_num_threads(4)
    nets = []
    for s in range(count):
        nets.append(fit(data, len(names), seed=s, tell=lambda x, s=s: print(f'@{.05+.8*(s+x)/count:.3f}|Learning from {len(names)} recordings', flush=True)))
    g = gains([r for r in data if r['b']-r['a'] > 300], nets)
    print('how much wider pianists play than the average', np.round(g, 2))
    # Part of the difference is what a model cannot know. Restore the breadth that listeners would miss, and no more.
    keep = np.clip(1+.6*(g-1), 1, 1.8)
    gain = np.array([keep[0], keep[1], min(keep[2], 1.4), min(keep[3], 1.25), 1, 1], 'f')
    release = f'{VERSION}.{len(names)}.'+hear.match.listen.hashlib.sha256(json.dumps([names, [len(r['rows']) for r in data], [round(float(r['F']['seconds'][r['b']-1]), 1) for r in data]]).encode()).hexdigest()[:8]
    people = np.concatenate([n[0].people.weight.detach().cpu().numpy() for n in nets], 1)
    write_model(merged([n[0] for n in nets]), nets[0][1], people.mean(0), gain, MODEL, release)
    torch.save([(n[0].state_dict(), n[1]) for n in nets], sc.HOME/'model.pt')
    (sc.HOME/'release.json').write_text(json.dumps(dict(release=release, names=names)))
    for w, name in enumerate(names):
        mine = [r for r in data if r['name'] == name]
        print(name, write_profile(mine, people[w], release).name, np.round(people[w][:4], 2))
    print('model', release, MODEL.stat().st_size//1024, 'KB', 'gain', gain)
    return nets, data, gain


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf8', errors='replace')
    if '-compare' in sys.argv:
        compare()
    if '-train' in sys.argv:
        train()
