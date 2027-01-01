"""How the evened piano (voicing=1) answers touch, pedals and crowds, and that the old one is untouched by it.

  python test_piano.py            a bank of made-up notes, so this runs anywhere
  python test_piano.py -bank      the same with Instrument/Felt.bank, and the whole keyboard at eight touches"""
import struct, subprocess, sys, tempfile, unittest
from pathlib import Path
import numpy as np
import bench

REAL = '-bank' in sys.argv
RATE = 48000
NEW, OLD = '1 voicing=1', '1'
ON, OFF, CC = 0x90, 0x80, 0xb0


def make_bank(path, seconds=4):
    """Decaying strings at the keys and strengths of the real bank, brighter when struck harder."""
    rng = np.random.default_rng(3); rows, sounds = [], []
    for key in range(22, 105, 2):
        f0, n = 440*2**((key-69)/12), seconds*32000
        t = np.arange(n)/32000
        for layer, slope in enumerate((2.6, 1.9, 1.3)):
            x = sum(h**-slope*np.exp(-t*(1+.25*h)*2**((key-60)/24))*np.sin(2*np.pi*f0*h*t+rng.uniform(0, 6)) for h in range(1, min(25, int(14000/f0)+1)))*np.minimum(1, t/.002)
            x /= abs(x).max()
            rows.append(struct.pack('<BBBBIIf', 0, key, layer, 0, n, 0, .5/np.sqrt((x[:5333]**2).mean())/3))
            sounds.append(np.repeat((x*26000).astype('<i2'), 2))
    with open(path, 'wb') as f:
        f.write(b'FELTPCM1'+struct.pack('<II', 32000, len(rows)))
        for head, x in zip(rows, sounds):
            f.write(head+x.tobytes())


def db(x): return 10*np.log10(np.mean(np.square(x))+1e-20)


class Piano(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); cls.n = 0
        if not REAL:
            make_bank(Path(cls.tmp.name)/'Felt.bank')
        cls.engine = bench.Bench('piano', bench.ROOT/'Instrument' if REAL else cls.tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls.engine.close(); cls.tmp.cleanup()

    def play(self, events, sound=NEW, end=None, steady=True):
        type(self).n += 1
        rows = ([(0, CC, 112, 127), (0, CC, 91, 0)] if steady else [])+list(events)+([(end, CC, 1, 0)] if end else [])
        path = Path(self.tmp.name)/f'{self.n}.txt'
        path.write_text(''.join(f'{t:.6f} {s} {a} {b}\n' for t, s, a, b in sorted(rows, key=lambda r: r[0])))
        x = self.engine.render(path, sound)
        self.assertTrue(np.isfinite(x).all()); self.assertLessEqual(abs(x).max(), 1)
        return x

    def at(self, x, a, b): return db(x[:, int(a*RATE):int(b*RATE)])

    def test_touch(self):
        """Every step of velocity is at least as loud as the one before and hardly ever duller, with no jump between two recordings."""
        for key in (33, 60, 84):
            level, bright = [], []
            for v in range(20, 127, 3):
                x = self.play([(.05, ON, key, v)], end=.5)[:, int(.05*RATE):int(.45*RATE)]
                p = (abs(np.fft.rfft(x*np.hanning(x.shape[1])))**2).sum(0); f = np.fft.rfftfreq(x.shape[1], 1/RATE)
                level.append(db(x)); bright.append(np.log2((p*f).sum()/p.sum()))
            self.assertGreater(np.diff(level).min(), 0 if REAL else -.4, f'key {key} gets softer'); self.assertLess(np.diff(level).max(), 3.2, f'key {key} jumps')
            self.assertGreater(np.diff(bright).min(), -.35, f'key {key} gets duller'); self.assertGreater(bright[-1], bright[0])

    def test_half_pedal(self):
        """The further the pedal is down, the more is left of a released note, without a switch on the way."""
        for key in (36, 60, 76):
            left = [self.at(self.play([(0, CC, 64, p), (.05, ON, key, 80), (.45, OFF, key, 0)], end=1.2), .8, 1) for p in range(0, 128, 8)]
            self.assertGreater(np.diff(left).min(), -.6, f'key {key}: {np.round(left, 1)}')
            self.assertGreater(left[-1]-left[0], 15)
            self.assertGreaterEqual(sum(left[0]+3 < x < left[-1]-3 for x in left), 2, 'no half pedal')

    def test_pedal_catches(self):
        """A pedal that comes down just after the release keeps what has not died yet: less than a held note, much more than none."""
        def left(pedal_at):
            return self.at(self.play([(.05, ON, 55, 90), (.5, OFF, 55, 0)]+([(pedal_at, CC, 64, 127)] if pedal_at else []), end=1.4), 1., 1.2)
        before, late, never = left(.45), left(.56), left(None)
        self.assertLess(late, before-1); self.assertGreater(late, never+15)

    def test_sostenuto(self):
        """It holds the keys that are down when it is pressed, and no others."""
        def left(key): return self.at(self.play([(.05, ON, key, 90)]*(key == 48)+[(.2, CC, 66, 127)]+[(.25, ON, key, 90)]*(key != 48)+[(.5, OFF, key, 0)], end=1.4), 1., 1.2)
        self.assertGreater(left(48), left(50)+15)

    def test_soft_pedal(self):
        """Una corda is softer and less bright, by degrees."""
        level, treble = [], []
        for p in (0, 50, 127):
            x = self.play([(0, CC, 67, p), (.05, ON, 60, 84)], end=.5)[:, int(.05*RATE):int(.45*RATE)]
            s = (abs(np.fft.rfft(x))**2).sum(0); f = np.fft.rfftfreq(x.shape[1], 1/RATE)
            level.append(db(x)); treble.append(10*np.log10(s[f > 1500].sum()/s.sum()))
        self.assertTrue(level[0] > level[1] > level[2]); self.assertTrue(treble[0] > treble[1] > treble[2])

    def test_repeats(self):
        """A key struck again and again stays a row of strikes of much the same strength, pedal or not."""
        for pedal in (0, 127):
            rows = [(0, CC, 64, pedal)]+[e for k in range(16) for e in ((.05+k*.09, ON, 64, 80), (.05+k*.09+.07, OFF, 64, 0))]
            x = self.play(rows, end=2); loud = [self.at(x, .05+k*.09, .05+k*.09+.07) for k in range(16)]
            self.assertLess(np.ptp(loud), 7 if pedal else 4, f'pedal {pedal}: {np.round(loud, 1)}')

    def test_crowd(self):
        """Soft notes sound in full after far more pedalled loud ones than there are voices, and nothing clicks."""
        rng = np.random.default_rng(1); loud, soft, t = [(0, CC, 64, 127)], [], .05
        for _ in range(170):
            key = int(rng.integers(36, 86)); loud += [(t, ON, key, 100), (t+.03, OFF, key, 0)]; t += .035
        for k in range(24):
            soft += [(t, ON, 60+k, 45), (t+.06, OFF, 60+k, 0)]; t += .05
        both, without, alone = self.play(loud+soft, end=t+.5), self.play(loud, end=t+.5), self.play([loud[0]]+soft, end=t+.5)
        n = min(x.shape[1] for x in (both, without, alone)); rest = both[:, :n]-without[:, :n]
        for s, _, _, v in soft[::2]:
            a = round(s*RATE); b = a+round(.045*RATE); x, y = alone[:, a:b].ravel(), rest[:, a:b].ravel()
            self.assertGreater(x@y/(x@x), .5)
        # A voice cut off leaves a step, which is treble that no string here has.
        quiet = both[:, :int((t-1.25)*RATE)]
        self.assertLess(abs(np.diff(quiet, 4)).max(), 3*abs(np.diff(self.play(loud[:120], end=5), 4)).max())

    def test_in_a_host(self):
        """Rates, block sizes, memory, wild events and the time blocks take, for both pianos."""
        for sound in (OLD, NEW):
            r = subprocess.run([str(bench.EXE), 'stress', sound], cwd=bench.ROOT/'Instrument' if REAL else self.tmp.name, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout)

    def test_old_stays(self):
        """voicing=0 written out, or any unknown name, is Neutral to the last sample."""
        rows = [(0, CC, 64, 90)]+[e for k in range(20) for e in ((.05+k*.1, ON, 40+2*k, 30+4*k), (.2+k*.1, OFF, 40+2*k, 0))]
        self.assertTrue(np.array_equal(self.play(rows, OLD, 3), self.play(rows, '1 voicing=0 later=3', 3)))
        self.assertFalse(np.array_equal(self.play(rows, OLD, 3), self.play(rows, NEW, 3)))

    @unittest.skipUnless(REAL, 'needs Felt.bank')
    def test_keyboard(self):
        """88 keys at eight touches: see keyboard.py."""
        import keyboard
        new, old = keyboard.report(keyboard.measure(NEW)), keyboard.report(keyboard.measure(OLD))
        self.assertEqual(new['softer_when_struck_harder'], 0); self.assertLess(new['darker_when_struck_harder'], 12)
        for k in ('key_step_db', 'worst_key_step_db', 'key_step_brightness', 'worst_key_step_brightness', 'out_of_tune_cents', 'fade_step_db'):
            self.assertLess(new[k], old[k], k)


if __name__ == '__main__':
    unittest.main(argv=[a for a in sys.argv if a != '-bank'])
