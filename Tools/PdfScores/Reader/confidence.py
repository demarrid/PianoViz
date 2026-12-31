"""Does the price of a bar's explanation tell whether it was read correctly? Rule set on dev songs, checked on blind ones."""
import sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import bench, clock, clockread as R


def features(e, cost, L, neighbours):
    heads = [h for x in e for h in x.heads]
    odd = sum(x.ratio != 'none' for x in e)
    faint = min([h.conf for h in heads], default=1.)
    return [cost, cost/max(1, len(e)), len(heads), odd, faint, float(np.mean([h.conf for h in heads])) if heads else 1., abs(L-neighbours),
            sum(h.ledger > 2 for h in heads), sum(len([v for v in x.values.values() if v > .1]) > 1 for x in e), len({(x.staff, x.voice) for x in e})]


def rows(song):
    out = []
    bars, L, info = R.read(R.sources('ol:'+song))
    n, common = 0, float(np.median(L)) if len(L) else 4.
    for p, (r, rl) in zip(info['pages'], R.song_truth(song)):
        m = sum(len(sy.bars)-1 for sy in p.systems)
        good = {j for i, a, j, b, x, y, _, hits in bench.compare((R.clean(r), rl), (bars[n:n+m], L[n:n+m]))[2] if a == b == 1 and x == y == hits}
        for j in range(m):
            out.append((features(info['events'][n+j], info['cost'][n+j], L[n+j], common), j in good))
        n += m
    return out


if __name__ == '__main__':
    with ProcessPoolExecutor(5) as pool:
        D = {s: [x for o in pool.map(rows, list(R.olimpic_songs(s))) for x in o] for s in ('dev', 'test')}
    from sklearn.ensemble import GradientBoostingClassifier
    from sklearn.metrics import roc_auc_score
    X, y = (np.array(v) for v in zip(*D['dev']))
    U, v = (np.array(w) for w in zip(*D['test']))
    print('bars', len(y), len(v), 'blind exact', round(v.mean(), 3), 'price alone AUC', round(roc_auc_score(v, -U[:, 0]), 3))
    model = GradientBoostingClassifier(n_estimators=120, max_depth=3, subsample=.7, random_state=5).fit(X, y)
    a, b = model.predict_proba(X)[:, 1], model.predict_proba(U)[:, 1]
    print('fitted AUC', round(roc_auc_score(v, b), 3))
    for name, tr, te in (('price', -X[:, 0], -U[:, 0]), ('fitted', a, b)):
        for share in (.9, .75, .5, .25):
            cut = np.quantile(tr, 1-share)
            k = te >= cut
            print(f'{name}: surest {share:.0%} of dev bars -> {k.mean():.0%} of blind bars, {v[k].mean():.1%} exact; the rest {v[~k].mean():.1%} exact')
    for lo in np.arange(0, 1, .2):
        k = (b >= lo) & (b < lo+.2)
        print(f'stated {lo:.1f}-{lo+.2:.1f}: {k.sum()} bars, stated {b[k].mean():.2f}, true {v[k].mean():.2f}')
