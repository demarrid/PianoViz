"""Synthetic ambiguity/recall fixtures; no external score or musical reconstruction."""
import unittest
from types import SimpleNamespace
import ambiguity
from candidate_recall import max_match

class TraceTests(unittest.TestCase):
    def test_same_observation_stable_and_limit(self):
        d=dict(cls='note_quarter',xyxy=[1,2,5,7],conf=.7,votes={'note_quarter':.7,'note_eighth':.3})
        t=ambiguity.OpticalTrace('p',(0,0,10,10),limit=2)
        t('fused',d,'fused');t('head_screen',d,'screened');t('skip',d,'omitted')
        self.assertEqual(len(t.records),2);self.assertEqual(t.omitted,1)
        self.assertEqual(t.records[0]['observation']['id'],t.records[1]['observation']['id'])
        self.assertNotEqual(ambiguity.observation_id('q',d['xyxy']),t.records[0]['observation']['id'])
    def test_distinct_group_not_duplicate(self):
        self.assertEqual(max_match([60,60],[{60,62}]),1)
        self.assertEqual(max_match([60,62],[{60,62},{60}]),2)
    def test_rounding_alternative_explicit(self):
        h=SimpleNamespace(staff=0,pos=1,off=.45,others=[(1,3,.3)])
        self.assertEqual([(p.staff,p.position) for p in ambiguity.positions(h)],[(0,1),(1,3),(0,2)])
        h.off=.1
        self.assertEqual(len(ambiguity.positions(h)),2)

if __name__=='__main__':unittest.main()
