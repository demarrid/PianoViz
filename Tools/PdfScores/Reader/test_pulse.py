"""Safety checks over local fixtures and synthetic clocks."""
import unittest
from pulse import *
from pulse_audit import absolute
from regress import out
from corpus import ids
import xml.etree.ElementTree as ET

class TestTiming(unittest.TestCase):
    def test_path(self):
        for u in [3,5,6,7,9,11]:
            t=lattice(np.full(u-1,1/u),np.full(u,1/u),1,u)
            np.testing.assert_allclose(t,np.arange(u)/u)

    def test_absolute(self):
        self.assertEqual(absolute([(0,3),(.03,3)],[(.02,3)]),1)
        self.assertEqual(absolute([(0,3)],[(1,3)]),0)

    def test_cache(self):
        for n in pieces+list(map(str,ids))+['s137']:
            files=sorted(source(n).glob('*.musicxml'))
            self.assertTrue(files)
            for f in files:
                def identities(path):
                    return [(x.get('default-x'),x.findtext('pitch/step'),x.findtext('pitch/octave'),
                            x.findtext('pitch/alter'),x.findtext('voice'),x.findtext('staff'),
                            tuple(t.get('type') for t in x.findall('tie'))) for x in ET.parse(path).iter('note')]
                self.assertEqual(identities(f),identities(target(n)/f.name))
                a,b=bench.load(f),bench.load(target(n)/f.name)
                self.assertEqual([Counter(z.pitch for z in bar) for bar in a[0]],
                                 [Counter(z.pitch for z in bar) for bar in b[0]],(n,f.name))
                for bar in b[0]:
                    self.assertTrue(all(z.on>=-1e-8 and z.dur>0 for z in bar))

    def test_unreal(self):
        for n in pieces+['s137']:
            a,b=('pulse','pickup') if n=='s137' else ('consensus','pulse')
            def pitches(mode):
                return Counter((s.split()[0],s.split()[3]) for s in (out/f'{mode}-{n}.notes').read_bytes().splitlines())
            self.assertEqual(pitches(a),pitches(b),n)

if __name__=='__main__': unittest.main()
