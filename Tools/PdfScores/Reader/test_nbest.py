import unittest
from copy import deepcopy
import clock
from test_engraving import ev,SP
Q=clock.Q

class Histories(unittest.TestCase):
    def example(self):
        e=[ev(0,1),ev(40,1),ev(80,1)]
        for q in e[:2]:q.values={Q:.5,Q//2:.5}
        return e
    def test_one_best_equivalence(self):
        items=self.example();legacy=deepcopy(items);cost=clock.decode(legacy,3*Q,SP)
        decoded=clock.decode_alternatives(items,3*Q,SP,k=1)
        self.assertEqual(cost,decoded['paths'][0]['cost'])
        self.assertEqual([(e.on,e.duration,e.ratio,e.voice) for e in legacy],
            [(e['on'],e['duration'],e['ratio'],e['voice']) for e in decoded['paths'][0]['events']])
        self.assertEqual([e.on for e in items],[0,0,0])
    def test_distinct_converged_histories(self):
        result=clock.decode_alternatives(self.example(),3*Q,SP,k=3)
        self.assertEqual(len(result['paths']),3)
        paths=[tuple((x['on'],x['duration'],x['ratio']) for x in p['events']) for p in result['paths']]
        self.assertEqual(len(set(paths)),3)
        self.assertEqual(paths[1][-1],paths[2][-1])
        self.assertNotEqual(paths[1][0],paths[2][0])
        self.assertGreater(result['stats']['state_merges'],0)
        self.assertFalse(result['stats']['work_limit_hit'])
        self.assertGreater(result['stats']['history_merges'],0)
        again=clock.decode_alternatives(self.example(),3*Q,SP,k=3)
        self.assertEqual(result['paths'],again['paths'])
        for p in result['paths']:self.assertAlmostEqual(p['cost'],p['optical']+p['structural'])
    def test_bounded_work_and_mandatory_head(self):
        result=clock.decode_alternatives(self.example(),3*Q,SP,k=3,max_offers=1)
        self.assertEqual(result['paths'],[])
        self.assertTrue(result['stats']['truncated'])
        self.assertTrue(result['stats']['work_limit_hit'])
        self.assertFalse(result['stats']['invalid_limit'])
        self.assertLessEqual(result['stats']['offers'],1)
        self.assertTrue(all(not e['skipped'] for p in clock.decode_alternatives(self.example(),3*Q,SP,k=5)['paths'] for e in p['events']))
        with self.assertRaises(ValueError):clock.decode_alternatives(self.example(),3*Q,SP,k=6)
    def test_explicit_null_is_opt_in(self):
        e=self.example()
        plain=clock.decode_alternatives(e,2*Q,SP,k=5)
        self.assertTrue(all(not x['skipped'] for p in plain['paths'] for x in p['events']))
        opted=clock.decode_alternatives(e,2*Q,SP,k=5,null_penalties={1:.2})
        self.assertTrue(any(p['events'][1]['skipped'] for p in opted['paths']))

if __name__=='__main__':unittest.main()
