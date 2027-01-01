"""The habit prior on hand-made bars: a variation in continuous triplets with one hallucinated head. Needs the
clock search library (build_clock.py). python test_theory_repair.py"""
from types import SimpleNamespace as NS
import unittest
import clock, clockread, theory_repair
from clock import Q, Event

FIGURE = [72, 76, 79, 76, 72, 67]


def head(x, pitch, conf=1., staff=0):
    return NS(midi=pitch, step=35, alter=0, shift=0, staff=staff, kind='eighth', grace=False, x=x, y=240., w=25., h=20., conf=conf,
              system=0, bar=0, line=None)


def ev(x, value, pitch, staff=0, group=(), conf=1., stem=1):
    return Event(x, staff, [head(x, pitch, conf, staff)], {round(value*Q): 1.}, {'none': 1.}, stem=stem, beams=frozenset(group))


def triplet_bar(extra=None, stacked=None):
    """Six beamed eighths in 2/4 with no printed 3, quarters below. extra: x of a false head with its own stem.
    stacked: a false head on the stem of the third note."""
    out = [ev(100+40*k, .5, p, group=(k//3,)) for k, p in enumerate(FIGURE)]
    out += [ev(100, 1, 48, 1, stem=-1), ev(220, 1, 55, 1, stem=-1)]
    if extra is not None:
        out.append(ev(extra, .5, 88, group=(1,), conf=.5))
    if stacked is not None:
        out[2].heads.append(head(out[2].x, 86, stacked))
    return out


def document(bars):
    n = len(bars)
    system = NS(bars=[100.*k for k in range(n+1)], marks=['start']+['barLine_single']*(n-1)+['barLine_final'],
                staves=[NS(space=20.), NS(space=20.)])
    page = NS(systems=[system], keys=[[(0, 0)]], heads=[h for b in bars for e in b for h in e.heads])
    items = [(b, 20.) for b in bars]
    L = [2.]*n
    C = dict(clock.COST, blank=.8)
    costs = [clockread.settle(e, 2*Q, 20., C) for e, _ in items]
    signs = [(2., k == 0) for k in range(n)]
    return page, items, L, costs, signs, C


def onsets(events, staff=0):
    return [round(e.on/Q, 3) for e in sorted(events, key=lambda e: e.x) if e.staff == staff and not e.skipped and e.heads]


class Habit(unittest.TestCase):
    def test_false_event_in_triplets(self):
        bars = [triplet_bar() for _ in range(8)]
        bars[4] = triplet_bar(extra=250)
        page, items, L, costs, signs, C = document(bars)
        before = costs[4]
        edits = theory_repair.revisit([page], items, L, costs, signs, C, clockread.settle)
        self.assertEqual(list(edits), [4])
        self.assertEqual(edits[4]['pitch'], 88)
        self.assertEqual(onsets(items[4][0]), [0., .333, .667, 1., 1.333, 1.667])
        self.assertLess(costs[4], before)
        self.assertNotIn(88, [h.midi for h in page.heads])

    def test_stacked_head_in_one_line(self):
        bars = [triplet_bar() for _ in range(8)]
        bars[4] = triplet_bar(stacked=.6)
        page, items, L, costs, signs, C = document(bars)
        edits = theory_repair.revisit([page], items, L, costs, signs, C, clockread.settle)
        self.assertEqual(list(edits), [4])
        self.assertEqual(edits[4]['kind'], 'drop head')
        self.assertEqual([h.midi for h in items[4][0][2].heads], [79])

    def test_two_voices_at_a_stop(self):
        bars = [triplet_bar() for _ in range(8)]
        bars[3] = [ev(100, 2, 72), ev(101, 2, 76, conf=.65, stem=-1), ev(100, 2, 48, 1)]
        page, items, L, costs, signs, C = document(bars)
        theory_repair.revisit([page], items, L, costs, signs, C, clockread.settle)
        self.assertEqual(len(items[3][0]), 3)

    def test_sure_head_stays(self):
        bars = [triplet_bar() for _ in range(8)]
        bars[4] = triplet_bar(stacked=.97)
        page, items, L, costs, signs, C = document(bars)
        self.assertEqual(theory_repair.revisit([page], items, L, costs, signs, C, clockread.settle), {})
        self.assertEqual(len(items[4][0][2].heads), 2)

    def test_clean_document_untouched(self):
        bars = [triplet_bar() for _ in range(8)]
        page, items, L, costs, signs, C = document(bars)
        before = [onsets(e) for e, _ in items]
        self.assertEqual(theory_repair.revisit([page], items, L, costs, signs, C, clockread.settle), {})
        self.assertEqual([onsets(e) for e, _ in items], before)

    def test_deliberate_change_of_rhythm_kept(self):
        # The last bar of the section is a quarter and a rest-like long note: a cadence, not an error.
        bars = [triplet_bar() for _ in range(7)] + [[ev(100, 2, 72), ev(100, 2, 48, 1, stem=-1)]]
        page, items, L, costs, signs, C = document(bars)
        self.assertEqual(theory_repair.revisit([page], items, L, costs, signs, C, clockread.settle), {})



class InkRecovery(unittest.TestCase):
    def test_separate_misgrouped_heads(self):
        notes = triplet_bar()[:6]
        notes[1].heads.extend(notes.pop(2).heads)
        old, pair = theory_repair.separate(notes, 6, 20)
        self.assertEqual([e.x for e in pair], [140,180])
        old.heads[1].x = 142
        self.assertIsNone(theory_repair.separate(notes, 6, 20))

    def test_single_stem(self):
        a, b = ev(100, .5, 53), ev(100, .5, 60, 1)
        b.heads.append(head(100, 64, staff=1))
        line = NS(beam=-1)
        for h, pos in zip(a.heads+b.heads, [-10, 6, 8]):
            h.pos, h.line = pos, line
        page = NS(systems=[NS(staves=[None, NS(pos=lambda x,y:10.1)])])
        self.assertEqual(theory_repair.same_stem([a,b],page)[2], 10)
        a.heads[0].line = NS(beam=-1)
        self.assertIsNone(theory_repair.same_stem([a,b],page))

    def test_dotted_alternative_in_other_beat(self):
        from unittest.mock import patch
        notes = [ev(x, .25, 72, group=(int(x>=200),)) for x in (20,60,100,200,240,280,320)]
        notes[0].heads = notes[3].heads = []
        for e in notes[1:3]:
            e.heads[0].line = NS(beam=0, left=2, right=2, way=1)
        candidate = head(140, 72)
        candidate.line = NS()
        page = NS(systems=[NS(staves=[NS()], bars=[0,350])])
        with patch('marks.ink_of', return_value=None), patch('theory_repair.ink_head', return_value=candidate):
            notes[4].values = {Q//4: .2, 3*Q//8: .8}
            self.assertEqual(theory_repair.paired_beams(notes, page, None).x, 140)
            notes[4].values = {3*Q//8: 1.}
            self.assertIsNone(theory_repair.paired_beams(notes, page, None))

    def test_end_of_double_beam(self):
        import numpy as np
        staff = NS(space=20, y=lambda x, pos:120-pos*10)
        a, b = head(70, 60), head(30, 60)
        a.line = NS(x=81, tip=40, way=1, beam=1)
        b.line = NS(x=41, tip=40, way=1, beam=1)
        mask = np.zeros((190,160), np.uint8)
        mask[114:127,100:121] = 1
        mask[40:120,120:123] = 1
        mask[40:49,40:123] = 1
        self.assertEqual(theory_repair.ink_head(mask, staff, a, b, True).pos, 0)

    def test_first_stem_needs_beam_extension(self):
        import numpy as np
        staff = NS(space=20, y=lambda x, pos: 120-pos*10)
        a, b = head(70, 60), head(110, 60)
        a.line = NS(x=81, tip=40, way=1, beam=1)
        b.line = NS(x=121, tip=40, way=1, beam=1)
        mask = np.zeros((190,160), np.uint8)
        mask[114:127,20:41] = 1
        mask[40:120,40:43] = 1
        self.assertIsNone(theory_repair.ink_head(mask, staff, a, b, True))
        mask[34:43,41:121] = 1
        self.assertEqual(theory_repair.ink_head(mask, staff, a, b, True).pos, 0)

    def test_head_and_stem_both_required(self):
        import numpy as np
        staff = NS(space=20, y=lambda x, pos: 120-pos*10)
        a, b = head(30, 60), head(110, 60)
        a.line = NS(x=41, tip=40, way=1, beam=1)
        b.line = NS(x=121, tip=40, way=1, beam=1)
        mask = np.zeros((190,160), np.uint8)
        mask[114:127,60:81] = 1
        self.assertIsNone(theory_repair.ink_head(mask, staff, a, b))
        mask[40:120,80:83] = 1
        self.assertEqual(theory_repair.ink_head(mask, staff, a, b).pos, 0)
        mask[114:127,60:80] = 0
        self.assertIsNone(theory_repair.ink_head(mask, staff, a, b))


class Retime(unittest.TestCase):
    def test_misread_values_take_the_habit(self):
        bars = [triplet_bar() for _ in range(8)]
        bad = triplet_bar()
        for e in bad[3:6]:
            e.values = {Q//4: .6, Q//2: .4}                 # the second group's beam taken for two
        bars[5] = bad
        page, items, L, costs, signs, C = document(bars)
        first = onsets(items[5][0])
        edits = theory_repair.revisit([page], items, L, costs, signs, C, clockread.settle)
        self.assertNotEqual(first, [0., .333, .667, 1., 1.333, 1.667])
        self.assertEqual(list(edits), [5])
        self.assertEqual(onsets(items[5][0]), [0., .333, .667, 1., 1.333, 1.667])

    def test_printed_sixteenths_mid_section_kept(self):
        # A bar that clearly prints four sixteenths and two eighths reads well and stays so.
        bars = [triplet_bar() for _ in range(8)]
        plain = [ev(100+30*k, .25, p, group=(0,)) for k, p in enumerate([72, 74, 76, 77])] + \
                [ev(230, .5, 79, group=(1,)), ev(270, .5, 76, group=(1,)), ev(100, 1, 48, 1, stem=-1), ev(220, 1, 55, 1, stem=-1)]
        bars[3] = plain
        page, items, L, costs, signs, C = document(bars)
        self.assertEqual(theory_repair.revisit([page], items, L, costs, signs, C, clockread.settle), {})
        self.assertEqual(onsets(items[3][0]), [0., .25, .5, .75, 1., 1.5])


if __name__ == '__main__':
    unittest.main()
