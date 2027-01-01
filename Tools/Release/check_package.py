"""Look through a packaged Vision before anyone gets it.

    python Tools/Release/check_package.py Release/Stage/Windows

Fails when a file is in it that shipped.txt does not name, when one that must be there is missing, and when anything of the
private experiments got in: by name, by content, or as a word inside the program. Prints what the package is made of.
"""
import fnmatch
import hashlib
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
# Never in a package, wherever they lie and whatever row might name them.
NEVER = ['*.pdb', '*interpretation.model', '*rhythm-model.bin', '*.npz', '*test_*.py', '*learn.py', '*.mid', '*.midi', '*.wav', '*.mp3', '*.flac', '*.m4a',
         '*.mp4', '*.mkv', '*.webm', '*.pfx', '*.p12', '*.env', '*/private/*', 'private/*', '*/saved/*', '*.pdf', '*.musicxml', '*.mxl', '*.log']
# Only a build with the private experiments holds this (VisionPaths::Private).
PRIVATE_WORDS = ['Private/ENABLED']


def rows():
    for line in (HERE/'shipped.txt').read_text(encoding='utf-8').splitlines():
        if line.strip() and not line.startswith('#'):
            pattern, what = line[1:].split('|')
            yield pattern.strip(), what.strip(), line[0] == '!'


def fits(name, pattern):
    """fnmatch, but a single star stays inside one folder."""
    expression = ''.join('.*' if part == '**' else '[^/]*' if part == '*' else re.escape(part) for part in re.split(r'(\*\*|\*)', pattern))
    return re.fullmatch(expression, name, re.I) is not None


def private_files():
    """SHA-256 of what Keep-Private.ps1 keeps on the maintainer's PC, when this is that PC."""
    folder = ROOT/'Private'
    return {hashlib.sha256(f.read_bytes()).hexdigest(): f.relative_to(folder).as_posix() for f in folder.rglob('*') if f.is_file() and f.stat().st_size > 64} if folder.is_dir() else {}


def check(app):
    problems, sizes, known = [], Counter(), list(rows())
    files = {f.relative_to(app).as_posix(): f for f in app.rglob('*') if f.is_file()}
    private = private_files()
    for name, file in sorted(files.items()):
        if any(fnmatch.fnmatch(name.lower(), bad) for bad in NEVER):
            problems.append(f'must not ship: {name}')
            continue
        what = next((w for p, w, _ in known if fits(name, p)), None)
        if what is None:
            problems.append(f'not in shipped.txt: {name}')
            continue
        sizes[what] += file.stat().st_size
        if private and file.stat().st_size < 64 << 20 and hashlib.sha256(file.read_bytes()).hexdigest() in private:
            problems.append(f'is a private file under another name: {name}')
        if name.endswith('.json') and b'"recording"' in file.read_bytes():
            problems.append(f'is fitted to a recording: {name}')
    for pattern, what, needed in known:
        if needed and not any(fits(name, pattern) for name in files):
            problems.append(f'missing: {pattern} ({what})')
    for name, file in files.items():
        if name.lower().endswith('shipping.exe'):
            program = file.read_bytes()
            problems += [f'the program was built with the private experiments: it says "{w}"' for w in PRIVATE_WORDS if w.encode('utf-16-le') in program or w.encode() in program]
    return problems, sizes, files


if __name__ == '__main__':
    if len(sys.argv) != 2 or not Path(sys.argv[1]).is_dir():
        sys.exit(__doc__)
    found, made_of, every = check(Path(sys.argv[1]))
    for part, size in made_of.most_common():
        print(f'{size/1e6:10.1f} MB  {part}')
    print(f'{sum(made_of.values())/1e6:10.1f} MB  in {len(every)} files')
    for problem in found:
        print('PROBLEM', problem)
    sys.exit(1 if found else 0)
