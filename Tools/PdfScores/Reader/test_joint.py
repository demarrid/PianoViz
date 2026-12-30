"""Local tests. Requires the six immutable Mutopia fixtures and commandlet exports."""
import unittest
from joint import *
from variants import root as vr
from verify_variants import verify
from regress import out,pieces

class Joint(unittest.TestCase):
    def test_references(self):
        for r in json.loads(Path(__file__).with_name('joint_inventory.json').read_text()):
            self.assertEqual(len(verify(r['id'])),2)

    def test_ue_pitch(self):
        for n in pieces+['s137']:
            base='jointbaseline'
            def pitches(label):
                rows=(out/f'{label}-{n}.notes').read_text(encoding='utf-8-sig').splitlines()
                return Counter((line.split()[0],line.split()[3]) for line in rows)
            self.assertEqual(pitches(base),pitches('joint'))

    def test_ties_and_lengths(self):
        for n in pieces+['s137']:
            for f in pulse.target(n).glob('*.musicxml'):
                other=destination(n)/f.name
                self.assertTrue(np.allclose(bench.load(f)[1],bench.load(other)[1]))
                for old,new in zip(ET.parse(f).findall('part/measure'),ET.parse(other).findall('part/measure'),strict=True):
                    if old.find('note/tie') is not None or old.find('note/grace') is not None:
                        self.assertEqual(ET.tostring(old),ET.tostring(new))

    def test_cross_staff(self):
        nodes=[]
        for i in range(4):
            nodes.append(dict(h=dict(on=[0,.1,.6,.75][i],staff=i%2,grace=False),
                x=i*2,y=i%2*7,sx=i*2,voice=1+8*(i%2),stem=1,v=.25,p=50+i,
                links=[0],c=ET.Element('note')))
        _,on,voices=next(o for o in options(nodes,1) if o[0]=='cross')
        np.testing.assert_allclose(on,[0,.25,.5,.75])
        self.assertEqual(len(set(voices)),1)
        self.assertEqual([a['h']['staff'] for a in nodes],[0,1,0,1])
        ET.SubElement(nodes[0]['c'],'tie',type='start')
        self.assertEqual([a[0] for a in options(nodes,1)],['pulse'])

if __name__=='__main__': unittest.main()
