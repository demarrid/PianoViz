"""Both PDF libraries must give pages of the same size that show the same ink."""
import importlib.util
import tempfile
import unittest
from pathlib import Path
import numpy as np
import pdfpages


def sample(path, width=595, height=842):
    """A page with staff lines and a few marks, written by hand so that no library is trusted to make it."""
    body = ['0 g 0 G 0.8 w'] + [f'60 {700-60*s-7*k} m 535 {700-60*s-7*k} l S' for s in range(4) for k in range(5)]
    body += [f'{90+40*k} {690-60*(k % 4)} 7 5 re f' for k in range(10)]
    stream = '\n'.join(body).encode()
    parts = [b'<</Type/Catalog/Pages 2 0 R>>', b'<</Type/Pages/Kids[3 0 R]/Count 1>>',
             f'<</Type/Page/Parent 2 0 R/MediaBox[0 0 {width} {height}]/Contents 4 0 R>>'.encode(),
             b'<</Length %d>>stream\n' % len(stream)+stream+b'\nendstream']
    out, at = b'%PDF-1.4\n', []
    for n, p in enumerate(parts, 1):
        at.append(len(out)); out += b'%d 0 obj\n' % n+p+b'\nendobj\n'
    start = len(out)
    out += b'xref\n0 5\n0000000000 65535 f \n'+b''.join(b'%010d 00000 n \n' % a for a in at)
    path.write_bytes(out+b'trailer<</Size 5/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF' % start)


class Both(unittest.TestCase):
    def setUp(self):
        self.have = [k for k in ('pymupdf', 'pypdfium2') if importlib.util.find_spec(k)]
        if not self.have:
            self.skipTest('no PDF library')
        self.folder = tempfile.TemporaryDirectory()
        self.pdf = Path(self.folder.name)/'page é.pdf'
        sample(self.pdf)

    def tearDown(self):
        if self.have:
            self.folder.cleanup()

    def test_size_and_ink(self):
        for kind in self.have:
            with self.subTest(kind), pdfpages.Pages(self.pdf, kind) as doc:
                self.assertEqual(len(doc), 1)
                page = doc.grey(0)
                self.assertLessEqual(abs(max(page.shape)-3508), 1)
                self.assertEqual(page.dtype, np.uint8)
                self.assertEqual(int(page[5, 5]), 255)
                self.assertLess(int(page.min()), 40)

    def test_alike(self):
        if len(self.have) < 2:
            self.skipTest('only one PDF library')
        pages = []
        for kind in self.have:
            with pdfpages.Pages(self.pdf, kind) as doc:
                pages.append(doc.grey(0).astype(int))
        h, w = (min(p.shape[k] for p in pages) for k in (0, 1))
        a, b = (p[:h, :w] for p in pages)
        self.assertLess(np.mean(abs(a-b) > 128), .004)


if __name__ == '__main__':
    unittest.main()
