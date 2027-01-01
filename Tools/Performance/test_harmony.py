"""What the performer does with harmony: it leans into cadences that are real, lets go after them, and leaves everything else alone.

  python test_harmony.py

Plays the passages of test_cadences.py with and without it. Needs a C++ compiler and nothing else."""
import csv, io, subprocess, sys, tempfile, unittest
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'PdfScores/Reader'))
import test_cadences, test_strokes as ts

OFF, ON = (), ('-set=harmonic:100',)


def score(name, more=()):
    tones, measures = test_cadences.CASES[name]
    m = measures[0]
    s = ts.Score(100, len(measures), m.length, m.fifths)
    s.rows = [r.replace(f' {m.length} 4 ', f' {m.length} {m.meter[1]} ') if r[0] == 'b' else r for r in s.rows]
    for t in tones:
        s.note(t.on, t.dur, t.pitch, t.staff, 1+4*t.staff)
    s.rows += more
    return s


class Harmony(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp, cls.exe = tempfile.TemporaryDirectory(), ts.program()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def play(self, s, *options):
        base = Path(self.tmp.name)/'x'
        base.with_suffix('.score').write_text(s.text())
        subprocess.run([str(self.exe), 'play', str(base.with_suffix('.score')), '-', str(base.with_suffix('.ev')), f'-why={base}.csv', f'-clock={base}.ck', *options], check=True, capture_output=True)
        rows = [{k: (v if k in ('key', 'chord', 'cadence', 'role') else float(v)) for k, v in r.items()} for r in csv.DictReader(io.StringIO(base.with_suffix('.csv').read_text()))]
        return rows, [l.split() for l in base.with_suffix('.ev').read_text().splitlines()], np.loadtxt(base.with_suffix('.ck'))

    def change(self, name, *options, more=()):
        """Mean change of velocity in every bar, and the two takes."""
        s = score(name, more)
        a, b = self.play(s)[0], self.play(s, *ON, *options)[0]
        by = {}
        for x, y in zip(a, b):
            by.setdefault(int(y['bar']), []).append(y['velocity']-x['velocity'])
        return {k: np.mean(v) for k, v in by.items()}, a, b

    def test_perfect_cadence(self):
        """The dominant gains a little weight and the tonic gives it back."""
        for name in ('perfect', 'with a six-four', 'broken chords'):
            d, _, b = self.change(name)
            self.assertGreater(d[3], 1.5, name); self.assertLess(d[4], -1, name); self.assertGreater(d[3]-d[4], 3, name)
            self.assertLess(max(abs(r['by_tension']+r['by_cadence']+r['by_voicing']) for r in b), 8.1, name)

    def test_kinds_differ(self):
        """A half close stays open, a deceptive one is a surprise, and only a perfect one lets go."""
        at = {k: self.change(k)[0][4] for k in ('perfect', 'half', 'deceptive', 'evaded')}
        self.assertLess(at['perfect'], min(at['half'], at['deceptive'], at['evaded'])-1.5, at); self.assertGreater(at['deceptive'], 0, at)

    def test_passing_dominant(self):
        """V to I inside a running line gets no gesture, and far less weight than at a close."""
        d, _, b = self.change('on the way')
        self.assertFalse([r for r in b if r['cadence']]); self.assertEqual(max(abs(r['by_cadence']) for r in b), 0)
        self.assertLess(max(abs(v) for v in d.values()), 3)

    def test_unclear_music(self):
        """Without a key there is next to nothing to say."""
        _, a, b = self.change('no key')
        self.assertLess(np.mean([abs(x['velocity']-y['velocity']) for x, y in zip(a, b)]), .6)

    def test_page_comes_first(self):
        """A tonic that is grown into or written loud is not softened, and a diminuendo is not worked against."""
        soft = self.change('perfect')[0]
        for more in (['d 0 0 3', 'h 8 12 1', 'd 12 0 6'], ['d 0 0 3', 'd 12 0 6']):
            self.assertGreater(self.change('perfect', more=more)[0][4], soft[4]+1.5, more)
        self.assertLess(self.change('perfect', more=['d 0 0 5', 'h 8 12 0', 'd 12 0 3'])[0][3], soft[3]-.5)

    def test_time_is_borrowed(self):
        for name in ('perfect', 'deceptive', 'theme in A'):
            s = score(name); a, b = self.play(s)[2], self.play(s, *ON)[2]
            self.assertLess(abs(a[-1, 1]-b[-1, 1]), .01*a[-1, 1], name)
            self.assertTrue((np.diff(b[:, 1]) > 0).all())
        a, b = self.play(score('perfect'))[0], self.play(score('perfect'), *ON)[0]
        wait = lambda rows: next(r['time'] for r in rows if r['bar'] == 4)-next(r['time'] for r in rows if r['bar'] == 3 and r['beat'] == 2)
        self.assertGreater(wait(b), wait(a)+.01); self.assertLess(wait(b), wait(a)*1.08)

    def test_suspension(self):
        _, a, b = self.change('suspension')
        by = {(r['bar'], r['beat'], r['pitch']): y['by_voicing'] for r, y in zip(a, b)}
        self.assertGreater(by[2, 0, 72], 1); self.assertLess(by[2, 1, 71], -.5)

    def test_pedal_follows_chords(self):
        """One pedal for a broken chord, a new one for the next."""
        s = score('broken chords')
        downs = lambda events: [float(e[0]) for e in events if e[1] == '177' and e[2] == '64' and int(e[3]) > 40]
        def per_chord(rows, events):
            d, n = downs(events), []
            for bar in range(1, 8):
                on, end = (next(r['time'] for r in rows if r['bar'] == k) for k in (bar, bar+1))
                n.append(sum(on-.02 <= t < end-.02 for t in d))
            return n
        a, b = per_chord(*self.play(s)[:2]), per_chord(*self.play(s, *ON)[:2])
        self.assertLess(sum(b), .6*sum(a), (a, b)); self.assertEqual(max(b[2:]), 1, (a, b))

    def test_every_key_alike(self):
        want = self.change('perfect')[0]
        for by in (1, 5, 8):
            got = self.change(f'perfect up {by}')[0]
            self.assertLess(max(abs(got[k]-want[k]) for k in want), 1, by)

    def test_repeats_are_their_own(self):
        """The bar before a repeat sign closes into the beginning once and into what follows the other time. Both are analysed."""
        s = score('theme in A'); s.rows[7] += ' end'
        rows = self.play(s, *ON)[0]
        self.assertEqual({r['visit'] for r in rows if r['bar'] == 8}, {1, 2})
        self.assertEqual([r['cadence'] for r in rows if r['cadence'] and r['bar'] == 8 and r['hand'] == 0], ['PAC', 'PAC'])

    def test_off_is_as_before(self):
        """At 0 the other controls change nothing, and neither does any preset that does not ask for harmony."""
        s = score('perfect'); plain = self.play(s)[1]
        for o in ('cadence_emphasis:200', 'tension:0', 'harmonic_voicing:200', 'harmonic_pedal:200'):
            self.assertEqual(self.play(s, f'-set={o}')[1], plain, o)
        self.assertNotEqual(self.play(s, *ON)[1], plain); self.assertEqual(self.play(s, *ON)[1], self.play(s, '-preset=harmonic')[1])

    def test_each_control(self):
        """Every part can be turned off by itself."""
        s = score('with a six-four')
        for knob, column in (('cadence_emphasis', 'by_cadence'), ('tension', 'by_tension'), ('harmonic_voicing', 'by_voicing')):
            self.assertGreater(max(abs(r[column]) for r in self.play(s, *ON)[0]), .5); self.assertEqual(max(abs(r[column]) for r in self.play(s, *ON, f'-set={knob}:0')[0]), 0)

    def test_notes_are_kept(self):
        for name in test_cadences.CASES:
            if ' up ' in name:
                continue
            s = score(name); strikes = lambda ev: sorted((int(e[4]), int(e[2])) for e in ev if int(e[1]) & 0xf0 == 0x90 and int(e[3]))
            self.assertEqual(strikes(self.play(s)[1]), strikes(self.play(s, '-set=harmonic:200')[1]), name)


if __name__ == '__main__':
    unittest.main()
