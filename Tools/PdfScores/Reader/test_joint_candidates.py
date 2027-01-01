import unittest
from types import SimpleNamespace as S
from joint_candidates import supported_pairs
class Presence(unittest.TestCase):
    def test_same_stem_distinct_reserves_only(self):
        stem=object();a=S(x=1,staff=0,pos=1,line=stem,box=(1,2,3,4));b=S(x=2,staff=0,pos=3,line=stem,box=(2,3,4,5))
        proposals=[('restore',a,2,[a],[]),('restore',b,2,[b],[])]
        self.assertEqual(len(supported_pairs(proposals,[],[])),1)
        b.pos=1
        self.assertEqual(supported_pairs(proposals,[],[]),[])
    def test_exclusive_observed_rest(self):
        a=S(x=5,y=5,staff=0,box=(3,3,7,7));b=S(x=5,staff=0,rest_box=(0,0,10,10));remain=S(x=20,staff=0)
        p=[('drop',a,2,[remain],[]),('restore-rest',b,2,[a,remain],[b])]
        q=supported_pairs(p,[a,remain],[])[0]
        self.assertEqual(q[1],[remain]);self.assertEqual(q[2],[b])
        b.rest_box=(15,15,20,20)
        self.assertEqual(supported_pairs(p,[a,remain],[]),[])
    def test_exclusive_sign_owners_and_carry(self):
        from joint_candidates import SignAlternative,sign_assignments,conditional_alterations
        p=[[SignAlternative('a',0,1,.1,'ink'),SignAlternative('a',1,1,.2,'ink')],
           [SignAlternative('b',0,-1,.1,'ink'),SignAlternative('b',None,None,1.,'weak')]]
        ranked=sign_assignments(p)
        self.assertEqual([q.head for q in ranked[0][1]],[1,0])
        heads=[S(x=1,staff=0,step=34),S(x=2,staff=0,step=35),S(x=3,staff=0,step=34)]
        carry=conditional_alterations(heads,ranked[0][1],0)
        self.assertEqual(carry,{0:-1,1:1,2:-1})
    def test_staff_alternatives_independent_and_same_column(self):
        from joint_candidates import staff_pairs
        a=S(x=100,staff=0,pos=0,box=(1,2,3,4));b=S(x=101,staff=0,pos=2,box=(2,3,4,5))
        aa=S(x=100,staff=1,pos=4,box=a.box);bb=S(x=101,staff=1,pos=6,box=b.box)
        props=[('staff',a,3,[aa,b],[]),('staff',b,3,[a,bb],[])]
        self.assertEqual(staff_pairs(props,[a,b],[],10)[0][1],[aa,bb])
        bb.pos=5
        self.assertFalse(staff_pairs(props,[a,b],[],10))
if __name__=='__main__':unittest.main()
