"""The signs that lead elsewhere: Fine, D.C., D.S., segno, thick double bars and the numbers of endings. Run directly."""
import unittest
from types import SimpleNamespace as Of
import jumps, marks, words, clock_score


class Staff(Of):
    def y(self, x, pos):
        return self.top+(4-pos)*self.space/2


def page(bars=(100, 300, 500, 700)):
    staves = [Staff(space=20, top=t, x0=bars[0], x1=bars[-1], row=k) for k, t in enumerate((200, 400))]
    return Of(systems=[Of(bars=list(bars), staves=staves)])


OTHER = [1., 0, 0, 0, 0, 0, 0]


def sure(k, v=.99):
    q = [round(1-v, 3)]+[0.]*6
    q[k] = v
    return q


class Words(unittest.TestCase):
    def test_meaning(self):
        for text, kind in {'D.C.': 'dacapo', 'D. C': 'dacapo', '1). C.': 'dacapo', "Da ('apo": 'dacapo', 'D. C. al Finc': 'dacapo', 'C. al Fine': 'dacapo', 'Dal Segno': 'dalsegno',
                           'D.S. al Fine': 'dalsegno', 'Fine.': 'fine', 'FINE': 'fine', 'Fin.': 'fine', 'der Fin.': 'fine'}.items():
            self.assertEqual((jumps.meaning(text) or [''])[0], kind, text)
        for text in ('fine', 'Fire', 'Dans', 'Des', 'Do', 'decresc.', 'du ciel', 'cresc. al Fine', 'al Fine.', 'dim. sempre', '', 'D'):
            self.assertIsNone(jumps.meaning(text), text)

    def test_spelling(self):
        for text, again in {'D. C. al Finc': 'D.C. al Fine', 'Da capo': 'Da Capo', 'Dal Segno al Fine': 'Dal Segno al Fine', 'FINE.': 'FINE', 'Fin.': 'Fin', 'Fine': 'Fine'}.items():
            self.assertEqual(jumps.spelled(*jumps.meaning(text)), again)

    def test_numbers(self):
        self.assertEqual([jumps.number(t) for t in ('1.', 'l.', '1ma Volta.', 'II.', '2da', '3', 'ist')], [1, 1, 1, 2, 2, None, None])

    def test_agreement(self):
        box = 0, 0, 100, 25
        self.assertEqual(jumps.told(['', ''], box, sure(2))[0], ('dacapo', 'long '))
        self.assertIsNone(jumps.told(['life Through', 'life Through'], box, sure(2))[0])      # clear letters that say something else
        self.assertIsNone(jumps.told(['Fine', 'Fine'], box, OTHER)[0])                        # and a look that is something else
        self.assertIsNone(jumps.told(['', ''], box, sure(1, .7))[0])
        self.assertEqual(jumps.told(['', ''], box, sure(1, .7), stop=True)[0][0], 'fine')     # usual at a double bar

    def test_one_phrase(self):
        never = lambda i, k: False
        whole, end, al = [180, 100, 300, 125], [260, 100, 300, 125], [230, 100, 300, 125]
        rows = [(['D.C. al Fine', ''], whole, 0, 'end', sure(2)), (['Fine', ''], end, 0, 'end', sure(1))]
        self.assertEqual([(p[0][0], p[3]) for p in jumps.phrases(rows, page(), never)], [('dacapo', 1)])
        rows = [(['al Fine', ''], al, 0, 'end', sure(6)), (['Fine', ''], end, 0, 'end', sure(1))]
        self.assertEqual(jumps.phrases(rows, page(), never), [])

    def test_small_letters(self):
        p = page()
        top, low = p.systems[0].staves[0].y(250, 4), p.systems[0].staves[0].y(250, -4)
        under, over = [260, int(low)+15, 300, int(low)+35], [260, int(top)-40, 300, int(top)-20]
        read = lambda box, q, stop, said=('', ''): [f[0][0] for f in jumps.phrases([(list(said), box, 0, 'end', q)], p, lambda i, k: stop)]
        q = [.05, 0, 0, 0, 0, 0, 0, .95]
        self.assertEqual(read(under, q, True), ['fine'])
        self.assertEqual(read(under, q, False), [])                                           # the music goes on there
        self.assertEqual(read(over, q, True), [])                                             # lyrics: the last word of a verse
        self.assertEqual(read(under, q, True, ('dolce', 'dolce')), [])
        p.dets = [dict(cls='dynam_fz', conf=.89, xyxy=[262, under[1], 298, under[3]])]
        self.assertEqual(read(under, q, True), ['fine'])                                      # its look is surer
        self.assertEqual(read(under, [.3, 0, 0, 0, 0, 0, 0, .65], True), [])                  # mf

    def test_ink_is_read_once(self):
        p, box = page(), [260, 100, 300, 125]
        p.dets = [dict(cls='dynam_fz', conf=.8, xyxy=[262, 102, 298, 122]), dict(cls='dynam_p', conf=.8, xyxy=[100, 102, 120, 122])]
        bar, s = Of(directions=[]), p.systems[0].staves[0]
        P = Of(page=p, system_of=lambda x, y, far: (0, 0), moment=lambda i, x, far: (1, 0), bars={1: bar})
        bar.directions = [(0, 0, 'dynamics', k, False, (s.y(x, 4)-112)/s.space) for k, x in (('fz', 280), ('p', 110))]
        marks.unsaid(P, box)
        self.assertEqual([d[3] for d in bar.directions], ['p'])

    def test_notes_are_no_letters(self):
        p, box = page(), [260, 100, 300, 125]
        rows = [(['', ''], box, 0, 'end', sure(1))]
        self.assertEqual(len(jumps.phrases(rows, p, lambda i, k: False)), 1)
        p.dets = [dict(cls='note_eighth', conf=.9, xyxy=[270, 102, 290, 120])]
        self.assertEqual(jumps.phrases(rows, p, lambda i, k: False), [])

    def test_place(self):
        p = page()
        self.assertEqual(jumps.place(p, 0, (440, 0, 490, 20), 'end'), 2)
        self.assertEqual(jumps.place(p, 0, (720, 0, 800, 20), 'end'), 3)                      # behind the last bar line
        self.assertEqual(jumps.place(p, 0, (315, 0, 330, 20), 'begin'), 1)
        self.assertIsNone(jumps.place(p, 0, (400, 0, 415, 20), 'begin'))


class FreeTempo(unittest.TestCase):
    def test_nonliteral_tempo(self):
        self.assertEqual(words.phrases([[('ad', 0, 0, 8, 8), ('libitum', 10, 0, 40, 8)]], 10)[0][0], 'ad libitum')
        self.assertFalse(words.phrases([[('random', 0, 0, 8, 8), ('libitum', 10, 0, 40, 8)]], 10))
        direction = lambda text: (2.5, 0, 'words', (text, False, False, 3, 0), True, 1)
        marks = clock_score.free_tempo_marks(Of(directions=[direction('Cadenza'), direction('ad lib.'), direction('Andante')]))
        self.assertEqual([m['text'] for m in marks], ['Cadenza', 'ad lib.'])
        self.assertEqual(marks[0]['beat'], 2.5)
        self.assertNotIn('bpm', marks[0])


class Lines(unittest.TestCase):
    def test_styles(self):
        thin, thick = lambda x: (x, x+.12, True), lambda x: (x, x+.5, True)
        self.assertEqual(marks.drawn_style([thick(-.8), thick(0)], .12), 'heavy-heavy')
        self.assertEqual(marks.drawn_style([thin(-.6), thick(-.2)], .12), 'light-heavy')
        self.assertEqual(marks.drawn_style([thin(-.6), thin(0)], .12), 'light-light')
        self.assertEqual(marks.drawn_style([thin(0)], .12), '')
        self.assertEqual(marks.drawn_style([thick(-.6), thin(.2)], .12), '')                   # a repeat begins, its dots say so
        self.assertEqual(marks.drawn_style([(-.6, -.1, False), (.2, .7, False)], .12), '')     # figures of a time signature

    def test_arpeggio(self):
        s, wave = page().systems[0], lambda x: dict(cls='arpeg', conf=.9, xyxy=[x-5, s0.y(x, 4), x+5, s0.y(x, -4)])
        s0, sp = s.staves[0], s.staves[0].space
        seen = [(-.1, .1, 1.), (.8, .95, 1.)]
        self.assertEqual(marks.not_wavy(seen, s, 300, [wave(300+.9*sp)], .35), seen[:1])
        self.assertEqual(marks.not_wavy(seen, s, 300, [wave(300+4*sp)], .35), seen)

    def test_solid(self):
        solid = lambda x: (x, x+.5, .5)                                                       # fills each staff, not the space between
        self.assertEqual(marks.drawn_style([solid(-.8), solid(0)], .12), 'heavy-heavy')
        self.assertEqual(marks.drawn_style([solid(-.8), (0, .5, False)], .12), '')

    def endings(self, numbers, end=1, first=None):
        bars = {n: Of(ending=[], repeat_end=n == end, repeat_start=False) for n in range(4)}
        if first:
            bars[first[0]].ending.append(((1,), 'start')); bars[first[1]].ending.append(((1,), 'stop'))
        P = Of(page=Of(systems=[Of(bars=[0, 100, 200, 300, 400])]), bars=bars, number={(0, k): k for k in range(4)})
        marks.numbered_endings(P, numbers)
        return {n: b.ending for n, b in bars.items() if b.ending}

    def test_endings(self):
        one, two = [((1,), 'start'), ((1,), 'stop')], [((2,), 'start'), ((2,), 'discontinue')]
        pair = {(0, 1): [(.95, 0, 2., 1.3)], (0, 2): [(0, .3, 2.2, 1.4)]}
        self.assertEqual(self.endings(pair), {1: one, 2: two})
        self.assertEqual(self.endings(pair, end=3), {})                                       # no repeat sign between them
        self.assertEqual(self.endings({(0, 1): [(.95, 0, 2., 1.3)]}), {})                     # a fingering
        self.assertEqual(self.endings({(0, 1): [(.6, 0, 2., 1.3)], (0, 2): [(0, .6, 5., 1.4)]}), {})
        self.assertEqual(self.endings({(0, 2): [(0, .9, 2., 1.3)]}, first=(1, 1)), {1: one, 2: two})
        self.assertEqual(self.endings({(0, 2): [(0, .9, 2., 1.3)]}, first=(0, 0)), {0: one[:1], 1: one[1:], 2: two})    # lasts until the repeat


if __name__ == '__main__':
    unittest.main()
