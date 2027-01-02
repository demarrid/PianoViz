"""Round-two evaluator fixtures use only synthetic notation."""
import pathlib
import tempfile
import unittest
from types import SimpleNamespace as S
import bench
import census
import ceiling
import clock
import yardstick

def note(on, pitch, dur=1):
    return bench.Note(on, dur, pitch, None, None)

def bar(*notes):
    return bench.Bar(notes)

class Yardstick(unittest.TestCase):
    def test_cue_chord_and_pure_cue(self):
        def xml(step, flags=''):
            return '<note>'+flags+'<pitch><step>'+step+'</step><octave>4</octave></pitch><duration>1</duration></note>'
        text='<score-partwise><part><measure>'+xml('C')+xml('D','<cue/>')+xml('E','<chord/>')+xml('F','<cue/>')+xml('G','<cue/><chord/>')+xml('A')+'</measure></part></score-partwise>'
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/'fixture.xml'; p.write_text(text)
            old, _=bench.read_xml(p)
            fixed, L=bench.read_xml(p, corrected_cues=True)
            self.assertEqual([(n.on,n.pitch) for n in old[0]],[(0,60),(0,64),(3,69)])
            self.assertEqual([(n.on,n.pitch) for n in fixed[0]],[(0,60),(1,62),(1,64),(3,69)])
            self.assertEqual(fixed[0].small,[65,67])
            self.assertEqual(L,[4.])
            self.assertEqual([x['lost'] for x in census.spelled(p, True)[0]],[False]*6)
            self.assertEqual(p.read_text(),text)

    def test_expanded_and_written_forms(self):
        a=S(staff=0, x=0, shake=(0,1), on=0, duration=clock.Q, voice=0, heads=[S(midi=60)])
        b=S(staff=0, x=1, shake=(1,1), on=clock.Q, duration=clock.Q, voice=0, heads=[S(midi=64)])
        short=bar(note(0,60),note(1,64))
        alt=yardstick.expanded_bars(dict(bars=[short],info={'events':[[a,b]]}))
        self.assertEqual([(n.on,n.pitch) for n in alt[0]],[(0,60),(.5,64),(1,60),(1.5,64)])
        for reference in ([short],alt):
            C,_,_=yardstick.compare((reference,[2]),([short],[2]),alt)
            self.assertEqual(C['exact'],1)
        wrong=bar(note(0,60),note(.5,64),note(1,60),note(1.5,65))
        C,_,_=yardstick.compare(([wrong],[2]),([short],[2]),alt)
        self.assertEqual(C['exact'],0)

    def test_silent_reference_not_exact_or_wrong(self):
        C,_,_=yardstick.compare(([bar(),bar(note(0,60))],[1,1]),([bar(note(0,61)),bar(note(0,60))],[1,1]),[bar(note(0,61)),bar(note(0,60))])
        self.assertEqual((C['bars'],C['silent_ref'],C['exact'],C['read']),(1,1,1,2))

    def test_timing_ceiling_cannot_invent_head(self):
        written=bar(note(.5,60),note(1,63))
        fixed=ceiling.ideal_time(bar(note(0,60),note(1,64)),written)
        self.assertEqual([(n.on,n.pitch) for n in fixed],[(0,60),(1,63)])
        self.assertFalse(ceiling.recover(bar(note(0,60),note(1,64)),fixed))

    def test_holdout_union(self):
        names=['op25no5','s141no6','s541no3','op13no8','s144no3','ol:1','ol:2','ol:3','ol:4']
        self.assertEqual(census.held_out(names,combined=True),set(names[:6]+names[-1:]))
        self.assertNotIn('op25no5',census.held_out(names, combined=False))

if __name__ == '__main__':
    unittest.main()
