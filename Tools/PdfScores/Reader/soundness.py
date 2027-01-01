"""Is a reading of a score musically and rhythmically sound, bar by bar, and where does it disagree with the
reference files? Built for K. 265, usable for any piano score with several MIDI or MusicXML witnesses.

    python soundness.py READING [READING ...] --ref A.mid --ref B.musicxml [--json out.json] [--analysis out.json]

READING is a published clock reading (a folder of numbered page MusicXML files) or MusicXML files. Each bar is
judged twice, and the two judgements are kept apart:

sound    nothing in the bar contradicts the piece itself: every staff fits the meter, no note starts after the bar
         ends, the section's figuration and texture hold (or the bar ends a phrase), no note leaps away and
         straight back, no chromatic note is left unexplained by the harmony (theory.findings).
agrees   against the references: every read note is in at least one reference (strict onset), and no note that
         every aligned reference has is missing. References are aligned bar by bar on their own (bench.align), so
         a MIDI file with the repeats played out still lines up with a printed reading.

Editions may disagree on a note. A note that some references have and others do not is 'disputed', never an error
of the reading. A note no reference has, and a note all of them have that the reading lacks, are errors.
"""
import argparse, json, sys
from collections import Counter, defaultdict
from pathlib import Path
import bench
import theory as T

SOUND = .5                                    # findings at or above this severity make a bar unsound


def reading_files(paths):
    out = []
    for p in map(Path, paths):
        if p.is_dir():
            out += sorted(q for q in p.glob('*.musicxml') if q.stem.isdigit()) or sorted(p.glob('*.musicxml'))
        else:
            out.append(p)
    return out


def read_reading(paths):
    """bench bars and lengths, and theory tones and measures, of a reading of several pages."""
    files = reading_files(paths)
    bars, L = bench.load(files)
    tones, measures, t0, b0 = [], [], 0., 0
    fifths, meter = 0, None
    for f in files:
        ts, ms = T.read_xml_measures(f)
        for m in ms:
            if m.meter is None:
                m.meter = meter
            meter = m.meter
        for t in ts:
            t.on += t0
            t.bar += b0
        for m in ms:
            m.start += t0
        tones += ts
        measures += ms
        t0 += sum(m.length for m in ms)
        b0 += len(ms)
    return (bars, L), (tones, measures)


def read_reference(path):
    bars, L = bench.load([path])
    return bars, L


def staff_of(n):
    s = n.staff
    if isinstance(s, tuple):
        s = s[1]
    try:
        return int(s)
    except (TypeError, ValueError):
        return 0


def agreement(reading, refs):
    """Per read bar: the read notes every reference lacks, the notes all aligned references have that the reading
    lacks, and the notes only some references have. Notes are (onset in quarters, MIDI pitch)."""
    H, HL = reading
    per = defaultdict(lambda: dict(extra=Counter(), missing=Counter(), disputed=Counter(), witnesses=0, refs_have=[]))
    for k, (R, RL) in enumerate(refs):
        blocks = bench.align(R, H)
        for i, a, j, b in blocks:
            ra, hb = bench.join(R, RL, i, a), bench.join(H, HL, j, b)
            tight = bench.pair(ra, hb, bench.TIGHT)
            hit = {y for _, y in tight}
            got = {x for x, _ in tight}
            starts = [0.]
            for q in range(j, j+b):
                starts.append(starts[-1]+HL[q])
            for y, (bar, n) in enumerate(hb):
                p = per[bar]
                p.setdefault('seen', Counter())
                key = (round(n.on-starts[bar-j], 3), n.pitch)
                p['seen'][key] += y in hit
            for x, (_, n) in enumerate(ra):
                if x in got:
                    continue
                on = n.on
                q = j
                while q+1 < j+b and on >= starts[q-j+1]-1e-6:
                    q += 1
                per[q]['refs_have'].append((k, round(on-starts[q-j], 3), n.pitch))
            for q in range(j, j+b):
                per[q]['witnesses'] += 1
    out = {}
    for bar in range(len(H)):
        p = per[bar]
        w = p['witnesses']
        seen = p.get('seen', Counter())
        extra = sorted(key for key, c in seen.items() if c == 0) if w else []
        lacks = Counter((on, pitch) for _, on, pitch in p['refs_have'])
        missing = sorted(key for key, c in lacks.items() if c >= w and w)
        disputed = sorted(key for key, c in lacks.items() if 0 < c < w)
        disputed += sorted(key for key, c in seen.items() if 0 < c < w)
        out[bar] = dict(witnesses=w, extra=extra, missing=missing, disputed=disputed)
    return out


def meter_fit(measures, tones):
    """Bars where a staff starts a note after the bar has ended, or leaves the bar's last beat empty in every staff
    while notes ring on from nowhere."""
    bad = {}
    by = defaultdict(list)
    for t in tones:
        by[t.bar].append(t)
    for i, m in enumerate(measures):
        full = 4*m.meter[0]/m.meter[1] if m.meter else m.length
        late = [t for t in by[i] if t.on >= m.start+m.length-T.EPS]
        if late:
            bad[i] = 'a note starts after the bar line'
        elif m.meter and abs(m.length-full) > T.EPS and 0 < i < len(measures)-1 and measures[i-1].line != 'repeat' and m.line != 'repeat':
            bad[i] = f'the bar lasts {m.length:g} quarters where the meter asks {full:g}'
    return bad


def judge(reading_paths, ref_paths, show=True):
    reading, (tones, measures) = read_reading(reading_paths)
    refs = [read_reference(p) for p in ref_paths]
    return evaluate(reading, tones, measures, refs, show)


def evaluate(reading, tones, measures, refs, show=False):
    """Check an already loaded reading against one or more loaded references."""
    an = T.analyse(tones, measures)
    an.figurations = T.figurations(tones, measures, T.passages(tones, measures, an.sections))
    an.figurations += T.shared_triplets(tones, measures)
    F = T.findings(tones, measures, an)
    fit = meter_fit(measures, tones)
    agree = agreement(reading, refs) if refs else {}
    rows = []
    by_find = defaultdict(list)
    for f in F:
        by_find[f.bar].append(f)
    for s, (a, b) in enumerate(an.sections):
        for i in range(a, b):
            issues = [f for f in by_find[i] if f.severity >= SOUND]
            g = agree.get(i, {})
            rows.append(dict(section=s, bar=i+1, sound=not issues and i not in fit, agrees=bool(g.get("witnesses")) and not g['extra'] and not g['missing'],
                             meter=fit.get(i), findings=[f'{f.kind} (staff {f.staff+1}): {f.detail}' for f in issues],
                             extra=g.get('extra', []), missing=g.get('missing', []), disputed=g.get('disputed', []),
                             witnesses=g.get('witnesses', 0)))
    summary = []
    for s, (a, b) in enumerate(an.sections):
        mine = [r for r in rows if r['section'] == s]
        habits = [f.name for f in an.figurations if f.section == (a, b) and f.share >= T.HABIT]
        summary.append(dict(section=s, bars=f'{a+1}-{b}', count=b-a, sound=sum(r['sound'] for r in mine),
                            agrees=sum(r['agrees'] for r in mine), witnessed=sum(r['witnesses'] > 0 for r in mine),
                            missing=sum(len(r['missing']) for r in mine), extra=sum(len(r['extra']) for r in mine),
                            disputed=sum(len(r['disputed']) for r in mine), habits=habits))
    if show:
        print(f"{'section':>8} {'bars':>9} {'sound':>7} {'agrees':>8}  habits")
        for x in summary:
            print(f"{x['section']:>8} {x['bars']:>9} {x['sound']:>3}/{x['count']:<3} {x['agrees']:>3}/{x['witnessed']:<4} {'; '.join(x['habits'])}")
        for r in rows:
            if not r['sound'] or (refs and not r['agrees']):
                why = ([r['meter']] if r['meter'] else []) + r['findings'] + \
                      ([f"not in any reference: {r['extra']}"] if r['extra'] else []) + ([f"in every reference, not read: {r['missing']}"] if r['missing'] else [])
                if refs and not r['witnesses']:
                    why.append('no aligned reference')
                print(f"bar {r['bar']:>4}: " + '; '.join(why))
    return dict(summary=summary, bars=rows), T.to_json(an, measures)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('reading', nargs='+')
    ap.add_argument('--ref', action='append', default=[])
    ap.add_argument('--json')
    ap.add_argument('--analysis')
    a = ap.parse_args(argv)
    report, analysis = judge(a.reading, a.ref)
    if a.json:
        Path(a.json).write_text(json.dumps(report, indent=1))
    if a.analysis:
        Path(a.analysis).write_text(json.dumps(analysis, indent=1))
    bad = any(not r['sound'] or (a.ref and not r['agrees']) for r in report['bars'])
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
