"""Is every planned strike in the sound? Renders a performance with and without some of its strikes and looks for the difference.

  python check_attacks.py [EVENTS ...]       event files, or the made-up passages of test_strokes.py

Needs the engine (bench.py builds it) and is most telling with Felt.bank in Instrument. For each strike the difference in its first
moments is compared with the same strike played alone. 1 means that it sounds in full, 0 that it is missing."""
import sys, tempfile
from pathlib import Path
import numpy as np
import bench, test_strokes as ts

RATE = 48000


def strikes(rows):
    """(on, off, status of the channel, key, velocity) and everything that is not a note."""
    notes, rest, down = [], [], {}
    for t, s, a, b in rows:
        kind, where = s & 0xf0, (s & 15, a)
        if kind == 0x90 and b:
            down[where] = len(notes); notes.append([t, t, s, a, b])
        elif kind in (0x80, 0x90):
            if where in down:
                notes[down.pop(where)][1] = t
        else:
            rest.append((t, s, a, b))
    return notes, rest


def render(engine, notes, rest, end, folder):
    rows = [(t, s, a, b, 1) for t, s, a, b in rest]+[(n[0], n[2], n[3], n[4], 2) for n in notes]+[(n[1], n[2]-16, n[3], 0, 0) for n in notes]
    rows += [(0, 0xb0 | c, 112, 127, -1) for c in range(16)]+[(end, 0xb0, 1, 0, 3)]       # no chance from strike to strike
    render.count = getattr(render, 'count', 0)+1                                         # the engine remembers a file by its name
    path = Path(folder)/f'take{render.count}.txt'
    path.write_text(''.join(f'{t:.6f} {s} {a} {b}\n' for t, s, a, b, _ in sorted(rows, key=lambda r: (r[0], r[4]))))
    sound = engine.render(path)
    path.unlink()
    return sound


def presence(engine, rows, folder):
    """How much of each strike is in the sound, and how loud its first moments are against everything else at that time, in dB."""
    notes, rest = strikes(rows)
    end = max(n[1] for n in notes)+.3
    whole = render(engine, notes, rest, end, folder)
    # Strikes far enough apart share a render.
    groups = []
    for i in np.argsort([n[0] for n in notes]):
        for g in groups:
            if notes[i][0]-notes[g[-1]][0] > .3:
                g.append(i); break
        else:
            groups.append([i])
    share, level = np.zeros(len(notes)), np.zeros(len(notes))
    for g in groups:
        alone, without = render(engine, [notes[i] for i in g], rest, end, folder), render(engine, [n for i, n in enumerate(notes) if i not in g], rest, end, folder)
        for i in g:
            a = round(notes[i][0]*RATE); b = a+round(.03*RATE)
            x, y = alone[:, a:b].ravel(), (whole-without)[:, a:b].ravel()
            share[i] = x@y/max(1e-12, x@x); level[i] = 10*np.log10((x@x+1e-12)/(np.sum(whole[:, a:b]**2)+1e-12))
    return notes, share, level


def main(files):
    engine, worst = bench.Bench(), []
    with tempfile.TemporaryDirectory() as folder:
        if files:
            takes = {f: [tuple(map(float, l.split()[:1]))+tuple(map(int, l.split()[1:4])) for l in Path(f).read_text().splitlines()] for f in files}
        else:
            exe, every = ts.program(), ts.passages()
            names = [n for n in every if ('at 120' in n and 'quarters' not in n or 'two voices' in n) and ('grace' in n or 'one key' in n or 'trill' in n or 'mordent' in n or 'two keys' in n)]
            takes = {n: [e[:4] for e in ts.perform(exe, every[n], 'expressive', folder, 'x')['events']] for n in names}
        for name, rows in takes.items():
            notes, share, level = presence(engine, rows, folder)
            k = int(np.argmin(share)); worst.append(share[k])
            if share[k] < .5 or files:
                print(f'{name}: {len(notes)} strikes, least present {share[k]:.2f} at {notes[k][0]:.3f} s (key {notes[k][3]}, {1000*(notes[k][1]-notes[k][0]):.0f} ms), faintest {level.min():.0f} dB')
    engine.close()
    print(f'{len(worst)} passages, the least present strike {min(worst):.2f}')
    return min(worst) < .5


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
