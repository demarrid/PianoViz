"""The sheet draws nothing twice and nothing over its tuplet numbers, and writes the same rhythm the same way.
python test_clutter.py"""
from pathlib import Path
import random
import subprocess
from tempfile import TemporaryDirectory
import unittest

import clutter
import engrave_view
import notation_cases as cases

NUMBERS = range(0xE880, 0xE88A)


def written(text, folder):
    path = Path(folder)/'case.sheet'
    path.write_text(text, encoding='ascii')
    return path


def drawn(text, width=100):
    with TemporaryDirectory() as folder:
        return engrave_view.layout(written(text, folder), width)


def numbers(systems):
    """The tuplet numbers on each line of music."""
    return [[i['code']-0xE880 for i in s['items'] if i['kind'] == 0 and i['code'] in NUMBERS] for s in systems]


def groups(text, played=False, staff=0):
    """How the short notes of every bar are beamed on one staff: [[4, 4], ...]. A note with a flag counts as 1."""
    with TemporaryDirectory() as folder:
        path = written(text, folder)
        if played:
            engrave_view.build()
            subprocess.run([str(engrave_view.EXE), str(path), str(path.with_suffix('.played')), '0', 'played'], check=True)
            path = path.with_suffix('.played')
        systems, (bars, notes) = engrave_view.layout(path, 100), clutter.read(path)
    joined = {}
    for s in systems:
        joined.update({n: (s['first'], g) for n, g in clutter.beams(s).items()})
    out = [[] for _ in bars]
    last = None
    rows = sorted({(n['beat'], n['voice'], n['type']): (k, n) for k, n in reversed(list(enumerate(notes))) if n['staff'] == staff and not n['rest'] and not n['grace'] and n['type'] >= 3}.items())
    for _, (k, n) in rows:
        g = joined.get(k, k)
        if g == last:
            out[int(n['bar'])][-1] += 1
        else:
            out[int(n['bar'])].append(1)
        last = g
    return out


class Clutter(unittest.TestCase):
    def test_every_case(self):
        with TemporaryDirectory() as folder:
            for name, make in cases.CASES.items():
                for width in (70, 100, 150):
                    counts, hits = clutter.measure(written(make(), folder), width)
                    with self.subTest(case=name, width=width):
                        self.assertEqual([h[:2] for h in hits], [])
                        self.assertEqual((counts['doubled'], counts['beams_differ'], counts['numbers_differ']), (0, 0, 0))

    def test_the_check_sees_a_clash(self):
        system, = drawn(cases.eighth_triplets(), 400)
        three = next(i for i in system['items'] if i['code'] == 0xE883)
        self.assertFalse(clutter.collisions(system) or clutter.twice(system))
        system['items'].append({**three, 'x': three['x']+.1})
        self.assertTrue(clutter.collisions(system) and clutter.twice(system))


class Beams(unittest.TestCase):
    def test_torn_sixteenths(self):
        for hand in (0, 1):
            self.assertEqual(groups(cases.sixteenths(torn=True, hand=hand), staff=hand)[:7], [[4, 4]]*7)

    def test_sixteenths_that_change_voices(self):
        for page in (0, 1):
            self.assertEqual(groups(cases.held(page)), [[4, 4]]*7)

    def test_a_held_note_leaves_the_run_whole(self):
        self.assertEqual(groups(cases.held(), played=True), [[4, 4]]*7)

    def test_an_uneven_hand(self):
        """A performance holds its keys a little too long or too short."""
        chance = random.Random(4)
        lines = cases.held().splitlines()
        for k, line in enumerate(lines):
            w = line.split(' ')
            if w[0] == 'note':
                w[1], w[2] = f'{max(0, float(w[1])+chance.uniform(-.02, .02)):.5f}', f'{float(w[2])*chance.uniform(.8, 1.15):.5f}'
                lines[k] = ' '.join(w)
        self.assertEqual(groups('\n'.join(lines)+'\n', played=True), [[4, 4]]*7)

    def test_the_habit_of_the_page_stays(self):
        """Eighths in fours, and twos in sixteenths, are no slip when the page does it throughout."""
        s = cases.Sheet(1, (4, 4))
        for _ in range(4):
            b = s.bar()
            s.line(b, ' '.join(['C5/.5']*8), 0, beams='aaaabbbb')
            s.line(b, ' '.join(['C3/.25']*16), 1, beams='aabbccddeeffgghh')
        self.assertEqual(groups(s.text()), [[4, 4]]*4)
        self.assertEqual(groups(s.text(), staff=1), [[2]*8]*4)

    def test_a_break_with_a_reason_stays(self):
        def run(slur):
            s = cases.Sheet(1, (2, 4))
            for k in range(4):
                b = s.bar()
                s.line(b, ' '.join(['C5/.25']*8), 0, beams='aaaabbbb' if k != 2 else 'abbbcccc')
                s.line(b, 'C3/2', 1)
            return s.text()+('slur 19 21 1\n' if slur else '')
        self.assertEqual(groups(run(False))[2], [4, 4])
        self.assertEqual(groups(run(True))[2], [1, 3, 4])


class Tuplets(unittest.TestCase):
    def test_no_nine_for_triplets_in_a_triplet(self):
        for page in (0, 1):
            for line in numbers(drawn(cases.waves(page))):
                self.assertEqual(set(line), {3})
            system = drawn(cases.waves(page), 400)[0]
            self.assertEqual(numbers([system]), [[3]*9])          # eight outer ones and the first inner one

    def test_a_count_is_given_once_a_line(self):
        self.assertEqual(numbers(drawn(cases.eighth_triplets(), 400)), [[3, 3]])           # one for each hand
        self.assertEqual(numbers(drawn(cases.sixes(), 400)), [[6]])
        self.assertEqual(numbers(drawn(cases.handed(), 400)), [[6]])

    def test_a_printed_slip_changes_nothing(self):
        """Numbers and brackets in the source do not change what is drawn."""
        text = cases.eighth_triplets()
        bare = '\n'.join(' '.join([*line.split(' ')[:33], '0', *line.split(' ')[34:]]) if line.startswith('note') else line for line in text.splitlines())+'\n'
        self.assertNotEqual(text, bare)
        self.assertEqual(drawn(text), drawn(bare))

    def test_slurs_and_numbers_keep_apart(self):
        for s in drawn(cases.waves(0)):
            self.assertFalse([h for h in clutter.collisions(s) if 'slur' in h[:2] or 'bracket' in h[:2]])


if __name__ == '__main__':
    unittest.main()
