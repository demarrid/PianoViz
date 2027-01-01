"""Pages of a PDF as grey pictures, whichever PDF library is installed.

PyMuPDF is used when it is there, as in the environment the reader was measured with. It is under the AGPL, so the
download for players has pypdfium2 (Apache 2.0 and BSD) in its place. The two draw the same page with slightly
different edges. Nothing else in the reader may open a PDF."""
from pathlib import Path
import numpy as np

LONG = 3508                                            # pixels of the longer side, the size the evidence was made for


def library():
    """The name of the library in use."""
    try:
        import pymupdf
        return 'pymupdf'
    except ImportError:
        import pypdfium2
        return 'pypdfium2'


class Pages:
    """with Pages(pdf) as doc: len(doc), doc.grey(0)"""

    def __init__(self, pdf, library_name=None):
        self.kind = library_name or library()
        if self.kind == 'pymupdf':
            import pymupdf
            self.doc = pymupdf.open(pdf)
        else:
            import pypdfium2
            self.doc = pypdfium2.PdfDocument(str(pdf))

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.doc.close()

    def __len__(self):
        return len(self.doc)

    def grey(self, i, long=LONG):
        """Page i, counted from 0, as height by width bytes, white paper at 255."""
        page = self.doc[i]
        if self.kind == 'pymupdf':
            import pymupdf
            z = long/max(page.rect.width, page.rect.height)
            pix = page.get_pixmap(matrix=pymupdf.Matrix(z, z), colorspace=pymupdf.csGRAY)
            return np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.stride)[:, :pix.width].copy()
        z = long/max(page.get_size())
        try:
            bitmap = page.render(scale=z, grayscale=True, draw_annots=True)
            out = bitmap.to_numpy()
            return (out[..., 0] if out.ndim == 3 else out).copy()
        finally:
            page.close()


def picture(path):
    """A grey picture from a file. cv2.imread cannot open a path with an accent in it on Windows, such as a user name."""
    import cv2
    return cv2.imdecode(np.fromfile(str(path), np.uint8), 0)


def keep(path, image):
    """Writes a picture, for the same reason without cv2.imwrite."""
    import cv2
    cv2.imencode(Path(path).suffix, image)[1].tofile(str(path))
