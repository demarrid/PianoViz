"""Compare the geometric tie decision with fitted trees on songs neither has seen. Nothing is exported."""
import sys
from collections import defaultdict
import numpy as np
from sklearn.ensemble import ExtraTreesClassifier
import clockread as R
import curves


def pick(rows, p, belief):
    """The matching used at import: one pair per curve, one curve per head."""
    used, ends, hit = set(), set(), 0
    n = 0
    for k in np.argsort(-p):
        if p[k] < belief:
            break
        _, _, c, z, y, _ = rows[k]
        if c in used or z in ends:
            continue
        used.add(c); ends.add(z)
        n += 1
        hit += y
    return n, hit


def main():
    data = R.evidence.load(R.ROOT/'Saved/Omr/clock/tuning/ties.pkl')
    rows = [r for r in data if r[2] >= 0]
    X = np.array([r[5] for r in rows], np.float32)
    y = np.array([r[4] for r in rows], int)
    song = np.array([r[0] for r in rows])
    fold = song % 5
    p = np.zeros(len(y))
    make = lambda: ExtraTreesClassifier(160, min_samples_leaf=4, max_features=.5, n_jobs=4, random_state=3)
    for k in range(5):
        p[fold == k] = make().fit(X[fold != k], y[fold != k]).predict_proba(X[fold == k])[:, 1]
    printed = sum(r[4] for r in data if r[2] < 0)
    lines = defaultdict(list)
    for i, r in enumerate(rows):
        lines[r[0], r[1]].append(i)
    base = 1/(1+np.exp(2.*(X[:, 19]+X[:, 20]-1.3*(X[:, 8]-.5)-1.6)))
    for name, q in (('geometry only', base), ('learned, unseen songs', p)):
        for b in (.3, .4, .5, .6, .7):
            n = hit = 0
            for ids in lines.values():
                a, h = pick([rows[i] for i in ids], q[ids], b)
                n += a; hit += h
            print(f'{name:24} belief {b}  precision {hit/max(1,n):.3f}  recall of printed {hit/printed:.3f}  F1 {2*hit/(n+printed):.3f}')
    model = make().fit(X, y)
    for f, v in sorted(zip(curves.FEATURES, model.feature_importances_), key=lambda t: -t[1])[:8]:
        print(f'   {f:16}{v:.3f}')


if __name__ == '__main__':
    main()
