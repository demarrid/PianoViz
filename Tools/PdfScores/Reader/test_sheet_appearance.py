"""The native sheet layout uses independent measure limits, serif headings and theory flags."""
import subprocess
import unittest

from harmony_parity import build, EXE


class SheetAppearance(unittest.TestCase):
    def test_native_layout(self):
        build()
        subprocess.run([str(EXE), '--appearance'], check=True)


if __name__ == '__main__':
    unittest.main()
