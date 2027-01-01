"""The count of exact bars, on one drawn song. python test_exact_bars.py"""
import json
import io
from contextlib import redirect_stdout
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest
import cv2
import clockread, evidence, exact_bars
from test_twins import SHARP, SP, Sheet


class Sets(unittest.TestCase):
    def test_exact_needs_every_attack_one_to_one(self):
        per = [(0, 1, 0, 1, 4, 4, 4, 4), (1, 1, 1, 1, 4, 5, 4, 4), (2, 1, 2, 1, 4, 4, 4, 3), (3, 2, 3, 1, 8, 8, 8, 8)]
        self.assertEqual(exact_bars.exact(per), [0])

    def test_changes(self):
        run = lambda **k: {n: dict(bars=9, exact=v) for n, v in k.items()}
        old, new = run(a=['1', '2'], b=['1'], c=['4']), run(a=['2', '3'], b=['1'], d=['4'])
        self.assertEqual(exact_bars.changes(old, new), {'a': (['3'], ['1'])})


    def test_failure_census_distinguishes_pitch_timing_and_alignment(self):
        rows = exact_bars.failure_rows([(0,1,0,1,4,4,4,4), (1,1,1,1,4,3,3,2),
                                        (2,2,2,1,6,6,6,6)], 5, 'p.')
        self.assertEqual(len(rows),3)
        self.assertEqual((rows[0]['reference'],rows[0]['pitch_missing'],rows[0]['pitch_extra'],
                          rows[0]['onset_unmatched']),('p.1',1,0,1))
        self.assertEqual(rows[1]['alignment'],'split/merged')
        self.assertEqual(rows[2],dict(reference='p.4',reference_span=1,alignment='unmapped'))

    def test_report_rejects_mismatched_coverage(self):
        old = {'a': {'bars': 3, 'exact': ['1']}}
        for new in ({}, {'a': {'bars': 4, 'exact': ['1','2']}}):
            with redirect_stdout(io.StringIO()) as out:
                self.assertTrue(exact_bars.report(old,new))
            self.assertIn('Incomparable coverage',out.getvalue())
        with redirect_stdout(io.StringIO()):
            self.assertFalse(exact_bars.report(old, {'a': {'bars': 3, 'exact': ['1','2']}}))


class Song(unittest.TestCase):
    """A song of one page. The reference is the same page with nothing missed."""
    def sheet(self, seen):
        s = Sheet()
        s.rows()
        for staff in range(4):
            for k, pos in ((0, -2), (2, -3)):
                s.sign(staff, 150+220*k-1.45*SP, pos)
        s.sign(1, 370-1.45*SP, 1, seen=seen)
        s.pair(0, 950, (0,), (-2,), [] if seen else [(1, -2)])
        return s

    def store(self, root, seen):
        s, name = self.sheet(seen), 'samples/1/p1-s1'
        omr = root/'Saved/Omr'
        images = omr/'olimpic/x/olimpic-1.0-scanned'
        (images/name).parent.mkdir(parents=True)
        (images/'samples.dev.txt').write_text(name)
        cv2.imwrite(str(images/(name+'.png')), s.gray())
        cache = omr/'clock/evidence/olimpic'/(name+'.pkl')
        evidence.save(cache, dict(shape=s.gray().shape, dets=s.dets, tokens=[]))
        return omr, images/(name+'.png'), cache

    def test_copies_win_their_bars(self):
        with TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            omr, png, cache = self.store(tmp/'whole', True)
            with (patch.object(clockread, 'GEOMETRY', omr/'clock/pages'), patch.object(clockread, 'CACHE', omr/'clock/evidence'),
                  patch.object(clockread, 'OLIMPIC', png.parents[2])):
                bars, L, _ = clockread.read([png], piano=True)
            truth = [([(list(b), []) for b in clockread.clean(bars)], L)]
            omr, _, _ = self.store(tmp/'missed', False)
            evidence.save(omr/'clock/truth/1.pkl', truth)
            runs = []
            for more in ([], ['--no-copies']):
                out = tmp/f'{len(runs)}.json'
                r = subprocess.run([sys.executable, str(Path(exact_bars.__file__)), str(out), '--data', str(tmp/'missed'), '--workers', '1', '--scores', 'ol:1', '--diagnostics', str(tmp/'diagnostics.json'), *more],
                                   capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stderr)
                runs.append(json.loads(out.read_text()))
                diagnostic=json.loads((tmp/'diagnostics.json').read_text())
                self.assertEqual(diagnostic['metrics']['bars'],runs[-1]['ol:1']['bars'])
                self.assertEqual(diagnostic['metrics'].get('exact',0),len(runs[-1]['ol:1']['exact']))
                self.assertEqual(diagnostic['missing'],[])
            with_copies, without = (set(r['ol:1']['exact']) for r in runs)
            self.assertEqual(with_copies, {'0.0', '0.1', '0.2'})               # the last bar is empty
            self.assertFalse(without & {'0.0', '0.1'})                         # the sharp is in the first bar, the head in the second
            files = [str(tmp/'1.json'), str(tmp/'0.json')]
            for order, lost in ((files, 0), (files[::-1], 1)):
                r = subprocess.run([sys.executable, str(Path(exact_bars.__file__)), '--compare', *order], capture_output=True, text=True)
                self.assertEqual(r.returncode, lost, r.stdout)


if __name__ == '__main__':
    unittest.main()
