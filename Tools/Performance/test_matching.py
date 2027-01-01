"""Can a fragment of a recording be placed? Excerpts are cut from recordings whose place is known, damaged, and searched for in every score.

  python test_matching.py            all cases, side by side
  python test_matching.py -study     also run the whole way from a new file to a profile

The recordings are only read. Everything made here lives in a temporary folder."""
import json, os, shutil, sys, tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
from recordings import of

RATE = 22050


def cases():
    """name: (recording, [(from, to) or seconds of nothing], what is done to the sound, scores left out)"""
    return {
        'middle of a piece, applause after it': (of('op39no6'), [5., (40, 130), 'applause'], '', ()),
        'one etude out of a book, another pianist': (of('s139no8', -1), [(60, 150)], '', ()),
        'a leap over many variations': (of('op35book2'), [(100, 170), (300, 370)], '', ()),
        'a passage played twice in a noisy room': (of('v331'), [(30, 75), (30, 75)], 'noise', ()),
        'a tape that runs slowly, so the piano is flat': (of('op23no5'), [(70, 160)], 'slow', ()),
        'a long silence in the middle': (of('op25no5'), [(20, 65), 9., (65, 110)], '', ()),
        'only twenty five seconds': (of('op10no1'), [(50, 75)], '', ()),
        'music that is not in the library': (of('op39no6'), [(40, 130)], '', ('op39no6',)),
        'nothing but noise': (of('op39no6'), [30., 'applause'], 'noise', ()),
    }


def cut(name, folder):
    """The excerpt as a file, and for each second of it the second of the full recording."""
    import listen, match, wave
    source, pieces, spoil, _ = cases()[name]
    x = listen.samples(next(match.AUDIO.glob(source+'.*')), RATE)
    rng = np.random.default_rng(5)
    level = np.sqrt(np.mean(x**2))
    out, where = [], []
    for p in pieces:
        if isinstance(p, tuple):
            out.append(x[int(p[0]*RATE):int(p[1]*RATE)].copy()); where.append(np.arange(len(out[-1]))/RATE+p[0])
        else:
            n = int((8. if p == 'applause' else p)*RATE)
            out.append(rng.normal(0, level*(.8 if p == 'applause' else .003), n).astype('f')); where.append(np.full(n, np.nan))
    y, where = np.concatenate(out), np.concatenate(where)
    if spoil == 'noise':
        y = y+rng.normal(0, level*.18, len(y)).astype('f')
    if spoil == 'slow':                                  # like a tape that runs slowly
        at = np.arange(0, len(y)-1, .982)
        y, where = np.interp(at, np.arange(len(y)), y).astype('f'), np.interp(at, np.arange(len(y)), where)
    f = Path(folder)/f'{abs(hash(name))%10**8}.wav'
    with wave.open(str(f), 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE)
        w.writeframes((np.clip(y, -1, 1)*32767).astype('<i2').tobytes())
    return f, where


def use(home):
    sys.path.insert(0, str(Path(__file__).parent))
    import score as sc
    if home:
        sc.HOME = Path(home)


def one(job):
    name, home = job
    use(home)
    import match
    source, _, _, without = cases()[name]
    f, where = cut(name, home)
    r = match.identify(f, [(n, k) for n, k in match.known() if n not in without], save=False)
    true = json.loads(next(p for p in (Path(__file__).resolve().parents[2]/'Saved/Performance/matches').glob('*.json') if Path(json.loads(p.read_text('utf8'))['name']).stem == source).read_text('utf8'))
    rows = np.array([q for run in true['curve'] for q in run], float)
    rows = rows[np.argsort(rows[:, 1])]
    wrong, seen = [], 0.
    if r['score'] == true['score']:
        for run in r['curve']:
            for bar, t in run:
                s = where[min(len(where)-1, int(t*RATE))]
                if np.isfinite(s) and rows[0, 1] <= s <= rows[-1, 1]:
                    wrong.append(abs(bar-np.interp(s, rows[:, 1], rows[:, 0])))
    return dict(name=name, truth=true['source'], found=r['source'], pieces=[p['title'] for p in r['pieces']], bars=[b+1 for b in r['bars']], confidence=r['confidence'], error=float(np.median(wrong)) if wrong else np.nan,
                far=float(np.mean(np.array(wrong) > 1.5)) if wrong else np.nan, unmatched=r['unmatched'], length=len(where)/RATE)


def main():
    real = Path(__file__).resolve().parents[2]/'Saved/Performance'
    failed = []
    with tempfile.TemporaryDirectory() as home:
        for d in ('scores', 'features', 'text'):
            shutil.copytree(real/d, Path(home)/d)
        for n in ('model.pt', 'release.json', 'loudness.pkl'):
            shutil.copy2(real/n, home)
        with ProcessPoolExecutor(4) as pool:
            for r in pool.map(one, [(n, home) for n in cases()]):
                known = r['name'] not in ('music that is not in the library', 'nothing but noise')
                ok = r['found'] == r['truth'] and r['error'] < .6 and r['far'] < .1 if known else r['confidence'] < .5
                print('ok   ' if ok else 'FAIL ', f"{r['name']}: {r['found']} {r['pieces']} bars {r['bars']}, confidence {r['confidence']}, bar error {r['error']:.2f}, {100*r['far']:.0f}% off by more than a bar, unmatched {r['unmatched']} of {r['length']:.0f} s", flush=True)
                if not ok:
                    failed.append(r['name'])
        if '-study' in sys.argv:
            use(home)
            import learn, study, score as sc
            learn.PROFILES = Path(home)/'profiles'
            f, _ = cut('one etude out of a book, another pianist', home)
            said = study.study(f, 's139', sc.digest(sc.SHEETS/'s139.pdf'))
            made = list(learn.PROFILES.glob('*.pvp'))
            ok = 'Wilde Jagd' in said and len(made) == 1 and made[0].stat().st_size > 10000
            print('ok   ' if ok else 'FAIL ', 'from file to profile:', said, [p.stat().st_size for p in made])
            if not ok:
                failed.append('study')
    print('all passed' if not failed else f'failed: {failed}')
    raise SystemExit(bool(failed))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf8', errors='replace')
    main()
