import unittest
from types import SimpleNamespace as S
from clockread import occupies_copy
class ReplacedHead(unittest.TestCase):
    def test_distinct_printed_head_on_same_stem(self):
        stem=object()
        original=S(x=100,y=100,staff=0,pos=0,system=0,line=stem,w=30,h=30)
        candidate=S(x=100,y=108,staff=0,pos=0,system=0,line=stem,w=30,h=30)
        other=S(x=100,y=124,staff=0,pos=-2,system=0,line=stem,w=30,h=30)
        self.assertFalse(occupies_copy(candidate,other,original))
        self.assertTrue(occupies_copy(candidate,other))
        other.pos=-1
        self.assertTrue(occupies_copy(candidate,other,original))
        other.pos=-2; other.line=object()
        self.assertTrue(occupies_copy(candidate,other,original))
    def test_same_position_duplicate_not_allowed(self):
        stem=object()
        a=S(x=100,y=100,staff=0,pos=0,system=0,line=stem,w=30,h=30)
        b=S(x=101,y=102,staff=0,pos=0,system=0,line=stem,w=30,h=30)
        self.assertTrue(occupies_copy(a,b,a))
if __name__=='__main__':
    unittest.main()
