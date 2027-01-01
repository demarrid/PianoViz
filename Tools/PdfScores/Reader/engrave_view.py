"""Draw what the game's engraver makes of an imported score, without the game.
engrave_view.py in.sheet out.png [width=130] [space=16] [systems=0-5] [source] [plain]"""
import subprocess, sys, tempfile
from functools import lru_cache
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SOURCE = ROOT/'Source/Vision'
EXE = ROOT/('Intermediate/engrave_test.exe' if sys.platform == 'win32' else 'Intermediate/engrave_test')
FILES = [HERE/'engrave_test.cpp', SOURCE/'Notation/Engraver.cpp']


def build():
    inputs = [*FILES, SOURCE/'Notation/Engraver.h', SOURCE/'Notation/ScoreText.h', SOURCE/'Performance/ScorePerformer.h']
    if EXE.exists() and EXE.stat().st_mtime > max(f.stat().st_mtime for f in inputs):
        return
    EXE.parent.mkdir(exist_ok=True)
    if sys.platform != 'win32':                       # the same engraver for checks on Linux or macOS
        subprocess.run(['g++', '-std=c++20', '-O2', '-Wall', '-Wextra', '-Wno-unused-parameter', f'-I{SOURCE}', *map(str, FILES), '-o', str(EXE)], check=True)
        return
    vswhere = 'C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe'
    vs = subprocess.check_output([vswhere, '-latest', '-products', '*', '-property', 'installationPath'], text=True).strip()
    with tempfile.TemporaryDirectory() as tmp:
        bat = Path(tmp)/'build.bat'
        bat.write_text(f'@call "{vs}\\VC\\Auxiliary\\Build\\vcvars64.bat" >nul\n'
                       f'cl /nologo /O2 /std:c++20 /EHsc /W4 /wd4244 /wd4267 /wd4100 /I"{SOURCE}" {" ".join(chr(34)+str(f)+chr(34) for f in FILES)} /Fo"{tmp}\\\\" /Fe"{EXE}"\n')
        r = subprocess.run(['cmd', '/c', str(bat)], capture_output=True, text=True)
        warnings = [l for l in r.stdout.splitlines() if 'error' in l or 'warning' in l]
        print('\n'.join(warnings[:30]))
        if r.returncode:
            sys.exit(1)


def layout(sheet, width, *flags):
    """[system dict with its items] for a page this many staff spaces wide."""
    build()
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)/'items'
        subprocess.run([str(EXE), str(sheet), str(out), str(width), *flags], check=True)
        return parse(out.read_text(encoding='utf-8'))


def parse(text):
    systems = []
    for line in text.splitlines():
        w = line.split(' ')
        if w[0] == 'system':
            v = [float(x) for x in w[1:]]
            systems.append(dict(start=v[1], end=v[2], first=int(v[3]), last=int(v[4]), width=v[5], top=v[6], bottom=v[7], treble=v[8], bass=v[9], items=[], columns=[]))
        elif w[0] == 'column':
            systems[-1]['columns'].append((float(w[1]), float(w[2])))
        elif w[0] == 'item' and systems:
            v = [float(x) for x in w[4:10]]
            systems[-1]['items'].append(dict(kind=int(w[1]), note=int(w[2]), code=int(w[3], 16), x=v[0], y=v[1], x2=v[2], y2=v[3], size=v[4], size2=v[5], head=int(w[10]), style=int(w[11]), text=' '.join(w[12:])))
    return systems


@lru_cache(None)
def font(size, name='Content/Fonts/Bravura.otf'):
    from PIL import ImageFont
    return ImageFont.truetype(str(ROOT/name) if name.startswith('Content') else name, max(2, int(round(size))))


def draw(system, space, top=None, bottom=None, left=0):
    """One line of music in black on white. Matches what SheetMusicWidget paints."""
    from PIL import Image, ImageDraw
    top = system['top']-1 if top is None else top
    bottom = system['bottom']+1 if bottom is None else bottom
    big = 2
    s = space*big
    im = Image.new('L', (int((system['width']+left+1)*s), int((bottom-top)*s)), 255)
    d = ImageDraw.Draw(im)
    X, Y = lambda x: (x+left)*s, lambda y: (y-top)*s
    for i in system['items']:
        x, y, x2, y2, k = X(i['x']), Y(i['y']), X(i['x2']), Y(i['y2']), i['kind']
        if k == 0:
            d.text((x, y), chr(i['code']), font=font(4*s*i['size']), fill=0, anchor='ls')
        elif k == 1:
            t = max(1, i['size']*s)/2
            d.rectangle((min(x, x2), y-t, max(x, x2), y+t) if abs(x2-x) > abs(y2-y) else (x-t, min(y, y2), x+t, max(y, y2)), fill=0)
        elif k == 2:
            t = i['size']*s/2
            d.polygon([(x, y-t), (x2, y2-t), (x2, y2+t), (x, y+t)], fill=0)
        elif k in (3, 6):
            lift = (i['size'] if k == 6 else i['size']*max(.8, min(1.7, (i['x2']-i['x'])*.12)))*s
            other = i['size2']*s if k == 6 else lift
            edge = []
            for thick in (-.11, .11):
                row = []
                for n in range(33):
                    t = n/32
                    c = .14 if k == 6 else .25
                    p, r = 3*t*(1-t)*(c*(1-t)+(1-c)*t)+t**3, 3*t*(1-t)
                    row.append((x+(x2-x)*p, y+(y2-y)*p+(lift*(1-t)+other*t+thick*s*(1.33 if k == 6 else 1))*r))
                edge.append(row)
            d.polygon(edge[0]+edge[1][::-1], fill=0)
        elif k == 4:
            a = x
            while a < x2:
                d.rectangle((a, y-1, min(a+.55*s, x2), y+1), fill=0)
                a += s
        elif k == 5:
            d.text((x, y), str(i['code']), font=font(1.22*s, 'Content/Fonts/SourceSerif4-Regular.ttf'), fill=90, anchor='lt')
        elif k == 7:
            count = max(1, round((y2-y)/(.98*s)))
            h = (y2-y)/count
            for j in range(count):
                for w in (-.09,0,.09):
                    pts = []
                    for n in range(17):
                        t = n/16
                        u = 3*t*(1-t)
                        pts.append((x+s*(-.14+u*((.84+w)*(1-t)+(-.41+w)*t)),
                                    y+h*(j+u*(.34*(1-t)+.58*t)+t**3)))
                    d.line(pts, fill=0, width=max(1, round(.115*s)), joint='curve')
        elif k == 8:
            d.text((x, y), i['text'], font=font(i['size']*s, ('times.ttf', 'timesi.ttf', 'timesbd.ttf', 'Content/Fonts/SourceSerif4-Regular.ttf', 'Content/Fonts/SourceSerif4-Semibold.ttf')[i['style']]), fill=0, anchor='ls')
    return im.resize((im.width//big, im.height//big), Image.LANCZOS)


def stack(images, gap=10):
    from PIL import Image
    out = Image.new('L', (max(i.width for i in images), sum(i.height+gap for i in images)), 255)
    y = 0
    for i in images:
        out.paste(i, (0, y))
        y += i.height+gap
    return out


if __name__ == '__main__':
    opts = dict(a.split('=') for a in sys.argv[3:] if '=' in a)
    flags = [a for a in sys.argv[3:] if '=' not in a]
    S = layout(sys.argv[1], float(opts.get('width', 130)), *flags)
    a, _, b = opts.get('systems', f'0-{len(S)-1}').partition('-')
    chosen = S[int(a):int(b or a)+1]
    stack([draw(s, float(opts.get('space', 10))) for s in chosen]).save(sys.argv[2])
    print(len(S), 'systems', [round(s['bottom']-s['top'], 1) for s in chosen])
