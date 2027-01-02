"""The count of mistakes, on made-up bars. python test_census.py"""
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import census, clockread, evidence
from test_exact_bars import Song
from test_yardstick import Yardstick

SCALE = [0, 2, 4, 5, 7, 9, 11]


def ref(on, step, alter=0, value=1., staff=0, **more):
    r = dict(on=on, dur=value, staff=staff, voice='1', value=value, dots=0, ratio=1., small=False, stop=False, start=False, rest=False, sign=None,
             step=step, alter=alter, midi=12*(step//7+1)+SCALE[step % 7]+alter)
    return {**r, **more}


def head(on, step, alter=0, value=1., staff=0, **more):
    h = dict(on=on, dur=value, staff=staff, value=value, seen=value, ratio=1., stop=False, step=step, alter=alter, conf=.9, x=100*on, y=0., pos=step-34, clef='G2',
             shift=0, stem=1, group=-1, voice=0, midi=12*(step//7+1)+SCALE[step % 7]+alter)
    return {**h, **more}


LINE = [30, 31, 32, 33]                                         # E4 to A4


def kinds(R, H, small=(), opt=(), L=4., RL=4., seen=None):
    return sorted(k for k, *_ in census.judge(R, H, list(small), list(opt), L, RL, lambda r: seen))


class Judge(unittest.TestCase):
    def setUp(self):
        self.R = [ref(k, s) for k, s in enumerate(LINE)]
        self.H = [head(k, s) for k, s in enumerate(LINE)]

    def test_nothing_wrong(self):
        self.assertEqual(kinds(self.R, self.H), [])

    def test_missing_heads_by_what_the_detector_has(self):
        for seen, kind in ((None, 'not a head'), (.1, 'faint head'), (.8, 'lost head')):
            self.assertEqual(kinds(self.R, self.H[:-1], seen=seen), [kind])

    def test_extra_heads(self):
        self.assertEqual(kinds(self.R, self.H+[head(2, 36)]), ['false chord'])
        self.assertEqual(kinds(self.R, self.H+[head(2.5, 36)]), ['false head'])

    def test_ties_both_ways(self):
        self.H[1] = head(1, LINE[1], stop=True)
        self.assertEqual(kinds(self.R, self.H), ['tie invented'])
        R = self.R[:1]+[ref(1, LINE[1], stop=True)]+self.R[2:]
        H = [head(k, s) for k, s in enumerate(LINE)]
        self.assertEqual(kinds(R, H), ['tie missed'])

    def test_names(self):
        for change, kind in ((dict(alter=1), 'accidental'), (dict(step=LINE[1]+7), 'octave'), (dict(step=LINE[1]-1), 'height'), (dict(step=LINE[1]-1, pos=-8), 'ledger')):
            self.assertEqual(kinds(self.R, [self.H[0], head(1, **{'step': LINE[1], **change}), *self.H[2:]]), [kind])

    def test_a_clef_moves_the_whole_staff(self):
        self.assertEqual(kinds(self.R, [head(k, s+5) for k, s in enumerate(LINE)]), ['clef or staff']*4)

    def test_octave_line_is_not_a_clef(self):
        self.assertEqual(kinds(self.R, [head(k, s-7) for k, s in enumerate(LINE)]), ['octave']*4)

    def test_grace_note_read_full_size_costs_nothing(self):
        self.assertEqual(kinds(self.R, self.H+[head(1.5, 36)], opt=[self.H[0]['midi'], head(0, 36)['midi']]), [])

    def test_note_read_as_grace(self):
        self.assertEqual(kinds(self.R, self.H[1:], small=[self.H[0]['midi']]), ['grace'])

    def times(self, values, read, ratio=(1., 1.)):
        R, H, t, u = [], [], 0., 0.
        for s, a, b in zip(LINE, values, read):
            R.append(ref(t, s, value=a, ratio=ratio[0]))
            H.append(head(u, s, value=b, ratio=ratio[1]))
            t, u = t+a*ratio[0], u+b*ratio[1]
        return R, H

    def test_times(self):
        R, H = self.times([.5, .5, 1, 2], [.25, .5, 1, 2])
        self.assertEqual(set(kinds(R, H)), {'beam or flag'})
        R, H = self.times([1.5, .5, 1, 1], [1, .5, 1, 1])
        R[0]['dots'] = 1
        self.assertEqual(set(kinds(R, H)), {'dot'})
        R, H = self.times([.5]*4, [.5]*4, (2/3, 1.))
        self.assertEqual(set(kinds(R, H)), {'tuplet'})
        self.assertEqual(set(kinds(*self.times([1]*4, [1, 1, 1, 1]), L=3.)), set())
        late = [head(k+1, s) for k, s in enumerate(LINE)]
        self.assertEqual(set(kinds(self.R, late)), {'rest or voice'})
        self.assertEqual(set(kinds(self.R, late, L=3.)), {'meter'})

    def test_a_missing_note_explains_the_notes_it_moves(self):
        late = [self.H[0], *(head(k-1, LINE[k]) for k in (2, 3))]
        self.assertEqual(kinds(self.R, late), ['not a head']*3)

    def test_a_reference_without_spelling(self):
        bare = [{k: v for k, v in r.items() if k not in ('step', 'alter')} for r in self.R]
        for r in bare:
            r.update(value=None)
        self.assertEqual(kinds(bare, self.H), [])
        self.assertEqual(kinds(bare, [head(0, LINE[0], 1), *self.H[1:]]), ['accidental'])


class Parts(unittest.TestCase):
    def test_a_bar_without_notes_is_not_a_mistake_in_bar_lines(self):
        self.assertEqual(census.unread([ref(0, 30)]), {'bar lines': 1})
        self.assertEqual(census.unread([]), {'silent bar': 1})

    def test_held_out_scores_are_fixed_by_name(self):
        names = ['op25no5', 'op13no8', 's139_4', 's139_1']+[f'ol:{k}' for k in range(10, 22)]
        held = census.held_out(names, combined=False)
        self.assertEqual(held, {'op13no8', 's139_1', 'ol:10', 'ol:13', 'ol:16', 'ol:19'})
        self.assertEqual(held, census.held_out(names[::-1], combined=False))
        self.assertEqual(census.held_out(names), held | {'op25no5'})


class SmallPrint(unittest.TestCase):
    def test_a_chord_whose_first_note_is_a_cue_loses_its_time(self):
        note = '<note>{}<pitch><step>{}</step><octave>4</octave></pitch><duration>1</duration><type>quarter</type></note>'
        text = ''.join(note.format(*n) for n in (('', 'C'), ('<cue/>', 'D'), ('<chord/>', 'F'), ('', 'E'), ('<chord/>', 'G')))
        with TemporaryDirectory() as d:
            f = Path(d)/'a.xml'
            f.write_text(f'<score-partwise><part id="P1"><measure number="1">{text}</measure></part></score-partwise>')
            bar = census.spelled(f)[0]
        self.assertEqual([r['lost'] for r in bar], [False, False, True, False, False])
        self.assertEqual([r['on'] for r in bar], [0, 1, 1, 2, 2])


def xml(bars):
    """Each bar a list of (on, dur, step, alter) in one voice per note."""
    out = ['<score-partwise><part id="P1">']
    for k, notes in enumerate(bars):
        out.append(f'<measure number="{k+1}"><attributes><divisions>480</divisions></attributes>')
        t = 0
        for on, dur, step, alter, staff in sorted(notes):
            on, dur = round(on*480), round(dur*480)
            out.append(f'<backup><duration>{t}</duration></backup><forward><duration>{on}</duration></forward>')
            out.append(f'<note><pitch><step>{"CDEFGAB"[step % 7]}</step><alter>{alter}</alter><octave>{step//7}</octave></pitch>'
                       f'<duration>{dur}</duration><voice>1</voice><type>quarter</type><staff>{staff+1}</staff></note>')
            t = on+dur
        out.append('</measure>')
    return ''.join(out)+'</part></score-partwise>'


class Whole(Song):
    def test_copies_win_their_bars(self):
        """The drawn song of test_exact_bars, read and counted from the command line."""
        with TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            omr, png, cache = self.store(tmp/'whole', True)
            with (patch.object(clockread, 'GEOMETRY', omr/'clock/pages'), patch.object(clockread, 'CACHE', omr/'clock/evidence'),
                  patch.object(clockread, 'OLIMPIC', png.parents[2])):
                _, L, info = clockread.read([png], piano=True)
            bars = [[(e.on/clockread.clock.Q, e.duration/clockread.clock.Q, h.step+7*h.shift, h.alter, e.staff) for e in ev for h in e.heads] for ev in info['events']]
            omr, png, _ = self.store(tmp/'missed', False)
            png.with_suffix('.musicxml').write_text(xml(bars))
            truth = [([(list(b), []) for b in clockread.bench.load(png.with_suffix('.musicxml'))[0]], L)]
            evidence.save(omr/'clock/truth/1.pkl', truth)
            run = lambda *a: subprocess.run([sys.executable, census.__file__, *map(str, a)], capture_output=True, text=True)
            for folder, more in (('a', ['--no-copies']), ('b', [])):
                r = run('read', tmp/folder, '--data', tmp/'missed', '--workers', 1, '--only', 'ol:1', *more)
                self.assertEqual(r.returncode, 0, r.stderr)
                r = run('report', tmp/folder, '--workers', 1)
                self.assertEqual(r.returncode, 0, r.stderr)
            rows = {r['bar']: r['kinds'] for r in json.loads((tmp/'a/census.json').read_text())['rows']}
            self.assertEqual(rows['0.0']['accidental'], 1)
            self.assertIn('meter', rows['0.0'])                 # without the missed head no bar adds up as before
            self.assertIn('not a head', rows['0.1'])
            r = run('compare', tmp/'a', tmp/'b', '--workers', 1)
            self.assertEqual(r.returncode, 0, r.stdout+r.stderr)
            self.assertIn('Won ol:1 0.0', r.stdout)
            self.assertEqual(run('compare', tmp/'b', tmp/'a', '--workers', 1).returncode, 1)


if __name__ == '__main__':
    unittest.main()
