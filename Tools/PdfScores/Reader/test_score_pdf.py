"""The PDF that the game writes opens in another program, with its pages, letters and ink.
python test_score_pdf.py    needs a C++ compiler called g++ or clang++, and pypdfium2"""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT/'Source/Vision'
COMPILER = shutil.which('g++') or shutil.which('clang++')


def sheet(bars):
    """Quarters up and down a scale, one bar to a line of four."""
    rows = ['page 0']
    rows += [f'bar {4*b} 4 4 0 4 0 0 2 0 0 0 0 0 0 0 0 0 0' for b in range(bars)]
    steps = [0, 2, 4, 5, 7, 9, 11, 12]
    for i in range(4*bars):
        up = steps[i % 8]
        for staff, base in ((0, 60), (1, 48)):
            step = i % 8
            rows.append(f'note {i} 1 {base+up} {step % 7} {base//12-1+step//7} 0 {staff} 0 {staff} 2 0 1 1 0 0 0 0 0 {2*i+staff} {i//4} 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0')
    rows += ['slur 0 6 1', 'sign 0 0 0 0 0 1 0 Andante cantabile é']
    return '\n'.join(rows)+'\n'


@unittest.skipUnless(COMPILER, 'no C++ compiler')
class ScorePdf(unittest.TestCase):
    def test_opens_with_pages_text_and_ink(self):
        import numpy as np
        import pypdfium2 as pdfium
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            files = [Path(__file__).with_name('score_pdf_test.cpp'), SOURCE/'Notation/ScorePdf.cpp', SOURCE/'Notation/Engraver.cpp']
            subprocess.run([COMPILER, '-std=c++20', '-O1', '-Wall', '-Wextra', f'-I{SOURCE}', *map(str, files), '-o', str(tmp/'write')], check=True)
            (tmp/'in.sheet').write_text(sheet(120), encoding='utf-8')
            subprocess.run([str(tmp/'write'), str(tmp/'in.sheet'), str(tmp/'out.pdf'), str(ROOT/'Content/Fonts'), 'Étude No. 1'], check=True)
            doc = pdfium.PdfDocument(tmp/'out.pdf')
            self.assertGreater(len(doc), 1)
            self.assertEqual(doc.get_metadata_dict()['Title'], 'Étude No. 1')
            self.assertIn('Étude No. 1', doc[0].get_textpage().get_text_range())
            self.assertIn('2', doc[1].get_textpage().get_text_range())
            for page in doc:
                ink = np.asarray(page.render(scale=1.5, grayscale=True).to_numpy()) < 128
                self.assertGreater(ink.mean(), .005)
                self.assertLess(ink.mean(), .25)
            doc.close()


if __name__ == '__main__':
    unittest.main()
