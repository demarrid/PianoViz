"""Optical candidate trace v1. Diagnostic only; no reference access or reader choices."""
from dataclasses import dataclass, asdict
from hashlib import sha256
from pathlib import Path
import math
import numpy as np
import clock
import pitch

SCHEMA = 'vision-ambiguity-1'
MAX_RECORDS = 4096

def number(v):
    if isinstance(v, (int, np.integer)): return int(v)
    if isinstance(v, (float, np.floating)): return float(v) if math.isfinite(float(v)) else None
    return v

def json_value(v):
    if isinstance(v, dict): return {str(k):json_value(x) for k,x in v.items()}
    if isinstance(v, (list,tuple,np.ndarray)): return [json_value(x) for x in v]
    return number(v)

def box_of(obj):
    return tuple(map(float,obj['xyxy'] if isinstance(obj,dict) else obj.box))

def observation_id(page, box, family='note'):
    key = f'{page}:{family}:'+','.join(f'{x:.2f}' for x in box)
    return sha256(key.encode()).hexdigest()[:16]

@dataclass(frozen=True)
class PhysicalObservation:
    id: str
    box: tuple
    family: str
    existence_proxy: float
    class_votes: dict
    attribute_votes: dict
    provenance: str

@dataclass(frozen=True)
class PositionAlternative:
    staff: int
    position: int
    residual: object
    geometric_cost_delta: float
    source: str

@dataclass(frozen=True)
class HeadCandidate:
    observation: str
    status: str
    positions: tuple
    existence: str
    midi: object
    staff: int
    position: int
    source: str
    mutually_exclusive: str

class OpticalTrace:
    """Optional selected-bar page replay; stable IDs within a page/geometry version."""
    def __init__(self, page, bounds=None, limit=MAX_RECORDS):
        self.page, self.bounds = page, bounds
        self.limit = max(0,min(int(limit),MAX_RECORDS))
        self.records=[]
        self.omitted=0

    def __call__(self, stage, obj, reason, **detail):
        box=box_of(obj)
        if self.bounds and (box[2]<self.bounds[0] or box[0]>self.bounds[2]
                            or box[3]<self.bounds[1] or box[1]>self.bounds[3]):
            return
        if len(self.records)>=self.limit:
            self.omitted+=1
            return
        if isinstance(obj,dict):
            cls=obj['cls']; family=cls.split('_')[0]
            info=asdict(PhysicalObservation(observation_id(self.page,box,family),box,family,
                        float(obj['conf']),obj.get('votes',{cls:obj['conf']}),obj.get('attr_dist',{}),
                        'page-local template' if obj.get('twin') else 'fused detector evidence'))
        else:
            family='note'
            info=dict(id=observation_id(self.page,box),box=box,family=family,
                      existence_proxy=obj.conf, staff=obj.staff, system=obj.system,
                      position=obj.pos, centre=[obj.x,obj.y], stem=bool(getattr(obj,'line',None)),
                      class_votes=obj.dist, provenance='page-local corroboration' if hasattr(obj,'look') else 'head')
        self.records.append(json_value(dict(stage=stage,reason=reason,observation=info,detail=detail)))

def positions(h):
    out=[PositionAlternative(int(h.staff),int(h.pos),float(h.off),0.,'selected geometric position')]
    out.extend(PositionAlternative(int(s),int(p),None,float(c),'other measured staff')
               for s,p,c in h.others if (s,p)!=(h.staff,h.pos))
    if abs(h.off)>=.35 and abs(h.off)<=.65:
        p=h.pos+(1 if h.off>0 else -1)
        out.append(PositionAlternative(int(h.staff),int(p),float(h.off-(p-h.pos)),
                   float(abs(abs(h.off)-.5)*2),'near rounding boundary; residual only, not validated ledger'))
    return tuple(out[:5])

def head_candidate(h,page,status):
    key=observation_id(page,box_of(h))
    supported=bool(getattr(h,'line',None)) and getattr(h,'core',0)>.9
    # A strong corroborated head is not a freely skippable event.
    existence='mandatory' if status=='selected' and (supported or h.conf>=.55) else 'unresolved'
    return HeadCandidate(key,status,positions(h),existence,int(h.midi) if getattr(h,'clef','') else None,
                         int(h.staff),int(h.pos),'copied optical head' if hasattr(h,'look') else 'detector head',key)

def bar_location(reading,index):
    where=[(p,i,j) for p,page in enumerate(reading['info']['pages'])
           for i,s in enumerate(page.systems) for j in range(len(s.bars)-1)]
    return where[index]


def candidate_pitches(page,h):
    """Limited optical pitch candidates, not reference-aware. No unsupported new sign or head."""
    from pitch import CLEF,SEMI,SHARPS,FLATS
    candidates=set()
    if h.clef:
        candidates.add(int(h.midi))
    named=[q for q in page.heads if q.system==h.system and q.clef]
    for g in positions(h):
        if not (0<=g.staff<len(page.systems[h.system].staves)):
            continue
        line=page.systems[h.system].staves[g.staff]
        same=[q for q in named if q.staff==g.staff]
        if not same:continue
        nearest=min(same,key=lambda q:abs(q.x-h.x))
        clef=h.clef if h.clef and g.staff==h.staff else nearest.clef
        if clef not in CLEF:continue
        step=CLEF[clef]+g.position
        f=0
        if page.keys and h.system<len(page.keys):
            f=next((v for x,v in reversed(page.keys[h.system]) if x<=h.x),0)
        carry=[q for q in same if q.bar==h.bar and q.step==step and q.printed is not None and q.x<h.x-.3*line.space]
        base=max(carry,key=lambda q:q.x).printed if carry else (
            1 if step%7 in SHARPS[:max(0,f)] else -1 if step%7 in FLATS[:max(0,-f)] else 0)
        signs={base}
        if h.clef and g.staff==h.staff and g.position==h.pos:signs.add(h.alter)
        # Independently visible glyphs in the possible head's drawing column.
        y=line.y(h.x,g.position)
        for alter,x0,cy,x1,conf in pitch.accidentals(page.dets,line.space):
            if x1-.2*line.space < h.x < x1+4.5*line.space and abs(cy-y)<.55*line.space:
                signs.add(alter)
        shift=next((o for si,st,a,b,o,_ in page.lines if si==h.system and st==g.staff
                    and a-.5*line.space<h.x<b+.3*line.space and (g.position>-7 if o>0 else g.position<7)),0)
        candidates.update(12*(step//7+1)+SEMI[step%7]+v+12*shift for v in signs)
    return candidates


def curve_lattice(reading,index):
    """A local curve observation offers tie, different-pitch slur and unresolved roles."""
    import curves
    info=reading['info']
    held,arcs,spaces,edges=curves.gather(info['pages'],info['ends'],reading['L'],info['events'])
    here={h.system for h in held if h.bar==index}
    if not here:return []
    arcs=[q for q in arcs if any(abs(q[1]-s)<=1 for s in here)]
    ties=curves.candidates(held,arcs,spaces,edges)
    scores=curves.weighed([f for f,*_ in ties],curves.RULE['belief']) if ties else []
    slurs=curves.slur_hypotheses(held,arcs,spaces)
    chosen={(int(pg),tuple(box)) for pg,box in info.get('tie_arcs',[])}
    def head_id(q):
        pg=q.page;name=Path(reading['pngs'][pg]).name
        page_id=sha256((reading['name']+':'+name+':'+str(pg)).encode()).hexdigest()[:12]
        return observation_id(page_id,box_of(q.head))
    out=[]
    for c,(page,sy,box,confidence,ends) in enumerate(arcs):
        local=[(f,a,z,float(scores[k])) for k,(f,q,a,z) in enumerate(ties) if q==c and index in (a.bar,z.bar)]
        other=[(v,ca,cz,a,z) for v,ca,cz,a,z in slurs.get(c,[]) if index in (a.bar,z.bar)]
        if not local and not other:continue
        out.append(dict(page=page,box=box,confidence_proxy=confidence,ends=ends,
            selected_as_tie=(page,tuple(box)) in chosen,
            exclusive_roles=['tie','slur','unresolved'],
            tie_candidates=[dict(first=head_id(a),second=head_id(z),score=v,endpoint_costs=f[19:21],
                                  conditional_accidental_carry=z.head.printed is None,
                                  stronger_slur=curves.slur_competes(f,a,z,slurs.get(c,[]))) for f,a,z,v in local],
            slur_candidates=[dict(first=head_id(a),second=head_id(z),endpoint_costs=[ca,cz],cost_proxy=v)
                             for v,ca,cz,a,z in other]))
        if len(out)>=64:break
    return out

def capture(reading,index,replay=True,k=3):
    import clockread as R
    page_no,sy,bar=bar_location(reading,index)
    info=reading['info'];page=info['pages'][page_no];system=page.systems[sy]
    png=Path(reading['pngs'][page_no]); page_id=sha256((reading['name']+':'+png.name+':'+str(page_no)).encode()).hexdigest()[:12]
    x0,x1=system.bars[bar:bar+2]
    sp=system.staves[0].space
    bounds=(x0-2*sp,min(s.mid()-10*s.space for s in system.staves),
            x1+2*sp,max(s.mid()+10*s.space for s in system.staves))
    trace=OpticalTrace(page_id,bounds)
    tokens=[]
    if replay:
        _,tokens,_=R.page_of(png,R.cached(png),trace=trace)
    else:
        stored=R.evidence.load(R.cached(png));tokens=stored['tokens']
    events=info['events'][index]
    tied={id(z.head) for _,z,_ in info['ties']}
    final=[];alternatives=[]
    for e in events:
        final.append(dict(on=e.on,duration=e.duration,ratio=e.ratio,staff=e.staff,voice=e.voice,
                          heads=[dict(id=observation_id(page_id,box_of(h)),pitch=h.midi,
                                      tied_continuation=id(h) in tied) for h in e.heads]))
        alternatives.append(dict(heads=[observation_id(page_id,box_of(h)) for h in e.heads],
                                 written_values=e.values,tuplet=e.tuplet,
                                 onset_top=[(int(k),float(e.onset[k])) for k in np.argsort(-e.onset)[:5]] if e.onset is not None else [],
                                 timing_options=[dict(ticks=d,ratio=r,value_cost=v,tuplet_cost=t)
                                                 for d,r,v,t in clock.choices(e,clock.COST)],
                                 selected=final[-1]))
    hs=[h for h in page.heads if h.system==sy and h.bar==bar]
    reserve=[h for h in getattr(page,'reserve',[]) if h.system==sy and h.bar==bar]
    chosen_heads={id(h) for e in events for h in e.heads}
    candidates=[dict(asdict(head_candidate(h,page_id,'selected' if id(h) in chosen_heads else 'geometry-only')),pitch_candidates=sorted(candidate_pitches(page,h))) for h in hs]+[
                dict(asdict(head_candidate(h,page_id,'reserve')),pitch_candidates=sorted(candidate_pitches(page,h))) for h in reserve]
    # Raw token rows are per pass; no independent-probability assumption.
    scale=[]
    zoom=page.zoom
    for pass_index,rows in enumerate(tokens):
        for box,fam,real,attrs in rows:
            a,b,c,d=box
            # page replay tokens may already have been enlarged; cached evidence is unscaled
            q=box if replay else [x*zoom for x in box]
            if q[2]<bounds[0] or q[0]>bounds[2] or q[3]<bounds[1] or q[1]>bounds[3]: continue
            scale.append(dict(pass_index=pass_index,box=q,family=fam,real_proxy=real,attributes=attrs))
    from joint_candidates import sign_lattice,sign_assignments,conditional_alterations
    sign_heads,sign_options=sign_lattice(page,sy,bar)
    key_signature=next((v for x,v in reversed(page.keys[sy]) if x<=x0),0) if page.keys else 0
    sign_paths=[dict(cost=cost,owners=[asdict(q) for q in path],carry=conditional_alterations(sign_heads,path,key_signature)) for cost,path in sign_assignments(sign_options)]
    search=clock.decode_alternatives(events,round(reading['L'][index]*clock.Q),sp,k=k,max_offers=200000) if k else None
    return json_value(dict(schema=SCHEMA, page=page_no,system=sy,bar=bar,read_index=index,
        source_page_name=png.name,zoom=zoom,bounds=bounds,geometry='pages32',
        probability_status='uncalibrated scores; missing detector-logit/scale box histories cannot be reconstructed',
        note='Geometry replay records upstream decisions; final event options are recomputed from retained event distributions, not the full historical search.',
        optical_trace=trace.records,trace_omitted=trace.omitted,scale_evidence=scale[:MAX_RECORDS],scale_omitted=max(0,len(scale)-MAX_RECORDS),
        candidate_heads=candidates,event_alternatives=alternatives,curve_candidates=curve_lattice(reading,index),sign_candidates=[[asdict(q) for q in g] for g in sign_options],sign_candidate_paths=sign_paths,chosen=final,
        chosen_cost=info['cost'][index],meter_quarters=reading['L'][index],nbest_final_events=search,
        edits=info.get('edits',{}).get(index),habits=info.get('habits',{}).get(index),
        limitations=['No calibrated probability','N-best is a bounded re-search of final event candidates; the original winner remains exported','Note existence/staff/pitch alternatives are not jointly searched in this baseline']))

def overlay(png,trace,out):
    """Annotate original scan with observed boxes, not a synthesized score."""
    import cv2
    img=cv2.imread(str(png),cv2.IMREAD_COLOR)
    if img is None: raise ValueError('Cannot read supplied scan')
    z=trace['zoom'];x0,y0,x1,y1=trace['bounds']
    a,b=max(0,math.floor(x0/z)),max(0,math.floor(y0/z))
    c,d=min(img.shape[1],math.ceil(x1/z)),min(img.shape[0],math.ceil(y1/z))
    crop=img[b:d,a:c].copy()
    if not crop.size: raise ValueError('Empty crop')
    magnify=max(1.,min(5.,650/max(1,crop.shape[1])))
    if magnify>1:crop=cv2.resize(crop,None,fx=magnify,fy=magnify,interpolation=cv2.INTER_CUBIC)
    seen=set()
    for record in trace['optical_trace']:
        obs=record['observation']
        if obs['family']!='note' or record['stage'] not in ('standing','reserve','head_screen'): continue
        key=(obs['id'],record['stage'])
        if key in seen:continue
        seen.add(key)
        x,y,u,v=obs['box']; pt=(round((x/z-a)*magnify),round((y/z-b)*magnify)); qr=(round((u/z-a)*magnify),round((v/z-b)*magnify))
        color=(30,140,40) if record['stage']=='standing' and record['reason']=='accepted head' else (0,130,255)
        cv2.rectangle(crop,pt,qr,color,1 if magnify<2 else 2)
        if record['stage']!='head_screen':
            cv2.putText(crop,obs['id'][:4],(pt[0],max(12,pt[1]-3)),cv2.FONT_HERSHEY_SIMPLEX,.42,color,1)
    if not cv2.imwrite(str(out),crop):raise IOError('Cannot write overlay')
