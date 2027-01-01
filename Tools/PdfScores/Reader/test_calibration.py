import unittest
import numpy as np
import calibration as C

class CalibrationTests(unittest.TestCase):
    def test_composition_disjoint(self):
        rows=[{'score':s} for s in ('s139_1','s139_5','s139_11','other','different','fourth','fifth')]
        a,b=C.split(rows)
        self.assertTrue(a and b)
        self.assertFalse({C.composition(r['score']) for r in a}&{C.composition(r['score']) for r in b})

    def test_metrics(self):
        rows=[dict(exact=True),dict(exact=False)]
        m=C.metrics(rows,np.array([.75,.25]))
        self.assertAlmostEqual(m['brier'],.0625)
        self.assertAlmostEqual(m['ece10'],.25)

    def test_fit_predict_bounds(self):
        def row(i):
            return dict(score=str(i),cost=i+1,n=4,heads=5,minimum_conf=.4,
                        mean_conf=.7,weak=1,margin=None,stats={'offers':120},
                        exact=i%2)
        train=[row(i) for i in range(20)]
        cal=[row(i) for i in range(20,30)]
        model=C.fit(train,cal,list(range(len(C.FEATURES))))
        p=C.predict(model,cal)
        self.assertTrue(np.isfinite(p).all())
        self.assertTrue(((p>0)&(p<1)).all())

if __name__=='__main__':unittest.main()
