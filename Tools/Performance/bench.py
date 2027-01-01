"""The sound engine without the plugin around it, for work that needs thousands of renders."""
import os, subprocess, sys, tempfile, threading
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
HOME = ROOT/'Saved/Sound'
EXE = Path(os.environ.get('FELT_BENCH', HOME/('bin/bench.exe' if sys.platform == 'win32' else 'bin/bench')))
_one = threading.Lock()                                    # engines started together would hold each other's pipes open


def build(force=False):
    if 'FELT_BENCH' in os.environ:
        return                                             # an earlier engine, kept for comparison
    src = [ROOT/'Instrument'/n for n in ('Bench.cpp', 'Engine.h', 'Stage.h', 'Seats.h', 'Sound.h', 'Patches.h', 'AcousticBank.h', 'Piano.h', 'Voicing.h', 'Simd.h')]
    if EXE.exists() and EXE.stat().st_mtime > max(f.stat().st_mtime for f in src) and not force:
        return
    EXE.parent.mkdir(parents=True, exist_ok=True)
    if sys.platform != 'win32':
        # The switches of CMakeLists.txt. ARM needs none for its vectors.
        import platform
        fast = ['-mavx2', '-mfma'] if platform.machine() in ('x86_64', 'AMD64') else []
        r = subprocess.run([os.environ.get('CXX', 'c++'), '-std=c++17', '-O2', *fast, '-ffast-math', '-fno-finite-math-only', str(src[0]), '-o', str(EXE)], capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError(r.stderr[-5000:])
        return
    vs = subprocess.check_output(['C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe', '-latest', '-products', '*', '-property', 'installationPath'], text=True).strip()
    with tempfile.TemporaryDirectory() as tmp:
        bat = Path(tmp)/'build.bat'
        bat.write_text(f'@call "{vs}\\VC\\Auxiliary\\Build\\vcvars64.bat" >nul\ncl /nologo /std:c++17 /O2 /arch:AVX2 /fp:fast /D_CRT_SECURE_NO_WARNINGS /EHsc /W3 /utf-8 "{src[0]}" /Fo"{tmp}\\\\" /Fe"{EXE}"\n')
        r = subprocess.run(['cmd', '/c', str(bat)], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stdout[-5000:]+r.stderr[-2000:])


class Bench:
    """One running engine, with the Felt.bank of a folder. Not for several threads at once."""
    def __init__(self, name='0', folder=ROOT/'Instrument'):
        with _one:
            build()
            self.p = subprocess.Popen([str(EXE), 'serve'], cwd=folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        if (Path(folder)/'Felt.bank').exists():
            self.p.stdout.readline()                       # without the bank the modelled strings play, and nothing is said
        self.out = Path(tempfile.gettempdir())/f'felt-{os.getpid()}-{name}.f32'

    def render(self, events, sound='1'):
        """Stereo at 48 kHz, (2, n). `limited` tells how often the limiter had to hold the level."""
        self.p.stdin.write(f'{events}\t{self.out}\t{sound}\n'); self.p.stdin.flush()
        said = self.p.stdout.readline().split()
        if not said or said[0] != 'done':
            raise RuntimeError(f'The engine refused {sound}')
        self.limited = float(said[1])
        return np.fromfile(self.out, '<f4').reshape(-1, 2).T

    def close(self):
        self.p.stdin.write('quit\n'); self.p.stdin.flush(); self.p.wait(10); self.p.stdin.close(); self.p.stdout.close(); self.out.unlink(missing_ok=True)


if __name__ == '__main__':
    import sys
    build('-force' in sys.argv)
    if '-load' in sys.argv:
        subprocess.run([str(EXE), 'load'], cwd=ROOT/'Instrument')
