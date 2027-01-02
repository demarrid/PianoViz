"""Rules of engraving the reader leans on, each on a small hand-made case. No model, no piece, no edition.
python test_engraving.py"""
from types import SimpleNamespace as NS
import unittest
import cv2
import numpy as np
import beam_sums, clock, clockread, curves, heights, layout, pitch, second_look
import theory as T
from clock import Q, Event

SP = 20.


def head(x, pos, kind='16th', stem='down', y=None, line=None):
    return NS(x=x, y=200-pos*SP/2 if y is None else y, w=24., h=20., pos=pos, kind=kind, stem=stem, system=0, staff=0, bar=0,
              grace=False, conf=1., line=line, midi=60, step=35, alter=0, shift=0)


def staff(drift=0.):
    """Ten pixels a step around a middle line at y = 200. The reader's measure sits .09 low, as on real pages."""
    return NS(space=SP, at=lambda x: (200., SP), pos=lambda x, y: (200-y)/(SP/2)-.09+drift)


def page(drift=0.):
    return NS(systems=[NS(staves=[staff(drift), staff(drift)])])


def ev(x, value, pitch=60, staff=0, stem=1, group=(), **more):
    h = head(x, 0)
    h.midi, h.staff = pitch, staff
    values = value if isinstance(value, dict) else {value: 1.}
    return Event(x, staff, [h], {round(v*Q): p for v, p in values.items()}, {'none': 1.}, stem=stem, beams=frozenset(group), **more)


class SharedPulse(unittest.TestCase):
    def test_crossing_run_needs_final_beam_and_quarter_columns(self):
        line = [ev(30*j, .5, staff=int(j<5), group=(j//3,)) for j in range(6)]
        anchors = [ev(5, 1), ev(95, 1)]
        anchors[1].on = Q
        notes = line+anchors
        self.assertEqual([t for _, t, _ in beam_sums.crossing_run(notes, 2*Q)], [j*Q//3 for j in range(6)])
        anchors[1].x = 130
        self.assertFalse(beam_sums.crossing_run(notes, 2*Q))
        anchors[1].x = 95
        line[-1].beams = frozenset()
        self.assertFalse(beam_sums.crossing_run(notes, 2*Q))

    def test_rest_on_preceding_quarter_needs_a_matching_figure(self):
        line = [ev(10, 1)]+[ev(20*j, .25, group=(j//4,)) for j in range(8)]
        line[0].duration = Q
        line[1].heads = line[5].heads = []
        for e, k in zip(line, (0,0,4,6,7,8,9,10,11)):
            e.on = k*Q//4
        self.assertEqual([t for _, t, _ in beam_sums.displaced_rest(line, Q)], [0,Q,5*Q//4])
        line[-1].on -= Q//4
        self.assertFalse(beam_sums.displaced_rest(line, Q))


    def test_repeat_requires_a_curve_and_both_stubs(self):
        held, rows = [], []
        arcs = [(0, 0, (100, 170, 140, 190), 1., (180, 180, 1)),
                (0, 1, (0, 170, 40, 190), 1., (180, 180, 1)),
                (0, 2, (100, 170, 150, 190), 1., (180, 180, 1))]
        for j in (0, 1):
            for t, midi in enumerate((65, 64, 62, 62, 60, 59)):
                h = head(40 if t == 3 else 100, 0)
                h.midi = midi
                held.append(NS(bar=2*j+int(t>=3), event=NS(staff=0), head=h,
                               at=t, end=t+1, system=2 if j else int(t>=3)))
            f = [0.]*25
            f[0], f[1], f[7] = 1., 2., 1.
            rows.append((f, 2*j, held[-4], held[-3]))
        def found():
            return curves.repeated_curves(held, rows, arcs, {0:20, 1:20}, {0:140})
        self.assertEqual(found(), {0, 1})
        arcs[1] = (*arcs[1][:3], .1, arcs[1][4])
        self.assertFalse(found())


    def test_staggered_natural_needs_two_distinct_signs(self):
        a, b = head(100, 1), head(124, 0)
        a.printed, b.printed = None, -1
        weak = [(45, 160, 60, 220)]
        pitch.paired_natural([a, b], weak, [(b, 46, 200)], SP)
        self.assertIsNone(a.printed)
        pitch.paired_natural([a, b], weak, [(b, 65, 200)], SP)
        self.assertEqual((a.printed, b.printed), (0, -1))


    def test_grace_tail_needs_a_small_detected_head_on_the_step(self):
        p = page()
        a, b, main = head(10, 2), head(30, 1), head(75, 1)
        a.grace = b.grace = True
        p.heads = [a, b, main]
        p.dets = [dict(cls='note_32nd', conf=.2, attrs={'grace': 'acc'}, xyxy=(38, 180, 62, 200))]
        clockread.grace_tail(p)
        self.assertEqual(len(p.heads), 3)
        p.dets[0]['xyxy'] = (38, 190, 62, 210)
        clockread.grace_tail(p)
        self.assertTrue(p.heads[-1].grace)
        self.assertEqual(p.heads[-1].pos, 0)
        clockread.grace_tail(p)
        self.assertEqual(len(p.heads), 4)


    def test_split_chord_retains_every_note_in_pattern(self):
        a, b = ev(10, .5, 60), ev(10, .5, 64)
        chord = ev(10, .5, 60)
        chord.heads += b.heads
        self.assertEqual(beam_sums.pattern([a, b]), beam_sums.pattern([chord]))
        self.assertNotEqual(beam_sums.pattern([a]), beam_sums.pattern([chord]))

    def test_repeated_pair_needs_independent_full_bar(self):
        from collections import Counter
        a, b = ev(10, .5, group=(1,)), ev(40, .25, group=(1,))
        a.duration, b.on, b.duration = Q//2, Q//2, Q//4
        line = [a, b, ev(10, 1, staff=1), ev(70, 1)]
        line[2].duration = line[3].duration = line[3].on = Q
        index = Counter()
        self.assertFalse(beam_sums.repeated_dot(line, 2*Q, Q, index))
        index[2*Q, beam_sums.pattern(line, [(a, 0, 3*Q//4), (b, 3*Q//4, Q//4)])] = 1
        line[2].heads[0].midi += 1
        self.assertFalse(beam_sums.repeated_dot(line, 2*Q, Q, index))
        line[2].heads[0].midi -= 1
        self.assertTrue(beam_sums.repeated_dot(line, 2*Q, Q, index))
        self.assertEqual((a.duration, b.on), (3*Q//4, 3*Q//4))
        import clock_score
        self.assertEqual(clock_score.printed(a), ('eighth', 1))
        self.assertEqual(clock_score.printed(b), ('16th', 0))

    def test_dotted_pair_needs_both_written_values(self):
        a = ev(20, {.25: .9, .375: .1})
        b = ev(50, {.125: .8, .25: .2})
        a.on, b.on = 0, Q//4
        a.duration = b.duration = Q//4
        def pairs():
            return list(beam_sums.uneven_pairs([a, b], Q))
        self.assertEqual(pairs(), [[(a, 0, 3*Q//8), (b, 3*Q//8, Q//8)]])
        a.values = {Q//4: 1.}
        self.assertFalse(pairs())
        a.values[3*Q//8] = .1
        b.values = {Q//4: 1.}
        self.assertFalse(pairs())

    def test_split_chord_cannot_supply_a_third_attack(self):
        notes = [ev(x, .5, group=(1,)) for x in (10, 50, 52)]
        for e, tick in zip(notes, (0, Q//3, Q//3)):
            e.on, e.duration, e.group = tick, Q//3, 1
        self.assertFalse(beam_sums.proposals(notes, Q, Q, (0,)))
        notes[-1].x = 90
        self.assertTrue(beam_sums.proposals(notes, Q, Q, (0,)))

    def test_aligned_second_beat_survives_a_false_dot(self):
        bass, later, top = ev(10, 1, staff=1), ev(110, 3, staff=1), ev(112, 1)
        later.on = top.on = Q
        self.assertFalse(beam_sums.proposals([bass, later, top], 3*Q, Q))
        self.assertTrue(beam_sums.proposals([later, top], 3*Q, Q))

    def test_handoff_in_either_direction(self):
        for side in (0, 1):
            line = [ev(x*30, .5, staff=s ^ side) for x, s in enumerate((1, 1, 1, 0, 0, 1))]
            outer = [ev(1, 1, staff=side), ev(165, .25, staff=side)]
            places = beam_sums.interlocked(outer+line, 2*Q)
            self.assertEqual([t for _, t, tri in places if tri], [k*Q//3 for k in range(6)])
            self.assertEqual(places[-1][1], 7*Q//4)
            doubled = ev(32, .5, staff=1 ^ side)
            full = beam_sums.interlocked(outer+line+[doubled], 2*Q)
            self.assertEqual([tick for e, tick, _ in full if e is doubled], [Q//3])
            self.assertFalse(beam_sums.interlocked(outer+line[:-1], 2*Q))
            line[2].staff = side
            self.assertFalse(beam_sums.interlocked(outer+line, 2*Q))


class Heights(unittest.TestCase):
    def test_column_is_at_least_a_third(self):
        low, high = head(100, 7), head(101, 8, y=200-9*SP/2)
        high.y += 1.                                              # a little off its line, so it is the one to move
        heights.stacked(high, [low, high], page())
        self.assertEqual(high.pos, 9)

    def second(self, xs, kinds=('16th', '16th'), stems=('down', 'down')):
        """A head two steps up by its reading, one step up by its ink."""
        a, b = head(xs[0], 6, kinds[0], stems[0]), head(xs[1], 8, kinds[1], stems[1], y=200-7*SP/2)
        heights.stacked(b, [a, b], page())
        return b.pos

    def test_second_has_its_lower_head_on_the_left(self):
        self.assertEqual(self.second((100, 124)), 7)
        self.assertEqual(self.second((124, 100)), 8)              # two notes one after the other

    def test_two_voices_may_cross(self):
        self.assertEqual(self.second((124, 100), stems=('down', 'up')), 7)
        self.assertEqual(self.second((124, 100), kinds=('quarter', 'half')), 7)

    def test_neighbours_settle_a_ledger_head(self):
        row = [head(100+30*k, 7) for k in range(5)]
        row[2].pos = 8
        heights.level(row, page())
        self.assertEqual([h.pos for h in row], [7]*5)

    def test_common_drift_moves_nothing(self):
        row = [head(100+30*k, 7) for k in range(5)]
        heights.level(row, page(.7))
        self.assertEqual([h.pos for h in row], [7]*5)

    def test_two_neighbours_settle_it_only_from_both_sides(self):
        def moved(xs, drift=0.):
            row = [head(x, 7) for x in xs]
            row[1].pos = 8
            row[2].y += drift
            heights.level(row, page())
            return row[1].pos
        self.assertEqual(moved((100, 130, 160)), 7)
        self.assertEqual(moved((100, 190, 130)), 8)               # both on its left
        self.assertEqual(moved((100, 130, 160), 2.7), 7)          # K. 265, Breitkopf 69
        self.assertEqual(moved((100, 130, 160), 3.5), 8)           # they do not agree


class CutStaff(unittest.TestCase):
    """The last line of the singer's staff at the upper edge of a picture of the piano part."""
    def kept(self, pos, line=None, ledger=1., top=40):
        m = np.full((420, 900), 255, np.uint8)
        for k in range(5):
            m[top+119+20*k:top+122+20*k] = 0                      # the staff, its upper line at y = 120
        if line:
            m[top+160-10*line-1:top+160-10*line+2, 20:880] = 0
        s = NS(space=SP, x0=0., x1=900., at=lambda x: (top+160., SP), y=lambda x, p: top+160-p*SP/2, pos=lambda x, y: (top+160-y)/(SP/2)-.09)
        h = NS(**{**vars(head(450, pos, y=top+160-pos*SP/2)), 'ledger': ledger, 'others': []})
        p = NS(systems=[NS(staves=[s, s])], heads=[h])
        return len(heights.refine(layout.Ink(m), p).heads)

    def test_a_head_of_the_cut_staff_goes(self):
        self.assertEqual(self.kept(14, line=15, top=0), 0)
        self.assertEqual(self.kept(13, line=17, ledger=.6, top=20), 0)

    def test_a_high_note_of_this_staff_stays(self):
        self.assertEqual(self.kept(13, line=17, ledger=.85, top=20), 1)
        self.assertEqual(self.kept(13, top=0), 1)                 # no such line
        self.assertEqual(self.kept(10, line=15, top=0), 1)        # a full ladder leads to it
        self.assertEqual(self.kept(14, line=15, top=100), 1)      # not at the edge


class WavyLine(unittest.TestCase):
    """A long roll between the staves has the height and the place of a bar line, and only its edges tell them apart."""
    def strip(self, path, width=6, tall=130):
        m = np.zeros((tall, 24), np.uint8)
        for y in range(tall):
            a = int(round(12+path(y)-width/2)); m[y, a:a+width] = 1
        return m

    def test_a_wave(self):
        self.assertTrue(clockread.wavy(self.strip(lambda y: 2.4*np.sin(2*np.pi*y/20)), SP))

    def test_bar_lines(self):
        rough = np.random.default_rng(3).normal(0, 1.2, 130)
        for path in (lambda y: 0, lambda y: y/30, lambda y: 4*(y/130-.5)**2*3, lambda y: rough[y]):
            self.assertFalse(clockread.wavy(self.strip(path), SP))

    def test_a_short_piece_says_nothing(self):
        self.assertFalse(clockread.wavy(self.strip(lambda y: 2.4*np.sin(2*np.pi*y/20), tall=30), SP))


class CloseNotes(unittest.TestCase):
    """Heads are given as (x, position, sign) on two staves. Position p is step p above C and stands at y = -10 p."""
    def owned(self, *staves):
        out = []
        for notes in staves:
            hs = [NS(x=float(x), y=-10.*p, pos=p, step=p, w=24., bar=0, grace=False, printed=a) for x, p, a in notes]
            out.append((NS(space=SP), hs, []))
        return out

    def second(self, y, keys=-5, other=()):
        """Which of D and E, side by side, has the natural whose middle is at this position."""
        owned = self.owned([(100, 1, 0), (121, 2, None)], other)
        sign = (0, 60., -10.*y, 75., .9)
        owned[0][2].append((0., 0, -.9, 0, sign[1], sign[2]))
        pitch.seconds(owned, [(0., keys)], [sign])
        return 'D' if owned[0][1][0].printed == 0 else 'E'

    def test_height_decides(self):
        self.assertEqual(self.second(1.1), 'D')
        self.assertEqual(self.second(1.7), 'E')

    def test_between_them_the_other_hand_decides(self):
        self.assertEqual(self.second(1.45), 'D')
        self.assertEqual(self.second(1.45, other=[(100, -5, 0)]), 'E')   # an E natural below

    def test_between_them_a_sign_that_changes_something_is_likelier(self):
        self.assertEqual(self.second(1.45, keys=-3), 'E')             # no D flat in this key

    def test_a_hair_of_height_alone_decides_nothing(self):
        self.assertEqual(self.second(1.55), 'D')

    def trace(self, mate):
        owned = self.owned([(100, 1, None)], [(60, -6, mate)])
        pitch.traces(owned, [(-1, 60., -10., 75., .15)])
        return owned[0][1][0].printed

    def test_half_a_sign_needs_its_octave(self):
        self.assertEqual(self.trace(-1), -1)
        self.assertIsNone(self.trace(None))
        self.assertIsNone(self.trace(0))


class TiltedPage(unittest.TestCase):
    """A piano system whose lines fall by 1 in 16, with its bar lines square to them, as the detector outlines it."""
    LEAN = 1/16

    def page(self, gap=()):
        m, d = np.full((700, 1700), 255, np.uint8), []
        at = lambda x, y: (int(round(x-self.LEAN*y)), int(round(y+self.LEAN*x)))
        for top in (160, 400):
            for k in range(5):
                cv2.line(m, at(100, top+20*k), at(1500, top+20*k), 0, 3)
        bars = [100, 800, 1500]
        for x in bars:
            cv2.line(m, at(x, 160), at(x, 480), 0, 4)
            for top in (160, 400):
                (a, b), (c, e) = at(x, top), at(x, top+80)
                d.append(dict(cls='barLine_single', conf=.99, xyxy=[min(a, c)-3, b, max(a, c)+3, e]))
        for x, z in zip(bars, bars[1:]):
            for top in (160, 400):
                d.append(dict(cls='measure', conf=1., xyxy=[at(x, top+80)[0], at(x, top)[1], at(z, top)[0], at(z, top+80)[1]]))
        return m, d

    def test_the_whole_line_is_read(self):
        ink, systems = layout.layout(*self.page())
        self.assertEqual([len(y.staves) for y in systems], [2])
        for s in systems[0].staves:
            self.assertAlmostEqual(s.space, 20, delta=1)
            self.assertLess(s.x0, 120)
            self.assertGreater(s.x1, 1440)

    def test_a_leaning_bar_line_is_one_line(self):
        ink, systems = layout.layout(*self.page())
        self.assertEqual(len(systems[0].bars), 3)
        self.assertAlmostEqual(systems[0].bars[1], 800-self.LEAN*320, delta=12)


class LedgerLines(unittest.TestCase):
    """Heads above a staff whose ledger lines stand further apart than its own lines, as old plates have them."""
    def counted(self, lines, y, short=False, side=1, beside=None):
        m = np.full((420, 400), 255, np.uint8)
        for k in range(5):
            m[159+20*k:162+20*k] = 0                              # the staff, its outer line at y = 160
        for n, k in enumerate(lines):
            right = 206 if short and n == len(lines)-1 else 222
            m[int(160-k)-1:int(160-k)+2, 178:right] = 0
        cv2.ellipse(m, (200, int(160-y)), (12, 9), 0, 0, 360, 0, -1)
        if beside is not None:
            cv2.ellipse(m, (224, 160-beside), (12, 9), 0, 0, 360, 0, -1)
        if side < 0:
            m = np.roll(m[::-1], -19, 0)                          # row 419-v goes to row 400-v, the same staff upside down
        s = NS(space=SP, at=lambda x: (200., SP), y=lambda x, pos: 200-pos*SP/2)
        h = NS(x=200., y=160.-y if side > 0 else 240.+y, w=24., h=18., pos=0)
        return heights.counted(layout.Ink(m), s, h, side)

    def test_a_first_line_close_to_the_staff(self):
        self.assertEqual(self.counted((13,), 23), 7)
        self.assertIsNone(self.counted((13,), 19))                # the edge of a head on the staff looks the same

    def test_lines_are_counted_and_not_measured(self):
        wide = (24, 48, 72, 96)                                   # the fourth stands where a fifth would
        self.assertEqual(self.counted(wide, 96), 12)
        self.assertEqual(self.counted(wide, 109), 13)
        self.assertEqual(self.counted(wide, 109, side=-1), -13)
        self.assertEqual(self.counted((20, 40, 60, 80), 80), 12)

    def test_last_line_may_be_cut_short_on_one_side(self):
        self.assertEqual(self.counted((24, 48, 72), 85, short=True), 11)

    def test_a_line_that_cannot_be_seen_leaves_it_open(self):
        self.assertIsNone(self.counted((24, 72, 96), 96))
        self.assertIsNone(self.counted((), 60))
        self.assertIsNone(self.counted((20, 40), 66))             # too far from the last line

    def test_a_head_beside_it_is_no_line(self):
        """A second on one stem: the other head hides one end of the line, and is none itself."""
        self.assertEqual(self.counted((24,), 24, beside=12), 6)
        self.assertIsNone(self.counted((24,), 24, short=True, beside=12))

    def test_counting_gives_way_where_a_column_cannot_hold_it(self):
        low, high = head(100, 7), head(101, 6)
        for h, was in ((low, 7), (high, 5)):
            h.sure, h.before = True, was
        heights.doubt([low, high], page())
        self.assertEqual((low.pos, high.pos, low.sure, high.sure), (7, 5, False, False))

    def test_a_counted_head_is_not_moved_by_its_neighbours(self):
        row = [head(100+30*k, 7) for k in range(5)]
        row[2].pos, row[2].sure = 8, True
        heights.level(row, page())
        self.assertEqual([h.pos for h in row], [7, 7, 8, 7, 7])


class Signs(unittest.TestCase):
    def test_fingering_is_no_sharp(self):
        d = lambda cls, w, h, conf=.9: dict(cls='accid_'+cls, xyxy=(0, 0, w, h), conf=conf)
        self.assertTrue(pitch.digit(d('sharp', 20, 26), SP))
        self.assertFalse(pitch.digit(d('sharp', 19, 53), SP))
        self.assertTrue(pitch.digit(d('dsharp', 18, 28, .5), SP))
        self.assertFalse(pitch.digit(d('dsharp', 20, 20, .5), SP))


class KeyChanges(unittest.TestCase):
    """A change of key inside a line, read by the signature of the line after it."""
    def change(self, seen, conf, after, sure=.99, x=800):
        def line(*signs):
            s = NS(space=SP, x0=0., x1=1600., row=0, at=lambda x: (200., SP), pos=lambda x, y: (200-y)/(SP/2), mid=lambda: 200.)
            return NS(systems=[NS(staves=[s], ossia=[], bars=[0, 800, 1600])],
                      dets=[dict(cls=c, conf=v, votes={c: v}, xyxy=[a-30, 160, a+30, 240]) for c, v, a in signs])
        pages = [line(('keySig_4s', .99, 90), (seen, conf, x)), line((after, sure, 90))]
        clockread.announced(pages)
        return pages[0].dets[1]['cls']

    def test_a_doubtful_change_is_what_the_next_line_repeats(self):
        self.assertEqual(self.change('keySig_3s', .6, 'keySig_1s'), 'keySig_1s')

    def test_it_stays_where_nothing_speaks_against_it(self):
        self.assertEqual(self.change('keySig_3s', .97, 'keySig_1s'), 'keySig_3s')             # a certain one
        self.assertEqual(self.change('keySig_3s', .6, 'keySig_1s', sure=.5), 'keySig_3s')     # the next line is no surer
        self.assertEqual(self.change('keySig_3s', .6, 'keySig_1s', x=100), 'keySig_3s')       # no change, but the line's own


class DoubleFlats(unittest.TestCase):
    def test_a_large_flat_is_not_two(self):
        def read(w, h, votes=('accid_flat',)):
            d = dict(cls='accid_flat', conf=.9, xyxy=[100, 100, 100+w, 100+h], votes={v: .5 for v in votes}, attrs={})
            return [a[0] for a in pitch.accidentals([d], SP)]
        self.assertEqual(read(29, 58), [-1])
        self.assertEqual(read(30, 44), [-2])
        self.assertEqual(read(29, 58, ('accid_flat', 'accid_dflat')), [-2])


class Octaves(unittest.TestCase):
    def echo(self, steps, printed, lines=('a', 'a'), xs=(100, 100), earlier=()):
        hs = [head(x, 0, line=l) for x, l in zip(xs, lines)]+[head(40, 0, line='b') for _ in earlier]
        for h, step, p in zip(hs, [*steps, *(s for s, _ in earlier)], [*printed, *(p for _, p in earlier)]):
            h.step, h.printed = step, p
        pitch.octaves(hs, SP)
        return getattr(hs[1], 'echo', None)

    def test_one_sign_serves_both_notes_of_an_octave(self):
        self.assertEqual(self.echo((28, 35), (1, None)), 1)
        self.assertEqual(self.echo((28, 42), (-1, None)), -1)

    def test_it_serves_no_other_note(self):
        self.assertIsNone(self.echo((28, 34), (1, None)))                       # a seventh
        self.assertIsNone(self.echo((28, 35), (1, None), lines=('a', 'c')))     # two chords
        self.assertIsNone(self.echo((28, 35), (1, None), xs=(100, 140)))        # one after the other
        self.assertIsNone(self.echo((28, 35), (None, None)))

    def test_a_sign_of_its_own_comes_first(self):
        self.assertIsNone(self.echo((28, 35), (1, 0)))
        self.assertIsNone(self.echo((28, 35), (1, None), earlier=[(35, 0)]))

    def test_one_note_of_a_repeated_chord_moves_on(self):
        before, same = [(28, None), (32, None), (35, None)], dict(lines='aaa', xs=(100, 100, 100))
        self.assertIsNone(self.echo((28, 35, 32), (1, None, None), earlier=before, **same))
        self.assertEqual(self.echo((28, 35, 32), (1, None, None), earlier=before[:2], **same), 1)
        self.assertEqual(self.echo((28, 35), (1, None), earlier=before), 1)     # bare octaves move together


class Stems(unittest.TestCase):
    def groups(self, *notes):
        line = NS(way=-1, beam=3, x=112.)
        hs = [head(x, pos, line=line) for x, pos in notes]
        return sorted(sorted(h.x for h in g) for g in clock.stems(hs, SP))

    def test_quick_notes_side_by_side(self):
        self.assertEqual(self.groups((100, 5), (124, 4)), [[100], [124]])

    def test_real_second_stays_together(self):
        self.assertEqual(self.groups((100, 4), (124, 5)), [[100, 124]])

    def test_too_wide_for_a_second(self):
        self.assertEqual(self.groups((97, 4), (125, 5)), [[97], [125]])

    def parted(self, *notes, **more):
        """What a second look offers for these heads on one stroke below them, and the groups it makes of each."""
        line = NS(way=-1, beam=3, x=notes[0][0]-12.)
        heads = [head(x, pos, line=line) for x, pos in notes]
        for h in heads:
            h.box, h.others = (h.x-12, h.y-10, h.x+12, h.y+10), []
            vars(h).update(more)
        return [sorted(sorted(h.x for h in g) for g in clock.stems(hs, SP))
                for kind, _, _, hs, _ in second_look.alternatives([], heads, [], [], [], 2*Q, SP, set()) if kind == 'part']

    def test_second_look_parts_two_quick_notes(self):
        self.assertEqual(self.parted((124, 4), (98, 5)), [[[98], [124]]])

    def test_second_look_keeps_a_real_second(self):
        self.assertEqual(self.parted((124, 4), (102, 5)), [])     # no wider than a second's two heads
        self.assertEqual(self.parted((124, 4), (98, 6)), [])      # a third
        self.assertEqual(self.parted((124, 4), (98, 5), (124, 2)), [])
        self.assertEqual(self.parted((124, 4), (98, 5), kind='quarter'), [])


class Curves(unittest.TestCase):
    def test_slur_to_a_note_between(self):
        def n(x, at, end):
            return NS(head=NS(x=x), event=NS(staff=0, stem=1), bar=0, at=at, end=end)
        a, mid, z = n(100, 0., .5), n(200, .5, 1.), n(300, 1., 1.5)
        self.assertTrue(curves.skips(a, z, [a, mid, z], 210))
        self.assertFalse(curves.skips(a, z, [a, mid, z], 290))


class Beams(unittest.TestCase):
    def correct(self, events, beats=2, **k):
        C = dict(clock.COST, blank=.8)
        cost = clockread.settle(events, beats*Q, SP, C)
        import theory_repair as R
        return beam_sums.correct(events, beats*Q, SP, C, cost, Q, clockread.settle, R.snapshot, R.restore, **k)[1]

    def decoded(self, *notes, group=1):
        out = []
        for x, value, on, length in notes:
            e = ev(x, value, group=(group,))
            e.on, e.duration, e.group, e.ratio, e.skipped = round(on*Q), round(length*Q), group, 'none', False
            out.append(e)
        return out

    def test_missing_dot(self):
        g = self.decoded((100, .5, 0, .5), (190, .125, .5, .125), (225, .125, .75, .125))
        (what, places), = beam_sums.proposals(g, 2*Q, Q)
        self.assertEqual(what, 'dot missed under the beam')
        self.assertEqual([t/Q for _, t, _ in places], [0, .75, .875])

    def test_plausible_values_that_fill_the_beat(self):
        g = self.decoded((100, {.75: .74, .375: .25}, 0, .375), (160, {.25: .42, .125: .58}, .375, .125))
        self.assertEqual(beam_sums.filled(g, Q), ([0, round(.75*Q)], [round(.75*Q), round(.25*Q)]))

    def test_rest_in_the_beat_needs_no_filling(self):
        g = self.decoded((130, .25, .25, .25), (160, {.5: .6, .75: .4}, .75, .5))
        pause = Event(100, 0, [], {round(.25*Q): 1.}, {'none': 1.})
        pause.on, pause.duration, pause.group, pause.ratio, pause.skipped = 0, round(.25*Q), -1, 'none', False
        self.assertTrue(beam_sums.proposals(g, 2*Q, Q))
        self.assertEqual(beam_sums.proposals([pause, *g], 2*Q, Q), [])

    def test_beat_already_taken(self):
        a = self.decoded((100, .75, 0, .75), (160, .25, .75, .25))
        b = self.decoded((200, .75, .5, .75), (260, .25, 1.5, .25), group=2)
        places = [p for w, p in beam_sums.proposals(a+b, 2*Q, Q) if w == 'dot missed under the beam']
        self.assertEqual([[t/Q for _, t, _ in p] for p in places], [[1, 1.75]])

    def test_beams_of_two_staves(self):
        up = self.decoded((100, .5, 0, .5), (200, .5, .5, .5))
        low = self.decoded((100, .25, 0, .25), (200, .25, .5, .25))
        for e in low:
            e.staff, e.stem = 1, -1
        self.assertEqual([len(g) for g in beam_sums.runs(up+low)], [2, 2])

    def test_sound_bar_is_left_alone(self):
        bar = [ev(100+50*k, .5, group=(k//2,)) for k in range(4)]
        self.assertEqual(self.correct(bar), [])

    def rest(self, x, value, on):
        r = Event(x, 0, [], {round(value*Q): 1.}, {'none': 1.})
        r.on, r.duration, r.group, r.ratio, r.skipped = round(on*Q), round(value*Q), -1, 'none', False
        return r

    def places(self, events, kind, beats=2):
        return [[(t/Q, v/Q) for _, t, v in p] for w, p in beam_sums.proposals(events, beats*Q, Q) if w == kind]

    def test_dot_needs_a_trace(self):
        short = [(190, {.062: .9, .125: .1}, .5, .062), (225, {.062: .9, .125: .1}, .6, .062)]
        lines = [NS(left=0, right=1), NS(left=1, right=3), NS(left=3, right=0)]
        for trace, want in ((.1, [0, .75, .875]), (0., None)):
            g = self.decoded((100, {.5: 1-trace, .75: trace}, 0, .5), *short)
            for e, line in zip(g, lines):
                e.heads[0].line = line
            found = beam_sums.inferred(g, Q)
            self.assertEqual(found and [t/Q for t in found[0]], want)

    def test_values_that_fill_the_bar(self):
        low = self.decoded((140, 1., .25, 1.), (200, 1., 1, 1.), group=-1)
        self.assertEqual(self.places(low, 'values that fill the bar'), [[(0, 1), (1, 1)]])

    def test_notes_struck_together_do_not_fill_the_bar(self):
        low = self.decoded((100, 1., 0, 1.), (118, 1., 0, 1.), group=-1)
        self.assertEqual(self.places(low, 'values that fill the bar'), [])

    def test_triplets_without_a_number_do_not_fill_the_bar(self):
        low = self.decoded(*((100+30*k, .5, k/3, 1/3) for k in range(4)), group=-1)
        self.assertEqual(self.places(low, 'values that fill the bar'), [])

    def test_rest_read_too_long(self):
        g = self.decoded((130, .25, .5, .25), (160, .25, .75, .25), (190, .25, 1, .25))
        want = [[(0, .25), (.25, .25), (.5, .25), (.75, .25)]]
        self.assertEqual(self.places([self.rest(100, .5, 0), *g], 'a rest read too long'), want)
        self.assertEqual(self.places([self.rest(100, .5, .5), *g], 'a rest read too long'), [])

    def test_two_dotted_pairs_fill_the_bar(self):
        a = self.decoded((100, .75, 0, .5), (160, .25, .5, .25))
        b = self.decoded((200, .75, .75, .75), (260, .25, 1.5, .25), group=2)
        self.assertEqual(self.places(a+b, 'dots missed under the beams'), [[(0, .75), (.75, .25), (1, .75), (1.75, .25)]])


class Plates(unittest.TestCase):
    """Signs of old plates, drawn in ink."""
    def sheet(self, natural, signs=3, extra=0):
        import numpy as np
        g = np.full((400, 400), 230, np.uint8)
        g[160:241:20] = 60
        for k in range(signs):
            x, y = 100+18*k, 150+(k % 2)*20
            g[y:y+50, x:x+2] = 40
            if natural:
                g[y+18:y+68, x+10:x+12] = 40
            else:
                g[y+28:y+48, x+10:x+12] = 40
        box = [98, 150, 98+18*signs+extra, 240]
        return g, box

    def key(self, natural, conf=.5, **k):
        g, box = self.sheet(natural, **k)
        p = NS(systems=[NS(staves=[staff()])], dets=[dict(cls='keySig_3f', conf=conf, xyxy=box)], zoom=1)
        near, clockread.pitch.nearest = clockread.pitch.nearest, lambda *a: (0, 0, 0.)
        try:
            clockread.cancelled(p, lambda: g)
        finally:
            clockread.pitch.nearest = near
        return p.dets[0]['cls']

    def test_naturals_cancel_a_key(self):
        self.assertEqual(self.key(True), 'keySig_0')

    def test_flats_stay(self):
        self.assertEqual(self.key(False), 'keySig_3f')

    def test_certain_or_wide_signatures_stay(self):
        self.assertEqual(self.key(True, conf=.95), 'keySig_3f')
        self.assertEqual(self.key(True, extra=20), 'keySig_3f')

    def test_old_quarter_rest(self):
        flat, real = head(100, 2, 'quarter'), head(200, 2, 'quarter')
        flat.h, flat.conf = 13., .35
        p = NS(systems=[NS(staves=[staff()])], heads=[flat, real], reserve=[], dets=[])
        clockread.old_rests(p)
        self.assertEqual([h.x for h in p.heads], [200])
        self.assertEqual([d['cls'] for d in p.dets], ['rest_quarter'])

    def old_rest(self, height, conf=.6, twin=False):
        """Whether a low head without a stem is taken for a rest, on a page with eight certain heads."""
        g = np.full((400, 700), 240, np.uint8)
        heads = [head(60+60*k, 0, 'quarter') for k in range(8)]
        for h in heads:
            cv2.ellipse(g, (int(h.x), int(h.y)), (12, 9), -20, 0, 360, 20, -1)
        low = head(600, 0, 'quarter')
        low.h, low.conf = height, conf
        if twin:
            cv2.ellipse(g, (600, 200), (12, 9), -20, 0, 360, 20, -1)
        else:
            cv2.rectangle(g, (590, 194), (606, 204), 20, -1)
            cv2.line(g, (606, 194), (596, 240), 20, 2)
        p = NS(systems=[NS(staves=[staff()])], heads=[*heads, low], reserve=[], dets=[])
        clockread.old_rests(p, lambda: g)
        return len(p.dets) == 1

    def test_a_thicker_bar_must_also_look_unlike_a_head(self):
        self.assertTrue(self.old_rest(18.))
        self.assertFalse(self.old_rest(18., twin=True))
        self.assertFalse(self.old_rest(23.))
        self.assertFalse(self.old_rest(18., conf=.95))



class Passages(unittest.TestCase):
    def score(self, *parts):
        """Bars of 2/4, each part (bars, notes a beat)."""
        tones, measures = [], []
        for n, division in parts:
            for _ in range(n):
                k = len(measures)
                measures.append(T.Measure(2.*k, 2., 0, (2, 4), 'plain'))
                tones += [T.Tone(2.*k+j/division, 1/division, 60+j % 5, 0, k) for j in range(2*division)]
        return tones, measures

    def test_change_of_figuration(self):
        tones, measures = self.score((16, 4), (16, 3))
        self.assertEqual(T.passages(tones, measures, [(0, 32)]), [(0, 16), (16, 32)])

    def test_one_figuration_is_one_passage(self):
        tones, measures = self.score((32, 4))
        self.assertEqual(T.passages(tones, measures, [(0, 32)]), [(0, 32)])

    def test_sections_keep_their_bounds(self):
        tones, measures = self.score((16, 4), (16, 3))
        self.assertEqual(T.passages(tones, measures, [(0, 15), (15, 32)])[0][1], 15)


class DoubtfulHalves(unittest.TestCase):
    """What is read as a half note on the stem of a proven quarter is a fingering."""
    def kept(self, conf=.5, look=.95, kind='quarter', x=100):
        stem = lambda x: NS(x=x, top=200., low=270.)
        half, other = head(110, -2, 'half', line=stem(100)), head(110, 1, kind, line=stem(x))
        half.conf, other.look = conf, look
        p = NS(heads=[half, other])
        out = clockread.unlike(p, [other])
        self.assertEqual(len(out)+len(p.heads), 2)
        return half in p.heads

    def test_one_stem_holds_one_kind(self):
        self.assertFalse(self.kept())

    def test_it_stays_without_proof(self):
        self.assertTrue(self.kept(conf=.9))
        self.assertTrue(self.kept(look=.75))
        self.assertTrue(self.kept(kind='half'))
        self.assertTrue(self.kept(x=130))                            # another stem


class NoTie(unittest.TestCase):
    def test_the_arc_of_a_fermata_is_no_curve(self):
        self.assertTrue(curves.same([2079, 2226, 2130, 2254], [2077, 2226, 2130, 2255]))
        self.assertFalse(curves.same([2079, 2226, 2230, 2254], [2077, 2226, 2130, 2255]))
        self.assertFalse(curves.same([0, 0, 10, 10], [20, 0, 30, 10]))

    def test_a_note_printed_between_two_others_is_passed(self):
        held = lambda x, beams: NS(head=NS(x=x), event=NS(beams=frozenset(beams)))
        a, mid, z = held(100, {1}), held(150, {1}), held(190, {1})
        self.assertTrue(curves.passed(a, z, [a, mid, z], SP))
        self.assertFalse(curves.passed(a, z, [a, held(150, {2}), z], SP))      # another voice
        self.assertFalse(curves.passed(a, z, [a, held(185, {1}), z], SP))      # struck with the second note

if __name__ == '__main__':
    unittest.main()
