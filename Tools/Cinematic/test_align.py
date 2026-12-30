"""Synthetic attack timing regression. No input files or audio device needed."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import wave
import numpy as np
import align


class AlignmentTest(unittest.TestCase):
    def test_tempo_change_and_lead_in(self):
        rng = np.random.default_rng(50)
        gaps = rng.uniform(.15, .45, 65)
        written = np.cumsum(gaps)
        played = 1.65 + np.cumsum(gaps * np.linspace(.72, 1.32, len(gaps)))
        signal = np.zeros(round((played[-1]+1)*align.RATE))
        notes = []
        for i, (at, onset) in enumerate(zip(written, played)):
            for pitch in rng.integers(43, 85, 1 + int(i % 3 == 0)):
                notes.append((at, pitch))
                sample = round(onset*align.RATE)
                t = np.arange(4800)/align.RATE
                phase = 2*np.pi*t*440*2**((pitch-69)/12)
                signal[sample:sample+len(t)] += np.exp(-8*t)*(np.sin(phase)+.4*np.sin(phase*2))
        with TemporaryDirectory() as folder:
            path = Path(folder)/"attack test.wav"
            with wave.open(str(path), "wb") as wav:
                wav.setparams((1, 2, align.RATE, 0, "NONE", ""))
                wav.writeframes((signal*5200).astype("<i2").tobytes())
            points = align.match(notes, *align.analyse(path, path.parent))
            cached = align.match(notes, *align.analyse(path, path.parent))
        np.testing.assert_array_equal(points, cached)
        np.testing.assert_allclose(points[:, 0], written)
        self.assertTrue((np.diff(points[:, 1]) > 0).all())
        error = abs(points[:, 1]-played)
        print("Median, 95th percentile and worst error (ms)", np.percentile(error*1000, [50, 95, 100]))
        self.assertLess(np.percentile(error, 95), .06)

    def test_wrong_recording(self):
        rng = np.random.default_rng(65)
        notes = [(i*.25, rng.integers(28, 96)) for i in range(50)]
        noise = rng.normal(0, .05, align.RATE*13)
        with self.assertRaisesRegex(ValueError, "Weak pitch match"):
            align.match(notes, *align.features(noise))

    def test_silence_and_short_score(self):
        with self.assertRaises(ValueError):
            align.features(np.zeros(12000))
        with self.assertRaises(ValueError):
            align.groups([(0, 53), (0, 64), (1, 55)])


if __name__ == "__main__":
    unittest.main()
