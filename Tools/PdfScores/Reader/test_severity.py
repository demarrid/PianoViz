import unittest
import xml.etree.ElementTree as ET
import bench
import severity

def note(on,pitch,dur=1,staff=0,voice=0):
    return bench.Note(on,dur,pitch,voice,staff)

class SeverityTest(unittest.TestCase):
    def test_true_chord_vs_false_pile(self):
        chord=[note(0,40+i) for i in range(10)]
        seq=[note(i/8,40+i,1/8) for i in range(10)]
        self.assertEqual(severity.pileups(chord,chord),[])
        self.assertEqual(severity.pileups(seq,chord)[0]['unexpected'],9)
        self.assertEqual(severity.pileups([note(0,40,4)],[note(0,40,4), note(1,42)]),[])
    def test_surplus_silent_vs_deliberate(self):
        a=[note(0,60)]
        self.assertEqual(severity.gaps([a,[],a],[a,[],a],[(0,1,0,1),(2,1,2,1)]),[])
        g=severity.gaps([a,a],[a,[],a],[(0,1,0,1),(1,1,2,1)])
        self.assertEqual(g[0]['difference'],1)
        self.assertFalse(g[0]['ambiguous'])
    def test_speed_not_a_filter(self):
        rapid=[note(i/12,60+i%4,1/12) for i in range(24)]
        flags=severity.rates(rapid,2)
        self.assertTrue(flags['flag'])
        self.assertTrue(flags['tempo_assumed'])
        self.assertEqual(len(rapid),24)
        self.assertFalse(severity.rates([note(0,60,4)],4)['flag'])
    def test_repeat_location_not_printed_number(self):
        def parse(side):
            return ET.fromstring(f'<score-partwise><part><measure number="10"/><measure number="3"><barline location="{side}"><repeat direction="forward"/></barline></measure></part></score-partwise>')
        r=severity.repeat_marks(parse('left')); h=severity.repeat_marks(parse('right'))
        self.assertEqual(list(r),[1]); self.assertEqual(len(severity.repeat_diff(r,h,[(1,1,1,1)])['mismatch']),1)

if __name__=='__main__':
    unittest.main()

