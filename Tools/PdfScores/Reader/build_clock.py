"""Compile the clock search for the experiments. Output stays under Saved."""
import subprocess, sys, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent
OUT = HERE.parents[2]/'Saved/Omr/clock/bin'


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    if sys.platform != 'win32':                       # the same search for checks on Linux or macOS
        lib = OUT/'libclocksearch.so'
        return subprocess.run(['g++', '-std=c++17', '-O2', '-shared', '-fPIC', str(HERE/'clocksearch.cpp'), '-o', str(lib)]).returncode
    vswhere = 'C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe'
    vs = subprocess.check_output([vswhere, '-latest', '-products', '*', '-property', 'installationPath'], text=True).strip()
    dll = OUT/'clocksearch.dll'
    with tempfile.TemporaryDirectory() as tmp:
        bat = Path(tmp)/'build.bat'
        bat.write_text(f'@call "{vs}\\VC\\Auxiliary\\Build\\vcvars64.bat" >nul\n'
                       f'cl /nologo /std:c++17 /O2 /EHsc /W4 /LD "{HERE/"clocksearch.cpp"}" /Fo"{tmp}\\\\" /Fe"{dll}" /link /IMPLIB:"{tmp}\\c.lib"\n')
        r = subprocess.run(['cmd', '/c', str(bat)], capture_output=True, text=True)
        print(r.stdout[-3000:], r.stderr[-2000:])
        return r.returncode


if __name__ == '__main__':
    sys.exit(build())
