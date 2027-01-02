"""The game's Harmony.cpp against theory.py on the passages of test_theory.py and on any MusicXML files given.
python harmony_parity.py [score.musicxml ...]

Builds harmony_test (g++ or clang++ elsewhere, MSVC on Windows) into Intermediate, writes each passage in the importer's
sheet format, and compares chords, numerals, keys, cadences, figurations and hemiolas. Exit status 1 on any difference."""
import subprocess, sys, tempfile
from pathlib import Path
import theory as T

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SOURCE = ROOT/'Source/Vision'
EXE = ROOT/('Intermediate/harmony_test.exe' if sys.platform == 'win32' else 'Intermediate/harmony_test')
FILES = [HERE/'harmony_test.cpp', SOURCE/'Notation/Harmony.cpp', SOURCE/'Notation/Engraver.cpp']
SPELL = [(0, 0), (0, 1), (1, 0), (2, -1), (2, 0), (3, 0), (3, 1), (4, 0), (5, -1), (5, 0), (6, -1), (6, 0)]
LINES = {'plain': 0, 'double': 1, 'end': 2, 'heavy': 6}


def build():
    inputs = FILES + [SOURCE/'Notation/Harmony.h', SOURCE/'Notation/Engraver.h', SOURCE/'Notation/ScoreText.h', SOURCE/'Performance/ScorePerformer.h']
    if EXE.exists() and EXE.stat().st_mtime > max(f.stat().st_mtime for f in inputs):
        return
    EXE.parent.mkdir(exist_ok=True)
    if sys.platform != 'win32':
        subprocess.run(['g++', '-std=c++20', '-O2', '-Wall', '-Wextra', '-Wno-unused-parameter', f'-I{SOURCE}', *map(str, FILES), '-o', str(EXE)], check=True)
        return
    vswhere = 'C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe'
    vs = subprocess.check_output([vswhere, '-latest', '-products', '*', '-property', 'installationPath'], text=True).strip()
    with tempfile.TemporaryDirectory() as tmp:
        bat = Path(tmp)/'build.bat'
        bat.write_text(f'@call "{vs}\\VC\\Auxiliary\\Build\\vcvars64.bat" >nul\n'
                       f'cl /nologo /O2 /std:c++20 /EHsc /W4 /utf-8 /wd4244 /wd4267 /wd4100 /I"{SOURCE}" {" ".join(chr(34)+str(f)+chr(34) for f in FILES)} /Fo"{tmp}\\\\" /Fe"{EXE}"\n')
        r = subprocess.run(['cmd', '/c', str(bat)], capture_output=True, text=True)
        print('\n'.join(l for l in r.stdout.splitlines() if 'error' in l or 'warning' in l)[:3000])
        r.check_returncode()


def sheet(tones, measures):
    """The importer's -Sheet text (ScoreText.h) for these notes: one bar and one note a line."""
    out = ['page 0']
    for k, m in enumerate(measures):
        meter = 4*m.meter[0]/m.meter[1] if m.meter else 0
        den = m.meter[1] if m.meter else 4
        repeat = int(m.line == 'repeat')
        out.append(f'bar {m.start:.5f} {m.length:.5f} {den} {m.fifths} {meter:.4f} 0 {repeat} 2 0 0 0 0 0 {LINES.get(m.line, 0)} 0 0.00 {int(k == 0)} 0')
    for t in tones:
        step, alter = SPELL[t.pitch % 12]
        out.append(f'note {t.on:.5f} {t.dur:.5f} {t.pitch} {step} {t.pitch//12-1} {alter} {t.staff} {1+t.staff} -1 -1 0 1 1 0 0 0 0 0 -1 {t.bar} 0 -1 0 0 0 0 0 0 0 0 0 0 0 99.0')
    return '\n'.join(out)+'\n'


def native(tones, measures, *options):
    build()
    with tempfile.TemporaryDirectory() as tmp:
        src, dst = Path(tmp)/'in.sheet', Path(tmp)/'out.txt'
        src.write_text(sheet(tones, measures))
        subprocess.run([str(EXE), str(src), str(dst), *options], check=True)
        return parse(dst.read_text(encoding='utf-8'))


def parse(text):
    out = dict(keys=[], chords=[], figurations=[], hemiolas=[], keysure=[], sure=[], closes=[], roles=[])
    for line in text.splitlines():
        w = line.split(' ')
        if w[0] == 'key':
            out['keys'].append(w[1])
        elif w[0] == 'chord':
            out['chords'].append((int(w[1]), round(float(w[2]), 3), round(float(w[3]), 3), w[4], w[5], w[6], w[7], '' if w[8] == '-' else w[8]))
        elif w[0] == 'figuration':
            head, rest, name = line.split(' | ')
            h = head.split()
            share, texture, tshare, *division = rest.split()
            out['figurations'].append((int(h[1]), int(h[2]), int(h[3]), tuple(map(int, h[4:])), round(float(share), 2), int(texture), (division or [''])[0], name))
        elif w[0] == 'hemiola':
            out['hemiolas'].append((int(w[1]), int(w[2])))
        elif w[0] in ('keysure', 'sure'):
            out[w[0]].append(tuple(map(float, w[1:])))
        elif w[0] == 'close':
            out['closes'].append((w[1], *map(float, w[2:])))
        elif w[0] == 'role':
            out['roles'].append((round(float(w[1]), 3), int(w[2]), int(w[3]), ' '.join(w[4:])))
    return out


def python(tones, measures, fine=False):
    an = T.analyse(tones, measures, fine)
    return dict(keys=[T.key_name(k) for k in an.keys],
                chords=[(c.bar, round(c.start-measures[c.bar].start, 3), round(c.end-c.start, 3), c.symbol, c.numeral, T.key_name(c.key), c.function, c.cadence)
                        for c in an.chords if c.root >= 0],
                figurations=[(f.section[0], f.section[1], f.staff, tuple(f.pattern), round(round(f.share, 3), 2), f.texture, f.division, f.name) for f in an.figurations],
                hemiolas=[tuple(h) for h in an.hemiolas],
                keysure=[(i, x) for i, x in enumerate(an.key_sure)], sure=[(c.sure, c.tension) for c in an.chords if c.root >= 0],
                closes=[(x.kind, *(an.chords[k].start for k in (x.chord, x.dominant, x.prepare)), x.sure, x.weight) for x in an.closes],
                roles=sorted((round(t.on, 3), t.pitch, t.staff, an.nonchord[id(t)]) for t in tones if id(t) in an.nonchord))


def same(a, b):
    """Equal, and numbers within what the last digit of the text leaves open."""
    if isinstance(a, (list, tuple)):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return abs(a-b) < 2e-3 if isinstance(a, float) or isinstance(b, float) else a == b


def passages():
    import test_cadences, test_theory as X
    cases = {f'cadences/{k}': v for k, v in test_cadences.CASES.items()}
    for name, f in vars(X).items():
        if name.startswith('test_') and name != 'test_xml_round':
            made = []
            real = X.piece
            X.piece = lambda *a, **k: made.append(real(*a, **k)) or made[-1]
            try:
                f()
            except AssertionError:
                pass
            finally:
                X.piece = real
            for k, m in enumerate(made):
                cases[f'{name}/{k}'] = m
    return cases


def main(files):
    build()
    subprocess.run([str(EXE), '--appearance'], check=True)
    cases = passages()
    for f in files:
        cases[f] = T.read_xml_measures(f)
    bad = 0
    for name, (tones, measures) in cases.items():
        sheet_, played = (python(tones, measures), native(tones, measures)), (python(tones, measures, True), native(tones, measures, 'played'))
        for a, b, part in [(*sheet_, part) for part in sheet_[0]]+[(*played, part) for part in ('chords', 'sure', 'closes', 'roles')]:
            if part == 'roles':
                b[part].sort()
            if not same(a[part], b[part]):
                bad += 1
                print(name, part)
                print('  python', a[part][:8])
                print('  native', b[part][:8])
    print(f'{len(cases)} passages, {bad} differences')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
