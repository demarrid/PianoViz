"""Round 4 structural candidates: independent, transactional, opt-in.

All proposals use existing visible heads/printed values and source columns.
No reference or score identity enters production. Trial paths cannot mutate
the original events; only the selected timing fields change on acceptance.
"""
from collections import defaultdict, Counter
from statistics import median
import math
import clock

Q=clock.Q


def active(e):
    return not e.skipped


def written(e):
    if not e.values:
        return None
    return max(e.values,key=e.values.get)


def timing(e):
    return e.on,e.duration,e.ratio,e.voice,e.skipped


def propose_pickup(events,length,space):
    """Isolated short printed attack before the next independently anchored beat.

    Require an actual other-staff beat grid, and the source column to be
    consistent with ending on that beat. Do not move a beamed or tuplet note.
    Return a proposed onset only; never change a head or duration.
    """
    es=sorted((e for e in events if active(e)),key=lambda e:e.x)
    if length%Q or len({e.staff for e in es})!=2:
        return
    for e in es:
        if (len(e.heads)!=1 or e.group>=0 or e.beams or e.shake or e.ratio!='none'
            or not e.stem or e.duration not in (Q//2,Q//4,Q//8) or written(e)!=e.duration
            or e.values[e.duration]<.65):
            continue
        own=[a for a in es if a.staff==e.staff and a.voice==e.voice and a is not e]
        before=[a for a in own if a.x<e.x]
        after=[a for a in own if a.x>e.x]
        if not after:
            continue
        a=min(after,key=lambda h:h.x)
        if not a.heads or a.on%Q or not 0<a.on<length or a.on-e.duration<=e.on or a.on-e.on>Q:
            continue
        t=a.on-e.duration
        if before and max(b.on+b.duration for b in before)>t:
            continue
        other=[h for h in es if h.staff!=e.staff and h.heads]
        left=[h for h in other if h.on==a.on-Q]
        right=[h for h in other if h.on==a.on]
        if not left or not right:
            continue
        xl=median([h.x for h in left]); xr=median([h.x for h in right])
        if xr-xl<2*space or abs(a.x-xr)>.6*space or not xl<e.x<xr:
            continue
        wanted=xl+(1-e.duration/Q)*(xr-xl)
        actual=xl+(e.on-(a.on-Q))/Q*(xr-xl)
        if abs(e.x-wanted)>.20*(xr-xl) or abs(e.x-actual)<abs(e.x-wanted)+.15*(xr-xl):
            continue
        # Confirm another independently spaced beat, so unlikely alignment is
        # not a single arbitrary horizontal coincidence.
        adj=[h for h in other if h.on==a.on+Q or h.on==a.on-2*Q]
        if not any(abs((h.x-(xr if h.on>a.on else xl))/(xr-xl)-(1 if h.on>a.on else -1))<.35
                   for h in adj):
            continue
        return e,t


def path_for(events,length,space,C,requested,margin=3.):
    """Only rank an existing bounded path. Retain identities, ratios and durations."""
    es=sorted(events,key=lambda e:e.x)
    result=clock.decode_alternatives(es,length,space,C,k=5,beam=120,max_offers=200000)
    if not result['paths']:
        return
    old=result['paths'][0]['cost']
    for p in result['paths']:
        if p['cost']>old+margin:
            continue
        if all(z['skipped']==e.skipped and (e.skipped or
            (z['on'],z['duration'],z['ratio'])==(requested.get(id(e),e.on),e.duration,e.ratio))
            for e,z in zip(es,p['events'])):
            return p['cost']


def pickup(items,lengths,costs,C):
    changes={}
    for n,(events,sp) in enumerate(items):
        L=round(lengths[n]*Q)
        p=propose_pickup(events,L,sp)
        if p is None:
            continue
        e,t=p
        score=path_for(events,L,sp,C,{id(e):t})
        if score is None:
            continue
        old=e.on; e.on=t
        clock.number(events)
        changes[n]=dict(kind='isolated pickup',why=['independent measured beat columns, un-beamed short written attack, bounded existing path'],old_on=old,new_on=t)
        costs[n]=score
    return changes


def small_leaders(pages):
    """An already-detected grace group can admit its visually small neighbour.
    Use per-staff geometry and independently established size modes. A wholly
    miniature staff or unconfirmed small-note group is not evidence.
    """
    changed=0
    for page in pages:
        rows=defaultdict(list)
        for h in page.heads:
            if not clock.hollow(h):
                rows[h.system,h.staff].append(h)
        for (i,s),heads in rows.items():
            space=page.systems[i].staves[s].space
            small=[h for h in heads if h.h/space<.76 and h.w/space<.95]
            full=[h for h in heads if h.h/space>=.88 and h.w/space>=1.]
            if len(small)<3 or len(full)<8 or sum(h.grace for h in small)<2:
                continue
            if median(h.h for h in full)<1.3*median(h.h for h in small):
                continue
            by=defaultdict(list)
            for h in heads:
                by[h.bar].append(h)
            for group in by.values():
                ordered=sorted(group,key=lambda h:h.x)
                for a,b,c in zip(ordered,ordered[1:],ordered[2:]):
                    if a not in small or b not in small or c not in full or not (a.grace ^ b.grace):
                        continue
                    if not (.45*space<b.x-a.x<1.9*space and .45*space<c.x-b.x<2.4*space):
                        continue
                    if a.line and c.line is a.line or b.line and c.line is b.line:
                        continue
                    if not (.7<a.h/b.h<1.3 and .7<a.w/b.w<1.3):
                        continue
                    h=b if a.grace else a
                    h.grace=True;changed+=1
    return changed


def free_proposal(events,L,sp):
    """Only a severe collapsed group with two independently measured long runs.
    Return a full candidate state without mutating the bar. Reject possible
    ordinary/unnumbered tuplets and mixed voices.
    """
    es=[e for e in events if active(e)]
    if len(es)<20 or len({e.staff for e in es})!=2:
        return
    pile=Counter()
    for e in es:
        pile[e.on]+=len(e.heads)
    if max(pile.values(),default=0)<9:
        return
    rows=[sorted((e for e in es if e.staff==staff),key=lambda e:e.x) for staff in (0,1)]
    proposed={}
    lengths=[]
    for row in rows:
        if len(row)<8 or any(not e.heads or not e.values or e.shake or e.whole for e in row):
            return
        if len({e.stem for e in row})!=1 or not row[0].stem:
            return
        if any(b.x-a.x<.55*sp for a,b in zip(row,row[1:])):
            return
        if any(e.values[written(e)]<.75 or e.tuplet.get('none',0. if e.tuplet else 1.)<.8 for e in row):
            return
        at=0
        for e in row:
            d=written(e)
            if d<=0 or d>Q:
                return
            proposed[id(e)]=(at,d)
            at+=d
        lengths.append(at)
    duration=lengths[0]
    if lengths[1]!=duration or duration<=L*2.5:
        return
    if abs(rows[0][0].x-rows[1][0].x)>sp or abs(rows[0][-1].x-rows[1][-1].x)>2*sp:
        return
    # At least four independently aligned printed beat columns in both hands.
    a={proposed[id(e)][0]:e.x for e in rows[0]}
    b={proposed[id(e)][0]:e.x for e in rows[1]}
    common=set(a)&set(b)
    if len(common)<4 or any(abs(a[t]-b[t])>sp for t in common):
        return
    return duration, proposed


def free_bars(items,lengths,costs,C):
    changes={}
    for n,(events,sp) in enumerate(items):
        L=round(lengths[n]*Q)
        proposal=free_proposal(events,L,sp)
        if proposal is None:
            continue
        T,path=proposal
        # The two independent sequential printed paths agree. Verify native
        # search at their observed common length agrees on all identities.
        trial=clock.decode_alternatives(events,T,sp,C,k=5,beam=120,max_offers=200000)
        ordered=sorted(events,key=lambda e:e.x)
        chosen=next((p for p in trial['paths'] if all(not z['skipped'] and
                    (z['on'],z['duration'])==path.get(id(e)) and z['ratio']=='none'
                    for e,z in zip(ordered,p['events']))),None)
        if chosen is None:
            continue
        for e in ordered:
            e.on,e.duration=path[id(e)]; e.ratio='none'
        clock.number(events); lengths[n]=T/Q; costs[n]=chosen['cost']
        changes[n]=dict(kind='independent free-length evidence',why=['two matching complete printed runs and severe collapsed chord'],old_length=L/Q,new_length=T/Q)
    return changes


def signature(events,sp):
    es=sorted((e for e in events if active(e)),key=lambda e:(e.staff,e.x))
    if not 4<=len(es)<=48 or any(e.shake or e.skipped for e in es):
        return
    lo=min(e.x for e in es);hi=max(e.x for e in es)
    if hi-lo<3*sp:
        return
    # Shape and durations from observed notation, not decoded onset/pitch.
    sig=tuple((e.staff,len(e.heads),e.stem,written(e),bool(e.beams)) for e in es)
    pos=tuple((e.x-lo)/(hi-lo) for e in es)
    return es,sig,pos


def repeated(items,lengths,costs,C):
    """Nearby clearly similar measured shapes vote on existing timing paths.
    Frozen neighbors never use proposed updates from this pass.
    """
    shapes=[signature(events,sp) for events,sp in items]
    frozen=[tuple((e.on,e.duration,e.ratio) for e in x[0]) if x else None for x in shapes]
    changes={}
    for n,s in enumerate(shapes):
        if not s or not costs[n]>10:
            continue
        es,sig,pos=s; nearby=[]
        for k in range(max(0,n-16),min(len(items),n+17)):
            t=shapes[k]
            if k==n or not t or lengths[k]!=lengths[n] or costs[k]>8 or t[1]!=sig:
                continue
            if max(abs(a-b) for a,b in zip(pos,t[2]))>.075:
                continue
            nearby.append(frozen[k])
        if len(nearby)<2:
            continue
        want, count=Counter(nearby).most_common(1)[0]
        if count!=len(nearby) or want==frozen[n]:
            continue
        if any((d,r)!=(e.duration,e.ratio) for e,(_,d,r) in zip(es,want)):
            continue
        requested={id(e):on for e,(on,_,_) in zip(es,want)}
        score=path_for(items[n][0],round(lengths[n]*Q),items[n][1],C,requested,margin=3.)
        if score is None:
            continue
        for e in es:e.on=requested[id(e)]
        clock.number(items[n][0]);costs[n]=score
        changes[n]=dict(kind='similar printed bar timing',why=['at least two nearby high-agreement frozen observed shapes'],support=count)
    return changes


