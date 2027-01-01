"""Reflow and print tests using the game's standalone C++ engraver and synthetic notes."""
from pathlib import Path
import subprocess
import sys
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


NUMBER, OCTAVE = 0xE883, 0xE511                      # the 3 of a triplet, and 8va
THEORY = 3                                           # styles from here on belong to the analysis


def triplets(bars=3, shifted=(), signs=(), mixed=(), page=0):
    """Bars of 4/4 in triplet eighths over quarters, with an octave line over the second half of some."""
    lines, k = [f'page {page}'], 0
    lines += [f'bar {4*b} 4 4 0 4 0 0 2 0 0 0 0 0 {2*(b == bars-1)} 0 30 0 0' for b in range(bars)]
    for b in range(bars):
        for q in range(4):
            up = int(b in shifted and q > 1)
            parts = [(0, 2/3, 2), (2, 1/3, 3)] if (b, q) in mixed else [(t, 1/3, 3) for t in range(3)]
            for t, length, kind in parts:
                lines.append(f'note {4*b+q+t/3:.5f} {length:.5f} {72+12*up} 0 {5+up} 0 0 1 0 {kind} 0 3 2 0 0 0 0 0 {k} {b} 0 -1 0 0 0 0 0 0 0 0 {up} 0 0 99 0')
                k += 1
            lines.append(f'note {4*b+q} 1 {48+(q % 2)*7} {(q % 2)*4} 3 0 1 2 1 2 0 1 1 0 0 0 0 0 {k} {b} 0 -1 0 0 0 0 0 0 0 0 0 0 0 99 0')
            k += 1
    return '\n'.join([*lines, *signs])+'\n'


def words(beat, bar, text, above=1, size=0):
    """A direction. The sheet text carries no printed size, as in a score without a page."""
    return f'sign 5 {beat} {beat} {bar} 0 {above} {size} {text}'


def laid_out(text, width=120):
    with TemporaryDirectory() as folder:
        sheet = Path(folder)/'case.sheet'
        sheet.write_text(text, encoding='ascii')
        return engrave_view.layout(sheet, width)


def analysed(text, folder, width=120):
    """The items the game writes with the music theory on."""
    import harmony_parity
    harmony_parity.build()
    sheet, out = Path(folder)/'case.sheet', Path(folder)/'case'
    sheet.write_text(text, encoding='ascii')
    subprocess.run([str(harmony_parity.EXE), str(sheet), str(out), 'items', str(width)], check=True)
    return Path(f'{out}.items')


class Directions(unittest.TestCase):
    def test_even_triplets_are_numbered_once_a_line(self):
        for line in laid_out(triplets(5), 60):
            self.assertEqual(sum(i['code'] == NUMBER for i in line['items']), 1)

    def test_number_returns_after_a_mixed_group(self):
        line, = laid_out(triplets(2, mixed=[(0, 2)]), 120)
        beats = sorted(round(i['x']) for i in line['items'] if i['code'] == NUMBER)
        self.assertEqual(len(beats), 3)              # the first, the long and short one, and the next even one

    def test_words_stand_clear_of_an_octave_line(self):
        line, = laid_out(triplets(3, shifted=[1], signs=[words(6, 1, 'il canto marcato e')], page=1), 120)
        octave = next(i for i in line['items'] if i['code'] == OCTAVE)
        text = next(i for i in line['items'] if i['text'] == 'il canto marcato e')
        self.assertLess(text['y']+.3*text['size'], octave['y']-1.5)

    def test_long_directions_are_smaller(self):
        line, = laid_out(triplets(3, signs=[words(0, 0, 'Allegro'), words(4, 1, 'il canto marcato e')]), 120)
        size = {i['text']: i['size'] for i in line['items'] if i['kind'] == 8}
        self.assertLess(size['il canto marcato e'], size['Allegro'])
        self.assertLess(size['Allegro'], 2)


class Print(unittest.TestCase):
    def export(self, folder, sheet, *flags):
        out = Path(folder)/'out.pdf'
        tool = Path(engrave_view.__file__).with_name('score_pdf.py')
        r = subprocess.run([sys.executable, str(tool), str(sheet), str(out), *flags], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        import pymupdf
        with pymupdf.open(out) as doc:
            pages = [(p.rect, p.get_text('words'), {f[4] for f in p.get_fonts()}) for p in doc]
        for area, found, _ in pages:
            for w in found:
                if not w[4].isascii():               # the music font claims far more height than its signs have
                    continue
                self.assertTrue(-1 < w[0] and w[2] < area.width+1 and -1 < w[1] and w[3] < area.height+1, w[4])
        return pages

    def test_with_and_without_the_analysis(self):
        with TemporaryDirectory() as folder:
            items = analysed(triplets(24), folder)
            lines = engrave_view.parse(items.read_text(encoding='utf-8'))
            self.assertTrue(any(i['style'] >= THEORY for l in lines for i in l['items']))
            pages = self.export(folder, items)
            self.assertGreater(len(pages), 1)
            self.assertIn('C:', [w[4] for w in pages[0][1]])
            self.assertTrue({'SourceSerif', 'SourceSemi'} <= pages[0][2])
            plain = Path(folder)/'plain.items'
            exe = engrave_view.EXE
            engrave_view.build()
            subprocess.run([str(exe), str(Path(folder)/'case.sheet'), str(plain), '120'], check=True)
            self.assertNotIn('C:', [w[4] for _, found, _ in self.export(folder, plain) for w in found])

    def test_paper_and_measure_numbers(self):
        with TemporaryDirectory() as folder:
            sheet = Path(folder)/'case.sheet'
            sheet.write_text(triplets(6), encoding='ascii')
            items = Path(folder)/'case.items'
            engrave_view.build()
            subprocess.run([str(engrave_view.EXE), str(sheet), str(items), '120'], check=True)
            (area, found, _), = self.export(folder, items)
            self.assertEqual((round(area.width), round(area.height)), (595, 842))
            self.assertIn('2', [w[4] for w in found if w[1] < area.height-40])
            (area, found, _), = self.export(folder, items, '--paper', 'letter', '--no-numbers', '--consume')
            self.assertEqual((round(area.width), round(area.height)), (612, 792))
            self.assertNotIn('2', [w[4] for w in found if w[1] < area.height-40])
            self.assertFalse(items.exists())


if __name__ == '__main__':
    unittest.main()
