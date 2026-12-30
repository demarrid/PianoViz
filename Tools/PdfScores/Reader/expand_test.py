"""Meter regression cases for sustained and isolated alternate bar lengths."""
import unittest
from meter_probe import consensus


class MeterTest(unittest.TestCase):
    def test_isolated(self):
        data = [(None,[0,0,length/4],3) for length in [3,3,4,3,3]]
        self.assertEqual(consensus(data),[3]*5)

    def test_persistent(self):
        data = [(None,[0,0,1],2)]*10
        self.assertEqual(consensus(data),[4]*10)


if __name__=='__main__':
    unittest.main()
