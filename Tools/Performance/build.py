"""Compile the interpreter as a command line program, for training and tests. Output stays under Saved."""
import os, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT/'Saved/Performance/bin'
EXE = Path(os.environ.get('PIANOVIZ_PERFORM', OUT/'perform.exe'))      # another name keeps a build apart from the one in use


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    src = ROOT/'Source/PianoViz'
    files = [ROOT/'Tools/Performance/Perform.cpp']+[src/f'Performance/{n}.cpp' for n in ('Interpretation', 'InterpretationScore', 'InterpretationStyles', 'ScoreMap', 'ScorePerformer', 'ScoreRoute')]
    if EXE.exists() and EXE.stat().st_mtime > max(f.stat().st_mtime for f in files+list((src/'Performance').glob('*.h'))) and '-force' not in sys.argv:
        return 0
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
