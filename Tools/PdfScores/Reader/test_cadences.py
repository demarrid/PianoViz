"""Where phrases close, and where they only seem to. Small passages made for this, in every key.

  python test_cadences.py            harmony_parity.py plays the same passages through the game's Harmony.cpp"""
import random, unittest
import theory as T
from test_theory import piece, block


def melody(*notes, beat=0.):
    """(length, pitch) after one another on the upper staff. None is silence."""
    out, t = [], beat
    for d, p in notes:
        if p is not None:
            out.append((t, d, p, 0))
        t += d
    return out


Q = lambda *p: melody(*((1, x) for x in p))
E = lambda *p: melody(*((.5, x) for x in p))
CHORDS = dict(I=(48, 52, 55), IV=(41, 53, 57), V=(43, 50, 55), V7=(43, 53, 59), vi=(45, 52, 57), ii6=(41, 50, 57), I64=(43, 52, 60), I6=(40, 48, 55), V42=(41, 50, 55, 59), ii=(50, 53, 57))
L = lambda *names: [n for k, name in enumerate(names) for n in block(k*4/len(names), 4/len(names), CHORDS[name], 1)]

# Four bars that go somewhere, and what the last ones do.
OPEN = [E(72, 74, 76, 77, 79, 77, 76, 74)+L('I'), E(69, 71, 72, 74, 77, 76, 74, 72)+L('IV')]
END = {
    'perfect': [E(71, 72, 74, 76, 77, 74, 71, 74)+L('V7'), melody((2, 72), (2, None))+L('I')],
    'with a six-four': [melody((1, 76), (.5, 74), (.5, 72), (1, 71), (1, 74))+L('I64', 'V7'), melody((3, 72), (1, None))+L('I')],
    'third on top': [E(71, 72, 74, 76, 77, 74, 71, 74)+L('V7'), melody((2, 76), (2, None))+L('I')],
    'half': [Q(72, 76, 74, 72)+L('I', 'ii6'), melody((2, 74), (2, None))+L('V')],
    'deceptive': [E(71, 72, 74, 76, 77, 74, 71, 74)+L('V7'), melody((2, 72), (2, None))+L('vi')],
    'plagal': [E(72, 74, 77, 76, 74, 72, 69, 72)+L('IV'), melody((3, 72), (1, None))+L('I')],
    'evaded': [E(71, 72, 74, 76, 77, 74, 71, 74)+L('V42'), melody((2, 72), (2, None))+L('I6')],
}
WANT = {'perfect': 'PAC', 'with a six-four': 'PAC', 'third on top': 'IAC', 'half': 'HC', 'deceptive': 'DC', 'plagal': 'PC', 'evaded': 'EC'}
GO_ON = [E(79, 77, 76, 74, 72, 74, 76, 77)+L('I'), E(74, 72, 71, 72, 74, 76, 77, 79)+L('V7'), E(76, 74, 72, 74, 76, 77, 79, 81)+L('I'), E(81, 79, 77, 76, 74, 76, 77, 74)+L('IV')]


def up(bars, by): return [[(b, d, p+by, s) for b, d, p, s in bar] for bar in bars]


def cases():
    out = {name: piece(OPEN+end+GO_ON) for name, end in END.items()}
    out['three bars'] = piece(OPEN[:1]+END['perfect']+GO_ON)
    out['five bars'] = piece(OPEN+GO_ON[3:]+END['perfect']+GO_ON)
    out['on the way'] = piece(OPEN+GO_ON*3)
    arpeggio = lambda name: [(k*.5, .5, CHORDS[name][(0, 2, 1, 2)[k % 4]], 1) for k in range(8)]
    out['broken chords'] = piece([[n for n in bar if n[3] == 0]+arpeggio(name) for bar, name in zip(OPEN+END['perfect'], ('I', 'IV', 'V7', 'I'))]+GO_ON)
    r = random.Random(4)
    out['no key'] = piece([[(k*.5, .5, r.randint(60, 84), 0) for k in range(8)]+[(k, 1, r.randint(36, 59), 1) for k in range(4)] for _ in range(10)])
    for by in range(1, 12):
        out[f'perfect up {by}'] = piece(up(OPEN+END['perfect']+GO_ON, by-12*(by > 6)), fifths=(7*by+5) % 12-5)
    # A suspended fourth that resolves, and notes that pass.
    out['suspension'] = piece([melody((2, 76), (2, 72))+L('I'), [(0, 1, 72, 0), (1, 3, 71, 0)]+L('V'), melody((1, 72), (1, 74), (2, 76))+L('I')])
    # After the theme of Mozart's sonata K. 331 (1784), with two plain voices under it: a half close in bar 4, a perfect one in bar 8.
    right = lambda *p: melody((.75, p[0]), (.25, p[1]), (.5, p[2]), (1, p[3]), (.5, p[4]))
    left = lambda *p: [(0, 1, p[0], 1), (1, .5, p[0], 1), (1.5, 1.5, p[1], 1)]+[(0, 1.5, 64, 1), (1.5, 1.5, 64, 1)]
    a, b = right(73, 74, 73, 76, 76)+left(57, 61), right(71, 73, 71, 74, 74)+left(56, 59)
    third = melody((1, 69), (.5, 69), (1, 71), (.5, 71))+[(0, 1.5, 54, 1), (1.5, 1.5, 56, 1), (0, 1.5, 61, 1), (1.5, 1.5, 62, 1)]
    half = melody((1, 73), (.5, 76), (.5, 74), (.5, 73), (.5, 71))+[(0, 1.5, 57, 1), (0, 1.5, 64, 1), (1.5, 1.5, 52, 1), (1.5, 1.5, 56, 1)]
    seventh = melody((1, 69), (.5, 71), (1, 73), (.5, 74))+[(0, 1.5, 54, 1), (0, 1.5, 61, 1), (1.5, 1, 57, 1), (2.5, .5, 50, 1), (2.5, .5, 66, 1)]
    full = melody((1, 73), (.5, 71), (1, 69), (.5, None))+[(0, 1, 52, 1), (0, 1, 64, 1), (0, 1, 69, 0), (1, .5, 52, 1), (1, .5, 62, 1), (1, .5, 68, 0), (1.5, 1, 45, 1), (1.5, 1, 57, 1)]
    out['theme in A'] = piece([a, b, third, half, a, b, seventh, full], (6, 8), 3, {7: 'repeat'})
    return out


CASES = cases()


def closes(name):
    an = T.analyse(*CASES[name], fine=True)
    return an, [(x.kind, an.chords[x.chord].start, x.sure) for x in an.closes]


class Cadences(unittest.TestCase):
    def test_kinds(self):
        for name, kind in WANT.items():
            _, found = closes(name)
            here = [x for x in found if x[1] == 12]
            self.assertTrue(here, f'{name}: {found}'); self.assertEqual(here[0][0], kind, name); self.assertGreater(here[0][2], .35, name)

    def test_six_four_belongs_to_the_dominant(self):
        an, _ = closes('with a six-four')
        x = next(x for x in an.closes if an.chords[x.chord].start == 12)
        self.assertEqual(an.chords[x.dominant].start, 8); self.assertLess(an.chords[x.prepare].start, 8)

    def test_phrases_of_any_length(self):
        for name, at in (('three bars', 8), ('five bars', 16), ('broken chords', 12)):
            self.assertIn(('PAC', at), [x[:2] for x in closes(name)[1]], name)

    def test_passing_through(self):
        """A dominant that goes to its tonic in the middle of a running line closes nothing."""
        for name in ['on the way', *END]:
            inner = [x for x in closes(name)[1] if x[1] > 12 and x[1] < 4*(len(CASES[name][1])-1)]
            self.assertFalse([x for x in inner if x[2] > .35], f'{name}: {inner}')

    def test_theme(self):
        found = closes('theme in A')[1]
        self.assertIn(('HC', 10.5), [x[:2] for x in found]); self.assertIn(('PAC', 22.5), [x[:2] for x in found])

    def test_every_key(self):
        want = [(k, t) for k, t, _ in closes('perfect')[1]]
        for by in range(1, 12):
            self.assertEqual([(k, t) for k, t, _ in closes(f'perfect up {by}')[1]], want, by)

    def test_no_key_no_claims(self):
        an, found = closes('no key')
        self.assertLess(sum(an.key_sure)/len(an.key_sure), .35); self.assertFalse([x for x in found if x[2] > .35])
        trust = lambda an: sum(c.sure*an.key_sure[c.bar] for c in an.chords)/len(an.chords)
        self.assertLess(trust(an), .4*trust(closes('perfect')[0]))

    def test_tension(self):
        an, _ = closes('with a six-four')
        t = {c.numeral: c.tension for c in an.chords}
        self.assertLess(t['I'], .1); self.assertGreater(t['V7'], t['I64']); self.assertGreater(t['I64'], t['IV'])

    def test_roles(self):
        tones, measures = CASES['suspension']
        an = T.analyse(tones, measures)
        at = {(t.on, t.pitch): an.nonchord[id(t)] for t in tones}
        self.assertEqual(at[4, 72], 'suspension'); self.assertEqual(at[5, 71], 'chord'); self.assertEqual(at[9, 74], 'passing')


if __name__ == '__main__':
    unittest.main()
