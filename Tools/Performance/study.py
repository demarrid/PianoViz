"""Take in recordings of the score that is open: find the music, listen to every note, learn the pianist's manner.

  python study.py -score=SCORE.pdf RECORDING...               look everywhere, then study what belongs to a known score
  python study.py -score=SCORE.pdf -bars=112-224 RECORDING    the listener says which bars it is
  python study.py -again                                      write every profile afresh from the trained model
  python study.py -stale                                      follow recordings again whose score has been read anew since

The trained network stays as it is. Only the few numbers that describe a pianist are fitted. Recordings are read, never changed."""
import difflib, json, re, sys, time
from pathlib import Path
import numpy as np
import hear, learn, listen, match, score as sc


def tell(share, step):
    print(f'@{share:.3f}|{step}', flush=True)


def who(path, tags):
    """The pianist, from the file name, in the spelling of the recording's own title when that has one."""
    stem = Path(path).stem
    tail = re.sub(r'[_-]+', ' ', re.split(r'\d', stem)[-1]).strip()
    if len(tail) < 3:
        tail = re.sub(r'[_-]+', ' ', stem)
    words = re.findall(r"[^\W\d_]{3,}", ' '.join(str(tags.get(k, '')) for k in ('title', 'artist')))
    near = difflib.get_close_matches(tail.lower(), [w.lower() for w in words], 1, .78)
    if near:
        return next(w for w in words if w.lower() == near[0]).title()
    return tail[:1].upper()+tail[1:]


def put(m):
    match.OUT.mkdir(parents=True, exist_ok=True)
    f = match.OUT/f"{m['id']}.json"
    tmp = f.with_suffix('.partial'); tmp.write_text(json.dumps(m, ensure_ascii=False, indent=1, default=float), 'utf8'); tmp.replace(f)


def place(path, name, key, bars):
    """Match against the bars somebody chose. Their word counts more than the search."""
    feat, audio = listen.features(path)
    score, info = sc.load(key), match.companion(key)
    step = .2
    sound = listen.outline(feat['level'], 20)
    seconds = len(sound[0])*step
    m = match.against(sound, score, info, step, bars)
    s = match.summary(m, score, info, seconds)
    s['parts'] = [q for q in s['parts'] if q['fit'] > .3]
    if not s['parts']:
        return None
    held = [p for p in info['structure']['pieces'] if p['end'] > bars[0] and p['bar'] < bars[1] and s['pieces'].get(p['id'], 0) > 1]
    covered, gaps, at = [(q['start'], q['end']) for q in s['parts']], [], 0.
    for a, b in covered+[(seconds, seconds)]:
        if a-at > 1.5:
            gaps.append([round(at, 1), round(a, 1)])
        at = max(at, b)
    return dict(version=match.VERSION, audio=str(path), name=Path(path).name, id=audio, seconds=round(seconds, 1), tags=listen.tags(path), detune=round(float(feat['detune']), 3), score=key, source=name,
                release=info['release'], pieces=[dict(id=p['id'], title=p['title']) for p in held], bars=[int(min(q['bar'] for q in s['parts'])), int(max(q['last'] for q in s['parts']))],
                confidence=match.confidence(m['total'], 0, s), fit=s['fit'], inside=s['inside'], parts=s['parts'], unmatched=gaps, curve=match.tempo_curve(m, score, info, step), alternatives=[], confirmed=True)


def fit(rs, device=None):
    """The traits of one pianist, with the network held still."""
    import torch
    device = device or ('cuda' if torch.cuda.is_available() else 'cpu')
    out = []
    for state, stats in torch.load(sc.HOME/'model.pt', map_location=device, weights_only=False):
        net = learn.network(len(stats[0]), len(stats[2]), len(state['people.weight'])).to(device)
        net.load_state_dict(state); net.eval()
        for p in net.parameters():
            p.requires_grad_(False)
        average = net.people.weight.mean(0)
        z = average.clone().requires_grad_(True)
        opt = torch.optim.Adam([z], lr=.05)
        t = lambda a: torch.as_tensor(np.asarray(a, 'f'), device=device)
        lots = []
        for r in rs:
            em, es, nm, ns = stats
            lots.append((t(np.clip((r['F']['ex'][r['a']:r['b']]-em)*es, -6, 6))[None], t(np.clip((r['F']['nx'][r['rows']]-nm)*ns, -6, 6)),
                         torch.as_tensor(np.stack([np.zeros(len(r['rows']), int), r['event']], 1), device=device), [(t(v/learn.SCALE[k]), t(w)) for k, (v, w) in enumerate(learn.truth(r))]))
        for _ in range(120):
            loss = .02*((z-average)**2).sum()
            for ex, nx, at, true in lots:
                e, n = net(ex, nx, at, z[None])
                for k, (v, w) in enumerate(true):
                    got = e[0, :, k] if k < 3 else n[:, 0]
                    loss = loss+(w*torch.nn.functional.smooth_l1_loss(got, v, reduction='none')).sum()/w.sum().clamp_min(1e-6)/len(lots)
            opt.zero_grad(); loss.backward(); opt.step()
        out.append(z.detach().cpu().numpy())
    return np.concatenate(out)


def release():
    return json.loads((sc.HOME/'release.json').read_text())['release']


def study(path, name, key, bars=None):
    """Returns one line about what was found."""
    path = Path(path)
    tell(.05, f'Looking for {path.name} in the music')
    m = place(path, name, key, bars) if bars else match.identify(path, [(n, k) for k, n in {**{k: n for n, k in match.known()}, key: name}.items()])
    if not m or not m['parts']:
        return f'{path.name}: none of it was found in this music.'
    m['who'] = who(path, m['tags'])
    put(m)
    jobs = [m]
    other = next((a for a in m['alternatives'] if a['score'] == key), None) if m['score'] != key else None
    if other and other['gain'] > .75*m['alternatives'][0]['gain']:
        again = place(path, name, key, (0, len(sc.load(key).bars)))
        if again:
            jobs.append({**again, 'who': m['who'], 'confirmed': False})
    said = ''
    for k, job in enumerate(jobs):
        tell(.35+.3*k, 'Listening to every note')
        x = listen.samples(path)
        score, info = sc.load(job['score']), match.companion(job['score'])
        notes, extra = hear.measure(x, score, info, hear.parts_from(job, score, info), job['detune'])
        rs = learn.recordings([(m['id'], notes, {**extra, 'score': job['score'], 'source': job['source'], 'name': job['name'], 'release': job['release']})])[0]
        if not rs:
            said = said or 'too little of it was clear enough to learn from'
            continue
        if k == 0:
            hear.save(m['id'], notes, extra, job)
        tell(.6+.3*k, 'Learning the manner of the pianist')
        learn.write_profile(rs, fit(rs), release(), job, '' if k == 0 else f".{job['score'][:8]}")
    pieces = ' and '.join(p['title'] for p in m['pieces']) or m['source']
    sure = 'as you said' if m['confirmed'] else 'certain' if m['confidence'] > .85 else 'likely' if m['confidence'] > .65 else 'uncertain, please check'
    return f"{m['who']}: {pieces}, bars {m['bars'][0]+1} to {m['bars'][1]+1}, {sure}{'. '+said if said else ''}"


def stale():
    """Recordings are tied to bars and notes of a reading. A new reading of the same PDF numbers them differently."""
    out = []
    for f in sorted(match.OUT.glob('*.json')):
        m = json.loads(f.read_text('utf8'))
        if m['release'] != sc.release(m['score']) and Path(m['audio']).exists():
            out.append(m)
    return out


def refresh(m):
    path = Path(m['audio'])
    new = match.identify(path, [(m['source'], m['score'])], save=False)
    new['alternatives'], new['confirmed'] = m['alternatives'], m.get('confirmed', False)
    if m['alternatives']:                                  # against one score alone nothing else can come close
        new['confidence'] = min(new['confidence'], m['confidence'])
    if not new['parts']:
        return f"{m['name']}: lost in the new reading, left as it was"
    new['who'] = m.get('who') or who(path, m['tags'])
    put(new)
    notes, now = hear.recording(path)
    return f"{m['name']}: bars {m['bars'][0]+1}-{m['bars'][1]+1} are now {now['bars'][0]+1}-{now['bars'][1]+1}, {len(notes)} notes, confidence {now['confidence']}"


def again():
    """Fresh profiles for everything that was heard, with the traits the model was trained with."""
    import torch
    nets = torch.load(sc.HOME/'model.pt', map_location='cpu', weights_only=False)
    people = np.concatenate([s['people.weight'].numpy() for s, _ in nets], 1)
    data, names = learn.recordings()
    known = json.loads((sc.HOME/'release.json').read_text())
    for name in names:
        rs = [r for r in data if r['name'] == name]
        f = match.OUT/f"{rs[0]['audio']}.json"
        m = json.loads(f.read_text('utf8')); m['who'] = who(m['audio'], m['tags']); put(m)
        z = people[known['names'].index(name)] if name in known['names'] else fit(rs)
        print(name, m['who'], learn.write_profile(rs, z, known['release'], m).name, flush=True)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf8', errors='replace')
    args = sys.argv[1:]
    if '-stale' in args:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(4) as pool:
            for line in pool.map(refresh, stale()):
                print(line, flush=True)
        raise SystemExit
    if '-again' in args:
        again(); raise SystemExit
    pdf = next(Path(a[7:]) for a in args if a.startswith('-score='))
    bars = next((tuple(map(int, a[6:].split('-'))) for a in args if a.startswith('-bars=')), None)
    files = [a for a in args if not a.startswith('-')]
    key = sc.digest(pdf)
    said = []
    for i, f in enumerate(files):
        tell = lambda share, step, i=i: print(f'@{(i+share)/len(files):.3f}|{step}', flush=True)
        try:
            said.append(study(f, pdf.stem, key, bars))
        except Exception as e:
            if len(files) == 1:
                raise
            said.append(f'{Path(f).name}: {e}')
        print(said[-1], flush=True)
    if len(files) > 1:
        print(f'{len(files)} recordings compared. {sum(": none" not in s for s in said)} belong to scores you have.')
