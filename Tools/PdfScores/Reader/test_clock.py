"""Small drawn and hand-made cases for the clock reader. No model, no reference."""
import unittest
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import xml.etree.ElementTree as ET
from types import SimpleNamespace as NS
import numpy as np
import clock, clock_score, clockread, curves, marks, pitch, round_trip, second_look, stemlines, sweep, words
from clock import Q, Event

PLAIN = {'none': 1.}


class MeterVote(unittest.TestCase):
    def test_conflicting_staves(self):
        a, b = (2, 4), (3, 4)
        for votes in ([a, b], [b, a]):
            self.assertEqual(clock_score.printed_meter(votes, 3), b)
        self.assertEqual(clock_score.printed_meter([a, b, a], 3), a)



class SmallNotes(unittest.TestCase):
    """Small notes are known by their size, also where the detector took them for full ones."""
    @staticmethod
    def page(sizes, bars=(0., 1000., 2000.)):
        heads = [pitch.Head(x, 240., 20*w, 20*h, 1., 'quarter', (), grace=grace, system=0, staff=0, bar=bar) for x, bar, w, h, grace in sizes]
        for h in heads:
            h.core = 1.
        return NS(heads=heads, systems=[NS(bars=list(bars), staves=[NS(space=20.)])])

    def test_two_sizes(self):
        full = [(50*k, 0, 1.25, 1.04, False) for k in range(10)]
        small = [(1010+30*k, 1, .78, .66, k % 5 == 0) for k in range(20)]
        p = self.page(full+small)
        self.assertEqual(clockread.small_heads([p]), 16)
        self.assertEqual([h.grace for h in p.heads], [False]*10+[True]*20)
        self.assertEqual(clockread.long_runs([p]), [False, True])

    def test_left_alone(self):
        full = [(50*k, 0, 1.25, 1.04, False) for k in range(10)]
        for more in ([(1010, 1, .78, .66, False), (1040, 1, .78, .66, False)],                   # two are no row
                     [(1010+30*k, 1, .8+.03*k, .66+.03*k, False) for k in range(10)],            # a bad scan has every size
                     [(1010+30*k, 1, 1.2, .95, False) for k in range(10)]):
            p = self.page(full+more)
            self.assertEqual(clockread.small_heads([p]), 0)
            self.assertFalse(any(h.grace for h in p.heads))
        p = self.page([(50*k, 0, .78, .66, False) for k in range(10)])                           # nothing to compare with
        self.assertEqual(clockread.small_heads([p]), 0)


def note(x, value, staff=0, stem=1, tuplet=PLAIN, group=(), pitch=60, **k):
    h = NS(midi=pitch, step=35, alter=0, shift=0, staff=staff, kind='quarter', grace=False, x=x, y=240., w=25., h=20., conf=1.)
    return Event(x, staff, [h], {round(value*Q): 1.}, dict(tuplet), stem=stem, beams=frozenset(group), **k)


def rest(x, value, staff=0, **k):
    return Event(x, staff, [], {round(value*Q): 1.}, dict(PLAIN), **k)


def chord(e):
    return marks.Chord(0, 0, e.staff, e.x, 0, 0, e.stem, on=e.on, event=e, heads=e.heads)


def at(events):
    return [round(e.on/Q, 3) for e in events]


class ResetClockReading(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        root = patch.object(clock_score, 'ROOT', self.root)
        root.start()
        self.addCleanup(root.stop)
        self.digest = 'a'*32
        self.other = 'b'*32
        self.saved = self.root/'Saved'
        self.clock = self.saved/'Omr/clock'
        self.out = self.saved/'PdfScores'/(self.digest+'_clock')
        self.pending = self.out/'reset-requested.txt'
        self.resetting = self.out/'reset-in-progress.txt'
        self.stages = ('pdf', clockread.CACHE.name, clockread.GEOMETRY.name, clockread.WORDS.name, clockread.ENDS.name)
        self.fill(self.out/'001.musicxml', 'old reading')
        self.fill(self.out/'count.txt', '1')
        self.fill(self.saved/'PdfScores'/(self.digest+'_pages')/'001.xml', 'basic result')
        self.fill(self.saved/'PdfScores'/(self.other+'_clock')/'001.musicxml', 'unrelated reading')
        self.fill(self.root/'my-score.pdf', 'original')
        for stage in self.stages:
            self.fill(self.clock/stage/self.digest/'001.cache', stage+' old')
            self.fill(self.clock/stage/self.other/'001.cache', stage+' unrelated')

    @staticmethod
    def fill(file, text):
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding='utf8')

    def test_no_reset_without_marker(self):
        clock_score.reset_preparation(self.out, self.digest)
        self.assertFalse(self.resetting.exists())
        self.assertTrue(all((self.clock/s/self.digest/'001.cache').exists() for s in self.stages))

    def test_reset_keeps_source_other_readers_and_old_score(self):
        self.pending.touch()
        clock_score.reset_preparation(self.out, self.digest)
        self.assertFalse(self.pending.exists())
        self.assertTrue(self.resetting.exists())
        old, = (self.clock/'previous-readings').iterdir()
        self.assertEqual((self.root/'my-score.pdf').read_text(), 'original')
        self.assertEqual((self.out/'001.musicxml').read_text(), 'old reading')
        self.assertEqual((self.saved/'PdfScores'/(self.digest+'_pages')/'001.xml').read_text(), 'basic result')
        self.assertEqual((self.saved/'PdfScores'/(self.other+'_clock')/'001.musicxml').read_text(), 'unrelated reading')
        for s in self.stages:
            self.assertFalse((self.clock/s/self.digest).exists())
            self.assertEqual((old/s/'001.cache').read_text(), s+' old')
            self.assertEqual((self.clock/s/self.other/'001.cache').read_text(), s+' unrelated')

        # Interrupted fresh reads resume; don't keep retiring freshly rebuilt data.
        fresh = self.clock/self.stages[0]/self.digest/'002.cache'
        self.fill(fresh, 'new')
        clock_score.reset_preparation(self.out, self.digest)
        self.assertEqual(fresh.read_text(), 'new')
        self.assertTrue(self.resetting.exists())

        def document(L, info, path, pngs=None):
            path.mkdir()
            (path/'001.musicxml').write_text('new reading')
            return 1

        with patch.object(clock_score, 'document', document):
            clock_score.publish_pages(self.out, [], {'pages': [None]}, 'new')
        self.assertFalse(self.resetting.exists())
        self.assertEqual((self.out/'001.musicxml').read_text(), 'new reading')
        old_reading, = [p for p in (self.clock/'previous-readings').iterdir() if (p/'001.musicxml').exists()]
        self.assertTrue((old_reading/'reset-in-progress.txt').exists())
        self.assertEqual((old_reading/'001.musicxml').read_text(), 'old reading')

    def test_failed_move_leaves_reset_pending(self):
        self.pending.touch()
        rename = Path.rename

        def deny(path, target):
            if path == self.clock/self.stages[1]/self.digest:
                raise PermissionError('busy')
            return rename(path, target)

        with patch.object(Path, 'rename', deny), self.assertRaises(PermissionError):
            clock_score.reset_preparation(self.out, self.digest)
        self.assertTrue(self.pending.exists())
        self.assertFalse(self.resetting.exists())
        clock_score.reset_preparation(self.out, self.digest)
        self.assertTrue(self.resetting.exists())
        self.assertTrue(all(not (self.clock/s/self.digest).exists() for s in self.stages))

    def test_unexpected_cache_identity_is_rejected(self):
        self.pending.touch()
        with self.assertRaises(ValueError):
            clock_score.reset_preparation(self.out, '../bad')
        with self.assertRaises(ValueError):
            clock_score.reset_preparation(self.out, self.other)
        self.assertTrue(self.pending.exists())


class PublishPages(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        root = patch.object(clock_score, 'ROOT', self.root)
        root.start()
        self.addCleanup(root.stop)
        self.out = self.root/'Saved/PdfScores/sample_clock'
        self.info = {'pages': [None]}

    def publish(self, label, fail=False):
        def document(L, info, path, pngs=None):
            path.mkdir()
            (path/'001.musicxml').write_text(label)
            if fail:
                raise ValueError('incomplete page')
            return 3

        with patch.object(clock_score, 'document', document):
            return clock_score.publish_pages(self.out, [], self.info, label)

    def test_replace_legacy_reading(self):
        self.out.mkdir(parents=True)
        (self.out/'count.txt').write_text('2')
        (self.out/'002.musicxml').write_text('old')
        self.assertEqual(self.publish('new'), 3)
        self.assertEqual((self.out/'count.txt').read_text(), '1')
        self.assertEqual((self.out/'release.txt').read_text(), 'new')
        self.assertEqual((self.out/'001.musicxml').read_text(), 'new')
        self.assertFalse((self.out/'002.musicxml').exists())
        old, = (self.root/'Saved/Omr/clock/previous-readings').iterdir()
        self.assertEqual((old/'002.musicxml').read_text(), 'old')

    def test_keep_previous_on_failure(self):
        self.publish('old')
        with self.assertRaises(ValueError):
            self.publish('partial', fail=True)
        self.assertEqual((self.out/'release.txt').read_text(), 'old')
        rename = Path.rename

        def fail_promotion(path, target):
            if path.name == 'score':
                raise PermissionError('busy')
            return rename(path, target)

        with patch.object(Path, 'rename', fail_promotion), self.assertRaises(PermissionError):
            self.publish('new')
        self.assertEqual((self.out/'release.txt').read_text(), 'old')
        self.assertEqual((self.out/'count.txt').read_text(), '1')
        self.assertEqual((self.out/'001.musicxml').read_text(), 'old')


class SecondLook(unittest.TestCase):
    def setUp(self):
        self.system = NS(staves=[NS(space=20.), NS(space=20.)])

    @staticmethod
    def head(x, staff=0, kind='quarter', conf=.99, line=None):
        y = 80+staff*150
        h = pitch.Head(x, y, 24., 20., conf, kind, (x-12, y-10, x+12, y+10),
                       {kind: 1.}, 'up', system=0, bar=0, staff=staff)
        h.dotd, h.tup, h.onset, h.line = {0: 1.}, PLAIN, None, line
        return h

    def read(self, heads, rests=(), faint=(), missing=(), length=4, cost=None):
        ev = second_look.rebuild(heads, rests, self.system, [])
        c = clockread.settle(ev, length*Q, 20, clock.COST)
        return second_look.review(self.system, [], ev, heads, list(faint), list(missing),
                                  length*Q, c if cost is None else cost, 20, clock.COST, clockread.settle)

    def test_no_meter_by_self_confirmation(self):
        lengths = [3., 3., 3.]
        signs = [(3., True), (3., False), (3., False)]
        fit = [[0., 6.], [6., 0.], [0., 6.]]
        self.assertFalse(second_look.supported(1, lengths, signs, fit, (4., 3.)))
        fit[2] = [7., 0.]
        self.assertFalse(second_look.supported(1, lengths, signs, fit, (4., 3.)))
        fit[0] = [7., 0.]
        self.assertTrue(second_look.supported(1, lengths, signs, fit, (4., 3.)))
        lengths[1] = 1.
        self.assertFalse(second_look.supported(1, lengths, signs, fit, (4., 3., 1.)))

    def test_opposing_quarters_overrule_impossible_unbeamed_halves(self):
        heads = [self.head(x, s, 'quarter' if s else 'half') for s in range(2) for x in range(0, 320, 80)]
        ev, _, _, edits = self.read(heads)
        self.assertEqual([e[0] for e in edits], ['quarters'])
        self.assertEqual([x.duration for x in ev], [Q]*8)
        self.assertEqual(heads[0].kind, 'half')    # no mutation of the source hypothesis

    def test_faint_stem_and_rest_are_separate_options(self):
        hs = [self.head(x) for x in (0, 80, 240)]
        h = self.head(160, conf=.15, line=stemlines.Stem(172, 10, 80, 1))
        self.assertEqual(self.read(hs, faint=[h], cost=12)[3][0][0], 'restore')
        h.line = None
        self.assertFalse(self.read(hs, faint=[h], cost=12)[3])
        self.assertEqual(self.read(hs, missing=[rest(160, 1, conf=.2)], cost=12)[3][0][0], 'restore-rest')

    def test_only_a_strict_improvement_pays_for_an_edit(self):
        hs = [self.head(x) for x in (0, 80, 160, 240, 320)]
        hs[-1].conf = .4
        ev = second_look.rebuild(hs, [], self.system, [])
        def fixed(trial, *args, **kwargs):
            return 6. if len(trial) < len(hs) else 20.
        self.assertFalse(list(second_look.alternatives(ev, hs, [], [], [], 4*Q, 20, set())))
        rival = rest(320, 1., conf=.2, rest_box=(310, 65, 330, 95))
        check = lambda c: second_look.review(self.system, [], ev, hs, [], [rival], 4*Q, c, 20, clock.COST, fixed)
        self.assertFalse(check(10.)[3])
        self.assertEqual(check(10.1)[3][0][0], 'drop')
        self.assertEqual(len(hs), 5)

    def test_staff_alternative_respects_stem_and_price(self):
        h, g = self.head(50), self.head(90)
        h.others = [(1, 8, .2)]
        def choices():
            return list(second_look.alternatives([], [h, g], [], [], [], 2*Q, 20, set()))
        kind, _, price, moved, _ = choices()[0]
        self.assertEqual((kind, moved[0].staff, moved[0].pos, h.staff), ('staff', 1, 8, 0))
        self.assertGreater(price, 0)
        g.line = h.line = stemlines.Stem(62, 10, 80, 1)
        self.assertFalse(choices())

    def test_hollow_pair_with_an_overrunning_stem(self):
        a = self.head(0, kind='half', line=stemlines.Stem(12, -80, 80, 1))
        b = self.head(80, kind='half', line=stemlines.Stem(92, 10, 80, 1))
        ev = second_look.rebuild([a, b], [], self.system, [(12, 10, 92, 20)])
        self.assertTrue(all(e.shake for e in ev))
        clock.decode(ev, 2*Q, 20)
        self.assertEqual(clock_score.shorthand(ev)[0]['strokes'], 4)
        self.assertFalse(list(second_look.alternatives(ev, [a,b], [], [], [], 2*Q, 20, set())))
        a.line.top = 50
        self.assertFalse(any(e.shake for e in second_look.rebuild([a, b], [], self.system, [(12, 10, 92, 20)])))

    def test_shared_stroke_blocks_tremolo_until_staff_is_resolved(self):
        a = self.head(0, kind='half', line=stemlines.Stem(12, -80, 80, 1))
        b = self.head(80, kind='half', line=stemlines.Stem(92, 10, 80, 1))
        lower = self.head(0, line=stemlines.Stem(12, -80, -5, 1))
        lower.y, lower.others = -5, [(1, 7, .1)]
        beams = [(12, 10, 92, 20)]
        hs = [a, b, lower]
        ev = second_look.rebuild(hs, [], self.system, beams)
        self.assertFalse(any(e.shake for e in ev))
        win, new, c, edits = second_look.review(self.system, beams, ev, hs, [], [], 2*Q,
                                               25., 20, clock.COST, clockread.settle)
        self.assertEqual([x[0] for x in edits], ['staff'])
        self.assertEqual((new[-1].staff, lower.staff), (1, 0))
        self.assertEqual(sum(bool(e.shake) for e in win), 2)
        self.assertLess(c+edits[0][-1], 25.)

    def test_quarter_comparison_preserves_other_staff(self):
        import bench, compare_video
        note = lambda t, p: bench.Note(t, .5, p, None, None)
        other = note(1., 47)
        pairs = [dict(unit=8, strokes=4, printed=[dict(on=i, duration=1., pitches=[p])
                                                for i, p in enumerate((60, 65))])]
        expanded = [note(i/2, p) for i, p in enumerate((60, 65, 60, 65))]
        out = compare_video.as_quarters(expanded+[other], pairs)
        self.assertIn(other, out)
        self.assertEqual([(n.on, n.dur, n.pitch) for n in out if n is not other], [(0, 1., 60), (1, 1., 65)])

    def test_piano_pair_reindexes_reserve_and_never_restores_singer(self):
        staff = lambda r: NS(row=r)
        h, g, z = self.head(0, 1), self.head(80, 2), self.head(160, 0)
        h.others = [(0, -7, .2), (2, 8, .4)]
        page = NS(systems=[NS(staves=list(map(staff, range(3))))], heads=[h], reserve=[g,z],
                  lines=[], dets=[], joins={0: [0., 1.]})
        clockread.accompaniment(page)
        self.assertEqual((h.staff, h.others, g.staff, page.reserve), (0, [(1, 8, .4)], 1, [g]))


class Clocks(unittest.TestCase):
    def test_two_voices_keep_their_own_time(self):
        up = [note(x, .5, stem=1) for x in (0, 100, 200, 300)]
        down = [note(0, 1.5, stem=-1), note(300, .5, stem=-1)]
        clock.decode(up+down, 2*Q, 20)
        self.assertEqual(at(up), [0, .5, 1, 1.5])
        self.assertEqual(at(down), [0, 1.5])

    def test_triplet_against_dotted_figure(self):
        # Invention 5: three in the time of two above, dotted eighth and sixteenth below
        three = [note(x, .5, tuplet={'3/2': .95, 'none': .05}, group=(1,)) for x in (0, 80, 160)]
        dotted = [note(0, .75, 1, group=(2,)), note(185, .25, 1, group=(2,))]
        clock.decode(three+dotted, Q, 20)
        self.assertEqual(at(three), [0, .333, .667])
        self.assertEqual(at(dotted), [0, .75])

    def test_unnumbered_triplets(self):
        run = [note(60*k, .5, group=(k//3,)) for k in range(6)]
        clock.decode(run, 2*Q, 20)
        self.assertEqual(at(run), [0, .333, .667, 1, 1.333, 1.667])

    def test_rest_moves_the_voice(self):
        a, b, c = rest(0, .5), note(60, .5), note(120, 1)
        clock.decode([a, b, c], 2*Q, 20)
        self.assertEqual(at([a, b, c]), [0, .5, 1])

    def test_bar_rest_fills_the_bar(self):
        r = rest(100, 4, 1, whole=True)
        clock.decode([note(0, 3), r], 3*Q, 20)
        self.assertEqual((r.on, r.duration), (0, 3*Q))


class Tremolo(unittest.TestCase):
    def pair(self):
        line = lambda: NS(across=3, left=3, right=3, beam=1)
        out = [note(0, 2, group=(1,)), note(100, 2, group=(1,), pitch=64)]
        for e in out:
            e.heads[0].kind, e.heads[0].dotd, e.heads[0].line = 'half', {0: 1.}, line()
        return out

    def test_pair_shares_its_time(self):
        ev = self.pair()
        clock.tremolo(ev)
        clock.decode(ev, 2*Q, 20)
        self.assertEqual(at(ev), [0, 1])
        strokes = clock.shaken(*ev)
        self.assertEqual(len(strokes), 16)
        self.assertEqual([k for _, _, k in strokes[:4]], [0, 1, 0, 1])
        self.assertEqual(sum(d for _, d, _ in strokes), 2*Q)

    def test_white_heads_are_judged_beside_the_solid_ones(self):
        def head(core, beam, k):
            return NS(kind='eighth', core=core, grace=False, line=NS(beam=beam, n=k))
        def read(solid):
            pair = [head(.4, 1, 0), head(.45, 1, 1)]
            clock.hollow_mates(pair+[head(solid, 5+k//4, k) for k in range(12)])
            return [getattr(h, 'twin', False) for h in pair]
        self.assertEqual(read(1.), [True, True])
        self.assertEqual(read(.5), [False, False])           # pale print: two ordinary eighths

    def test_both_chords_stay_in_one_voice(self):
        # another voice of the staff ends where the second chord begins, and its number must not be taken
        a, b = self.pair()
        a.stem = b.stem = -1
        clock.tremolo([a, b])
        other = note(0, 1, stem=1)
        a.on, a.duration, b.on, b.duration, other.on, other.duration = 0, Q, Q, Q, 0, Q
        b.stem = 1
        clock.number([a, b, other])
        self.assertEqual(a.voice, b.voice)
        self.assertNotEqual(a.voice, other.voice)

    def test_beamed_eighths_are_left_alone(self):
        ev = [note(0, .5, group=(1,)), note(60, .5, group=(1,))]
        clock.tremolo(ev)
        self.assertFalse(ev[0].shake or ev[1].shake)

    def test_strokes_reach_the_file(self):
        ev = self.pair()
        clock.tremolo(ev)
        clock.decode(ev, 2*Q, 20)
        m = ET.Element('measure')
        clock_score.bar(m, [chord(e) for e in ev], 2., {}, {}, marks.Bar())
        # the file keeps what is printed, two half notes with strokes between them, and the game plays the strokes
        notes = m.findall('note')
        self.assertEqual([n.findtext('type') for n in notes], ['half', 'half'])
        self.assertEqual([n.find('.//tremolo').get('type') for n in notes], ['start', 'stop'])
        self.assertEqual([n.find('.//tremolo').text for n in notes], ['3', '3'])
        self.assertEqual([int(n.findtext('duration')) for n in notes], [clock_score.DIV]*2)


class Files(unittest.TestCase):
    def test_grace_takes_no_time_and_chords_stay_together(self):
        a, b = note(0, 1), note(100, 1, pitch=62)
        b.heads.append(NS(**{**vars(b.heads[0]), 'midi': 65, 'step': 38}))
        clock.decode([a, b], 2*Q, 20)
        g = NS(**{**vars(a.heads[0]), 'grace': True, 'x': 80, 'kind': 'eighth', 'midi': 61})
        small = marks.Chord(0, 0, 0, 80, 0, 0, 1, on=b.on, heads=[g], small=True)
        m = ET.Element('measure')
        clock_score.bar(m, [chord(a), small, chord(b)], 2., {}, {}, marks.Bar())
        kinds = [('grace' if n.find('grace') is not None else 'chord' if n.find('chord') is not None else 'note') for n in m.findall('note')]
        self.assertEqual(kinds, ['note', 'grace', 'note', 'chord'])
        self.assertEqual(sum(int(n.findtext('duration')) for n in m.findall('note') if n.find('duration') is not None and n.find('chord') is None), 2*clock_score.DIV)

    def test_tie_over_the_barline_ends_at_it(self):
        a, z = note(100, .5), note(300, 1)
        ha = NS(event=a, head=a.heads[0], bar=0, at=1.)
        hz = NS(event=z, head=z.heads[0], bar=1, at=2.)
        marks, ends = clock_score.joins(dict(ties=[(ha, hz, 0)]), [2., 2.])
        self.assertEqual(marks[id(ha.head)], {'start'})
        self.assertEqual(marks[id(hz.head)], {'stop'})
        self.assertEqual(ends[id(ha.head)], 2.)


SP = 20.


def staff(row, top=200., x0=0., x1=1000.):
    """A level staff with the measures the reader asks of one."""
    s = NS(row=row, space=SP, x0=x0, x1=x1, top=np.array([top, top]), x=np.array([x0, x1]), sp=np.array([SP, SP]))
    s.y = lambda x, p: top+(4-p)*SP/2                        # half spaces above the middle line
    s.pos = lambda x, y: 4-(y-top)*2/SP
    s.mid = lambda: top+2*SP
    return s


def page(dets=(), heads=(), bars=(0., 500., 1000.)):
    sy = NS(staves=[staff(0), staff(1, 400.)], bars=list(bars))
    return NS(systems=[sy], heads=list(heads), dets=list(dets), lines=[])


def det(cls, x, y, w=10., h=80., conf=.9):
    return dict(cls=cls, conf=conf, xyxy=(x-w/2, y-h/2, x+w/2, y+h/2))


def model(p, events=((), ()), mask=None):
    return marks.Page(p, 0, [list(e) for e in events], [2., 2.], mask)


class BarLines(unittest.TestCase):
    def read(self, *dets):
        P = model(page(dets), [[note(200, 1)], [note(700, 1)]])
        marks.bar_lines(P, marks.RULE)
        return P.bars

    def both(self, cls, x):
        return [det(cls, x, 240), det(cls, x, 440)]

    def test_double_bar_is_no_repeat(self):
        b = self.read(*self.both('barLine_double', 500))
        self.assertEqual((b[0].repeat_end, b[1].repeat_start, b[0].style), (False, False, 'light-light'))

    def test_back_to_back_repeats(self):
        b = self.read(*self.both('barLine_repeat_end', 495), *self.both('barLine_repeat_start', 505))
        self.assertEqual((b[0].repeat_start, b[0].repeat_end, b[1].repeat_start, b[1].repeat_end), (False, True, True, False))

    def test_dots_beside_one_staff_are_weighed_against_the_other(self):
        b = self.read(det('barLine_repeat_end', 500, 240, conf=.3))
        self.assertFalse(b[0].repeat_end)

    def test_repeat_after_a_signature_belongs_to_the_first_bar(self):
        b = self.read(*self.both('barLine_repeat_start', 120))
        self.assertTrue(b[0].repeat_start)

    def test_the_edge_of_a_brace_is_no_repeat(self):
        b = self.read(*self.both('barLine_repeat_start', 20))
        self.assertFalse(b[0].repeat_start)


class GraceSlur(unittest.TestCase):
    def ties(self, left, grace):
        a, z = note(100, 1), note(240, 1)
        clock.decode([a, z], 2*Q, SP)
        for e in (a, z):
            h = e.heads[0]
            h.y, h.printed, h.ties = 200., None, None
        small = [NS(grace=True, staff=0, x=x, y=y) for x, y in ((160., 190.), (185., 200.), (210., 210.))] if grace else []
        p = page([dict(cls='curve', conf=.95, xyxy=(left, 210., 236., 226.))], small)
        p.systems[0].bars = [0., 1000.]
        held, arcs, spaces, edges = curves.gather([p], [{0: (212., 212., -1)}], [2.], [[a, z]])
        return curves.link(held, arcs, spaces, edges)

    def test_curve_between_equal_notes_is_a_tie(self):
        self.assertEqual(len(self.ties(112., False)), 1)

    def test_curve_from_grace_notes_is_not(self):
        self.assertEqual(self.ties(156., True), [])

    def test_a_tie_over_grace_notes_still_starts_at_its_note(self):
        self.assertEqual(len(self.ties(112., True)), 1)


class OpenSlur(unittest.TestCase):
    """What becomes of a curve that runs past the first or the last note of a line."""
    def line(self, left, right, carried=(), before=()):
        a, z = [note(200, 1), note(300, 1)], [note(700, 1), note(940, 1)]
        for k, e in enumerate([*a, *z]):
            e.on = k % 2*Q
        P = model(page([dict(cls='curve', conf=.9, xyxy=(left, 180., right, 220.))]), [a, z])
        carried = marks.slurs(P, {0: (218., 218., 1)}, [], {**marks.RULE, 'sweep': 0}, [7], list(carried))
        return [[(k, kind) for k, kind, _ in c.slurs] for c in P.chords[0]], carried

    def test_begins_before_the_first_note(self):
        self.assertEqual(self.line(175., 930.), ([[(8, 'start')], [], [], [(8, 'stop')]], []))

    def test_goes_on_from_the_line_above(self):
        start = NS(slurs=[(5, 'start', True)])
        self.assertEqual(self.line(175., 930., [(5, 0, True, start, None)])[0], [[], [], [], [(5, 'stop')]])
        self.assertEqual(start.slurs, [(5, 'start', True)])

    def test_runs_past_the_last_note(self):
        chords, carried = self.line(205., 965.)
        self.assertEqual((chords, len(carried)), ([[(8, 'start')], [], [], []], 1))
        marks.dropped(carried)                                   # the next line has no curve that comes in
        self.assertEqual(carried[0][4].slurs, [(8, 'stop', True)])


class Blank(unittest.TestCase):
    def bars(self, *boxes):
        """Two staves of two bars, with some ink."""
        m = np.zeros((520, 1010), np.uint8)
        for top in (200, 400):
            for k in range(5):
                m[top+20*k:top+20*k+2, :1001] = 1
        for x in (0, 500, 1000):
            m[200:482, x:x+3] = 1
        for x0, y0, x1, y1 in boxes:
            m[y0:y1, x0:x1] = 1
        return marks.blanks(m, page(), SP)

    def test_only_an_empty_staff_is_blank(self):
        rest = 740, 220, 765, 231                                # hangs from the second line of the upper staff
        self.assertEqual(self.bars(rest), {(0, 0, 0), (0, 0, 1), (0, 1, 1)})

    def test_a_speck_is_nothing(self):
        self.assertIn((0, 1, 0), self.bars((740, 230, 744, 234)))

    def test_no_rest_is_set_there(self):
        a = note(100, 2)
        clock.decode([a], 2*Q, SP)
        m = ET.Element('measure')
        clock_score.bar(m, [chord(a)], 2., {}, {}, marks.Bar(blank=[1]))
        hidden = [n for n in m.findall('note') if n.get('print-object') == 'no']
        self.assertEqual([(n.findtext('staff'), n.find('rest') is not None, n.findtext('duration')) for n in hidden], [('2', True, str(2*clock_score.DIV))])


class Silence(unittest.TestCase):
    """A quarter, nothing, and a sixteenth at the end of a bar of two quarters."""
    def rests(self, *boxes):
        a, b = note(100, 1), note(400, .25)
        for e, on, length in ((a, 0, 1), (b, 1.75, .25)):
            e.on, e.duration = round(on*Q), round(length*Q)
        staff = NS(space=20., y=lambda x, pos: 240.)
        sheet = NS(dets=[dict(cls=c, conf=conf, xyxy=box) for c, conf, box in boxes])
        return [(e.on/Q, e.duration/Q, e.heads) for e in clock_score.silences(sheet, NS(bars=[0, 500], staves=[staff]), 0, [a, b], 2.)]

    def test_a_rest_that_fills_the_silence_is_written(self):
        self.assertEqual(self.rests(('rest_eighth', .2, (240, 220, 260, 260))), [(1., .75, [])])

    def test_any_other_is_not(self):
        self.assertEqual(self.rests(('rest_half', .9, (240, 230, 260, 240))), [])       # too long
        self.assertEqual(self.rests(('rest_eighth', .9, (440, 220, 460, 260))), [])     # beside the silence
        self.assertEqual(self.rests(('rest_eighth', .05, (240, 220, 260, 260))), [])    # hardly seen
        self.assertEqual(self.rests(('rest_eighth', .9, (240, 220, 260, 260)), ('rest_eighth', .5, (300, 220, 320, 260))), [])    # two of them
        self.assertEqual(self.rests(), [])


class Stubs(unittest.TestCase):
    def words(self, *flags):
        """Beam words of chords under one beam whose strokes were lost after the first stem."""
        names = {1: 'eighth', 2: '16th'}
        L = []
        for k, n in enumerate(flags):
            line = NS(x=100.+60*k, tip=300., way=-1, beam=1, left=0 if k == 0 else 1 if k == 1 else n, right=1 if k == 0 else n)
            L.append(marks.Chord(0, 0, 0, line.x, 200, 200, -1, 300., on=k, heads=[NS(kind=names[n])], line=line))
        P = NS(page=NS(systems=[NS(staves=[NS(space=20.)])]), mask=None, chords={0: L})
        marks.beams(P, lambda c: c.heads[0].kind, marks.RULE)
        return [c.beams for c in L]

    def test_equal_neighbours_share_every_stroke(self):
        self.assertEqual(self.words(2, 2, 2), [['begin']*2, ['continue']*2, ['end']*2])

    def test_a_stub_beside_an_eighth_stays(self):
        self.assertEqual(self.words(2, 1, 1), [['begin', 'forward hook'], ['continue'], ['end']])


class Words(unittest.TestCase):
    @staticmethod
    def line(text, x=100, y=100):
        out = []
        for w in text.split():
            out.append([w, x, y, x+12*len(w), y+24])
            x += 12*len(w)+10
        return out

    def texts(self, *lines):
        return [t for t, _ in words.phrases([self.line(q, y=100+60*k) for k, q in enumerate(lines)], SP)]

    def test_musical_words_stay(self):
        self.assertEqual(self.texts('Allegro con brio', 'poco rit.', 'legato'), ['Allegro con brio', 'poco rit.', 'legato'])

    def test_lyrics_and_numbers_do_not(self):
        self.assertEqual(self.texts('jour - ney - ings are', 'Leipzig, 1878', '7952', 'how I', 'n\'est pas', 'Breitkopf und H\u00e4rtel'), [])

    def test_slips_are_mended(self):
        self.assertEqual(self.texts('cresc,', 'o tempo', 'Allegrettc'), ['cresc.', 'a tempo', 'Allegretto'])

    def test_variation_numbers(self):
        self.assertEqual(self.texts('VAR. lv.', 'VAR. 111', 'VAR.VII.', 'VAR. Xl.', 'VAR. xn.'),
                         ['VAR. IV.', 'VAR. III.', 'VAR. VII.', 'VAR. XI.', 'VAR. XII.'])
        self.assertEqual(self.texts('Variation'), ['Variation'])

    def test_a_letter_beside_words_is_a_dynamic(self):
        self.assertEqual(self.texts('p dolce'), ['dolce'])

    def test_second_reading_only_fills_gaps(self):
        first, second = [self.line('dolce')], [self.line('dolce'), self.line('rit.', x=500)]
        self.assertEqual([t for t, _ in words.printed((first, second), SP)], ['dolce', 'rit.'])

    def test_no_recognizer_means_no_words(self):
        with TemporaryDirectory() as t, patch.object(words.subprocess, 'run', side_effect=OSError):
            p = NS(systems=[NS(staves=[staff(0)])])
            ink = lambda png, page: np.zeros((600, 1000), np.uint8)
            self.assertEqual(words.recognize(['a.png'], [p], lambda q: Path(t)/'a.json', ink), [[[], []]])


class Played(unittest.TestCase):
    def test_every_note_of_a_tremolo_chord_is_written_out(self):
        import bench
        n = lambda step, kind='', chord='': f"<note>{chord}<pitch><step>{step}</step><octave>4</octave></pitch><duration>2</duration><voice>1</voice>{kind and f'<notations><ornaments><tremolo type="{kind}">1</tremolo></ornaments></notations>'}</note>"
        text = '<score-partwise><part><measure><attributes><divisions>2</divisions></attributes>'+n('C', 'start')+n('E', chord='<chord/>')+n('G', 'stop')+'</measure></part></score-partwise>'
        with TemporaryDirectory() as t:
            p = Path(t)/'a.musicxml'
            p.write_text(text)
            self.assertEqual([len(b) for b in bench.load(p)[0]], [3])
            self.assertEqual(sorted((x.on, x.pitch) for x in bench.load(p, True)[0][0]), [(0, 60), (0, 64), (.5, 67), (1, 60), (1, 64), (1.5, 67)])


class Beside(unittest.TestCase):
    def test_what_is_missing_and_what_is_added(self):
        a, b = np.zeros((120, 200), np.uint8), np.zeros((120, 200), np.uint8)
        a[40:60, 40:60] = a[40:60, 120:140] = 1
        b[42:62, 42:62] = 1
        self.assertEqual(int(round_trip.left_over(a, b).any(0).nonzero()[0][0]), 120)
        self.assertFalse(round_trip.left_over(b, a).any())


class Runs(unittest.TestCase):
    def test_plain_values_are_on_the_grid(self):
        # six plain eighths cost no more than what every note pays, wherever they stand in the bar
        six = [note(80*k, .5, group=(1,)) for k in range(6)]
        full = clock.decode(six, 3*Q, 20)
        self.assertEqual(at(six), [0, .5, 1, 1.5, 2, 2.5])
        self.assertLess(full-6*clock.COST['onset'], 1.5)

    def test_seven_in_the_time_of_four_with_a_rest_under_the_beam(self):
        run = [note(40*k, .25, group=(1,)) if k != 7 else rest(40*k, .25) for k in range(14)]
        clock.decode(run, 2*Q, 20)
        self.assertEqual(at(run), [round(k/7, 3) for k in range(14)])

    def test_arithmetic_outweighs_a_wrong_guess(self):
        guess = {'6/4': .95, 'none': .02}
        wrong = lambda t: np.eye(1, 768, round(48*t), dtype=np.float32)[0]*.98
        bar = [e for s in (0, 1) for q in range(2) for e in
               [rest(60+480*q, .5, s)]+[note(60+480*q+80*k, .5, s, tuplet=guess, group=(q+2*s,), onset=wrong(2*q+k/3)) for k in range(1, 6)]]
        clockread.settle(bar, 6*Q, 20, clock.COST)
        self.assertEqual(at(bar), [k/2 for k in range(12)]*2)


class Signs(unittest.TestCase):
    def test_split_votes_for_one_natural(self):
        sign = lambda x, c: dict(cls='accid_natural', conf=c, xyxy=[x, 100, x+14, 170])
        self.assertEqual(len(pitch.accidentals([sign(100, .25), sign(96, .15)], 26, gather=True)), 1)
        self.assertEqual(pitch.accidentals([sign(100, .25), sign(160, .15)], 26, gather=True), [])


class Meters(unittest.TestCase):
    def page(self, signs):
        sy = NS(staves=[NS(space=20.), NS(space=20.)], bars=[0, 400])
        return NS(systems=[sy], meters={0: signs})

    def test_fingerings_beside_a_chord_are_no_meter(self):
        ev = {(0, 0): [note(100, 1.)]}
        for signs, left in (([(200, 2, 4, 1)], 0), ([(50, 2, 4, 1)], 1), ([(200, 2, 4, 0), (200, 2, 4, 1)], 2)):
            p = self.page(signs)
            clockread.placed(p, ev)
            self.assertEqual(len(p.meters[0]), left)


class Faint(unittest.TestCase):
    def test_grey_stem_beside_a_black_beam(self):
        g = np.full((200, 200), 250, np.uint8)
        g[60:72, 20:180] = 40                                      # two beams with a narrow gap
        g[76:88, 20:180] = 40
        g[88:150, 99:101] = 150                                    # a grey stem
        m = stemlines.thin(g, np.where(g < 100, 1, 0).astype(np.uint8), 20)
        self.assertGreater(m[90:148, 98:102].any(1).mean(), .95)
        self.assertEqual(m[74, 30:170].sum(), 0)


class SharedStems(unittest.TestCase):
    """A stem that reaches the beam of the other staff on its way to its own."""
    def groups(self, top, low):
        """The sizes of the beamed groups of notes given as (x, beams) on two staves."""
        ev = [note(x, .5, staff=s, group=b) for s, row in enumerate((top, low)) for x, b in row]
        clock.beamed(ev)
        out = defaultdict(list)
        for e in ev:
            out[e.group].append(e.staff)
        return sorted(out.values())

    def test_one_touching_stem_joins_nothing(self):
        top = [(0, (1,)), (50, (1, 2)), (100, (1,))]
        low = [(10, (2,)), (60, (2,)), (110, (2,))]
        self.assertEqual(self.groups(top, low), [[0]*3, [1]*3])

    def test_a_beam_between_the_staves_stays_whole(self):
        self.assertEqual(self.groups([(0, (1,)), (50, (1,))], [(25, (1,)), (75, (1,))]), [[0, 0, 1, 1]])

    def test_a_beam_with_a_second_level_stays_whole(self):
        """One staff, two pieces of beam and the note that has both."""
        self.assertEqual(self.groups([(0, (1,)), (50, (1,)), (100, (1, 2)), (150, (2,)), (200, (2,))], []), [[0]*5])


class LeftOutNumbers(unittest.TestCase):
    """A plate prints the 3 over the first triplets of a passage only."""
    def bar(self, sizes, printed=.02, value=.5):
        ev, x = [], 0
        for k, n in enumerate(sizes):
            for _ in range(n):
                ev.append(note(x, value, group=(k,)))
                ev[-1].tuplet = {'none': 1-printed, '3/2': printed}
                ev[-1].onset = np.full(768, .001, np.float32)
                ev[-1].onset[round(48*value*(len(ev)-1))] = .95       # the model read them as plain
                x += 40
        clock.beamed(ev)
        return ev

    def lengths(self, bars, signs):
        fit, kept = [], []
        for ev, (l, _) in zip(bars, signs):
            row = [clock.decode(ev, round(v*Q), SP, clock.COST, 24) for v in clockread.LENGTHS]
            k = clockread.LENGTHS.index(l)
            c, chosen = clockread.unnumbered(ev, round(l*Q), SP, clock.COST, row[k])
            row[k] = min(row) if c < min(row)+clockread.AGREES else c
            fit.append(row)
            kept.append(len(chosen))
        return clockread.lengths(fit, signs), kept

    def test_six_eighths_in_two_threes_keep_the_printed_meter(self):
        bars = [self.bar((3, 3)) for _ in range(20)]
        self.assertEqual(self.lengths(bars, [(2., True)]+[(2., False)]*19), ([2.]*20, [6]*20))

    def test_a_printed_change_is_obeyed(self):
        bars = [self.bar((2, 2)) for _ in range(10)]+[self.bar((3, 3)) for _ in range(10)]
        got, _ = self.lengths(bars, [(2., k == 0) for k in range(10)]+[(3., k == 0) for k in range(10)])
        self.assertEqual(got, [2.]*10+[3.]*10)

    def test_beams_of_two_are_no_triplets(self):
        ev = self.bar((2, 2, 2))
        self.assertEqual(clockread.unnumbered(ev, 2*Q, SP, clock.COST, 50.), (50., []))

    def overfull(self, ev, length):
        return len(clockread.overfull(ev, round(length*Q), SP, clock.COST, 50.)[1])

    def test_a_run_that_overfills_the_bar_by_half(self):
        self.assertEqual(self.overfull(self.bar((24,), value=.125), 2), 24)
        self.assertEqual(self.overfull(self.bar((2,)*6), 4), 12)
        ev = self.bar((21,), value=.125)                              # seven threes and a plain sixteenth
        last = note(ev[-1].x+40, .25)
        self.assertEqual(self.overfull(ev+[last], 2), 21)

    def test_any_other_number_says_nothing(self):
        for n in (16, 20, 22, 32):
            self.assertEqual(self.overfull(self.bar((n,), value=.125), 2), 0)

    def test_two_voices_side_by_side_are_one_place(self):
        ev = []
        for k in range(4):
            ev.append(note(80*k, .5, group=(k//2,)))
            if k % 2 == 0:
                ev.append(note(80*k+1.2*SP, .5))
        clock.beamed(ev)
        self.assertEqual(self.overfull(ev, 2), 0)

    def test_a_bar_that_adds_up_is_left_alone(self):
        ev = self.bar((3,))
        cost = clock.decode(ev, round(1.5*Q), SP, clock.COST, 24)
        self.assertEqual(clockread.unnumbered(ev, round(1.5*Q), SP, clock.COST, cost)[1], [])


class Ties(unittest.TestCase):
    def test_slur_over_a_figure_is_no_tie(self):
        a, b, c = (note(x, .5, group=(1,)) for x in (0, 50, 100))
        held = [NS(event=e, bar=0, at=k*.5, end=k*.5+.5) for k, e in enumerate((a, b, c))]
        self.assertTrue(curves.figure(held[0], held[2]))
        self.assertFalse(curves.figure(held[0], held[1]))

    def joined(self, steps, mark=None, between=None, curves_drawn=1):
        """How many notes are read as held under a curve that fits no more than roughly."""
        pos = [2*k for k in range(len(steps))]
        a, z = note(100, 1), note(240, 1)
        row = [a, note(170, .5), z] if between is not None else [a, z]
        for k, e in enumerate(row):
            e.on = round(k*Q/(len(row)-1))
            h = e.heads[0]
            own = steps if e is a or e is z else (between,)
            e.heads = [NS(**{**vars(h), 'y': 200.-10*p, 'step': 35+s, 'midi': 60+s, 'printed': None, 'ties': .15}) for p, s in zip(pos, own)]
        dets = [dict(cls='curve', conf=.95, xyxy=(126., 210.-20*k, 214., 226.-20*k)) for k in range(curves_drawn)]
        if mark:
            dets.append(dict(cls=mark[0], conf=.9, xyxy=(mark[1]-3, mark[2]-3, mark[1]+3, mark[2]+3)))
        p = page(dets, [])
        p.systems[0].bars = [0., 1000.]
        held, arcs, spaces, edges = curves.gather([p], [{k: (226.-20*k, 226.-20*k, -1) for k in range(curves_drawn)}], [2.], [row])
        return len(curves.link(held, arcs, spaces, edges))

    def test_a_struck_note_is_not_held(self):
        self.assertEqual(self.joined((0,)), 1)
        self.assertEqual(self.joined((0,), ('artic_stacc', 240, 224)), 0)          # a dot at the curve's end
        self.assertEqual(self.joined((0,), ('artic_stacc', 240, 176)), 1)          # one on the other side, for another voice
        self.assertEqual(self.joined((0,), ('artic_stacc', 100, 224)), 1)          # one under the first note

    def test_a_narrow_call_goes_by_the_ends_of_the_curve(self):
        fits, misses = np.zeros((2, len(curves.FEATURES)), np.float32)
        misses[curves.FEATURES.index('left cost')] = 4.
        for p, want in ((.47, [True, False]), (.57, [True, False]), (.3, [False, False]), (.8, [True, True])):
            with patch.object(curves, 'belief', lambda F: np.array([p, p])):
                self.assertEqual((curves.weighed([fits, misses], .5) >= .5).tolist(), want, p)

    def test_a_curve_over_another_note_is_a_slur(self):
        self.assertEqual(self.joined((0,), between=2), 0)

    def test_each_tie_of_a_chord_has_its_curve(self):
        self.assertEqual(self.joined((0, 2)), 0)
        self.assertEqual(self.joined((0, 2), curves_drawn=2), 2)

    def test_a_chord_that_trades_its_voices(self):
        head = lambda step, pos: NS(step=step, shift=0, printed=None, alter=0, midi=60+step, w=20, h=16, x=0, y=0)
        row = [NS(steps=s) for s in ((28,), (28, 30), (28, 30))]
        held = [[NS(event=e, head=head(s, 0), at=float(k)) for s in e.steps] for k, e in enumerate(row)]
        (a,), (b, c), (d, e) = held
        flat = [a, b, c, d, e]
        def extra(ties):
            return [(x, z) for x, z, _ in curves.whole(flat, [(x, z, 1.) for x, z in ties], {id(x) for x, _ in ties}, {id(z) for _, z in ties}, .5)]
        self.assertEqual(extra([(c, e)]), [(b, d)])                # a whole chord held, one curve lost
        self.assertEqual(extra([(a, b), (c, e)]), [])              # K. 265, Siloti 10: the low note is held in, then struck


class Stems(unittest.TestCase):
    SP = 20

    def page(self, strokes, tips=(40, 40), gap=0, rule=0):
        m = np.zeros((240, 260), bool)
        heads = []
        for x, tip in zip((60, 160), tips):
            m[tip:180, x:x+3] = True
            if gap:
                m[tip+16:tip+16+gap, x:x+3] = False
            m[172:188, x-24:x+2] = True
            heads.append(NS(x=x-11, y=180, w=26, h=16, box=[x-24, 172, x+2, 188], kind='quarter', grace=False, system=0, staff=0, bar=0, conf=1.))
        for k in range(strokes):
            m[40+15*k:50+15*k, 60:163] = True
        if rule:
            m[44:44+rule] = True                                   # a staff line where both stems end
        staff = NS(space=self.SP, mid=lambda: 180 if not rule else 86, x0=0, x1=260, y=lambda x, k: (180 if not rule else 86)-10*k)
        page = NS(heads=heads, systems=[NS(staves=[staff], bars=[0, 259])], dets=[])
        return stemlines.attach(m, page)

    def test_strokes_are_counted(self):
        for n in (1, 2, 3):
            a, b = (h.line for h in self.page(n).heads)
            self.assertEqual((a.beam == b.beam, a.beam >= 0, a.right, b.left, a.way), (True, True, n, n, 1), n)

    def test_no_beam_without_a_stroke(self):
        a, b = (h.line for h in self.page(0).heads)
        self.assertEqual((a.beam, b.beam), (-1, -1))

    def test_a_shared_staff_line_is_no_beam(self):
        for thick in (3, 4, 5):
            a, b = (h.line for h in self.page(0, rule=thick).heads)
            self.assertEqual((a.beam, b.beam), (-1, -1), thick)

    def test_head_in_a_box_around_its_neighbours(self):
        m = np.zeros((240, 260), bool)
        heads = []
        for x in (60, 110, 160):
            m[40:180, x:x+3] = True
            heads.append(NS(x=x-11, y=180, w=26, h=16, box=[x-24, 172, x+2, 188], kind='quarter', grace=False, system=0, staff=0, bar=0, conf=1.))
        heads[1].box = [36, 172, 162, 188]
        staff = NS(space=self.SP, mid=lambda: 180, x0=0, x1=260, y=lambda x, k: 180-10*k)
        stemlines.attach(m, NS(heads=heads, systems=[NS(staves=[staff], bars=[0, 259])], dets=[]))
        page = NS(heads=heads, systems=[NS(staves=[staff], bars=[0, 259])], dets=[])
        self.assertEqual([round(h.line.x) for h in heads], [61, 111, 161])
        heads.append(NS(x=52, y=170, w=14, h=9, box=[45, 165, 59, 175], kind='quarter', grace=True, system=0, staff=0, bar=0, conf=1.))
        stemlines.attach(m, page)
        self.assertNotEqual(round(heads[1].line.x), 111)             # Mazeppa 130: a grace note shares the box

    def test_worn_stem_still_reaches_its_beam(self):
        a, b = (h.line for h in self.page(1, gap=6).heads)
        self.assertTrue(a.beam == b.beam >= 0)


if __name__ == '__main__':
    unittest.main()
