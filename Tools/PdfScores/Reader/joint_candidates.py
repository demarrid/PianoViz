"""Local mutually exclusive optical identities, used only by opt-in reader experiments.

No context invents a head or sign. The old proposals are scored jointly when
their physical evidence is connected, rather than committed independently.
"""
from dataclasses import dataclass
from itertools import combinations

@dataclass(frozen=True)
class PresencePair:
    members: tuple
    reason: str
    price: float
    @property
    def x(self):return min(s.x for s in self.members)
    @property
    def box(self):return tuple(getattr(s,'box',getattr(s,'rest_box',())) for s in self.members)

def overlaps_head_rest(h,r):
    b=getattr(r,'rest_box',())
    return bool(b and h.staff==r.staff and b[0]<h.x<b[2] and b[1]<h.y<b[3])

def supported_pairs(proposals,heads,rests,limit=8):
    """Reuse existing optical evidence and prices; never relax their predicates."""
    choices=[]
    for a,b in combinations(proposals,2):
        ka,ha,pa,hsa,rsa=a
        kb,hb,pb,hsb,rsb=b
        add_head=[];drop_head=[];add_rest=[];drop_rest=[]
        reason=None
        if {ka,kb}=={'restore','restore-rest'} or {ka,kb}=={'drop','drop-rest'}:
            # Adding or deleting both competing identities would permit a duplicate or erase its ink.
            continue
        if ka==kb=='restore':
            if ha.line and ha.line is hb.line and ha.staff==hb.staff and abs(ha.pos-hb.pos)>=2:
                add_head=[ha,hb];reason='two separate reserve positions on one measured stem'
        elif {ka,kb}=={'drop','restore-rest'}:
            h,r=(ha,hb) if ka=='drop' else (hb,ha)
            if overlaps_head_rest(h,r):
                drop_head=[h];add_rest=[r];reason='exclusive observed head-to-rest swap'
        elif {ka,kb}=={'restore','drop-rest'}:
            h,r=(ha,hb) if ka=='restore' else (hb,ha)
            if overlaps_head_rest(h,r):
                add_head=[h];drop_rest=[r];reason='exclusive rest-to-observed-head swap'
        if not reason:continue
        hs=[h for h in heads if h not in drop_head]+add_head
        rs=[e for e in rests if e not in drop_rest]+add_rest
        if not hs or len({id(h) for h in hs})!=len(hs) or len({id(e) for e in rs})!=len(rs):
            continue
        # Conservative old evidence prices are additive, never presented as probability.
        pair=PresencePair((ha,hb),reason,pa+pb)
        choices.append((pair,hs,rs))
    return sorted(choices,key=lambda q:(q[0].price,q[0].x,q[0].reason))[:limit]


def staff_pairs(proposals,heads,rests,space,limit=8):
    """Two optically eligible staff changes at the same printed column, evaluated together."""
    out=[]
    moves=[q for q in proposals if q[0]=='staff']
    for a,b in combinations(moves,2):
        _,h,pa,ha,_=a;_,g,pb,hb,_=b
        if h is g or h.staff!=g.staff or abs(h.x-g.x)>.6*space:
            continue
        ah=next((q for q in ha if q is not h and q.box==h.box),None)
        bg=next((q for q in hb if q is not g and q.box==g.box),None)
        if ah is None or bg is None or ah.staff!=bg.staff or ah.staff==h.staff:
            continue
        if abs(ah.pos-bg.pos)<2:
            continue
        pair=PresencePair((h,g),'two measured alternative staff positions in one chord column',pa+pb)
        hs=[ah if q is h else bg if q is g else q for q in heads]
        out.append((pair,hs,rests))
    return sorted(out,key=lambda q:(q[0].price,q[0].x))[:limit]


@dataclass(frozen=True)
class SignAlternative:
    sign: str
    head: object
    alteration: object
    optical_proxy_cost: float
    reason: str


def sign_lattice(page,system,bar,limit=12):
    """Retain mutually exclusive actual accidental owners (including weak nulls).

    Geometry and fused class confidence are proxies, not independent probabilities.
    No candidate is generated from harmony. A physical glyph has a single owner.
    """
    import math
    import pitch
    sy=page.systems[system]
    lo,hi=sy.bars[bar:bar+2]; sp=sy.staves[0].space
    heads=[h for h in page.heads if h.system==system and h.bar==bar and not h.grace]
    options=[]
    for index,(alter,x0,y,x1,conf) in enumerate(pitch.accidentals(page.dets,sp,floor=.15)):
        if not lo-2*sp<x1<hi:continue
        near=[]
        for j,h in enumerate(heads):
            if h.x>x1-.2*sp and h.x-x1<4.5*sp and abs(h.y-y)<.55*sp:
                near.append((abs(h.y-y)/sp*2+max(0,h.x-h.w/2-x1)/sp*.22,j))
        if not near:continue
        tag=f'sign-{index}'
        alternatives=[SignAlternative(tag,j,alter,cost-math.log(max(conf,.001)),'visible glyph and eligible measured head')
                      for cost,j in sorted(near)[:3]]
        if conf<.5:
            alternatives.append(SignAlternative(tag,None,None,-math.log(max(1-conf,.001)),'weak optical candidate may be noise'))
        options.append(alternatives)
    return heads, options[:limit]


def sign_assignments(options,k=5,max_states=64):
    """Small mutually exclusive owner lattice, no reference and no automatic selection."""
    paths=[(0.,frozenset(),[])]
    for choices in options:
        next_=[]
        for cost,used,path in paths:
            for c in choices:
                if c.head is not None and c.head in used:continue
                next_.append((cost+c.optical_proxy_cost,used|({c.head} if c.head is not None else set()),path+[c]))
        # Ties are sorted by stable enumeration order, not reference labels.
        paths=sorted(next_,key=lambda p:p[0])[:max_states]
        if not paths:break
    return [(cost,path) for cost,_,path in paths[:k]]


def conditional_alterations(heads,path,fifths):
    """Per-measure accidental carry for a selected hypothetical ownership path.
    Cross-bar carry belongs to an independently supported tie, not this local lattice.
    """
    from pitch import SHARPS,FLATS
    chosen={q.head:q.alteration for q in path if q.head is not None}
    held={};out={}
    for j,h in sorted(enumerate(heads),key=lambda q:q[1].x):
        key=h.staff,h.step
        if j in chosen:held[key]=chosen[j]
        base=1 if h.step%7 in SHARPS[:max(0,fifths)] else -1 if h.step%7 in FLATS[:max(0,-fifths)] else 0
        out[j]=held.get(key,base)
    return out


def suffix_anchor(events,length,space):
    """Independent held full-bar sonority and regularly interleaved quarter-beat attacks.

    The first free quarter is visually between two confirmed half-offset attacks in
    the other hand. Later independently printed quarters anchor time. Return only
    a single onset hypothesis; never add/erase an event or infer a pitch.
    """
    import clock
    Q=clock.Q
    if length%Q or not 3<=length//Q<=6:return
    ordered=sorted((e for e in events if not e.skipped),key=lambda e:e.x)
    for staff in (0,1):
        own=[e for e in ordered if e.staff==staff]
        other=[e for e in ordered if e.staff!=staff]
        full=[e for e in own if e.heads and e.on==0 and e.duration==length and max(e.values,key=e.values.get)==length]
        full_other=[e for e in other if e.heads and e.on==0 and e.duration==length and max(e.values,key=e.values.get)==length]
        if len(full)!=1 or len(full_other)!=1:continue
        line=[e for e in own if e is not full[0]]
        if len(line)!=length//Q-1 or any(not e.heads or e.beams or e.shake or max(e.values,key=e.values.get)!=Q or e.duration!=Q for e in line):continue
        if line[0].on!=Q//2 or any(e.on!=(j+1)*Q for j,e in enumerate(line[1:],1)):continue
        ok=True
        for j,e in enumerate(line):
            wanted=(j+1)*Q
            left=[h for h in other if h.heads and h.on==wanted-Q//2]
            right=[h for h in other if h.heads and h.on==wanted+Q//2]
            if len(left)!=1 or len(right)!=1 or not left[0].x<e.x<right[0].x:
                ok=False;break
            gap=right[0].x-left[0].x
            if abs(e.x-(left[0].x+right[0].x)/2)>.35*gap:
                ok=False;break
        if ok:
            gaps=[b.x-a.x for a,b in zip(line,line[1:])]
            if gaps and min(gaps)>.5*space and max(gaps)<1.5*min(gaps):
                return line[0],Q


def rhythmic_choice(events,length,space,C):
    """Choose an existing K-best history only when independent optical timing anchors agree."""
    import clock
    anchor=suffix_anchor(events,length,space)
    if not anchor:return
    target,want=anchor
    ordered=sorted(events,key=lambda e:e.x)
    found=clock.decode_alternatives(ordered,length,space,C,k=5,beam=120,max_offers=200000)
    paths=found['paths']
    if not paths:return
    def equal(e,p):
        return e.skipped==p['skipped'] and (p['skipped'] or (e.on,e.duration,e.ratio)==(p['on'],p['duration'],p['ratio']))
    if not all(equal(e,p) for e,p in zip(ordered,paths[0]['events'])):return
    for path in paths[1:]:
        if path['cost']>paths[0]['cost']+C['space']:continue
        for e,p in zip(ordered,path['events']):
            if e is target:
                if p['skipped'] or p['on']!=want or (p['duration'],p['ratio'])!=(e.duration,e.ratio):break
            elif not equal(e,p):break
        else:
            return target,want,path['cost'],paths[0]['cost']


def rhythm_revisit(items,lengths,costs,C):
    """Optional structural ranker. Explicitly bounded local change, all pitches stay fixed."""
    import clock
    edits={}
    for n,(events,sp) in enumerate(items):
        proposal=rhythmic_choice(events,round(lengths[n]*clock.Q),sp,C)
        if proposal is None:continue
        e,t,new,old=proposal
        before=e.on;e.on=t
        clock.number(events)
        costs[n]=new
        edits[n]=dict(kind='joint timing',old=old,new=new,why=['independent sustained voices and interleaved confirmed beat columns'],
                      pitch=None,old_on=before,new_on=t)
    return edits
