"""The published reading of a PDF as arrays, in the same bar and beat numbering the game uses."""
import gzip, hashlib, json, os, pickle
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
import numpy as np

ROOT = Path(os.environ.get('VISION_HOME') or Path(__file__).resolve().parents[2])
READINGS = ROOT/'Saved/PdfScores'
HOME = ROOT/'Saved/Performance'
SHEETS = Path('C:/Real/Piano/sheets')
NOTE = np.dtype([('bar', 'i4'), ('beat', 'f8'), ('length', 'f8'), ('pitch', 'i2'), ('staff', 'i2'), ('voice', 'i4'),
                 ('x', 'f4'), ('grace', '?'), ('start', '?'), ('stop', '?'), ('stem', 'i1')])


@dataclass
class Page:
    number: int
    width: float
    height: float
    first: int = 0                                        # its first bar in the whole reading
    systems: list = field(default_factory=list)           # dict(bars=(first, last+1), left, right, top, bottom, space, staves)


@dataclass
class Score:
    key: str
    notes: np.ndarray                                     # beat counts quarters from the start of the reading
    bars: list                                            # dict(page, system, start, length, meter, unit, fifths, left, right)
    pages: list
    rests: list = field(default_factory=list)             # (bar, beat, x)


def digest(pdf):
    return hashlib.md5(Path(pdf).read_bytes()).hexdigest()


def number(node, path, default=0.):
    found = node.find(path) if node is not None else None
    return float(found.text) if found is not None and found.text else default


def folder(key):
    return READINGS/(key+'_clock')


def release(key):
    f = folder(key)/'release.txt'
    return f.read_text().strip() if f.exists() else ''


def load(key):
    where = folder(key)
    boxes = json.loads((where/'bars.json').read_text())
    notes, bars, pages, rests = [], [], [], []
    at = 0.
    for i in range(int((where/'count.txt').read_text())):
        root = ET.parse(where/f'{i+1:03}.musicxml').getroot()
        layout = root.find('defaults/page-layout')
        page = Page(i+1, number(layout, 'page-width'), number(layout, 'page-height'), len(bars))
        pages.append(page)
        part = root.find('part')
        divisions, meter, unit, fifths = 1, 4., 4, 0
        for m in part.findall('measure') if part is not None else ():
            n = len(bars)
            box = boxes[n]['box']
            if m.find('print') is not None and m.find('print').get('new-system') == 'yes':
                page.systems.append(dict(bars=[n, n], left=box[0], right=box[2], top=box[1], bottom=box[3], space=20., staves=2))
            system = page.systems[-1]
            system['bars'][1] = n+1
            system['right'] = box[2]
            a = m.find('attributes')
            if a is not None:
                divisions = number(a, 'divisions', divisions)
                fifths = int(number(a, 'key/fifths', fifths))
                unit = int(number(a, 'time/beat-type', unit))
                meter = number(a, 'time/beats', meter*unit/4)*4/unit
                system['staves'] = int(number(a, 'staves', system['staves']))
            cursor = begun = end = 0.
            for c in m:
                if c.tag in ('backup', 'forward'):
                    cursor = max(0., cursor+(-1 if c.tag == 'backup' else 1)*number(c, 'duration')/divisions)
                    end = max(end, cursor)
                elif c.tag == 'note':
                    grace, chord = c.find('grace') is not None, c.find('chord') is not None
                    length = 0. if grace else number(c, 'duration')/divisions
                    if not chord:
                        begun = cursor
                    end = max(end, begun+length)
                    x = float(c.get('default-x') or 0)
                    if c.find('rest') is not None:
                        rests.append((n, begun, x))
                    else:
                        p = c.find('pitch')
                        pitch = 12*(int(number(p, 'octave'))+1)+'C.D.EF.G.A.B'.index(p.find('step').text)+int(number(p, 'alter'))
                        ties = {t.get('type') for t in c.findall('tie')}
                        stem = {'up': 1, 'down': -1}.get(c.findtext('stem'), 0)
                        notes.append((n, at+begun, length, pitch, int(number(c, 'staff', 1))-1, int(number(c, 'voice', 1)),
                                      x, grace, 'start' in ties, 'stop' in ties, stem))
                    if not chord:
                        cursor += length
            bars.append(dict(page=i+1, system=len(page.systems)-1, start=at, length=max(end, .25), meter=meter, unit=unit,
                             fifths=fifths, left=box[0], right=box[2]))
            at += end
        # A box reaches five spaces above the top staff's middle line. The page file says where two spaces above it is.
        bottom = 0.
        for system, pr in zip(page.systems, part.findall('measure/print')) if part is not None else ():
            top = bottom+number(pr, 'system-layout/top-system-distance' if bottom == 0 else 'system-layout/system-distance')
            system['space'] = max(6., (top-system['top'])/3)
            bottom = system['bottom']-3*system['space']
    return Score(key, np.array(notes, NOTE), bars, pages, rests)


def sounding(score):
    """Struck notes: ties joined, grace notes left out, one per key and beat. Rows (beat, end, pitch, staff, index)."""
    n = score.notes
    order = np.lexsort((n['pitch'], n['beat']))
    open_, out = {}, []
    for i in order:
        r = n[i]
        if r['grace']:
            continue
        last = open_.get(int(r['pitch']))
        if last is not None:
            row = out[last]
            if abs(row[0]-r['beat']) < 1e-3:
                row[1] = max(row[1], r['beat']+r['length'])
                continue
            if r['stop'] and abs(row[1]-r['beat']) < .02:
                row[1] = r['beat']+r['length']
                continue
        open_[int(r['pitch'])] = len(out)
        out.append([r['beat'], r['beat']+r['length'], int(r['pitch']), int(r['staff']), int(i)])
    return out


def evidence(key, name=''):
    """The detector's cached findings by page, found under the PDF's hash or its older short name."""
    base = ROOT/'Saved/Omr/clock/evidence'
    for f in (base/key, base/name):
        if f.is_dir() and any(f.glob('*.pkl')) and f != base:
            return f
    return None


def findings(path):
    with gzip.open(path, 'rb') as f:
        return pickle.load(f)
