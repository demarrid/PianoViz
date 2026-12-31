"""Which music is this, and where does it lie in the score?

  python match.py AUDIO [PDF ...]        try the PDFs (all known scores without any), print and save the best match
  python match.py -all                   every recording in the folder

A recording may hold one piece of a collection, part of a movement, extra repeats, cuts, applause or silence. The search
walks through the whole score at once. It may wait outside the music, move at any sensible speed, and jump to another bar
at a price. Nothing is ever stretched to fill the score."""
import json, sys, time
from pathlib import Path
import numpy as np
import listen, score as sc

VERSION = 1
AUDIO = Path('C:/Real/Piano/audio')
OUT = sc.HOME/'matches'
STEP = .1                                                 # seconds per audio frame, and of nominal score time
RATES = np.array([0, 1, 2, 3, 4, 5, 6])                   # half score frames per audio frame: up to three times the nominal tempo


def companion(key):
    f = sc.HOME/'scores'/f'{key}.json'
    return json.loads(f.read_text('utf8')) if f.exists() else None


def layout(score, info):
    """Nominal seconds for every bar, piece by piece, so that a frame of score lasts about as long as one of sound."""
    q = np.full(len(score.bars), 100.)
    for p in info['structure']['pieces']:
        q[p['bar']:p['end']] = p['tempo']
    length = np.array([b['length'] for b in score.bars])
    seconds = length*60/q
    return np.concatenate([[0], np.cumsum(seconds)]), q


def picture(score, info, half=STEP/2, only=None):
    """The score as `listen.outline` would hear it. Frames are half a step long."""
    at, q = layout(score, info)
    n = int(at[-1]/half)+2
    a = np.zeros((n, listen.KEYS), 'f')
    start = np.array([b['start'] for b in score.bars])
    rows = sc.sounding(score)
    bars = score.notes['bar'][[r[4] for r in rows]]
    for (beat, end, pitch, _, _), b in zip(rows, bars):
        if only and not only[0] <= b < only[1]:
            continue
        if not listen.LOW <= pitch < listen.LOW+listen.KEYS:
            continue
        t = at[b]+(beat-start[b])*60/q[b]
        i = int(t/half)
        k = min(int(max(3, min(1.2, (end-beat)*60/q[b])/half)), n-i-1)
        if k > 0:
            a[i:i+k, pitch-listen.LOW] = np.maximum(a[i:i+k, pitch-listen.LOW], np.exp(-np.arange(k)*half/.45))
    a = np.sqrt(a@listen.partials())
    a = np.maximum(0, a-.6*a.mean(1, keepdims=True))
    size = np.linalg.norm(a, axis=1)
    return a/np.maximum(.1, size)[:, None], at


def walk(sound, heard, page, entries, step=STEP, jump=45., door=14., gain=60.):
    """Viterbi over (score frame | outside the music). Returns the score frame of each audio frame, -1 outside."""
    T, N = len(sound), len(page)
    s = sound@page.T                                      # (T, N) cosine
    # A thick passage resembles everything a little. What counts is how much better a place fits than it usually does.
    some = s[::max(1, T//600)]
    top = -np.partition(-some, max(1, len(some)//20), axis=0)[:max(1, len(some)//20)].mean(0)
    usual = some.mean(0)
    s = s-(.5*usual+.5*top*.75)
    base = np.percentile(s[:: max(1, T//400)], 90, axis=1)
    level = float(np.median(base))
    s = gain*step*(s-level-.04)
    s[heard < .06*np.percentile(heard, 90)] = -2.5*step   # silence fits nothing and excludes nothing
    cost = np.array([.45, .15, .0, .1, .35, .8, 1.5])*(step/.1)**.5     # by RATES: standing still is rarest
    score_ = np.full(N, -1e9, 'f')
    out_ = 0.
    back = np.zeros((T, N), np.int8)
    leave = np.zeros(T, np.int32)                         # where the music stopped, if this frame is outside
    source = np.zeros(T, np.int32)                        # best frame to jump from
    enter = np.full(N, -1e9, 'f')
    enter[entries] = 0
    for t in range(T):
        best = np.full(N, -1e9, 'f')
        pick = np.zeros(N, np.int8)
        for k, r in enumerate(RATES):
            cand = np.full(N, -1e9, 'f')
            cand[r:] = score_[:N-r]-cost[k] if r else score_-cost[k]
            better = cand > best
            best[better] = cand[better]
            pick[better] = k
        j = int(score_.argmax())
        source[t] = j
        hop = score_[j]-jump+enter
        better = hop > best
        best[better] = hop[better]; pick[better] = 7
        come = out_-door+enter
        better = come > best
        best[better] = come[better]; pick[better] = 8
        stay, stop = out_, score_[j]-door
        leave[t] = j if stop > stay else -1
        out_ = max(stay, stop)
        score_ = best+s[t]
        back[t] = pick
    path = np.full(T, -1)
    here = int(score_.argmax()) if score_.max() > out_ else -1
    total = max(float(score_.max()), out_)
    for t in range(T-1, -1, -1):
        path[t] = here
        if here < 0:
            here = leave[t]
        else:
            k = back[t, here]
            here = here-RATES[k] if k < 7 else source[t] if k == 7 else -1
    return path, total, s, level


def runs(path, limit=30):
    """Unbroken stretches of the score: [(first audio frame, last+1)]."""
    out = []
    a = None
    for t in range(len(path)+1):
        ok = t < len(path) and path[t] >= 0
        if a is None and ok:
            a = t
        elif a is not None and (not ok or not 0 <= path[t]-path[t-1] <= RATES[-1]):
            out.append((a, t))
            a = t if ok else None
    return out


def against(audio, score, info, step=STEP, only=None, **price):
    """The best reading of one recording against one score, or against the bars in `only`."""
    sound, heard = audio
    page, at = picture(score, info, step/2, only)
    half = step/2
    entries = np.unique(np.clip((at[:-1]/half).astype(int), 0, len(page)-1))
    if only:
        entries = entries[(entries >= int(at[only[0]]/half)) & (entries < int(at[only[1]]/half))]
    path, total, s, level = walk(sound, heard, page, entries, step, **price)
    pieces = info['structure']['pieces']
    bar_of = lambda f: int(np.clip(np.searchsorted(at, f*half+1e-6, 'right')-1, 0, len(score.bars)-1))
    parts = []
    for a, b in runs(path):
        support = s[np.arange(a, b), path[a:b]]
        keep = heard[a:b] > .06*np.percentile(heard, 90)
        fit = float(np.mean(support[keep] > 0)) if keep.any() else 0
        parts.append(dict(start=a*step, end=b*step, bar=bar_of(path[a]), last=bar_of(path[b-1]), fit=round(fit, 3), gain=round(float(support.sum()), 1),
                          pace=round(float((path[b-1]-path[a])*half/max(step, (b-a)*step)), 3)))
    return dict(total=total/len(sound)/step, parts=parts, path=path, at=at, level=level, pieces=pieces)


def summary(m, score, info, seconds):
    """Pieces touched, confidence and what was left out."""
    good = [p for p in m['parts'] if p['end']-p['start'] >= 2 and p['fit'] > .35]
    inside = sum(p['end']-p['start'] for p in good)
    held = {}
    for p in good:
        for piece in m['pieces']:
            lo, hi = max(p['bar'], piece['bar']), min(p['last']+1, piece['end'])
            if hi > lo:
                share = (p['end']-p['start'])*(hi-lo)/max(1, p['last']+1-p['bar'])
                held[piece['id']] = held.get(piece['id'], 0)+share
    return dict(gain=round(m['total'], 4), inside=round(inside/seconds, 3), fit=round(float(np.average([p['fit'] for p in good], weights=[p['end']-p['start'] for p in good])) if good else 0, 3),
                pieces={k: round(v, 1) for k, v in sorted(held.items(), key=lambda kv: -kv[1])}, parts=m['parts'])


def confidence(best, other, summ):
    """How sure the choice of score is: how well it fits and how far ahead of the next it lies."""
    ahead = 1-max(0., other)/max(best, 1e-6)
    return round(float(np.clip(min(1, best/2.)*min(1, summ['inside']/.6)*summ['fit']*min(1, .65+ahead*1.6), 0, 1)), 3)


def tempo_curve(m, score, info, step):
    """Beats against seconds inside each matched part, at bar lines: [[bar, seconds]]."""
    out = []
    half = step/2
    for a, b in runs(m['path']):
        if (b-a)*step < 2:
            continue
        where = m['path'][a:b]*half
        first, last = np.searchsorted(m['at'], [where[0], where[-1]])
        rows = [[int(k), round(float(np.interp(m['at'][k], where+np.arange(b-a)*1e-7, (a+np.arange(b-a))*step)), 2)] for k in range(first, min(last+1, len(m['at'])))]
        if len(rows) > 1:
            out.append(rows)
    return out


def identify(path, pdfs, save=True):
    """Match one recording against several scores and record everything a person would need to check it."""
    feat, key = listen.features(path)
    step = .2
    audio = listen.outline(feat['level'], 20)
    seconds = len(audio[0])*step
    rows = []
    for name, score_key in pdfs:
        score, info = sc.load(score_key), companion(score_key)
        m = against(audio, score, info, step)
        rows.append((m['total'], name, score_key, score, info, m, summary(m, score, info, seconds)))
    rows.sort(key=lambda r: -r[0])
    total, name, score_key, score, info, m, s = rows[0]
    held = [p for p in info['structure']['pieces'] if s['pieces'].get(p['id'], 0) > .08*seconds]
    # Applause or the start of an encore can resemble something elsewhere in the score. It belongs to no piece that is really played.
    inside = lambda q: any(p['bar'] <= (q['bar']+q['last'])/2 < p['end'] for p in held)
    s['parts'] = [q for q in s['parts'] if q['fit'] > .35 and inside(q) and (q['pace'] > .12 or q['end']-q['start'] < 6)]
    long = [q for q in s['parts'] if q['end']-q['start'] >= 3] or s['parts']
    lo = min((q['bar'] for q in long), default=0)
    lo = max(lo, min((p['bar'] for p in held), default=0))
    hi = max((q['last'] for q in long), default=0)
    hi = min(hi, max((p['end']-1 for p in held), default=0))
    covered = [(q['start'], q['end']) for q in s['parts']]
    gaps, at = [], 0.
    for a, b in covered+[(seconds, seconds)]:
        if a-at > 1.5:
            gaps.append([round(at, 1), round(a, 1)])
        at = max(at, b)
    other = rows[1][0] if len(rows) > 1 else 0
    out = dict(version=VERSION, audio=str(path), name=Path(path).name, id=key, seconds=round(seconds, 1), tags=listen.tags(path), detune=round(float(feat['detune']), 3),
               score=score_key, source=name, release=info['release'], pieces=[dict(id=p['id'], title=p['title']) for p in held],
               bars=[int(lo), int(hi)], confidence=confidence(total, other, s), fit=s['fit'], inside=s['inside'], parts=s['parts'], unmatched=gaps, curve=tempo_curve(m, score, info, step),
               alternatives=[dict(source=r[1], score=r[2], gain=round(r[0], 3), pieces=[p['title'] for p in r[4]['structure']['pieces'] if r[6]['pieces'].get(p['id'], 0) > .08*seconds])
                             for r in rows[1:4] if r[0] > .3*total],
               confirmed=False)
    if save:
        OUT.mkdir(parents=True, exist_ok=True)
        f = OUT/f'{key}.json'
        if f.exists():                                    # a person's choice outlives a new search
            old = json.loads(f.read_text('utf8'))
            if old.get('confirmed'):
                out = {**out, **{k: old[k] for k in ('score', 'source', 'pieces', 'bars', 'confirmed') if k in old}}
        tmp = f.with_suffix('.partial')
        tmp.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float), 'utf8')
        tmp.replace(f)
    return out


def known():
    """Every PDF that has both a reading and a companion."""
    return [(p.stem, k) for p in sorted(sc.SHEETS.glob('*.pdf')) if (sc.HOME/'scores'/f'{(k := sc.digest(p))}.json').exists()]


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf8', errors='replace')
    args = sys.argv[1:]
    files = sorted(p for p in AUDIO.iterdir() if p.suffix.lower() in ('.m4a', '.mp3', '.wav', '.flac', '.ogg', '.aac', '.opus')) if '-all' in args else [Path(a) for a in args if not a.lower().endswith('.pdf') and not a.startswith('-')]
    pdfs = [(Path(a).stem, sc.digest(a)) for a in args if a.lower().endswith('.pdf')] or known()
    share = next((a[7:] for a in args if a.startswith('-share=')), None)      # -share=2/6 takes every sixth file
    if share:
        i, n = map(int, share.split('/'))
        files = files[i::n]
    for f in files:
        t = time.time()
        r = identify(f, pdfs)
        print(f"{r['name']}: {r['source']} {' + '.join(p['title'] for p in r['pieces'])}, bars {r['bars'][0]+1}-{r['bars'][1]+1}, confidence {r['confidence']}, fit {r['fit']}, "
              f"inside {r['inside']}, unmatched {r['unmatched']}, or {[(a['source'], a['gain']) for a in r['alternatives']]} ({time.time()-t:.0f} s)", flush=True)
