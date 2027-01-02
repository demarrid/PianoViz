import unittest
import numpy as np
import detector_collision as d
from probe_collision import no_class_candidate
def det(cls,x,y,w=10,h=10,conf=.8):
    return dict(cls=cls,xyxy=[x-w/2,y-h/2,x+w/2,y+h/2],conf=conf)
class ProbeTest(unittest.TestCase):
    def test_measure_blocks_only_nearby_cells(self):
        obj = np.full((9,9),.1)
        a,ctx=d.neighbours(obj,{(3,3),(3,4)},[(det('measure',12,12,40,40),3,3)],4,1,10,'A')
        self.assertNotIn((3,3),a);self.assertNotIn((3,4),a);self.assertIn((4,4),a);self.assertNotIn((6,6),a)
    def test_fusion_preserves_old_and_guard_duplicates(self):
        base=[[det('note_quarter',20,20)],[det('note_quarter',20,20)],[],[]]
        prop=[[det('note_quarter',20,20),det('note_half',32,20)],[det('note_half',32,20)],[],[]]
        a,n=d.additions(base,prop,10)
        self.assertEqual(len(a),1); self.assertEqual(len(n),1); self.assertEqual(n[0]['cls'],'note_half')
    def test_class_only_replay_proof(self):
        trace=[dict(staff_space=10,accepted=[],raw=[])]
        self.assertTrue(no_class_candidate(trace))
        row=dict(cls='note_quarter',reason='duplicate',objectness=.5,score=.175)
        trace[0]['raw'].append(row)
        self.assertFalse(no_class_candidate(trace))  # an earlier A rival might fail C novelty
        row['score']=.1
        self.assertTrue(no_class_candidate(trace))
        trace[0]['accepted']=[dict(cls='measure',score=.8,box=[0,0,5,10])]
        self.assertFalse(no_class_candidate(trace))  # anomalously small measure may spawn D alternate
    def test_ink(self):
        g=np.full((50,50),255,np.uint8)
        self.assertFalse(d.visible(g,[20,20,30,30],10))
        g[23:28,23:28]=0
        self.assertTrue(d.visible(g,[20,20,30,30],10))
    def test_class_size_prior_and_lone_rest(self):
        a=[det('note_quarter',20,20,w=12,h=9)]
        self.assertEqual(tuple(d.class_size('note_half',a,10)),(12,9))
        self.assertTrue(d.size_from_page(det('rest_quarter',20,20,w=7,h=16),a,10))
        self.assertFalse(d.size_from_page(det('note_half',20,20,w=35,h=35),a,10))
if __name__=='__main__':
    unittest.main()

