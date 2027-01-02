import unittest
from types import SimpleNamespace
import structural4 as s
import clock

def e(x,staff,on,dur,stem=1):
    return clock.Event(x,staff,[SimpleNamespace()],{dur:1.},{'none':1.},stem=stem,on=on,duration=dur)
class StructuralTest(unittest.TestCase):
    def test_pickup(self):
        Q=clock.Q
        ev=[e(10,1,0,Q),e(30,1,Q,Q),e(50,1,2*Q,Q),e(70,1,3*Q,Q),
            e(40,0,Q,Q//2),e(50,0,2*Q,Q)]
        self.assertEqual(s.propose_pickup(ev,4*Q,5),(ev[-2],Q*3//2))
        ev[-2].beams=frozenset([1])
        self.assertIsNone(s.propose_pickup(ev,4*Q,5))
    def test_free_ignores_single_voice(self):
        Q=clock.Q
        ev=[e(10*i,0,0,Q) for i in range(16)]
        self.assertIsNone(s.free_proposal(ev,4*Q,5))
    def test_free_two_independent_runs(self):
        Q=clock.Q
        ev=[e(10*i,staff,0,Q) for staff in (0,1) for i in range(12)]
        T,p=s.free_proposal(ev,4*Q,5)
        self.assertEqual(T,12*Q)
        self.assertEqual(ev[-1].on,0)
        # Explicit tuplet evidence prevents this interpretation.
        ev[-1].tuplet={'3/2':.95}
        self.assertIsNone(s.free_proposal(ev,4*Q,5))
    def test_octave_free_requires_real_aligned_columns(self):
        Q=clock.Q
        staff=SimpleNamespace(mid=lambda:0)
        sy=SimpleNamespace(bars=[0,1000],staves=[staff,staff])
        page=SimpleNamespace(systems=[sy],dets=[])
        ev=[e(10*i,side,0,Q//2) for side in (0,1) for i in range(27)]
        for a in ev:
            a.heads=[SimpleNamespace(pos=0,grace=False),SimpleNamespace(pos=7,grace=False)]
            a.beams=frozenset([1])
        found=s.octave_free_proposal(ev,4*Q,5,page,0,0)
        self.assertEqual(found[0],27*Q//2)
        self.assertEqual(ev[-1].on,0)
        page.dets=[dict(cls='tupletNum',conf=.9,xyxy=[30,-2,35,2])]
        self.assertIsNone(s.octave_free_proposal(ev,4*Q,5,page,0,0))
        page.dets=[]
        ev[-1].x+=5
        self.assertIsNone(s.octave_free_proposal(ev,4*Q,5,page,0,0))

    def test_octave_reserve_cannot_steal_neighbor_head(self):
        q=clock.Q
        line=SimpleNamespace(way=1,x=20.,tip=2.)
        def h(x,y,pos,l):
            return SimpleNamespace(x=x,y=y,pos=pos,line=l,kind='eighth',grace=False,conf=.15,system=0,bar=0,staff=0)
        a,b,c=[e(x,0,i*q//2,q//2) for i,x in enumerate((10.,20.,30.))]
        a.heads=[h(10,10,0,line),h(10,45,-7,line)]
        b.heads=[h(20,10,0,line)]
        c.heads=[h(30,10,0,line),h(30,45,-7,line)]
        reserve=h(20,45,-7,line)
        page=SimpleNamespace(heads=a.heads+b.heads+c.heads,reserve=[reserve])
        self.assertEqual(s.reserve_octave(page,[a,b,c],5.,0,0),(b,reserve))
        reserve.x=30.
        self.assertIsNone(s.reserve_octave(page,[a,b,c],5.,0,0))

if __name__=='__main__':
    unittest.main()

