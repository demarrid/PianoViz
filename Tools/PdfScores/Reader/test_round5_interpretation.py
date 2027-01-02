"""Round 5 synthetic optical and independent-rhythm regression fixtures."""
import unittest
from unittest.mock import patch
from types import SimpleNamespace as NS
import numpy as np, cv2
import clock, beam_groups, dashes, flag_count
from layout import Ink
from test_engraving import ev, SP
from clock import Q

class Round5(unittest.TestCase):
    def test_explicit_independent_tuplets(self):
        a=[ev(320*k/9,.125,staff=0,group=(0,)) for k in range(9)]
        b=[ev(320*k/8,.125,staff=1,group=(1,)) for k in range(8)]
        tail=[ev(320,.5,staff=0),ev(320,.5,staff=1)]
        for e in tail:e.on=Q;e.duration=Q//2
        notes=a+b+tail;clock.beamed(notes)
        places,_=beam_groups.nine_over_eight(notes,SP,3)
        other=ev(100,.5,staff=0);other.on=Q//4
        self.assertFalse(beam_groups.explicit_nine(places,notes+[other],3))
        tail[0].on=Q-1
        self.assertFalse(beam_groups.explicit_nine(places,notes,3))
        tail[0].on=Q
        self.assertTrue(beam_groups.explicit_nine(places,notes,3))
        self.assertEqual([e.on for e in a],[Q*k//9 for k in range(9)])
        self.assertEqual([e.duration for e in a],[Q//9]*9)
        self.assertEqual([e.on for e in b],[Q*k//8 for k in range(8)])
        self.assertEqual([e.ratio for e in b],['none']*8)
        self.assertEqual([e.on for e in tail],[Q,Q])
        self.assertFalse(beam_groups.explicit_nine(places,notes,3))

    def test_two_dash_span_needs_independent_box_hook_and_chord(self):
        # Geometry of detached short marks is intentionally mocked; the branch
        # requires independently measured strokes, sign proposal and local chord.
        sp=20.;st=NS(space=sp,x0=0.,x1=400.,row=0,pos=lambda x,y:10.)
        sy=NS(staves=[st]);ink=NS(m=np.zeros((100,100),np.uint8))
        hs=[NS(system=0,staff=0,x=122.,y=90.),NS(system=0,staff=0,x=123.,y=105.)]
        det=[dict(cls='octave_8a',conf=.52,xyxy=[96,43,152,62])]
        chain=[([0,1],120.,145.,50.,50.,23.)]
        with patch.object(dashes,'blobs',return_value=(None,None,None)), patch.object(dashes,'chains',return_value=chain),patch.object(dashes,'eight',return_value=(.15,120.)),patch.object(dashes,'hook',return_value=1),patch.object(dashes,'lettered',return_value=False):
            self.assertFalse(dashes.octave_lines(ink,[sy],det,hs))
            q=dashes.octave_lines(ink,[sy],det,hs,extended=True)
            self.assertEqual(q[0][:5],(0,0,96.,145.,1))
            self.assertFalse(dashes.octave_lines(ink,[sy],det,hs[:1],extended=True))
            self.assertFalse(dashes.octave_lines(ink,[sy],[],hs,extended=True))
            with patch.object(dashes,'hook',return_value=0):
                self.assertFalse(dashes.octave_lines(ink,[sy],det,hs,extended=True))

    def test_flag_band_count_32nd_64th_and_not_staff_rule(self):
        stem=NS(x=80.,top=20.,low=160.,way=1)
        for n in (3,4):
            gray=np.full((220,180),255,np.uint8)
            for k in range(n):
                # actual detached ribbons near the stem; their separation and
                # slope remain consistent in several vertical slices.
                cv2.line(gray,(80,26+13*k),(106,38+13*k),0,3)
            box=[79,20,111,40+13*(n-1)]
            self.assertEqual(flag_count.count(Ink(gray),stem,box,20.,150.),n)
            cv2.line(gray,(60,30),(140,30),0,3)
            self.assertIsNone(flag_count.count(Ink(gray),stem,box,20.,150.))
        self.assertIsNone(flag_count.count(Ink(np.full((220,180),255,np.uint8)),stem,[79,20,111,90],20.,150.))

if __name__=='__main__':unittest.main()
