"""Reflow tests using the game's standalone C++ engraver and synthetic notes."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import engrave_view


def render(split=False, marked=True):
    lines = ['page 0', 'bar 0 4 4 0 4 0 0 2 0 0 0 0 0 0 0 30 0 0']
    for i in range(12):
        rest = int(i == 0)
        beam = -1 if rest else i//3 if split else 1
        shift = int(marked and 5 <= i <= 7)
        bracket = {3: 5, 5: 2}.get(i, 0)
        lines.append(f'note {i/3:.6f} 0.333333 {72+shift*12} 0 {5+shift} 0 0 {1+rest} 0 3 0 3 2 '
                     f'{rest} 0 0 0 0 {i} 0 1 {beam} 0 0 0 0 0 0 0 0 {shift} 0 {bracket} 99')
    with TemporaryDirectory() as folder:
        score = Path(folder)/'case.sheet'
        score.write_text('\n'.join(lines)+'\n', encoding='ascii')
        return engrave_view.layout(score, 80)[0]['items']


class Reflow(unittest.TestCase):
    def test_rest_and_marked_beam(self):
        items = render()
        sixes = [v for v in items if v['code'] == 0xE886]
        shifts = [v for v in items if v['code'] == 0xE511]
        self.assertEqual(len(sixes), 1)
        self.assertEqual([v['note'] for v in shifts], [5])
        self.assertLess(shifts[0]['y'], min(v['y'] for v in sixes))

    def test_width_pulses(self):
        import numpy as np
        from clockread import pulsing_stroke
        height, space = 120, 20
        widths = 8+3*np.sin(np.arange(height)*2*np.pi/space)
        self.assertTrue(pulsing_stroke(np.arange(18)[None,:] < widths[:,None], space))
        self.assertFalse(pulsing_stroke(np.full((height, 18), 1), space))
        self.assertFalse(pulsing_stroke(np.arange(18)[None,:] < np.linspace(4,11,height)[:,None], space))

    def test_join_numbered_rolls(self):
        for number, count in ((2, 1), (3, 2)):
            lines = ['page 0', 'bar 0 4 4 0 4 0 0 2 0 0 0 0 0 0 0 30 0 0']
            for staff, group in enumerate([2, number]):
                lines.append(f'note 0 4 {72-24*staff} 0 {5-2*staff} 0 {staff} 1 0 0 0 1 1 '
                             f'0 0 0 0 0 1 0 1 -1 0 0 1024 0 0 0 0 0 0 0 0 99 {group}')
            with TemporaryDirectory() as folder:
                score = Path(folder)/'roll.sheet'
                score.write_text(chr(10).join(lines)+chr(10),encoding='ascii')
                items = engrave_view.layout(score,80)[0]['items']
                self.assertEqual(sum(i['kind']==7 for i in items),count)

    def test_keep_separate_triplets(self):
        for items in (render(split=True), render(marked=False)):
            self.assertFalse(any(v['code'] == 0xE886 for v in items))
            self.assertTrue(any(v['code'] == 0xE883 for v in items))


if __name__ == '__main__':
    unittest.main()
