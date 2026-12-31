"""Talk to the compiled interpreter: hand it scores, get features and performances back."""
import os, subprocess, tempfile
from pathlib import Path
import numpy as np
import build, score as sc

HOST = sc.ROOT/'Instrument/Bin/PianoHost.exe'
FEATURES = sc.HOME/'features'


def export(key):
    """The score as the game would hold it: ties joined, grace notes marked."""
    out = FEATURES/f'{key}.txt'
    where = sc.folder(key)
    newest = max(f.stat().st_mtime for f in where.iterdir() if f.is_file())
    if out.exists() and out.stat().st_mtime > max(newest, Path(sc.__file__).stat().st_mtime, Path(__file__).stat().st_mtime):
        return out
    s = sc.load(key)
    rows = [f"b {b['start']:.6f} {b['length']:.6f} {b['meter']:.6f} {b['unit']} {b['fifths']}" for b in s.bars]
    ids = []
    for beat, end, pitch, staff, i in sc.sounding(s):
        rows.append(f"n {beat:.6f} {end-beat:.6f} {pitch} {staff} {int(s.notes['voice'][i])} 0")
        ids.append(i)
    grace = s.notes[s.notes['grace']]
    for r in grace:
        order = 1+sum(1 for q in grace[(grace['bar'] == r['bar']) & (abs(grace['beat']-r['beat']) < 1e-3) & (grace['staff'] == r['staff'])] if q['x'] > r['x'])
        rows.append(f"n {r['beat']:.6f} 0.125 {r['pitch']} {r['staff']} {r['voice']} {order}")
        ids.append(-1)
    FEATURES.mkdir(parents=True, exist_ok=True)
    np.save(FEATURES/f'{key}.ids.npy', np.array(ids))
    tmp = out.with_suffix(f'.{os.getpid()}'); tmp.write_text('\n'.join(rows)+'\n'); tmp.replace(out)
    return out


def run(*args):
    if build.build():
        raise RuntimeError('The interpreter did not compile')
    r = subprocess.run([str(build.EXE), *map(str, args)], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr or f'perform failed with {r.returncode}')
    return r.stdout.strip()


def map_of(key):
    return sc.HOME/'scores'/f'{key}.map'


def features(key):
    """dict of arrays for one score. Note rows carry the index of the note in the reading."""
    text = export(key)
    # Several processes may ask at once, so each writes a file of its own.
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)/'features.bin'
        said = run('features', text, map_of(key), out)
        raw = out.read_bytes()
    ne, nn, fe, fn, np_ = np.frombuffer(raw, '<i4', 5)
    at = 20
    def take(shape, kind='<f8'):
        nonlocal at
        n = int(np.prod(shape)); a = np.frombuffer(raw, kind, n, at).reshape(shape); at += n*np.dtype(kind).itemsize
        return a
    events, notes, phrases, ex, nx = take((ne, 7)), take((nn, 5)), take((np_, 4)), take((ne, fe), '<f4'), take((nn, fn), '<f4')
    ids = np.load(FEATURES/f'{key}.ids.npy')
    return dict(id=notes[:, 0].astype(int), beat=events[:, 0], gap=events[:, 1], seconds=events[:, 2], phrase=events[:, 3].astype(int), piece=events[:, 4].astype(int), written=events[:, 5], section=events[:, 6].astype(int),
                index=ids[notes[:, 0].astype(int)], event=notes[:, 1].astype(int), pitch=notes[:, 2].astype(int), length=notes[:, 3], role=notes[:, 4].astype(int), phrases=phrases, ex=ex, nx=nx, said=said)


def play(key, out, *options):
    """Perform a score into an event file. Returns what the interpreter said."""
    return run('play', export(key), map_of(key), out, *options)


def render(events, wav):
    """Through the real instrument."""
    r = subprocess.run([str(HOST), '--render', str(events), str(wav)], capture_output=True)
    if r.returncode:
        raise RuntimeError(f'The instrument failed with {r.returncode}')
    return wav


def read_events(path):
    return np.loadtxt(path, ndmin=2)


if __name__ == '__main__':
    import sys
    for name in sys.argv[1:]:
        f = features(sc.digest(sc.SHEETS/f'{name}.pdf'))
        print(name, f['said'], 'phrase beats', np.round(np.median(f['phrases'][:, 1]-f['phrases'][:, 0]), 1), 'melody', np.mean(f['role'] == 1).round(2), 'bass', np.mean(f['role'] == 2).round(2),
              'finite', np.isfinite(f['ex']).all() and np.isfinite(f['nx']).all(), 'range', abs(f['ex']).max(), abs(f['nx']).max())
