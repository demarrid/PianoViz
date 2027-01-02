"""Missed heads and signs found as copies, on pages drawn with the game's music font. No model, no scan, no edition.
python test_twins.py"""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
from unittest.mock import patch
import unittest
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import clockread, evidence, heights, layout, twins
from pitch import Page, heads
from stemlines import attach

SP = 20
FONT = ImageFont.truetype(str(Path(__file__).resolve().parents[3]/'Content/Fonts/Bravura.otf'), 4*SP)
HEAD, SHARP, NATURAL, FLAT, CROSS, TWO = '\ue0a4', '\ue262', '\ue261', '\ue260', '\ue263', '\ued12'
TOPS = (120, 320, 620, 820)                          # the top lines of four staves, two systems


class Sheet:
    """Two piano lines of beamed eighths. Everything is drawn, and detected unless it is asked to be missed."""
    def __init__(self):
        self.im = Image.new('L', (1700, 1000), 245)
        self.d = ImageDraw.Draw(self.im)
        self.dets = []
        for t in TOPS:
            for k in range(5):
                self.d.line((60, t+k*SP, 1640, t+k*SP), fill=40, width=2)
        for t in TOPS[::2]:
            for x in (60, 850, 1640):
                self.d.line((x, t, x, t+200+4*SP), fill=30, width=3)
                for r in (t, t+200):
                    self.dets.append(dict(cls='barLine_single', conf=.95, xyxy=[x-3, r, x+3, r+4*SP]))
            for r in (t, t+200):
                for a, b in ((60, 850), (850, 1640)):
                    self.dets.append(dict(cls='measure', conf=.95, xyxy=[a, r, b, r+4*SP]))

    def y(self, staff, pos):
        return TOPS[staff]+2*SP-pos*SP/2

    def glyph(self, x, y, code):
        """Draw a symbol with its middle here and return its box."""
        l, t, r, b = self.d.textbbox((0, 0), code, font=FONT, anchor='ls')
        at = round(x-(l+r)/2), round(y-(t+b)/2)
        self.d.text(at, code, font=FONT, fill=20, anchor='ls')
        return [at[0]+l, at[1]+t, at[0]+r, at[1]+b]

    def head(self, staff, x, pos, seen=True, kind='eighth', conf=.97):
        box = self.glyph(x, self.y(staff, pos), HEAD)
        if seen:
            self.dets.append(dict(cls='note_'+kind, conf=conf, xyxy=box, attrs=dict(stem_dir='up')))
        return box

    def sign(self, staff, x, pos, code=SHARP, name='sharp', seen=True, conf=.98):
        box = self.glyph(x, self.y(staff, pos), code)
        if seen:
            self.dets.append(dict(cls='accid_'+name, conf=conf, xyxy=box, attrs={}))
        return box

    def pair(self, staff, x, low, high, missing=(), kind='eighth'):
        """Two chords under one beam, stems up. Missing ones are (chord, pos)."""
        tip = self.y(staff, max(low+high))-3.5*SP
        for k, chord in enumerate((low, high)):
            at = x+k*3*SP
            for pos in chord:
                self.head(staff, at, pos, (k, pos) not in missing, kind)
            right = at+.57*SP
            self.d.line((right, self.y(staff, min(chord)), right, tip), fill=20, width=3)
        self.d.rectangle((x+.57*SP, tip, x+3.57*SP, tip+.5*SP), fill=20)

    def rows(self, missing=()):
        """Twenty-four certain heads, each staff with some on lines and some in spaces."""
        for staff in range(4):
            for k, (a, b) in enumerate(((-2, 0), (1, -1), (-3, 2))):
                self.pair(staff, 150+220*k, (a,), (b,), [(c, p) for s, n, c, p in missing if (s, n) == (staff, k)])

    def gray(self):
        return np.array(self.im)

    def layout(self):
        return layout.layout(self.gray(), self.dets, True)

    def missed(self):
        ink, systems = self.layout()
        return twins.missed_heads(self.gray(), ink.m, systems, self.dets)

    def page(self):
        """The page as clockread.page_of has it when it looks for signs."""
        ink, systems = self.layout()
        page = Page(systems, heads(ink, systems, self.dets, floor=.2), [], self.dets, ink.w, ink.h)
        return attach(ink.m, heights.refine(ink, page), self.gray())


def centre(d):
    return [round(v) for v in twins.middle(d)]


class Heads(unittest.TestCase):
    def near(self, d, x, y):
        a, b = twins.middle(d)
        self.assertLess(max(abs(a-x), abs(b-y)), .2*SP)

    def test_certain_page_needs_nothing(self):
        s = Sheet()
        s.rows()
        self.assertEqual(s.missed(), [])

    def test_head_on_a_stem_comes_back(self):
        s = Sheet()
        s.rows()
        s.pair(0, 950, (0,), (-2,), [(1, -2)])
        found = s.missed()
        self.assertEqual(len(found), 1)
        self.near(found[0], 950+3*SP, s.y(0, -2))
        self.assertEqual((found[0]['cls'], found[0]['attrs']['stem_dir']), ('note_eighth', 'up'))

    def test_chord_note_takes_the_value_of_its_stem(self):
        s = Sheet()
        s.rows()
        s.pair(2, 950, (-2,), (0,))                  # another value in the same column, a system away
        s.pair(0, 950, (-3, -1), (-2,), [(0, -1)], kind='16th')
        found = s.missed()
        self.assertEqual(len(found), 1)
        self.near(found[0], 950, s.y(0, -1))
        self.assertEqual(found[0]['cls'], 'note_16th')

    def test_blot_without_a_stem_is_no_head(self):
        s = Sheet()
        s.rows()
        s.head(0, 1000, 0, seen=False)
        self.assertEqual(s.missed(), [])

    def test_foot_of_a_repeat_line_is_no_head(self):
        # The music font's heads are rounder than an old plate's, so less likeness is asked here.
        for width, gap in ((.9, .3), (.9, .4), (1.05, .3)):
            s = Sheet()
            s.rows()
            for r in (TOPS[0], TOPS[1]):             # K. 265, Breitkopf page 2: a thick line, then a thin one
                s.d.rectangle((1000, r, 1000+width*SP, r+4*SP), fill=20)
                s.d.line((1000+(width+gap)*SP, r, 1000+(width+gap)*SP, r+4*SP), fill=20, width=3)
            with patch.object(twins, 'HEAD', .62):
                self.assertEqual(s.missed(), [], (width, gap))

    def test_known_symbol_is_not_read_twice(self):
        s = Sheet()
        s.rows()
        s.pair(0, 950, (0,), (-2,), [(1, -2)])
        x, y = 950+3*SP, s.y(0, -2)
        s.dets.append(dict(cls='rest_quarter', conf=.8, xyxy=[x-SP, y-SP, x+SP, y+SP]))
        self.assertEqual(s.missed(), [])

    def test_few_certain_heads_prove_nothing(self):
        s = Sheet()
        for staff in range(2):
            s.pair(staff, 150, (-2,), (0,))
        s.pair(0, 950, (0,), (-2,), [(1, -2)])
        self.assertEqual(s.missed(), [])

    def test_hook_at_the_end_of_a_stem(self):
        stem = NS(x=100., top=100., low=180.)
        self.assertFalse(twins.holds(stem, 112., 105., [(88., 180.)], SP))         # its head stands at the other end
        self.assertTrue(twins.holds(stem, 88., 160., [(88., 180.)], SP))           # a third above that head
        self.assertTrue(twins.holds(stem, 88., 178., [], SP))


class VouchedHeads(unittest.TestCase):
    """Heads the detector saw at one scale only, or with a far too wide box."""
    def read(self, change):
        s = Sheet()
        s.rows()
        change(s)
        with TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            cv2.imwrite(str(tmp/'001.png'), s.gray())
            cache = tmp/'evidence/drawn/001.pkl'
            evidence.save(cache, dict(shape=s.gray().shape, dets=s.dets, tokens=[]))
            with patch.object(clockread, 'GEOMETRY', tmp/'pages'), patch.object(clockread, 'CACHE', tmp/'evidence'):
                page, _, _ = clockread.page_of(tmp/'001.png', cache)
        return page, s

    def doubt(self, s, conf=.15, wide=1.):
        """Make the detector doubt one plain head, and return its place."""
        d = next(d for d in s.dets if d['cls'].startswith('note_'))
        x, y = centre(d)
        w, h = (d['xyxy'][2]-d['xyxy'][0])*wide/2, (d['xyxy'][3]-d['xyxy'][1])*(1+(wide-1)/2)/2
        d.update(conf=conf, xyxy=[x-w, y-h, x+w, y+h], votes={d['cls']: conf})
        self.at = x, y

    def there(self, page):
        return sum(abs(h.x-self.at[0]) < .5*SP and abs(h.y-self.at[1]) < .3*SP for h in page.heads)

    def test_a_plain_head_counts_whatever_the_detector_thinks(self):
        for conf, wide in ((.15, 1.), (.15, 1.7), (.25, 1.7)):
            self.assertEqual(self.there(self.read(lambda s: self.doubt(s, conf, wide))[0]), 1, (conf, wide))

    def test_doubt_about_bare_paper_stays(self):
        def blank(s):
            x, y = 760, s.y(0, 0)
            new = dict(next(d for d in s.dets if d['cls'].startswith('note_')))
            new.update(conf=.15, xyxy=[x-12, y-10, x+12, y+10], votes={new['cls']: .15})
            s.dets.append(new)
            self.at = x, y
        page, _ = self.read(blank)
        self.assertEqual(self.there(page), 0)


class ScreenedLedgerHeads(unittest.TestCase):
    def fixture(self, foreign_count=2, ledger=True, confidence=.9, shift=0):
        s = Sheet()
        _, systems = s.layout()  # the real systems, before the long beam strokes
        x = 500
        s.head(0, x, -4, kind='32nd', conf=.97)
        s.head(0, x+shift, -9, kind='32nd', conf=confidence)
        s.d.line((x+.55*SP,s.y(0, -9),x+.55*SP,s.y(0, 4)), fill=20, width=3)
        for k in range(foreign_count):
            y = s.y(0,-6-2*k)
            for left,right in ((60,440),(560,1640)):
                s.d.line((left,y,right,y),fill=20,width=4)
        if ledger:
            for pos in (-6,-8):
                y=s.y(0,pos)
                s.d.line((x-17,y,x+17,y),fill=20,width=2)
        for d in s.dets:
            if d['cls'].startswith('note_'):
                d['votes']={d['cls']:1.}
        ink=layout.Ink(s.gray())
        page=Page(systems, heads(ink, systems, s.dets, floor=.2), [], s.dets, ink.w, ink.h)
        page=attach(ink.m, heights.refine(ink,page), s.gray())
        page.reserve=[]
        return s,page

    def test_beam_screened_head_rejoins_its_stem(self):
        s,page=self.fixture()
        self.assertEqual(len(page.heads),1)
        self.assertEqual(heights.restore_screened(page,s.gray),1)
        self.assertEqual(sorted(h.pos for h in page.heads),[-9,-4])
        self.assertIs(page.heads[0].line,page.heads[1].line)
        self.assertEqual(heights.restore_screened(page,s.gray),0)

    def test_no_recovery_without_credible_head_and_ledger(self):
        for args in ({'confidence':.7},{'shift':11},{'ledger':False},{'foreign_count':3}):
            s,page=self.fixture(**args)
            with self.subTest(args=args):
                self.assertEqual(heights.restore_screened(page,s.gray),0)



class Signs(unittest.TestCase):
    def sheet(self):
        s = Sheet()
        s.rows()
        for staff in range(4):
            for k, pos in ((0, -2), (2, -3)):
                s.sign(staff, 150+220*k-1.45*SP, pos)
        return s

    def found(self, s):
        return twins.missed_signs(s.gray(), s.page())

    def test_sharp_beside_its_head(self):
        s = self.sheet()
        x = 370-1.45*SP
        s.sign(1, x, 1, seen=False)
        found = self.found(s)
        self.assertEqual([d['cls'] for d in found], ['accid_sharp'])
        self.assertLess(abs(twins.middle(found[0])[0]-x), .2*SP)
        self.assertLess(abs(twins.middle(found[0])[1]-s.y(1, 1)), .2*SP)

    def test_sharp_without_a_head_is_left(self):
        s = self.sheet()
        s.sign(1, 1000, 1, seen=False)
        self.assertEqual(self.found(s), [])

    def test_only_a_natural_stands_before_another_sign(self):
        for code, name, pos, want in ((FLAT, 'flat', 2, []), (NATURAL, 'natural', 1, ['accid_natural'])):
            s = self.sheet()
            for staff in range(4):                   # enough certain signs to compare with
                for k in (0, 2):
                    s.sign(staff, 950+150*k, 0, code, name)
            s.sign(1, 370-1.3*SP, 1)
            s.sign(1, 370-2.3*SP, pos, code, name, seen=False)   # a flat's box reaches higher than its note
            self.assertEqual([d['cls'] for d in self.found(s)], want, name)

    def test_known_signs_are_not_read_twice(self):
        self.assertEqual(self.found(self.sheet()), [])

    def test_one_sign_goes_to_one_place(self):
        s = self.sheet()
        s.head(1, 370, 3)                            # a third above, both heads beside the same sign
        s.sign(1, 370-1.45*SP, 1, seen=False)
        self.assertEqual(len(self.found(s)), 1)


class WornSigns(unittest.TestCase):
    """Two hands an octave apart, and a natural of which the lower one has kept only a part."""
    def read(self, trace, mate=0, conf=.98):
        s = Sheet()
        for k in range(3):
            s.sign(0, 150+220*k-1.45*SP, 0, NATURAL, 'natural')
        x, y = 900, s.y(1, 0)
        box = s.glyph(x-1.45*SP, y, NATURAL)
        if trace < 1:                                        # worn away from the top down, or never there
            s.d.rectangle((box[0]-1, box[1]-1, box[2]+1, box[1]+(box[3]-box[1])*(1-trace)), fill=245)
            for k in range(5):
                s.d.line((box[0]-4, TOPS[1]+k*SP, box[2]+4, TOPS[1]+k*SP), fill=40, width=2)
        def h(staff, step, printed, conf=.99):
            return NS(x=float(x), y=float(s.y(staff, 0)), w=1.25*SP, system=0, staff=staff, bar=0, grace=False, conf=conf, printed=printed,
                      step=step, alter=1 if printed is None else printed)
        page = NS(heads=[h(0, 35, mate, conf), h(1, 28, None)], dets=s.dets, zoom=1, systems=[NS(staves=[NS(space=SP)]*2)])
        return [d['cls'] for d in twins.seconded(s.gray, page)]

    def test_what_is_left_of_a_sign_is_enough(self):
        self.assertEqual(self.read(1.), ['accid_natural'])
        self.assertEqual(self.read(.75), ['accid_natural'])

    def test_nothing_is_taken_over_without_a_trace(self):
        self.assertEqual(self.read(0.), [])

    def test_the_other_hand_has_to_be_sure(self):
        self.assertEqual(self.read(1., conf=.6), [])
        self.assertEqual(self.read(1., mate=None), [])


class CleanPlates(WornSigns):
    """The same on a plate that is not worn: the detector would have seen at least something of a sign."""
    def read(self, trace, mate=0, conf=.98, seen=None, old=False):
        real, asked = twins.seconded, []

        def call(gray, page):
            if seen:
                x, y = page.heads[1].x-1.45*SP-.2*SP, page.heads[1].y
                page.dets.append(dict(cls='accid_natural', conf=seen, xyxy=[x-.4*SP, y-1.4*SP, x+.4*SP, y+1.4*SP]))
            return real(gray, page, old)
        with patch.object(twins, 'seconded', call):
            return super().read(trace, mate, conf)

    def test_what_is_left_of_a_sign_is_enough(self):
        self.assertEqual(self.read(1.), [])
        self.assertEqual(self.read(.75, seen=.2), ['accid_natural'])
        self.assertEqual(self.read(.75, old=True), ['accid_natural'])

    def test_plates_are_judged_by_their_signs(self):
        pages = lambda low: [NS(dets=[dict(cls='accid_flat', conf=.4 if k < low else .98) for k in range(30)])]
        self.assertTrue(twins.worn(pages(5)))
        self.assertFalse(twins.worn(pages(2)))


class Crosses(unittest.TestCase):
    def page(self, dets, zoom=1):
        return NS(dets=dets, zoom=zoom, systems=[NS(staves=[NS(space=SP*zoom)])])

    def test_double_sharp_is_told_from_fingerings(self):
        s = Sheet()
        for x, y in ((1000, 560), (1000, s.y(0, 0)), (1000, s.y(1, 1))):           # on paper, on a line, in a space
            s = Sheet()
            box = s.glyph(x, y, CROSS)
            self.assertGreater(twins.crossed(s.gray(), box, SP), 0)
        for k in range(2, 6):
            box = s.glyph(1000+60*k, 560, chr(0xED10+k))
            self.assertLess(twins.crossed(s.gray(), box, SP), 0, k)
        self.assertGreater(twins.crossed(s.gray(), [1200, 540, 1220, 560], SP), 0)          # blank paper tells nothing

    def test_certain_signs_stay(self):
        s = Sheet()
        for conf, want in ((.5, 0.), (.9, 0.), (.98, .98)):
            box = s.glyph(1100, 560, TWO)
            page = self.page([dict(cls='accid_dsharp', conf=conf, xyxy=box)])
            clockread.crosses(page, s.gray)
            self.assertEqual(page.dets[0]['conf'], want)

    def test_a_wavy_line_is_no_sharp(self):
        s = Sheet()
        for w, h, conf, want in ((14, 58, .9, 0.), (14, 58, .98, .98), (19, 53, .9, .9)):       # the last is a tall sharp
            page = self.page([dict(cls='accid_sharp', conf=conf, xyxy=(100, 100, 100+w, 100+h))])
            clockread.crosses(page, s.gray)
            self.assertEqual(page.dets[0]['conf'], want)

    def test_a_small_double_sharp_read_as_a_sharp(self):
        s = Sheet()
        for x, code, want in ((1000, CROSS, 'accid_dsharp'), (1100, TWO, 'accid_sharp')):
            l, t, r, b = s.glyph(x, 560, code)
            y, reach = (t+b)/2, min(b-t, 1.1*(r-l))/2
            page = self.page([dict(cls='accid_sharp', conf=.6, xyxy=(l, y-reach, r, y+reach))])
            clockread.crosses(page, s.gray)
            self.assertEqual((page.dets[0]['cls'], page.dets[0]['conf']), (want, .6))

    def test_enlarged_page_keeps_its_scale(self):
        s = Sheet()
        box = s.glyph(1000, 560, CROSS)
        page = self.page([dict(cls='accid_dsharp', conf=.5, xyxy=[2*v for v in box])], 2)
        clockread.crosses(page, s.gray)
        self.assertEqual(page.dets[0]['conf'], .5)


class Whole(unittest.TestCase):
    def test_page_geometry_holds_both(self):
        """Through clockread.page_of, stored and read back."""
        s = Sheet()
        s.rows()
        for staff in range(4):
            for k, pos in ((0, -2), (2, -3)):
                s.sign(staff, 150+220*k-1.45*SP, pos)
        s.sign(1, 370-1.45*SP, 1, seen=False)
        s.pair(0, 950, (0,), (-2,), [(1, -2)])
        with TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            cv2.imwrite(str(tmp/'001.png'), s.gray())
            cache = tmp/'evidence/drawn/001.pkl'
            evidence.save(cache, dict(shape=s.gray().shape, dets=s.dets, tokens=[]))
            with patch.object(clockread, 'GEOMETRY', tmp/'pages'), patch.object(clockread, 'CACHE', tmp/'evidence'):
                for _ in range(2):
                    page, tokens, ends = clockread.page_of(tmp/'001.png', cache)
        self.assertEqual([len(y.staves) for y in page.systems], [2, 2])
        self.assertEqual(len(page.heads), 26)
        h = next(h for h in page.heads if abs(h.x-950-3*SP) < 5)
        self.assertEqual((h.system, h.staff, h.pos, h.line is not None), (0, 0, -2, True))
        self.assertEqual(sum(d['cls'] == 'accid_sharp' for d in page.dets), 9)


if __name__ == '__main__':
    unittest.main()
