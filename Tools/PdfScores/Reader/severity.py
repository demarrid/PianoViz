"""Round 4 evaluator-only severity alarms, separate from both exact-bar yardsticks.

Written attacks (ties already merged by bench) and an optional tremolo-expanded
performance proxy are distinct reports. Staff is a proxy, not a playing hand.
No flag alters reading or playback. Silent measure alignment is ambiguous because
pitch-based alignment cannot uniquely position silent bars. Only surplus/deficit
in bracketed aligned gaps is counted. MIDI/reference tempo is not assumed to be
the tempo printed on the supplied scan.
"""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path
import json
import math
from concurrent.futures import ProcessPoolExecutor
import bench
import census
import exact_bars
import yardstick

VERSION = 'severity-1'
WINDOWS = (Fraction(1,2), Fraction(1), Fraction(2))
TOL = Fraction(1,32)


def rational(x):
    return Fraction(float(x)).limit_denominator(120960)


def attack_groups(notes):
    groups = defaultdict(set)
    for n in notes:
        groups[rational(n.on)].add(int(n.pitch))
    return groups


def pileups(ref, read, minimum=9):
    """Unexpected attacks in a dense group, not sounding sustained chord size."""
    R, H = attack_groups(ref), attack_groups(read)
    flagged = []
    for at, pitches in sorted(H.items()):
        if len(pitches) < minimum:
            continue
        expected = set().union(*(p for t,p in R.items() if abs(t-at) <= TOL))
        excess = pitches - expected
        if excess:
            flagged.append(dict(on=float(at), attacks=len(pitches), expected=len(expected),
                                unexpected=len(excess)))
    return flagged


def rates(notes, length, tempo=None):
    """Attack density in quarters, and illustrative rates at known or assumed tempo.
    Chord/alternating octave and single-note attacks use grouped onsets. Staff
    or voice cannot prove hand assignment; no hard physiological threshold.
    """
    groups = defaultdict(lambda: defaultdict(set))
    for n in notes:
        groups[('staff', str(n.staff))][rational(n.on)].add(n.pitch)
        groups[('voice', str(n.voice))][rational(n.on)].add(n.pitch)
    maximum = {str(float(w)): dict(single=0, octave=0, groups=0) for w in WINDOWS}
    invalid = sum(n.dur <= 0 or n.on < 0 or n.on >= length+float(TOL) for n in notes)
    for _, seq in groups.items():
        ordered = sorted(seq)
        for w in WINDOWS:
            record = maximum[str(float(w))]
            for a, t in enumerate(ordered):
                chunk = [seq[u] for u in ordered[a:] if t <= u < t+w]
                record['single'] = max(record['single'], sum(len(p)==1 for p in chunk)/float(w))
                record['octave'] = max(record['octave'], sum(len(p)==2 and max(p)-min(p)==12 for p in chunk)/float(w))
                record['groups'] = max(record['groups'], len(chunk)/float(w))
    assumed = tempo is None
    scale = (120 if assumed else tempo)/60
    # Use a full-quarter and two-quarter window; half-quarter figures remain descriptive.
    high = any(v['single']*scale > 18 or v['octave']*scale > 11
               for w,v in maximum.items() if float(w)>=1.)
    return dict(max_per_quarter=maximum, illustrative_bpm=120 if assumed else tempo,
                tempo_assumed=assumed, flag=high, invalid=invalid)


def gaps(ref, hyp, pairs):
    """Do not count each unmatched reference silence as inserted/deleted.
    Count surplus silent bars within intervals bounded by aligned groups;
    mixed nonempty unresolved groups are marked ambiguous rather than assigned.
    """
    out=[]
    def check(i,a,j,b,kind):
        rr, hh = ref[i:i+a], hyp[j:j+b]
        sr, sh = sum(not x for x in rr), sum(not x for x in hh)
        if sr != sh:
            out.append(dict(ref=i, read=j, ref_span=a, read_span=b, ref_silent=sr,
                            read_silent=sh, gap=kind,
                            ambiguous=any(rr) or any(hh), difference=sh-sr))
    u=v=0
    for i,a,j,b in pairs:
        if i>u or j>v:
            check(u,i-u,v,j-v,'gap')
        if a!=b:
            check(i,a,j,b,'split/merged')
        u,v=i+a,j+b
    if u<len(ref) or v<len(hyp):
        check(u,len(ref)-u,v,len(hyp)-v,'end')
    return out


def repeat_marks(root):
    """Physical measure index, not printed numbering or played repeat pass."""
    out = defaultdict(set)
    for part in root.findall('part'):
        for i,m in enumerate(part.findall('measure')):
            for node in m.findall('barline'):
                location = node.get('location','right')
                for r in node.findall('repeat'):
                    if r.get('direction') in ('forward','backward'):
                        out[i].add((location,'repeat',r.get('direction')))
                for e in node.findall('ending'):
                    out[i].add((location,'ending',e.get('type',''),e.get('number','')))
    return dict(out)


def repeat_diff(ref_marks, read_marks, aligned):
    """Count mismatches only where a unique physical-ref association exists."""
    matched_r,matched_h=set(),set()
    rows=[]
    for i,a,j,b in aligned:
        if a!=1 or b!=1:
            continue
        matched_r.add(i); matched_h.add(j)
        r,h=ref_marks.get(i,set()),read_marks.get(j,set())
        if r!=h:
            rows.append(dict(ref=i,read=j,missing=sorted(r-h),added=sorted(h-r)))
    return dict(mismatch=rows, unaligned_reference=sum(len(v) for i,v in ref_marks.items() if i not in matched_r),
                unaligned_read=sum(len(v) for j,v in read_marks.items() if j not in matched_h))


def compare_group(ref,hyp,performance):
    R,RL=ref; H,HL=hyp
    pairs=bench.align(R,H,performance)
    counts=Counter(ref_bars=len(R), read_bars=len(H), written_attacks=sum(map(len,H)),
                   expanded_attacks=sum(map(len,performance)))
    details=[]
    for i,a,j,b in pairs:
        if a!=1 or b!=1:
            continue
        counts['one_to_one']+=1
        row=dict(ref=i,read=j)
        for name, notes in (('written',H[j]),('tremolo_proxy',performance[j])):
            flags=pileups(R[i],notes)
            rates_=rates(notes,HL[j])
            ref_rate=rates(R[i],RL[i])['flag']
            counts[name+'_pileups']+=len(flags)
            counts[name+'_pileup_excess']+=sum(p['unexpected'] for p in flags)
            counts[name+'_max_pileup']=max(counts[name+'_max_pileup'],max((p['attacks'] for p in flags),default=0))
            counts[name+'_speed_flag']+=rates_['flag']
            counts[name+'_speed_flag_ref_not']+=rates_['flag'] and not ref_rate
            counts[name+'_invalid']+=rates_['invalid']
            if flags or rates_['flag'] or rates_['invalid']:
                row[name]=dict(pileups=flags, rates=rates_, reference_speed_flag=ref_rate)
        if len(row)>2:
            details.append(row)
    silence=gaps(R,H,pairs)
    for g in silence:
        label='ambiguous' if g['ambiguous'] else 'bracketed'
        counts[label+'_silent_surplus']+=max(0,g['difference'])
        counts[label+'_silent_deficit']+=max(0,-g['difference'])
    return dict(counts=dict(counts),flags=details,silence=silence)


def examine(path):
    reading=exact_bars.R.evidence.load(path)
    expanded=yardstick.expanded_bars(reading)
    results={}
    for label,ref,hyp,first,_ in census.groups_of(reading,True):
        results[label]=compare_group(ref,hyp,expanded[first:first+len(hyp[0])])
    return reading['name'],results


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('folder',type=Path); ap.add_argument('output',type=Path)
    ap.add_argument('--workers',type=int,default=4)
    args=ap.parse_args()
    run=json.loads((args.folder/'run.json').read_text())
    setup=(Path(run['reader']),Path(run['data']),True)
    exact_bars.prepare(*setup)
    files=sorted(args.folder.glob('*.pkl'))
    with ProcessPoolExecutor(args.workers,initializer=exact_bars.prepare,initargs=setup) as pool:
        scores=dict(pool.map(examine,files))
    total=Counter()
    for score in scores.values():
        for result in score.values():
            for k,v in result['counts'].items():
                total[k]=max(total[k],v) if k.endswith('_max_pileup') else total[k]+v
    report=dict(version=VERSION,score_count=len(scores),counts=dict(total),scores=scores,
                note='Aligned written/expanded tremolo proxy, not actual playback. 120 BPM alarms illustrative only; repeat marks require paired XML.')
    args.output.write_text(json.dumps(report,indent=2,default=lambda x:x.item()))
    print(json.dumps(report['counts'],indent=2,default=lambda x:x.item()))

if __name__=='__main__':
    main()


