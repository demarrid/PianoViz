"""Compile the interpreter as a command line program, for training and tests. Output stays under Saved.
On Windows with Visual C++, elsewhere with the C++ compiler named by CXX, or c++."""
import os, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT/'Saved/Performance/bin'
EXE = Path(os.environ.get('VISION_PERFORM', OUT/('perform.exe' if sys.platform == 'win32' else 'perform')))      # another name keeps a build apart from the one in use


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    src = ROOT/'Source/Vision'
    files = [ROOT/'Tools/Performance/Perform.cpp']+[src/f'Performance/{n}.cpp' for n in ('Interpretation', 'InterpretationScore', 'InterpretationStyles', 'InterpretationHarmony', 'Strokes', 'ScoreMap', 'ScorePerformer', 'ScoreRoute')]+[src/f'Notation/{n}.cpp' for n in ('Harmony', 'Engraver')]
    if EXE.exists() and EXE.stat().st_mtime > max(f.stat().st_mtime for f in files+list((src/'Performance').glob('*.h'))+list((src/'Notation').glob('*.h'))) and '-force' not in sys.argv:
        return 0
    if sys.platform != 'win32':
        with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(4) as pool:
            cxx = os.environ.get('CXX', 'c++')
            objects = [Path(tmp)/f'{f.stem}.o' for f in files]
            made = list(pool.map(lambda q: subprocess.run([cxx, '-std=c++20', '-O2', '-Wall', '-Wextra', '-Werror', f'-I{src}', '-c', str(q[0]), '-o', str(q[1])], capture_output=True, text=True), zip(files, objects)))
            if not any(r.returncode for r in made):
                fresh = EXE.with_name(f'{EXE.name}.{os.getpid()}')                 # another test may be running or building the same program
                made.append(subprocess.run([cxx, *map(str, objects), '-o', str(fresh)], capture_output=True, text=True))
                if not made[-1].returncode:
                    fresh.replace(EXE)
            for r in made:
                print(r.stdout[-6000:]+r.stderr[-6000:], end='')
            return max(r.returncode for r in made)
    vswhere = 'C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe'
    vs = subprocess.check_output([vswhere, '-latest', '-products', '*', '-property', 'installationPath'], text=True).strip()
    with tempfile.TemporaryDirectory() as tmp:
        bat = Path(tmp)/'build.bat'
        bat.write_text(f'@call "{vs}\\VC\\Auxiliary\\Build\\vcvars64.bat" >nul\n'
                       f'cl /nologo /std:c++20 /O2 /arch:AVX2 /D_CRT_SECURE_NO_WARNINGS /EHsc /W4 /WX /wd4458 /utf-8 /MP /I"{src}" {" ".join(chr(34)+str(f)+chr(34) for f in files)} /Fo"{tmp}\\\\" /Fe"{EXE}"\n')
        r = subprocess.run(['cmd', '/c', str(bat)], capture_output=True, text=True)
        if r.returncode:
            print(r.stdout[-6000:], r.stderr[-2000:])
        return r.returncode


if __name__ == '__main__':
    sys.exit(build())
