"""The same playing as in a recording, as events for Felt: its own timing, loudness, length of notes and pedal, in its own seconds.

Nothing here knows how the recording sounds. The pedal is the one `pedal.py` heard, so a hall cannot turn into a foot."""
import json
import numpy as np
import listen, match, hear

CHANNEL = 1                                                # the part of the game that plays scores


def heard(path):
    """(notes, meta) of a recording that hear.py has followed."""
    with np.load(hear.OUT/f'{listen.identity(path)}.npz') as f:
        return f['notes'], json.loads(str(f['meta']))


def feet(notes, least=.35):
    """Pedal down and up as [(time, depth)]. The reading gives the share of time after each attack, so attacks closer together than a
    foot can move are taken as one. The foot lifts at the start of each and comes down for the rest of it, as pianists change pedal."""
    t, at = np.unique(notes['event_time'], return_index=True)
    f = np.nan_to_num(notes['foot'][at].astype('f8'))
    gap = np.diff(t, append=t[-1]+1.)
    out, i, down = [], 0, False
    while i < len(t):
        j, span = i, 0.
        while j < len(t) and (span < least or j == i) and gap[j] < 2.5:
            span += gap[j]; j += 1
        if j == i:                                         # a long silence or a gap between excerpts
            j, span = i+1, min(gap[i], 2.5)
        p = float(np.average(f[i:j], weights=np.maximum(gap[i:j], 1e-3)))
        if p < .12:
            if down: out.append((t[i], 0))
            down = False
        elif p > .93 and down:
            pass                                           # it simply stays down
        else:
            if down: out.append((t[i]+.005, 0))
            out.append((t[i]+max(.04, (1-p)*span), 127)); down = True
        if gap[j-1] >= 2.5 and down:
            out.append((t[j-1]+2.5, 0)); down = False
        i = j
    if down: out.append((t[-1]+1.5, 0))
    return out


def events(notes, a=-1e9, b=1e9, lead=0., foot=True):
    """Rows of (seconds, status, data, data) for the notes struck from a to b seconds of the recording, time a becoming `lead`."""
    n = notes[(notes['event_time'] >= a) & (notes['event_time'] < b)]
    n = n[np.argsort(n['time'], kind='stable')]
    shift = lead-(a if a > -1e8 else 0)
    rows, last = [], {}
    for r in n:
        t, p = float(r['time']), int(r['pitch'])
        if p in last and t-last[p][0] < .04:               # the same key twice at once is one stroke
            continue
        if p in last and last[p][1] > t-.015:
            last[p][2][0] = max(last[p][0]+.02, t-.015)
        off = [max(t+.05, float(r['event_time']+r['ring']))]
        v = int(np.clip(round(64+float(r['level'])), 10, 122))
        rows.append((t, 0x90 | CHANNEL, p, v)); rows.append((off, 0x80 | CHANNEL, p, 0)); last[p] = (t, off[0], off)
    rows = [(t[0] if isinstance(t, list) else t, *r) for t, *r in rows]
    if foot and len(n):
        pedal = feet(notes)
        before = [v for t, v in pedal if t < a]
        rows += [(a if a > -1e8 else 0, 0xb0 | CHANNEL, 64, before[-1] if before else 0)]
        rows += [(t, 0xb0 | CHANNEL, 64, v) for t, v in pedal if a <= t < b+1]
    return sorted(((max(0., t+shift), s, x, y) for t, s, x, y in rows), key=lambda r: (r[0], r[1] >> 4 != 8))


def write(rows, path):
    path.write_text(''.join(f'{t:.6f} {s} {a} {b}\n' for t, s, a, b in rows))
    return path
