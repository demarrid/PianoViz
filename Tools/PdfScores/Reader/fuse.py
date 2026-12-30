"""Join the detections of several passes over one page, each at its own scale.

The detector drops a plainly printed symbol now and then, at full confidence one scale and nothing at the
next, depending on where it falls on the network's grid. Passes at different scales drop different ones."""
import numpy as np

SCALES = (.94, 1., 1.05, 1.12)

def family(c):
    f = c.split('_')[0]; return f if f in ('note', 'rest', 'accid', 'clef', 'keySig', 'meterSig', 'barLine', 'octave') else c

def fuse(passes, iou=.45, floor=.1):
    """passes: a list of detection lists. The confidence of a joined symbol is its mean over all passes, absent counting as 0."""
    n = len(passes); D = [(d, k) for k, p in enumerate(passes) for d in p]
    if not D: return []
    D.sort(key=lambda q: -q[0]['conf']); B = np.array([d['xyxy'] for d, _ in D], float); A = (B[:, 2] - B[:, 0]) * (B[:, 3] - B[:, 1]); fam = [family(d['cls']) for d, _ in D]
    F = {f: np.array([i for i in range(len(D)) if fam[i] == f]) for f in set(fam)}; used = np.zeros(len(D), bool); out = []
    for i, (d, k) in enumerate(D):
        if used[i]: continue
        c = F[fam[i]]; c = c[~used[c]]; w = np.minimum(B[c, 2], B[i, 2]) - np.maximum(B[c, 0], B[i, 0]); h = np.minimum(B[c, 3], B[i, 3]) - np.maximum(B[c, 1], B[i, 1])
        o = np.where((w > 0) & (h > 0), w * h, 0); o = o / (A[c] + A[i] - o); take = {}
        for j in c[np.argsort(-o)]:
            v = o[np.flatnonzero(c == j)[0]]
            if v < iou: break
            if D[j][1] not in take: take[D[j][1]] = j
        if k not in take: take[k] = i
        m = list(take.values()); used[m] = True; W = np.array([D[j][0]['conf'] for j in m]); votes = {}
        for j in m: votes[D[j][0]['cls']] = votes.get(D[j][0]['cls'], 0) + D[j][0]['conf'] / n
        conf = float(W.sum() / n)
        if conf < floor: continue
        best = max(votes, key=votes.get); lead = max((D[j][0] for j in m if D[j][0]['cls'] == best), key=lambda q: q['conf']); r = dict(lead)
        r['cls'], r['conf'], r['xyxy'], r['votes'] = best, round(conf, 4), [round(float(v), 2) for v in (B[m] * W[:, None]).sum(0) / W.sum()], {a: round(b, 4) for a, b in votes.items()}
        if lead.get('attr_dist'):
            q = {}
            for j in m:
                for a, dist in (D[j][0].get('attr_dist') or {}).items():
                    for v, x in dist.items(): q.setdefault(a, {}); q[a][v] = q[a].get(v, 0) + x * D[j][0]['conf'] / W.sum()
            r['attr_dist'] = {a: {v: round(x, 4) for v, x in dist.items() if x > .002} for a, dist in q.items()}; r['attrs'] = {a: max(v, key=v.get) for a, v in q.items() if v}
        out.append(r)
    return out
