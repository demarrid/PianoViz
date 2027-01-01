"""Synthetic beam, compound division and octave-bracket checks."""
import unittest
from types import SimpleNamespace as NS

import cv2
import numpy as np
import beam_groups as groups
import clock
import dashes
from clock import Q
from test_engraving import ev, staff, SP
from theory_repair import snapshot, restore


class Groups(unittest.TestCase):
    def test_chord_fragments_are_one_column(self):
        notes = [ev(40*k, .25, group=(0,)) for k in range(6)]
        notes[0].heads.clear()
        notes.append(ev(42, .25, group=(0,)))
        clock.beamed(notes)
        line = groups.columns(notes, 0, SP)
        self.assertEqual(len(line[1]), 2)
        self.assertEqual(groups.division(line, 1, SP), Q//4)
        self.assertIsNone(groups.division(line, 1.5, SP))
        line[3][0].heads.clear()
        self.assertIsNone(groups.division(line, 1, SP))

    def test_bad_trial_restores_every_input(self):
        e = ev(20, .25)
        def trial(*args):
            e.on, e.group, e.free, e.skipped = Q, 3, ((1,2),), True
            return 0.
        self.assertIsNone(groups.offer([(e, 0, '6/4')], [e], 1, SP, {}, 10., trial, snapshot, restore, Q//2))
        self.assertEqual((e.on,e.group,e.free,e.skipped,e.onset,e.tuplet,e.values),
                         (0,-1,(),False,None,{'none':1.},{Q//4:1.}))

    def test_nested_triplets(self):
        notes = []
        for k in range(3):
            x = 160*k
            pause = ev(x+60, .5, staff=1)
            pause.heads.clear()
            chord = ev(x, .5, staff=1)
            chord.heads.extend(ev(x, .5, 48, staff=1).heads)
            notes.extend([chord,pause,ev(x,1),ev(x+1,.5),ev(x+40,.5),ev(x+80,.5)])
        tree = groups.nested(notes,SP,2)
        self.assertEqual([tick for e,tick,r in tree if r=='9/4'], [2*k*Q//9 for k in range(9)])
        e = notes[3]
        e.tuplet = {'9/4':1.}
        self.assertIn((2*Q//9,'9/4'),[(d,r) for d,r,_,_ in clock.choices(e,clock.COST)])
        notes[0].x -= SP
        self.assertIsNone(groups.nested(notes,SP,2))

    def test_opposed_middle_needs_both_staves_and_overlapping_voices(self):
        notes = []
        for staff in (0,1):
            line = [ev(40*k, value, staff=staff, stem=-1 if k==4 else 1,
                       group=(staff*2+(k>=5),) if k in (0,1,2,5,6,7) else ())
                    for k,value in enumerate((.25,.25,.25,1,.5,.125,.125,.125,.25))]
            line[4].heads.extend(ev(160,.5,48,staff=staff).heads)
            line[-1].heads.clear()
            for e in line[:3]+line[5:8]:
                e.tuplet = {'3/2':.9,'none':.1}
            notes.extend(line)
        placements = groups.opposed_middle(notes, SP, 2)
        self.assertIsNotNone(placements)
        for staff in (0,1):
            self.assertEqual([(tick,ratio) for e,tick,ratio in placements if e.staff == staff],
                             [(k*Q//6,'3/2') for k in range(3)] +
                             [(Q//2,'none'), (Q,'none')] +
                             [(3*Q//2+k*Q//12,'3/2') for k in range(3)] + [(7*Q//4,'none')])
        notes[13].stem = 1
        self.assertIsNone(groups.opposed_middle(notes,SP,2))
        notes[13].stem = -1
        notes[0].beams = frozenset()
        self.assertIsNone(groups.opposed_middle(notes,SP,2))
        self.assertIsNone(groups.opposed_middle(notes,SP,3))

    def test_independent_nine_against_eight(self):
        a=[ev(320*k/9,.125,staff=0,group=(0,)) for k in range(9)]
        b=[ev(320*k/8,.125,staff=1,group=(1,)) for k in range(8)]
        tail=[ev(320,.5,staff=0),ev(320,.5,staff=1)]
        notes=a+b+tail
        clock.beamed(notes)
        places, group = groups.nine_over_eight(notes,SP,3)
        self.assertEqual(group,a)
        self.assertEqual([t for e,t,r in places if r=='9/8'],[Q*k//9 for k in range(9)])
        self.assertEqual([t for e,t,r in places if e in b],[Q*k//8 for k in range(8)])
        a[0].tuplet={'9/8':1.}
        self.assertIn((Q//9,'9/8'),[(d,r) for d,r,_,_ in clock.choices(a[0],clock.COST)])
        tail[-1].x += SP
        self.assertIsNone(groups.nine_over_eight(notes,SP,3))
        tail[-1].x -= SP
        a[0].beams=frozenset()
        self.assertIsNone(groups.nine_over_eight(notes,SP,3))

    def test_octave_uses_heads_not_stem(self):
        line = [[ev(x,.5)] for x in (50,80,110,140)]
        for g in line:
            g[0].heads[0].x += 8
        self.assertEqual(groups.span(line,75,147,SP),(1,2))
        self.assertEqual(groups.centre(line[2]),118)

    def test_ossia_needs_five_rules(self):
        ink = np.zeros((220,220),np.uint8)
        for i in range(4):
            ink[40+15*i:42+15*i,:] = 1
        self.assertFalse(groups.intervening_staff(ink,100,20,190,SP))
        ink[100:102,:] = 1
        self.assertTrue(groups.intervening_staff(ink,100,20,190,SP))

    def test_digit_dashes_and_hook(self):
        ink = np.zeros((220,220),np.uint8)
        for y in (52,65):
            cv2.circle(ink,(50,y),7,1,2)
        for x in (62,78,94):
            ink[45:48,x:x+10] = 1
        self.assertFalse(groups.hooked_eight(ink,staff(),60,100))
        ink[45:66,105:108] = 1
        self.assertTrue(groups.hooked_eight(ink,staff(),60,100))
        ink[:,:60] = 0
        self.assertFalse(groups.hooked_eight(ink,staff(),60,100))

    def test_dots_of_letters_are_no_octave_line(self):
        for letters in (False, True):
            ink = np.zeros((220,220),np.uint8)
            for x in (62,82,102):
                ink[45:50,x:x+6] = 1
                if letters:
                    ink[55:72,x:x+6] = 1                 # i, i, i
            st = dashes.blobs(NS(m=ink))[1]
            self.assertEqual(dashes.lettered(st, [k for k in range(len(st)) if st[k][3] == 5], SP), letters)


if __name__ == '__main__':
    unittest.main()

