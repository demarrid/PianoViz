"""Replay what the game told the instrument (-ProbeWire=<file>) by the rules of the real host, and look for faults.

  python check_wire.py WIRE [events.txt]

Checks: every key comes up again, no key is struck while it is down, nothing arrives late, and the pedal does not flicker.
The optional second file holds the resulting performance for PianoHost.exe --render."""
import bisect, re, sys
from collections import defaultdict


def replay(path):
    """The host keeps a queue. S empties it and sets the origin, K cuts its end, X stops everything."""
    queue, out, late = [], [], []
    origin = 0.
    def run(now):
        while queue and queue[0][0] <= now:
            out.append(queue.pop(0))
    for line in open(path, encoding='utf8'):
        now, kind, *rest = line.split()
        now = float(now)
        run(now)
        if kind == 'S':
            queue.clear(); origin = now+float(rest[0])
        elif kind == 'K':
            at = origin+float(rest[0])
            del queue[bisect.bisect_left(queue, at, key=lambda e: e[0]):]
        elif kind == 'X':
            queue.clear()
            out += [(now, 0xb0, 123, 0), (now, 0xb0, 121, 0)]
        elif kind == 'E':
            t = origin+float(rest[0]); e = (max(t, now), *map(int, rest[1:4]))
            if t < now-.0015 and float(rest[0]) > 0:
                late.append((now-t, e))
            bisect.insort_right(queue, e, key=lambda q: q[0])
    run(1e18)
    return out, late


def check(out, late):
    down, faults, struck = {}, [], 0
    pedal, lifts = {}, []
    short = 0
    for t, status, a, b in out:
        kind, ch = status & 0xf0, status & 15
        if kind == 0x90 and b:
            struck += 1
            if (ch, a) in down:
                faults.append(f'{t-out[0][0]:.3f} key {a} struck while down for {t-down[ch, a]:.3f} s')
            down[ch, a] = t
        elif kind == 0x80 or kind == 0x90:
            if (ch, a) in down:
                short += t-down.pop((ch, a)) < .004
        elif kind == 0xb0 and a in (120, 123):
            down.clear()
        elif kind == 0xb0 and a in (64, 121):
            v = b if a == 64 else 0
            if v != pedal.get(ch, (0, 0))[0]:
                lifts.append((t, ch, v))
                pedal[ch] = (v, t)
    for (ch, a), t in down.items():
        faults.append(f'key {a} never came up')
    flicker = sum(1 for p, q in zip(lifts, lifts[1:]) if q[0]-p[0] < .002 and p[1] == q[1])
    return dict(struck=struck, faults=faults, late=[f'{d*1000:.1f} ms {e}' for d, e in late], pedal_moves=len(lifts), flicker=flicker, too_short=short)


if __name__ == '__main__':
    out, late = replay(sys.argv[1])
    r = check(out, late)
    print({k: v if not isinstance(v, list) else (len(v), v[:6]) for k, v in r.items()}, f'{out[-1][0]-out[0][0]:.1f} s')
    if len(sys.argv) > 2:
        t0 = next(t for t, s, *_ in out if s & 0xf0 == 0x90)-.3
        with open(sys.argv[2], 'w') as f:
            for t, s, a, b in out:
                f.write(f'{max(0, t-t0):.6f} {s} {a} {b}\n')
    good = not r['faults'] and not r['late'] and not r['flicker'] and r['struck'] > 50
    print('passed' if good else 'failed')
    raise SystemExit(not good)
