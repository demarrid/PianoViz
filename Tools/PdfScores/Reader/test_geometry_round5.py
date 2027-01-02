"""Round-five optical evidence hypotheses: positive and negative fixtures."""
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import cv2
import numpy as np
import heights
from layout import Ink,Staff,System
from pitch import Head,Page
import clockread


def ledger_fixture(side=1,gap=.70,beyond=.43,line=True):
    sp=24.;xs=np.arange(30,300,10.);top=np.full(xs.size,150.)
    s=Staff(xs,top,np.full(xs.size,sp),quality=.96)
    g=np.full((400,350),255,np.uint8)
    for k in range(5):cv2.line(g,(30,int(150+k*sp)),(300,int(150+k*sp)),0,2)
    edge=s.y(160,4*side);ly=edge-gap*sp*side;hy=ly-beyond*sp*side
    cv2.ellipse(g,(160,round(hy)),(13,11),-20,0,360,0,-1)
    if line:cv2.line(g,(138,round(ly)),(182,round(ly)),0,2)
    h=Head(160,hy,26,22,.95,'quarter',(147,hy-11,173,hy+11),pos=side*(6 if side>0 else 8))
    return Ink(g),s,h


class GeometryRound5(unittest.TestCase):
    def test_ledger_first_space(self):
        for side,gap,beyond in [(1,.70,.43),(-1,1.06,.95)]:
            with self.subTest(side=side):
                ink,s,h=ledger_fixture(side,gap,beyond)
                self.assertEqual(heights.first_ledger_space(ink,s,h,side),side*7)

    def test_ledger_absent_or_through(self):
        ink,s,h=ledger_fixture(line=False)
        self.assertIsNone(heights.first_ledger_space(ink,s,h,1))
        ink,s,h=ledger_fixture(beyond=.05)
        self.assertIsNone(heights.first_ledger_space(ink,s,h,1))

    def test_mixed_grace_chord(self):
        sp=24.;xs=np.array([20.,200.]);S=[Staff(xs,np.full(2,80.),np.full(2,sp),row=0),Staff(xs,np.full(2,310.),np.full(2,sp),row=1)]
        stem=SimpleNamespace(x=100.,way=1,tip=190.,beam=-1)
        h=Head(95,270,18,16,.95,'eighth',(86,262,104,278),system=0,staff=0,bar=0,pos=-13,others=[(1,7,.22)])
        o=Head(95,250,18,16,.95,'eighth',(86,242,104,258),system=0,staff=1,bar=0,pos=9,grace=True)
        h.line=o.line=stem
        page=Page([System(S)], [h,o], [],[])
        ink=Ink(np.full((500,250),255,np.uint8))
        # Isolate the association rule; actual ledger refinement tested independently.
        with patch.object(clockread,'GRACE_SHARED_STAFF',True),patch.object(heights,'refine',side_effect=lambda ink,p:p):
            clockread.across(ink,page)
        self.assertEqual((h.staff,h.pos,h.grace),(1,7,True))

    def test_grace_no_move_beamed_or_normal_size(self):
        sp=24.;xs=np.array([20.,200.]);S=[Staff(xs,np.full(2,80.),np.full(2,sp),row=0),Staff(xs,np.full(2,310.),np.full(2,sp),row=1)]
        for beam,width in [(2,18),(-1,28)]:
            stem=SimpleNamespace(x=100.,way=1,tip=190.,beam=beam)
            h=Head(95,270,width,16,.95,'eighth',(86,262,104,278),system=0,staff=0,bar=0,pos=-13,others=[(1,7,.22)])
            o=Head(95,250,18,16,.95,'eighth',(86,242,104,258),system=0,staff=1,bar=0,pos=9,grace=True)
            h.line=o.line=stem;page=Page([System(S)],[h,o],[],[]);ink=Ink(np.full((500,250),255,np.uint8))
            with patch.object(clockread,'GRACE_SHARED_STAFF',True),patch.object(heights,'refine',side_effect=lambda ink,p:p):
                clockread.across(ink,page)
            self.assertEqual((h.staff,h.pos,h.grace),(0,-13,False))

    def test_clipped_row_only_surviving_heads(self):
        sp=20.;xs=np.array([20.,700.]);s=Staff(xs,np.full(2,140.),np.full(2,sp),row=0)
        im=np.full((300,740),255,np.uint8)
        for k in range(5):cv2.line(im,(20,140+20*k),(700,140+20*k),0,2)
        dets=[];hs=[]
        for x in (90,200,310,420,550):
            cv2.ellipse(im,(x,30),(11,8),-15,0,360,0,-1)
            box=(x-12,21,x+12,39);dets.append(dict(cls='note_eighth',conf=.9,xyxy=box))
            hs.append(Head(x,30,24,18,.9,'eighth',box,system=0,staff=0,pos=15))
        page=Page([System([s])],hs[:2],[],dets)
        with patch.object(heights,'CLIPPED_PART_ROW',True):
            self.assertEqual(len(heights.screen_clipped_part(Ink(im),page)),2)
        self.assertEqual(page.heads,[])
        # Strong connected ledger ladders justify otherwise extreme heads.
        for x in (90,200,310,420,550):
            for y in (120,100,80,60,40):
                cv2.line(im,(x-20,y),(x+20,y),0,2)
        page=Page([System([s])],hs[:2],[],dets)
        with patch.object(heights,'CLIPPED_PART_ROW',True):
            self.assertEqual(heights.screen_clipped_part(Ink(im),page),[])
        self.assertEqual(len(page.heads),2)


    def test_wide_ledger_full_size_only(self):
        ink,s,h=ledger_fixture(-1,1.06,.95)
        h.ledger=.25
        h.staff=h.system=0
        page=Page([System([s])],[h],[],[])
        self.assertEqual([(old,a.pos) for a,old in heights.screen_wide_ledger(ink,page)],[(-8,-7)])
        h.pos=-8;h.sure=False;h.grace=True
        self.assertEqual(heights.screen_wide_ledger(ink,page),[])
        self.assertEqual(h.pos,-8)
        h.grace=False;h.w=18;h.h=15
        self.assertEqual(heights.screen_wide_ledger(ink,page),[])
if __name__=='__main__': unittest.main()
