"""Bounded no-retraining probe for ObjRecall measure-centre suppression.

The deployed detector is single-objectness PeakRelational (obj-recall-30m).
One 3x3 peak pool precedes class assignment. A large measure box can win a
cell next to small printed glyph ink. We keep the original decode untouched,
then reclassify bounded secondary cells in page context. Added hypotheses
are distinct from existing symbols; no reference content is used.

This is an experimental path, not default. Source model and weights stay
unchanged. Raw diagnostic probabilities are scores, not calibrated truth.
"""
import math
from collections import Counter
import numpy as np
from fuse import family, fuse
from layout import Ink, staff_space

SCHEMA='obj-recall-collision-1'
MAX_EXTRA=96
# The C/D trials implement the ideas reported in Apache-2.0 Copisteria
# PRs #30 and #31, without changing the vendored model or its weights.
FAMILIES={'note','rest','accid'}


def centre(box):
    return (box[0]+box[2])/2, (box[1]+box[3])/2


def size_ok(cls, box, sp):
    w,h=box[2]-box[0],box[3]-box[1]
    lo,hi={'note':(.28,1.95),'rest':(.25,3.5),'accid':(.2,3.3)}.get(family(cls),(99,0))
    return lo*sp<=w<=hi*sp and lo*sp<=h<=hi*sp


def overlaps_symbol(a,b,sp):
    """Guard against duplicated detections. Nearby but distinct chord heads survive."""
    if family(a['cls'])!=family(b['cls']):
        return False
    x,y=centre(a['xyxy']); u,v=centre(b['xyxy'])
    return abs(x-u)<.40*sp and abs(y-v)<.31*sp


def competing_ink(a,b,sp):
    """Conservative novelty screen for class-only confidence trials.
    Preserve competing raw classifications in trace, not two musical glyphs.
    Distinct adjacent noteheads can differ by one half-staff space.
    """
    af,bf=family(a['cls']),family(b['cls'])
    if af not in FAMILIES or bf not in FAMILIES:
        return False
    x,y=centre(a['xyxy']);u,v=centre(b['xyxy'])
    dx,dy=abs(x-u)/sp,abs(y-v)/sp
    if af==bf=='note':
        return dx<.45 and dy<.34
    if af==bf:
        return dx<.72 and dy<.62
    return {af,bf}=={'note','rest'} and dx<.45 and dy<.38


def visible(gray, box, sp):
    """Require local dark ink away from image border. Not a shape classifier."""
    x,y=centre(box)
    r=max(1,int(.32*sp))
    ix,iy=round(x),round(y)
    g=gray[max(0,iy-r):iy+r+1,max(0,ix-r):ix+r+1]
    return bool(g.size and np.mean(g<150)>.09)


def neighbours(obj, peaks, measures, stride, scale, sp, variant):
    """Return secondary cells, never accepted peaks. A: within pool radius
    of a winning measure. B: same neighbourhood with dense size/centre
    agreement before the expensive second classifier. B further extends to
    two cells to catch displaced dense predictions; it remains local.
    """
    H,W=obj.shape
    result={}
    for det,y,x in measures:
        for dy in range(-2 if variant=='B' else -1,3 if variant=='B' else 2):
            for dx in range(-2 if variant=='B' else -1,3 if variant=='B' else 2):
                yy,xx=y+dy,x+dx
                if not (0<=yy<H and 0<=xx<W) or (yy,xx) in peaks:
                    continue
                s=float(obj[yy,xx])
                if s<.025:
                    continue
                # target nearby physical observation, not every cell of bar
                a,b=centre(det['xyxy'])
                if abs(xx*stride/scale-a)>1.15*sp or abs(yy*stride/scale-b)>1.15*sp:
                    continue
                result[(yy,xx)]=(s,y,x)
    return sorted(result,key=lambda p:(-result[p][0],p))[:MAX_EXTRA], result


def secondary(detector, arr, scale, gray, sp, variant='A', cap=MAX_EXTRA):
    """Run exact original forward and decode; classify secondary cells, retaining raw evidence.
    No learned outputs of the original call are replaced by expanded-context outputs.
    """
    torch=detector.torch; model=detector.model
    if not all(hasattr(model,k) for k in ('_run','k_infer','n_cls','stride')):
        raise TypeError('unexpected architecture; refusing incompatible probe')
    H0,W0=arr.shape; H,W=math.ceil(H0/32)*32,math.ceil(W0/32)*32
    x=torch.ones(1,1,H,W,device=detector.device)
    x[0,0,:H0,:W0]=torch.from_numpy(arr).to(detector.device)
    with torch.no_grad(),torch.autocast('cuda',dtype=torch.bfloat16,enabled=detector.device.startswith('cuda')):
        out=model(x)
    base_tensor=detector.M.decode(model,out,thresh=.05)[0]
    base=detector._records(base_tensor,scale)
    coords=base_tensor['cell'].cpu().tolist()
    measures=[(d,*cell) for d,cell in zip(base,coords) if d['cls']=='measure' and d['conf']>.4]
    # Actual pre-suppression ranking is identical to the deployed decoder.
    from copisteria.detector.small.arch2 import _peaks
    obj=torch.sigmoid(out['obj'].float())[0,0]
    h,w=obj.shape
    s,idx=_peaks(obj[None],model.k_infer,.025)
    peak_cells=list(zip((idx//w).cpu().tolist(),(idx%w).cpu().tolist()))
    peak_set=set(peak_cells)
    candidates, context=neighbours(obj.cpu().numpy(),peak_set,measures,model.stride,scale,sp,variant)
    if variant=='B':
        reg=out['reg'][0].float().cpu().numpy()
        candidates=[(y,x) for y,x in candidates
                    if .18*sp < math.exp(min(6,float(reg[0,y,x])))*model.stride/scale < 3.4*sp
                    and .18*sp < math.exp(min(6,float(reg[1,y,x])))*model.stride/scale < 3.6*sp]
    candidates=candidates[:cap]
    trace=dict(schema=SCHEMA,variant=variant,scale=scale,staff_space=sp,objectness_peaks=len(peak_cells),
               accepted=[dict(cell=c,cls=d['cls'],score=d['conf'],box=d['xyxy']) for c,d in zip(coords,base)],
               proposed=len(candidates),eligible_cells=len(context),capped=len(context)>cap,raw=[])
    if not candidates and variant!='D':
        return base,[],trace
    tiny=[]
    if variant=='D':
        heights=[m['xyxy'][3]-m['xyxy'][1] for m,_,_ in measures if m['xyxy'][3]-m['xyxy'][1]>2*sp]
        typical=float(np.median(heights)) if heights else 4*sp
        tiny=[(i,c) for i,c in enumerate(peak_cells) if any(tuple(v[1:])==c and v[0]['xyxy'][3]-v[0]['xyxy'][1]<.5*typical for v in measures)]
    if not candidates and not tiny:
        return base,[],trace
    all_cells=peak_cells+candidates
    cy=torch.tensor([c[0] for c in all_cells],device=detector.device)[None]
    cx=torch.tensor([c[1] for c in all_cells],device=detector.device)[None]
    with torch.no_grad():
        logit,ref,attr,r=model._run(out,cy,cx,torch.zeros_like(cy,dtype=torch.bool))
        n=len(peak_cells)
        hl=logit[0,n:].float(); ps=torch.softmax(hl,-1)
        pc,cls=ps[:,:model.n_cls].max(-1)
        score=obj[cy[0,n:],cx[0,n:]]*pc
        r=r[0,n:].float()+ref[0,n:].float()[:,[2,3,0,1]]
        rw,rh=torch.exp(r[:,0])*model.stride,torch.exp(r[:,1])*model.stride
        rx=(cx[0,n:].float()+r[:,2])*model.stride; ry=(cy[0,n:].float()+r[:,3])*model.stride
        boxes=torch.stack([rx-rw/2,ry-rh/2,rx+rw/2,ry+rh/2],1)
        dets=detector._records(dict(boxes=boxes,scores=pc if variant in ('C','D') else score,cls=cls,attrs=attr[0,n:]),scale)
        class_p=pc.cpu().tolist()
        top=hl.topk(4,dim=1)
        background=hl[:,model.n_cls].cpu().tolist()
        top_values=top.values.cpu().tolist(); top_ids=top.indices.cpu().tolist()
    keep=[]
    for k, (cell,d) in enumerate(zip(candidates,dets)):
        score,y,x=context[cell]
        reason='candidate'
        if variant in ('C','D'):
            d['raw_objectness']=score
            d['conditional_class_score']=class_p[k]
            d['score_kind']='class-only after measure-centre suppression' 
        if family(d['cls']) not in FAMILIES:
            reason='not-glyph'
        elif d['conf']<(.35 if variant in ('C','D') else .05):
            reason='classifier-score'
        elif not size_ok(d['cls'],d['xyxy'],sp) or (variant in ('C','D') and not size_from_page(d,base,sp)):
            reason='size'
        elif not visible(gray,d['xyxy'],sp):
            reason='no-ink'
        elif any((competing_ink if variant in ('C','D') else overlaps_symbol)(d,b,sp) for b in base+keep):
            reason='duplicate'
        else:
            keep.append(d)
        trace['raw'].append(dict(cell=cell,winner=(y,x),objectness=score,box=d['xyxy'],
            cls=d['cls'],score=d['conf'],conditional_class_score=class_p[k],top_logits=[(detector.classes[c] if c<len(detector.classes) else 'background',v)
                for c,v in zip(top_ids[k],top_values[k])],background_logit=background[k],reason=reason))
    # D adds an explicit alternate class at a physically too-small measure peak.
    if tiny:
        measure_id=detector.classes.index('measure')
        for i,cell in tiny:
            logits=logit[0,i].float().clone()
            logits[measure_id]=-1e9
            prob=torch.softmax(logits,-1)
            val,ix=prob[:model.n_cls].max(0)
            cls_name=detector.classes[int(ix)]
            same=[m for m,y,x in measures if (y,x)==cell][0]
            if family(cls_name) not in FAMILIES or float(val)<.35:
                continue
            u,v=centre(same['xyxy'])
            shape=class_size(cls_name,base,sp)
            if shape is None:
                continue
            width,height=shape
            # Candidate score is conditional on the rejected structural class;
            # preserve this distinction instead of masquerading as objectness.
            box=[u-width/2,v-height/2,u+width/2,v+height/2]
            d=detector._records(dict(boxes=torch.tensor([[z*scale for z in box]],device=detector.device),
                                     scores=val.reshape(1),cls=ix.reshape(1),attrs=attr[0,i:i+1]),scale)[0]
            d['score_kind']='conditional class excluding undersized measure'
            d['raw_objectness']=float(obj[cell]);d['conditional_class_score']=float(val)
            reason='candidate'
            if not visible(gray,box,sp):reason='no-ink'
            elif any(competing_ink(d,b,sp) for b in base+keep):reason='duplicate'
            else:keep.append(d)
            trace['raw'].append(dict(cell=cell,winner=cell,objectness=float(obj[cell]),box=box,
                cls=cls_name,score=float(val),conditional_class_score=float(val),reason=reason,variant='undersized-measure'))
    return base,keep,trace


def class_size(cls,base,sp):
    peers=[d for d in base if d['cls']==cls and d['conf']>.4]
    if not peers and family(cls) in ('note','accid'):
        peers=[d for d in base if family(d['cls'])==family(cls) and d['conf']>.4]
    if peers:
        return tuple(np.median([[d['xyxy'][2]-d['xyxy'][0],d['xyxy'][3]-d['xyxy'][1]] for d in peers],axis=0))
    # Explicit staff-normalized prior only for familiar glyph shapes; an
    # unknown solitary rest is not silently given a fabricated box.
    return (1.2*sp,.95*sp) if family(cls)=='note' else None


def size_from_page(d,base,sp):
    proposed=class_size(d['cls'],base,sp)
    if proposed is None:
        # A solitary rest remains an observed candidate by its measured box,
        # rather than depending on unavailable same-class median.
        return family(d['cls'])=='rest' and size_ok(d['cls'],d['xyxy'],sp)
    box=d['xyxy'];w,h=box[2]-box[0],box[3]-box[1]
    return .60*proposed[0]<=w<=1.6*proposed[0] and .60*proposed[1]<=h<=1.6*proposed[1]


def additions(base, proposals, sp, strict=False):
    """Require genuinely new fused identity and two independent scale observations,
    or strong single suppressed classification (diagnostic A/B uses same gate).
    Base fused detections stay byte-for-value; existing classes and locations are not
    changed by the raw second look. No added double-count of old observation.
    """
    fused_base=fuse(base)
    new=[]
    for d in fuse(proposals,floor=.10):
        support=sum(any(overlaps_symbol(d,q,sp) for q in p) for p in proposals)
        if support<2 and d['conf']<.18:
            continue
        if any((competing_ink if strict else overlaps_symbol)(d,b,sp) for b in fused_base+new):
            continue
        new.append(d)
    return fused_base,new


def page(engine, gray, variant='A'):
    from PIL import Image
    from fuse import SCALES
    sp=staff_space(Ink(gray)) or 21
    im=Image.fromarray(gray); size=engine.size(sp,max(gray.shape))
    base,proposed,trace=[],[],[]
    for q in SCALES:
        arr,scale=engine.detector.prepare(im,round(size*q/32)*32)
        a,b,t=secondary(engine.detector,arr,scale,gray,sp,variant)
        base.append(a); proposed.append(b); trace.append(t)
    old,new=additions(base,proposed,sp)
    # Keep baseline token rows independent of the hypothetical symbol. Attributes on the
    # new detections already carry their own optical logits/proxy scores. No invented
    # timing values; subsequent geometry and clock derive any actual candidate timing.
    tokens=engine.tokens(gray,base)
    return dict(shape=gray.shape,dets=old,tokens=tokens),dict(shape=gray.shape,dets=old+new,tokens=tokens),trace,new



def paired_classes(engine,gray):
    """C and D share exactly the same forward/expanded-context logits.
    D adds only its undersized-measure proposals. Reuse base tokens and
    classifier output, not prior cache, for an independent ablation."""
    from PIL import Image
    from fuse import SCALES
    sp=staff_space(Ink(gray)) or 21
    im=Image.fromarray(gray);size=engine.size(sp,max(gray.shape))
    base,prop_c,prop_d,trace_c,trace_d=[],[],[],[],[]
    for q in SCALES:
        arr,scale=engine.detector.prepare(im,round(size*q/32)*32)
        a,b,t=secondary(engine.detector,arr,scale,gray,sp,'D')
        base.append(a);prop_d.append(b)
        prop_c.append([d for d in b if d.get('score_kind')!='conditional class excluding undersized measure'])
        trace_d.append(t)
        trace_c.append(dict(t,variant='C',raw=[d for d in t['raw'] if d.get('variant')!='undersized-measure']))
    old,c=additions(base,prop_c,sp,strict=True);_,d=additions(base,prop_d,sp,strict=True)
    tokens=engine.tokens(gray,base)
    # Same serialization order as the independent A/B baseline permits an
    # exact byte-identity proof before reusing already fresh geometry.
    record = lambda dets: dict(shape=gray.shape,dets=dets,tokens=tokens)
    return record(old), {'C':(record(old+c),trace_c,c),'D':(record(old+d),trace_d,d)}

