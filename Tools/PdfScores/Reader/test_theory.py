"""Checks of the music theory layer on small passages whose analysis every textbook agrees on. python test_theory.py"""
import theory as T


def piece(bars, meter=(4, 4), fifths=0, lines=None):
    """bars: [[(beat, length, pitch, staff), ...], ...] with beats from the bar line, in quarters."""
    L = 4*meter[0]/meter[1]
    tones, measures = [], []
    for i, bar in enumerate(bars):
        measures.append(T.Measure(i*L, L, fifths, meter, (lines or {}).get(i, 'plain')))
        tones += [T.Tone(i*L+b, d, p, s, i) for b, d, p, s in bar]
    return tones, measures


def block(beat, length, pitches, staff=None):
    return [(beat, length, p, staff if staff is not None else (1 if p < 60 else 0)) for p in pitches]


def check(name, got, want):
    assert got == want, f'{name}: got {got!r}, want {want!r}'
    print('ok', name)


def test_cadence():
    # I IV V7 I in C, four-part chords, one per bar.
    bars = [block(0, 4, [48, 64, 67, 72]), block(0, 4, [53, 65, 69, 72]), block(0, 4, [43, 65, 67, 71]), block(0, 4, [48, 64, 67, 72])]
    tones, ms = piece(bars, lines={3: 'end'})
    an = T.analyse(tones, ms)
    check('cadence keys', {T.key_name(k) for k in an.keys}, {'C'})
    check('cadence numerals', [c.numeral for c in an.chords], ['I', 'IV', 'V7', 'I'])
    check('cadence symbols', [c.symbol for c in an.chords], ['C', 'F', 'G7', 'C'])
    check('perfect cadence', an.chords[-1].cadence, 'PAC')


def test_secondary():
    # C: I, V65/V (D7 over F#), V, I
    bars = [block(0, 4, [48, 64, 67, 72]), block(0, 4, [54, 62, 69, 72]), block(0, 4, [43, 62, 67, 71]), block(0, 4, [48, 64, 67, 72])]
    tones, ms = piece(bars)
    an = T.analyse(tones, ms)
    check('secondary dominant', an.chords[1].numeral, 'V65/V')
    check('secondary function', an.chords[1].function, 'secondary')


def test_inversions_and_diminished():
    # C: I6, vii°7/V (F# A C Eb), I64 cadential, V7, I
    bars = [block(0, 4, [52, 60, 67, 72]), block(0, 4, [54, 63, 69, 72]), block(0, 2, [55, 64, 67, 72]) + block(2, 2, [43, 65, 67, 71]),
            block(0, 4, [48, 64, 67, 72])]
    tones, ms = piece(bars)
    an = T.analyse(tones, ms)
    check('first inversion', an.chords[0].numeral, 'I6')
    check('leading-tone seventh of V', an.chords[1].numeral, 'vii°7/V')
    check('cadential six-four', (an.chords[2].numeral, 'cadential64' in an.chords[2].tags), ('I64', True))


def test_alberti():
    # An Alberti bass C G E G under a held E is one C major chord, not four.
    lh = [(k*.5, .5, p, 1) for k, p in enumerate([48, 55, 52, 55]*2)]
    tones, ms = piece([lh + [(0, 4, 76, 0)]])
    an = T.analyse(tones, ms)
    check('alberti is one chord', [c.symbol for c in an.chords], ['C'])


def test_key():
    # A G major scale over G and D harmony, with F sharps.
    rh = [(k*.5, .5, p, 0) for k, p in enumerate([67, 69, 71, 72, 74, 76, 78, 79])]
    bars = [rh + block(0, 4, [43, 47, 50]), [(k*.5, .5, p, 0) for k, p in enumerate([78, 74, 72, 69, 66, 69, 72, 74])] + block(0, 4, [38, 42, 45]),
            block(0, 4, [43, 47, 50, 67])]
    tones, ms = piece(bars, fifths=1)
    an = T.analyse(tones, ms)
    check('key of G', T.key_name(an.keys[0]), 'G')
    check('I V7 I in G', [c.roman for c in an.chords if c.root >= 0][:3], ['I', 'V', 'I'])


def test_nonchord():
    # Over C major: E D C passing through D, and a G A G neighbour.
    rh = [(0, 1, 76, 0), (1, 1, 74, 0), (2, 1, 72, 0), (3, .5, 67, 0), (3.5, .5, 69, 0)]
    tones, ms = piece([rh + block(0, 4, [48, 55]), [(0, 4, 67, 0)] + block(0, 4, [48, 55])])
    an = T.analyse(tones, ms)
    kinds = {t.pitch: an.nonchord[id(t)] for t in tones if t.staff == 0 and t.bar == 0}
    check('passing tone', kinds[74], 'passing')
    check('neighbour tone', kinds[69], 'neighbor')


def triplets(bar, pitches, extra=None, sixteenths=False):
    out = []
    for k, p in enumerate(pitches):
        on = k/4 if sixteenths else k/3
        out.append((on + bar*0, 1/4 if sixteenths else 1/3, p, 0))
    return out


def test_triplet_habit():
    # 2/4, continuous triplet eighths in the right hand, quarters in the left: the habit of a whole variation.
    figure = [72, 76, 79, 76, 72, 67]
    bars = [[(k/3, 1/3, p, 0) for k, p in enumerate(figure)] + [(0, 1, 48, 1), (1, 1, 55, 1)] for _ in range(8)]
    bars[4] = bars[4] + [(2/3, 1/3, 81, 0)]                       # a second head struck with the third triplet
    bars[6] = [(k/4, 1/4, p, 0) for k, p in enumerate(figure[:4])] + [(1+k/3, 1/3, p, 0) for k, p in enumerate(figure[3:])] + [(0, 1, 48, 1), (1, 1, 55, 1)]
    tones, ms = piece(bars, meter=(2, 4), lines={7: 'double'})
    an = T.analyse(tones, ms)
    rh = next(f for f in an.figurations if f.staff == 0)
    check('triplet habit', (rh.pattern, rh.division, rh.texture, rh.name), ((0, 16, 32), 'triplet', 1, 'triplet eighths'))
    F = T.findings(tones, ms, an)
    extra = [f for f in F if f.kind == 'extra note']
    check('extra note found in bar 5', [(f.bar, f.staff) for f in extra], [(4, 0)])
    check('the odd head is the culprit', extra[0].tones[0].pitch, 81)
    check('sixteenths read where triplets stand', [(f.bar, f.kind) for f in F if f.kind == 'division'], [(6, 'division')])
    check('no other bar flagged', sorted({f.bar for f in F}), [4, 6])


def test_hemiola():
    # 3/4: half notes on beats 1 and 3 of the first bar and 2 of the second, over a cadence.
    bars = [[(0, 1, 72, 0), (1, 1, 74, 0), (2, 1, 76, 0)] + block(0, 3, [48]),
            [(0, 2, 77, 0), (2, 2, 76, 0)] + [(0, 2, 53, 1), (2, 2, 55, 1)],
            [(1, 2, 74, 0)] + [(1, 2, 43, 1)] + [(0, 1, 76, 0)][:0],
            [(0, 3, 72, 0)] + block(0, 3, [48])]
    # bar 2 starts a half note tied over the bar line: written as a note of 2 quarters from beat 3
    bars[1] = [(0, 2, 77, 0), (2, 2, 76, 0), (0, 2, 53, 1), (2, 2, 55, 1)]
    bars[2] = [(1, 2, 74, 0), (1, 2, 43, 1)]
    tones, ms = piece(bars, meter=(3, 4))
    an = T.analyse(tones, ms)
    check('hemiola', an.hemiolas, [(1, 2)])


def test_minor_and_mixture():
    # a minor: i, iv, V (with G sharp), i
    bars = [block(0, 4, [45, 60, 64, 69]), block(0, 4, [50, 62, 65, 69]), block(0, 4, [40, 59, 64, 68]), block(0, 4, [45, 60, 64, 69])]
    tones, ms = piece(bars)
    an = T.analyse(tones, ms)
    check('minor key', T.key_name(an.keys[0]), 'a')
    check('minor numerals', [c.numeral for c in an.chords], ['i', 'iv', 'V', 'i'])


def test_xml_round():
    import bench, tempfile, os
    from pathlib import Path
    xml = '''<?xml version="1.0"?><score-partwise><part id="P1">
<measure number="1"><attributes><divisions>2</divisions><key><fifths>0</fifths></key><time><beats>2</beats><beat-type>4</beat-type></time><staves>2</staves></attributes>
<note><pitch><step>C</step><octave>5</octave></pitch><duration>2</duration><voice>1</voice><staff>1</staff></note>
<note><pitch><step>C</step><octave>5</octave></pitch><duration>2</duration><voice>1</voice><staff>1</staff></note>
<backup><duration>4</duration></backup>
<note><pitch><step>C</step><octave>3</octave></pitch><duration>4</duration><voice>2</voice><staff>2</staff></note>
<note><chord/><pitch><step>E</step><octave>3</octave></pitch><duration>4</duration><voice>2</voice><staff>2</staff></note>
<barline location="right"><bar-style>light-heavy</bar-style></barline></measure></part></score-partwise>'''
    path = Path(tempfile.mkdtemp())/'t.musicxml'
    path.write_text(xml)
    tones, ms = T.read_xml_measures(path)
    check('xml tones', sorted((t.on, t.dur, t.pitch, t.staff) for t in tones), [(0., 1., 72, 0), (0., 2., 48, 1), (0., 2., 52, 1), (1., 1., 72, 0)])
    check('xml measure', (ms[0].length, ms[0].meter, ms[0].line), (2., (2, 4), 'end'))


def test_ornamented_dominant():
    tones, ms = piece([block(0, 2, [48, 64, 67]), block(0, 2, [53, 65, 69]),
                       block(0, 2, [55]) + block(0, 1.75, [62]) + block(1.75, .25, [64]),
                       block(0, 2, [48, 60])], (2, 4))
    an = T.analyse(tones, ms)
    check('ornamented cadence', (an.chords[-2].numeral, an.chords[-1].cadence), ('V', 'PAC'))


def test_octave_bass():
    for notes, count in [([48, 60, 48, 60], 0), ([48, 60, 48, 50], 1)]:
        tones, ms = piece([[(i, 1, p, 1) for i, p in enumerate(notes)]])
        check('octave pattern', sum(f.kind == 'spike' for f in T.findings(tones, ms)), count)


def test_alternating_registers():
    tones, ms = piece([[(i/2, .5, p, 0) for i,p in enumerate([60,76,62,77,64,79,65,81])]])
    check('crossing strands', [f.bar for f in T.findings(tones, ms) if f.kind == 'spike'], [])


def test_offbeat():
    tones, ms = piece([[(.5, .5, 72, 0), (1.5, .5, 74, 0)]]*4, (2,4))
    check('offbeat', T.figurations(tones, ms)[0].name, 'offbeat entries')


def test_chord_continuity():
    tones, ms = piece([[(0, 1, 60, 0), (1, 1, 62, 0), (1, 1, 76, 0), (2, 2, 60, 0)]])
    check('chord continuity', [f.kind for f in T.findings(tones, ms) if f.kind == 'spike'], [])


def test_octave_chord_and_ending():
    tones, ms = piece([[(0, 1, 60, 1), (1, 1, 48, 1), (1, 1, 60, 1), (2, 2, 62, 1)]])
    check('octave chord', [f.kind for f in T.findings(tones, ms) if f.kind == 'spike'], [])
    tones, ms = piece([[(0, 1, 60, 1), (1, 1, 48, 1)], [(0, 2, 64, 1)]], (2,4))
    ms[0].ending_stop = True
    check('alternate ending', [f.kind for f in T.findings(tones, ms) if f.kind == 'spike'], [])


def test_shared_triplets():
    line = [(k/3, 1/3, 60+k, s) for k, s in enumerate((1, 1, 1, 0, 0, 1))]
    tones, ms = piece([line, line, line[:-1], line], (2, 4))
    check('shared pulse', [f.section for f in T.shared_triplets(tones, ms)], [(0, 2)])
    check('single staff', T.shared_triplets([T.Tone(t.on, t.dur, t.pitch, 0, t.bar) for t in tones], ms), [])


def test_repeat_textures():
    # Each repeated strain establishes its own subdivision on the same staff.
    runs = [[(k/n, 1/n, 60+k, 0) for k in range(2*n)] for n in (2, 3)]
    tones, ms = piece([runs[0]]*4 + [runs[1]]*4, (2, 4), lines={3: 'repeat'})
    check('repeat sections', T.sections(ms), [(0, 4), (4, 8)])
    check('repeat habits', [f.pattern for f in T.figurations(tones, ms) if not f.staff],
          [(0, 24), (0, 16, 32)])


if __name__ == '__main__':
    for k, f in list(globals().items()):
        if k.startswith('test_'):
            f()
    print('all passed')
