import unittest
import tempfile
from pathlib import Path
from types import SimpleNamespace
import xml.etree.ElementTree as ET
import bench
from rhythm import Symbol, decode
from read_score import write_bar,DIV
from test_replaced_head import ReplacedHead


class ReaderTest(unittest.TestCase):
    def test_repeats(self):
        def notes(ts):
            return [(0,bench.Note(t,1,60,None,None)) for t in ts]
        self.assertEqual(len(bench.pair(notes([.10,.20]),notes([0,.11]),.125)),2)
        self.assertEqual(len(bench.pair(notes([0]),notes([.125]),bench.TIGHT)),0)
        self.assertEqual(len(bench.pair(notes([0]),notes([.125]),bench.LOOSE)),1)

    def test_no_drift(self):
        root = ET.Element('score-partwise')
        part = ET.SubElement(root,'part')
        for k in (7,5,3):
            measure = ET.SubElement(part,'measure')
            ET.SubElement(ET.SubElement(measure,'attributes'),'divisions').text=str(DIV)
            items = []
            for j in range(k):
                head = SimpleNamespace(grace=False,step=28,alter=0,midi=60,kind='16th',stem='up',dots=0,shift=0)
                items.append(Symbol(j*50,j%2,1,.25,head))
            decode(items,20,1)
            write_bar(measure,items,DIV)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'test.musicxml'
            ET.ElementTree(root).write(path)
            bars,lengths = bench.load(path)
            self.assertEqual(list(map(len,bars)),[7,5,3])
            for bar,length in zip(bars,lengths):
                self.assertAlmostEqual(length,1.)
                for i,n in enumerate(bar):
                    self.assertAlmostEqual(n.on,i/len(bar),places=5)

    def test_gap(self):
        n = lambda p: [bench.Note(0,1,p,None,None)]
        self.assertEqual(bench.align([n(60),n(61),n(62)],[n(60),n(62)]),[(0,1,0,1),(2,1,1,1)])


if __name__=='__main__':
    unittest.main()
