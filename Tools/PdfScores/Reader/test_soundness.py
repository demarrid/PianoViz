"""soundness.py on a hand-made variation: continuous right-hand triplets, one bar read with a false head.
python test_soundness.py"""
import struct, tempfile, unittest
from pathlib import Path
import soundness

FIGURE = [72, 76, 79, 76, 72, 67]
STEPS = ['C', 'C', 'D', 'D', 'E', 'F', 'F', 'G', 'G', 'A', 'A', 'B']


def xml_note(pitch, dur, div, staff, voice, chord=False, tup=False):
    step = STEPS[pitch % 12]
    alter = '<alter>1</alter>' if step in ('C', 'D', 'F', 'G', 'A') and pitch % 12 in (1, 3, 6, 8, 10) else ''
    t = '<time-modification><actual-notes>3</actual-notes><normal-notes>2</normal-notes></time-modification>' if tup else ''
    return (f'<note>{"<chord/>" if chord else ""}<pitch><step>{step}</step>{alter}<octave>{pitch//12-1}</octave></pitch>'
            f'<duration>{dur}</duration><voice>{voice}</voice>{t}<staff>{staff}</staff></note>')


def reading(bars, path):
    """bars: [(right hand [(pitch, chord?)], left hand [pitch, pitch])] in 2/4, right hand in triplet eighths."""
    div = 6
    out = ['<?xml version="1.0"?><score-partwise><part id="P1">']
    for k, (rh, lh) in enumerate(bars):
        out.append(f'<measure number="{k+1}">')
        if k == 0:
            out.append(f'<attributes><divisions>{div}</divisions><key><fifths>0</fifths></key><time><beats>2</beats><beat-type>4</beat-type></time><staves>2</staves></attributes>')
        for p, chord in rh:
            out.append(xml_note(p, 2, div, 1, 1, chord, True))
        out.append(f'<backup><duration>{2*div}</duration></backup>')
        for p in lh:
            out.append(xml_note(p, div, div, 2, 2))
        if k == len(bars)-1:
            out.append('<barline location="right"><bar-style>light-heavy</bar-style></barline>')
        out.append('</measure>')
    out.append('</part></score-partwise>')
    path.write_text(''.join(out))
    return path


def midi(bars, path):
    """A type 1 file, one track a hand, 480 ticks a quarter, 2/4."""
    def var(n):
        b = [n & 127]
        n >>= 7
        while n:
            b.append(128 | (n & 127))
            n >>= 7
        return bytes(reversed(b))

    def track(events):
        data, now = b'', 0
        for t, msg in sorted(events, key=lambda e: (e[0], e[1][0] == 0x90)):
            data += var(t-now)+bytes(msg)
            now = t
        data += b'\x00\xff\x2f\x00'
        return b'MTrk'+struct.pack('>I', len(data))+data
    rh, lh = [(0, (0xff, 0x58, 4, 2, 2, 24, 8))], []
    for k, (r, l) in enumerate(bars):
        t0 = k*960
        for i, p in enumerate(r):
            rh += [(t0+i*160, (0x90, p, 80)), (t0+i*160+160, (0x80, p, 0))]
        for i, p in enumerate(l):
            lh += [(t0+i*480, (0x90, p, 70)), (t0+i*480+480, (0x80, p, 0))]
    body = track(rh)+track(lh)
    path.write_bytes(b'MThd'+struct.pack('>IHHH', 6, 1, 2, 480)+body)
    return path


class Soundness(unittest.TestCase):
    def test_unaligned_bar_is_not_an_agreement(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as folder:
            f = Path(folder)
            score = reading([([(p, False) for p in FIGURE], [48, 55])], f/'001.musicxml')
            with patch.object(soundness.bench, 'align', return_value=[]):
                report, _ = soundness.judge([f], [score], show=False)
            self.assertFalse(report['bars'][0]['agrees'])

    def test_false_head_and_sound_bars(self):
        tmp = Path(tempfile.mkdtemp())
        clean = [(FIGURE, [48, 55]) for _ in range(8)]
        read = [([(p, False) for p in FIGURE], [48, 55]) for _ in range(8)]
        read[4] = ([(p, False) for p in FIGURE[:2]] + [(79, False), (86, True)] + [(p, False) for p in FIGURE[3:]], [48, 55])
        page = reading(read, tmp/'001.musicxml')
        a = midi(clean, tmp/'a.mid')
        b = midi([(FIGURE if k != 2 else FIGURE[:5]+[69], l) for k, (_, l) in enumerate(clean)], tmp/'b.mid')   # an edition differs in bar 3
        report, analysis = soundness.judge([tmp], [a, b], show=False)
        bars = {r['bar']: r for r in report['bars']}
        self.assertFalse(bars[5]['sound'])
        self.assertIn('extra note', bars[5]['findings'][0])
        self.assertEqual(bars[5]['extra'], [(.667, 86)])
        self.assertTrue(all(bars[k]['sound'] and bars[k]['agrees'] for k in bars if k != 5))
        self.assertTrue(bars[3]['disputed'])
        self.assertEqual(report['summary'][0]['extra'], 1)
        self.assertEqual(report['summary'][0]['disputed'], len(bars[3]['disputed']))
        self.assertEqual(report['summary'][0]['habits'][0], 'triplet eighths')
        self.assertTrue(analysis['chords'])


if __name__ == '__main__':
    unittest.main()
