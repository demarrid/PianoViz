"""Short passages that once came out cluttered or uneven, written down for the engraver as .sheet text.
The music follows Mozart's K. 265 and Liszt's Mazeppa (S. 139 no. 4), both in the public domain. It is set down by hand to carry
their rhythms and figures, not copied from an edition, and the slips of a scan (torn beams, numbers on a few groups only) are put in on purpose.
notation_cases.py FOLDER writes them all."""
from fractions import Fraction as F
from pathlib import Path
import sys

SEMI = dict(C=0, D=2, E=4, F=5, G=7, A=9, B=11)
VALUE = {4: 0, 2: 1, 1: 2, F(1, 2): 3, F(1, 4): 4, F(1, 8): 5, F(1, 16): 6}


class Sheet:
    def __init__(self, page=1, meter=(4, 4), fifths=0):
        self.meter, self.fifths, self.page = meter, fifths, page
        self.length = F(4*meter[0], meter[1])
        self.bars, self.notes, self.signs, self.beam = 0, [], [], 0

    def bar(self):
        self.bars += 1
        return self.bars-1

    def line(self, bar, text, staff=0, voice=None, at=0, beams='', marks='', stem=0, shift=(), signs=0):
        """Notes as 'pitches/value' with value 4 2 1 .5 .25 .125 as written and an optional ratio: 'C5+E5/.5*3:2'. R is a rest.
        beams has one letter for each note, '.' for none: notes with the same letter that follow each other share a beam.
        marks: ( starts and ) ends a printed tuplet, [ and ] one with a bracket."""
        at = F(at)
        voice = voice if voice is not None else 8*staff+1
        words = text.split()
        before, group, rows = '.', -1, []
        for k, word in enumerate(words):
            pitches, value = word.split('/')
            value, _, ratio = value.partition('*')
            dots = value.count('d')
            value = F(value.replace('d', ''))
            actual, normal = map(int, ratio.split(':')) if ratio else (1, 1)
            length = value*(2-F(1, 2**dots))*normal/actual
            letter = beams[k] if k < len(beams) else '.'
            if letter == '.':
                group = -1
            elif letter != before:
                group, self.beam = self.beam, self.beam+1
            before = letter
            mark = marks[k] if k < len(marks) else '.'
            rows.append(dict(at=at, length=length, pitches=pitches, type=VALUE[value], dots=dots, actual=actual, normal=normal, group=group,
                             tuplet={'(': 1, ')': 2, '[': 5, ']': 2}.get(mark, 0), shift=int(k in shift)))
            at += length
        for k, r in enumerate(rows):
            level = max(0, r['type']-2)
            left = level if r['group'] >= 0 and k and rows[k-1]['group'] == r['group'] else 0
            right = level if r['group'] >= 0 and k+1 < len(rows) and rows[k+1]['group'] == r['group'] else 0
            for name in r['pitches'].split('+'):
                rest = name == 'R'
                step, alter, octave = ('C', 0, 4) if rest else (name[0], name.count('#')-name.count('b'), int(name[-1]))
                pitch = 60 if rest else 12*(octave+1)+SEMI[step]+alter
                self.notes.append((self.length*bar+r['at'], f"{float(r['length']):.5f} {pitch} {-1 if rest else 'CDEFGAB'.index(step)} {octave} {alter} {staff} {voice} {staff} "
                                   f"{r['type']} {r['dots']} {r['actual']} {r['normal']} {int(rest)} 0 0 0 0 {len(self.notes)} {bar} {0 if rest else stem} {r['group'] if not rest else -1} "
                                   f"{left} {right} {signs} 0 0 0 0 0 {0 if rest else r['shift']} 0 {r['tuplet']} 99 0"))
        return at

    def text(self):
        out = [f'page {self.page}']
        out += [f'bar {float(self.length*b):.5f} {float(self.length):.5f} {self.meter[1]} {self.fifths} {float(self.length):.4f} 0 0 2 0 0 0 0 0 {2*(b == self.bars-1)} 0 30 {int(b == 0)} 0'
                for b in range(self.bars)]
        out += [f'note {float(beat):.5f} {rest}' for beat, rest in self.notes]
        out += ['clef 0 0 0 0', 'clef 0 0 1 1'] if self.page else []
        return '\n'.join(out+self.signs)+'\n'


# --- K. 265 ---------------------------------------------------------------------------------------------------------------

RUN = ['D5 C5 B4 C5 B4 C5 B4 C5', 'A5 G5 F#5 G5 F#5 G5 F#5 G5', 'G#5 A5 C6 B5 D6 C6 B5 A5', 'A5 G5 E6 D6 C6 B5 A5 G5',
       'G5 F5 D6 C6 B5 A5 G5 F5', 'F5 E5 C6 B5 A5 G5 F5 E5', 'D5 A5 G5 F5 E5 D5 C5 B4']
LOW = ['C3 C4', 'E4 C4', 'F4 C4', 'E4 C4', 'D4 B3', 'C4 A3', 'F3 G3']
TORN = ['aaaabbbb', 'aaabcccc', 'aaaaaaaa', 'aabbbbbb', 'aaaab.cc', 'abbbcccc', 'aaaabbbb']


def sixteenths(page=1, torn=False, hand=0):
    """Variation I, a line of sixteenths over quarters. hand=1 puts the run below, as Variation II does."""
    s = Sheet(page, (2, 4))
    for k, run in enumerate(RUN):
        b = s.bar()
        beams = (TORN[k] if torn else 'aaaabbbb')
        drop = lambda p: p[:-1]+str(int(p[-1])-2)
        s.line(b, ' '.join(f'{drop(p) if hand else p}/1/4'.replace('/1/4', '/.25') for p in run.split()), hand, beams=beams)
        s.line(b, ' '.join(f'{p[:-1]+str(int(p[-1])+1) if hand else p}/1' for p in LOW[k].split()), 1-hand)
    b = s.bar()
    s.line(b, 'C5/1 R/1', hand)
    s.line(b, 'C4/1 R/1' if hand else 'C3/1 R/1', 1-hand)
    return s.text()


def held(page=1):
    """Sixteenths under a melody in the same staff. The reader puts a few of them in the voice of the melody."""
    s = Sheet(page, (2, 4))
    for k, run in enumerate(RUN):
        b = s.bar()
        low = [p[:-1]+str(int(p[-1])-1) for p in run.split()]
        cut = k % 3
        if cut:
            s.line(b, ' '.join(f'{p}/.25' for p in low[:8-cut]), 0, 2, beams='aaaabbbb'[:8-cut], stem=-1)
            s.line(b, ' '.join(f'{p}/.25' for p in low[8-cut:]), 0, 1, at=2-F(cut, 4), beams='aa' if cut == 2 else '.', stem=-1)
            s.line(b, 'G5/1', 0, 1, stem=1)
        else:
            s.line(b, 'G5/1 E5/1', 0, 1, stem=1)
            s.line(b, ' '.join(f'{p}/.25' for p in low), 0, 2, beams='aaaabbbb', stem=-1)
        s.line(b, ' '.join(f'{p}/1' for p in LOW[k].split()), 1)
    return s.text()


def eighth_triplets(page=1):
    """Variation III. The page numbers a few groups, with and without a bracket, and two voices share one count at the cadence."""
    s = Sheet(page, (2, 4))
    runs = ['C5 E5 G5 C6 G5 E5', 'C5 E5 G5 E6 C6 G5', 'C5 F5 A5 C6 A5 F5', 'C5 E5 G5 C6 G5 E5', 'B4 D5 F5 A5 F5 D5', 'C5 E5 A5 C6 A5 E5']
    marks = ['(.)(.)', '[.][.]', '......', '(.)...', '......', '[.](.)']
    for k, run in enumerate(runs):
        b = s.bar()
        s.line(b, ' '.join(f'{p}/.5*3:2' for p in run.split()), 0, beams='aaabbb', marks=marks[k])
        s.line(b, ' '.join(f'{p}/1' for p in LOW[k].split()), 1)
    b = s.bar()
    s.line(b, 'E5/.5*3:2 F5/.5*3:2 G5/.5*3:2 C5/1', 0, 1, beams='aaa', marks='(.)', stem=1)
    s.line(b, 'C5/.5*3:2 D5/.5*3:2 B4/.5*3:2', 0, 2, beams='aaa', marks='(.)', stem=-1)
    s.line(b, 'G3/1*3:2 F3/.5*3:2 C3/1', 1, marks='[]')
    return s.text()


# --- Mazeppa --------------------------------------------------------------------------------------------------------------

WAVE = ['F4 A4 D5 F5 A5 D6 A5 F5 D5', 'A4 D5 F5 A5 D6 F6 D6 A5 F5', 'G4 Bb4 D5 G5 Bb5 D6 Bb5 G5 D5', 'A4 C#5 E5 A5 C#6 E6 C#6 A5 E5']


def waves(page=1):
    """Arpeggios up and down inside the thirds of an outer triplet. The same bar is numbered in three ways, or not at all."""
    s = Sheet(page, (2, 4), -1)
    marks = ['(.......)', '(.)(.)(.)', '.........', '[.......]']
    for k in range(8):
        b = s.bar()
        wave = WAVE[k % 4].split()
        s.line(b, ' '.join(f'{p}/.5*9:4' for p in wave), 0, 2, beams='aaabbbccc', marks=marks[k % 4], stem=-1)
        s.line(b, ' '.join(f'{p[:-1]}{int(p[-1])+1}/1*3:2' for p in wave[::3]), 0, 1, marks='(.)' if k % 2 else '[.]', stem=1)
        s.line(b, 'D2+A2+D3+F3/2' if k % 4 < 2 else 'G2+D3+G3+Bb3/2' if k % 4 == 2 else 'A2+E3+A3+C#4/2', 1, signs=1024)
        s.signs.append(f'slur {len(s.notes)-4-12} {len(s.notes)-4-4} 1')
    return s.text()


def sixes(page=1):
    """Two groups of six after a rest, with a short octave line, over broad rolled chords. The source numbers what the rest left over."""
    s = Sheet(page, (4, 4), -2)
    for k in range(5):
        b = s.bar()
        up = 'Bb3 D4 F4 Bb4 D5 F6 D6 Bb5 F5 D5 Bb4'.split()
        s.line(b, 'R/.5*3:2', 0, 2)
        s.line(b, ' '.join(f'{p}/.5*3:2' for p in up), 0, 1, at=F(1, 3), beams='aaaaaaaaaaa' if k % 2 else 'aaaaabbbbbb',
               marks='..[.]......' if k % 2 else '(...)(....)', shift=(5, 6, 7))
        s.line(b, 'Bb1+F2+D3+Bb3/4', 1, signs=1024)
    return s.text()


def handed(page=1):
    """Six triplet eighths across two beats, passed from hand to hand under one beam. The reader numbers the share of each staff."""
    s = Sheet(page, (4, 4), -1)
    for k in range(4):
        b = s.bar()
        for half in (0, 2):
            beam, s.beam = s.beam, s.beam+1
            first = len(s.notes)
            s.line(b, 'D3/.5*3:2 A3/.5*3:2', 1, 10, at=half, marks='[]' if k % 2 else '..', stem=1)
            s.line(b, 'D4/.5*3:2 F4/.5*3:2 A4/.5*3:2', 0, 2, at=half+F(2, 3), marks='[.]' if k % 2 else '(.)', stem=-1)
            s.line(b, 'F3/.5*3:2', 1, 10, at=half+F(5, 3), stem=1)
            for i in range(first, len(s.notes)):
                beat, rest = s.notes[i]
                w = rest.split(' ')
                w[20], w[21], w[22] = str(beam), str(int(i > first)), str(int(i+1 < len(s.notes)))
                s.notes[i] = beat, ' '.join(w)
        s.line(b, 'A5/2 F5/2', 0, 1, stem=1)
        s.line(b, 'D2/2 D2/2', 1, 9, stem=-1)
    return s.text()


CASES = dict(k265_run=lambda: sixteenths(), k265_run_torn=lambda: sixteenths(torn=True), k265_low_run_torn=lambda: sixteenths(torn=True, hand=1), k265_held=held,
             k265_triplets=eighth_triplets, mazeppa_waves=waves, mazeppa_sixes=sixes, mazeppa_handed=handed,
             k265_held_plain=lambda: held(0), k265_triplets_plain=lambda: eighth_triplets(0), mazeppa_waves_plain=lambda: waves(0), mazeppa_sixes_plain=lambda: sixes(0),
             mazeppa_handed_plain=lambda: handed(0))


if __name__ == '__main__':
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    for name, make in CASES.items():
        (folder/f'{name}.sheet').write_text(make(), encoding='ascii')
