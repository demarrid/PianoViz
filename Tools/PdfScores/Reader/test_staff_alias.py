"""Synthetic staff phase aliases: never need a reference score or learned weights."""
import unittest
import numpy as np
import cv2
from layout import Ink, Staff, staff_alias, realign_staff


def fixture(shift=0, curve=False, beams=False):
    w,h,spacing=900,400,19.
    xs=np.arange(60,w-60,5.)
    top=100 + .035*(xs-60)
    if curve: top += 6*np.sin((xs-60)/180)
    gray=np.full((h,w),255,np.uint8)
    for k in range(5):
        points=np.stack([xs,top+k*spacing],axis=1).astype(np.int32)
        cv2.polylines(gray,[points],False,0,2)
    if beams:
        for x in (180,430,650):
            y=int(np.interp(x,xs,top)+5*spacing)
            cv2.line(gray,(x,y),(x+70,y+2),0,7)
    return Ink(gray),Staff(xs,top.copy()+shift*spacing,np.full(xs.size,spacing)),top


class StaffAlias(unittest.TestCase):
    def test_one_space_alias_slanted(self):
        ink,s,truth=fixture(1,beams=True)
        self.assertEqual(staff_alias(ink,s),-1)
        old_x=s.x.copy()
        self.assertTrue(realign_staff(ink,s))
        self.assertLess(float(np.median(np.abs(s.top-truth))),2)
        np.testing.assert_array_equal(s.x,old_x)
        self.assertEqual(staff_alias(ink,s),0)

    def test_upward_alias_curved(self):
        ink,s,truth=fixture(-1,curve=True)
        self.assertEqual(staff_alias(ink,s),1)
        self.assertTrue(realign_staff(ink,s))
        self.assertLess(float(np.median(np.abs(s.top-truth))),2)

    def test_already_correct_with_beams(self):
        ink,s,_=fixture(curve=True,beams=True)
        original=s.top.copy()
        self.assertFalse(realign_staff(ink,s))
        np.testing.assert_array_equal(s.top,original)

    def test_six_parallel_lines_ambiguous(self):
        ink,s,_=fixture()
        gray=ink.gray.copy()
        pts=np.stack([s.x,s.top+5*s.space],axis=1).astype(np.int32)
        cv2.polylines(gray,[pts],False,0,2)
        self.assertEqual(staff_alias(Ink(gray),s),0)

if __name__=='__main__':
    unittest.main()
