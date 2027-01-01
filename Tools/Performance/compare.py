"""Compare ways of playing with the recordings of the same music, in numbers and for the ear.

  python compare.py -measure     Straight, the previous ML, the new ML and every preset against each recording
  python compare.py -listen      render passages through the real instrument and write Saved/Performance/Listening/index.html

The new ML is judged fairly: for every work there is a model that was trained without any recording of that work.
Straight and the previous ML come from the game itself, through its PianoPerform commandlet."""
import base64, html, json, os, subprocess, sys, tempfile, time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path
import numpy as np
from scipy import ndimage
import engine, learn, listen, match, score as sc

ENGINE = Path.home()/'Epic Games/UE_5.9/Engine/Binaries/Win64/UnrealEditor-Cmd.exe'
HELD, GAME, OUT = sc.HOME/'held', sc.HOME/'game', sc.HOME/'Listening'
SHIPPED = learn.MODEL


# --- Models that never heard the work ---------------------------------------------------------------------------------

def release():
    return json.loads((sc.HOME/'release.json').read_text())['release']


def held_name(work):
    return HELD/f"{work.replace('/', '_')}.{release()}.model"


def hold(work):
    import torch
    torch.set_num_threads(2)
    data, names = learn.recordings()
    train = [r for r in data if r['work'] != work]
    nets = [learn.fit(train, len(names), seed=s) for s in range(3)]
    g = learn.gains([r for r in train if r['b']-r['a'] > 300], nets)
    keep = np.clip(1+.6*(g-1), 1, 1.8)
    used = sorted({r['who'] for r in train})
    people = np.concatenate([n[0].people.weight.detach().cpu().numpy() for n in nets], 1)
    learn.write_model(learn.merged([n[0] for n in nets]), nets[0][1], people[used].mean(0), np.array([keep[0], keep[1], 1, min(keep[3], 1.25), 1, 1], 'f'), held_name(work), release())
    np.savez(held_name(work).with_suffix('.npz'), people=people, names=names, used=used)
    return work


def models(data):
    missing = [w for w in sorted({r['work'] for r in data}) if not held_name(w).with_suffix('.npz').exists()]
    if missing:
        import multiprocessing as mp
        with ProcessPoolExecutor(3, mp_context=mp.get_context('spawn')) as pool:
            for w in pool.map(hold, missing):
                print('trained without', w, flush=True)


# --- Performances -------------------------------------------------------------------------------------------------------

def game(key, mode, *options):
    """A performance by the game. Pages without music at either end are left out, as the player would."""
    out = GAME/f"{key}.{mode}.txt"
    source = next(p for p in sorted(sc.SHEETS.glob('*.pdf')) if sc.digest(p) == key)
    exe = sc.ROOT/'Binaries/Win64/UnrealEditor-Vision.dll'
    sheet = out.with_suffix('.sheet')
    if out.exists() and sheet.exists() and out.stat().st_mtime > max(exe.stat().st_mtime, Path(__file__).stat().st_mtime):
        return out
    pages = [int(f.stem) for f in sorted(sc.folder(key).glob('[0-9]*.musicxml')) if b'<pitch>' in f.read_bytes()]
    GAME.mkdir(parents=True, exist_ok=True)
    r = subprocess.run([str(ENGINE), str(sc.ROOT/'Vision.uproject'), '-run=PianoPerform', f'-Score={source}', f'-Out={out}', f"-Clock={out.with_suffix('.clock')}", f'-Sheet={sheet}', f'-Pages={pages[0]}-{pages[-1]}', '-Seed=1', *options,
                        '-nullrhi', '-unattended', '-nosound', '-nosplash', '-DisablePython', f"-abslog={out.with_suffix('.log')}"], stdout=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
    if r.returncode:
        raise RuntimeError(f'The game could not play {source.name} {mode}')
    try:
        once(key, out)
    except Exception:
        out.unlink()                                      # half done must not pass for done
        raise
    return out


def once(key, out):
    """The game plays repeats, a comparison goes through the page once. Keeps the first time every bar is played."""
    raw = out.with_suffix('.sheet').read_bytes()          # Unreal picks the encoding by what is in the text
    raw = raw.decode('utf-16' if raw[:2] in (b'\xff\xfe', b'\xfe\xff') else 'utf-8-sig')
    visits = [(int(b), float(beat), float(n)) for _, b, _, beat, n in (l.split() for l in raw.splitlines() if l.startswith('visit '))]
    if len({b for b, _, _ in visits}) == len(visits):
        return
    bars = sc.load(key).bars
    e, c = np.loadtxt(out, ndmin=2), np.loadtxt(out.with_suffix('.clock'), ndmin=2)
    last = visits[-1][1]+visits[-1][2]
    if last > c[-1, 0]:                                   # the last tempo goes on
        c = np.vstack([c, [last, c[-1, 1]+(last-c[-1, 0])*(c[-1, 1]-c[-2, 1])/(c[-1, 0]-c[-2, 0])]])
    at = lambda q: float(np.interp(q, c[:, 0], c[:, 1]))
    off, waiting = np.full(len(e), np.nan), {}
    for i, (t, status, pitch, v, *_) in enumerate(e):
        kind, q = int(status) & 0xf0, (int(status) & 15, int(pitch))
        if kind in (0x80, 0x90) and q in waiting:
            off[waiting.pop(q)] = t
        if kind == 0x90 and v > 0:
            waiting[q] = i
    kinds = e[:, 1].astype(int) & 0xf0
    strikes, others = np.flatnonzero((kinds == 0x90) & (e[:, 3] > 0)), np.flatnonzero((kinds != 0x90) & (kinds != 0x80))
    rows, clock, seen, now = [], [], set(), 0.
    for n, (bar, beat, length) in enumerate(visits):
        if bar in seen:
            continue
        seen.add(bar)
        t0, t1, printed = at(beat), at(beat+length), bars[bar]['start']
        # Notes belong to the bar they are written in, everything else to the moment it happens.
        for i in strikes[(e[strikes, 4] >= beat-1e-4) & (e[strikes, 4] < beat+length-1e-4)]:
            t, status, pitch, v, source = e[i]
            rows.append((max(0., now+t-t0), 1, status, pitch, v, source-beat+printed))
            rows.append((max(0., now+(off[i] if np.isfinite(off[i]) else t+.1)-t0), 0, (int(status) & 15) | 0x80, pitch, 0, -1))
        for t, status, pitch, v, _ in e[others[(e[others, 0] < t1) & ((e[others, 0] >= t0) | (n == 0))]]:
            rows.append((max(0., now+t-t0), 0, status, pitch, v, -1))
        k = (c[:, 0] > beat+1e-6) & (c[:, 0] < beat+length-1e-6)
        clock += [(printed, now)]+[(q-beat+printed, now+t-t0) for q, t in c[k]]
        now += t1-t0
        if n+1 < len(visits) and visits[n+1][0] in seen:  # a repeat is left out here, so the foot starts afresh
            rows.append((now, 0, 0xb0, 64, 0, -1))
    clock.append((bars[max(seen)]['start']+bars[max(seen)]['length'], now))
    rows.sort(key=lambda r: r[:2])
    out.write_text(''.join(f'{t:.8f} {int(s)} {int(p)} {int(v)} {b:.5f}\n' for t, _, s, p, v, b in rows), 'utf8')
    out.with_suffix('.clock').write_text(''.join(f'{b:.6f} {t:.6f}\n' for b, t in sorted(clock)), 'utf8')


class Take:
    """A performance seen from the score: when every attack sounds, how loud every note is, how long it rings."""
    def __init__(self, F, events, clock, by_id):
        e = np.loadtxt(events, ndmin=2); c = np.loadtxt(clock, ndmin=2); self.events = events
        far = max(F['beat'][-1], c[-1, 0])+64                       # the last tempo goes on
        self.clock = np.vstack([c, [far, c[-1, 1]+(far-c[-1, 0])*(c[-1, 1]-c[-2, 1])/(c[-1, 0]-c[-2, 0])]])
        kind = e[:, 1].astype(int) & 0xf0
        self.time = np.interp(F['beat'], self.clock[:, 0], self.clock[:, 1])
        if by_id:
            place = np.full(F['id'].max()+2, -1); place[F['id']] = np.arange(len(F['id']))
            find = lambda n, p: place[int(n)] if 0 <= n < len(place) else -1
        else:
            table = {(round(F['beat'][ev]*64), p): i for i, (ev, p) in enumerate(zip(F['event'], F['pitch']))}
            find = lambda beat, p: next((table[q] for d in (0, -1, 1) if (q := (round(beat*64)+d, p)) in table), -1) if beat >= 0 else -1
        pedal = e[(kind == 0xb0) & (e[:, 2] == 64)][:, [0, 3]]
        n = len(F['pitch'])
        self.vel, self.on, self.off = np.full(n, np.nan), np.full(n, np.nan), np.full(n, np.nan)
        down = {}
        self.struck = 0
        for t, s, p, v, *who in e[(kind == 0x90) | (kind == 0x80)]:
            q = (int(s) & 15, int(p))
            if int(s) & 0xf0 == 0x90 and v > 0:
                i = find(who[0], int(p)); self.struck += 1
                down[q] = i
                if i >= 0 and np.isnan(self.on[i]):
                    self.on[i], self.vel[i] = t, v
            elif q in down:
                i = down.pop(q)
                if i >= 0 and np.isnan(self.off[i]):
                    self.off[i] = t
        self.kept = float(np.mean(~np.isnan(self.on)))
        self.pedal = pedal
        end = self.time[-1]
        self.down = float((np.diff(np.append(pedal[:, 0], max(end, pedal[-1, 0])))*(pedal[:, 1] >= 40)).sum()/end) if len(pedal) else 0.
        # A note rings until its key is up and the foot is up.
        if len(pedal):
            up = pedal[pedal[:, 1] < 40][:, 0]
            k = np.searchsorted(pedal[:, 0], self.off)-1
            held = (k >= 0) & (pedal[np.clip(k, 0, None), 1] >= 40)
            nxt = np.append(up, end+1)[np.searchsorted(up, self.off)]
            self.sound = np.where(held, nxt, self.off)
        else:
            self.sound = self.off

    def foot(self, start, end):
        """Share of each span with the pedal down."""
        if not len(self.pedal):
            return np.zeros(len(start))
        t, v = self.pedal[:, 0], self.pedal[:, 1] >= 40
        total = np.concatenate([[0], np.cumsum(np.diff(t)*v[:-1])])
        upto = lambda x: np.where(x < t[0], 0, total[np.clip(np.searchsorted(t, x, side='right')-1, 0, None)]+np.maximum(0, x-t[np.clip(np.searchsorted(t, x, side='right')-1, 0, None)])*v[np.clip(np.searchsorted(t, x, side='right')-1, 0, None)])
        return (upto(end)-upto(start))/np.maximum(1e-6, end-start)


def perform(F, key, folder, name, *options, model=None):
    ev, ck = Path(folder)/f'{name}.txt', Path(folder)/f'{name}.clock'
    said = engine.play(key, ev, f'-model={model or SHIPPED}', f'-clock={ck}', *options)
    take = Take(F, ev, ck, True)
    take.said = said
    return take


# --- Against a recording ------------------------------------------------------------------------------------------------

def bent(r, raw):
    """What remains of a tempo curve when the choice of tempo is taken out, as in training."""
    F, a, b = r['F'], r['a'], r['b']
    base = np.zeros(b-a)
    for s in np.unique(F['section'][a:b]):
        k = F['section'][a:b] == s
        grid = np.arange(F['beat'][a:b][k][0], F['beat'][a:b][k][-1]+1, .5)
        base[k] = np.interp(F['beat'][a:b][k], grid, ndimage.gaussian_filter1d(np.interp(grid, F['beat'][a:b][k], np.clip(raw[k], *np.quantile(raw[k], [.05, .9]))), learn.WIDE, mode='nearest'))
    return np.clip(raw-base, -.6, .6)


def corr(p, t, w):
    if np.std(p) < 1e-6:
        return 0.
    return learn.score_of(p, t, w)[0]


def against(r, T):
    F, a, b, rows, ev = r['F'], r['a'], r['b'], r['rows'], r['event']
    x = F['seconds'][a:b]
    mine = learn.heard_as(r, bent(r, learn.bend(F, x, T.time[a:b])))
    theirs, w = learn.heard_as(r, r['tempo']), r['tempo_w']
    sd = lambda v, q: np.sqrt(np.average((v-np.average(v, weights=q))**2, weights=q))
    # Loudness of each attack.
    v = T.vel[rows]; ok = ~np.isnan(v)
    size = b-a
    sure = r['voice_w']*0+np.clip(r['heard']['level_sure'], .02, 1)
    n = np.bincount(ev[ok], sure[ok], size)
    loud = np.bincount(ev[ok], (sure*v)[ok], size)/np.maximum(n, 1e-9)
    lw = r['loud_w']*(n > 0)
    loud = loud-np.average(loud, weights=lw)
    mean = np.bincount(ev[ok], (sure*v)[ok], size)/np.maximum(n, 1e-9)
    voice = np.where(ok, v-mean[ev], 0)
    # Phrases: how loud each one is, and the line inside it.
    ph = F['phrase'][a:b]; ph = ph-ph[0]; m = ph.max()+1
    pw = np.bincount(ph, lw, m); good = pw > 2
    of = lambda q: np.bincount(ph, lw*q, m)/np.maximum(pw, 1e-9)
    inner = lambda q: ndimage.gaussian_filter1d(q, 1.)-of(q)[ph]
    # Where the beats fall inside eight beats, tempo aside.
    late = []
    beat = F['beat'][a:b]
    for q in np.arange(beat[0], beat[-1]-8, 8):
        k = (beat >= q) & (beat < q+8)
        if k.sum() > 5:
            A = np.stack([T.time[a:b][k], np.ones(k.sum())], 1)
            late.append(np.abs(r['times'][k]-A@np.linalg.lstsq(A, r['times'][k], rcond=None)[0]))
    # The foot: how much of the time until the next attack it is down, here and in the recording.
    foot, fw = T.foot(T.time[a:b], np.append(T.time[a+1:b], T.time[b-1]+.5)), r['foot_w']
    return dict(tempo=corr(mine, theirs, w), tempo_error=float(100*np.sqrt(np.average((mine-theirs)**2, weights=w))), rubato=float(sd(mine, w)/sd(theirs, w)), timing=float(1000*np.median(np.concatenate(late))),
                loudness=corr(loud, r['loud'], lw), range=float(sd(loud, lw)/sd(r['loud'], lw)), phrases=corr(of(loud)[good], of(r['loud'])[good], pw[good]) if good.sum() > 3 else np.nan,
                line=corr(inner(loud), inner(r['loud']), lw), voicing=corr(voice, r['voice'], r['voice_w']), foot=corr(foot, r['foot'], fw), length=float((T.time[b-1]-T.time[a])/(r['times'][-1]-r['times'][0])), kept=T.kept, pedal=float(np.average(foot, weights=fw**2+1e-9)), pedal_heard=float(np.average(r['foot']+.5, weights=fw**2+1e-9)))


SHOWN = ('tempo', 'tempo_error', 'rubato', 'timing', 'loudness', 'range', 'phrases', 'line', 'voicing', 'foot', 'length', 'kept', 'pedal', 'pedal_heard')


def table(rows, kinds):
    """Mean over works, longer recordings counting more inside a work."""
    out = {}
    for kind in kinds:
        mine = [r for r in rows if r['kind'] == kind]
        works = sorted({r['work'] for r in mine})
        if works:
            out[kind] = {k: float(np.nanmean([np.average(v, weights=n) if len(v := np.array([r[k] for r in q if np.isfinite(r[k])])) and len(n := np.array([r['size'] for r in q if np.isfinite(r[k])], float)) else np.nan
                                              for q in ([r for r in mine if r['work'] == w] for w in works)])) for k in SHOWN}
    return out


def show(t):
    print(f"{'':22}"+''.join(f'{k:>12}' for k in SHOWN))
    for kind, v in t.items():
        print(f'{kind:22}'+''.join(f'{v[k]:12.3f}' for k in SHOWN))


def manner(folder, F, r, traits, name):
    """A profile that carries only a way of playing."""
    p = Path(folder)/f'{name}.pvp'
    p.write_text(f"pianoviz-profile\t1\nid\t{name}\nname\t{name}\nscore\t-\nbpm\t0\nconfidence\t1\ntraits\t{' '.join(f'{v:.5f}' for v in traits)}\nmodel\t{release()}\n", encoding='utf8')
    return p


def measure():
    data, names = learn.recordings()
    models(data)
    keys = sorted({r['score'] for r in data})
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(lambda j: game(*j), [(k, m, f'-{m}') for k in keys for m in ('Straight', 'Previous')]))
    presets = list(names_of_presets())
    rows = []
    who = {f['name']: f.get('who', '') for f in (json.loads(p.read_text(encoding='utf8')) for p in match.OUT.glob('*.json'))}
    with tempfile.TemporaryDirectory() as tmp:
        def job(key):
            out = []
            mine = [r for r in data if r['score'] == key]
            F = mine[0]['F']
            fixed = {'straight': Take(F, GAME/f'{key}.Straight.txt', GAME/f'{key}.Straight.clock', False), 'previous ML': Take(F, GAME/f'{key}.Previous.txt', GAME/f'{key}.Previous.clock', False)}
            for work in sorted({r['work'] for r in mine}):
                name = f"{key[:8]}_{work.replace('/', '_')}"
                takes = dict(fixed)
                takes['new ML'] = perform(F, key, tmp, name+'_new', model=held_name(work))
                takes['new ML, no model'] = perform(F, key, tmp, name+'_bare', '-set=learned:0', model=held_name(work))
                for p in presets:
                    takes['preset '+p] = perform(F, key, tmp, name+'_'+p, f'-preset={p}', model=held_name(work))
                z = np.load(held_name(work).with_suffix('.npz'))
                for r in (r for r in mine if r['work'] == work):
                    each = dict(takes)
                    same = [i for i, n in enumerate(z['names']) if i in z['used'] and who.get(str(n)) and who.get(str(n)) == who.get(r['name'])]
                    if same:
                        each['same pianist, other works'] = perform(F, key, tmp, f"{name}_{r['who']}_{r['visit']}_same", f"-profile={manner(tmp, F, r, z['people'][same].mean(0), f'{name}_{r['who']}_same')}", model=held_name(work))
                        each['  the same without it'] = takes['new ML']
                    profile = learn.PROFILES/f"{r['audio']}.pvp"
                    each['following it'] = perform(F, key, tmp, f"{name}_{r['who']}_{r['visit']}_ref", f'-profile={profile}', '-set=reference:100')
                    for kind, T in each.items():
                        out.append(dict(kind=kind, work=work, name=r['name'], size=r['b']-r['a'], **against(r, T)))
            return out
        with ThreadPoolExecutor(4) as pool:
            for got in pool.map(job, keys):
                rows += got
    kinds = list(dict.fromkeys(r['kind'] for r in rows))
    t = table(rows, kinds)
    show(t)
    # Two pianists at the same music disagree too. That is as close as anyone should expect to come.
    twice = {}
    for r in data:
        twice.setdefault((r['score'], r['work']), {}).setdefault(r['name'], r)
    for (key, work), rs in twice.items():
        rs = list(rs.values())
        for i, p in enumerate(rs):
            for q in rs[i+1:]:
                lo, hi = max(p['a'], q['a']), min(p['b'], q['b'])
                if hi-lo < 100:
                    continue
                cut = lambda r, k: r[k][lo-r['a']:hi-r['a']]
                w = np.minimum(cut(p, 'loud_w'), cut(q, 'loud_w'))
                P, Q = (learn.heard_as(dict(F=r['F'], a=lo, b=hi), cut(r, 'tempo')) for r in (p, q))
                print(f"two pianists, {p['name']} and {q['name']}: tempo {corr(P, Q, cut(p, 'tempo_w')):.3f} loudness {corr(cut(p, 'loud'), cut(q, 'loud'), w):.3f}")
    (sc.HOME/'comparison.json').write_text(json.dumps(dict(release=release(), mean=t, rows=rows), indent=1))


# --- For the ear -----------------------------------------------------------------------------------------------------------

# (score, piece or None, first bar inside it, title)
PASSAGES = [
    ('s139', 3, 5, 'Liszt, Mazeppa, S. 139 No. 4'), ('s139', 7, 0, 'Liszt, Wilde Jagd, S. 139 No. 8'), ('s139', 11, 0, 'Liszt, Chasse-neige, S. 139 No. 12'), ('s139', 6, 0, 'Liszt, Eroica, S. 139 No. 7'),
    ('s139', 8, 0, 'Liszt, Ricordanza, S. 139 No. 9'), ('s139', 10, 0, 'Liszt, Harmonies du soir, S. 139 No. 11'), ('s139', 2, 0, 'Liszt, Paysage, S. 139 No. 3'),
    ('s137', 2, 0, 'Liszt, S. 137 No. 3'), ('s137', 8, 0, 'Liszt, S. 137 No. 9'), ('s137', 10, 0, 'Liszt, S. 137 No. 11'),
    ('op10no4', None, 0, 'Chopin, Op. 10 No. 4'), ('op10no1', None, 0, 'Chopin, Op. 10 No. 1'), ('op25no5', None, 44, 'Chopin, Op. 25 No. 5, middle section'),
    ('v331', None, 0, 'Mozart, Turkish March, a concert arrangement'), ('op23no5', None, 34, 'Rachmaninoff, Op. 23 No. 5, middle section'), ('op39no6', None, 0, 'Rachmaninoff, Op. 39 No. 6'), ('s141no6', None, 0, 'Liszt, Paganini Study No. 6'),
    ('op13no8', 1, 0, 'Beethoven, Op. 13, Adagio cantabile'), ('s541no3', None, 0, 'Liszt, Liebestraum No. 3'),
]
FEW = ('romantic', 'delicate', 'dramatic', 'precise')
ALL = 's541no3'                                       # one piece with every preset
SECONDS = 36


def excerpt(T, t0, t1, out):
    """A passage as an event file: what the pedals and the tone were set to before it, then the notes."""
    e = np.loadtxt(T.events, ndmin=2)[:, :4]
    kind = e[:, 1].astype(int) & 0xf0
    rows, state = [], {}
    for t, s, a, b in e[(kind == 0xb0) & (e[:, 0] < t0)]:
        state[int(s), int(a)] = b
    rows += [(.1, s, a, b) for (s, a), b in state.items()]
    down = set()
    for (t, s, a, b), k in zip(e, kind):
        if t0-1e-6 <= t < t1:
            q = (int(s) & 15, int(a))
            if k == 0x90 and b:
                down.add(q)
            elif k in (0x80, 0x90):
                if q not in down:
                    continue
                down.discard(q)
            rows.append((t-t0+.3, s, a, b))
    end = t1-t0+.3
    rows += [(end, 0x80 | c, p, 0) for c, p in down]+[(end+.25, s, 64, 0) for s in {s for (s, a) in state} | {0xb0 | c for c in range(3)}]
    rows.sort(key=lambda r: r[0])
    Path(out).write_text('\n'.join(f'{t:.6f} {int(s)} {int(a)} {int(b)}' for t, s, a, b in rows)+'\n')


def squeeze(wav, out, gain=0.):
    """A small file that any browser plays."""
    r = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', str(wav), '-af', f'volume={gain:.2f}dB,afade=t=out:st={max(0, length(wav)-1.2):.2f}:d=1.2', '-c:a', 'aac', '-b:a', '160k', '-movflags', '+faststart', str(out)], capture_output=True)
    if r.returncode:
        raise RuntimeError(r.stderr.decode(errors='replace'))


def length(path):
    return float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(path)], capture_output=True, text=True).stdout)


def loud(path):
    x = listen.samples(path, 16000)
    peak = float(np.abs(x).max())
    f = np.sqrt(np.add.reduceat(x.astype('f8')**2, np.arange(0, len(x), 6400))/6400)
    return 20*np.log10(np.sqrt(np.mean(f[f > .1*f.max()]**2))+1e-9), peak


def lines(F, a, b, seconds, level, centre=True):
    """Tempo and loudness as a listener follows them: percent and steps of loudness away from the passage's own middle."""
    beat = F['beat'][a:b]
    slow = learn.heard_as(dict(F=F, a=a, b=b), learn.bend(F, F['seconds'][a:b], seconds))
    v = ndimage.gaussian_filter1d(level, 1.5)
    grid = np.linspace(beat[0], beat[-1], 160)
    return dict(tempo=[round(float(x), 1) for x in 100*(np.exp(np.median(slow)-np.interp(grid, beat, slow))-1)], loud=[round(float(x), 1) for x in np.interp(grid, beat, v)-np.average(v)])


def listening():
    data, _ = learn.recordings()
    about = {m['name']: m for m in (json.loads(p.read_text('utf8')) for p in match.OUT.glob('*.json'))}
    keys = {n: sc.digest(sc.SHEETS/f'{n}.pdf') for n, *_ in PASSAGES}
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(lambda j: game(*j), [(k, m, f'-{m}') for k in sorted(set(keys.values())) for m in ('Straight', 'Previous')]))
    presets = names_of_presets()
    OUT.mkdir(parents=True, exist_ok=True)
    F = {n: engine.features(k) for n, k in keys.items()}
    page, jobs = [], []
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for i, (name, piece, first, title) in enumerate(PASSAGES):
            key, f = keys[name], F[name]
            score, info = sc.load(key), match.companion(key)
            starts = np.array([q['start'] for q in score.bars])
            ps = info['structure']['pieces']
            b0 = (ps[piece]['bar'] if piece is not None else 0)+first
            stop = ps[piece]['end'] if piece is not None else len(score.bars)
            heard = [r for r in data if r['score'] == key and f['beat'][r['a']] <= starts[b0]+1.5 and f['beat'][r['b']-1] > starts[min(stop-1, b0+4)]]
            versions = [('Straight', Take(f, game(key, 'Straight'), GAME/f'{key}.Straight.clock', False), 'The page exactly as written, at the tempo the game starts with'),
                        ('Previous ML', Take(f, game(key, 'Previous'), GAME/f'{key}.Previous.clock', False), 'The performer before this work')]
            natural = perform(f, key, tmp, f'{i}_natural')
            versions.append(('Natural', natural, presets['natural'][1]))
            for p in (list(presets)[1:] if name == ALL else FEW):
                versions.append((presets[p][0], perform(f, key, tmp, f'{i}_{p}', f'-preset={p}'), presets[p][1]))
            for r in heard:
                who = about[r['name']]['who']
                if not any(v[0] == f'After {who}' for v in versions):
                    versions.append((f'After {who}', perform(f, key, tmp, f"{i}_after{r['who']}", f"-profile={learn.PROFILES/(r['audio']+'.pvp')}", '-set=reference:100'), f'The timing and touch learned from the recording by {who}'))
            # About the same number of seconds for the natural performance, ending with a bar.
            at = np.interp(starts, natural.clock[:, 0], natural.clock[:, 1])
            b1 = min(stop, int(np.searchsorted(at, at[b0]+SECONDS)))
            for r in heard:
                b1 = min(b1, int(np.searchsorted(starts, f['beat'][r['b']-1]+.01)-1))
            lo, hi = starts[b0], starts[b1] if b1 < len(starts) else f['beat'][-1]+1
            a, b = np.searchsorted(f['beat'], [lo-1e-6, hi-1e-6])
            entry = dict(title=title, bars=f'{first+1} to {first+b1-b0}', from_=lo, to=hi, lines=[[float(s), k+first+1] for k, s in enumerate(starts[b0:b1])], versions=[])
            page.append(entry)
            for r in heard:
                x, y = max(a, r['a']), min(b, r['b'])
                t = r['times'][x-r['a']:y-r['a']]
                who = about[r['name']]['who']
                out = OUT/f"{i:02}_recording_{r['who']}.m4a"
                v = dict(name=who, note='The recording', recording=True, file=out.name, **lines(f, x, y, t, r['loud'][x-r['a']:y-r['a']]), sync=[[round(float(q), 3), round(float(s-t[0]+.3), 3)] for q, s in zip(f['beat'][x:y:4], t[::4])])
                entry['versions'].append(v)
                jobs.append((None, about[r['name']]['audio'], out, (max(0, t[0]-.3), t[-1]-t[0]+1.6), entry))
            for k, (label, T, note) in enumerate(versions):
                t0, t1 = np.interp([lo, hi], T.clock[:, 0], T.clock[:, 1])
                e = tmp/f'{i}_{k}.events'; excerpt(T, t0, t1, e)
                n = np.bincount(f['event'], ~np.isnan(T.vel), len(f['beat'])); level = np.bincount(f['event'], np.nan_to_num(T.vel), len(f['beat']))/np.maximum(1, n)
                sync = [[round(float(q), 3), round(float(np.interp(q, T.clock[:, 0], T.clock[:, 1])-t0+.3), 3)] for q in np.arange(lo, hi, 1.)]
                out = OUT/f"{i:02}_{label.lower().replace(' ', '_')}.m4a"
                entry['versions'].append(dict(name=label, note=note, file=out.name, **lines(f, a, b, T.time[a:b], level[a:b]), sync=sync))
                jobs.append((e, None, out, None, entry))
        def make(job):
            events, audio, out, part, _ = job
            wav = tmp/(out.stem+'.wav')
            if events:
                engine.render(events, wav)
            else:
                subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-ss', f'{part[0]:.3f}', '-t', f'{part[1]:.3f}', '-i', str(audio), '-ac', '2', '-ar', '48000', str(wav)], check=True)
            return loud(wav)
        with ThreadPoolExecutor(6) as pool:
            levels = list(pool.map(make, jobs))
        # Recordings are set to the loudness of the natural performance. The game's own performances keep their differences.
        want = {id(j[4]): l[0] for j, l in zip(jobs, levels) if j[2].stem.endswith('_natural')}
        def finish(j):
            (events, _, out, _, entry), (l, peak) = j
            gain = 0. if events else min(want[id(entry)]-l, 20*np.log10(.89/peak))
            squeeze(tmp/(out.stem+'.wav'), out, gain)
            return out.stem, l, 20*np.log10(peak+1e-9)
        with ThreadPoolExecutor(4) as pool:
            for stem, l, peak in pool.map(finish, zip(jobs, levels)):
                print(f'{stem:44} {l:6.1f} dB, peak {peak:5.1f} dBFS')
    keep = {j[2].name for j in jobs}
    for f in OUT.glob('*.m4a'):
        if f.name not in keep:
            f.unlink()
    text = (Path(__file__).parent/'listening.html').read_text('utf8').replace('/*DATA*/[]', json.dumps(page, ensure_ascii=False).replace('</', '<\\/'))
    (OUT/'index.html').write_text(text, 'utf8')
    print(OUT/'index.html')


def names_of_presets():
    import re
    text = (sc.ROOT/'Source/Vision/Performance/InterpretationStyles.cpp').read_text(encoding='utf8').split('Factory()')[1]
    return {m[0]: (m[1], m[2]) for m in re.findall(r'\{?"([a-z_]+)", "([^"]+)", "([^"]+)"', text)}


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf8', errors='replace')
    if '-measure' in sys.argv:
        measure()
    if '-listen' in sys.argv:
        listening()
