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
if __name__=='__main__':
    unittest.main()

