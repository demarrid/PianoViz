import unittest
from types import SimpleNamespace as S
import curves
class CurveCompetition(unittest.TestCase):
    def test_temporally_continuous_tie_needs_both_endpoints(self):
        a=S(event=object(),end=1.);z=S(event=object(),at=1.)
        u=S(event=object());v=S(event=object())
        f=[0.]*29;f[7]=1.;f[19]=f[20]=1.
        self.assertTrue(curves.slur_competes(f,a,z,[(1.,.5,.5,u,v)]))
        self.assertFalse(curves.slur_competes(f,a,z,[(1.1,.1,1.,u,z)]))
        self.assertFalse(curves.slur_competes(f,a,z,[(.6,.1,.5,a,z)]))
        self.assertFalse(curves.slur_competes(f,a,z,[(.8,.01,.79,u,v)]))
        f[18]=1.
        self.assertFalse(curves.slur_competes(f,a,z,[(1.,.5,.5,u,v)]))
    def test_unknown_optical_end_not_reason_to_reject_tie(self):
        a=S(event=object(),end=1.);z=S(event=object(),at=1.)
        f=[0.]*29;f[19]=f[20]=2.
        self.assertFalse(curves.slur_competes(f,a,z,[(0.,0.,0.,S(event=object()),S(event=object()))]))
if __name__=='__main__':unittest.main()
