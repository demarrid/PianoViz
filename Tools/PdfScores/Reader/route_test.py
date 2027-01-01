"""Compile and run the checks of the playing order: python route_test.py"""
import subprocess, sys, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[2]/'Source/Vision'


FILES = [HERE/'route_test.cpp', SOURCE/'Performance/ScorePerformer.cpp', SOURCE/'Performance/ScoreRoute.cpp', SOURCE/'Performance/Strokes.cpp']


def run():
    if sys.platform != 'win32':                       # the same checks on Linux or macOS
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp)/'route'
            if subprocess.run(['g++', '-std=c++20', '-O2', f'-I{SOURCE}', *map(str, FILES), '-o', str(exe)]).returncode:
                return 1
            return subprocess.run([str(exe)]).returncode
    vswhere = 'C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe'
    vs = subprocess.check_output([vswhere, '-latest', '-products', '*', '-property', 'installationPath'], text=True).strip()
    with tempfile.TemporaryDirectory() as tmp:
        exe, bat = Path(tmp)/'route.exe', Path(tmp)/'build.bat'
        bat.write_text(f'@call "{vs}\\VC\\Auxiliary\\Build\\vcvars64.bat" >nul\n'
                       f'cl /nologo /std:c++20 /EHsc /W4 /wd4244 /wd4267 /I"{SOURCE}" {" ".join(chr(34)+str(f)+chr(34) for f in FILES)} /Fo"{tmp}\\\\" /Fe"{exe}"\n')
        r = subprocess.run(['cmd', '/c', str(bat)], capture_output=True, text=True)
        if r.returncode:
            print(r.stdout[-4000:], r.stderr[-2000:])
            return 1
        r = subprocess.run([str(exe)], capture_output=True, text=True)
        print(r.stdout.strip())
        return r.returncode


if __name__ == '__main__':
    sys.exit(run())
