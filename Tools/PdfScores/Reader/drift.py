"""Where bar lines end up in time: written bar lengths and the position error that builds up between them.

  python drift.py [work ...]

Lengths come from the printed reading (bars.json), never from the last sounding note: a tie runs past its bar
line and a closing rest leaves no note. A long cadenza bar that a reference counts in full is listed, not hidden."""
import hashlib, json, sys
import bench
from clock_score import ROOT, SHEETS
from experiments import reference

WORKS = 'op25no5 op13no8 s141no6 s144no3 s541no3'.split()


def written(work):
    folder = ROOT/'Saved/PdfScores'/(hashlib.md5((SHEETS/(work+'.pdf')).read_bytes()).hexdigest()+'_clock')
    notes, _ = bench.load(sorted(folder.glob('*.musicxml')), True)
    return notes, [float(b['length']) for b in json.loads((folder/'bars.json').read_text())]


def drift(ref, reading):
    rows = bench.compare(ref, reading)[2]
    one = [(i, j) for i, a, j, b, *_ in rows if a == b == 1]
    wrong = [(i+1, float(ref[1][i]), reading[1][j]) for i, j in one if abs(ref[1][i]-reading[1][j]) > .02]
    return one, wrong


if __name__ == '__main__':
    n = bad = 0
    for w in sys.argv[1:] or WORKS:
        ref, reading = reference(w), written(w)
        assert len(reading[0]) == len(reading[1])
        one, wrong = drift(ref, reading)
        n, bad = n+len(one), bad+len(wrong)
        error = worst = 0.
        for _, a, b in wrong:
            error += b-a
            worst = max(worst, abs(error))
        print(f'{w:9}{len(one):4} bars aligned one to one, {len(wrong)} with another length, worst position error {worst:.2f} quarters')
        for x in wrong:
            print('     bar %d: reference %.3f, read %.3f' % x)
    print(n, 'bars,', bad, 'with another length')
