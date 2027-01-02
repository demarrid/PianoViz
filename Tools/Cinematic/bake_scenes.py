"""Build Vision fixed-camera sets and bake Cycles lighting and articulated key poses."""
import sys
import math
import random
from math import cos, sin, pi
from pathlib import Path
import struct
import bpy
import numpy as np
from mathutils import Vector, Matrix
from bpy_extras.object_utils import world_to_camera_view
from PIL import Image

scene_name, output, width, samples = sys.argv[1:5]
width, samples = int(width), int(samples)
stage, home, upright, library = [scene_name == s for s in ('StageGrand','HomeGrand','HomeUpright','GrandLibrary')]
assert stage or home or upright or library
random.seed(42)
rnd = random.uniform
pick = random.choice
out = Path(output).resolve()
out.mkdir(exist_ok=True,parents=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
s = bpy.context.scene
s.render.engine='CYCLES'
p=bpy.context.preferences.addons['cycles'].preferences
p.compute_device_type='OPTIX'
p.refresh_devices()
for d in p.devices:
    d.use=d.type=='OPTIX'
if any(d.use for d in p.devices):
    s.cycles.device='GPU'
s.cycles.samples=samples
s.cycles.max_bounces=7
s.cycles.diffuse_bounces=4
s.cycles.volume_bounces=1
s.cycles.sample_clamp_indirect=6
s.cycles.use_denoising=True
s.cycles.use_adaptive_sampling=False
s.render.use_persistent_data=True
s.render.resolution_x=width
s.render.resolution_y=height=width*9//16
s.render.resolution_percentage=100
s.render.image_settings.file_format='PNG'
s.render.image_settings.color_mode='RGB'
s.view_settings.view_transform='AgX'
s.view_settings.look='AgX - Medium High Contrast'
s.world=bpy.data.worlds.new('Ambient')
s.world.color=(.055,.046,.035) if stage or library else (.46,.52,.65)
s.use_nodes=True
comp=s.node_tree
comp.nodes.clear()
glare=comp.nodes.new('CompositorNodeGlare')
glare.glare_type='FOG_GLOW'
glare.quality='HIGH'
glare.inputs['Threshold'].default_value=2
glare.inputs['Strength'].default_value=.26
glare.inputs['Size'].default_value=.38
comp.links.new(comp.nodes.new('CompositorNodeRLayers').outputs['Image'],glare.inputs[0])
comp.links.new(glare.outputs[0],comp.nodes.new('CompositorNodeComposite').inputs[0])

def material(name,color,rough=.4,metal=0,grain=None,glow=0,coat=0):
    m=bpy.data.materials.new(name)
    m.use_nodes=True
    n=m.node_tree.nodes
    link=m.node_tree.links.new
    bs=n.get('Principled BSDF').inputs
    bs['Base Color'].default_value=(*color,1)
    bs['Metallic'].default_value=metal
    bs['Roughness'].default_value=rough
    bs['Coat Weight'].default_value=coat
    bs['Coat Roughness'].default_value=.095
    if glow:
        bs['Emission Color'].default_value=(*color,1)
        bs['Emission Strength'].default_value=glow
    if grain:
        mul=n.new('ShaderNodeVectorMath')
        mul.operation='MULTIPLY'
        mul.inputs[1].default_value=grain
        link(n.new('ShaderNodeTexCoord').outputs['Object'],mul.inputs[0])
        noise=n.new('ShaderNodeTexNoise')
        noise.inputs['Detail'].default_value=5
        noise.inputs['Roughness'].default_value=.68
        link(mul.outputs[0],noise.inputs[0])
        ramp=n.new('ShaderNodeValToRGB')
        for e,fac in zip(ramp.color_ramp.elements,((.623,1.294) if stage and name=='Maple' else (.32,1.38))):
            e.position=.2 if fac<1 else .8
            e.color=(*(c*fac for c in color),1)
        link(noise.outputs[0],ramp.inputs[0])
        link(ramp.outputs[0],bs['Base Color'])
        bump=n.new('ShaderNodeBump')
        bump.inputs['Strength'].default_value=.037 if upright and coat else .21
        bump.inputs['Distance'].default_value=.00008 if coat else .00055
        link(noise.outputs[0],bump.inputs['Height'])
        link(bump.outputs[0],bs['Normal'])
        remap=n.new('ShaderNodeMapRange')
        remap.inputs[3].default_value=rough*.64
        remap.inputs[4].default_value=rough*1.36
        link(noise.outputs[0],remap.inputs[0])
        link(remap.outputs[0],bs['Roughness'])
    if name=='Plaster' and upright:
        bump.inputs['Strength'].default_value=.082
        for e,fac in zip(ramp.color_ramp.elements,(.78,1.18)):
            e.color=(*(c*fac for c in color),1)
    if name in ('Maple','Ebonized walnut'):
        # Irregular pores cross the sawn grain. There is a different lengthwise
        # starting point on each board even where the species is identical.
        coords=n.new('ShaderNodeTexCoord').outputs['Object']
        shift=n.new('ShaderNodeVectorMath')
        shift.operation='ADD'
        link(coords,shift.inputs[0])
        link(n.new('ShaderNodeObjectInfo').outputs['Random'],shift.inputs[1])
        link(shift.outputs[0],mul.inputs[0])
        noise.inputs['Distortion'].default_value=.31
        stretch=n.new('ShaderNodeVectorMath')
        stretch.operation='MULTIPLY'
        stretch.inputs[1].default_value=(14,321,6) if name=='Maple' else (6,164,274)
        link(shift.outputs[0],stretch.inputs[0])
        pores=n.new('ShaderNodeTexNoise')
        pores.inputs['Scale'].default_value=1.82
        pores.inputs['Detail'].default_value=2.7
        link(stretch.outputs[0],pores.inputs[0])
        link(pores.outputs[0],bump.inputs['Height'])
        bump.inputs['Strength'].default_value=.135 if name=='Maple' else .185
        bump.inputs['Distance'].default_value=.00019
        if name=='Ebonized walnut':
            bs['Coat Roughness'].default_value=.152
            remap.inputs[3].default_value=.191
            remap.inputs[4].default_value=.484
            bs['Specular IOR Level'].default_value=.346
    if stage and name=='Black lacquer':
        bs['Coat Roughness'].default_value=.052
        remap.inputs[3].default_value=.059
        remap.inputs[4].default_value=.097
    if name=='Leather' and (upright or stage or home):
        bs['Specular IOR Level'].default_value=.064 if upright else .17
        remap.inputs[3].default_value=.424
        remap.inputs[4].default_value=.673
    if name in ('Linen','Sage linen','Brocade','Damask','Indigo wool','Fawn wool','Leather'):
        bs['Sheen Weight'].default_value=(.004 if upright else .022) if name=='Leather' else .19
    if metal:
        bs['Anisotropic'].default_value=.29
    if library and name=='Morocco':
        # Patina varies per volume, even within a set.
        stain=n.new('ShaderNodeTexNoise')
        stain.noise_dimensions='4D'
        stain.inputs['Scale'].default_value=17
        stain.inputs['Detail'].default_value=6
        link(n.new('ShaderNodeTexCoord').outputs['Object'],stain.inputs[0])
        link(n.new('ShaderNodeObjectInfo').outputs['Random'],stain.inputs['W'])
        link(stain.outputs[0],ramp.inputs[0])
        ramp.color_ramp.elements[0].position=.34
        ramp.color_ramp.elements[1].position=.613
    if name in ('Brocade','Damask','Indigo wool','Fawn wool'):
        # Jacquard repeat in local metres, with a noise-distorted thread edge.
        def op(kind,a,b=0):
            node=n.new('ShaderNodeMath')
            node.operation=kind
            for socket,value in zip(node.inputs,(a,b)):
                if isinstance(value,(int,float)):
                    socket.default_value=value
                else:
                    link(value,socket)
            return node.outputs[0]
        xyz=n.new('ShaderNodeSeparateXYZ')
        link(n.new('ShaderNodeTexCoord').outputs['Object'],xyz.inputs[0])
        x,y,z=xyz.outputs
        def wave(v,f):
            return op('SINE',op('MULTIPLY',v,f))
        a=op('ADD',x,op('MULTIPLY',y,.26))
        b=op('ADD',z,op('MULTIPLY',y,.89))
        if name=='Brocade':
            a,b=y,z
        # Build the textile repeat from shader math in local metres.
        def add(u,v): return op('ADD',u,v)
        def mul(u,v): return op('MULTIPLY',u,v)
        def sub(u,v): return op('SUBTRACT',u,v)
        def square(u): return mul(u,u)
        def ab(u): return op('ABSOLUTE',u)
        def inside(u,v): return op('LESS_THAN',u,v)
        def cell(u): return sub(op('FRACT',add(u,.5)),.5)
        if name in ('Brocade','Damask','Indigo wool'):
            # Winding sprigs with opposing pointed leaves and a multi-ring
            # chrysanthemum. Drapery and upholstery have different scales.
            pitch={'Damask':.289,'Brocade':.223,'Indigo wool':.294}[name]
            if name=='Indigo wool':
                a,b=add(x,mul(y,.21)),z
            if library:
                pitch={'Damask':.362,'Brocade':.293,'Indigo wool':.537}[name]
                if name=='Indigo wool':
                    loom=n.new('ShaderNodeAttribute')
                    loom.attribute_name='Cloth span'
                    a=loom.outputs['Fac']
                a=add(a,mul(wave(add(b,mul(a,.21)),7.25),.026))
                b=add(b,mul(wave(add(a,mul(b,.38)),5.93),.037))
            row=add(mul(b,1/pitch),mul(noise.outputs[0],.054))
            col=add(mul(a,1/pitch),mul(noise.outputs[0],.048))
            bend=add(mul(wave(row,6.283),.156),mul(wave(row,12.566),.032))
            col=add(col,mul(wave(row,3.142),.116))
            row=add(row,mul(wave(col,4.712),.096))
            stalk=cell(sub(col,bend))
            field=mul(inside(ab(stalk),.009),.83)
            for sign in (-1,1):
                mid=cell(sub(row,.27*sign))
                q=sub(mul(stalk,sign),.132)
                vein=sub(q,add(mul(mid,.64),mul(wave(mid,14),.064)))
                leaf=add(square(mul(vein,14)),square(mul(mid,5.13)))
                leaf=add(leaf,mul(wave(add(mul(mid,7),vein),24),.2))
                field=add(field,mul(inside(leaf,1),add(.69,mul(inside(ab(vein),.009),-.62))))
                blade=sub(q,mul(mid,.45))
                bud=add(square(mul(add(blade,.287),12)),square(mul(mid,8)))
                field=add(field,mul(inside(bud,1),sub(.63,mul(inside(bud,.43),.52))))
            if library:
                # Along each main stem alternate two branching veins.
                for sign in (-1,1):
                    u=mul(stalk,sign)
                    t=cell(sub(row,.23*sign))
                    fork=sub(u,add(.198,mul(wave(t,8),.208)))
                    field=add(field,mul(inside(ab(fork),.007),mul(inside(ab(t),.196),.71)))
                    for j in (-1,1):
                        branch=sub(t,.074*j)
                        tip=sub(fork,mul(branch,-.71*j))
                        bud=add(square(mul(tip,18)),square(mul(branch,10)))
                        field=add(field,mul(inside(bud,1),sub(.662,mul(inside(ab(tip),.007),.49))))
            for off,scale in ((0,.777),(.5,1.055)):
                u=mul(cell(sub(col,off)),scale)
                v=mul(cell(sub(row,off)),scale)
                radius=op('SQRT',add(square(u),square(v)))
                angle=op('ARCTAN2',v,u)
                edge=add(.151,add(mul(wave(angle,9),.039),mul(wave(angle,18),.018)))
                d=sub(radius,edge)
                field=mul(field,sub(1,inside(d,.009)))
                field=add(field,mul(inside(d,0),.82))
                field=sub(field,mul(inside(ab(add(d,.029)),.011),.57))
                field=sub(field,mul(inside(radius,.079),.71))
                field=add(field,mul(inside(radius,.041),.62))
            mask=add(field,mul(sub(noise.outputs[0],.5),1.59))
        else:
            mask=mul(noise.outputs[0],.89)
        motif=n.new('ShaderNodeValToRGB')
        palette={'Brocade':(.304,.168,.058),'Damask':(.474,.317,.158),'Indigo wool':(.233,.108,.031),'Fawn wool':(.68,.5,.32)}
        if library:
            palette.update({'Indigo wool':(.118,.058,.021),'Brocade':(.251,.137,.054),'Damask':(.41,.259,.122)})
        for stop,t,tint in zip(motif.color_ramp.elements,(.088,.522),(color,palette[name])):
            stop.position=t
            stop.color=(*tint,1)
        link(op('MULTIPLY',mask,.6),motif.inputs[0])
        link(motif.outputs[0],bs['Base Color'])
    return m

def obj(name,data,pos):
    o=bpy.data.objects.new(name,data)
    s.collection.objects.link(o)
    o.location=pos
    return o

def mesh(mat,verts,faces,pos=(0,0,0),bevel=0):
    data=bpy.data.meshes.new(mat.name)
    data.from_pydata(verts,[],faces)
    data.materials.append(mat)
    o=obj(mat.name,data,pos)
    if bevel:
        b=o.modifiers.new('Edge catch','BEVEL')
        b.width=bevel
        b.segments=4
        b.harden_normals=True
        o.modifiers.new('Normals','WEIGHTED_NORMAL')
    return o

def prism(mat,pos,pts,h,b=0):
    count=len(pts)
    return mesh(mat,[(x,y,z) for z in (-h/2,h/2) for x,y in pts],
        [list(reversed(range(count))),list(range(count,2*count))]+
        [(i,(i+1)%count,(i+1)%count+count,i+count) for i in range(count)],pos,b)

def box(m,x,y,z,w,d,h,b=0):
    return prism(m,(x,y,z),[(-w/2,-d/2),(w/2,-d/2),(w/2,d/2),(-w/2,d/2)],h,b)

def lathe(m,pos,profile,n=40,cap=True):
    vs=[(r*cos(2*pi*i/n),r*sin(2*pi*i/n),z) for z,r in profile for i in range(n)]
    fs=[(k+i,k+(i+1)%n,k+(i+1)%n+n,k+i+n) for k in range(0,len(vs)-n,n) for i in range(n)]
    if cap:
        fs+=[list(reversed(range(n))),list(range(len(vs)-n,len(vs)))]
    o=mesh(m,vs,fs,pos)
    for f in o.data.polygons:
        f.use_smooth=len(f.vertices)==4
    return o

def rod(m,a,b,r,n=20):
    v=Vector(b)-Vector(a)
    o=lathe(m,a,[(0,r),(v.length,r)],n)
    o.rotation_euler=v.to_track_quat('Z','Y').to_euler()
    return o

def ball(m,x,y,z,r,scale=(1,1,1)):
    o=lathe(m,(x,y,z),[(r*sin(i*pi/16),r*cos(i*pi/16)) for i in range(-8,9)],24)
    o.scale=scale
    return o

def light(pos,power,color,size,target=None,y=None):
    data=bpy.data.lights.new('Source','AREA' if target else 'POINT')
    o=obj('Light',data,pos)
    data.energy=power
    data.color=color
    if target:
        data.shape='RECTANGLE'
        data.size=size
        data.size_y=y or size
        o.rotation_euler=(Vector(target)-Vector(pos)).to_track_quat('-Z','Y').to_euler()
    else:
        data.shadow_soft_size=size
    return o

brass=material('Brushed brass',(.86,.47,.14),.24,.88,(2,2,65))
gold=material('Gilt',(.98,.56,.18),.16,.85)
# Instrument finishes. Long grain, cut figure and pores occur on different
# scales. Clouding in the hand polish affects the amount of fine scuffing.
def cabinet(name,base,run='X',polish=.235,figured=False,lacquer=False):
    mat=material(name,base,polish,coat=.47 if lacquer else .24)
    nt=mat.node_tree
    bs=nt.nodes['Principled BSDF'].inputs
    bs['Specular IOR Level'].default_value=.44 if lacquer else .2 if upright else .267
    if upright: bs['Coat Weight'].default_value=.12
    def node(kind,**params):
        v=nt.nodes.new('ShaderNode'+kind)
        for k,val in params.items():setattr(v,k,val)
        return v
    def put(slot,v):
        if hasattr(v,'node'):nt.links.new(v,slot)
        else:slot.default_value=v
    def calc(op,a,b=0):
        q=node('Math',operation=op)
        put(q.inputs[0],a)
        put(q.inputs[1],b)
        return q.outputs[0]
    def vec(op,a,b):
        q=node('VectorMath',operation=op)
        put(q.inputs[0],a)
        put(q.inputs[1],b)
        return q.outputs[0]
    def noise(p,scale,detail,dist=.0):
        q=node('TexNoise')
        put(q.inputs['Vector'],p)
        put(q.inputs['Scale'],scale)
        put(q.inputs['Detail'],detail)
        put(q.inputs['Distortion'],dist)
        return q
    def sub(a,b):return calc('SUBTRACT',a,b)
    def add(a,b):return calc('ADD',a,b)
    def mul(a,b):return calc('MULTIPLY',a,b)
    def freq(w,t):
        return {'X':(w,t,t),'Y':(t,w,t),'Z':(t,t,w)}[run]
    local=node('TexCoord').outputs['Object']
    offset=node('ObjectInfo').outputs['Random']
    coord=vec('ADD',local,vec('MULTIPLY',offset,(.87,.34,.716)))
    cloudy=noise(coord,4.1,3.8,.2).outputs[0]
    micro=noise(coord,158.,2.2).outputs[0]
    pressure=noise(vec('MULTIPLY',coord,freq(5.,11.)),1.,3.1,.32).outputs[0]
    variation=mul(mul(sub(micro,.5),pressure),add(.046,mul(.087,cloudy)))
    if upright: variation=mul(variation,.12)
    rough=add(polish,add(mul(sub(cloudy,.5),.162 if lacquer else .05 if upright else .194),variation))
    put(bs['Roughness'],rough)
    put(bs['Coat Roughness'],add(.027 if lacquer else .052,mul(rough,.47)))
    warp=noise(coord,2.85,3.4).outputs[1]
    point=vec('ADD',coord,vec('MULTIPLY',warp,(.043,.056,.048)))
    long=noise(vec('MULTIPLY',point,freq(1.55,56.)),1.,3.5,.3).outputs[0]
    fine=noise(vec('MULTIPLY',point,freq(14.,530.)),1.,2.6,.22).outputs[0]
    shade=add(mul(long,.57),mul(fine,.43))
    if figured:
        # Cathedral cut in the front veneer, mirrored about the centre joint.
        split=node('SeparateXYZ')
        put(split.inputs[0],local)
        a,b,c=split.outputs
        curve=add(mul(calc('ABSOLUTE',a),.134),mul(a,mul(a,.22)))
        cut=add(c,add(curve,mul(sub(cloudy,.5),.091)))
        ring=calc('SINE',add(mul(cut,228.),mul(long,2.75)))
        shade=add(shade,add(mul(sub(cloudy,.5),.44),mul(ring,.043)))
    ramp=node('ValToRGB')
    for element,stop,factor in zip(ramp.color_ramp.elements,(.24,.76),(.74,1.29) if lacquer else (.52,1.51)):
        element.position=stop
        element.color=(*(c*factor for c in base),1)
    put(ramp.inputs[0],shade)
    put(bs['Base Color'],ramp.outputs[0])
    pores=node('Bump')
    put(pores.inputs['Height'],add(mul(fine,.75),mul(micro,0 if upright else .25)))
    put(pores.inputs['Strength'],.038 if lacquer else .062)
    put(pores.inputs['Distance'],.000032 if lacquer else .000068)
    put(bs['Normal'],pores.outputs[0])
    # A wide polished surface carries shallow waves under its clear coat.
    film=node('Bump')
    put(film.inputs['Height'],cloudy)
    put(film.inputs['Strength'],.092)
    put(film.inputs['Distance'],.00053)
    put(bs['Coat Normal'],film.outputs[0])
    return mat

def side_profile(mat,x,outline,thick,rounding):
    part=prism(mat,(x,0,0),outline,thick,rounding)
    part.rotation_euler=(pi/2,0,pi/2)
    return part

def rail(mat,x,y,z,span,deep,tall,radius=.0018):
    return box(mat,x,y,z,span,deep,tall,radius)

def square_post(m,x,y,levels,b=.0019):
    vs=[(w*u,d*v,z) for z,w,d in levels for u,v in ((-1,-1),(1,-1),(1,1),(-1,1))]
    faces=[(3,2,1,0),tuple(range(len(vs)-4,len(vs)))]
    for k in range(0,len(vs)-4,4):
        for j in range(4):
            a=k+j
            c=k+(j+1)%4
            faces.append((a,c,c+4,a+4))
    return mesh(m,vs,faces,(x,y,0),b)

def escutcheon(m,x,y,z,r,depth):
    return rod(m,(x,y,z),(x,y-depth,z),r,40)

def wheel(x,y,yaw,scale=1):
    # Separate cheeks, axle and dished rims on a trailing double caster.
    start=len(s.objects)
    lathe(hardware,(0,0,0),[(.065,.023),(.069,.029),(.074,.03),(.076,.023),(.082,.024),(.084,.028),(.09,.028)],48)
    rod(hardware,(-.036,-.014,.032),(.036,-.014,.032),.0088)
    for sign in (-1,1):
        arm=[(-.027,.03),(-.019,.022),(-.008,.021),(.022,.059),(.022,.069),(-.016,.069)]
        side_profile(hardware,sign*.007,arm,.009,.002)
        hub=lathe(hardware,(sign*.024,-.014,.032),[(-.009,.025),(-.007,.031),(-.005,.032),(.005,.032),(.008,.03),(.009,.026),(.009,.022),(.006,.019),(.006,.012),(.01,.01),(.011,.008)],48)
        hub.rotation_euler.y=sign*pi/2
        rod(bronze,(sign*.035,-.014,.032),(sign*.037,-.014,.032),.0064)
    frame=Matrix.Translation((x,y,0)) @ Matrix.Rotation(yaw,4,'Z') @ Matrix.Scale(scale,4)
    for o in list(s.objects)[start:]:
        o.matrix_basis=frame @ o.matrix_basis

hardware=material('Satin brass',(.651,.372,.115),.272,.868,(4,28,86))
bronze=material('Aged brass',(.196,.09,.028),.387,.79,(51,53,79))
if upright:
    case=cabinet('Dark ribbon mahogany',(.024,.0087,.0061),'X',.263)
    stile=cabinet('Quartered stiles',(.027,.0089,.0064),'Z',.269)
    sideplank=cabinet('Quarter-sawn mahogany case side',(.041,.015,.0104),'Z',.287)
    sideplank.node_tree.nodes['Principled BSDF'].inputs['Coat Weight'].default_value=.15
    sideplank.node_tree.nodes['Principled BSDF'].inputs['Specular IOR Level'].default_value=.22
    lowerboard=cabinet('Ribbon mahogany blind panel',(.036,.0115,.0065),'X',.302,True)
    lowerboard.node_tree.nodes['Principled BSDF'].inputs['Specular IOR Level'].default_value=.16
    veneer=cabinet('Matched mahogany',(.0275,.0103,.0074),'X',.288,True)
    veneer.node_tree.nodes['Principled BSDF'].inputs['Specular IOR Level'].default_value=.16
    veneer.node_tree.nodes['Principled BSDF'].inputs['Coat Weight'].default_value=.10
    # Fine mahogany vessel pores oriented along the real veneer grain.
    for sheet,axis_ in ((case,(9,155,360)),(veneer,(8,180,420)),(stile,(370,160,8))):
        vnt=sheet.node_tree; vbs=vnt.nodes['Principled BSDF']
        vscale=vnt.nodes.new('ShaderNodeVectorMath'); vscale.operation='MULTIPLY';vscale.inputs[1].default_value=axis_
        vnt.links.new(vnt.nodes.new('ShaderNodeTexCoord').outputs['Object'],vscale.inputs[0])
        vgrain=vnt.nodes.new('ShaderNodeTexNoise');vgrain.inputs['Scale'].default_value=1;vgrain.inputs['Detail'].default_value=2;vgrain.inputs['Distortion'].default_value=.24
        vnt.links.new(vscale.outputs[0],vgrain.inputs[0]);vramp=vnt.nodes.new('ShaderNodeValToRGB');vramp.color_ramp.elements[0].position=.30;vramp.color_ramp.elements[0].color=(.54,.39,.32,1);vramp.color_ramp.elements[1].position=.69;vramp.color_ramp.elements[1].color=(1.12,1.09,1.055,1)
        vnt.links.new(vgrain.outputs[0],vramp.inputs[0]);vblend=vnt.nodes.new('ShaderNodeMixRGB');vblend.blend_type='MULTIPLY';vblend.inputs[0].default_value=.31
        base=vbs.inputs['Base Color'];vnt.links.new(base.links[0].from_socket,vblend.inputs[1]);vnt.links.new(vramp.outputs[0],vblend.inputs[2]);vnt.links.new(vblend.outputs[0],base)
        vbump=vnt.nodes.new('ShaderNodeBump');vbump.inputs['Strength'].default_value=.18;vbump.inputs['Distance'].default_value=.000065;vnt.links.new(vgrain.outputs[0],vbump.inputs['Height'])
        normal=vbs.inputs['Normal']
        if normal.is_linked: vnt.links.new(normal.links[0].from_socket,vbump.inputs['Normal'])
        vnt.links.new(vbump.outputs[0],normal)
    edgewood=cabinet('End moulding',(.020,.0059,.0039),'X',.252)
    banding=cabinet('Satinwood stringing',(.138,.052,.019),'Z',.302)
else:
    case=cabinet('French black',(.0035,.00375,.0042),'X',.152,False,True)
    stile=cabinet('Ebonised column',(.0049,.0042,.0038),'Z',.178,False,True)
    edgewood=cabinet('Ebonised edge',(.0026,.0025,.0029),'X',.121,False,True)
quiet=cabinet('Quiet fallboard',(.0022,.0021,.0021),'X',.42,False,True)
quiet.node_tree.nodes['Principled BSDF'].inputs['Specular IOR Level'].default_value=.12
quiet.node_tree.nodes['Principled BSDF'].inputs['Coat Weight'].default_value=.05
ebony=material('Ebony',(.006,.006,.008),.21,coat=.36)
ivory=material('Keytops',(.86,.81,.69),.26,coat=.22)
ib=ivory.node_tree.nodes.get('Principled BSDF').inputs
ib['Subsurface Weight'].default_value=.16
ib['Subsurface Scale'].default_value=.002
felt=material('Felt',(.27,.008,.008),.87)
leather=material('Leather',(.013,.012,.011),.518 if stage else .482,0,(115,115,115))
oak=material('Walnut',(.115,.044,.016),.329,0,(1,17,11),coat=.12)
linen=material('Linen',(.514,.389,.258),.78,0,(90,90,90))
plaster=material('Plaster',(.63,.597,.55),.84,grain=(193,182,201) if upright else None)
cream=material('Paint',(.8,.74,.63),.48)
warm=(1,.58,.28)
bulb=material('Light', (1,.57,.21),glow=16)
paper=material('Paper',(.8,.69,.49),.8)
black=material('Ink',(.009,.008,.006),.66)
air=bpy.data.materials.new('Haze')
air.use_nodes=True
nt=air.node_tree
nt.nodes.remove(nt.nodes.get('Principled BSDF'))
volume=nt.nodes.new('ShaderNodeVolumeScatter')
volume.inputs['Density'].default_value=.0016 if stage else .0045 if library else .003
volume.inputs['Anisotropy'].default_value=.34
nt.links.new(volume.outputs[0],nt.nodes.get('Material Output').inputs['Volume'])
camera=obj('Recital',bpy.data.cameras.new('Recital'),
           (-1.54,-2.86,1.57) if stage else (.93,-2.78,1.61) if home else (1.05,-2.51,1.47) if upright else (-.28,-2.57,1.46))
s.camera=camera
aim=Vector((-.15 if stage else -.1 if home else .08 if upright else 0,.13,.86 if not upright else .795))
camera.rotation_euler=(aim-camera.location).to_track_quat('-Z','Y').to_euler()
camera.data.lens=34 if stage else 31 if home else 32 if upright else 34
camera.data.dof.use_dof=True
camera.data.dof.focus_distance=(Vector((0,-.09,.74))-camera.location).length
camera.data.dof.aperture_fstop=4 if not upright else 5.6
camera.data.dof.aperture_blades=9

desk_bar=light((0,-.423,1.158),.3 if library else 1.3 if stage else 3.7,(1,.893,.76),1.57,(0,-.063,.74),.046)
if home or library:
    # A long, narrow reflector above the fallboard catches the upper bevel
    # of each accidental, even at half travel under low room illumination.
    key_fill=light((0,-.17,.914),1.6 if library else 6.4,(1,.80,.62) if library else (1,.93,.81),1.52,(0,-.079,.736),.048)
    key_edge=light((0,-.052,.794),.98,(1,.89,.73),1.45,(0,-.089,.74),.014)
# Keyboard. The key tails pivot behind the fallboard. Origins are the balance pins.
keys=[]
step=.0235
white=-26
for pitch in range(21,109):
    black_key=pitch%12 in (1,3,6,8,10)
    if black_key:
        x=white*step+{1:-.002,3:.002,6:-.0025,8:0,10:.0025}[pitch%12]
        # The sloped nose catches the softbox as the accidental pivots.
        z,h=(.738,.031) if '--plates' in sys.argv else (.74,.034)
        k=box(ebony,x,-.058,z,.0127,.102,h,.0019)
        for v in k.data.vertices:
            if v.co.y<0 and v.co.z>0:
                v.co.y+=.005
    else:
        x=(white+.5)*step
        white+=1
        # Cut both shoulders around adjacent accidentals.
        a=.011325
        def shoulder(note):
            offset={1:-.002,3:.002,6:-.0025,8:0,10:.0025}.get(note%12)
            if offset is None or note<21 or note>108:
                return a
            return step/2-.00695+(offset if note>pitch else -offset)
        l,r=shoulder(pitch-1),shoulder(pitch+1)
        pts=[(-a,-.162),(a,-.162)]
        if r<a:
            pts.extend([(a,-.11),(r,-.11)])
        pts.extend([(r,-.002),(-l,-.002)])
        if l<a:
            pts.extend([(-l,-.11),(-a,-.11)])
        k=prism(ivory,(x,0,.728),pts,.022,.00078)
    pivot=Vector((x,.104,.72))
    k.data.transform(Matrix.Translation(k.location-pivot))
    k.location=pivot
    keys.append(k)
def save_poses(destination,rects,poses):
    import zlib
    base=Image.open(out/(scene_name+'.png')).convert('RGBA')
    data=bytearray(struct.pack('<II',width,height))
    data.extend(base.tobytes('raw','BGRA'))
    for (a,b,c,d),pair in zip(rects,poses):
        data.extend(struct.pack('<4i',a,b,c-a,d-b))
        for delta in pair:
            data.extend(delta.astype('<i2').tobytes())
    with (destination/(scene_name+'.pvrender')).open('wb') as f:
        f.write(struct.pack('<4sI',b'PV01',len(data)))
        f.write(zlib.compress(data,5))

def render_matched_scene():
    # Use the same articulated model on a camera-matched backdrop. Landmarks are
    # front left/right and rear left/right at the white key surface in plate pixels.
    from subprocess import run
    plate=Path(__file__).parent/'plates'/(scene_name+'.png')
    corners,unit,exposure,ratio={
        'StageGrand':([(805,522),(1075,467),(774,504),(1026,459)],315,-.23,1.32),
        'HomeGrand':([(835,556),(1359,617),(890,539),(1381,591)],455,-.75,.86),
        'HomeUpright':([(504,547),(963,577),(550,539),(964,567)],390,-.28,.83),
        'GrandLibrary':([(442,625),(1347,625),(465,603),(1322,603)],680,-1.85,1)
    }[scene_name]
    sw,sh=Image.open(plate).size
    s.view_settings.exposure=exposure
    s.render.film_transparent=True
    s.render.image_settings.color_mode='RGBA'
    s.render.use_compositing=False
    s.cycles.use_denoising=True
    s.cycles.samples=samples
    camera.data.type='ORTHO'
    camera.data.ortho_scale=sw/unit
    camera.data.dof.use_dof=False
    camera.location=(0,0,4)
    camera.rotation_euler=(0,0,0)
    for o in list(s.objects):
        if o.type=='LIGHT' or o.name=='Haze':
            bpy.data.objects.remove(o,do_unlink=True)
    s.world.color=(.19,.16,.13)
    center=Vector(((sum(c[0] for c in corners)/4-sw/2)/unit,(sh/2-sum(c[1] for c in corners)/4)/unit,0))
    tint=(1,.75,.53) if library else (1,.89,.76) if stage else (1,.95,.88)
    light(center+Vector((-.55,1.12,.7)),64,tint,1.16,center,.89)
    light(center+Vector((.39,.36,1.05)),22,tint,1.24,center,.18)
    light(center+Vector((0,1.5,-.63)),38,tint,1.33,center,.14)
    def project(pt):
        x,y,z=pt
        u=(x+.611)/1.222
        u=u*ratio/(1+(ratio-1)*u)
        v=(y+.162)/.16
        a,b,c,d=map(Vector,corners)
        px,py=a.lerp(b,u).lerp(c.lerp(d,u),v)
        return Vector(((px-sw/2)/unit,(sh/2-py)/unit+z-.739,-y+.28*(z-.739)))
    # Camera holdouts match the silhouette of the cheeks and front rail.
    cut=bpy.data.materials.new('Front rail')
    cut.use_nodes=True
    nt=cut.node_tree
    nt.links.new(nt.nodes.new('ShaderNodeHoldout').outputs[0],nt.nodes.get('Material Output').inputs[0])
    def occlude(points):
        mesh(cut,[((x-sw/2)/unit,(sh/2-y)/unit,.33) for x,y in points],[list(range(len(points)))])
    if stage:
        occlude([(700,490),(748,490),(787,510),(802,513),(805,555),(700,555)])
        occlude([(801,532),(1077,475),(1090,522),(805,567)])
    if home:
        occlude([(1357,640),(1357,609),(1363,601),(1381,589),(1398,562),(1450,680)])
        occlude([(830,566),(1360,628),(1360,661),(830,605)])
    if upright:
        occlude([(964,530),(1040,530),(1040,610),(964,610)])
        occlude([(500,554),(965,586),(965,605),(500,574)])
    if library:
        occlude([(432,641),(1358,641),(1358,673),(432,673)])
    # A dark fallboard above the rear of the keys casts contact shadows.
    rail=box(case,0,.016,.802,1.32,.055,.105)
    for v in rail.data.vertices:
        v.co=project(rail.location+v.co)
    rail.location=(0,0,0)
    rail.visible_camera=False
    # Deform the model after pivoting, preserving depth for Cycles self-shadowing.
    original=[(k.location.copy(),[v.co.copy() for v in k.data.vertices]) for k in keys]
    def pose(j,angle):
        k=keys[j]
        pivot,vertices=original[j]
        rot=Matrix.Rotation(angle,3,'X')
        k.location=(0,0,0)
        for v,pt in zip(k.data.vertices,vertices):
            v.co=project(pivot+rot@pt)
        k.data.update()
    def bounds(j):
        pts=[]
        for angle in (.05,0):
            pose(j,angle)
            for v in keys[j].data.vertices:
                x,y,z=v.co
                pts.append((width*(.5+x*unit/sw),height*(.5-y*unit/sh)))
        return (*np.floor(np.min(pts,0)-4).astype(int),*np.ceil(np.max(pts,0)+4).astype(int))
    rects=[bounds(j) for j in range(88)]
    x0,y0=np.min(rects,axis=0)[:2]-14
    x1,y1=np.max(rects,axis=0)[2:]+14
    s.render.use_border=True
    s.render.use_crop_to_border=True
    s.render.border_min_x=(x0+.2)/width
    s.render.border_max_x=(x1+.2)/width
    s.render.border_min_y=(height-y1+.2)/height
    s.render.border_max_y=(height-y0+.2)/height
    def ff(*args):
        run(['ffmpeg','-y','-v','error',*map(str,args)],check=True)
    def strip():
        s.render.filepath=str(out/(scene_name+'_keys.png'))
        bpy.ops.render.render(write_still=True)
        return np.asarray(Image.open(s.render.filepath),dtype=np.int16)
    rest=strip()
    frame=out/(scene_name+'.png')
    ff('-i',plate,'-i',s.render.filepath,'-filter_complex',
       f'[0]scale={width}:{height}:flags=lanczos,setsar=1,format=rgb24[set];[set][1]overlay={x0}:{y0}:format=rgb','-frames:v',1,frame)
    if '--keys' not in sys.argv:
        return
    (out/'assets').mkdir(exist_ok=True)
    ff('-i',frame,'-vf','scale=320:180:flags=lanczos',out/'assets'/frame.name)
    # Compare premultiplied RGB over the dark key bed. Isolate every pitch
    # spatially, including the large projected depth of the stage keyboard.
    poses=[[] for _ in keys]
    groups=22 if stage else 15
    def radiance(rgba):
        return ((rgba[:,:,:3].astype(float)-16)*rgba[:,:,3:]/255).round().astype(np.int16)
    for angle in (.024,.048):
        for g in range(groups):
            for j in range(g,88,groups):
                pose(j,angle)
            diff=radiance(strip())-radiance(rest)
            for j in range(g,88,groups):
                pose(j,0)
                a,b,c,d=rects[j]
                delta=diff[b-y0:d-y0,a-x0:c-x0].copy()
                delta[np.max(abs(delta),axis=2)<6]=0
                poses[j].append(delta)
    save_poses(out/'assets',rects,poses)


if '--plates' in sys.argv:
    render_matched_scene()
    sys.exit(0)

if home or library:
    # Limit the fill to the moving keys so the lacquer reflects the room.
    receivers=bpy.data.collections.new('Keyboard light receivers')
    for k in keys:
        receivers.objects.link(k)
    for emitter in (key_fill,key_edge)+((desk_bar,) if library else ()):
        emitter.light_linking.receiver_collection=receivers

if stage:
    # The treble end is foreshortened. Light the bevels of accidentals
    # independently so their half travel reads against adjacent black keys.
    accidentals=bpy.data.collections.new('Stage accidental bevels')
    for k in keys:
        if k.data.materials[0]==ebony:
            accidentals.objects.link(k)
    for strip_light in (
        light((0,-.166,.939),7.2,(1,.932,.833),1.52,(0,-.079,.736),.045),
        light((.088,-.066,.808),2.3,(1,.913,.781),1.45,(0,-.089,.74),.018)):
        strip_light.light_linking.receiver_collection=accidentals

def portrait(eye, target, lens, aperture):
    global camera
    camera=obj('Reference camera',bpy.data.cameras.new('Reference camera'),eye)
    s.camera=camera
    camera.rotation_euler=(Vector(target)-camera.location).to_track_quat('-Z','Y').to_euler()
    camera.data.lens=lens
    camera.data.dof.use_dof=True
    camera.data.dof.focus_distance=(Vector((0,-.086,.74))-camera.location).length
    camera.data.dof.aperture_fstop=aperture
    camera.data.dof.aperture_blades=9

def cord(m,pts,r,closed=False):
    c=bpy.data.curves.new('Trim','CURVE')
    c.dimensions='3D'
    c.bevel_depth=r
    c.bevel_resolution=2
    spl=c.splines.new('POLY')
    spl.points.add(len(pts)-1)
    for v,pt in zip(spl.points,pts):
        v.co=(*pt,1)
    spl.use_cyclic_u=closed
    c.materials.append(m)
    return obj(m.name,c,(0,0,0))

def hoop(m,x,y,z,R,r):
    cord(m,[(x+R*cos(t),y+R*sin(t),z) for t in np.arange(0,2*pi,.061)],r,True)

def loop(m,pos,w,h,r):
    x,y,z=pos
    cord(m,[(x+w*cos(t),y,z+h*sin(t)) for t in np.arange(0,2*pi,.1)],r,True)

def pillow_shell(m,center,width,height,loft,angles):
    # Two tensioned panels share a pinched perimeter and a sewn welt.
    n=48
    for side in (-1,1):
        verts,faces,edge=[],[],[]
        for i in range(n+1):
            u=2*i/n-1
            for j in range(n+1):
                v=2*j/n-1
                envelope=max(0,(1-u*u)*(1-v*v))
                fold=(sin(37*u+4*v)+.5*cos(73*u-5*v))*v**8+cos(41*v+6*u)*u**8
                if home:
                    # Local seam tension gathers the corners unevenly.
                    phase=center[1]*17+center[0]*8
                    folds=sin(34*u+3*sin(u*8+phase)+7*v)*v**8*(.6+.4*sin(11*u))
                    folds+=cos(41*v+3*sin(v*9-phase)+6*u)*u**8*(.5+.5*cos(12*v+phase))
                    fold=.76*folds
                    # Vary stuffing near a compressed corner. Keep the boundary
                    # of the two halves coincident for the sewn cord.
                    pinch=math.exp(-((u-.28*sin(phase))/.29)**2)
                    fold-=.51*pinch*max(v,0)**2+.22*max(-v,0)**3
                depth=loft*envelope**.48*(1+.379*fold+.024*sin(13*u+1.68*v)*v**4)
                verts.append((side*depth,width*u*(1-.104*(1-u*u)*v*v)/2,
                              height*v*(1-.12*(1-v*v)*u*u)/2))
                if home:
                    a,b,c=verts[-1]
                    c-=.047*pinch*max(v,0)**4+.012*sin(5*u+phase)*v**8
                    c+=.035*max(-v,0)**6
                    b+=.013*v*v*sin(phase+u*3)+.014*u*max(-v,0)**3
                    a+=.024*sin(u*4+phase)*v**3
                    if center[0]<-1.4:
                        a+=side*depth*(.139*u*sin(phase)+.134*v*cos(phase))
                        c-=.023*(1-u*u)*max(v,0)**3
                        b+=.014*cos(phase+v*3)*v
                    verts[-1]=(a,b,c)
                if i and j:
                    k=len(verts)-1
                    faces.append((k-n-2,k-1,k,k-n-1)[::side])
        panel=mesh(m,verts,faces,center)
        panel.rotation_euler=angles
        for f in panel.data.polygons:
            f.use_smooth=True
    for i in range(n):
        edge.append(verts[i*(n+1)])
    edge.extend(verts[n*(n+1):])
    edge.extend(verts[i*(n+1)+n] for i in reversed(range(n)))
    edge.extend(verts[i] for i in reversed(range(1,n)))
    seam=cord(m,edge,.0035,True)
    seam.location=center
    seam.rotation_euler=angles

class Cloth:
    """Draw a printed or woven repeat in cloth metres. No image files are read."""
    def __init__(self,w,h,ppm,ground,seed):
        from PIL import ImageDraw
        ppm=ppm if width>2000 else ppm*.5
        self.w,self.h,self.k=w,h,ppm
        self.im=Image.new('RGB',(round(w*ppm),round(h*ppm)),self.rgb(ground))
        self.d=ImageDraw.Draw(self.im)
        self.r=random.Random(seed); self.seed=seed; self.pointed=False; self.veins=1
    @staticmethod
    def rgb(c):
        return tuple(int(max(0,min(255,v))) for v in c)
    def poly(self,pts,c):
        # Repeat across the edges so the length of cloth has no visible join.
        k=self.k
        xs=[p[0] for p in pts]; ys=[p[1] for p in pts]
        for ox in (-self.w,0,self.w):
            if max(xs)+ox<0 or min(xs)+ox>self.w: continue
            for oy in (-self.h,0,self.h):
                if max(ys)+oy<0 or min(ys)+oy>self.h: continue
                self.d.polygon([((x+ox)*k,(y+oy)*k) for x,y in pts],fill=self.rgb(c))
    def line(self,pts,c,w0,w1=None):
        w1=w0 if w1 is None else w1
        n=len(pts)
        left,right=[],[]
        for i,(x,y) in enumerate(pts):
            ax,ay=pts[max(0,i-1)]; bx,by=pts[min(n-1,i+1)]
            l=math.hypot(bx-ax,by-ay) or 1
            w=(w0+(w1-w0)*i/(n-1))*.5
            nx,ny=-(by-ay)/l*w,(bx-ax)/l*w
            left.append((x+nx,y+ny)); right.append((x-nx,y-ny))
        self.poly(left+right[::-1],c)
    def spine(self,p,a,length,curl,n=40):
        pts=[(p[0],p[1])]
        x,y=p
        for i in range(n):
            t=(i+.5)/n
            q=a+curl*(t-.18*sin(2*pi*t)*.4)
            x+=cos(q)*length/n; y+=sin(q)*length/n
            pts.append((x,y))
        return pts
    def leaf(self,p,a,length,width,curl,lobes,fill,light,dark,line=.0016):
        """An acanthus leaf with forward-leaning lobes, folded halves and veins."""
        r=self.r
        mid=self.spine(p,a,length,curl)
        n=len(mid)-1
        def at(t):
            t=max(0,min(1,t))*n
            i=min(n-1,int(t)); f=t-i
            x=mid[i][0]+(mid[i+1][0]-mid[i][0])*f
            y=mid[i][1]+(mid[i+1][1]-mid[i][1])*f
            dx,dy=mid[i+1][0]-mid[i][0],mid[i+1][1]-mid[i][1]
            l=math.hypot(dx,dy) or 1
            return x,y,dx/l,dy/l
        def edge(t): return width*max(0,sin(pi*min(1,.09+.9*t)))**.72
        sides,tips=[],[]
        for side in (-1,1):
            pts=[]
            for i in range(lobes):
                t0,t1=.95*i/lobes,.95*(i+1)/lobes
                reach=r.uniform(.8,1.12)
                notch=r.uniform(.3,.48)
                for j in range(9):
                    q=j/9
                    b=sin(pi*q**.8)**(1.15 if self.pointed else .7)
                    x,y,dx,dy=at(t0+(t1-t0)*q+.085*b)
                    e=edge(t0+(t1-t0)*q)*(notch+(1-notch)*b*reach)
                    pts.append((x-dy*side*e,y+dx*side*e))
                    if j==5: tips.append((t0,(x-dy*side*e*.86,y+dx*side*e*.86)))
            sides.append(pts)
        tip=at(1)[:2]
        outline=sides[0]+[tip]+sides[1][::-1]
        cx=sum(q[0] for q in outline)/len(outline); cy=sum(q[1] for q in outline)/len(outline)
        self.poly([(x+(x-cx)*.035,y+(y-cy)*.035) for x,y in outline],dark)
        self.poly(outline,fill)
        half=sides[r.randrange(2)]
        self.poly([(x*.8+at(i/len(half))[0]*.2,y*.8+at(i/len(half))[1]*.2) for i,(x,y) in enumerate(half)]+mid[::-1],light)
        for t,q in tips[::self.veins]:
            x,y,_,_=at(t)
            m=((x+q[0])/2+(q[1]-y)*.09,(y+q[1])/2-(q[0]-x)*.09)
            self.line([(x,y),m,q],dark,line*1.25,line*.4)
        self.line(mid,dark,line*2.3,line*.6)
    def flower(self,p,radius,fill,light,dark,rings=4,n=9):
        r=self.r
        for k in range(rings):
            R=radius*(1-k/rings*.86)
            turn=r.uniform(0,pi)
            m=max(4,n-k)
            for i in range(m):
                a=turn+2*pi*i/m+r.uniform(-.09,.09)
                half=pi/m*1.24
                L=R*r.uniform(.88,1.07)
                pts=[p]
                for j in range(11):
                    q=j/5-1
                    s_=L*(1-.17*abs(q)**2.4-.055*math.exp(-(q/.2)**2)+.02*sin(9*q+a))
                    pts.append((p[0]+s_*cos(a+q*half),p[1]+s_*sin(a+q*half)))
                self.poly([(p[0]+(x-p[0])*1.05,p[1]+(y-p[1])*1.05) for x,y in pts],dark)
                self.poly(pts,fill if (i+k)%3 else light)
                for q in (-.4,0,.35):
                    self.line([(p[0]+L*u*cos(a+q*half),p[1]+L*u*sin(a+q*half)) for u in (.5,.7,.86)],dark,.0011*radius/.06,.0003)
        for i in range(12):
            a=i*2.4; q=radius*.012*i
            self.disc((p[0]+q*cos(a),p[1]+q*sin(a)),radius*.032,dark if i%2 else light)
    def disc(self,p,radius,c):
        self.poly([(p[0]+radius*cos(t*pi/6),p[1]+radius*sin(t*pi/6)) for t in range(12)],c)
    def scatter(self,count,gap):
        found=[]
        for _ in range(count*30):
            p=(self.r.uniform(0,self.w),self.r.uniform(0,self.h))
            ok=True
            for q in found:
                dx=abs(p[0]-q[0]); dy=abs(p[1]-q[1])
                if math.hypot(min(dx,self.w-dx),min(dy,self.h-dy))<gap: ok=False; break
            if ok:
                found.append(p)
                if len(found)==count: break
        return found
    def field(self,cell,seed,octaves=3):
        r=np.random.RandomState(seed); W_,H_=self.im.size; total=np.zeros((H_,W_),np.float32); gain=1
        for o in range(octaves):
            a=max(3,round(self.w/cell*2**o)); b_=max(3,round(self.h/cell*2**o))
            q=r.normal(size=(b_,a)).astype(np.float32); q=np.pad(q,2,'wrap')
            im=Image.fromarray(q).resize((round(W_*(a+4)/a),round(H_*(b_+4)/b_)),Image.Resampling.BICUBIC)
            x0,y0=round(2*W_/a),round(2*H_/b_)
            total+=gain*np.asarray(im)[y0:y0+H_,x0:x0+W_]; gain*=.55
        return total
    def soften(self,shift=.004,cell=.05,keep=1.,ground=None,patch=.05,tone=.12,stretch=1):
        """Displace the drawing irregularly and rub some of it back to the ground cloth."""
        a=np.asarray(self.im,np.float32); H_,W_=a.shape[:2]
        dx=self.field(cell,self.seed+1)*shift*self.k; dy=self.field(cell,self.seed+2)*shift*self.k
        yy,xx=np.mgrid[0:H_,0:W_]
        a=a[(yy+dy).astype(int)%H_,(xx+dx).astype(int)%W_]
        a=a*(1+tone*self.field(cell*.7,self.seed+3,4)[...,None])
        if keep<1:
            m=self.field(patch,self.seed+4,4); cut_=np.quantile(m,1-keep)
            m=np.clip((m-cut_)*2.2+.5,0,1)[...,None]
            a=np.asarray(ground,np.float32)*(1-m)+a*m
        from PIL import ImageFilter
        self.im=Image.fromarray(np.clip(a,0,255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(.0006*self.k))
        return self
    def finish(self,name,rough=.86,sheen=.2,weave=(900,900),relief=.35,mottled=.2,gain=1,spec=.12,slub=(1,1)):
        im=bpy.data.images.new(name,*self.im.size)
        a=np.asarray(self.im,dtype=np.float32)[::-1]/255
        rgba=np.ones((*a.shape[:2],4),np.float32); rgba[...,:3]=a
        im.pixels.foreach_set(rgba.ravel())
        im.pack()
        m=bpy.data.materials.new(name); m.use_nodes=True
        n,link=m.node_tree.nodes,m.node_tree.links.new
        bs=n['Principled BSDF'].inputs
        uv=n.new('ShaderNodeUVMap'); uv.uv_map='Cloth'
        scale=n.new('ShaderNodeVectorMath'); scale.operation='MULTIPLY'
        scale.inputs[1].default_value=(1/self.w,1/self.h,1)
        # Yarns shift the printed edge by about half a millimetre.
        wob=n.new('ShaderNodeTexNoise'); wob.inputs['Scale'].default_value=310; wob.inputs['Detail'].default_value=2
        link(uv.outputs[0],wob.inputs[0])
        off=n.new('ShaderNodeVectorMath'); off.operation='MULTIPLY_ADD'
        link(wob.outputs[1],off.inputs[0]); off.inputs[1].default_value=(.0026,.0026,0); link(uv.outputs[0],off.inputs[2])
        link(off.outputs[0],scale.inputs[0])
        tex=n.new('ShaderNodeTexImage'); tex.image=im; tex.interpolation='Cubic'
        link(scale.outputs[0],tex.inputs[0])
        cloud=n.new('ShaderNodeTexNoise'); cloud.inputs['Scale'].default_value=6.3; cloud.inputs['Detail'].default_value=7
        cloud.inputs['Roughness'].default_value=.72
        link(uv.outputs[0],cloud.inputs[0])
        rng=n.new('ShaderNodeMapRange')
        rng.inputs[1].default_value=.3; rng.inputs[2].default_value=.7
        rng.inputs[3].default_value=gain*(1-mottled); rng.inputs[4].default_value=gain*(1+mottled)
        link(cloud.outputs[0],rng.inputs[0])
        mul=n.new('ShaderNodeVectorMath'); mul.operation='SCALE'
        link(tex.outputs[0],mul.inputs[0]); link(rng.outputs[0],mul.inputs['Scale'])
        link(mul.outputs[0],bs['Base Color'])
        # Warp and weft
        heights=[]
        for axis in (0,1):
            w=n.new('ShaderNodeTexWave'); w.bands_direction='XY'[axis]
            w.inputs['Scale'].default_value=weave[axis]/20; w.inputs['Distortion'].default_value=1.4
            w.inputs['Detail Scale'].default_value=2
            link(uv.outputs[0],w.inputs[0]); heights.append(w.outputs['Fac'])
        add=n.new('ShaderNodeMath'); add.operation='MULTIPLY'
        link(heights[0],add.inputs[0]); link(heights[1],add.inputs[1])
        add2=n.new('ShaderNodeMath'); add2.operation='MULTIPLY_ADD'
        link(tex.outputs[0],add2.inputs[0]); add2.inputs[1].default_value=.9; link(add.outputs[0],add2.inputs[2])
        bump=n.new('ShaderNodeBump'); bump.inputs['Strength'].default_value=relief; bump.inputs['Distance'].default_value=.0007
        if width<2000: bump.inputs['Strength'].default_value=relief*.25   # finer than a preview pixel
        link(add2.outputs[0],bump.inputs['Height']); link(bump.outputs[0],bs['Normal'])
        bs['Roughness'].default_value=rough; bs['Sheen Weight'].default_value=sheen
        bs['Sheen Roughness'].default_value=.4; bs['Specular IOR Level'].default_value=spec
        return m

def grid(mat,P,uv,flip=False,close=False,smooth=True):
    """Mesh a (rows, columns, 3) sheet. Cloth coordinates are in metres."""
    P=np.asarray(P,float); a,b,_=P.shape
    cols=b if close else b-1
    i,j=np.mgrid[0:a-1,0:cols]
    k=(j+1)%b
    f=np.stack((i*b+j,i*b+k,(i+1)*b+k,(i+1)*b+j),-1).reshape(-1,4)
    if flip: f=f[:,::-1]
    data=bpy.data.meshes.new(mat.name)
    data.vertices.add(a*b); data.vertices.foreach_set('co',P.ravel())
    data.loops.add(len(f)*4); data.loops.foreach_set('vertex_index',f.ravel())
    data.polygons.add(len(f)); data.polygons.foreach_set('loop_start',np.arange(len(f))*4)
    data.polygons.foreach_set('loop_total',np.full(len(f),4))
    layer=data.uv_layers.new(name='Cloth')
    U=np.asarray(uv,float).reshape(a,-1,2)
    if close and U.shape[1]==b: U=np.concatenate((U,U[:,:1]+(U[:,-1:]-U[:,-2:-1])+(U[:,-1:]-U[:,:1])),1)
    w=U.shape[1]
    c=np.stack((i*w+j,i*w+j+1,(i+1)*w+j+1,(i+1)*w+j),-1).reshape(-1,4)
    if flip: c=c[:,::-1]
    layer.data.foreach_set('uv',U.reshape(-1,2)[c.ravel()].ravel())
    data.materials.append(mat)
    data.update(calc_edges=True); data.validate()
    data.polygons.foreach_set('use_smooth',np.full(len(data.polygons),smooth))
    return obj(mat.name,data,(0,0,0))

def arclen(P,axis):
    d=np.linalg.norm(np.diff(P,axis=axis),axis=-1)
    z=np.zeros_like(np.take(d,[0],axis))
    return np.cumsum(np.concatenate((z,d),axis),axis)

def ripple(P,scale,amount,seed):
    """Low, irregular undulation for stuffing and cloth."""
    r=np.random.RandomState(seed); q=np.zeros(P.shape[:-1])
    for i in range(9):
        k=r.normal(size=3)*scale*(1+.35*i); q+=np.sin(P@k+r.uniform(0,6.28))/(1+.5*i)
    return q*amount/2.2

def lacquer_black(name,rough=.05,wave=.35,tint=(.0042,.0040,.0038)):
    """Polished polyester ebony. A very slow, shallow wave bends reflections
    the way a hand-buffed panel does."""
    m=bpy.data.materials.new(name); m.use_nodes=True
    n,link=m.node_tree.nodes,m.node_tree.links.new; b=n['Principled BSDF'].inputs
    b['Base Color'].default_value=(*tint,1); b['Roughness'].default_value=rough; b['Specular IOR Level'].default_value=.48
    b['Coat Weight'].default_value=.16; b['Coat Roughness'].default_value=.03
    noise=n.new('ShaderNodeTexNoise'); noise.inputs['Scale'].default_value=3.1; noise.inputs['Detail'].default_value=1.5
    link(n.new('ShaderNodeTexCoord').outputs['Object'],noise.inputs[0])
    bump=n.new('ShaderNodeBump'); bump.inputs['Strength'].default_value=wave; bump.inputs['Distance'].default_value=.0011
    link(noise.outputs[0],bump.inputs['Height']); link(bump.outputs[0],b['Normal']); link(bump.outputs[0],b['Coat Normal'])
    return m

def smooth_by_angle(o,limit=.6):
    """Smooth shading that keeps hard corners."""
    for f in o.data.polygons: f.use_smooth=True
    o.data.set_sharp_from_angle(angle=limit)
    return o

GRAND_A=.724
def grand_plan(tail,side_end):
    """Right half and tail of the case, from the treble cheek round to the bass spine."""
    A=GRAND_A; pts=[(A,side_end)]; k=(tail-side_end)
    for a,b,c in [((A,side_end+.26*k),(.36,side_end+.27*k),(.17,side_end+.56*k)),((.06,side_end+.75*k),(-.04,tail),(-.33,tail)),((-.62,tail),(-A,tail-.004),(-A,tail-.125))]:
        p0=np.array(pts[-1],float)
        for t in np.linspace(0,1,49)[1:]: pts.append(tuple(p0*(1-t)**3+3*(1-t)**2*t*np.array(a)+3*(1-t)*t*t*np.array(b)+t**3*np.array(c)))
    return pts

def concert_grand(tail,side_end,flap,lid_width,angle,desk,inlay=False,step=.655,prop_at=.6):
    A,FRONT,T,TOP,FOOT,CHEEK=GRAND_A,-.181,.050,1.007,.713,.672
    shine=lacquer_black('Polished ebony'); satin_=lacquer_black('Ebony underside',.22,.1); gapm=material('Shadow gap',(.002,.002,.002),.9)
    trimgold=material('Lacquered brass',(.80,.57,.20) if inlay else (.60,.45,.215),.2 if inlay else .28,.95); board=material('Spruce soundboard',(.46,.23,.07),.42,0,(60,2,60),coat=.3); iron=material('Bronzed plate',(.60,.33,.10) if inlay else (.26,.115,.045),.3 if inlay else .42,.75 if inlay else .3)
    inner=material('Rim lining',(.20,.085,.03),.3,0,(3,3,60),coat=.4)
    plan=grand_plan(tail,side_end)
    # ---------------------------------------------------------------- case wall
    cheek=[(-.181,.754),(-.179,.7605),(-.1735,.7655),(-.164,.7685),(-.150,.7705),(-.130,.7725),(-.112,.7755),(-.096,.7800),(-.082,.7862),(-.068,.7945),(-.055,.8048),(-.043,.8172),(-.032,.8322),(-.0235,.8488),(-.018,.867),(-.015,.887),(-.014,.910),(-.014,1.0025),(-.0125,1.0056),(-.0095,1.007)]
    path=[]     # x, y, bottom, top, end inset
    def straight(sign,far,foot_at):
        run=[(sign*A,y,CHEEK,z,.0035 if y==-.181 else 0) for y,z in cheek]+[(sign*A,y,CHEEK,TOP,0) for y in np.linspace(.03,foot_at,9)]
        return run+[(sign*A,y,FOOT,TOP,0) for y in np.linspace(foot_at,far,7)]
    left=straight(-1,plan[-1][1]-.004,step); right=straight(1,side_end-.004,min(step,side_end-.03))
    path=right+[(x,y,FOOT,TOP,0) for x,y in plan]+left[::-1]
    C=np.array(path); D=np.zeros((len(C),2)); 
    for i in range(len(C)):
        a,b=C[max(0,i-1),:2],C[min(len(C)-1,i+1),:2]; j=1
        while np.hypot(*(b-a))<1e-6: j+=1; a,b=C[max(0,i-j),:2],C[min(len(C)-1,i+j),:2]
        D[i]=(b-a)/np.hypot(*(b-a))
    out_=np.stack((D[:,1],-D[:,0]),1); R=.0034; vs,fs=[],[]
    for (x,y,zb,zt,cut),(nx,ny) in zip(C,out_):
        for d,z in ((-T+cut+R,zb),(-R-cut,zb),(-.3*R-cut,zb+.3*R),(-cut,zb+R),(-cut,zb+R+.0035),(-cut,zt-R-.0035),(-cut,zt-R),(-.3*R-cut,zt-.3*R),(-R-cut,zt),(-T+cut+R,zt),(-T+cut,zt-R),(-T+cut,zt-R-.0035),(-T+cut,zb+R+.0035),(-T+cut,zb+R)): vs.append((x+nx*d,y+ny*d,z))
    n=14
    for i in range(1,len(C)):
        for k in range(n): a,b=(i-1)*n+k,(i-1)*n+(k+1)%n; fs.append((a,a+n,b+n,b))
    fs+=[tuple(range(n)),tuple(range((len(C)-1)*n,len(C)*n))[::-1]]
    smooth_by_angle(mesh(shine,vs,fs),.5)
    # lining, soundboard, plate and strings
    def inset(d): return [(float(x-nx*d),float(y-ny*d)) for (x,y,*_),(nx,ny) in zip(C,out_)]
    core=[p for p in inset(T+.0005) if p[1]>.12]
    lin=[]; 
    for x,y in core: lin+= [(x,y,.80),(x,y,.985)]
    smooth_by_angle(mesh(inner,lin,[(i,i+2,i+3,i+1) for i in range(0,len(lin)-2,2)]),.8)
    prism(board,(0,0,.80),core,.012); prism(satin_,(0,0,.728),[p for p in inset(.004) if p[1]>-.02],.03)
    plate=[p for p in inset(T+.035) if p[1]>.13]; prism(iron,(0,0,.905),[(x,y) for x,y in plate if y<.52]+[],.012,.003)
    ring=[]; ins=[p for p in inset(T+.006) if p[1]>.13]; 
    for (x,y),(u,v) in zip(ins,[p for p in inset(T+.055) if p[1]>.13]+[(0,0)]*9): ring+=[(x,y,.893),(u,v,.900)] if (u,v)!=(0,0) else []
    smooth_by_angle(mesh(iron,ring,[(i,i+2,i+3,i+1) for i in range(0,len(ring)-2,2)]),.8)
    for x0,x1 in ((-.52,-.50),(-.22,-.33),(.10,-.08),(.40,.17)):
        reach=.52+(tail-.52)*(.93 if x1<0 else .62); rod(iron,(x0,.45,.905),(x1,reach-.05,.900),.017)
    wire=material('Steel wire',(.62,.58,.52),.3,1); copper=material('Copper wound',(.62,.27,.10),.35,1)
    for i in range(132):
        x=-.62+i*.0094; far=.62+(tail-.72)*(1-max(0,(x+.30)/.98)**.72) if x>-.30 else tail-.16-.2*abs(x+.40)
        rod(copper if x<-.30 else wire,(x,.30,.918),(x-.03+(.10 if x<-.30 else 0),max(.6,far),.906),.0012 if x<-.3 else .0007,5)
    for i in range(68):
        x=-.60+i*.0168; box(ebony,x,.40,.936,.009,.075,.022,.003)
    if inlay: prism(material('String cover',(.10,.012,.012),.9),(0,0,.9985),[p for p in inset(T+.004) if p[1]>.42],.006)
    # ----------------------------------------------------- key bed and front rail
    slab=[(-A-.003,FRONT-.002),(A+.003,FRONT-.002),(A+.003,min(step,side_end-.03)+.001),(-A-.003,step+.001)]
    prism(shine,(0,0,.6535),slab,.033,.0028); prism(gapm,(0,0,.6715),[(x*.994,y+(.006 if y<0 else -.004)) for x,y in slab],.0045)
    prism(satin_,(0,0,.628),[(-A+.03,FRONT+.05),(A-.03,FRONT+.05),(A-.03,.42),(-A+.03,.42)],.02)
    IN=A-T
    box(shine,0,-.1705,.6965,2*IN-.0012,.016,.048,.0022); box(gapm,0,-.158,.70,2*IN-.004,.012,.050)
    for sx in (-1,1):
        box(shine,sx*(.6145+IN)/2,-.093,.7225,IN-.6145,.146,.042,.0035)
    # Fallboard with a rolled lower lip and a slight concave face
    face=[(.004,.7735),(.0015,.781),(.002,.790),(.0065,.806),(.0125,.828),(.0178,.853),(.0205,.876),(.0200,.896),(.0165,.9085),(.0125,.9135),(.09,.9135),(.09,.7735)]
    fall=side_profile(shine,0,face,2*IN-.003,.0008);
    if home:
        # Softer polish on the hand-touched nameboard; actual curved
        # board and physical VISION lettering position are unchanged.
        fallfinish=lacquer_black('Home rubbed nameboard',.086,.19,(.0043,.0041,.0039)); fb=fallfinish.node_tree.nodes['Principled BSDF'].inputs; fb['Coat Weight'].default_value=.11; fb['Specular IOR Level'].default_value=.39; fall.data.materials[0]=fallfinish
    box(gapm,0,.010,.7705,2*IN-.02,.020,.0045)
    side_profile(shine,0,[(-.0125,.9165),(-.0140,.9185),(-.0140,.9395),(-.0120,.9425),(.075,.9425),(.075,.9165)],2*IN-.001,.0012)
    # Music shelf stands clear of the front rail, over the pin block
    box(shine,0,.235,.985,2*IN-.004,.33,.016,.003); box(gapm,0,.395,.962,2*IN-.03,.004,.03)
    box(iron,0,.17,.945,2*IN-.01,.20,.006)
    for sx in (-1,1): box(shine,sx*(IN-.045),.235,.963,.085,.33,.03,.002)
    pins=[]
    for i in range(120):
        for row in range(2): rod(wire,(-.6+i*.0100,.105+.02*row,.947),(-.6+i*.0100,.105+.02*row,.956),.0024,6)
    # ----------------------------------------------------------------- the desk
    if desk=='fan':
        hw,hh=.455,.205; edge=[(hw*math.copysign(abs(cos(a))**.80,cos(a)),hh*sin(a)**.80) for a in np.linspace(0,pi,97)]
        panel=prism(shine,(0,0,0),edge,.016,.003); lines=[]
        for j,k in enumerate((.985,.962,.939,.916)):
            lines.append(cord(trimgold,[(x*(1-(1-k)*.62),y*k,.0088) for x,y in edge],.0012 if j else .0016))
        turn=Matrix.Translation((.018,.205,.992))@Matrix.Rotation(pi/2-.20,4,'X')
        for o in [panel]+lines: o.matrix_world=turn@o.matrix_basis
    else:
        half=[(.300,0),(.330,.010),(.350,.030),(.356,.055),(.350,.082),(.336,.108),(.324,.134),(.320,.158),(.325,.178),(.337,.192),(.352,.199),(.357,.203),(.357,.219),(.338,.221),(.326,.214),(.313,.208),(.292,.209)]+[(x,.209+.030*(1-(x/.292)**2)) for x in np.linspace(.27,0,14)]
        edge=half+[(-x,z) for x,z in half[-2::-1]]
        panel=prism(shine,(0,0,0),edge,.017,.003); panel.matrix_world=Matrix.Translation((0,.215,.993))@Matrix.Rotation(pi/2-.30,4,'X')
        for sx in (-1,1): box(trimgold,sx*.2,.17,.9945,.035,.05,.002,.0005)
    # ------------------------------------------------------------------ the lid
    hinge=Vector((-A-.004,0,1.0195)); frame=Matrix.Translation(hinge)@Matrix.Rotation(-angle,4,'Y')
    grow=lid_width/(2*A+.012)
    outline=[(lid_width,flap),(lid_width,side_end)]+[((x+nx*.010+A+.004)*grow,y+ny*.016) for (x,y,*_),(nx,ny) in zip(C[len(right):len(right)+len(plan)],out_[len(right):len(right)+len(plan)])]+[(-.004,plan[-1][1]-.02),(-.004,flap)]
    keep=[]; 
    for q in outline:
        if not keep or math.hypot(q[0]-keep[-1][0],q[1]-keep[-1][1])>.004: keep.append(q)
    lid_=prism(shine,(0,0,0),[(float(x),float(y)) for x,y in keep],.019,.004); lid_.matrix_world=frame@Matrix.Translation((0,0,.0035))
    if home:
        # Fine underside panel joint and stiffened edge, matching the
        # narrow inset visible on a traditional grand lid. No change to lid pose.
        mid=np.mean(keep,axis=0); inner=np.asarray(keep)*.957+mid*.043; seam=cord(satin_,[(float(x),float(y),-.008) for x,y in inner],.0014,True); seam.matrix_world=frame@seam.matrix_basis
    # Continuous hinge along the front edge, bright where the flap folds back
    strip=box(trimgold,lid_width/2,flap-.0015,0,lid_width-.012,.003,.0175,.0006); bead=rod(trimgold,(.006,flap-.004,.0135),(lid_width-.006,flap-.004,.0135),.0048,14)
    knuckles=[rod(gapm,(x,flap-.004,.0135),(x+.0012,flap-.004,.0135),.00505,14) for x in np.arange(.05,lid_width-.03,.05)]
    turned=[strip,bead]+knuckles
    linegold=material('Inlaid gold',(.70,.48,.13),.35,.79) if inlay else material('Inlaid gold',(.80,.57,.16),.30,.85)
    if inlay:
        # Fine engraved/brushed gilt on the lid rather than identical gold wire.
        # World-space noise is continuous across separate curves and modulates
        # reflected brightness, not emission or opacity.
        gn=linegold.node_tree.nodes; gl=linegold.node_tree.links; gp=gn['Principled BSDF'].inputs
        gt=gn.new('ShaderNodeTexNoise'); gt.inputs['Scale'].default_value=3.9; gt.inputs['Detail'].default_value=2.8
        gl.new(gn.new('ShaderNodeNewGeometry').outputs['Position'],gt.inputs['Vector'])
        gc=gn.new('ShaderNodeValToRGB'); gc.color_ramp.elements[0].position=.21; gc.color_ramp.elements[0].color=(.22,.108,.028,1)
        gc.color_ramp.elements[1].position=.81; gc.color_ramp.elements[1].color=(.76,.53,.20,1)
        gl.new(gt.outputs['Fac'],gc.inputs['Fac']); gl.new(gc.outputs['Color'],gp['Base Color'])
        gr=gn.new('ShaderNodeMapRange'); gr.inputs[3].default_value=.20; gr.inputs[4].default_value=.45
        gl.new(gt.outputs['Fac'],gr.inputs[0]);gl.new(gr.outputs[0],gp['Roughness'])
        gp['Metallic'].default_value=.82
        # The folded flap, its deep lip and the sweeping gold lines
        turned.append(box(shine,lid_width/2,flap+.205,.0235,lid_width-.01,.408,.017,.003)); turned.append(box(shine,.76,flap+.408,.052,1.385,.013,.074,.003))
        ctrl=[(.835,-.02),(.829,.03),(.698,.236),(.541,.468),(.430,.68),(.404,.86),(.418,1.07),(.488,1.31),(.595,1.53),(.744,1.72),(.88,1.853),(.978,1.92),(1.10,1.985)]
        P=np.array(ctrl); t=np.r_[0,np.cumsum(np.hypot(*np.diff(P,axis=0).T))]; tt=np.linspace(0,t[-1],420); Q=np.stack([np.interp(tt,t,P[:,k]) for k in (0,1)],1)
        for _ in range(60): Q[1:-1]=(Q[:-2]+2*Q[1:-1]+Q[2:])/4
        G=np.gradient(Q,axis=0); G/=np.hypot(*G.T)[:,None]; N_=np.stack((-G[:,1],G[:,0]),1); N_*=-1 if N_[200,0]>0 else 1
        poly=np.array(keep)-np.array((0,flap)); 
        def inside(q):
            c=False; j=len(poly)-1
            for i in range(len(poly)):
                (xi,yi),(xj,yj)=poly[i],poly[j]
                if (yi>q[1])!=(yj>q[1]) and q[0]<(xj-xi)*(q[1]-yi)/(yj-yi)+xi: c=not c
                j=i
            return c
        for i in range(30):
            line=Q+N_*(.0300*i); seg=[]
            for q in list(line)+[None]:
                ok=q is not None and q[0]>.010 and q[1]>.004 and inside((q[0]+.006,q[1]+.004)) and inside(q)
                if ok:
                    lift=.0325 if q[1]<.40 else .0135 if q[1]>.42 else None
                    if lift is None: ok=False
                    else: 
                        if seg and abs(seg[-1][2]-lift)>.001: 
                            if len(seg)>3: turned.append(cord(linegold,seg,.00128+.00036*(.5+.5*math.cos(i*.73))+.00010*(i%5==0)))
                            seg=[]
                        seg.append((float(q[0]),float(q[1]+flap),lift))
                if not ok:
                    if len(seg)>3: turned.append(cord(linegold,seg,.00128+.00036*(.5+.5*math.cos(i*.73))+.00010*(i%5==0)))
                    seg=[]
    else:
        turned.append(box(shine,lid_width/2,flap+.215,.0235,lid_width-.012,.43,.017,.004))
    bpy.context.view_layer.update()
    for o in turned: o.matrix_world=frame@o.matrix_basis
    for v in (flap+.25,flap+.75,tail-.55): rod(trimgold,(-A-.004,v-.04,1.0125),(-A-.004,v+.04,1.0125),.0055)
    # prop with a half stick folded on its side
    foot_=Vector((A-.075 if inlay else .698,prop_at,.998)); head=frame@Vector((1.12 if inlay else 1.243,prop_at+(.02 if inlay else .066),-.008)); stick=head-foot_; L=stick.length; start=len(s.objects)
    square_post(shine,0,0,[(0,.013,.0085),(.03,.0175,.0095),(.34,.0165,.0095),(.36,.0125,.0085),(L-.05,.0105,.0075),(L,.0075,.006)],.0022); square_post(shine,.024,0,[(.05,.007,.007),(.30,.007,.007)],.002)
    rod(trimgold,(-.022,0,.045),(.022,0,.045),.0045); turn=Matrix.Translation(foot_)@stick.to_track_quat('Z','X').to_matrix().to_4x4()
    bpy.context.view_layer.update()
    for o in list(s.objects)[start:]: o.matrix_world=turn@o.matrix_basis
    if home:
        # Recessed lid-prop socket with two fasteners, a felt-covered foot
        # shoe and pin ends. Fit around the existing exact prop axis.
        footshoe=box(satin_,foot_.x,foot_.y,foot_.z+.003,.049,.062,.007,.0023)
        for dy in (-.021,.021): ball(hardware,foot_.x,foot_.y+dy,foot_.z+.008,.0033,(1,1,.36))
        s0=len(s.objects); px,py=1.243,prop_at+.066; box(satin_,px,py,-.013,.049,.052,.008,.0028); box(gapm,px,py,-.018,.023,.022,.002,.001);
        for dy in (-.017,.017): ball(hardware,px,py+dy,-.019,.0032,(1,1,.42))
        bpy.context.view_layer.update()
        for o in list(s.objects)[s0:]: o.matrix_world=frame@o.matrix_basis
    box(trimgold,*(foot_+Vector((0,0,.004))),.04,.05,.012,.003)
    # -------------------------------------------------------------------- legs
    def leg(cx,cy,sx,rear=False):
        """Tapered leg with a stepped ankle and an asymmetrical sprung shoulder."""
        levels=[]
        def add(z,x0,x1,y0,y1): levels.append((z,x0,x1,y0,y1))
        w=.047; o=.052 if not rear else .050        # half widths at the knee
        add(.118,-.040,.038,-.040,.040); add(.124,-.043,.041,-.043,.043); add(.192,-.043,.041,-.043,.043); add(.198,-.040,.038,-.040,.040); add(.214,-.034,.033,-.034,.034)
        add(.470,-o+.004,o-.004,-.052,.052)
        reach_f,reach_b,reach_i=(.215,.225,.17) if not rear else (.16,.16,.16) if inlay else (.105,.105,.085)
        for t in np.linspace(.04,pi/2,22):
            q=1-cos(t); add(.470+.128*sin(t),-(o-.004+(.012 if not rear else reach_i-.05)*q),(o-.004)+(reach_i-.05)*q,-(.052+(reach_f-.052)*q),.052+(reach_b-.052)*q)
        z,x0,x1,y0,y1=levels[-1]; add(.606,x0,x1,y0,y1); add(.606,x0-.004,x1+.012,y0-.02,y1+.03); add(.637 if not rear else .713,x0-.004,x1+.012,y0-.02,y1+.03)
        vs=[]; fs=[]
        for z,x0,x1,y0,y1 in levels:
            if sx>0: x0,x1=-x1,-x0
            r=.004; vs+=[(x0+r,y0,z),(x1-r,y0,z),(x1,y0+r,z),(x1,y1-r,z),(x1-r,y1,z),(x0+r,y1,z),(x0,y1-r,z),(x0,y0+r,z)]
        for i in range(1,len(levels)):
            for k in range(8): a,b=(i-1)*8+k,(i-1)*8+(k+1)%8; fs.append((a,b,b+8,a+8))
        fs+=[tuple(range(8))[::-1],tuple(range(len(vs)-8,len(vs)))]
        smooth_by_angle(mesh(shine,vs,fs,(cx,cy,0)),.35)
    castbrass=material('Caster brass',(.50,.38,.115) if inlay else (.27,.18,.075),.24 if inlay else .32,.95)
    def caster(cx,cy,yaw):
        start=len(s.objects); polish=castbrass
        lathe(polish,(0,0,0),[(.062,.017),(.066,.023),(.094,.0245),(.097,.031),(.104,.0335),(.118,.0335)],48)
        side_profile(polish,0,[(.018,.098),(-.018,.098),(-.052,.078),(-.066,.058),(-.066,.046),(-.050,.040),(-.036,.050),(-.018,.062),(.012,.064)],.016,.0035)
        rod(polish,(-.031,-.052,.0475),(.031,-.052,.0475),.0095,28)
        for sx_ in (-1,1):
            h=lathe(polish,(sx_*.0215,-.052,.0475),[(-.0105,.040),(-.009,.0455),(-.006,.0475),(.006,.0475),(.009,.0455),(.0105,.040),(.0105,.031),(.006,.028),(.006,.017),(.0105,.015),(.012,.006)],56); h.rotation_euler.y=sx_*pi/2
        rod(polish,(0,-.030,.092),(0,-.072,.124),.0048,16); ball(polish,0,-.074,.126,.0075)
        M=Matrix.Translation((cx,cy,0))@Matrix.Rotation(yaw,4,'Z'); bpy.context.view_layer.update()
        for o in list(s.objects)[start:]: o.matrix_world=M@o.matrix_basis
    feet=((-.672,.200,-1,False),(.642,.215,1,False),(-.395,2.500,-1,True)) if inlay else ((-.664,.190,-1,False),(.664,.190,1,False),(-.165,tail-.23,-1,True))
    for cx,cy,sx,back in feet:
        leg(cx,cy,sx,back); caster(cx,cy,(-2.35 if sx<0 else -.6) if inlay else (2.2 if sx<0 else 1.0))
    # -------------------------------------------------------------- pedal lyre
    start=len(s.objects)
    for sx in (-1,1):
        square_post(shine,sx*.062,.222,[(.150,.024,.020),(.156,.026,.022),(.185,.026,.022),(.191,.022,.019),(.600,.026,.022),(.640,.026,.022)],.002)
        rod(shine,(sx*.080,.245,.120),(sx*.115,.560,.640),.0085)
        rod(trimgold,(sx*.012,.225,.13),(sx*.012,.225,.62),.0024,10)
    for z,w,d,h in ((.624,.30,.115,.024),(.602,.26,.095,.020)): box(shine,0,.225,z,w,d,h,.003)
    for z,w,d,h in ((.079,.272,.150,.010),(.112,.258,.138,.056),(.144,.240,.122,.010)): box(shine,0,.220,z,w,d,h,.003)
    for x in (-.066,0,.066):
        box(trimgold if inlay else satin_,x,.1505,.112,.040,.003,.040,.001); box(gapm,x,.1485,.112,.022,.003,.026)
        shank=[(.150,.112),(.110,.112),(.085,.108),(.062,.098),(.040,.088),(.012,.084),(-.008,.084)]; P=[]
        for i,(y,z) in enumerate(shank):
            wd=(.0065,.0065,.0072,.0095,.0135,.0150,.0110)[i]; P.append([(x-wd,y,z),(x-wd*.5,y,z+.0045),(x+wd*.5,y,z+.0045),(x+wd,y,z),(x+wd*.5,y,z-.0045),(x-wd*.5,y,z-.0045)])
        vs=[q for r in P for q in r]; fs=[((i-1)*6+k,(i-1)*6+(k+1)%6,i*6+(k+1)%6,i*6+k) for i in range(1,len(P)) for k in range(6)]+[tuple(range(6))[::-1],tuple(range(len(vs)-6,len(vs)))]
        o=mesh(trimgold,vs,fs,bevel=.0015); smooth_by_angle(o,.8)
    if inlay:
        bpy.context.view_layer.update()
        for o in list(s.objects)[start:]: o.matrix_world=Matrix.Translation((.0,-.055,-.022))@o.matrix_world
    return shine,trimgold

def tufted_bench(x0,x1,y0,y1,top,shine,trimgold,hide,tufts,box_h=.115,cushion=.062,brass_feet=True,knob=-1,yaw=0,arched=True,overhang=.024,puff=.03):
    """Adjustable artist bench. Feet lie on the given rectangle."""
    start=len(s.objects); cx,cy=(x0+x1)/2,(y0+y1)/2; hx,hy=(x1-x0)/2,(y1-y0)/2; SW,SD=hx+overhang,hy+overhang
    edge=top-puff; seam=edge-cushion; low=seam-box_h
    for sx in (-1,1):
        for sy in (-1,1):
            if stage:
                # Reference legs are only modestly tapered, have rolled
                # edges, and a restrained thin brass foot. Contact positions
                # and upper join stay exactly where the original was.
                square_post(shine,sx*(hx-.002),sy*(hy-.002),[(.008,.0160,.0158),(.025,.0163,.0161),(.118,.0190,.0188),(.225,.0220,.0217),(low-.06,.0230,.0230),(low,.0245,.0245)],.0029)
                if brass_feet: square_post(trimgold,sx*(hx-.002),sy*(hy-.002),[(0,.0139,.0139),(.002,.0150,.0150),(.008,.0155,.0154)],.0012)
            else:
                square_post(shine,sx*(hx-.002),sy*(hy-.002),([(.016,.0135,.0135)] if brass_feet else [(0,.0130,.0130),(.012,.0185,.0185),(.046,.0195,.0195),(.052,.0150,.0150)])+[(low-.06,.0235 if brass_feet else .0265,.0235 if brass_feet else .0265),(low,.0250 if brass_feet else .028,.0250 if brass_feet else .028)],.002)
                if brass_feet: square_post(trimgold,sx*(hx-.002),sy*(hy-.002),[(0,.011,.011),(.003,.0128,.0128),(.0165,.0133,.0133)],.001)
    def apron(length,along,at):
        n=33; pts=[(-length,low),(length,low)]+[(length*(1-2*i/(n-1)),low-.020-.040*abs(1-2*i/(n-1))**3.2) for i in range(n)]
        if stage: pts=[(-length,low),(length,low)]+[(length*(1-2*i/(n-1)),low-.029-.037*abs(1-2*i/(n-1))**3.2) for i in range(n)]
        o=prism(shine,(0,0,0),pts,.018,.0015); o.matrix_world=Matrix.Translation((0,at,0) if along=='X' else (at,0,0))@(Matrix.Rotation(pi/2,4,'X') if along=='X' else Matrix.Rotation(pi/2,4,'Z')@Matrix.Rotation(pi/2,4,'X')); return o
    if arched:
        for sg in (-1,1): apron(hx,'X',sg*hy); apron(hy,'Y',sg*hx)
    def rounded(w,d,r,n=9):
        out=[]
        for qx,qy,a0 in ((1,1,0),(-1,1,pi/2),(-1,-1,pi),(1,-1,1.5*pi)):
            for i in range(n): a=a0+pi/2*i/(n-1); out.append((qx*(w-r)+r*cos(a),qy*(d-r)+r*sin(a)))
        return np.array(out)
    def drum(m,z0,z1,bulge,seed):
        ring=rounded(SW,SD,.012); ring=np.concatenate([np.linspace(ring[i],ring[(i+1)%len(ring)],8,endpoint=False) if np.hypot(*(ring[(i+1)%len(ring)]-ring[i]))>.05 else ring[i:i+1] for i in range(len(ring))]); P=np.zeros((13,len(ring),3))
        nrm=ring/np.array((SW,SD)); nrm=np.stack((np.sign(nrm[:,0])*abs(nrm[:,0])**7,np.sign(nrm[:,1])*abs(nrm[:,1])**7),1)
        for k in range(13): q=k/12; P[k,:,:2]=ring+nrm*bulge*sin(pi*q)**.5; P[k,:,2]=z0+(z1-z0)*q
        P[1:-1]+=ripple(P[1:-1],24,.0009,seed)[...,None]*np.array((1,1,0)); o=grid(m,P,np.zeros((13,len(ring),2)),False,True); return P
    if box_h: drum(hide,low,seam-.004,.0025,3); prism(hide,(0,0,low+.002),[tuple(q) for q in rounded(SW-.002,SD-.002,.012)],.004)
    P=drum(hide,seam,edge,.005,5); cord(hide,[tuple(q) for q in P[-1]],.0026,True); cord(hide,[tuple(q) for q in P[0]],.0022,True)
    n1,n2=148,124; Z=np.zeros((n2,n1,3)); nu,nv=tufts; tx=[SW*(2*(i+1)/(nu+1)-1) for i in range(nu)]; ty=[SD*(2*(j+1)/(nv+1)-1) for j in range(nv)]
    U,V_=np.meshgrid(np.linspace(-1,1,n1),np.linspace(-1,1,n2)); X,Y=U*(SW+.002),V_*(SD+.002); e=np.clip(1-(abs(U)**9+abs(V_)**8),0,1); z=edge+puff*e**.45
    if stage:
        # Traditional compact leather pad: squared plan shoulders and a
        # flatter crown, actual stitched tuft depressions rather than bulging
        # scallops. Existing seam, pad height, camera and width are fixed.
        e=np.clip(1-(abs(U)**14+abs(V_)**14),0,1); z=edge+puff*e**.31
    sx_,sy_=abs(np.sin(pi*(U+1)/2*(nu+1))),abs(np.sin(pi*(V_+1)/2*(nv+1))); inner_=np.clip(e*1.6,0,1)
    lineU=np.where(abs(U)<1-.9/(nu+1),1,0); lineV=np.where(abs(V_)<1-.9/(nv+1),1,0)
    z-=puff*.30*(np.clip(1-sx_**.55,0,1)*lineU*(.35+.65*(1-sy_)**1.0)+np.clip(1-sy_**.55,0,1)*lineV*(.35+.65*(1-sx_)**1.0))*inner_
    for a in tx:
        for b in ty: d=np.hypot(X-a,Y-b); z-=(.40*puff*np.exp(-(d/.013)**2)+.16*puff*np.exp(-(d/.045)**2))*(e>0)
    Z[...,0],Z[...,1],Z[...,2]=X,Y,z; Z[...,2]+=ripple(Z*np.array((1,1.3,0)),20,.0011,9)*e; grid(hide,Z,Z[...,:2],False,True)
    for a in tx:
        for b in ty: ball(hide,a,b,float(z[np.argmin(abs(Y[:,0]-b)),np.argmin(abs(X[0]-a))])+.002,.0085,(1,1,.5))
    if knob:
        kx=knob*(SW+.001); kz=seam-.030
        for a,b,r0 in ((0,.014,.012),(.012,.017,.027),(.017,.033,.0305),(.033,.036,.027)): rod(shine,(kx+knob*a,.02,kz),(kx+knob*b,.02,kz),r0,40)
        if brass_feet:
            hoop_=[(kx+knob*.0375,.02+.0105*cos(t),kz+.0105*sin(t)) for t in np.linspace(0,2*pi,30)]; cord(trimgold,hoop_,.0016,True)
    M=Matrix.Translation((cx,cy,0))@Matrix.Rotation(yaw,4,'Z'); bpy.context.view_layer.update()
    for o in list(s.objects)[start:]: o.matrix_world=M@o.matrix_world


def concert_hall():
    """Hall traced from the photo. The audience lies along +x. Balcony plan,
    lamp spacing, doors and stalls are unprojected through the solved camera."""
    global camera_at
    auditorium_start=len(s.objects)
    dice=random.Random(41); rs=np.random.RandomState(5)
    camera_at=Vector((-2.101,-1.345,1.037)); YAW,FOCAL,HORIZON,FRAME=math.radians(52.8),578.1,228.6,1024
    RIGHT=Vector((cos(YAW),-sin(YAW),0)); AHEAD=Vector((sin(YAW),cos(YAW),0)); UP=Vector((0,0,1))
    def ray(px,py): return AHEAD+RIGHT*((px-512)/FOCAL)+UP*((HORIZON-py)/FOCAL)
    def deep(px,py,d): return camera_at+ray(px,py)*d
    def column_of(x,y): v=Vector((x,y,0))-Vector((camera_at.x,camera_at.y,0)); return 512+FOCAL*v.dot(RIGHT)/v.dot(AHEAD), v.dot(AHEAD)
    portrait(camera_at,camera_at+AHEAD,36*FOCAL/FRAME,9)
    camera.data.shift_y=-(288.5-HORIZON)/FRAME; camera.rotation_euler=Matrix((RIGHT,UP,-AHEAD)).transposed().to_euler(); camera.data.dof.focus_distance=2.5
    s.view_settings.exposure=.35; s.view_settings.look='AgX - High Contrast'; s.world.color=(.035,.025,.016); glare.inputs['Strength'].default_value=.095
    # ------------------------------------------------------------------ paints
    def aged_plaster(nm,col,rough):
        m=material(nm,col,rough); nd=m.node_tree.nodes; lk=m.node_tree.links
        tc=nd.new('ShaderNodeTexCoord'); broad=nd.new('ShaderNodeTexNoise')
        broad.inputs['Scale'].default_value=.48; broad.inputs['Detail'].default_value=4.2; broad.inputs['Roughness'].default_value=.73
        lk.new(tc.outputs['Object'],broad.inputs['Vector'])
        r=nd.new('ShaderNodeValToRGB'); r.color_ramp.elements[0].position=.22; r.color_ramp.elements[0].color=(*(c*.69 for c in col),1)
        r.color_ramp.elements[1].position=.82; r.color_ramp.elements[1].color=(*(c*1.19 for c in col),1)
        lk.new(broad.outputs['Fac'],r.inputs[0]); bs=nd.get('Principled BSDF').inputs; lk.new(r.outputs[0],bs['Base Color'])
        fine=nd.new('ShaderNodeTexNoise'); fine.inputs['Scale'].default_value=100.; fine.inputs['Detail'].default_value=2.; lk.new(tc.outputs['Object'],fine.inputs[0])
        b=nd.new('ShaderNodeBump'); b.inputs['Strength'].default_value=.13; b.inputs['Distance'].default_value=.00070; lk.new(fine.outputs[0],b.inputs['Height']); lk.new(b.outputs[0],bs['Normal'])
        return m
    shell=aged_plaster('Hall cream',(.59,.445,.289),.74); pale=aged_plaster('Box wall',(.415,.304,.192),.77); ochre=aged_plaster('Gallery ochre',(.32,.235,.142),.76); tan_=aged_plaster('Parterre tan',(.345,.249,.179),.83)
    leafgold=material('Gold leaf',(.61,.392,.148),.51,.32); velvet_=material('Crimson velvet',(.070,.0038,.006),.68,0,(60,60,60)); velvet_.node_tree.nodes['Principled BSDF'].inputs['Sheen Weight'].default_value=.28; velvet_.node_tree.nodes['Principled BSDF'].inputs['Sheen Tint'].default_value=(.9,.15,.10,1)
    nv=velvet_.node_tree; shade_ramp=nv.nodes.new('ShaderNodeValToRGB'); ro=nv.nodes.new('ShaderNodeObjectInfo')
    shade_ramp.color_ramp.elements[0].color=(.052,.0028,.0039,1); shade_ramp.color_ramp.elements[1].color=(.108,.008,.009,1)
    nv.links.new(ro.outputs['Random'],shade_ramp.inputs[0]); nv.links.new(shade_ramp.outputs[0],nv.nodes['Principled BSDF'].inputs['Base Color'])
    wine=material('Seat shell',(.079,.010,.008),.54); wine.node_tree.nodes['Principled BSDF'].inputs['Coat Weight'].default_value=.055; mahog=material('Door mahogany',(.23,.10,.032),.4,0,(3,3,40)); dusk=material('Passage',(.155,.116,.079),.78); netting=material('Lace curtain',(.25,.20,.135),.9); drape_=material('Gold drape',(.158,.095,.032),.81,0,(55,55,2)); drape_.node_tree.nodes['Principled BSDF'].inputs['Sheen Weight'].default_value=.18; plaque=material('Bronze plaque',(.07,.045,.025),.5)
    lampglass=material('Opal lamp',(1,.80,.54),.42,glow=3.0); red_exit=material('Exit',(1,.03,.02),.5,glow=4)
    # ---------------------------------------------------------- horseshoe plan
    seen=[(1.2,18.9),(2.2,17.85),(3.4,16.3),(4.52,15.49),(5.42,15.19),(6.85,14.65),(8.44,14.04),(9.83,13.55),(13.19,12.95),(15.39,12.35),(17.75,11.2),(19.66,9.56),(20.93,7.49),(21.92,5.39),(22.5,3.29),(22.85,1.32),(23.0,-.3),(23.05,-1.5)]
    K=np.array(seen+[(x,-3-y) for x,y in seen[-2::-1]]); q=np.r_[0,np.cumsum(np.hypot(*np.diff(K,axis=0).T))]; LEN=q[-1]; NS=520; S=np.linspace(0,LEN,NS); CURVE=np.stack([np.interp(S,q,K[:,k]) for k in (0,1)],1)
    for _ in range(140): CURVE[1:-1]=(CURVE[:-2]+2*CURVE[1:-1]+CURVE[2:])/4
    G=np.gradient(CURVE,axis=0); G/=np.hypot(*G.T)[:,None]; OUT=np.stack((-G[:,1],G[:,0]),1)
    PX=np.array([column_of(*p)[0] if column_of(*p)[1]>1 else 1e5 for p in CURVE]); first=int(np.argmax(np.diff(PX)>0)); 
    near=np.interp(np.arange(NS),[0,60,170,NS//2,NS-150,NS-1],[1.14,1.12,1.0,.86,.92,1.0])
    def where(px,off=0):
        """Station whose offset point falls on a photo column."""
        col=np.array([column_of(*(p+n*off))[0] if column_of(*(p+n*off))[1]>2 else 1e6 for p,n in zip(CURVE[:NS//2+60],OUT)])
        return int(np.argmin(abs(col-px)))
    def place(i,off,z): i=max(0,min(NS-1,i)); return Vector((*(CURVE[i]+OUT[i]*off),z))
    def facing(i,off,z,sx=1,sz=1):
        """Local x runs along the curve, local y points away from the stage."""
        i=max(0,min(NS-1,i)); g,n=G[i],OUT[i]; M=Matrix(((g[0],n[0],0,0),(g[1],n[1],0,0),(0,0,1,0),(0,0,0,1))); return Matrix.Translation(place(i,off,z))@M@Matrix.Diagonal((sx,1,sz,1))
    def put(data,M): o=bpy.data.objects.new(data.name,data); s.collection.objects.link(o); o.matrix_world=M; return o
    def keep_data(o): d=o.data; bpy.data.objects.remove(o); return d
    def run(m,prof,z0,closed=True,scaled=True,a=0,b=NS,smooth=.5):
        prof=np.array(prof,float); n=len(prof); idx=range(a,b); vs=np.zeros((len(idx),n,3))
        for j,i in enumerate(idx): vs[j,:,:2]=CURVE[i]+OUT[i]*prof[:,:1]; vs[j,:,2]=z0+prof[:,1]*(near[i] if scaled else 1)
        fs=[((j-1)*n+k,(j-1)*n+(k+1)%n,j*n+(k+1)%n,j*n+k) for j in range(1,len(idx)) for k in range(n if closed else n-1)]
        return smooth_by_angle(mesh(m,vs.reshape(-1,3).tolist(),fs),smooth)
    def bead(m,d,z,r,z0): run(m,[(d+r*cos(t),z+r*sin(t)) for t in np.linspace(0,2*pi,9)[:-1]],z0,smooth=2)
    # -------------------------------------------------- carved relief, drawn here
    def relief(seed,w=1.6,h=.56,nx=440,ny=140):
        c=Cloth(w,h,1100 if width>2000 else 2200,(0,0,0),seed); r=c.r; hx,hy=w/2,h/2
        for v,col in ((.0,170),(.016,70),(.026,215),(.040,88)): c.d.rectangle([v*c.k,v*c.k,(w-v)*c.k,(h-v)*c.k],fill=(col,)*3)
        def g(v): return (v,v,v)
        def coil(cx,cy,R0,a0,way,turns=1.75):
            st=[(cx+R0*(1-.80*t)*cos(a0+way*2*pi*turns*t),cy+R0*(1-.80*t)*sin(a0+way*2*pi*turns*t)) for t in np.linspace(0,1,90)]
            c.line(st,g(200),.021,.010)
            for k in range(3,74,6):
                x,y=st[k]; q=math.atan2(st[k+1][1]-st[k][1],st[k+1][0]-st[k][0]); L=.099*(1-.0085*k)
                c.leaf((x,y),q-way*r.uniform(.55,.95),L*r.uniform(.85,1.2),L*.48,way*1.3,3,g(r.randint(175,225)),g(252),g(85),.0015)
                if k<40: c.leaf((x,y),q+way*r.uniform(.5,.9),L*.62,L*.20,-way*1.2,3,g(r.randint(150,200)),g(235),g(75),.0012)
            c.flower(st[-1],.036,g(220),g(255),g(80),3,7)
        for sx in (-1,1):
            for i_ in range(3):
                up=(-1)**i_; X=hx+sx*(.235+.215*i_); coil(X,hy-.012*up,.150-.012*(i_==2),(pi if sx>0 else 0)+sx*up*.5,sx*up)
                st=[(X+sx*t*.215,hy+up*(.175*cos(pi*t))) for t in np.linspace(0,1,24)]; c.line(st,g(180),.014,.014)
            for k in range(26):
                x,y=hx+sx*r.uniform(.12,.73),hy+r.choice((-1,1))*r.uniform(.165,.215); c.leaf((x,y),r.uniform(0,2*pi),r.uniform(.035,.06),.013,r.uniform(-1.4,1.4),3,g(r.randint(130,190)),g(220),g(70),.001)
        c.disc((hx,hy),.125,g(105)); c.disc((hx,hy),.115,g(225)); c.disc((hx,hy),.090,g(100)); c.flower((hx,hy),.080,g(200),g(255),g(90),4,10)
        from PIL import ImageFilter
        H=np.asarray(c.im.convert('L').filter(ImageFilter.GaussianBlur(.0031*c.k)).resize((nx,ny),Image.LANCZOS),float)/255
        P=np.zeros((ny,nx,3)); P[...,0]=np.linspace(-.5,.5,nx)[None]; P[...,2]=np.linspace(.5,-.5,ny)[:,None]; P[...,1]=-.074*H
        o=grid(carved,P,np.zeros((ny,nx,2)),False,False,True); at=o.data.attributes.new('height','FLOAT','POINT'); at.data.foreach_set('value',H.ravel()); return keep_data(o)
    carved=bpy.data.materials.new('Carved gilding'); carved.use_nodes=True; nt=carved.node_tree; b_=nt.nodes['Principled BSDF']; b_.inputs['Metallic'].default_value=.26; b_.inputs['Roughness'].default_value=.51
    at_=nt.nodes.new('ShaderNodeAttribute'); at_.attribute_name='height'; rp=nt.nodes.new('ShaderNodeValToRGB'); e=rp.color_ramp.elements; e[0].color=(.32,.198,.115,1); e[0].position=.30; e[1].color=(.60,.411,.209,1); e[1].position=.80; nt.links.new(at_.outputs['Fac'],rp.inputs[0]); nt.links.new(rp.outputs[0],b_.inputs['Base Color'])
    dust=nt.nodes.new('ShaderNodeTexNoise'); dust.inputs['Scale'].default_value=9; dust.inputs['Detail'].default_value=4
    nt.links.new(nt.nodes.new('ShaderNodeTexCoord').outputs['Object'],dust.inputs[0])
    dust_tones=nt.nodes.new('ShaderNodeValToRGB'); dust_tones.color_ramp.elements[0].color=(.66,.60,.55,1); dust_tones.color_ramp.elements[1].color=(1,1,.96,1)
    nt.links.new(dust.outputs[0],dust_tones.inputs[0]); grime=nt.nodes.new('ShaderNodeMixRGB'); grime.blend_type='MULTIPLY'; grime.inputs[0].default_value=.45
    nt.links.new(rp.outputs[0],grime.inputs[1]); nt.links.new(dust_tones.outputs[0],grime.inputs[2]); nt.links.new(grime.outputs[0],b_.inputs['Base Color'])
    carvings=[relief(k) for k in (11,12,13)]
    unit=keep_data(box(shell,0,0,0,1,1,1)); unit_gold=keep_data(box(leafgold,0,0,0,1,1,1)); stile_=keep_data(box(shell,0,0,0,1,.05,1,.012)); plaque_=keep_data(box(plaque,0,0,0,.15,.05,.34,.01)); drop=keep_data(ball(leafgold,0,0,0,.055,(1,1,1)))
    glassdata=keep_data(prism(lampglass,(0,0,0),[(-.144,.095),(-.173,.036),(-.169,-.033),(-.139,-.081),(.139,-.081),(.169,-.033),(.173,.036),(.144,.095)],.15,.031)); glassdata.transform(Matrix.Rotation(pi/2,4,'X')); collar=keep_data(box(shell,0,0,.015,.055,.21,.19,.014)); topper=keep_data(box(shell,0,.02,.125,.44,.24,.035,.01))
    backplate=keep_data(box(leafgold,0,0,0,.38,.035,.23,.028))
    wall_washes=[]
    # Compact shaded opal sconces: a recessed horizontal opening with a deeper
    # downward reflector, not a detached wall-facing white point.
    trim_sconce=keep_data(box(material('Aged bronze sconce cap',(.29,.185,.084),.47,.36),0,0,0,.39,.23,.040,.010))
    trim_baffle=material('Blackened copper lamp reflector',(.038,.024,.013),.58,.35)
    def lamp_at(i,off,z,power,w=1.05):
        low=z<4.6
        M=facing(i,off,z+.02,w*(.66 if low else .77),w*(.68 if low else .78))
        put(glassdata,M).visible_shadow=False
        put(trim_sconce if low else topper,M@Matrix.Translation((0,.02,.12)) if low else M).visible_shadow=False
        for u in (-.205,.205): put(collar,M@Matrix.Translation((u,0,0))).visible_shadow=False
        put(backplate,M@Matrix.Translation((0,.085,.06)))
        o=light(tuple(place(i,off-.02,z-.17)),power*(.10 if low else .45),(1,.80,.54),.105 if low else .14); o.visible_glossy=False
        if low:
            # A real rectangular aperture below the diffuser; aim obliquely down
            # the nearby curved wall and vary beam strength very modestly.
            # The projected aperture and oblique grazing cone make a tapering
            # pool with a hot shoulder close to the lit fixture.
            px=column_of(*(CURVE[i]+OUT[i]*off))[0]
            if px<535:
                # Beam-axis coordinates. Hidden rear soffit aperture projects
                # onto the real curved plaster. Side blades and top/bottom
                # shielding are genuine shadow-casting metal geometry.
                j=where(px,.66); jt=where(px-4,1.0)
                p=place(j,.66,z+.030); t=place(jt,1.0,z-.22)
                ww=light(tuple(p),power*0.125*(1+.05*sin(i*1.19)),(1,.81,.56),.095,tuple(t),.040)
                ww.data.spread=math.radians(112)
                aim=(t-p).normalized(); tx=Vector((G[j][0],G[j][1],0))
                tx=(tx-aim*tx.dot(aim)).normalized(); ty=aim.cross(tx).normalized()
                # A rectangular, flared aperture keeps the light hot at the
                # lamp, then widens down the plaster in the fan of its rays.
                frame=Matrix(((tx.x,ty.x,aim.x,0),(tx.y,ty.y,aim.y,0),(tx.z,ty.z,aim.z,0),(0,0,0,1)))
                muzzle=Matrix.Translation(p)@frame
                br=.075; hh=0.092; ll=0.07; t_=.007
                for side in (-1,1):
                    # Flared side shields, allowing a fan rather than a round
                    # cone. Aperture widens from 10cm to the chosen mouth.
                    v0=[(side*.049,yy,zz) for yy,zz in ((-hh/2,0),(hh/2,0))]
                    v1=[(side*0.075,yy,ll) for yy in (-hh*.75,hh*.75)]
                    # Two thin metal surfaces at the optical sides.
                    verts=[tuple(muzzle@Vector(v)) for v in (v0[0],v0[1],v1[1],v1[0])]
                    blade=mesh(trim_baffle,verts,[(0,1,2,3)])
                    blade.visible_glossy=False
                for side in (-1,1):
                    verts=[tuple(muzzle@Vector(v)) for v in ((-.062,side*.028,.015),(.062,side*.028,.015),(0.075,side*hh/2,ll),(-0.075,side*hh/2,ll))]
                    blade=mesh(trim_baffle,verts,[(0,1,2,3)]); blade.visible_glossy=False
                # Short diffuse shoulder: warm light immediately under opal
                # housing, not a separate detached second pool.
                jj=where(px-4,.74); pp=place(jj,.74,z-.025); tt=place(jt,1.0,z-.13)
                kicker=light(tuple(pp),power*0.08,(1,.84,.59),.145,tuple(tt),.068)
                kicker.data.spread=math.radians(112); kicker.visible_glossy=False; kicker.visible_camera=False; wall_washes.append(kicker)
            else:
                ww=light(tuple(place(i,off+.06,z-.105)),power*.22*(1+.075*sin(i*1.19)),(1,.83,.62),.245,tuple(place(i,off+1.15,z-.72)),.072)
                ww.data.spread=math.radians(92)
            ww.visible_glossy=False; ww.visible_camera=False; wall_washes.append(ww)
        elif z>8.0:
            ww=light(tuple(place(i,off-.025,z-.13)),power*.49,(1,.83,.60),.30,tuple(place(i,off+1.15,z-.45)),.26)
            ww.data.spread=math.radians(83); ww.visible_glossy=False; ww.visible_camera=False; wall_washes.append(ww)
        return o
    # ------------------------------------------------------------------ tier 1
    R1,R2,R3=5.04,7.90,10.14
    run(shell,[(.34,-.02),(-.03,-.02),(-.055,-.045),(-.055,-.085),(-.02,-.115),(0,-.145),(0,-.80),(-.03,-.83),(-.065,-.865),(-.07,-.915),(-.045,-.945),(.03,-.985),(.055,-1.05),(.03,-1.115),(-.03,-1.145),(-.06,-1.175),(-.06,-1.215),(-.01,-1.245),(.03,-1.27),(.03,-1.53),(-.005,-1.555),(-.045,-1.585),(-.05,-1.635),(-.01,-1.665),(.12,-1.70),(.3,-1.74),(2.7,-1.74),(2.7,-1.60),(.34,-1.60)],R1)
    plush=material('Rail plush',(.085,.006,.008),.7)
    run(plush,[(.30,-.02),(-.045,-.02),(-.058,.0),(-.05,.028),(-.01,.040),(.27,.040)],R1)
    for d,z,r in ((-.058,-.065,.013),(-.066,-.892,.015),(.052,-1.05,.012),(-.062,-1.195,.014),(-.05,-1.61,.013)): bead(leafgold,d,z,r,R1)
    def panels(z0,top,bottom,edges):
        idx=[where(e) for e in edges]
        idx=list(range(max(0,idx[0]-56),idx[0]-10,28))+idx; last=idx[-1]; idx+=list(range(last+13,NS-1,13))
        for j,i in enumerate(idx):
            zc=(top+bottom)/2*near[i]; h=(top-bottom)*near[i]; put(stile_,facing(i,-.012,z0+zc,.26,h)); 
            for u in (-.075,.075): put(unit_gold,facing(i,-.038,z0+zc,1,1)@Matrix.Translation((u,0,0))@Matrix.Diagonal((.012,.012,h*.78,1)))
            for dz in (-.36,0,.36): put(drop,facing(i,-.055,z0+zc+dz*h,1,1)@Matrix.Diagonal((.68,.50,.72,1)))
            if j+1<len(idx):
                k=(i+idx[j+1])//2; L=float(np.hypot(*(CURVE[idx[j+1]]-CURVE[i])))-.16
                count=2 if L>2.9 else 1
                for c_ in range(count):
                    kk=k if count==1 else int(i+(idx[j+1]-i)*(.27+.46*c_)); put(carvings[(j+c_)%3],facing(kk,.008+.008*math.sin(j*1.71),z0+(top+bottom)/2*near[kk],L/count*(.985 if count==2 else 1),h*(.97+.025*math.sin(j*2.1))))
    cols=[26,170,265,340,400,450,500,531,566,601,634,668,700,738,786,838,896,959,1022]
    panels(R1,-.165,-.785,cols)
    run_len=S[1]; at=0.; bracket=keep_data(side_profile(leafgold,0,[(.02,.11),(-.05,.115),(-.085,.085),(-.075,.045),(-.045,.03),(-.04,-.01),(-.055,-.045),(-.045,-.08),(-.01,-.095),(.02,-.09)],.11,.008)); blockdata=keep_data(box(shell,0,0,0,.29,.10,.17,.02)); reed=keep_data(box(shell,0,0,0,.045,.035,.055,.012))
    while at<LEN:
        i=int(at/run_len); z=R1-1.40*near[i]; put(blockdata,facing(i,-.005,z,1,near[i])); put(bracket,facing(int((at+.26)/run_len),.0,z,1,near[i])); at+=.52
    at=0.
    while at<LEN: i=int(at/run_len); put(reed,facing(i,-.055,R1-1.235*near[i],1,1)); at+=.085
    for px in (60,130,190,247,300,352,395,423,450,473,497,515,535,561,588,617,646,676,707,740,774,810,849,888,931,978,1024): lamp_at(where(px,.22),.22,R1-1.86*near[where(px,.22)],26)
    # back wall of the boxes, doors and plaques
    quiet_box=material('Box door stile',(.20,.145,.095),.7); quiet_=keep_data(box(material('Box stile',(.40,.285,.18),.7),0,0,0,1,1,1))
    run(pale,[(2.15,-.2),(2.15,1.85)],R1,False,False); run(shell,[(2.15,1.36),(2.06,1.36),(2.02,1.44),(2.06,1.52),(2.15,1.52)],R1,False,False); run(shell,[(2.15,.28),(2.10,.28),(2.10,.34),(2.15,.34)],R1,False,False)
    for px,wpx in ((83,33),(176,32),(252,25),(316,20),(370,18),(424,16),(528,16),(570,16)):
        i=where(px,2.1); d=column_of(*(CURVE[i]+OUT[i]*2.1))[1]; w=max(.72,min(1.0,wpx*d/FOCAL)); 
        put(unit,facing(i,2.12,R1+.62)@Matrix.Diagonal((w+.22,.10,1.86,1))); o=put(keep_data(box(dusk,0,0,0,w,.10,1.72)),facing(i,2.08,R1+.60)); put(keep_data(box(quiet_box,-w*.02,-.02,-.02,.05,.11,1.72)),facing(i,2.06,R1+.60)); put(keep_data(box(netting,-w*.27,-.02,-.10,w*.26,.11,1.15)),facing(i,2.06,R1+.60)); put(keep_data(box(netting,w*.24,-.02,-.16,w*.20,.11,1.0)),facing(i,2.06,R1+.60))
        for side in (-1,1):
            jamb=keep_data(box(shell,0,0,0,.082,.12,1.77,.014))
            put(jamb,facing(i,2.015,R1+.6)@Matrix.Translation((side*(w*.50+.035),0,0)))
            foot=keep_data(box(shell,0,0,0,.125,.14,.13,.015))
            put(foot,facing(i,1.995,R1-.265)@Matrix.Translation((side*(w*.50+.035),0,0)))
        for z_,hh_,dep_ in ((1.51,.10,.16),(1.59,.032,.19)):
            put(keep_data(box(shell,0,0,0,w+.23,dep_,hh_,.012)),facing(i,2.03,R1+z_))
        # Recessed door bottom panel and brass central hardware.
        for dx in (-w*.25,w*.25):
            panel_=keep_data(box(quiet_box,0,0,0,w*.35,.055,.51,.010))
            put(panel_,facing(i,1.99,R1+.31)@Matrix.Translation((dx,0,0)))
            knob_=keep_data(ball(leafgold,0,0,0,.022,(1,.54,1)))
            put(knob_,facing(i,1.94,R1+.63)@Matrix.Translation((dx*.55,0,0)))
    for px in (207,277,338,388,435,478,504,543,585,628,672,719,771,826,887,954,974): put(plaque_,facing(where(px,2.05),2.08,6.33))
    for i in range(30,NS,9): put(quiet_,facing(i,2.14,R1+.80)@Matrix.Diagonal((.10,.05,1.5,1)))
    # Pilaster relief and warm corridor light between box bays.
    for n_,px_ in enumerate((615,660,710,758,808,862,922,980,1038)):
        i_=where(px_,1.85); put(quiet_,facing(i_,1.93,R1+.65)@Matrix.Diagonal((.105,.17,1.45,1)))
        put(unit,facing(i_,1.92,R1+1.35)@Matrix.Diagonal((.17,.19,.10,1))); put(unit,facing(i_,1.92,R1-.035)@Matrix.Diagonal((.16,.18,.09,1)))
        h_=light(tuple(place(i_,1.55,R1+1.55)),2.4+(n_%3)*.8,(1,.86,.66),.46,tuple(place(i_,2.15,R1+.55)),.22); h_.data.spread=math.radians(75); h_.visible_glossy=False; h_.visible_camera=False; wall_washes.append(h_)

    chair=keep_data(prism(material('Box velvet',(.095,.010,.012),.72),(0,0,0),[(-.235,-.21),(.235,-.21),(.245,.17),(.20,.21),(-.20,.21),(-.245,.17)],.075,.02)); chair.transform(Matrix.Rotation(pi/2,4,'X'))
    at=0.
    while at<LEN:
        n=dice.randint(2,5)
        for k in range(n): put(chair,facing(int(at/run_len),.36+dice.uniform(-.04,.05),R1+.045+dice.uniform(-.03,.05))@Matrix.Rotation(dice.uniform(-.12,.12),4,'Z')); at+=.53
        at+=dice.choice((.15,.3,.7))
    # ------------------------------------------------------------------ tier 2
    run(shell,[(.34,-.02),(-.03,-.02),(-.05,-.045),(-.05,-.085),(-.015,-.12),(0,-.15),(0,-.665),(-.03,-.69),(-.06,-.72),(-.06,-.765),(-.02,-.80),(.06,-.835),(.2,-.90),(.55,-.93),(.6,-1.0),(1.4,-1.02),(1.45,-1.10),(2.5,-1.12),(2.5,-.4),(.34,-.5)],R2)
    run(plush,[(.30,-.02),(-.04,-.02),(-.052,.0),(-.045,.035),(0,.075),(.27,.075)],R2)
    for d,z,r in ((-.053,-.065,.012),(-.06,-.745,.015),(.12,-.875,.013),(.58,-.965,.013),(1.42,-1.07,.013)): bead(leafgold,d,z,r,R2)
    panels(R2,-.165,-.65,[170,308,362,410,455,500,531,566,601,634,668,700,738,786,838,896,959,1022])
    for px in (170,275,337,388,441,475,505,540,577,617,660,707,755,806,865,927,995): lamp_at(where(px,.35),.35,R2-1.14*near[where(px,.35)],17,.95)
    run(ochre,[(2.5,-.2),(2.5,2.1)],R2,False,False)
    niche=keep_data(box(material('Lit niche',(.50,.40,.26),.7,glow=.05),0,0,0,.78,.06,1.06,.01)); post=keep_data(lathe(shell,(0,0,0),[(-.9,.13),(-.82,.13),(-.80,.10),(.78,.09),(.82,.13),(.92,.15)],20))
    for px in (455,508,560,608,650,698,751,803,862,928,1000,1075):
        i=where(px,2.45); put(unit,facing(i,2.47,R2+.72)@Matrix.Diagonal((.94,.05,1.24,1))); put(niche,facing(i,2.42,R2+.70)); lamp_at(i,2.2,R2+1.36,4,.5)
    capital=keep_data(lathe(shell,(0,0,0),[(-.12,.12),(-.09,.13),(-.06,.18),(-.03,.18),(.00,.135),(.03,.18),(.07,.20),(.10,.20)],32))
    plinth_=keep_data(lathe(shell,(0,0,0),[(-.09,.16),(-.05,.19),(-.02,.19),(.01,.145),(.06,.13)],32))
    for px in (480,535,584,630,676,724,777,833,896,963):
        ip=where(px,1.7)
        put(post,facing(ip,1.7,R2+.75)); put(capital,facing(ip,1.695,R2+1.58)); put(plinth_,facing(ip,1.695,R2-.085))
        put(plaque_,facing(where(px+9,2.4),2.42,R2+.78))
    # ------------------------------------------------------------------ tier 3
    run(shell,[(.3,0),(-.03,0),(-.05,-.03),(-.05,-.07),(.06,-.09),(.065,-.40),(-.03,-.42),(-.06,-.45),(-.06,-.55),(-.02,-.60),(.10,-.66),(.18,-.80),(.30,-.86),(.34,-.80),(.3,.2)],R3); run(material('Soffit',(.20,.13,.07),.7),[(.30,-.85),(2.7,-.90),(2.7,-.8),(.3,-.8)],R3); run(wine,[(.035,-.09),(.035,-.41),(.055,-.41),(.055,-.09)],R3); bead(leafgold,-.062,-.50,.018,R3); bead(leafgold,.14,-.70,.016,R3)
    run(wine,[(.25,0),(-.03,0),(-.03,.05),(.25,.05)],R3)
    at=0.
    while at<LEN: put(unit,facing(int(at/run_len),.02,R3-.245)@Matrix.Diagonal((.075,.07,.31,1))); at+=.155
    for px in (468,490,510,528,548,568,588,609,631,653,677,700,725,750,775,803,830,860,893,927,965,1005): lamp_at(where(px,.45),.45,R3-1.03*near[where(px,.45)],9,.85)
    run(ochre,[(2.6,0),(2.6,3.6),(-2,4.2)],R3,False,False)
    # -------------------------------------------------------------- parterre wall
    door_i=where(450,1.0)
    run(tan_,[(1.0,-1.2),(1.0,3.6)],0,False,False,b=where(545,1.0)); run(material('Parterre buff',(.27,.175,.085),.75),[(2.0,-1.2),(2.0,3.6)],0,False,False,a=where(530,2.0))
    band=material('Dado band',(.30,.18,.085),.6)
    for z,h,t_ in ((1.44,.20,.025),(1.64,.035,.04)): run(band,[(1.0,z),(1.0-t_,z),(1.0-t_,z+h),(1.0,z+h)],0,False,False,b=where(545,1.0))
    run(shell,[(2.0,2.05),(1.97,2.05),(1.97,2.09),(2.0,2.09)],0,False,False,a=where(530,2.0),b=where(740,2.0)); run(leafgold,[(1.45+.016*cos(t),2.33+.016*sin(t)) for t in np.linspace(0,2*pi,9)[:-1]],0,a=where(850,1.45))
    def fit(m,i,off,u,z,w,d,h): put(keep_data(box(m,0,0,0,w,d,h,.012)),facing(i,off,z)@Matrix.Translation((u,0,0)))
    wood_=material('Door case',(.27,.15,.055),.5); fit(wood_,door_i,.95,0,1.25,2.05,.12,2.9); fit(wood_,door_i,.90,0,1.2,1.72,.12,2.62); fit(mahog,door_i,.86,0,1.15,1.48,.12,2.45)
    for u in (-.36,.36): fit(leafgold,door_i,.80,u,1.45,.50,.02,1.1); fit(mahog,door_i,.79,u,1.45,.44,.03,1.04)
    fit(red_exit,door_i,.78,.05,1.90,.30,.05,.16)
    column=keep_data(lathe(material('Column cream',(.32,.235,.135),.55),(0,0,0),[(-1.6,.22),(-1.5,.22),(-1.48,.17),(1.38,.150),(1.41,.180),(1.45,.165),(1.52,.235),(1.60,.265),(1.80,.27)],36))
    for px in (633,729,838): put(column,facing(where(px,1.2),1.2,1.72))
    def drapes(p0,p1,off):
        a,b=where(p0,off),where(p1,off); n=(b-a)*9; top=[]; 
        for k in range(n+1):
            t=a+(b-a)*k/n; i=min(NS-2,int(t)); f=t-i; w=CURVE[i]*(1-f)+CURVE[i+1]*f+OUT[i]*(off+.050*sin(k*.29+.38*sin(k*.059))+.020*sin(k*.57+.25*sin(k*.101))); top.append(w)
        smooth_by_angle(mesh(drape_,[(*w,z) for w in top for z in (.3,3.45)],[(2*k,2*k+2,2*k+3,2*k+1) for k in range(n)]),2)
    drapes(744,797,1.75); drapes(846,1090,1.6); drapes(1100,1500,1.6) if where(1400,1.6)>where(1100,1.6)+4 else None
    j=where(816,1.8); fit(material('Side door',(.34,.245,.15),.55),j,1.85,0,1.9,1.5,.1,2.5); fit(plaque,j,1.79,0,1.9,.02,.02,2.3); fit(red_exit,j,1.7,0,3.22,.42,.05,.14)
    # ------------------------------------------------------------------- stalls
    tops=[321,312,303.2,295.2,287,279,271.8,265.2,259.8,255,250.5,246.2,242.6,239,235.6,232.6,229.6,226.3,222.5,218.7,215.2,212,209,206,203,200.2]
    ROW0,PITCH=5.62,.822; wx=.7966+.6046*(860-512)/FOCAL; rowx=[ROW0+PITCH*i for i in range(26)]; rowz=[camera_at.z-(t-HORIZON)*((x-camera_at.x)/wx)/FOCAL for t,x in zip(tops,rowx)]
    slope=lambda x: float(np.interp(x,rowx,rowz))
    backs=[]
    cap=material('Seat cap',(.097,.019,.014),.40)
    def seat_mesh():
        start=len(s.objects)
        P=np.zeros((13,17,3)); u=np.linspace(-1,1,17); v=np.linspace(0,1,13)
        for a_ in range(13):
            for b in range(17):
                r_=(1-abs(u[b])**7)*(1-(2*abs(v[a_]-.5))**7); P[a_,b]=(-.027-.020*u[b]**2-.028*r_**.5,.259*u[b]*(1-.035*v[a_]**9),-.43+.43*v[a_]-.011*u[b]**4)
        grid(velvet_,P,np.zeros((13,17,2)),True,False,True); Q=P.copy(); Q[...,0]-=.055; Q[...,1]*=.94; Q[...,2]=-.80+.40*v[:,None]; Q[...,2]-=.02*(1-u**2); grid(velvet_,Q,np.zeros((13,17,2)),True,False,True)
        box(wine,.005,0,-.222,.03,.518,.456,.012)
        stitch=material('Seat welt',(.051,.009,.010),.68)
        # Curve follows the actual raised seat-back mesh, not a rectangular overlay.
        outline=np.concatenate((P[0],P[1:,-1],P[-1,-2::-1],P[-2:0:-1,0]))
        cord(stitch,[(float(p[0]-.003),float(p[1]),float(p[2])) for p in outline],.0045,True)
        cord(cap,[(-.029-.011*(1-u*u),.252*u,.006-.008*u*u) for u in np.linspace(-1,1,29)],.0060); box(wine,-.05,0,-.60,.05,.515,.42,.015)
        for sy in (-1,1): box(mahog,-.17,sy*.268,-.30,.34,.050,.040,.012); box(wine,-.12,sy*.268,-.57,.20,.028,.5,.008)
        box(material('Seat plate',(.205,.129,.054),.37,.25),-.073,0,-.034,.004,.064,.020)
        bpy.context.view_layer.update(); parts=list(s.objects)[start:]; bm=__import__('bmesh').new(); mats=[]; 
        deps=bpy.context.evaluated_depsgraph_get()
        for o in parts:
            me=bpy.data.meshes.new_from_object(o.evaluated_get(deps)); me.transform(o.matrix_world); m=o.data.materials[0]
            if m not in mats: mats.append(m)
            for f in me.polygons: f.material_index=mats.index(m)
            bm.from_mesh(me)
        me=bpy.data.meshes.new('Stall seat'); bm.to_mesh(me); bm.free()
        for m in mats: me.materials.append(m)
        for o in parts: bpy.data.objects.remove(o)
        return me
    seats_start=len(s.objects); seat=seat_mesh(); floor_=material('Stalls carpet',(.13,.008,.008),.9); aisle=lambda x: 3.62+.036*(x-10.5); endpanel=material('Row end panel',(.37,.255,.167),.43)
    for j,(x0,z) in enumerate(zip(rowx,rowz)):
        for k in range(-36,32):
            mid=aisle(x0); y=-1.5+k*.568+.568*((j*(.31 if abs(-1.5+k*.568+1.5)>mid+1.5 else .47))%1)
            if abs(y-mid)<.80 or abs(y+3+mid)<.80: continue
            wing=max(0,abs(y+1.5)-(mid+1.5)-.5); x=x0-(y+1.5)**2/150-.34*wing
            near_=CURVE-np.array((x,y)); m_=int(np.argmin((near_**2).sum(1)))
            if float(-(near_[m_]@OUT[m_]))>.35: continue
            if x<5.35 : continue
            put(seat,Matrix.Translation((x,y,z+dice.uniform(-.004,.004)))@Matrix.Rotation((y+1.5)*.0133+(.33*math.copysign(1,y+1.5) if wing else 0)+dice.uniform(-.012,.012),4,'Z'))
        z0=z-.97; hi=rowz[min(25,j+1)]-.97
        box(floor_,x0+PITCH/2-.05,-1.5,z0-.5,PITCH+.002,40,1.0)
        for sg in (1,-1):
            rail_y=-1.5+sg*(aisle(x0)+1.5+.60)
            # The upstand has a narrow timber frame and shallow inset insert.
            box(mahog,x0-.11,rail_y,z-.19,.31,.047,.41,.018)
            box(endpanel,x0-.113,rail_y-sg*.027,z-.19,.264,.014,.341,.020)
            rod(leafgold,(x0-.252,rail_y,z+.017),(x0+.033,rail_y,z+.017),.0095,12)
            # A short set of discreet step nosings follows the curved aisle.
            if j<25:
                bottom=rail_y-sg*.56
                box(floor_,x0+PITCH*.42,bottom,z0+.011,.036,1.02,.012,.003)
    seating=bpy.data.collections.new('Stall seating fill receivers')
    for ob in list(s.objects)[seats_start:]:
        if ob.type=='MESH' and ob.data==seat: seating.objects.link(ob)
    auditorium=bpy.data.collections.new('Visible hall grazing fill')
    for ob in list(s.objects)[auditorium_start:]:
        if ob.type=='MESH': auditorium.objects.link(ob)
    for w_ in wall_washes: w_.light_linking.receiver_collection=auditorium
    box_receivers=bpy.data.collections.new('Upper box recessed plaster receivers')
    for ob in list(s.objects)[auditorium_start:]:
        if ob.type=='MESH' and any(m and (m.name.startswith(('Box wall','Gallery ochre','Passage','Box door stile','Box stile','Lit niche','Carved gilding'))) for m in ob.data.materials):
            box_receivers.objects.link(ob)
    # -------------------------------------------------------------------- stage
    tones=[(.638,.400,.191),(.683,.430,.211),(.710,.450,.223),(.660,.413,.201),(.610,.377,.181),(.737,.468,.235)]
    maple=[]
    for c_ in tones:
        c_=tuple(c*k for c,k in zip(c_,(1.,1.05,1.25)))
        m=cabinet('Stage maple',c_,'X',.46); b=m.node_tree.nodes['Principled BSDF'].inputs; b['Coat Weight'].default_value=.055; b['Specular IOR Level'].default_value=.24
        # Streaks are subdued and the maple finish is matte rather than high-contrast cabinet veneer.
        ramp_=next(n for n in m.node_tree.nodes if n.bl_idname=='ShaderNodeValToRGB')
        for elem,fac in zip(ramp_.color_ramp.elements,(.67,1.33)): elem.color=(*(v*fac for v in c_),1)
        maple.append(m)
    dim=material('Upstage boards',(.48,.3885,.31875),.53,0,(2,45,7)); EDGE=5.05; far=lambda y: EDGE if y<9.9 else EDGE-(y-9.9)*1.02
    edge_y=-9.; TURN=math.radians(-2.1); start=len(s.objects)
    while edge_y<14.3:
        W_=dice.choice((.079,.084,.091)); y=edge_y+W_*.5; x=-7.2-dice.uniform(0,2.6); hi=(far(y)+math.sin(TURN)*y)/cos(TURN); seam=dice.choice((.00085,.0010,.0012,.00135,.00155)); lift_=dice.uniform(-.00013,.00013)
        while x<hi:
            L=dice.choice((.65,.85,1.05,1.35,1.62,1.93,2.40))*dice.uniform(.90,1.10); b=min(hi,x+L)
            if x<-1.85<b: b=-1.85
            if b-x>.03: box(dice.choice(maple) if x>=-1.86 else dim,(x+b)/2,y,-.012+lift_,b-x-.0010,W_-seam,.024,.00055)
            x=max(b,x+.01)
        edge_y+=W_
    bpy.context.view_layer.update()
    stage_floor=bpy.data.collections.new('Stage deck bounce receivers')
    for o in list(s.objects)[start:]:
        o.matrix_world=Matrix.Rotation(TURN,4,'Z')@o.matrix_world
        if o.type=='MESH': stage_floor.objects.link(o)
    gap_=prism(material('Deck gap',(.030,.025,.020),.9),(0,0,-.12),[(-9,-9),(EDGE,-9),(EDGE,9.9),(.6,14.3),(-9,14.3)],.19); stage_floor.objects.link(gap_)
    box(shell,EDGE+.015,0,-.50,.03,20,.94)
    # Proscenium pier at the left edge of the frame
    base=deep(-23,285,10.45); turn_=Matrix.Translation((base.x,base.y,0))@Matrix.Rotation(-.20,4,'Z')
    def pier(m,x,y_,z,w,d,h,b=.01): put(keep_data(box(m,0,0,0,w,d,h,b)),turn_@Matrix.Translation((x,y_,z)))
    ivory_=material('Pier ivory',(.54,.385,.264),.65); pier(ivory_,0,0,.36,1.86,.9,.98); pier(ivory_,0,-.03,.83,1.92,.96,.07); pier(leafgold,0,0,.99,1.62,.8,.22); pier(leafgold,0,0,1.33,1.40,.74,.42); pier(ivory_,0,0,1.60,1.50,.8,.07); pier(ivory_,0,0,5.6,1.22,.6,8)
    for k in range(9): pier(leafgold if k%2 else ivory_,-.56+.14*k,-.32,5.6,.055 if k%2 else .085,.05,8)
    for k in range(18): pier(shell,-.70+.0825*k,-.40,1.33,.045,.06,.36)
    # Filleted step, two bead rolls and a sculpted base shoulder.
    for z,w,d,hh in ((.076,1.94,.960,.068),(.139,1.88,.94,.043),(.202,1.83,.91,.032),(.775,1.88,.94,.038),(.849,1.78,.90,.062),(.912,1.70,.86,.041)):
        pier(ivory_,0,-.036,z,w,d,hh,.024)
    for z,w,d,hh in ((.955,1.63,.825,.039),(1.065,1.50,.77,.043),(1.142,1.46,.75,.025)):
        pier(leafgold,0,-.034,z,w,d,hh,.016)
    # -------------------------------------------- stage shell, seen in the lacquer
    shellwall=material('Stage shell',(.50,.37,.24),.7); box(shellwall,-7.4,2,4.5,.2,30,9); box(material('Shell dado',(.66,.52,.41),.6),-7.27,2,.62,.08,30,1.24); box(shellwall,-1,2,9.2,13,30,.2)
    for k in range(9): box(shell,-7.25,-9+k*2.6,4.2,.16,.34,8.4,.02)
    for z in (.25,1.2,1.32,5.2): box(shell,-7.25,2,z,.14,30,.08,.01)
    box(shellwall,-1,-10.5,4.5,14,.2,9)
    # Recessed ivory portals and a stepped chair rail opposite the stage.
    shell_start=len(s.objects)
    reveal=material('Portal recess',(.145,.105,.082),.55)
    plaster=material('Limestone',(.34,.287,.237),.7)
    casing=material('Pearl casing',(.40,.34,.265),.64)
    box(plaster,-7.05,2,3,.11,30,6)
    doorwood=material('Shelled oak',(.255,.20,.147),.61)
    lintel=material('Shell moulding',(.46,.401,.334),.58)
    box(plaster,-6.96,-5.3,1.9,.08,3.3,3.8,.018)
    box(lintel,-6.84,11.0,1.38,.11,1.15,2.50,.04)
    box(doorwood,-6.77,11.0,.9,.025,.83,1.56,.04)
    for cy,w,h_,type_ in ((-8.1,2.3,3.8,1),(-3.25,1.28,2.85,0),(2.1,2.52,3.24,2),(8.35,1.72,3.62,1),(14.7,2.0,3.45,0)):
        box(reveal,-6.953,cy,h_/2,.12,w,h_,.025)
        if type_==0:
            box(doorwood,-6.86,cy,h_*.49,.045,w-.18,h_-.20,.018)
            for zz,hh in ((h_*.24,.92),(h_*.70,1.16)):
                box(plaster,-6.827,cy,zz,.035,w-.44,hh,.030)
                box(doorwood,-6.806,cy,zz,.022,w-.59,hh-.14,.022)
        elif type_==1:
            half=(w-.25)*.5; spring=h_*.64; rise=max(.26,half*.80)
            arch=[(cy-half,.10)]+[(cy-half,spring)]+[(cy+half*cos(t),spring+rise*sin(t)) for t in np.linspace(pi,0,38)]+[(cy+half,.10)]
            mesh(casing,[(-6.875,y,z) for y,z in arch],[tuple(range(len(arch)))])
            cord(lintel,[(-6.845,y,z) for y,z in arch],.045)
            inner=[(cy-.80*half,.14),(cy-.80*half,spring)]+[(cy+.80*half*cos(t),spring+.77*rise*sin(t)) for t in np.linspace(pi,0,32)]+[(cy+.80*half,.14)]
            mesh(doorwood,[(-6.815,y,z) for y,z in inner],[tuple(range(len(inner)))])
        else:
            box(doorwood,-6.87,cy,h_*.49,.04,w-.19,h_-.30,.023)
            for dy in (-w*.31,w*.18): box(lintel,-6.823,cy+dy,h_*.66,.036,w*.34,h_*.40,.03)
            box(plaster,-6.818,cy,h_*.16,.04,w-.22,.33,.024)
        for side in (-1,1):
            box(lintel,-6.79,cy+side*(w/2+.033),h_*.5,.14,.103,h_+.16,.020)
            box(plaster,-6.77,cy+side*(w/2+.10),h_*.5,.09,.085,h_+.21,.010)
        box(lintel,-6.77,cy,h_+.07,.15,w+.30,.13,.022)
        box(plaster,-6.78,cy,h_+.17,.16,w+.42,.078,.014)
    for z,d,h_ in ((.14,.15,.065),(.27,.12,.036),(.85,.10,.064),(.92,.14,.021),(1.013,.08,.032),(3.98,.10,.085)):
        box(lintel,-6.96,2,z,d,30,h_,.009)
    panels=bpy.data.collections.new('Shell receivers')
    for part in list(s.objects)[shell_start:]: panels.objects.link(part); part.visible_diffuse=False; part.visible_shadow=False
    # -------------------------------------------------------------------- light
    def area(p,power,col,size,t,sy=None,gloss=True): o=light(p,power,col,size,t,sy); o.visible_glossy=gloss; o.visible_camera=False; return o
    original_key=area((-3.55,1.35,7.4),1430,(1,.865,.735),.65,(-.1,.9,0),None,False)
    original_fill=area((-3.4,1.15,7.5),525,(1,.97,.94),4.9,(-.1,.9,0),None,False)
    deck_excluded=bpy.data.collections.new('Stage lamps excluding deck'); deck_excluded.children.link(stage_floor)
    deck_excluded.collection_children[0].light_linking.link_state='EXCLUDE'
    for q_ in (original_key,original_fill): q_.light_linking.receiver_collection=deck_excluded
    # Joint inverse-light fit to the frozen piano and bench floor masks.
    # Genuine finite-size stage sources with distinctly positioned luminaires,
    # restricted to the existing complete deck collection. Shadow shapes are
    # computed by Cycles occlusion of the unchanged piano and bench.
    piano_deck_sources=(((-3.11, 0.19, 8.74), 860, (1.0, 0.9142857142857143, 0.728), 0.32, 0.32), ((3.796, -1.311, 8.487), 673.9, (0.95, 0.9333333333333332, 0.8), 0.3, 0.36), ((-2.91, 6.55, 8.9), 1250, (0.9, 0.9142857142857143, 0.8), 1.55, 1.55), ((-1.45, 0.85, 3.0), 72, (0.96, 0.9333333333333332, 0.8), 0.9, 1.08), ((-3.723, -2.382, 8.033), 340, (0.55, 0.7619047619047619, 0.8), 0.32, 0.37))
    for pos,power,color,sx,sy in piano_deck_sources:
        o=area(pos,power,color,sx,(0,.7,0),sy,False)
        o.light_linking.receiver_collection=stage_floor
    area((1.2,-3.4,7.6),135,(.94,.96,1),1.2,(.6,-1.0,0),None,False)
    wash=area((-4.4,2,1.7),850,(1,.90,.78),3.8,(-7.4,2,.75),11,False); wash.data.spread=math.radians(75); area((3.2,11.2,6.2),38,(1,.78,.55),1.5,(3.5,16.5,5.6),None,False); area((6,-1.5,12.2),120,(1,.74,.44),4,(21,-1.5,9.6),14,False)
    area((12,-1.5,13),330,(1,.72,.42),14,(13,-1.5,0),16,False); area((4.5,-1.5,9.6),95,(1,.72,.42),5,(20,-1.5,5.2),16,False); area((8,3,9),110,(1,.72,.42),4,(6,16,4.6),8,False)
    bounce=area((-4,7,2),1370,(1,.91,.82),5.2,(-7,5.8,1),14,False)
    bounce.light_linking.receiver_collection=panels
    portal=area((-4,12,1.7),665,(1,.93,.83),4.2,(-7,13.6,1.05),6.1,False)
    portal.light_linking.receiver_collection=panels; portal.data.spread=math.radians(78)
    frontportal=area((-4.4,.8,1.25),480,(1,.89,.76),4.0,(-7,1.4,.95),6.0,False)
    frontportal.light_linking.receiver_collection=panels; frontportal.data.spread=math.radians(67)
    hallfill=area((7,-1.8,8.4),360,(1,.85,.68),6.1,(20,-1.8,6.3),13,False)
    hallfill.light_linking.receiver_collection=auditorium
    upper_bounce=area((2.5,9.2,7.2),94,(1,.88,.70),5.2,(4.9,15.0,6.3),6.5,False)
    upper_bounce.light_linking.receiver_collection=box_receivers
    leftfill=area((2,8,4.0),210,(1,.88,.73),5.6,(4.2,15.0,2.45),6.0,False)
    leftfill.light_linking.receiver_collection=auditorium
    audience=area((6.0,-1.0,4.9),109,(1,.84,.69),4.8,(15,2,.15),8.2,True); audience.light_linking.receiver_collection=seating

    deck_spill_excluded=bpy.data.collections.new('Existing hall lamps excluding complete deck')
    deck_spill_excluded.children.link(stage_floor)
    deck_spill_excluded.collection_children[0].light_linking.link_state='EXCLUDE'
    for lamp in list(s.objects)[auditorium_start:]:
        if lamp.type=='LIGHT' and lamp.light_linking.receiver_collection is None:
            lamp.light_linking.receiver_collection=deck_spill_excluded
    return maple


def salon():
    """Drawing room traced from the photo. Built in room axes (y into the back
    wall, camera at the origin) and then turned around the fixed keyboard."""
    global camera_at
    dice=random.Random(17); F_,HOR,CX=656.2,268.7,247.5; EYE=Vector((0,0,1.51)); yaw=math.radians(-21.58)
    AH=Vector((sin(yaw),cos(yaw),0)); RT=Vector((cos(yaw),-sin(yaw),0)); UP=Vector((0,0,1))
    PLACE=Matrix.Rotation(math.radians(34.65),4,'Z')@Matrix.Translation((1.34,-6.15,0)); begin=len(s.objects)
    def ray(px,py): return AH+RT*((px-CX)/F_)+UP*((HOR-py)/F_)
    def on(px,py,axis,val): r=ray(px,py); return EYE+r*((val-EYE[axis])/r[axis])
    def flat(px,py,z=0.): return on(px,py,2,z)
    def back(px,py,y=8.156): return on(px,py,1,y)
    def slab(m,x0,x1,y0,y1,z0,z1,b=0): return box(m,(x0+x1)/2,(y0+y1)/2,(z0+z1)/2,x1-x0,y1-y0,z1-z0,b)
    def since(n): return list(s.objects)[n:]
    def move(n,M):
        bpy.context.view_layer.update()
        for o in since(n): o.matrix_world=M@o.matrix_world
    # ------------------------------------------------------------------ paints
    cream=material('Wall cream',(.58,.535,.465),.66,0,(14,14,14)); white=material('Reveal white',(.67,.625,.55),.64,0,(25,25,25)); recess=material('Bookcase lining',(.375,.315,.25),.68,0,(17,17,17))
    for paint in (cream,white,recess):
        nodes=paint.node_tree.nodes; bump=next(v for v in nodes if v.type=='BUMP'); ramp=next(v for v in nodes if v.type=='VALTORGB'); bump.inputs['Strength'].default_value=.075; bump.inputs['Distance'].default_value=.00022
        for e,k in zip(ramp.color_ramp.elements,(.94,1.06)): e.color=tuple(c*k for c in paint.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value[:3])+(1,)
        nodes['Principled BSDF'].inputs['Specular IOR Level'].default_value=.23
    steel=material('Black steel',(.012,.011,.010),.38,.3); bronze=material('Aged bronze',(.19,.120,.060),.34,.85); brass_=material('Antique brass',(.36,.235,.105),.32,.9)
    espresso=material('Espresso top',(.055,.035,.022),.28,0,(4,30,4),coat=.12); walnut_=material('Walnut frame',(.11,.055,.024),.35,0,(30,30,3))
    def woven(name,color,scale,bump_,mottle,rough=.9,sheen=.25):
        m=bpy.data.materials.new(name); m.use_nodes=True; n,link=m.node_tree.nodes,m.node_tree.links.new; b=n['Principled BSDF'].inputs
        co=n.new('ShaderNodeTexCoord').outputs['Object']; a=n.new('ShaderNodeTexNoise'); a.inputs['Scale'].default_value=scale; a.inputs['Detail'].default_value=4; a.inputs['Roughness'].default_value=.75; link(co,a.inputs[0])
        r=n.new('ShaderNodeMapRange'); r.inputs[1].default_value=.32; r.inputs[2].default_value=.68; r.inputs[3].default_value=1-mottle; r.inputs[4].default_value=1+mottle; link(a.outputs[0],r.inputs[0])
        v=n.new('ShaderNodeVectorMath'); v.operation='SCALE'; v.inputs[0].default_value=color; link(r.outputs[0],v.inputs['Scale']); link(v.outputs[0],b['Base Color'])
        w=n.new('ShaderNodeBump'); w.inputs['Strength'].default_value=bump_; w.inputs['Distance'].default_value=.0016; link(a.outputs[0],w.inputs['Height']); link(w.outputs[0],b['Normal'])
        b['Roughness'].default_value=rough; b['Sheen Weight'].default_value=sheen; b['Specular IOR Level'].default_value=.15
        if not any(t in name.lower() for t in ('linen','tweed','pillow','velvet','throw','weave','curtain')): return m
        sep=n.new('ShaderNodeSeparateXYZ'); link(co,sep.inputs[0]); strands=[]
        for axis in range(3):
            t=n.new('ShaderNodeMath'); t.operation='MULTIPLY'; t.inputs[1].default_value=2*pi*scale*.72; link(sep.outputs[axis],t.inputs[0]); sw=n.new('ShaderNodeMath'); sw.operation='SINE'; link(t.outputs[0],sw.inputs[0]); strands.append(sw.outputs[0])
        add_=n.new('ShaderNodeMath'); add_.operation='ADD'; link(strands[0],add_.inputs[0]); link(strands[1],add_.inputs[1]); warp=n.new('ShaderNodeMath'); warp.operation='ADD'; link(add_.outputs[0],warp.inputs[0]); link(strands[2],warp.inputs[1]); weave=n.new('ShaderNodeMath'); weave.operation='MULTIPLY_ADD'; link(warp.outputs[0],weave.inputs[0]); weave.inputs[1].default_value=.018; weave.inputs[2].default_value=1.0
        v2=n.new('ShaderNodeVectorMath'); v2.operation='SCALE'; link(v.outputs[0],v2.inputs[0]); link(weave.outputs[0],v2.inputs['Scale']); link(v2.outputs[0],b['Base Color'])
        pores=n.new('ShaderNodeBump'); pores.inputs['Strength'].default_value=.23*bump_; pores.inputs['Distance'].default_value=.00011; link(warp.outputs[0],pores.inputs['Height']); link(w.outputs[0],pores.inputs['Normal']); link(pores.outputs[0],b['Normal']); return m
    linen=woven('Cream linen',(.565,.504,.425),385,.48,.09,.87,.33); tweed=woven('Oat tweed',(.46,.405,.345),240,.9,.36); tweed2=woven('Oat pillow',(.43,.365,.295),260,.8,.30)
    olive=woven('Olive velvet',(.066,.063,.023),70,.25,.35,.7,.6); brown_=woven('Moss velvet',(.105,.085,.043),70,.25,.3,.7,.5); knit=woven('Olive throw',(.120,.120,.040),260,1.0,.35)
    nt=knit.node_tree; n=nt.nodes; lk=nt.links.new; b=n['Principled BSDF'].inputs; existing=b['Base Color'].links[0].from_socket; coords=n.new('ShaderNodeTexCoord'); split=n.new('ShaderNodeSeparateXYZ'); lk(coords.outputs['UV'],split.inputs[0]); bands=[]
    for axis in (0,1):
        m=n.new('ShaderNodeMath'); m.operation='MULTIPLY'; m.inputs[1].default_value=2*pi*13.5; lk(split.outputs[axis],m.inputs[0]); sn=n.new('ShaderNodeMath'); sn.operation='COSINE'; lk(m.outputs[0],sn.inputs[0]); mp=n.new('ShaderNodeMapRange'); mp.inputs[1].default_value=.68; mp.inputs[2].default_value=.98; mp.inputs[3].default_value=1.0; mp.inputs[4].default_value=.56 if axis==0 else .80; lk(sn.outputs[0],mp.inputs[0]); bands.append(mp.outputs[0])
    f=n.new('ShaderNodeMath'); f.operation='MULTIPLY'; lk(bands[0],f.inputs[0]); lk(bands[1],f.inputs[1]); v=n.new('ShaderNodeVectorMath'); v.operation='SCALE'; lk(existing,v.inputs[0]); lk(f.outputs[0],v.inputs['Scale']); lk(v.outputs[0],b['Base Color'])
    # ------------------------------------------------------------- soft shapes
    def soft(m,c,size,e=.24,seed=1,crown=(0,0),amount=.0055,welt=0,M=None,nu=84,nv=44):
        """Upholstered block: a superellipsoid with stuffing ripples and sewn welts."""
        def f(t,p): return np.sign(t)*abs(t)**p
        v=np.linspace(-pi/2,pi/2,nv)[:,None]; u=np.linspace(-pi,pi,nu,endpoint=False)[None]
        def shape(v,u):
            x=f(np.cos(v),e)*f(np.cos(u),e); y=f(np.cos(v),e)*f(np.sin(u),e); z=f(np.sin(v),e)*np.ones_like(x)
            z=z*(1+crown[0]*(1-x*x)*(1-y*y)); edge=np.clip((abs(x)+abs(y)-1.15)*2.3,0,1); wrinkle=(np.sin(10*u+seed)+.45*np.sin(17*u-2*seed))*np.exp(-((np.abs(np.sin(v))-.70)/.19)**2)*edge
            x=x*(1+.0065*wrinkle); y=y*(1+.0065*wrinkle); z=z-.0055*wrinkle
            if seed in (4,5):
                high=np.clip(z,0,1); y=y*(.89+.23*high**1.38); z=z-.092*np.clip(x,0,1)**3*high; x=x-.052*(1-high)*np.clip(x,0,1)**3+.018*high*np.exp(-((y-.10)/.65)**2)
                face=np.clip(x,0,1)**5; side=np.exp(-((abs(y)-.64)/.21)**2); crease=side*(np.exp(-((z+.24+.10*y)/.087)**2)+.52*np.exp(-((z-.37+.07*y)/.09)**2)); x=x-.033*face*crease
            if seed in (6,7):
                deep=np.exp(-((x+.48)/.38)**2)*np.exp(-((y+.12*(seed-6.5))/.7)**2); z=z-.155*deep*np.clip(z,0,1)**1.6
                face=np.clip(x,0,1)**4; edge1=np.exp(-((y-.74)/.14)**2); edge2=np.exp(-((y+.67)/.20)**2); crease=edge1*np.exp(-((z+.14+.27*y)/.095)**2)+edge2*np.exp(-((z-.12+.20*y)/.12)**2); x=x-.048*face*crease-.024*face*np.exp(-((y-.11*(seed-6.5))/.58)**2)*np.exp(-((z-.08)/.38)**2)
                lip=np.exp(-((z+.69)/.13)**2)*np.exp(-((y-.15*(seed-6.5))/.65)**2); x=x+.013*face*lip; z=z-.026*face*np.sin(3.7*y+seed)
            if seed in (9,10,11):
                face=np.clip(x,0,1)**3; upper=np.clip(z,0,1); lean=np.exp(-((y-.12*sin(seed))/ .55)**2)*np.exp(-((z-.02)/.65)**2); x=x-.064*face*lean; z=z-.072*upper*np.exp(-((y-.21*sin(seed*1.1))/.36)**2)+.026*upper*sin(seed)*y; y=y*(1+.045*(1-upper)*cos(seed))
            return np.stack((x*size[0]/2,y*size[1]/2,z*size[2]/2),-1)
        P=shape(v,u); P=P+np.array(c)*0; P*=1+ripple(P,9,amount*6,seed)[...,None]; T=Matrix.Translation(c)@(M or Matrix())
        o=grid(m,P,np.zeros((nv,nu,2)),False,True); o.matrix_world=T
        if seed in (4,5):
            t=np.linspace(0,2*pi,180,endpoint=False); yy=.90*np.sign(np.cos(t))*abs(np.cos(t))**.42; zz=.85*np.sign(np.sin(t))*abs(np.sin(t))**.42; vv=np.arcsin(np.sign(zz)*abs(zz)**(1/e)); uu=np.arcsin(np.clip(np.sign(yy)*(abs(yy)/np.cos(vv)**e)**(1/e),-.999,.999)); q=shape(vv,uu); q*=1+ripple(q,9,amount*6,seed)[...,None]; q[:,0]+=.0014; k=cord(m,[tuple(p) for p in q],.0022,True); k.matrix_world=T
        if welt:
            for sgn in (-1,1):
                w=np.full((1,220),sgn*math.asin(.80)); uu=np.linspace(-pi,pi,220,endpoint=False)[None]; q=shape(w,uu)[0]; q*=1+ripple(q,9,amount*6,seed)[...,None]; k=cord(m,[tuple(p*1.004) for p in q],welt,True); k.matrix_world=T
        return o
    def pillow(m,c,w,h,loft,facing,lean=.25,roll=0.,seed=3,welt=.0038):
        n=46; u=np.linspace(-1,1,n); U,V=np.meshgrid(u,u); e=np.clip((1-U**2)*(1-V**2),0,1)
        X=U*w/2*(1-.135*(1-V**2)*U**2)*(1+.03*U**6*V**6); Z=V*h/2*(1-.115*(1-U**2)*V**2)-.075*h*np.exp(-((U-.05)/.34)**2)*np.clip(V,0,1)**2.2
        D=loft*e**.46; q=np.stack((X,Z,0*X),-1); D=D*(1+ripple(q,14,.22,seed))+.006*np.sin(26*U+seed)*V**8*e**.2
        if 3<=seed<=7:
            shift=.16*sin(seed*1.77); tuck=np.exp(-((U-shift)/.30)**2)*np.exp(-((V+.64)/.24)**2); top=np.clip(V,0,1)**4*np.exp(-((U-shift)/.22)**2); D=D*(1-.17*tuck)+.006*e*np.sin(4.1*U+3.4*V+seed); Z=Z-.026*h*top
        d=Vector((*facing,0)).normalized(); xa=Vector((-d.y,d.x,0)); T=Matrix.Translation(c)@Matrix((( -xa.x,-d.x,0,0),(-xa.y,-d.y,0,0),(0,0,1,0),(0,0,0,1)))@Matrix.Rotation(-lean,4,'X')@Matrix.Rotation(roll,4,'Y')
        for sg in (-1,1): o=grid(m,np.stack((X,-sg*D*.5,Z),-1),np.zeros((n,n,2)),sg<0); o.matrix_world=T
        rim=[(X[0,i],0,Z[0,i]) for i in range(n)]+[(X[i,-1],0,Z[i,-1]) for i in range(1,n)]+[(X[-1,i],0,Z[-1,i]) for i in range(n-2,-1,-1)]+[(X[i,0],0,Z[i,0]) for i in range(n-2,0,-1)]
        k=cord(m,[tuple(map(float,p)) for p in rim],welt,True); k.matrix_world=T
    leafy=[material('Leaf '+str(i),c,.45) for i,c in enumerate([(.27,.295,.095),(.40,.41,.145),(.135,.155,.062),(.55,.54,.24)])]; twig=material('Twig',(.10,.07,.035),.7)
    def foliage(origin,spread,height,branches,leaves,size,seed,mats=(0,1,2,3),droop=.5,width_=.34,wander=.05):
        r=random.Random(seed); store={k:([],[]) for k in mats}
        for b in range(branches):
            a=r.uniform(0,2*pi); el=r.uniform(.35,1.45); L=height*r.uniform(.65,1.15); d=Vector((cos(a)*cos(el),sin(a)*cos(el),sin(el))); p=Vector(origin); pts=[tuple(p)]; steps=14
            for k in range(steps):
                d=(d+Vector((cos(a)*.05*spread/height,sin(a)*.05*spread/height,-droop*.055*(k/steps)))+Vector((r.gauss(0,wander),r.gauss(0,wander),r.gauss(0,wander*.8)))).normalized(); p=p+d*(L/steps); pts.append(tuple(p))
                if k<3: continue
                for _ in range(leaves):
                    q=(d*.7+Vector((r.gauss(0,.8),r.gauss(0,.8),r.gauss(.1,.6)))).normalized(); side=q.cross(Vector((r.gauss(0,1),r.gauss(0,1),r.gauss(0,1)))).normalized(); up=side.cross(q); S=size*r.uniform(.6,1.15); W=S*width_/2; o=p-d*(L/steps)*r.random()
                    v,f=store[r.choice(mats)]; i=len(v); v+=[tuple(o),tuple(o+q*S*.33+side*W+up*W*.35),tuple(o+q*S*.70+side*W*.8+up*W*.3),tuple(o+q*S-up*S*.05),tuple(o+q*S*.70-side*W*.8+up*W*.3),tuple(o+q*S*.33-side*W+up*W*.35),tuple(o+q*S*.5)]
                    f+=[(i,i+1,i+6),(i+1,i+2,i+6),(i+2,i+3,i+6),(i+3,i+4,i+6),(i+4,i+5,i+6),(i+5,i,i+6)]
            cord(twig,pts,.0016)
        for k,(v,f) in store.items():
            if v: o=mesh(leafy[k],v,f); [setattr(t,'use_smooth',True) for t in o.data.polygons]
    # ------------------------------------------------------------ window wall
    WX=-4.38; OPEN=[(1.54,2.45),(2.58,3.49),(3.62,4.53),(4.66,5.57),(5.70,6.60),(6.72,7.63)]; SPRING,SILL=2.94,.25; CEIL=4.15; OUTER=-4.56
    brick=material('Pale masonry',(.66,.625,.565),.85,0,(3,26,40)); bb=brick.node_tree.nodes['Principled BSDF'].inputs; bb['Emission Color'].default_value=(.80,.76,.68,1); bb['Emission Strength'].default_value=.15
    ramp=next(v for v in brick.node_tree.nodes if v.type=='VALTORGB'); ramp.color_ramp.elements[0].color=(.57,.535,.48,1); ramp.color_ramp.elements[1].color=(.71,.68,.62,1)
    def arch(y0,y1,inset=0.,n=65):
        c,R=(y0+y1)/2,(y1-y0)/2-inset; return [(c-R*cos(t),SPRING+R*sin(t)) for t in np.linspace(0,pi,n)]
    def wallpiece(m,x0,x1,pts,b=0): o=prism(m,(0,0,0),pts,x1-x0,b); o.matrix_world=Matrix.Translation(((x0+x1)/2,0,0))@Matrix(((0,0,1,0),(1,0,0,0),(0,1,0,0),(0,0,0,1))); return o
    edges=[-1.5]+[v for w in OPEN for v in w]+[8.6]
    for x0,x1,m in ((OUTER,WX,cream),(OUTER-.18,OUTER-.002,brick)):
        for i in range(0,len(edges),2): slab(m,x0,x1,edges[i],edges[i+1],0,CEIL)
        for y0,y1 in OPEN:
            slab(m,x0,x1,y0,y1,0,SILL)
            a=arch(y0,y1)
            for i in range(len(a)-1): wallpiece(m,x0,x1,[a[i],a[i+1],(a[i+1][0],CEIL),(a[i][0],CEIL)])
    for o in s.objects:
        if o.type=='MESH' and o.data.materials and o.data.materials[0]==brick: o.visible_shadow=False
    for y0,y1 in OPEN:
        # White plaster lining, moulded edge, steel frame and glazing bars
        path=[(y0,SILL)]+arch(y0,y1)+[(y1,SILL)]
        for i in range(len(path)-1):
            (a0,b0),(a1,b1)=path[i],path[i+1]; L=math.hypot(a1-a0,b1-b0)
            if L<1e-5: continue
            nx,nz=(b1-b0)/L*.012,-(a1-a0)/L*.012; wallpiece(white,OUTER+.02,WX+.004,[(a0,b0),(a1,b1),(a1+nx,b1+nz),(a0+nx,b0+nz)])
        for off,r_ in ((.030,.010),(.055,.007)): cord(cream,[(WX+.003,y0-off,SILL)]+[(WX+.003,(y0+y1)/2-((y1-y0)/2+off)*cos(t),SPRING+((y1-y0)/2+off)*sin(t)) for t in np.linspace(0,pi,40)]+[(WX+.003,y1+off,SILL)],r_)
        slab(white,OUTER,WX+.05,y0-.02,y1+.02,SILL-.03,SILL+.012,.004)
        inner=[(y0+.034,SILL+.05)]+arch(y0,y1,.034)+[(y1-.034,SILL+.05)]; outer_=[(y0+.004,SILL+.004)]+arch(y0,y1,.004)+[(y1-.004,SILL+.004)]
        for i in range(len(inner)-1): wallpiece(steel,OUTER-.034,OUTER+.034,[outer_[i],outer_[i+1],inner[i+1],inner[i]])
        slab(steel,OUTER-.045,OUTER+.045,y0+.02,y1-.02,SILL,SILL+.055); slab(steel,OUTER-.036,OUTER+.036,y0+.02,y1-.02,2.784,2.844,.003)
        c=(y0+y1)/2; gx=OUTER
        slab(steel,gx-.011,gx+.011,c-.0105,c+.0105,SILL,2.80)
        for z in (.70,1.17,1.68,2.19): slab(steel,gx-.011,gx+.011,y0+.03,y1-.03,z-.0105,z+.0105)
        cord(steel,[(gx,c-.165*cos(t),2.85+.165*sin(t)*1.25) for t in np.linspace(0,pi,24)],.008)
        for t in (pi/4,pi/2,3*pi/4): rod(steel,(gx,c-.165*cos(t),2.85+.206*sin(t)),(gx,c-.43*cos(t),2.94+.43*sin(t)-(0 if t!=pi/2 else .01)),.008,10)
    q=len(s.objects); x=OUTER-.42
    for y in np.arange(1.0,8.4,.305): slab(steel,x-.012,x+.012,y-.013,y+.013,.2,4.4)
    for z in np.arange(.45,4.4,.262): slab(steel,x-.012,x+.012,.9,8.4,z-.012,z+.012)
    for o in since(q): o.visible_camera=False; o.visible_glossy=False; o.visible_diffuse=False
    glazing=bpy.data.materials.new('Thin window glass'); glazing.use_nodes=True; nn=glazing.node_tree.nodes; nn.clear(); link=glazing.node_tree.links.new
    transparent=nn.new('ShaderNodeBsdfTransparent'); transparent.inputs[0].default_value=(.985,.993,1,1)
    gloss=nn.new('ShaderNodeBsdfGlossy'); gloss.inputs['Color'].default_value=(.96,.99,1,1); gloss.inputs['Roughness'].default_value=.035
    fres=nn.new('ShaderNodeFresnel'); fres.inputs[0].default_value=1.42; mix=nn.new('ShaderNodeMixShader'); fac=nn.new('ShaderNodeMath'); fac.operation='MULTIPLY'; fac.inputs[1].default_value=.095; link(fres.outputs[0],fac.inputs[0]); link(fac.outputs[0],mix.inputs[0]); link(transparent.outputs[0],mix.inputs[1]); link(gloss.outputs[0],mix.inputs[2]); link(mix.outputs[0],nn.new('ShaderNodeOutputMaterial').inputs[0])
    for y0,y1 in OPEN:
        outline=[(y0+.034,SILL+.05)]+arch(y0,y1,.034)+[(y1-.034,SILL+.05)]
        panel=mesh(glazing,[(OUTER+.008,y,z) for y,z in outline],[tuple(range(len(outline)))]); panel.visible_shadow=False; panel.visible_diffuse=False; panel.visible_glossy=False
    gasket=material('Window gasket',(.009,.010,.011),.52); trim=material('Window edge steel',(.021,.023,.022),.32,.55)
    for y0,y1 in OPEN:
        path=[(y0+.038,SILL+.055)]+arch(y0,y1,.038,66)+[(y1-.038,SILL+.055)]
        cord(gasket,[(OUTER+.035,y,z) for y,z in path],.0032); cord(trim,[(OUTER+.037,y,z) for y,z in path],.0012)
        # Project the inner edge as two narrow lips; do not alter shadow bars.
        for z in (2.788,2.839): slab(trim,OUTER+.035,OUTER+.037,y0+.045,y1-.045,z-.0012,z+.0012,.0005)
        slab(white,WX+.041,WX+.055,y0-.018,y1+.018,SILL-.032,SILL-.023,.0014)
    joint=material('Mortar',(.54,.505,.45),.92); q=len(s.objects)
    for y0,y1 in OPEN:
        for z in np.arange(SILL+.075,SPRING,.075): slab(joint,OUTER-.181,OUTER-.01,y1-.0011,y1+.0004,z,z+.0026)
    for o in since(q): o.visible_shadow=False; o.visible_diffuse=False
    # Garden: layered procedural leaves, lit from the sky
    g=bpy.data.materials.new('Garden'); g.use_nodes=True; n,link=g.node_tree.nodes,g.node_tree.links.new; co=n.new('ShaderNodeTexCoord').outputs['Object']
    def noise_(scale,detail,rough,stretch=(1,1,1)):
        m_=n.new('ShaderNodeVectorMath'); m_.operation='MULTIPLY'; m_.inputs[1].default_value=stretch; link(co,m_.inputs[0]); t=n.new('ShaderNodeTexNoise'); t.inputs['Scale'].default_value=scale; t.inputs['Detail'].default_value=detail; t.inputs['Roughness'].default_value=rough; link(m_.outputs[0],t.inputs[0]); return t.outputs[0]
    def calc(op,a,b,c=None):
        q=n.new('ShaderNodeMath'); q.operation=op
        for i,v in enumerate((a,b,c)):
            if v is None: continue
            if isinstance(v,(int,float)): q.inputs[i].default_value=v
            else: link(v,q.inputs[i])
        return q.outputs[0]
    sep=n.new('ShaderNodeSeparateXYZ'); link(co,sep.inputs[0]); mass=noise_(.50,5,.62,(1,.7,1.2)); leaf_=noise_(6.5,8,.80,(1,.62,1.5)); fine=noise_(30,4,.8,(1,.62,1.5))
    lum=calc('ADD',calc('MULTIPLY_ADD',leaf_,1.45,-.42),calc('MULTIPLY_ADD',fine,.35,-.17)); lum=calc('ADD',lum,calc('MULTIPLY_ADD',mass,.75,-.37)); lum=calc('ADD',lum,calc('MULTIPLY_ADD',sep.outputs['Z'],.105,.24))
    ramp=n.new('ShaderNodeValToRGB'); cr=ramp.color_ramp; cr.elements[0].position=.20; cr.elements[0].color=(.034,.040,.020,1); cr.elements[1].position=.92; cr.elements[1].color=(1.,1.,.90,1)
    for p,c in ((.34,(.095,.108,.050,1)),(.45,(.235,.25,.125,1)),(.56,(.48,.47,.27,1)),(.68,(.84,.83,.62,1))): e=cr.elements.new(p); e.color=c
    hue=noise_(1.1,4,.7); mixc=n.new('ShaderNodeMix'); mixc.data_type='RGBA'; mixc.blend_type='MULTIPLY'; mixc.inputs[0].default_value=1; tint=n.new('ShaderNodeValToRGB'); tint.color_ramp.elements[0].position=.38; tint.color_ramp.elements[0].color=(.86,1.,.88,1); tint.color_ramp.elements[1].position=.62; tint.color_ramp.elements[1].color=(1.22,1.08,.72,1); link(hue,tint.inputs[0]); link(ramp.outputs[0],mixc.inputs[6]); link(tint.outputs[0],mixc.inputs[7])
    link(lum,ramp.inputs[0]); em=n.new('ShaderNodeEmission'); em.inputs['Strength'].default_value=2.76; link(mixc.outputs[2],em.inputs[0]); link(em.outputs[0],n['Material Output'].inputs[0])
    sky=slab(g,-13.02,-13,-6,34,-1,12); sky.visible_shadow=False; sky.visible_diffuse=False; sky.visible_glossy=False
    grass=bpy.data.materials.new('Lawn'); grass.use_nodes=True; n,link=grass.node_tree.nodes,grass.node_tree.links.new; co=n.new('ShaderNodeTexCoord').outputs['Object']; shade_=noise_(.9,5,.65); ramp=n.new('ShaderNodeValToRGB'); ramp.color_ramp.elements[0].position=.40; ramp.color_ramp.elements[0].color=(.060,.080,.022,1); ramp.color_ramp.elements[1].position=.62; ramp.color_ramp.elements[1].color=(.40,.44,.17,1); link(shade_,ramp.inputs[0]); em=n.new('ShaderNodeEmission'); em.inputs['Strength'].default_value=1.7; link(ramp.outputs[0],em.inputs[0]); link(em.outputs[0],n['Material Output'].inputs[0])
    lawn=slab(grass,-13,OUTER-.2,-6,34,-.30,-.25); lawn.visible_shadow=False; lawn.visible_diffuse=False; lawn.visible_glossy=False
    # The original camera extends beyond the left edge of the photo. Build an actual
    # low garden understory here, rather than painting shapes on the lawn slab.
    # These camera-visible-only meshes preserve the established sunlight path.
    def understory():
        rng=np.random.RandomState(8112)
        def project(x,y):
            d=x*AH.x+y*AH.y
            return (CX+F_*(x*RT.x+y*RT.y)/d-229)/657.77778+.5
        def make_mesh(name,V,F,C,face_size):
            V=np.asarray(V,np.float32).reshape(-1,3); F=np.asarray(F,np.int32).reshape(-1,face_size); C=np.asarray(C,np.float32).reshape(-1,3)
            me=bpy.data.meshes.new(name); me.vertices.add(len(V)); me.vertices.foreach_set('co',V.ravel()); me.loops.add(F.size); me.loops.foreach_set('vertex_index',F.ravel()); me.polygons.add(len(F)); me.polygons.foreach_set('loop_start',np.arange(0,F.size,face_size,dtype=np.int32)); me.polygons.foreach_set('loop_total',np.full(len(F),face_size,np.int32)); me.update(calc_edges=True)
            at=me.color_attributes.new('Vegetation shade','FLOAT_COLOR','POINT'); at.data.foreach_set('color',np.c_[C,np.ones(len(C))].astype(np.float32).ravel())
            m=bpy.data.materials.new(name); m.use_nodes=True; n=m.node_tree.nodes; n.clear()
            e=n.new('ShaderNodeEmission'); e.inputs['Strength'].default_value=1.65
            c=n.new('ShaderNodeVertexColor'); c.layer_name='Vegetation shade'; l=m.node_tree.links.new; l(c.outputs[0],e.inputs[0]); l(e.outputs[0],n.new('ShaderNodeOutputMaterial').inputs[0]); me.materials.append(m)
            o=obj(name,me,(0,0,0)); o.visible_diffuse=False; o.visible_glossy=False; o.visible_shadow=False
        # A meadow consists of small colonies, not uniformly spaced blades. Sample
        # actual square-meter ground positions within the left pane field of view.
        N=150000; x=rng.uniform(-12.96,-4.77,N); y=rng.uniform(3.25,15.5,N)
        u=project(x,y); var=.35+.25*np.sin(2.82*x+1.4*y)+.21*np.sin(7.4*y-5.6*x)
        t=(u>-.055)&(u<.18)&(rng.rand(N)<np.clip(var,0,1))
        x=x[t];y=y[t];N=len(x)
        theta=rng.uniform(0,2*pi,N);h=rng.uniform(.022,.088,N)*(1+.43*np.clip(np.sin(3.1*x+2.2*y),0,1)); width=rng.uniform(.004,.011,N)
        lean=h*rng.uniform(.11,.66,N); d=np.c_[np.cos(theta),np.sin(theta),np.zeros(N)]; p=np.c_[x,y,np.full(N,-.244)]
        side=np.c_[-np.sin(theta),np.cos(theta),np.zeros(N)]*width[:,None]*.5
        mid=p+d*lean[:,None]*.28; mid[:,2]+=h*.62; tip=p+d*lean[:,None]; tip[:,2]+=h
        V=np.stack((p-side,p+side,mid+side*.68,mid-side*.68,tip),axis=1).reshape(-1,3); ids=np.arange(N)[:,None]*5
        F=(ids[:,None,:]+np.array([[0,1,2],[0,2,3],[3,2,4]])[None,:,:]).reshape(-1,3)
        sun=np.clip(.43+.19*np.sin(1.45*x-1.62*y)+.16*np.cos(theta-.45)+rng.normal(0,.16,N),0,1)
        c=np.array((.050,.079,.029))[None,:]+sun[:,None]*np.array((.244,.291,.110))
        C=(c[:,None,:]*np.array((.37,.40,.82,.85,1.15))[None,:,None]).reshape(-1,3)
        make_mesh('Bent meadow grass blades',V,F,C,3)
        # Taller irregular tussocks and local broadleaf groundcover establish
        # intermediate-depth silhouettes, with shaded roots and lit folded leaves.
        centers=np.array([(-6.15,5.78,.30,.24),(-7.45,6.55,.43,.32),(-8.47,7.58,.58,.38),(-9.35,9.83,.66,.42),(-10.47,10.9,.77,.46),(-12.05,11.9,.83,.50),(-6.8,7.8,.32,.22),(-10.9,9.35,.46,.31),(-8.0,8.55,.27,.24)])
        # Actual root/contact footprints: softly feathered and asymmetric,
        # displaced away from the exterior sun. Gradient masks live on the
        # ground mesh only; the existing interior shadow rig remains untouched.
        sv=[]; sf=[]; sa=[]
        for k,(cx,cy,rad,hi) in enumerate(centers):
            i=len(sv); sv.append((cx+.06,cy+.08,-.248)); sa.append(.68)
            for ring,alpha in ((.48,.53),(.86,.24),(1.27,0)):
                for j in range(20):
                    theta=2*pi*j/20; irr=1+.13*sin(3*theta+k)+.08*cos(7*theta-k)
                    sv.append((cx+.06+rad*ring*irr*cos(theta),cy+.08+rad*ring*irr*sin(theta)*.86,-.248)); sa.append(alpha)
            for j in range(20):
                nxt=(j+1)%20; sf.append((i,i+1+j,i+1+nxt))
                for ring in range(2):
                    a=i+1+ring*20+j; b=i+1+ring*20+nxt; sf.extend(((a,b,b+20),(a,b+20,a+20)))
        sm=bpy.data.materials.new('Understory root contact shade'); sm.use_nodes=True; n=sm.node_tree.nodes; n.clear(); l=sm.node_tree.links.new
        mm=n.new('ShaderNodeMixShader'); t=n.new('ShaderNodeBsdfTransparent'); e=n.new('ShaderNodeEmission'); e.inputs[0].default_value=(.045,.068,.023,1); e.inputs[1].default_value=1.65
        att=n.new('ShaderNodeVertexColor'); att.layer_name='Ground occlusion'; l(att.outputs['Alpha'],mm.inputs[0]); l(t.outputs[0],mm.inputs[1]); l(e.outputs[0],mm.inputs[2]); l(mm.outputs[0],n.new('ShaderNodeOutputMaterial').inputs[0])
        so=mesh(sm,sv,sf); attr=so.data.color_attributes.new('Ground occlusion','FLOAT_COLOR','POINT'); attr.data.foreach_set('color',np.c_[np.ones((len(sa),3)),sa].astype(np.float32).ravel()); so.visible_shadow=False; so.visible_diffuse=False;so.visible_glossy=False
        V=[];F=[]; C=[]
        for k,(cx,cy,rad,hi) in enumerate(centers):
            count=int(160+340*rad)
            for j in range(count):
                a=rng.uniform(0,2*pi); r=rad*rng.beta(1.5,2.5); h=.67*hi*rng.beta(1.7,1.9)*(1-.47*r/rad)
                root=np.array((cx+r*cos(a),cy+r*sin(a),-.239)); root[2]+=h*.20
                mid=root+np.array((cos(a)*h*.24,sin(a)*h*.24,h*.55)); tip=root+np.array((cos(a)*h*.69,sin(a)*h*.69,h))
                w=rng.uniform(.007,.025)*(1+.28*(k%2)); bb=np.array((-sin(a),cos(a),rng.uniform(-.14,.14)))*w
                i=len(V); V.extend((root, mid-bb,mid+bb,tip,mid+np.array((0,0,.004))))
                F.extend(((i,i+1,i+4),(i,i+4,i+2),(i+1,i+3,i+4),(i+2,i+4,i+3)))
                light=np.clip(.46+.22*cos(a-.4)+.25*h/hi+rng.normal(0,.15),0,1)
                col=np.array((.038,.071,.017))+light*np.array((.23,.30,.083))
                C.extend((col*.39,col*.75,col*.88,col*1.06,col*.94))
        make_mesh('Layered low folded understory leaves',V,F,C,3)
        # Stagger low broadleaf colonies at real foreground, middle and back
        # depth. Not simply more grass; each is a loose three-dimensional canopy.
        V=[];F=[];C=[]
        for k,(cx,cy,rad,hi) in enumerate(centers):
            if k in (0,6): continue
            # Unequal rounded mounds with lobed boughs and open margins.
            for j in range(15+int(rad*13)):
                a=j*2.399+rng.uniform(-.24,.24); br=rad*rng.uniform(.12,.90)
                origin=np.array((cx+br*cos(a),cy+br*sin(a),-.24+hi*(.21+.65*(1-br/rad)**.6)*rng.uniform(.62,1.2)))
                for q in range(14+int(rad*25)):
                    rr=rad*rng.uniform(.09,.26); ph=rng.uniform(0,2*pi); zz=rng.uniform(-.50,.60)
                    P=origin+np.array((rr*cos(ph),rr*sin(ph),rr*zz))
                    ang=rng.uniform(0,2*pi); aa=np.array((cos(ang),sin(ang),rng.uniform(-.60,.64))); aa/=np.linalg.norm(aa)
                    bb=np.cross(aa,np.array((0,0,1.))); bb/=np.linalg.norm(bb); cc=np.cross(aa,bb)
                    le=rng.uniform(.017,.052); wi=le*rng.uniform(.36,.68)
                    i=len(V); V.extend((P-aa*le,P-aa*.26*le+bb*wi,P+aa*.37*le+bb*.72*wi,P+aa*le,P+aa*.34*le-bb*.77*wi,P-aa*.28*le-bb*wi,P+cc*wi*.24))
                    F.extend((i+t,i+(t+1)%6,i+6) for t in range(6))
                    l=np.clip(.40+.32*(P[2]+.24)/hi+.19*cos(ang-.62)+rng.normal(0,.13),0,1)
                    col=np.array((.026,.050,.018))+l*np.array((.175,.255,.066))
                    C.extend((col*.69,col*.88,col,col*1.07,col*.81,col*.78,col*.93))
        make_mesh('Low broadleaf shrub colonies',V,F,C,3)

    understory()
    trunk=material('Bark',(.155,.123,.081),.88,0,(32,32,2)); trunk.node_tree.nodes['Principled BSDF'].inputs['Emission Color'].default_value=(.11,.087,.058,1); trunk.node_tree.nodes['Principled BSDF'].inputs['Emission Strength'].default_value=.27
    def trees(count,clusters,seed):
        """Tens of thousands of small folded leaves gathered into boughs, brighter where the sun catches them."""
        r=np.random.RandomState(seed); ax=np.array([-11.8,-10.4,-9.2,-10.6,-8.9,-9.6,-11.6,-8.2]); ay=np.array([5.0,8.9,13.6,15.9,17.6,10.7,20.4,24.0]); k0=r.choice(len(ax),clusters); cx=np.clip(ax[k0]+r.normal(0,1.05,clusters),-12.4,-7.6); cy=np.clip(ay[k0]+r.normal(0,1.20,clusters),3.5,25); cz=.1+6.6*r.beta(1.10,1.64,clusters); rad=r.uniform(.34,.93,clusters); hue=r.uniform(0,1,clusters); near_=(cx+12.4)/4.8
        k=r.choice(clusters,count,p=rad**2/np.sum(rad**2)); off=r.normal(size=(count,3))*np.array((.55,.62,.42)); C=np.stack((cx[k],cy[k],cz[k]),1)+off*rad[k][:,None]
        sunpatch=.14*np.sin(cy[k]*.96+cz[k]*1.03)+.09*np.sin(cx[k]*2.6-cz[k]*1.6); lit=np.clip(.44+.34*off[:,2]+.16*off[:,1]+r.normal(0,.16,count)+.14*(1-near_[k])+sunpatch,0,1); size=r.uniform(.010,.046,count)
        a=r.normal(size=(count,3)); a/=np.linalg.norm(a,axis=1)[:,None]; b=np.cross(a,r.normal(size=(count,3))); b/=np.linalg.norm(b,axis=1)[:,None]
        A,B=a*size[:,None],b*size[:,None]*.42; V=np.stack((C-A,C-A*.35+B,C+A*.35+B*.9,C+A*1.1,C+A*.35-B*.9,C-A*.35-B),1).reshape(-1,3); F=np.arange(count*6)
        me=bpy.data.meshes.new('Garden leaves'); me.vertices.add(len(V)); me.vertices.foreach_set('co',V.astype(np.float32).ravel()); me.loops.add(count*6); me.loops.foreach_set('vertex_index',F.ravel().astype(np.int32)); me.polygons.add(count); me.polygons.foreach_set('loop_start',np.arange(0,count*6,6,dtype=np.int32)); me.polygons.foreach_set('loop_total',np.full(count,6,np.int32)); me.update(calc_edges=True)
        stops=np.array([(.011,.024,.009),(.042,.077,.019),(.145,.239,.047),(.49,.57,.12),(.97,.95,.43)]); t=lit*4; n0=np.minimum(t.astype(int),3); col=stops[n0]*(1-(t-n0))[:,None]+stops[n0+1]*(t-n0)[:,None]; col*=np.where(hue[k]>.5,1.,0.)[:,None]*np.array((.14,.02,-.10))+1; haze=.26*(1-near_[k])[:,None]; col=col*(1-haze)+np.array((.75,.77,.61))*haze
        at=me.color_attributes.new('Leaf','FLOAT_COLOR','POINT'); at.data.foreach_set('color',np.repeat(np.c_[col,np.ones(count)],6,0).astype(np.float32).ravel())
        m=bpy.data.materials.new('Garden leaf'); m.use_nodes=True; nn=m.node_tree.nodes; e=nn.new('ShaderNodeEmission'); e.inputs['Strength'].default_value=1.58; w=nn.new('ShaderNodeVertexColor'); w.layer_name='Leaf'; m.node_tree.links.new(w.outputs[0],e.inputs[0]); m.node_tree.links.new(e.outputs[0],nn['Material Output'].inputs[0]); me.materials.append(m)
        o=obj('Garden leaves',me,(0,0,0)); o.visible_shadow=False; o.visible_diffuse=False; o.visible_glossy=False
    trees(420000,160,5)
    def near_tree(x,y,h,seed):
        r=random.Random(seed); start=len(s.objects); mat=material('Near bark',(.105,.090,.066),.88,0,(55,55,7)); mb=mat.node_tree.nodes['Principled BSDF'].inputs; mb['Emission Color'].default_value=(.090,.076,.052,1); mb['Emission Strength'].default_value=.15
        base=.030 if h<4.6 else .039
        def centre(t): return Vector((x-.18*t*t+.058*sin(pi*t),y+.14*t*t-.045*sin(2*pi*t),-.24+h*t))
        V=[]; F=[]; N=18; count=55
        for j in range(count):
            t=j/(count-1); C=centre(t); rad=base*(1-.77*t)**.86*(1+.25*np.exp(-t*20));
            for k in range(N):
                ang=2*pi*k/N; rr=rad*(1+.074*sin(3*ang+1.4*t)+.035*sin(7*ang-3*t)); V.append(tuple(C+Vector((rr*cos(ang),rr*sin(ang),0))))
        for j in range(count-1):
            for k in range(N): F.append((j*N+k,j*N+(k+1)%N,(j+1)*N+(k+1)%N,(j+1)*N+k))
        F.extend([tuple(range(N-1,-1,-1)),tuple(range((count-1)*N,count*N))]); trunk_=mesh(mat,V,F); [setattr(f,'use_smooth',True) for f in trunk_.data.polygons]
        tones=[(.055,.105,.025),(.13,.23,.048),(.28,.42,.082),(.54,.60,.14)]; materials=[]; storage=[]
        for c in tones:
            m=bpy.data.materials.new('Backlit foreground foliage');m.use_nodes=True;nn=m.node_tree.nodes;nn.clear();ee=nn.new('ShaderNodeEmission');ee.inputs[0].default_value=(*c,1);ee.inputs[1].default_value=1.45; m.node_tree.links.new(ee.outputs[0],nn.new('ShaderNodeOutputMaterial').inputs[0]);materials.append(m);storage.append(([],[]))
        for j in range(14):
            z=r.uniform(.43,.90); origin=centre(z); theta=j*2.399+r.uniform(-.28,.28); L=r.uniform(.40,.91); rise=r.uniform(.36,.66)*L; tip=origin+Vector((cos(theta)*L,sin(theta)*L,rise)); joint=origin.lerp(tip,.53)+Vector((.04*cos(theta+.5),.04*sin(theta+.5),-.05)); rod(mat,origin,joint,base*.29,9);rod(mat,joint,tip,base*.16,8)
            for k in range(4):
                v=joint.lerp(tip,(k+1)/5); phi=theta+r.uniform(-1,1); ell=r.uniform(.20,.43); end=v+Vector((cos(phi)*ell,sin(phi)*ell,ell*.52));rod(mat,v,end,base*.075,7)
                for q in range(41):
                    C=v.lerp(end,r.random())+Vector((r.gauss(0,.11),r.gauss(0,.12),r.gauss(0,.10))); aa=Vector((r.gauss(0,1),r.gauss(0,1),r.gauss(0,.8))).normalized(); bb=aa.cross(Vector((0,0,1))).normalized(); cc=aa.cross(bb); sz=r.uniform(.016,.044); ww=sz*r.uniform(.24,.49); idx=r.choices(range(4),weights=(1,3,4,2))[0]; V,F=storage[idx]; i=len(V);V.extend([tuple(C-aa*sz),tuple(C-aa*.34*sz+bb*ww),tuple(C+aa*.42*sz+bb*ww*.86),tuple(C+aa*sz),tuple(C+aa*.40*sz-bb*ww*.82),tuple(C-aa*.35*sz-bb*ww),tuple(C+cc*ww*.32)]);F.extend([(i+t,i+(t+1)%6,i+6) for t in range(6)])
        for m,(V,F) in zip(materials,storage): mesh(m,V,F)
        for o in since(start): o.visible_shadow=False; o.visible_glossy=False; o.visible_diffuse=False
    near_tree(-6.76,5.35,4.25,47); near_tree(-7.33,9.86,4.7,83); near_tree(-7.45,13.15,4.52,109)
    for y,x,r_ in ((13.6,-9.5,.035),(15.9,-10.4,.05),(17.6,-9.2,.03),(10.7,-9.6,.04),(8.9,-10.8,.045),(20.4,-10.2,.05)):
        dx,dy=dice.uniform(-.4,.4),dice.uniform(-.5,.5); br=random.Random(round(y*10)); points=[Vector((x,y,-.3)),Vector((x+.20*dx,y+.18*dy,1.7)),Vector((x+.70*dx,y+.74*dy,3.6)),Vector((x+dx,y+dy,6))]
        for j in range(3):
            o=rod(trunk,points[j],points[j+1],r_*(1-.20*j),10); o.visible_shadow=False; o.visible_diffuse=False; o.visible_glossy=False
        for j in range(5):
            p=points[1].lerp(points[3],br.uniform(.08,.80)); a=br.uniform(0,2*pi); L=br.uniform(.45,1.2); q=p+Vector((L*cos(a),L*sin(a),L*.65)); e=q+Vector((.55*L*cos(a+.55),.55*L*sin(a+.55),.48*L));
            for a_,b_,rad in ((p,q,r_*.31),(q,e,r_*.145)):
                o=rod(trunk,a_,b_,rad,8); o.visible_shadow=False; o.visible_diffuse=False; o.visible_glossy=False
    # ----------------------------------------------------------------- shell
    slab(cream,-4.9,1.9,-1.6,8.9,CEIL,CEIL+.2); slab(cream,1.7,1.9,-1.6,8.9,0,CEIL); slab(cream,-4.9,1.9,-1.8,-1.6,0,CEIL)
    oak=[cabinet('Oak board',c,'X',.36) for c in ((.215,.125,.062),(.25,.15,.078),(.19,.108,.052))]; y=-1.6
    while y<8.2:
        x=-4.4-dice.uniform(0,1.2)
        while x<1.8: L=dice.uniform(.8,1.9); slab(dice.choice(oak),x,x+L-.0012,y,y+.118,-.02,0,.0008); x+=L
        y+=.1195
    FACE=8.156; LINING=8.52
    upperpaint=cream.copy(); upperpaint.name='Upper greige panel'; N=upperpaint.node_tree.nodes; R=next(v for v in N if v.type=='VALTORGB');
    for e in R.color_ramp.elements: e.color=(e.color[0]*.72,e.color[1]*.72,e.color[2]*.75,1)
    N['Principled BSDF'].inputs['Specular IOR Level'].default_value=.18
    slab(cream,-4.5,1.8,LINING+.001,LINING+.2,0,CEIL)
    CASES=[(-4.27,-3.48),(-.91,-.20)]; TOPZ=3.52
    for x0,x1 in ((-4.4,-4.27),(-3.48,-3.29),(-1.146,-.91),(-.20,.06)):
        slab(upperpaint,x0,x1,FACE,LINING,.95,TOPZ,.003)
        if x1-x0>.15: slab(upperpaint,x0+.045,x1-.045,FACE-.010,FACE+.01,1.02,TOPZ-.06,.004)
    slab(cream,-4.4,1.75,FACE,LINING,TOPZ,CEIL)
    slab(upperpaint,.06,1.75,FACE+.05,LINING,.973,TOPZ); slab(upperpaint,-3.29,-1.146,FACE+.05,LINING,.973,TOPZ)
    def moulding(x0,x1,z0,z1,y,w=.028):
        prof=[(0,0),(-.014,.004),(-.018,.012),(-.010,.018),(-.007,.028),(0,.030)]
        for a,b in (((x0,z0),(x1,z0)),((x1,z0),(x1,z1)),((x1,z1),(x0,z1)),((x0,z1),(x0,z0))):
            d=Vector((b[0]-a[0],0,b[1]-a[1])); L=d.length; d/=L; nrm=Vector((-d.z,0,d.x)); vs=[]
            for end in (0,1):
                for dep,off in prof: q=Vector((a[0],y+dep,a[1]))+d*(L*end+(off if end==0 else -off))+nrm*off; vs.append(tuple(q))
            k=len(prof); mesh(cream,vs,[(i,(i+1)%k,k+(i+1)%k,k+i) for i in range(k)])
    moulding(-3.20,-1.235,1.06,3.44,FACE+.05); moulding(.16,1.6,1.06,3.44,FACE+.05)
    crown=[(0,3.70),(-.018,3.70),(-.022,3.735),(-.010,3.75),(-.010,3.90),(-.030,3.915),(-.045,3.95),(-.055,4.00),(-.095,4.06),(-.150,4.10),(-.165,4.15),(0,4.15)]
    side_profile(cream,-1.35,[(FACE+a,b) for a,b in crown],6.2,.001); side_profile(cream,-1.35,[(FACE+a*1.1,b-.16) for a,b in [(0,3.66),(-.02,3.665),(-.03,3.70),(0,3.72)]],6.2,.001)
    wallpiece_crown=[(a,b) for a,b in crown]
    o=side_profile(cream,0,[(-a,b) for a,b in crown],10,.001); o.matrix_world=Matrix.Translation((WX,3.4,0))@Matrix.Rotation(-pi/2,4,'Z')@Matrix.Rotation(0,4,'X')@o.matrix_basis
    # Bookcases
    LEVELS=[3.05,2.51,1.94,1.47]
    for x0,x1 in CASES:
        slab(recess,x0,x1,LINING-.012,LINING,.97,TOPZ);
        for x in (x0,x1):
            slab(cream,x-.017,x+.017,FACE-.024,FACE+.003,.985,TOPZ-.015,.0024)
            slab(cream,x-.009,x+.009,FACE-.030,FACE-.021,.993,TOPZ-.021,.0015)
        slab(cream,x0-.020,x1+.020,FACE-.025,FACE+.005,TOPZ-.033,TOPZ-.003,.0030)
        slab(cream,x0-.012,x1+.012,FACE-.030,FACE-.022,TOPZ-.014,TOPZ-.004,.0018)
        for x in (x0,x1): slab(recess,x-.004,x+.004,FACE+.03,LINING,.97,TOPZ)
        for z in LEVELS:
            slab(cream,x0,x1,FACE+.012,LINING-.01,z-.046,z,.003)
            slab(cream,x0-.001,x1+.001,FACE+.001,FACE+.020,z-.043,z-.005,.0024)
            slab(cream,x0+.004,x1-.004,FACE-.001,FACE+.012,z-.043,z-.038,.0014)
            slab(cream,x0+.004,x1-.004,FACE+.002,FACE+.014,z-.008,z-.003,.0010)
    # Counter and panelled doors
    CY=7.965; slab(cream,-4.38,1.7,CY-.035,FACE+.06,.930,.973,.006); slab(cream,-4.38,1.7,CY-.012,FACE,.905,.930,.004); slab(cream,-4.38,1.7,CY+.022,FACE+.2,.0,.905); slab(cream,-4.38,1.7,CY-.004,CY+.03,0,.125,.004)
    knob=material('Bronze knob',(.05,.035,.022),.35,.7)
    def door(x0,x1,pull):
        g_=.0025; z0,z1,w=.150,.890,.066; x0+=g_; x1-=g_
        for a,b,c,d in ((x0,x0+w,z0,z1),(x1-w,x1,z0,z1),(x0+w,x1-w,z0,z0+w),(x0+w,x1-w,z1-w,z1)): slab(cream,a,b,CY,CY+.022,c,d,.0018)
        slab(cream,x0+w-.004,x1-w+.004,CY+.012,CY+.02,z0+w-.004,z1-w+.004); moulding(x0+w,x1-w,z0+w,z1-w,CY+.012)
        if pull: q=x1-.030 if pull>0 else x0+.030; lathe(knob,(q,CY,.80),[(0,.006),(.012,.006),(.018,.013),(.026,.014),(.030,.008)],20).rotation_euler.x=pi/2
    stops=[-4.36,-3.83,-3.30,-2.777,-2.25,-1.72,-1.20]
    for i in range(6): door(stops[i],stops[i+1],1 if i%2==0 else -1)
    door(-.955,-.590,1); door(-.590,-.225,-1); door(-.14,.40,1); door(.40,.94,-1); door(.94,1.48,1)
    for x in (-1.075,-.182): slab(cream,x-.055,x+.055,CY-.012,CY+.02,.125,.905,.003)
    # ------------------------------------------------------- shelves dressed
    clay=[woven('Glazed clay '+str(i),c,34,.12,.085,.40,0.) for i,c in enumerate([(.50,.44,.355),(.36,.29,.21),(.20,.14,.09),(.58,.53,.45)])]
    covers=[material('Book cloth '+str(i),c,.7) for i,c in enumerate([(.34,.27,.19),(.50,.42,.32),(.075,.05,.035),(.17,.10,.06),(.42,.36,.28),(.10,.085,.06)])]; paper=material('Book paper',(.56,.48,.36),.8)
    VASES=dict(round_=[(0,.36),(.05,.52),(.25,.88),(.45,1.),(.65,.86),(.78,.52),(.84,.30),(.93,.27),(1,.36)],tall=[(0,.5),(.04,.6),(.3,.92),(.55,1.),(.74,.80),(.84,.42),(.93,.38),(1,.50)],jug=[(0,.55),(.06,.75),(.3,1.),(.5,.92),(.7,.52),(.82,.36),(.95,.36),(1,.44)],bowl=[(0,.4),(.1,.5),(.5,.85),(1,1.)])
    def vase(kind,x,y,z,h,r_,m):
        pts=np.array(VASES[kind],float); t=np.linspace(0,1,64); rad=np.interp(t,pts[:,0],pts[:,1]);
        for _ in range(5): rad[1:-1]=(rad[:-2]+2*rad[1:-1]+rad[2:])*.25
        profile=[(u*h,v*r_) for u,v in zip(t,rad)]; lip=rad[-1]*r_; inset=max(.0035,r_*.12)
        profile.extend([(h+.002,lip+.002),(h+.003,lip-.001),(h,lip-inset),(h*.94,max(.002,lip-inset-.001)),(h*.80,max(.002,lip-inset-.002)),(h*.09,.012),(h*.075,.001)])
        o=lathe(m,(x,y,z),profile,64,False); hoop(m,x,y,z+.007,min(rad[0],rad[min(3,len(rad)-1)])*r_,.0018)
        if kind=='jug' and int(abs(x)*100)%3!=0:
            pts=[(x+r_*(.61+.43*sin(t)),y-.006,z+h*(.56+.20*cos(t))) for t in np.linspace(0,pi,32)]; cord(m,pts,.040*h)
        return o
    def upright_books(x0,x1,z,h=.24):
        x=x0
        while x<x1-.012:
            w=dice.uniform(.018,.036); H=h*dice.uniform(.80,1.1); d=dice.uniform(.15,.19); m=dice.choice(covers); y=FACE+.07+dice.uniform(0,.03); slab(m,x,x+w-.001,y,y+d,z,z+H,.0024); slab(paper,x+.003,x+w-.004,y+.004,y+d-.003,z+.003,z+H+.0005)
            # Rounded raised spine, ornamental tooling and shoulders.
            slab(m,x+.001,x+w-.002,y-.0021,y+.003,z+.002,z+H-.002,.0014)
            bands=(.16,.36,.66,.85) if int(1000*x)%3==0 else (.14,.80)
            for k in bands: slab(bronze if int(1000*x)%2==0 else m,x+.004,x+w-.005,y-.0032,y-.0015,z+H*k-.0018,z+H*k+.0018,.0007)
            if int(1000*x)%3!=1:
                for k in (.47,.50,.53):slab(bronze,x+w*.24,x+w*.72,y-.0033,y-.0019,z+H*k,z+H*k+.0010,.0003)
            x+=w
    def stack(xc,z,n_,w=.27):
        for k in range(n_):
            h=dice.uniform(.028,.040); W=w*dice.uniform(.84,1.); a=dice.uniform(-.05,.05); m=dice.choice(covers[:2]+covers[4:5]+covers[3:4]); M=Matrix.Translation((xc+dice.uniform(-.012,.012),FACE+.165,z+h/2))@Matrix.Rotation(a,4,'Z'); q=len(s.objects)
            box(paper,0,0,0,W-.008,.185,h-.007); box(m,0,-.002,h/2-.002,W,.195,.004,.001); box(m,0,-.002,-h/2+.002,W,.195,.004,.001); box(m,0,-.098,0,W,.004,h,.001)
            for ll in (-.32,.32): box(bronze,ll*W,-.1004,0,.004,.0015,h*.68,.0003)
            for row in range(4): box(paper,0,.0928,-h*.29+row*h*.17,W-.011,.0008,.0006,.0001)
            move(q,M); z+=h
        return z
    def framed(x0,x1,z,h):
        q=len(s.objects); w=x1-x0
        for a,b,c,d in ((-w/2,-w/2+.022,0,h),(w/2-.022,w/2,0,h),(-w/2,w/2,0,.022),(-w/2,w/2,h-.022,h)): slab(brass_,a,b,-.012,.012,c,d,.003)
        slab(clay[3],-w/2+.015,w/2-.015,-.002,.004,.015,h-.015); slab(clay[2],-w*.22,w*.20,-.004,.0,h*.28,h*.55); slab(clay[1],-w*.10,w*.26,-.005,.0,h*.42,h*.70)
        edge=material('Frame edge',(.22,.14,.068),.36,.63)
        for v0,v1,z0,z1 in ((-w/2+.017,-w/2+.020,.018,h-.018),(w/2-.020,w/2-.017,.018,h-.018),(-w/2+.018,w/2-.018,.017,.020),(-w/2+.018,w/2-.018,h-.020,h-.017)):
            slab(edge,v0,v1,-.0135,-.0105,z0,z1,.0007)
        # Folded kickstand touching the shelf behind the picture.
        rod(espresso,(0,.013,h*.48),(0,.058,.004),.0032,8)
        move(q,Matrix.Translation(((x0+x1)/2,FACE+.22,z))@Matrix.Rotation(-.10,4,'X'))
    def X(px): return back(px,250,FACE+.15).x
    z=3.05; upright_books(X(185),X(200),z); q=stack(X(213.5),z,2); vase('round_',X(216),FACE+.16,q,.215,.098,clay[0])
    z=2.51; upright_books(X(187),X(196),z,.23); q=stack(X(205),z,3); vase('bowl',X(206),FACE+.16,q,.05,.06,clay[3]); vase('tall',X(220.5),FACE+.17,z,.235,.075,clay[0]); foliage((X(220.5),FACE+.17,z+.22),.13,.17,14,4,.05,5,(0,2))
    z=1.94; upright_books(X(184),X(193.5),z,.25); q=stack(X(204),z,2,.30); framed(X(203),X(218),q,.25); vase('jug',X(223),FACE+.14,z,.27,.068,clay[0])
    z=1.47; upright_books(X(188),X(197),z,.23); q=stack(X(213.5),z,3); vase('jug',X(215.5),FACE+.16,q,.17,.066,clay[3]); upright_books(X(226),X(228.6),z,.23)
    z=.973; vase('tall',X(193.5),FACE+.15,z,.215,.088,clay[1]); foliage((X(193.5),FACE+.15,z+.2),.18,.26,20,4,.065,8,(0,2)); upright_books(X(204),X(211.5),z,.24); q=stack(X(217),z,2,.24); vase('jug',X(220),FACE+.15,q,.25,.072,clay[3])
    z=3.05; q=stack(X(445),z,2,.29); vase('round_',X(446),FACE+.16,q,.17,.085,clay[2]); vase('tall',X(466),FACE+.15,z,.30,.092,clay[0]); upright_books(X(474),X(486),z,.24)
    z=2.51; upright_books(X(430),X(441),z,.22); q=stack(X(449),z,2,.26); vase('bowl',X(457),FACE+.15,q,.15,.075,clay[0]); foliage((X(457),FACE+.15,q+.12),.12,.16,16,4,.05,11,(0,2)); vase('jug',X(475),FACE+.16,z,.25,.062,clay[2]); foliage((X(475),FACE+.16,z+.24),.07,.14,7,3,.05,12,(2,))
    z=1.94; upright_books(X(428),X(441),z,.22); framed(X(448),X(473),z,.35); q=stack(X(456),z,1,.24); vase('round_',X(478),FACE+.12,z,.16,.066,clay[0]); foliage((X(478),FACE+.12,z+.14),.12,.19,18,4,.055,14,(0,2))
    z=1.47; framed(X(449),X(472),z,.33); q=stack(X(463),z,1,.28); vase('jug',X(478),FACE+.13,z,.24,.060,clay[0]); vase('round_',X(436),FACE+.13,z,.15,.075,clay[3])
    z=.973; q=stack(X(456),z,2,.27); vase('jug',X(459),FACE+.15,q,.20,.058,clay[1]); vase('round_',X(443),FACE+.15,z,.17,.07,clay[2]); vase('round_',X(479),FACE+.14,z,.18,.07,clay[1]); foliage((X(479),FACE+.14,z+.16),.14,.22,20,4,.06,15,(0,2))
    # --------------------------------------------------------- the painting
    def canvas():
        w,h=1.546,2.065; c=Cloth(w,h,1500,(196,172,150),77); r=c.r
        def Q(px,py): return ((px-268)/118*w,(py-129)/162*h)
        def patch(x0,y0,x1,y1,col,ragged=.0028):
            (a,b),(c_,d)=Q(x0,y0),Q(x1,y1); pts=[]
            for (p,q),(p2,q2) in (((a,b),(c_,b)),((c_,b),(c_,d)),((c_,d),(a,d)),((a,d),(a,b))):
                k=int(math.hypot(p2-p,q2-q)/.012)+2; pts+=[(p+(p2-p)*i/k+r.gauss(0,ragged),q+(q2-q)*i/k+r.gauss(0,ragged)) for i in range(k)]
            c.poly(pts,col)
        for a in [(268,129,298,171,(188,168,150)),(298,129,346,190,(206,190,174)),(346,129,387,188,(174,154,126)),(313,188,343,222,(202,184,170)),(268,170,274,202,(168,146,120)),(313,221,343,292,(150,142,126)),(268,257,300,292,(192,172,154)),(299,257,324,292,(208,192,176)),(342,187,387,209,(108,104,90)),(360,208,387,292,(172,150,120)),(342,208,361,292,(68,68,46)),(268,201,314,258,(62,59,46)),(273,170,293,203,(48,50,46)),(292,170,314,202,(180,156,124)),(268,232,273,258,(182,154,118))]: patch(*a)
        # Knife scrapes and dabs along the joins
        for k in range(330):
            x,y=r.choice([(313,r.uniform(171,290)),(343,r.uniform(188,290)),(361,r.uniform(208,290)),(r.uniform(268,314),201),(r.uniform(268,324),258),(r.uniform(342,386),208),(r.uniform(313,343),r.uniform(222,290)),(r.uniform(342,386),r.uniform(188,208))]); u,v=Q(x+r.gauss(0,.9),y+r.gauss(0,.9)); c.leaf((u,v),r.uniform(0,2*pi),r.uniform(.006,.030),r.uniform(.002,.007),r.uniform(-1,1),2,r.choice([(40,38,26),(150,138,114),(120,112,90),(188,166,142),(60,54,38)]),(150,138,112),(70,62,46),.0008)
        a=np.asarray(c.im,np.float32); H_,W__=a.shape[:2]; rs=np.random.RandomState(9)
        def sweep(nx_,ny_,amp): q=Image.fromarray(rs.normal(size=(ny_,nx_)).astype(np.float32)).resize((W__,H_),Image.Resampling.BICUBIC); return amp*np.asarray(q)
        tone=1+sweep(7,9,.050)+sweep(18,150,.020)+sweep(120,22,.020)+sweep(60,80,.016)+sweep(420,560,.012); scr=sweep(24,32,1.)+.6*sweep(200,14,1.)
        a=a*tone[...,None]; a=a*(1-.10*np.clip(scr-1.35,0,1)[...,None])+np.array((222,206,184),np.float32)*(.16*np.clip(-scr-1.45,0,1)[...,None]); c.im=Image.fromarray(np.clip(a,0,255).astype(np.uint8))
        from PIL import ImageDraw
        c.d=ImageDraw.Draw(c.im); arc=lambda pts: c.line([Q(*p) for p in pts],(84,68,50),.0072,.0058)
        def spline_(P):
            P=np.array(P,float); t=np.linspace(0,1,len(P)); tt=np.linspace(0,1,160); out=np.stack([np.interp(tt,t,P[:,k]) for k in (0,1)],1)
            for _ in range(120): out[1:-1]=(out[:-2]+2*out[1:-1]+out[2:])/4
            return [tuple(q) for q in out]
        arc(spline_([(376,149),(366,144),(352,142),(339,145),(328,151),(320,161),(317,173),(319,183),(325,191)])); arc(spline_([(337,148),(341,157),(342,170),(341,184),(338,200),(332,212),(324,222)]))
        return c.finish('Painted canvas',.7,0,(700,700),.15,.03,1,.2)
    x0,x1,z0,z1=-2.935,-1.389,1.235,3.30; art=canvas(); P=np.zeros((2,2,3)); U=np.zeros((2,2,2))
    for i in (0,1):
        for j in (0,1): P[i,j]=(x0+(x1-x0)*j,FACE-.012,z1-(z1-z0)*i); U[i,j]=(1.546*j,2.065*(1-i))
    grid(art,P,U,True,False,False); slab(material('Canvas edge',(.34,.27,.19),.8),x0,x1,FACE-.010,FACE+.05,z0,z1)
    floatwood=material('Float frame',(.10,.065,.035),.4,0,(30,3,30))
    for a,b,c,d in ((x0-.022,x0-.008,z0-.022,z1+.022),(x1+.008,x1+.022,z0-.022,z1+.022),(x0-.022,x1+.022,z0-.022,z0-.008),(x0-.022,x1+.022,z1+.008,z1+.022)): slab(floatwood,a,b,FACE-.034,FACE+.05,c,d,.001)
    # ------------------------------------------------------------------- rug
    def persian():
        W_,H_=4.2,5.22; sand,ink_,rust,moss,rose=(191,169,146),(99,84,73),(154,112,87),(132,126,110),(177,142,120); c=Cloth(W_,H_,560,sand,53); r=c.r
        def ring_(v0,v1,col):
            for pts in ([(v0,v0),(W_-v0,v0),(W_-v1,v1),(v1,v1)],[(v0,H_-v0),(W_-v0,H_-v0),(W_-v1,H_-v1),(v1,H_-v1)],[(v0,v0),(v0,H_-v0),(v1,H_-v1),(v1,v1)],[(W_-v0,v0),(W_-v0,H_-v0),(W_-v1,H_-v1),(W_-v1,v1)]): c.poly(pts,col)
        def bloom(p,R):
            k=r.random()
            if k<.45: c.flower(p,R,r.choice((rust,rose,ink_)),sand,ink_,3,7)
            elif k<.75:
                for q in np.arange(0,2*pi,pi/3): c.leaf(p,q+k*9,R*1.25,R*.34,.5,3,r.choice((ink_,moss,rust)),rose,ink_,.0012)
                c.disc(p,R*.24,rust)
            else: c.leaf(p,r.uniform(0,2*pi),R*2.1,R*.62,r.uniform(-1.2,1.2),4,r.choice((ink_,moss)),rose,ink_,.0014)
        for x,y in c.scatter(8200,.033):
            a=r.uniform(0,2*pi); st=c.spine((x,y),a,.066,r.uniform(-5,5),18); c.line(st,r.choice((moss,ink_,(140,122,98))),.0032,.002)
            for k in (5,9,13,17): c.leaf(st[k],a+r.uniform(-1.6,1.6),.019,.0062,.6,3,r.choice((ink_,moss,rust,ink_)),(150,126,100),ink_,.0008)
            bloom((x,y),r.uniform(.0065,.0135))
        ring_(0,.05,(120,92,70)); ring_(.05,.062,ink_); ring_(.062,.40,(190,164,134)); ring_(.062,.075,rust); ring_(.385,.40,ink_); ring_(.40,.43,sand); ring_(.43,.44,rust)
        for x,y in [q for q in c.scatter(5200,.034)]:
            if min(x,W_-x,y,H_-y)<.355 and min(x,W_-x,y,H_-y)>.10: bloom((x,y),r.uniform(.008,.017)); st=c.spine((x,y),r.uniform(0,6.28),.060,4.2,14); c.line(st,ink_,.0032,.002)
        c.soften(.0018,.012,1.,sand,.03,.10); return c.finish('Worn Persian wool',.95,.05,(200,200),.9,.10,1,.05)
    wool=persian(); X0,Y0=-3.45,2.33; nx,ny=60,74; P=np.zeros((ny,nx,3)); U=np.zeros((ny,nx,2))
    for i in range(ny):
        for j in range(nx): u,v=4.2*j/(nx-1),5.22*i/(ny-1); P[i,j]=(X0+u+.004*sin(v*4),Y0+v+.004*sin(u*3),.011+.0012*sin(6*u+4*v)); U[i,j]=(u,v)
    grid(wool,P,U).modifiers.new('Pile','SOLIDIFY').thickness=-.009
    # ------------------------------------------------------------------ sofa
    sofa_from=len(s.objects); BX,FX=-4.24,-3.46; Y0,Y1=4.86,7.30
    soft(linen,((BX+FX)/2,(Y0+Y1)/2,.215),(FX-BX-.03,Y1-Y0-.06,.185),.10,2)
    soft(linen,(BX+.075,(Y0+Y1)/2,.50),(.17,Y1-Y0-.17,.76),.16,3,welt=.004)
    for y,k in ((Y0+.10,4),(Y1-.10,5)): soft(linen,((BX+FX)/2+.005,y,.385),(FX-BX+.015,.185,.53),.315,k,(.05,.0),.012,welt=.0034,M=Matrix.Rotation(-.035,4,'Y'))
    mid=(Y0+Y1)/2; L=(Y1-Y0-.42)/2
    for i in (0,1): soft(linen,(FX-.315,Y0+.21+L*(i+.5),.392),(.68,L-.017,.185),.32,6+i,(.18,0),.014,welt=.0033)
    L=(Y1-Y0-.44)/3
    for i in range(3): soft(linen,(BX+.235,Y0+.22+L*(i+.5),.705),(.205,L+.004,.46*(1+.028*sin(i*1.75))),(.43+.025*i),9+i,(0,0),.014,welt=.0036,M=Matrix.Rotation(.17,4,'Y')@Matrix.Rotation(dice.uniform(-.03,.03),4,'X'))
    for x in (BX+.07,FX-.06):
        for y in (Y0+.07,Y1-.07): square_post(walnut_,x,y,[(0,.020,.020),(.13,.027,.027)])
    chalk=woven('Chalk weave',(.60,.52,.42),46,.6,.42)
    pillow(olive,(-3.83,5.33,.665),.43,.41,.165,(.86,-.50),.36,.06,3); pillow(brown_,(-3.80,5.78,.655),.41,.39,.155,(.93,-.36),.42,-.08,4); pillow(olive,(-3.94,6.36,.765),.40,.36,.13,(1,-.1),.2,.10,6); pillow(chalk,(-3.79,6.45,.685),.47,.44,.16,(.90,-.43),.34,.05,5); pillow(olive,(-3.80,6.96,.72),.47,.47,.17,(.84,-.54),.26,-.05,7)
    line=[(-4.00,.505),(-3.90,.503),(-3.75,.506),(-3.62,.505),(-3.52,.497),(-3.452,.470),(-3.425,.42),(-3.418,.34),(-3.415,.25),(-3.412,.16),(-3.408,.06)]; q=np.array(line); t=np.r_[0,np.cumsum(np.hypot(*np.diff(q,axis=0).T))]; tt=np.linspace(0,t[-1],70); path=np.stack([np.interp(tt,t,q[:,k]) for k in (0,1)],1); nv=90; P=np.zeros((70,nv,3)); U=np.zeros((70,nv,2))
    for i,(x,z) in enumerate(path):
        hang=max(0,min(1,(tt[i]-.50)/.2))
        for j in range(nv):
            v=j/(nv-1); phase=v*31+1.2*math.sin(v*9)+.50*math.sin(i*.077+v*8)+.27*math.sin(i*.15-v*16); f=.5+.5*math.sin(phase); A=.014+.017*(.5+.5*math.sin(6.4*v+1.4)); P[i,j]=(x+hang*A*f+.004*f,5.99+(.53-.055*hang)*v+.012*math.sin(i*.12)+.008*hang*math.sin(v*13),z+(1-hang)*.012*f+.006*hang*math.cos(v*15)); U[i,j]=(tt[i],v*.6)
    o=grid(knit,P,U); o.modifiers.new('Cloth','SOLIDIFY').thickness=.006
    cord(knit,[tuple(p) for p in P[-1]],.0024); cord(knit,[tuple(p) for p in P[:,0]],.0020); cord(knit,[tuple(p) for p in P[:,-1]],.0020)
    tassels=random.Random(140);
    for j in range(46):
        k=round(j*(nv-1)/45); p=Vector(P[-1,k]); L=tassels.uniform(.018,.042); tip=p+Vector((tassels.uniform(-.005,.014),tassels.uniform(-.010,.010),-L)); mid=p.lerp(tip,.56)+Vector((.003,0,0)); cord(knit,[tuple(p),tuple(mid),tuple(tip)],.0016)
    SOFA=since(sofa_from)
    # ------------------------------------------------- lamp table and its lamp
    tx,ty=-3.74,4.43; lathe(espresso,(tx,ty,.600),[(0,.300),(.004,.305),(.030,.305),(.034,.300)],72); lathe(bronze,(tx,ty,.560),[(0,.292),(.040,.292)],72); 
    for a in (.35,1.92,3.49,5.06): x,y=tx+.268*cos(a),ty+.268*sin(a); box(bronze,x,y,.285,.024,.024,.57,.003)
    hoop(bronze,tx,ty,.16,.262,.007)
    p=flat(26,370,.634); ebon=material('Bronze-glazed earthenware',(.047,.029,.016),.31,.18,(65,65,30),coat=.22); eb=ebon.node_tree.nodes['Principled BSDF'].inputs; eb['Specular IOR Level'].default_value=.37
    box(ebon,p.x,p.y,.650,.125,.125,.030,.004); lathe(ebon,(p.x,p.y,.664),[(0,.050),(.008,.054),(.015,.052),(.022,.049),(.030,.036),(.043,.031),(.055,.030),(.065,.033),(.08,.046),(.10,.061),(.12,.078),(.145,.094),(.17,.106),(.192,.112),(.215,.112),(.235,.108),(.255,.100),(.271,.087),(.285,.070),(.295,.058),(.305,.050),(.32,.047),(.33,.047),(.346,.053),(.355,.056),(.361,.056),(.365,.054),(.369,.049),(.375,.020),(.42,.010)],56)
    shade=bpy.data.materials.new('Linen shade'); shade.use_nodes=True; b_=shade.node_tree.nodes['Principled BSDF'].inputs; b_['Base Color'].default_value=(.59,.445,.315,1); b_['Roughness'].default_value=.9; b_['Emission Color'].default_value=(1,.44,.18,1); b_['Emission Strength'].default_value=.62
    nn=shade.node_tree.nodes; lw=nn.new('ShaderNodeLayerWeight'); lw.inputs[0].default_value=.5; mr=nn.new('ShaderNodeMapRange'); mr.inputs[1].default_value=0; mr.inputs[2].default_value=.55; mr.inputs[3].default_value=1.; mr.inputs[4].default_value=.05; tz=nn.new('ShaderNodeSeparateXYZ'); link=shade.node_tree.links.new; link(nn.new('ShaderNodeTexCoord').outputs['Object'],tz.inputs[0]); hot=nn.new('ShaderNodeValToRGB'); [hot.color_ramp.elements.new(q) for q in (.10,.20)]; [setattr(e,'position',q) or setattr(e,'color',(v,v,v,1)) for e,q,v in zip(hot.color_ramp.elements,(0,.10,.20,.335),(.16,.34,.52,.30))]; link(tz.outputs['Z'],hot.inputs[0]); mu=nn.new('ShaderNodeMath'); mu.operation='MULTIPLY'; link(hot.outputs[0],mu.inputs[0]); shade.node_tree.links.new(lw.outputs['Facing'],mr.inputs[0]); link(mr.outputs[0],mu.inputs[1]); link(mu.outputs[0],b_['Emission Strength'])
    lathe(shade,(p.x,p.y,1.105),[(0,.228),(.335,.195)],72,False); lathe(shade,(p.x,p.y,1.105),[(.0,.226),(.335,.193)],72,False)
    for z,r_ in ((1.107,.2285),(1.438,.1955)): hoop(linen,p.x,p.y,z,r_,.003)
    # Subtle vertical seam and thread texture, with a faint fine grain in light.
    a=1.2; cord(linen,[(p.x+(.228-.033*t)*cos(a),p.y+(.228-.033*t)*sin(a),1.107+.330*t) for t in np.linspace(0,1,32)],.0015)
    co_=nn.new('ShaderNodeTexCoord').outputs['Object']; vec=nn.new('ShaderNodeVectorMath'); vec.operation='MULTIPLY'; vec.inputs[1].default_value=(340,340,35); link(co_,vec.inputs[0]); fibre=nn.new('ShaderNodeTexNoise'); fibre.inputs['Scale'].default_value=1.0; fibre.inputs['Detail'].default_value=2; link(vec.outputs[0],fibre.inputs[0]); bump=nn.new('ShaderNodeBump'); bump.inputs['Strength'].default_value=.20; bump.inputs['Distance'].default_value=.00019; link(fibre.outputs[0],bump.inputs['Height']); link(bump.outputs[0],b_['Normal'])
    rod(bronze,(p.x,p.y,1.42),(p.x,p.y,1.475),.004); ball(bronze,p.x,p.y,1.48,.010); bulb=light((p.x,p.y,1.27),9,(1,.62,.34),.05); bulb.visible_glossy=False
    p=flat(43,372,.634); q=len(s.objects); box(covers[1],0,0,.016,.235,.165,.030,.003); box(covers[4],.005,.004,.044,.20,.145,.026,.003); move(q,Matrix.Translation((p.x,p.y,.634))@Matrix.Rotation(.45,4,'Z'))
    vase('round_',p.x+.02,p.y+.01,.691,.135,.062,clay[3]); bloomy=material('Yellow bloom',(.62,.46,.06),.7); foliage((p.x+.02,p.y+.01,.815),.09,.115,20,3,.030,21,(1,3)); r_=random.Random(5)
    for k in range(120): a=r_.uniform(0,6.28); d=r_.uniform(.01,.085); ball(bloomy,p.x+.02+d*cos(a),p.y+.01+d*sin(a),.86+r_.uniform(0,.075)*(1-d*6),r_.uniform(.004,.0075))
    # ---------------------------------------------------------- coffee table
    cx,cy,R=-1.625,3.80,.60; stone=cabinet('Burl table top',(.132,.087,.052),'X',.205,True,True); q=len(s.objects)
    sb=stone.node_tree.nodes['Principled BSDF'].inputs; sb['Coat Weight'].default_value=.18; sb['Specular IOR Level'].default_value=.29
    nt=stone.node_tree; ns=nt.nodes; lk=nt.links.new; orig=sb['Base Color'].links[0].from_socket; co=ns.new('ShaderNodeTexCoord').outputs['Object']; n0=ns.new('ShaderNodeTexNoise'); n0.inputs['Scale'].default_value=6.4; n0.inputs['Detail'].default_value=4.0; n0.inputs['Distortion'].default_value=2.3; lk(co,n0.inputs[0]); n1=ns.new('ShaderNodeTexNoise'); n1.inputs['Scale'].default_value=23; n1.inputs['Detail'].default_value=3.5; n1.inputs['Distortion'].default_value=4.5; lk(co,n1.inputs[0]);
    m=ns.new('ShaderNodeMath'); m.operation='MULTIPLY_ADD'; lk(n1.outputs[0],m.inputs[0]); m.inputs[1].default_value=.44; lk(n0.outputs[0],m.inputs[2]); rem=ns.new('ShaderNodeMapRange'); rem.inputs[1].default_value=.38; rem.inputs[2].default_value=.99; rem.inputs[3].default_value=.42; rem.inputs[4].default_value=1.65; lk(m.outputs[0],rem.inputs[0]); v=ns.new('ShaderNodeVectorMath'); v.operation='SCALE'; lk(orig,v.inputs[0]); lk(rem.outputs[0],v.inputs['Scale']); lk(v.outputs[0],sb['Base Color'])
    lathe(stone,(0,0,.391),[(0,R-.020),(.006,R-.006),(.014,R-.002),(.031,R),(.037,R-.003),(.039,R-.009)],160)
    lathe(stone,(0,0,.357),[(0,R-.030),(.007,R-.025),(.025,R-.019),(.034,R-.022)],160,False); lathe(bronze,(0,0,.351),[(0,R-.030),(.003,R-.022),(.006,R-.022),(.008,R-.029)],160,False)
    hoop(stone,0,0,.359,R-.025,.002); hoop(bronze,0,0,.060,R-.030,.0076)
    for a in (.55,2.30,3.85,5.45):
        lower=Vector(((R-.023)*cos(a),(R-.023)*sin(a),.006)); upper=Vector(((R-.047)*cos(a),(R-.047)*sin(a),.368)); d=upper-lower; L=d.length; leg=square_post(bronze,0,0,[(0,.0068,.0068),(.012,.0080,.0080),(.08,.0084,.0084),(L-.024,.011,.011),(L,.011,.011)],.0010); leg.matrix_world=Matrix.Translation(lower)@d.to_track_quat('Z','Y').to_matrix().to_4x4(); ball(bronze,lower.x,lower.y,.009,.009,(1,1,.6))
    move(q,Matrix.Translation((cx,cy,0))@Matrix.Rotation(yaw*-1,4,'Z')@Matrix.Diagonal((.775,1.02,1,1)))
    p=flat(215.5,433,.43); ware=woven('Stoneware',(.255,.215,.170),26,.18,.16,.36,0.); h=.215; vase('round_',p.x,p.y+.05,.430,.207,.107,ware)
    foliage((p.x,p.y+.05,.625),.31,.355,134,8,.020,33,(0,1,2,3),1.65,.54,.16)
    p=flat(203,451,.43); q=len(s.objects)
    for z0,w,d,t_,m,a in ((0,.315,.235,.044,covers[1],0),(.044,.225,.165,.036,covers[4],.10)):
        k=len(s.objects); box(paper,0,0,z0+t_/2,w-.010,d-.010,t_-.008); box(m,0,0,z0+t_-.003,w,d,.005,.0015); box(m,0,0,z0+.003,w,d,.005,.0015); box(m,0,d/2-.002,z0+t_/2,w,.004,t_,.0015)
        leaf=material('Book page sections',(.43,.355,.26),.83)
        for j in range(7):
            h=z0+.0055+(t_-.011)*j/6; box(leaf,0,-d/2+.005,h,w-.012,.0008,.0005,.0001); box(leaf,w/2-.005,0,h,.0008,d-.015,.0005,.0001)
        for x in (-w*.28,w*.28): box(bronze,x,d/2+.0005,z0+t_/2,.003,.001,t_*.57,.0004)
        move(k,Matrix.Rotation(a,4,'Z'))
    move(q,Matrix.Translation((p.x,p.y+.02,.430))@Matrix.Rotation(.42,4,'Z'))
    p=flat(253.5,440,.43); lathe(bronze,(p.x,p.y,.430),[(0,.032),(.006,.034),(.012,.020),(.022,.022),(.034,.052),(.050,.074),(.056,.078),(.053,.072),(.036,.046),(.028,.0)],56,False); wax=material('Ivory candle',(.72,.60,.42),.5); lathe(wax,(p.x,p.y,.458),[(0,.0225),(.150,.0225),(.154,.020),(.150,.012)],40); rod(trunk,(p.x,p.y,.61),(p.x+.001,p.y,.622),.0012,6)
    # ------------------------------------------------------------- armchairs
    def armchair(centre,facing,seed,arm_,back_,s0,w_,W,Df,Db,far):
        q=len(s.objects); n_=150; plan=[]
        for t in np.linspace(-1,1,n_):
            a=t*pi*.5; k=abs(t)
            if k>.62: f=(k-.62)/.38; plan.append((math.copysign(W,t),-.10+(Df+.10)*f))
            else: b=t/.62*pi/2; plan.append((W*math.copysign(abs(sin(b))**.62,b),-.10-(Db-.10)*abs(cos(b))**.62))
        C=np.array(plan); G=np.gradient(C,axis=0); G/=np.hypot(*G.T)[:,None]; N=np.stack((G[:,1],-G[:,0]),1)
        S=np.linspace(-1,1,n_); k=abs(S); st=lambda x: np.clip(x,0,1)**2*(3-2*np.clip(x,0,1)); top=arm_+(back_-arm_)*st((s0-k)/w_)
        lean=.03*st((s0-k)/w_); T_=.105; low=.185; prof=[]
        for x_,f in ((0,.0),(0,.30),(0,.62),(0,.80)): prof.append((x_,f,0))
        rows=[]
        for v in np.linspace(0,1,14): rows.append((0.,low+(top-.055-low)*v,v))                         # outside
        for a in np.linspace(0,pi,13)[1:-1]: rows.append((-(1-cos(a))/2*T_*1.12+.006*sin(a),top-.055+.055*sin(a),1.))   # roll
        for v in np.linspace(1,0,12): rows.append((-T_,.30+(top-.055-.30)*v,v))
        P=np.zeros((len(rows),n_,3)); 
        for i,(d,z_,v) in enumerate(rows): off=d-0*lean; P[i,:,:2]=C+N*(np.asarray(off)+lean*v)[...,None]; P[i,:,2]=z_
        P[:14]+=0; uv=np.zeros((len(rows),n_,2)); P+=(ripple(P,7,.0035,seed))[...,None]*np.array((1,1,0)); grid(tweed,P,uv,True)
        for col in (0,-1): f_=P[:,col]; mesh(tweed,[tuple(p) for p in f_],[tuple(range(len(f_)))]); cord(tweed,[tuple(p) for p in f_],.0045)
        cord(tweed2,[tuple(p) for p in P[13]],.0040); cord(tweed2,[tuple(p) for p in P[0]],.0045)
        mid_=(Df-Db)/2; soft(tweed,(0,mid_,.265),(2*W-.05,Df+Db-.05,.17),.14,seed); soft(tweed,(0,mid_+.05,.395),(2*(W-T_)+.01,Df+Db-.06,.155),.22,seed+1,(.10,0),welt=.0045)
        prism(walnut_,(0,0,.158),[tuple(p) for p in C*.985],.050,.004)
        for x,y,a in ((-W+.05,Df-.04,0),(W-.05,Df-.04,0),(-.25,-Db+.12,1),(.25,-Db+.12,1)): square_post(walnut_,x,y,[(0,.014,.014),(.16,.024,.024)],.003) if not a else square_post(walnut_,x,y-.0,[(0,.015,.015),(.16,.025,.025)],.003)
        pillow(tweed2,(-far*.05,-Db+.315,back_-.250),.45,.35,.17,(far*.12,1),.36,.05,seed+4,.0045); pillow(tweed2,(far*.15,-Db+.215,back_-.175),.42,.35,.13,(-far*.25,1),.30,-.10,seed+7,.0045)
        d=Vector((*facing,0)).normalized(); M=Matrix.Translation((*centre,.012))@Matrix(((d.y,d.x,0,0),(-d.x,d.y,0,0),(0,0,1,0),(0,0,0,1))); move(q,M)
    armchair((-2.022,2.670),(.571,.821),40,.513,.799,.723,.267,.425,.321,.370,-1); armchair((-.274,3.064),(-.812,.583),50,.476,.723,.661,.440,.399,.271,.325,1)
    # -------------------------------------------------------------- curtain
    flax=woven('Flax curtain',(.47,.36,.25),380,.4,.10); n_=340; P=np.zeros((26,n_,3)); 
    for i in range(26):
        z=.02+3.77*i/25
        for j in range(n_): t=j/(n_-1); P[i,j]=(-4.17+.062*math.sin(t*2*pi*9.5+.5*math.sin(t*14))*(1-.10*(i/25))+.006*math.sin(z*3+t*30),7.47+.60*t+.012*math.sin(z*2.1+t*9),z)
    grid(flax,P,np.zeros((26,n_,2)),True).modifiers.new('Cloth','SOLIDIFY').thickness=.003
    rod(steel,(-4.20,1.2,3.83),(-4.20,8.13,3.83),.014); ball(steel,-4.20,8.13,3.83,.026)
    for k in range(10): hoop(steel,-4.20,7.62+.05*k,3.80,.024,.003)
    # ----------------------------------------------------------- chandelier
    hx,hy,hz,HR=-1.91,5.05,2.79,.452; lathe(brass_,(hx,hy,hz-.016),[(0,HR-.012),(0,HR+.004),(.034,HR+.004),(.034,HR-.012),(0,HR-.012)],120,False)
    flame=material('Candle bulb',(1,.58,.24),.4,glow=14); sleeve=material('Candle sleeve',(.55,.40,.22),.5)
    for k in range(8):
        a=k*pi/4+.2; x,y=hx+(HR+.012)*cos(a),hy+(HR+.012)*sin(a); rod(brass_,(x,y,hz-.055),(x,y,hz+.055),.009); ball(brass_,x,y,hz-.06,.011); lathe(brass_,(x,y,hz+.050),[(0,.010),(.006,.026),(.012,.028),(.014,.012)],28); rod(sleeve,(x,y,hz+.06),(x,y,hz+.155),.0105); lathe(flame,(x,y,hz+.155),[(0,.005),(.012,.0095),(.028,.008),(.048,.0015)],16)
        if k%2==0: rod(brass_,(hx+HR*cos(a),hy+HR*sin(a),hz+.015),(hx+.03*cos(a),hy+.03*sin(a),3.36),.006)
        if k%2==0: light((x,y,hz+.19),1.2,(1,.60,.30),.02).visible_glossy=False
    lathe(brass_,(hx,hy,3.32),[(0,.012),(.02,.035),(.05,.040),(.08,.020),(.12,.012)],32); rod(brass_,(hx,hy,3.42),(hx,hy,CEIL),.005)
    # ------------------------------------------------------------------ light
    data=bpy.data.lights.new('Sun','SUN'); sun=obj('Light',data,(-9,9,8)); data.energy=25; data.angle=.009; data.color=(1,.84,.66); d=Vector((.934*.78,-.358*.78,-.625)); sun.rotation_euler=d.to_track_quat('-Z','Y').to_euler()
    dnorm=d.normalized(); leaf_r=dnorm.cross(Vector((0,0,1))).normalized(); leaf_u=leaf_r.cross(dnorm).normalized(); rs=random.Random(381); verts=[]; faces=[]
    # Large elongated sparse clusters project onto the carpet and sofa.
    for cx,cy,cz,N in ((-3.20,3.52,.03,110),(-2.52,4.03,.025,100),(-1.93,3.52,.025,85),(-3.41,4.72,.05,110),(-3.72,5.35,.46,80),(-3.72,6.6,.48,80)):
        for j in range(N):
            target=Vector((cx+rs.gauss(0,.25),cy+rs.gauss(0,.32),cz)); t=(target.x+5.65)/d.x; C=target-d*t; C+=dnorm*rs.uniform(-.30,.30); ang=rs.uniform(0,2*pi); u=cos(ang)*leaf_r+sin(ang)*leaf_u; v=-sin(ang)*leaf_r+cos(ang)*leaf_u; L=rs.uniform(.026,.061); W=L*rs.uniform(.33,.58); q=len(verts)
            verts += [tuple(C-u*L),tuple(C-u*L*.43+v*W),tuple(C+u*L*.45+v*.83*W),tuple(C+u*L),tuple(C+u*L*.42-v*W),tuple(C-u*L*.43-v*.84*W)]; faces.append(tuple(range(q,q+6)))
    dapple=mesh(trunk,verts,faces); dapple.visible_camera=False; dapple.visible_glossy=False; dapple.visible_diffuse=False; dapple.visible_shadow=True
    extra=bpy.data.lights.new('Sofa sun','SUN'); steep=obj('Light',extra,(-9,9,9)); extra.energy=13.5; extra.angle=.013; extra.color=(1,.84,.66); steep.rotation_euler=Vector((.52,-.24,-.80)).to_track_quat('-Z','Y').to_euler()
    group=bpy.data.collections.new('Sofa receivers'); [group.objects.link(o) for o in SOFA]; steep.light_linking.receiver_collection=group
    low=light((-1.9,6.1,.35),10,(1,.90,.76),2.2,(-1.6,8,.55),.5); low.visible_camera=False; low.visible_glossy=False
    spot=PLACE.inverted()@Vector((-.42,-.15,.72)); shade_disc=lathe(steel,tuple(spot-d*9.5),[(0,.52),(.01,.52)],40); shade_disc.visible_camera=False; shade_disc.visible_glossy=False; shade_disc.visible_diffuse=False
    for y0,y1 in OPEN:
        o=light((OUTER-.12,(y0+y1)/2,1.85),36,(.96,.97,1.),.8,(0,(y0+y1)/2-.6,1.2),2.9); o.visible_camera=False; o.visible_glossy=False
    move(begin,PLACE)
    # ----------------------------------------------------------------- camera
    ROWS,MID=(108,478),229; H=ROWS[1]-ROWS[0]; W=H*16/9; turn=PLACE.to_3x3(); camera_at=PLACE@EYE; f_,r_,u_=turn@AH,turn@RT,UP
    portrait(camera_at,camera_at+f_,36*F_/W,5.0); camera.rotation_euler=Matrix((r_,u_,-f_)).transposed().to_euler(); camera.data.shift_x=(MID-CX)/W; camera.data.shift_y=-((ROWS[0]+ROWS[1])/2-HOR)/W; camera.data.dof.focus_distance=6.3
    s.view_settings.exposure=.25; s.view_settings.look='AgX - High Contrast'; s.world.color=(.02,.018,.015); glare.inputs['Strength'].default_value=.08


if stage:
    concert_hall()
    stage_start=len(s.objects)
    shine,trimgold=concert_grand(2.59,.655,.515,1.56,math.radians(43.8),'fan',True,.655,.60)
    # The broad bent rim only: fine rubbing makes a less perfect architectural mirror.
    rim_obj=next(ob for ob in list(s.objects)[stage_start:] if ob.type=='MESH' and ob.active_material==shine)
    rim_polish=lacquer_black('Stage case polish',.101,.21,(.0054,.0050,.0047))
    nn=rim_polish.node_tree.nodes; ll=rim_polish.node_tree.links; ib=nn['Principled BSDF'].inputs
    film_tex=nn.new('ShaderNodeTexNoise'); film_tex.inputs['Scale'].default_value=5.8; film_tex.inputs['Detail'].default_value=3.4
    ll.new(nn.new('ShaderNodeTexCoord').outputs['Object'],film_tex.inputs['Vector'])
    rr=nn.new('ShaderNodeMapRange'); rr.inputs[3].default_value=.054; rr.inputs[4].default_value=.100; ll.new(film_tex.outputs[0],rr.inputs[0]);ll.new(rr.outputs[0],ib['Roughness'])
    rim_polish.node_tree.nodes['Principled BSDF'].inputs['Specular IOR Level'].default_value=.43
    rim_polish.node_tree.nodes['Principled BSDF'].inputs['Coat Weight'].default_value=.06
    rim_obj.data.materials[0]=rim_polish
    # Legs have slightly rougher neutral ebony than the broad mirror-finished case.
    legpolish=lacquer_black('Stage leg lacquer',.145,.27,(.0105,.0100,.0095))
    ln=legpolish.node_tree.nodes; lk=legpolish.node_tree.links
    broad_=ln.new('ShaderNodeTexNoise');broad_.inputs['Scale'].default_value=4.;broad_.inputs['Detail'].default_value=2.3
    lk.new(ln.new('ShaderNodeTexCoord').outputs['Object'],broad_.inputs[0]);r_=ln.new('ShaderNodeMapRange');r_.inputs[3].default_value=.092;r_.inputs[4].default_value=.173
    lk.new(broad_.outputs[0],r_.inputs[0]);lk.new(r_.outputs[0],ln['Principled BSDF'].inputs['Roughness'])
    legpolish.node_tree.nodes['Principled BSDF'].inputs['Specular IOR Level'].default_value=.30
    legpolish.node_tree.nodes['Principled BSDF'].inputs['Coat Weight'].default_value=.06
    bpy.context.view_layer.update()
    for ob in list(s.objects)[stage_start:]:
        if ob.type=='MESH' and ob.active_material==shine:
            zs=[(ob.matrix_world@v.co).z for v in ob.data.vertices]
            if min(zs)<.20 and max(zs)>.59 and max(zs)<.73:
                ob.data.materials[0]=legpolish
                # Tiny rounded edges where the tapered leg flows into its shoulder.
                # Geometry base/caster joints and the existing key-bed remain untouched.
                # Fair the existing sprung shoulder into its bevel over the
                # short middle transition, preserving feet/casters and end levels.
                for v in ob.data.vertices:
                    z=v.co.z
                    t=max(0.0,min(1.0,(z-.446)/.15))
                    q=math.sin(math.pi*t)**2
                    v.co.x*=1.0-.035*q; v.co.y*=1.0-.095*q
                    # The ankle on old G13 was a heavy square box, rather than
                    # the fine flared collar joined to a turned caster.
                    tt=max(0.0,min(1.0,(z-.118)/.096)); fq=math.sin(math.pi*tt)
                    if .118<z<.214: v.co.x*=1.0-.120*fq; v.co.y*=1.0-.120*fq
                bevel_=ob.modifiers.new('Rolled leg transition','BEVEL'); bevel_.width=.0028; bevel_.segments=3; bevel_.limit_method='ANGLE'; bevel_.angle_limit=.40
                smooth_=ob.modifiers.new('Weighted leg normals','WEIGHTED_NORMAL'); smooth_.keep_sharp=True; smooth_.weight=45
    # Existing wheel geometry is preserved; add actual turned axle caps,
    # hub shoulders, wear rings and a small stem collar to each assembled caster.
    # No added geometry crosses the ground plane or touches projecting keys.
    casterbase=bpy.data.materials.get('Caster brass')
    if casterbase:
        cb=casterbase.node_tree.nodes['Principled BSDF'].inputs
        cb['Roughness'].default_value=.31; cb['Metallic'].default_value=.91
    tread_=material('Caster rolling brass',(.42,.30,.10),.39,.85,(80,3,40))
    polish_=material('Turned caster hub',(.52,.39,.16),.24,.93,(6,95,95))
    axle_=material('Caster axle pin',(.22,.16,.075),.42,.87)
    for cx,cy,yaw_ in ((-.672,.200,-2.35),(.642,.215,-.6),(-.395,2.500,-2.35)):
        cs=len(s.objects); 
        for sx_ in (-1,1):
            # Each round profile is aligned with the actual original wheel axle.
            q=lathe(tread_,(sx_*.0215,-.052,.0475),[(-.006,.0471),(-.005,.04725),(.005,.04725),(.006,.0471),(.006,.0450),(-.006,.0450)],48); q.rotation_euler.y=sx_*pi/2
            hub=lathe(polish_,(sx_*.032,-.052,.0475),[(0,.0145),(.002,.0145),(.0035,.0120),(.005,.0108),(.0055,.0077),(.0055,.0040)],32); hub.rotation_euler.y=sx_*pi/2
            cap_=lathe(axle_,(sx_*.0375,-.052,.0475),[(0,.0041),(.0015,.0041),(.0022,.0035)],24); cap_.rotation_euler.y=sx_*pi/2
        lathe(polish_,(0,0,0),[(.112,.0325),(.113,.0365),(.116,.0365),(.119,.0335)],48)
        M_=Matrix.Translation((cx,cy,0))@Matrix.Rotation(yaw_,4,'Z')
        bpy.context.view_layer.update()
        for ob_ in list(s.objects)[cs:]: ob_.matrix_world=M_@ob_.matrix_basis
    # Turned lyre rod ferrules, stepped upper ornament and genuine pin heads.
    lyrebrass=material('Lyre brass fittings',(.47,.32,.12),.33,.93,(30,80,7))
    for sx in (-1,1):
        for zz in (.112,.575):
            lathe(lyrebrass,(sx*.012,.170,zz),[(0,.0035),(.002,.0048),(.010,.0048),(.012,.0035)],16)
        for xx in (.084,.108):
            ball(lyrebrass,sx*xx,.093,.067,.0037,(1,.42,1))
    # Bolection at the visible pedal box below the carved wood posts.
    box(shine,0,.171,.136,.262,.144,.009,.003)
    box(lyrebrass,0,.094,.058,.254,.003,.004,.001)
    plate_=material('Brushed lyre face',(.38,.26,.11),.39,.8,(115,65,10))
    for z in (.066,.114): box(plate_,0,.0957,z,.237,.003,.010,.0012)
    for x,w in ((-.108,.023),(-.033,.026),(.033,.026),(.108,.023)): box(plate_,x,.0957,.090,w,.003,.038,.0012)
    # Continuous dark blue-gray leather across crown, upper cushion drum,
    # front, right and welt. Same grain and BRDF; no gold-tinted highlights.
    hide=material('Artist leather',(.030,.037,.045),.60,0,(135,135,135)); hb=hide.node_tree.nodes['Principled BSDF'].inputs; hb['Specular Tint'].default_value=(.78,.88,.99,1); hb['Specular IOR Level'].default_value=.12; hb['Coat Weight'].default_value=0.
    bench_finish=material("Ebonised bench",(.020,.026,.024),.49,0,(34,34,3),coat=.055)
    bf=bench_finish.node_tree.nodes["Principled BSDF"].inputs;bf["Specular IOR Level"].default_value=.17;bf["Specular Tint"].default_value=(.85,.91,.84,1)
    br=next(n for n in bench_finish.node_tree.nodes if n.bl_idname=='ShaderNodeValToRGB')
    for e,f in zip(br.color_ramp.elements,(.87,1.13)): e.color=(*(.020*f,.026*f,.024*f),1)
    bench_start=len(s.objects)
    tufted_bench(-.257,.187,-.838,-.518,.507,bench_finish,trimgold,hide,(3,2),.079,.063,knob=0,yaw=math.radians(-4.5),overhang=.043,puff=.049)
    lowerhide=material('Artist bench wrapped case',(.027,.033,.039),.60,0,(150,150,150)); lowerhide.node_tree.nodes['Principled BSDF'].inputs['Specular IOR Level'].default_value=.12
    bpy.context.view_layer.update()
    cushion_sides=[]
    for ob in list(s.objects)[bench_start:]:
        if ob.type=='MESH' and ob.active_material==hide:
            p=np.asarray([tuple(ob.matrix_world@v.co) for v in ob.data.vertices]); z0,z1=p[:,2].min(),p[:,2].max(); xy=np.ptp(p[:,:2],axis=0).max()
            # Upper cushion drum z .395-.458 and welts: same leather as tufted top.
            # Earlier max(z)<.424 selected the lower wrapped box and bottom welt
            # but left the actual overbright vertical upper drum untouched.
            if z0>=.388 and z1<=.466 and xy>.32:
                cushion_sides.append(ob)
            elif z1<.388 or (z1<.424 and z0<.388):
                ob.data.materials[0]=lowerhide
    assert cushion_sides, 'missing upper cushion drum'
    # The real frame is satin ebonized wood (dark olive charcoal), not the
    # nearly black G29 leg/apron. Share the bench's directional illumination.
    bench_wood=[ob for ob in list(s.objects)[bench_start:] if ob.type=='MESH' and ob.active_material==bench_finish]
    footbrass=material('Bench aged brass feet',(.24,.17,.075),.48,.66)
    for ob in list(s.objects)[bench_start:]:
        if ob.type=='MESH' and ob.active_material==trimgold:
            p=np.array([tuple(ob.matrix_world@v.co) for v in ob.data.vertices])
            if np.ptp(p[:,2])<.023 and p[:,2].max()<.025:
                ob.data.materials[0]=footbrass
    # Preserve exact contact heights and all camera, piano, and key geometry.
    sidegroup=bpy.data.collections.new('Stage cushion side neutral incident light')
    for side in cushion_sides: sidegroup.objects.link(side)
    for wood in bench_wood: sidegroup.objects.link(wood)
    # Far legs and arch receive a little real neutral reflected light.
    # This avoids hiding them in a false black cavity while preserving the
    # same ebonised wood for every leg, rather than recoloring four faces.
    leg_return=bpy.data.collections.new('Bench far frame reflected light')
    for wood in bench_wood:
        p=np.asarray([tuple(wood.matrix_world@v.co) for v in wood.data.vertices]); ext=np.ptp(p,axis=0)
        if ext[2]<.12 or p[:,0].mean()>0.:leg_return.objects.link(wood)
    bounce_leg=light((-.80,-.35,.48),5.2,(1,.94,.88),.8,(.10,-.68,.22),.6); bounce_leg.visible_camera=False; bounce_leg.visible_glossy=False; bounce_leg.light_linking.receiver_collection=leg_return
    # The lower wrapped case is the visible fascia below the upper cushion,
    # not the actual ebonised wood legs/apron. Light it in the same direction
    # with a slightly darker, independently finished leather-like wrap.
    for ob in list(s.objects)[bench_start:]:
        if ob.type=='MESH' and ob.active_material==lowerhide: sidegroup.objects.link(ob)
    # Keep original instrument/key lights unchanged everywhere else. The
    # upholstery side receives the same sources' neutral replacement at
    # reduced incidence; top remains illuminated by the original stage lights.
    deck_excluded=bpy.data.collections['Stage lamps excluding deck']
    deck_excluded.children.link(sidegroup)
    deck_excluded.collection_children[-1].light_linking.link_state='EXCLUDE'
    for p,power,col,size in (((-3.55,1.35,7.4),315,(.92,.96,1.),.65),((-3.4,1.15,7.5),145,(.96,.98,1.),4.9)):
        o=light(p,power,col,size,(-.1,.9,0)); o.visible_camera=False; o.visible_glossy=False; o.light_linking.receiver_collection=sidegroup
    # The side facing negative y receives an ordinary neutral broad light
    # from the player's end. Its direction leaves the long front in shade.
    o=light((.15,-1.82,.62),61,(1,.76,.62),.85,(-.03,-.68,.43),1.05)
    o.visible_camera=False; o.visible_glossy=False; o.light_linking.receiver_collection=sidegroup
    start_=len(s.objects); kx=-(.222+.043+.001); kz=.507-.049-.063-.030
    # A physical turned brass/brown height adjustment knob with a domed face
    # and modest old gilt highlight. No stack of concentric decorative rings.
    knob_m=material('Bench aged brass adjustment knob',(.051,.039,.023),.51,.65,(44,44,32))
    knob_back=material('Bench knob darkened brass',(.115,.074,.028),.48,.60)
    k=lathe(knob_back,(kx,.02,kz),[(0,.013),(.006,.017),(.011,.021),(.018,.025),(.021,.025)],48); k.rotation_euler.y=-pi/2
    k=lathe(knob_m,(kx,.02,kz),[(.020,.0245),(.023,.025),(.026,.0235),(.030,.020),(.033,.015),(.035,.008),(.036,.003)],56); k.rotation_euler.y=-pi/2
    insert=lathe(footbrass,(kx,.02,kz),[(.035,.0083),(.036,.0083),(.0378,.0065),(.038,.0045),(.036,.0045)],36); insert.rotation_euler.y=-pi/2
    pin=lathe(knob_back,(kx,.02,kz),[(.036,.0043),(.038,.0043),(.039,.002)],24); pin.rotation_euler.y=-pi/2
    benchM=Matrix.Translation(((-.257+.187)*.5,(-.838-.518)*.5,0))@Matrix.Rotation(math.radians(-4.5),4,'Z')
    bpy.context.view_layer.update()
    for part_ in list(s.objects)[start_:]: part_.matrix_world=benchM@part_.matrix_world
    """Stage-only, physically bounded procedural surface variants. No user image textures.
    Frequencies in world metres; a single continuous field avoids seam jumps between separately built pieces.
    """
    import math

    VARIANTS={
     # leather tint multipliers, main roughness, dielectric IOR, coat, cell density (/m), bump strength, distance (m).
     'G41-smooth': dict(leather=(1.00,.98,.94), lr=.45, ls=.235, lc=.03, cell=340, lb=.10, ld=.00009, woodrough=.37, woodspec=.25, woodcoat=.09, wb=.06),
     'G42-grain': dict(leather=(1.00,.99,.96), lr=.47, ls=.225, lc=.025, cell=510, lb=.16, ld=.00014, woodrough=.39, woodspec=.23, woodcoat=.08, wb=.085),
     'G44-balanced': dict(leather=(.79,.78,.76), lr=.46, ls=.18, lc=.02, cell=510, lb=.15, ld=.00012, woodrough=.42, woodspec=.19, woodcoat=.06, wb=.07, woodcolor=.78, casecolor=.78, topspec=.23, topcoat=.035, toprough=.40, crease=.035),
     'G46-leather-satin': dict(leather=(.79,.82,.83), lr=.46, ls=.158, lc=.013, cell=470, lb=.17, ld=.00013, woodrough=.435, woodspec=.18, woodcoat=.055, wb=.11, woodcolor=.96, casecolor=.78, topspec=.275, topcoat=.04, toprough=.37, crease=.06, low=.91, high=1.08, woodlo=.83, woodhi=1.15, wd=.000055, fb=.075),
     'G45-taut': dict(leather=(.73,.78,.80), lr=.48, ls=.15, lc=.012, cell=430, lb=.13, ld=.00010, woodrough=.43, woodspec=.185, woodcoat=.055, wb=.06, woodcolor=.77, casecolor=.78, topspec=.29, topcoat=.045, toprough=.35, crease=.075),
     'G43-satin': dict(leather=(.95,.98,.95), lr=.395, ls=.28, lc=.045, cell=400, lb=.11, ld=.000085, woodrough=.33, woodspec=.27, woodcoat=.115, wb=.055),
    }

    def refinish_bench(mat,variant,kind):
        """Replace only bench material's procedural shader, leaving all material identity and geometry intact."""
        import bpy
        v=VARIANTS[variant]; nt=mat.node_tree; n=nt.nodes; lk=nt.links.new; n.clear()
        bs=n.new('ShaderNodeBsdfPrincipled'); out=n.new('ShaderNodeOutputMaterial'); lk(bs.outputs['BSDF'],out.inputs['Surface'])
        p=bs.inputs; g=n.new('ShaderNodeNewGeometry').outputs['Position']
        # Bench coordinate frame: rotate about Z into the original -4.5 degree yaw.
        rot=n.new('ShaderNodeVectorRotate'); rot.rotation_type='AXIS_ANGLE'; rot.inputs['Axis'].default_value=(0,0,1);rot.inputs['Angle'].default_value=math.radians(4.5);lk(g,rot.inputs['Vector']); coord=rot.outputs[0]
        def noise(scale,detail=2.,rough=.55,vec=coord):
            nn=n.new('ShaderNodeTexNoise'); nn.inputs['Scale'].default_value=scale; nn.inputs['Detail'].default_value=detail;nn.inputs['Roughness'].default_value=rough;lk(vec,nn.inputs['Vector']);return nn
        def map_range(inp,lo,hi,x0=0.,x1=1.):
            q=n.new('ShaderNodeMapRange');q.clamp=True;q.inputs['From Min'].default_value=x0;q.inputs['From Max'].default_value=x1;q.inputs['To Min'].default_value=lo;q.inputs['To Max'].default_value=hi;lk(inp,q.inputs[0]);return q.outputs[0]
        def ramp(inp,color,lo,hi):
            q=n.new('ShaderNodeValToRGB');q.color_ramp.elements[0].position=.14;q.color_ramp.elements[1].position=.86
            q.color_ramp.elements[0].color=(*(lo*c for c in color),1);q.color_ramp.elements[1].color=(*(hi*c for c in color),1);lk(inp,q.inputs[0]);return q.outputs['Color']
        def vector_scale(vec,scale):
            q=n.new('ShaderNodeVectorMath');q.operation='MULTIPLY';q.inputs[1].default_value=scale;lk(vec,q.inputs[0]);return q.outputs[0]
        def blend(a,b,fac):
            q=n.new('ShaderNodeMixRGB');q.blend_type='MIX';q.inputs[0].default_value=fac;lk(a,q.inputs[1]);lk(b,q.inputs[2]);return q.outputs[0]
        def bump(height,strength,dist,normal=None):
            b=n.new('ShaderNodeBump');b.inputs['Strength'].default_value=strength;b.inputs['Distance'].default_value=dist;lk(height,b.inputs['Height'])
            if normal is not None:lk(normal,b.inputs['Normal'])
            return b.outputs['Normal']
        if kind!='wood':
            base0=(.030,.037,.045) if kind=='top' else (.027,.033,.039)
            base=tuple(a*b for a,b in zip(base0,v['leather'])); base=tuple(c*v.get('casecolor',1.) for c in base) if kind=='case' else base
            # Soft aniline mottling is independent of the microrelief. Avoid the original
            # noise-driven .32–1.38 color modulation and very broad roughness variation.
            marb=noise(29,2.2,.50)
            lk(ramp(marb.outputs['Fac'],base,v.get('low',.86),v.get('high',1.10)),p['Base Color'])
            # Small, irregular leather cell-boundaries distorted by a lower-frequency
            # vector field. The cell ridges are low relief, not raised cloth fibres.
            warp=noise(v['cell']*.38,2,.52)
            vm=n.new('ShaderNodeVectorMath'); vm.operation='SCALE';lk(warp.outputs['Color'],vm.inputs[0]);vm.inputs['Scale'].default_value=.00082
            add=n.new('ShaderNodeVectorMath');add.operation='ADD';lk(coord,add.inputs[0]);lk(vm.outputs[0],add.inputs[1])
            tex=n.new('ShaderNodeTexVoronoi');tex.feature='DISTANCE_TO_EDGE';tex.inputs['Scale'].default_value=v['cell'];lk(add.outputs[0],tex.inputs['Vector'])
            cr=n.new('ShaderNodeValToRGB');cr.color_ramp.interpolation='EASE';cr.color_ramp.elements[0].position=.015;cr.color_ramp.elements[0].color=(.20,.20,.20,1);cr.color_ramp.elements[1].position=.22;cr.color_ramp.elements[1].color=(.57,.57,.57,1);lk(tex.outputs['Distance'],cr.inputs[0])
            normal=bump(cr.outputs['Color'],v['lb'],v['ld'])
            pores=noise(1150,1.4,.50)
            normal=bump(pores.outputs['Fac'],.045,.000037,normal)
            # Dimple-bound low amplitude irregular creasing, decaying away from tufts.
            # The 3x2 tuft locations use the existing world-space bench frame, not image pixels.
            if v.get('crease') and kind=='top':
                def scalar(op,a,b=None):
                    q=n.new('ShaderNodeMath');q.operation=op
                    if hasattr(a,'node'):lk(a,q.inputs[0])
                    else:q.inputs[0].default_value=a
                    if b is not None:
                        if hasattr(b,'node'):lk(b,q.inputs[1])
                        else:q.inputs[1].default_value=b
                    return q.outputs[0]
                xy=vector_scale(coord,(1,1,0))
                # Equivalent to rotating x - bench center into the material frame.
                cx,cy=-.035,-.678
                ang=math.radians(4.5);ux=math.cos(ang)*cx-math.sin(ang)*cy;uy=math.sin(ang)*cx+math.cos(ang)*cy
                distances=[]
                for tx in (-.1325,0,.1325):
                    for ty in (-.203/3,.203/3):
                        q=n.new('ShaderNodeVectorMath');q.operation='DISTANCE';lk(xy,q.inputs[0]);q.inputs[1].default_value=(ux+tx,uy+ty,0);distances.append(q.outputs['Value'])
                d=distances[0]
                for dd in distances[1:]:d=scalar('MINIMUM',d,dd)
                mask=map_range(d,1,0,.008,.040)
                nz=n.new('ShaderNodeSeparateXYZ');lk(n.new('ShaderNodeNewGeometry').outputs['Normal'],nz.inputs[0])
                up=map_range(nz.outputs['Z'],0,1,.35,.95)
                wrinkle=noise(1,1.8,.52,vector_scale(coord,(105,270,70)))
                height=scalar('MULTIPLY',wrinkle.outputs['Fac'],scalar('MULTIPLY',mask,up))
                normal=bump(height,v['crease'],.00042,normal)
            lk(normal,p['Normal'])
            lk(map_range(marb.outputs['Fac'],v['lr']-.065,v['lr']+.06,.16,.84),p['Roughness'])
            p['Specular IOR Level'].default_value=v['ls'];p['Specular Tint'].default_value=(.86,.93,.98,1)
            p['Coat Weight'].default_value=v['lc'];p['Coat Roughness'].default_value=.29
            if 'toprough' in v and kind=='top':
                # The stretched and polished seat surface has a lower roughness than the
                # less contacted vertical wrap, with a gradual transition following normal.z.
                zz=n.new('ShaderNodeSeparateXYZ');lk(n.new('ShaderNodeNewGeometry').outputs['Normal'],zz.inputs[0])
                up=map_range(zz.outputs['Z'],0,1,.15,.93)
                def mixval(a,b):
                    q=n.new('ShaderNodeMix');q.data_type='FLOAT';lk(up,q.inputs[0]);q.inputs[2].default_value=a;q.inputs[3].default_value=b;return q.outputs[0]
                rough=map_range(marb.outputs['Fac'],-.045,.055,.16,.84)
                plus=n.new('ShaderNodeMath');plus.operation='ADD';lk(mixval(v['lr'],v['toprough']),plus.inputs[0]);lk(rough,plus.inputs[1]);lk(plus.outputs[0],p['Roughness'])
                lk(mixval(v['ls'],v['topspec']),p['Specular IOR Level']);lk(mixval(v['lc'],v['topcoat']),p['Coat Weight'])
        else:
            # Ebonized straight-grain hardwood with a thin satin finish. Long grain,
            # micro pores, and a restrained clear finish are separately controlled.
            base=tuple(c*v.get('woodcolor',1.) for c in (.020,.026,.024))
            fiber=noise(1.,2.7,.57,vector_scale(coord,(205,205,16)))
            fine=noise(1.,1.7,.53,vector_scale(coord,(710,710,50)))
            broad=noise(15.,1.7,.49)
            col=blend(fiber.outputs['Fac'],broad.outputs['Fac'],.31)
            lk(ramp(col,base,v.get('woodlo',.88),v.get('woodhi',1.115)),p['Base Color'])
            lk(map_range(fiber.outputs['Fac'],v['woodrough']-.06,v['woodrough']+.08,.16,.84),p['Roughness'])
            p['Specular IOR Level'].default_value=v['woodspec'];p['Specular Tint'].default_value=(.94,.96,.91,1)
            p['Coat Weight'].default_value=v['woodcoat'];p['Coat Roughness'].default_value=.22
            lk(bump(fine.outputs['Fac'],v['wb'],v.get('wd',.000045),bump(fiber.outputs['Fac'],v.get('fb',.055),.00007)),p['Normal'])
        return mat
    refinish_bench(hide,'G46-leather-satin','top')
    refinish_bench(lowerhide,'G46-leather-satin','case')
    refinish_bench(bench_finish,'G46-leather-satin','wood')
elif home:
    salon()
    home_grand_from=len(s.objects)
    shine,trimgold=concert_grand(1.70,.53,.334,1.57,math.radians(35),'horn',False,.49,.384)
    rimfinish=lacquer_black('Home bent rim lacquer',.118,.16,(.0060,.0057,.0054)); rb=rimfinish.node_tree.nodes['Principled BSDF'].inputs; rb['Coat Weight'].default_value=.19; rb['Coat Roughness'].default_value=.083; rb['Specular IOR Level'].default_value=.43; bpy.context.view_layer.update(); receivers=[]
    for ob in list(s.objects)[home_grand_from:]:
        if ob.type=='MESH' and ob.active_material==shine and len(ob.data.vertices)>1000:
            vs=[ob.matrix_world@v.co for v in ob.data.vertices]; xs=[v.x for v in vs]; ys=[v.y for v in vs]; zs=[v.z for v in vs]
            if max(xs)-min(xs)>1.25 and max(ys)-min(ys)>1.40 and min(zs)>.65 and max(zs)<1.03: ob.data.materials[0]=rimfinish; receivers.append(ob)
    assert len(receivers)==1, ('home bent rim geometry',len(receivers))
    wallfill=bpy.data.collections.new('Home rim only wall bounce'); wallfill.objects.link(receivers[0]); portal=light((1.97,1.93,1.17),.45,(.94,.90,.84),2.05,(.66,.67,.86),2.35); portal.visible_camera=False; portal.light_linking.receiver_collection=wallfill
    legfinish=lacquer_black('Home grand leg satin',.125,.18,(.0050,.0049,.0047)); leg_receivers=[]; lb=legfinish.node_tree.nodes['Principled BSDF'].inputs; lb['Coat Weight'].default_value=.09; lb['Specular IOR Level'].default_value=.31; bpy.context.view_layer.update()
    for ob in list(s.objects)[home_grand_from:]:
        if ob.type=='MESH' and ob.active_material==shine:
            zs=[(ob.matrix_world@v.co).z for v in ob.data.vertices]
            if min(zs)<.2 and max(zs)>.59 and max(zs)<.74: ob.data.materials[0]=legfinish; leg_receivers.append(ob)
    if leg_receivers:
        leggroup=bpy.data.collections.new('Home grand legs only wall bounce'); [leggroup.objects.link(o) for o in leg_receivers]; legfill=light((2.2,-1.05,1.30),29,(1,.94,.86),2.0,(.10,.25,.40),1.9);legfill.visible_camera=False;legfill.light_linking.receiver_collection=leggroup
    framefinish=lacquer_black('Home bench satin frame',.16,.13,(.004,.0042,.0041)); framefinish.node_tree.nodes['Principled BSDF'].inputs['Specular IOR Level'].default_value=.28
    hide=material('Bench leather',(.012,.012,.0115),.43,0,(130,130,130)); hide.node_tree.nodes['Principled BSDF'].inputs['Coat Weight'].default_value=.10; hide.node_tree.nodes['Principled BSDF'].inputs['Specular IOR Level'].default_value=.28; tufted_bench(-.290,.300,-.612,-.302,.50,framefinish,trimgold,hide,(5,2),.050,.066,False,1,math.radians(-3),True,.026,.032)
else:

    box(black,0,-.075,.702,1.28,.196,.023)
    box(case if library else felt,0,-.012,.744,1.24,.006,.012)
    box(case,0,-.034,.657,1.436,.28,.088,.0042)
    rail(edgewood,0,-.174,.686,1.43,.015,.027,.0024)
    rail(case,0,-.176,.64,1.418,.009,.035,.0022)
    rail(edgewood,0,-.162,.614,1.428,.033,.008,.002)
    if not upright:
        # A sprung shoulder on each tapered leg flares into the key bed. Keep
        # the outer face close to vertical where the leg meets the rim.
        for xx,yy,angle in [(-.627,.051,-.69),(.66,.93,.17) if library else (.627,.051,.17),(-.341,1.721,-.19)]:
            wheel(xx,yy,angle)
            levels=[(.087,.044,.043),(.093,.045,.044),(.15,.045,.044),(.154,.042,.041),
                (.157,.042,.041),(.162,.038,.037),(.177,.037,.036),(.435,.052,.05),
                (.482,.055,.054)]
            for t in np.linspace(.081,pi/2,18):
                levels.append((.482+.112*sin(t),.055+.092*(1-cos(t)),.054+.098*(1-cos(t))))
            levels.extend([(.599,.151,.157),(.615,.151,.157)])
            post=square_post(stile,xx,yy,levels,.0024)
            if yy<.1:
                for v in post.data.vertices:
                    if v.co.x*xx>0:
                        v.co.x=min(v.co.x,.054+(v.co.x-.054)*.286) if xx>0 else max(v.co.x,-.054+(v.co.x+.054)*.286)
            box(edgewood,xx,yy,.154,.091,.091,.008,.0016)
            box(edgewood,xx-(math.copysign(.036,xx) if yy<.1 else 0),yy,.609,.251 if yy<.1 else .302,.316,.022,.004)
        # Sectioned lyre cheeks flank three slender pedal rods.
        for sign in (-1,1):
            column=box(case,sign*.092,.147,.371,.032,.055,.508,.0026)
            column.rotation_euler.y=sign*.056
            rod(stile,(sign*.081,.163,.138),(sign*.111,.535,.64),.011)
            rod(bronze,(sign*.081,.163,.138),(sign*.082,.192,.177),.012)
        for x in (-.059,0,.059):
            rod(hardware,(x,.143,.111),(x,.143,.613),.0041)
        for z,w,d,h in ((.129,.229,.104,.013),(.14,.21,.094,.01),(.155,.205,.079,.026),
                          (.574,.267,.083,.029),(.596,.295,.096,.018),(.611,.332,.12,.014)):
            box(case,0,.145,z,w,d,h,.0026)
        # Bent cheeks and a shallow convex fallboard in place of a flat fascia.
        for side in (-1,1):
            box(case,side*.654,-.07,.722,.082,.204,.069,.0039)
            cheek=[(-.178,.645),(.132,.645),(.132,.943),(.048,.943),(.02,.94),(.019,.931)]
            cheek+= [( .018-.115*(1-cos(t)),.89-.132*sin(t)) for t in np.linspace(0,pi/2,33)]
            cheek.extend([(-.152,.758),(-.165,.756),(-.174,.75),(-.178,.741)])
            side_profile(case,side*.712,cheek,.055,.0046)
            rail(edgewood,side*.7,-.039,.631,.068,.28,.029,.0036)
            rail(case,side*.65,-.065,.755,.069,.205,.009,.0031)
        face=[(-.005,.767),(.066,.767),(.066,.92),(.008,.92)]
        face.extend([(.006-.014*sin(t),.918-.148*t/pi) for t in np.linspace(0,pi,43)])
        # Extrude in width so the cylindrical highlight rolls down the panel.
        side_profile(quiet if library else case,0,face,1.38,.002)
        for z,y,r in ((.773,-.004,.004),(.914,.004,.0045),(.929,.011,.0055)):
            rail(edgewood,0,y,z,1.38,.016,2*r,r*.66)
        rod(hardware,(-.666,-.011,.776),(.666,-.011,.776),.0028)
        for j in range(42):
            x=(j-20.5)*.0314
            rod(bronze,(x-.0078,-.011,.776),(x+.0078,-.011,.776),.00293)












































    py=.169 if upright else .14
    if not upright:
        box(case,0,py,.087,.257,.11,.08,.008)

    for x in (-.059,0,.059):
        if stage or upright:
            # Bent pedal shank, broad radiused toe and felt escutcheon.
            if upright:
                pedal_m=material('Upright polished cast pedal',(.57,.43,.20),.275,.88)
                stations=[(.115,.079,.0095,.009),(.105,.079,.011,.0105),(.086,.077,.0108,.010),
                          (.071,.063,.010,.009),(.046,.046,.0098,.0075),(.015,.045,.0115,.007),
                          (-.009,.046,.015,.008),(-.033,.047,.0175,.008),(-.051,.047,.016,.007),(-.060,.047,.009,.005),(-.064,.047,.0028,.0018)]
                ps=[]; pf=[]; steps=24
                # The toe has nearly flat broad top and smaller rounded underside.
                for y,z,w,t in stations:
                    for a in np.linspace(0,2*pi,steps,endpoint=False):
                        ps.append((x+w*cos(a),y,z+t*math.copysign(abs(sin(a))**.63,sin(a))))
                for i in range(1,len(stations)):
                    for k in range(steps):
                        j=(k+1)%steps; pf.append(((i-1)*steps+k,(i-1)*steps+j,i*steps+j,i*steps+k))
                pf += [tuple(range(steps))[::-1],tuple(range((len(stations)-1)*steps,len(stations)*steps))]
                smooth_by_angle(mesh(pedal_m,ps,pf),.8)
            else:
                for m,r,y in ((brass,.023,.055),(felt,.018,.059)):
                    rod(m,(x,py-y,.077),(x,py-y-.005,.077),r)
                rod(gold,(x,py-.061,.077),(x,py-.092,.051),.011)
                rod(gold,(x,py-.092,.051),(x,py-.154,.052),.009)
                ball(gold,x,py-.171,.053,.018,(1,2.25,.51))




        else:
            rod(gold,(x,py,.078),(x,py-.177,.055),.01)
            ball(brass,x,py-.164,.059,.02,(1,2.1,.52))










    if upright:
        cabinet_from=len(s.objects)
        # Blind panel, bottom rail, side planks and the removable kick board.
        box(edgewood,0,.358,.607,1.371,.291,1.123,.004)
        box(edgewood,0,.189,.33,1.352,.052,.556,.005)
        box(lowerboard,0,.159,.354,1.314,.032,.464,.003)
        rail(case,0,.141,.081,1.339,.046,.075,.004)
        rail(edgewood,0,.116,.115,1.323,.012,.007,.002)
        rail(edgewood,0,.132,.597,1.329,.026,.018)
        for sign in (-1,1):
            x=.682*sign
            box(sideplank,sign*.691,.311,.63,.056,.395,1.085,.004)
            box(stile,sign*.661,.122,.344,.036,.057,.496,.003)
            rail(sideplank,sign*.69,.084,1.052,.061,.182,.246,.003)
            rail(stile,sign*.637,.024,1.058,.041,.048,.209,.0019)
            rail(edgewood,sign*.613,.017,1.051,.006,.023,.21)
            # Front outrigger, free-turning roller and tapered column.
            wheel(x,-.123,.367*sign,.618)
            wheel(x,.423,-.26*sign,.59)
            box(stile,x,.154,.089,.087,.619,.079,.003)
            box(edgewood,x,.156,.056,.084,.61,.009,.002)
            box(edgewood,x,.124,.129,.089,.561,.005,.001)
            square_post(stile,x,-.107,[(.128,.034,.032),(.149,.034,.032),(.153,.033,.031),(.16,.030,.029),
                (.169,.024,.024),(.180,.0225,.023),(.21,.020,.020),(.35,.0188,.0188),(.418,.0195,.02),
                (.470,.0205,.021),(.494,.022,.022),(.514,.023,.024),(.521,.025,.025),
                (.528,.029,.028),(.533,.034,.031),(.546,.034,.031)],.0019)
            for z,w,h in ((.15,.074,.006),(.16,.067,.005),(.527,.066,.006),(.541,.077,.007)):
                box(edgewood,x,-.107,z,w,w,h,.0015)
            bracket=[(-.157,.62),(-.157,.608)]
            bracket.extend([(-.158+.037*sin(a),.608-.062*(1-cos(a))) for a in np.linspace(.015,pi/2,15)])
            bracket.extend([(-.105,.551),(-.092,.550),(-.080,.550),(-.067,.556),(-.054,.563),(-.032,.566),(-.014,.564),(.004,.572),(.017,.588),(.041,.600),(.072,.607),(.123,.61),(.123,.622)])
            side_profile(stile,x,bracket,.069,.0022)
            rail(edgewood,x,-.024,.609,.078,.295,.013)
            # The cheek curves into the vertical stile where the cover pivots.
            cheek=[(-.176,.659),(.129,.659),(.129,.93),(.02,.93),(.016,.868)]
            cheek.extend([(-.097+.113*cos(a),.865-.092*sin(a)) for a in np.linspace(.01,pi/2,27)])
            cheek.extend([(-.128,.758),(-.172,.756),(-.176,.749)])
            side_profile(case,sign*.691,cheek,.061,.0033)
            rail(edgewood,sign*.638,-.071,.7245,.052,.203,.036,.0038)
            box(case,sign*.697,-.022,.641,.052,.309,.031,.002)
        # Fine crossbanding follows the grain on a recessed front panel.
        box(stile,0,.054,1.04,1.286,.051,.256,.002)
        box(veneer,0,.044,1.04,1.204,.068,.216,.0028)
        for sign in (-1,1):
            box(stile,sign*.621,.038,1.04,.044,.069,.256,.0025)
            # Fillet and slight inner shadow reveal follow the actual inset.
            box(edgewood,sign*.600,.011,1.04,.0030,.009,.216,.0009)
            box(banding,sign*.564,.0092,1.028,.0028,.0010,.148,.0002)
        for z in (.923,1.157):
            rail(case,0,.038,z,1.202,.069,.022,.002)
        for z in (.933,1.147):
            rail(edgewood,0,.011,z,1.198,.009,.0030,.0009)
        rail(banding,0,.0092,1.102,1.132,.0010,.003,.0002)
        rail(case,0,.016,1.152,1.305,.049,.034,.002)
        rail(edgewood,0,-.007,1.132,1.303,.022,.005,.001)
        for z,w,d,h,b in [(1.165,1.443,.519,.012,.002),(1.176,1.455,.539,.01,.0025),
                            (1.189,1.479,.56,.016,.003)]:
            box(case,0,.244,z,w,d,h,b)
        rail(edgewood,0,-.03,1.179,1.45,.012,.004,.001)
        # Inclined two-piece nameboard with a chamfered music ledge.
        rail(edgewood,0,.032,.936,1.343,.065,.049,.0029)
        rail(case,0,.012,.955,1.352,.061,.017,.0025)
        cover=cabinet('Hand-polished fallboard mahogany',(.019,.0062,.0042),'X',.325,True)
        cover.node_tree.nodes['Principled BSDF'].inputs['Specular IOR Level'].default_value=.135
        cover.node_tree.nodes['Principled BSDF'].inputs['Coat Weight'].default_value=.09
        fall=box(cover,0,.021,.863,1.333,.036,.17,.0035)
        fall.rotation_euler.x=-.356
        rail(edgewood,0,-.025,.842,.987,.041,.015,.0026)
        rail(case,0,-.047,.847,.998,.008,.016,.0017)
        rail(edgewood,0,.012,.775,1.324,.051,.026,.004)
        hinge_m=material('Satin piano hinge brass',(.53,.31,.11),.39,.79,(125,70,8))
        rail(hinge_m,0,-.026,.786,1.302,.005,.011,.001)
        rod(hinge_m,(-.65,-.03,.782),(.65,-.03,.782),.0030)
        for j in range(44):
            x=(j-21.5)*.02947
            rod(bronze,(x-.0068,-.03,.782),(x+.0068,-.03,.782),.0031)
            escutcheon(hinge_m,x,-.028,.789,.00122,.00135)
        for x in (-.592,.592):
            escutcheon(hardware,x,-.019,.956,.004,.0027)
        for x in (-.059,0,.059):
            box(felt,x,.113,.076,.042,.011,.036,.004)
            box(bronze,x,.109,.077,.035,.008,.031,.004)
        bpy.context.view_layer.update()
        for part in list(s.objects)[cabinet_from:]:
            if part.type!='MESH': continue
            there=part.matrix_world.copy(); back=there.inverted()
            for v in part.data.vertices:
                q=there@v.co
                if q.y>.2: q.y=.2+(q.y-.2)*.56; v.co=back@q
    else:
        # Bent rim, harp, copper strings, dampers and raised lid.
        # Continuous bent rim from the treble cheek, through the waist and
        # around the bass tail. Sweep one section to keep reflections unbroken.
        rim=[(-.719,.097),(.719,.097),(.719,.607)]
        for a,b,c in [((.719,1.153),(.252,1.135),(.099,1.544)),
                      ((.006,1.784),(-.073,1.962),(-.358,1.962)),
                      ((-.603,1.962),(-.719,1.824),(-.719,1.538))]:
            p0=Vector(rim[-1])
            for t in map(float,np.linspace(.025,1,40)):
                rim.append(tuple(p0*(1-t)**3+3*(1-t)**2*t*Vector(a)+3*(1-t)*t*t*Vector(b)+t**3*Vector(c)))
        prism(case,(0,0,.685),rim,.134,.008)
        prism(oak,(0,0,.777),rim,.058,.003)
        sweep=rim[1:]+rim[:1]
        profile=[(-.029,.641),(.011,.641),(.017,.645),(.019,.652),(.019,.938),(.018,.944),
                 (.014,.947),(-.027,.947),(-.031,.944),(-.031,.642)]
        verts,faces=[],[]
        for j,pt in enumerate(sweep):
            a,b=Vector(sweep[max(0,j-1)]),Vector(sweep[min(len(sweep)-1,j+1)])
            tangent=(b-a).normalized()
            outward=Vector((tangent.y,-tangent.x))
            for offset,z in profile:
                verts.append((*tuple(Vector(pt)+offset*outward),z))
            if j:
                n=len(profile)
                for k in range(n):
                    i=(j-1)*n+k
                    q=(j-1)*n+(k+1)%n
                    faces.append((i,i+n,q+n,q))
        wall=mesh(case,verts,faces)
        for j,f in enumerate(wall.data.polygons):
            f.use_smooth=j%len(profile) in (1,2,3,4,5)
        rail(case,0,.106,.934,1.454,.157,.045,.005)
        rail(edgewood,0,.034,.904,1.387,.042,.016,.0034)











        for x in (-.6,-.18,.22,.63):
            rod(brass,(x,.167,.846),(x-.08,1.72-(x+.6)*.78,.844),.032)
        for i in range(166):
            x=i*.00755-.63
            rod(brass,(x,.17,.863),(x-.042,1.73-max(0,x+.41)*.98,.866),.00097,6)
            box(ebony,x,.244,.881,.006,.081,.026)
        if not library:
            lid=prism(case,(0,0,0),rim,.038,.008)
            lid.matrix_world=Matrix.Translation((-.722,.11,.966)) @ Matrix.Rotation(-.564,4,'Y') @ Matrix.Translation((.72,0,0))
            # Tapered lid prop, socket under the lid and pivot shoe in the rim.
            pivot=Vector((.593,.501,.912))
            tip=lid.matrix_world @ Vector((.482,.391,-.024))
            prop=(tip-pivot)
            start=len(s.objects)
            length=prop.length
            square_post(stile,0,0,[(0,.023,.015),(.106,.021,.014),(.373,.019,.012),
                (.402,.014,.01),(length-.034,.012,.009),(length,.009,.007)],.0023)
            box(edgewood,0,0,.14,.047,.031,.172,.004)
            rod(hardware,(-.027,0,.028),(.027,0,.028),.004)
            turn=Matrix.Translation(pivot) @ prop.to_track_quat('Z','Y').to_matrix().to_4x4()
            for part in list(s.objects)[start:]:
                part.matrix_basis=turn @ part.matrix_basis
            box(bronze,*pivot,.062,.054,.027,.004)
            socket=box(bronze,0,0,0,.063,.05,.012,.003)
            socket.matrix_world=lid.matrix_world @ Matrix.Translation((.482,.391,-.022))
            # Curved shoulders on a gently bowed music desk.
            outline=[(-.356,-.122),(.356,-.122)]
            for side in (1,-1):
                edge=[(.353,-.105),(.347,-.101)]
                edge.extend([(.347-.038*sin(a)**.8,-.097+.215*a/pi) for a in np.linspace(0,pi,46)])
                edge.extend([(.354,.121),(.353,.132),(.332,.13),(.319,.121)])
                outline.extend([(side*u,v) for u,v in edge[::side]])
            desk=prism(case,(0,.178,1.096),outline,.024,.003)
            desk.rotation_euler.x=pi/2-(.29 if not stage else .16)
            rail(edgewood,0,.132,.984,.781,.136,.024,.004)
            rail(case,0,.067,.997,.757,.012,.01,.003)
            for sign in (-1,1):
                rail(hardware,sign*.293,.106,.976,.057,.018,.006,.001)

        if home:
            # Folded short lid and its hinge rail under the long panel.
            panel=lid.matrix_world
            short=box(case,0,0,0,1.432,.276,.028,.006)
            short.matrix_world=panel @ Matrix.Translation((0,.209,-.036))
            for y in (.081,.342):
                rod(case,panel @ Vector((-.69,y,-.051)),panel @ Vector((.69,y,-.051)),.0034)
            for x in (-.563,0,.563):
                rod(brass,panel @ Vector((x-.061,.08,-.023)),panel @ Vector((x+.061,.08,-.023)),.0031)
            for z in (.661,.681):
                box(case,0,-.18,z,1.425,.008,.009,.003)
        for j in range(0 if library else 3):
            rod(gold,(-.724,.21+j*.62,.966),(-.724,.294+j*.62,.966),.008)






    bench_start=len(s.objects)
    # Upholstered bench
    for x in (-.268,.268):
        for y in (-.791,-.452):
            leg=box(case,x,y,.205,.047,.047,.403,.004)
            for v in leg.data.vertices:
                if v.co.z<0:
                    v.co.x*=.717
                    v.co.y*=.717
            box(case if upright else brass,x,y,.014,.036,.036,.025,.003)
    box(case,0,-.62,.378,.616,.427,.081,.008)
    box(leather,0,-.62,.437,.636,.445,.065,.022)
    for sign in (-1,1):
        rod(leather,(-.297,-.62+sign*.221,.448),(.297,-.62+sign*.221,.448),.0031)
        rod(leather,(sign*.317,-.815,.448),(sign*.317,-.425,.448),.0031)
    if upright:
        for side in (-1,1):
            for k in range(4):
                rod(ebony,(side*.257,-.765+k*.093,.412),(side*.257,-.711+k*.093,.437),.008)
        box(case,0,-.619,.419,.55,.397,.032,.006)
    vs=[]
    fs=[]
    for i in range(91):
        for j in range(121):
            u,v=j/60-1,i/45-1
            x,y=u*.317,v*.221
            d=(x-.121*round(x/.121))**2+(y-.124*round(y/.124))**2
            z=.506-.012*math.exp(-d/.00085)-.026*(u**14+v**14)
            if stage or upright:
                crease=math.exp(-min((x-.121*round(x/.121))**2,(y-.124*round(y/.124))**2)/.00013)
                z-=.0016*crease+.0021*math.exp(-d/.0013)*sin(x*193+y*141)
            vs.append((x,y-.62,z))
            if i and j:
                a=i*121+j
                fs.append((a-122,a-121,a,a-1))
    cushion=mesh(leather,vs,fs)
    cushion.modifiers.new('Seat','SOLIDIFY').thickness=.036
    for face in cushion.data.polygons:
        face.use_smooth=True
    for x in range(-2,3):
        for y in range(-1,2):
            ball(leather,x*.121,y*.124-.62,.494,.008,(1,1,.26))
    for x in (-.321,.321):
        rod(case,(x-.02,-.62,.382),(x+.02,-.62,.382),.042)
        if stage or upright:
            end=x+math.copysign(.021,x)
            rod(brass,(end,-.62,.382),(end*1.009,-.62,.382),.022)
            rod(case,(end*1.009,-.62,.382),(end*1.018,-.62,.382),.014)
            for i in range(36):
                t=i*pi/18
                y,z=-.62+.042*cos(t),.382+.042*sin(t)
                rod(ebony,(x-.018,y,z),(x+.018,y,z),.0016,6)

    for part in list(s.objects)[bench_start:]:
        part.location += Vector((-.197,-.13,0) if upright else (.014,-.189,0) if stage else (0,0,0))
        if library:
            part.hide_render=True
    if upright:
        for part in list(s.objects)[bench_start:]: bpy.data.objects.remove(part)

    # Plank seams, bevels and independent grain variation.
    floor_color=(.675,.409,.209) if stage else (.363,.165,.058)
    planks=[material('Maple',tuple(x*f for x in floor_color),.385 if stage else .342,0,(.66,28,6) if stage else (1.6,19,6),coat=.185) for f in ((.821,.89,.986,1.06,1.126) if stage else (.72,.87,.94,1.06,1.24))]
    def lamp(x,y,h):
        rod(brass,(x,y,h),(x,y,h+.43),.009)
        lathe(brass,(x,y,h),[(0,.108),(.012,.108),(.019,.1),(.023,.086),(.029,.086),(.036,.058),(.068,.045),(.092,.019)])
        lathe(oak,(x,y,h),[(.062,.035),(.084,.038),(.24,.048),(.251,.036),(.266,.042),(.271,.038)])
        shade=material('Silk',(1,.78,.44),.67,glow=.057 if library else .314)
        if library or home:
            nodes=shade.node_tree.nodes
            connect=shade.node_tree.links.new
            translucent=nodes.new("ShaderNodeBsdfTranslucent")
            translucent.inputs[0].default_value=(1,.778,.48,1)
            blend=nodes.new("ShaderNodeMixShader")
            blend.inputs[0].default_value=.53
            connect(nodes["Principled BSDF"].outputs[0],blend.inputs[1])
            connect(translucent.outputs[0],blend.inputs[2])
            connect(blend.outputs[0],nodes["Material Output"].inputs[0])
            light((x,y,h+.393),12.3 if library else 9.1,(1,.862,.618),.019)
        lathe(shade,(x,y,h),[(.276,.176),(.312,.152),(.38,.124),(.48,.099),(.52,.094)],64,False)
        for z,r in [(.276,.177),(.52,.095)]:
            lathe(brass,(x,y,h),[(z-.003,r),(z+.003,r)],64,False)
        rod(brass,(x,y,h+.429),(x,y,h+.539),.004)
        ball(brass,x,y,h+.544,.011)
        light((x,y,h+.256),12,warm,.08)
        light((x,y,h+.55),5,warm,.06)

    def books(x,y,z,span):
        end=x+span
        # Bound page blocks sit behind a round spine. Shear the entire group
        # around the bottom edge when a few books lean into a gap.
        sets=random.Random(741+int(1000*z))
        if library:
            wear=random.Random(884+int(1000*z)+int(590*x))
        remaining=0
        while x<end-.038:
            w=min(end-x,rnd(.028,.071))
            h=rnd(.183,.278)
            yy=y+rnd(-.029,.016)
            binding=pick(covers)
            lean=rnd(.062,.153) if rnd(0,1)<.094 and x+w+.062<end else 0
            if library:
                # A short run shares calf, height and tooling. Leave occasional
                # gaps between publishers and let singles lean into the space.
                if not remaining:
                    remaining=sets.choice([1,1,1,2,2,3,4,5,6])
                    series=remaining>1
                    stock=sets.choice(covers)
                    size=sets.uniform(.151,.278)
                    spine_width=sets.uniform(.026,.065)
                    stamp=sets.randrange(4)
                    panel_color=sets.choice([covers[2],covers[0],stock])
                    setback=sets.uniform(-.049,.055)
                    stock_depth=sets.uniform(.159,.207)
                remaining-=1
                binding=stock
                h=size+sets.uniform(-.013,.009)
                w=min(end-x,spine_width*sets.uniform(.82,1.12))
                yy=y+setback+sets.uniform(-.013,.016)
                lean=0 if series or end-x<.135 else sets.choice([0,0,.093,.142,.182])
                foil=wear.choice([dim_foil,dim_foil,gilt,blind])
                if wear.random()<.13:
                    binding=wear.choice(covers)
            first=len(s.objects)
            cx=x+w/2
            d=rnd(.149,.196)
            if library:
                d=stock_depth+sets.uniform(-.005,.005)
            front=yy-d*.5
            box(pick(page_stock),cx,yy+.005,z+h*.5,w-.006,d-.006,h-.008,.0015)
            for side in (-1,1):
                box(binding,cx+side*(w*.5-.002),yy,z+h*.5,.003,d,h,.00075)
            def spine_patch(mat,lo,hi,thickness,span=.5):
                verts,faces=[],[]
                for k in range(13):
                    q=(k/6-1)*span
                    depth=front-(.011+thickness)*math.sqrt(1-3.89*q*q)-thickness*.36
                    for level in (lo,hi):
                        verts.append((cx+w*q,depth,z+level*h))
                    if k:
                        i=2*k
                        faces.append((i-2,i,i+1,i-1))
                spine=mesh(mat,verts,faces)
                for f in spine.data.polygons:
                    f.use_smooth=True
            spine_patch(binding,0,1,0)
            style=pick([0,1,2,3])
            label=pick([covers[0],covers[2],covers[4],binding])
            if library:
                style,label=stamp,panel_color
                # Recessed page edges and intermittent polished wear at the head.
                for j in range(wear.randrange(2,6)):
                    xx=cx+wear.uniform(-.37,.37)*w
                    box(wear.choice(page_stock),xx,yy+.004,z+h-.0037,.0012,d-.01,.0008)
                if wear.random()<.49:
                    bx=cx+wear.choice([-1,1])*(w*.5-.004)
                    box(wear.choice([gilt,oak,blind]),bx,front+.004,z+h-.006,.002,.015,.005,.0006)
                # Headcaps, silk headbands and rubbed spine corners.
                for edge in (.012,.988):
                    spine_patch(sets.choice([foil,binding,oak]),edge-.008,edge+.008,.00136)
                for j in range(sets.randint(1,5)):
                    v=sets.uniform(.02,.981)
                    spine_patch(sets.choice([oak,binding,foil]),v,v+.003,.00063,sets.uniform(.11,.394))
                if series:
                    for tick in range(1+remaining%4):
                        tx=cx+(tick-remaining%4*.5)*.003
                        box(foil,tx,front-.0112,z+h*.259,.001,.0007,.007)
            if style:
                spine_patch(label,.636,.826,.00041,.455)
            for band in [(.066,.174,.611,.855,.95),(.11,.38,.601,.833,.92),(.044,.627,.846,.943),(.15,.581,.817)][style]:
                spine_patch(binding,band-.014,band+.012,.00167)
                if library:
                    if wear.random()<.84:
                        spine_patch(foil,band-.003,band+.003,.0021,wear.uniform(.39,.5))
                    if style==2:
                        spine_patch(foil,band+.015,band+.018,.00047,.449)
                else:
                    spine_patch(brass if style!=2 else gilt,band-.004,band+.003,.0021)
            if style!=2:
                for line in range(pick([2,3,4])):
                    v=.774-.033*line
                    if library:
                        spine_patch(foil,v,v+.006,.00093,rnd(.122,.361))
                    else:
                        spine_patch(gilt,v,v+.008,.00093,rnd(.122,.361))
            if style==1:
                for level in (.283,.483):
                    if library:
                        ball(foil,cx,front-.011,z+level*h,w*.092,(.9,.19,1.28))
                    else:
                        ball(gilt,cx,front-.011,z+level*h,w*.116,(.9,.19,1.28))
            if lean:
                pivot=Matrix.Translation((cx,yy,z))
                if library:
                    pivot=Matrix.Translation((cx+w/2,yy,z))
                tilt=pivot @ Matrix.Rotation(lean,4,'Y') @ pivot.inverted()
                for part in list(s.objects)[first:]:
                    part.matrix_basis=tilt @ part.matrix_basis
            x+=w+lean*h+rnd(.0001,.0027)
            if library and rnd(0,1)<.075:
                x+=rnd(.009,.026)

    def curtain(x,y,width,h,m):
        vs=[]
        fs=[]
        for k in range(21):
            t=k/20
            for j in range(111):
                vs.append((x+width*(j/110-.5)*(.87+.13*cos(t*6)),y+.045*cos(j*.57+t)+.018*sin(j*.97+t),t*h))
                if k and j:
                    a=k*111+j
                    fs.append((a-112,a-111,a,a-1))
        o=mesh(m,vs,fs)
        if library:
            # Measure the width along the pleats. This keeps the pattern at a
            # consistent scale as the cloth turns toward and away from the light.
            weave=o.data.attributes.new(name='Cloth span',type='FLOAT',domain='POINT')
            for k in range(21):
                length=x*1.13
                for j in range(111):
                    i=111*k+j
                    if j:
                        length+=math.dist(vs[i-1],vs[i])
                    weave.data[i].value=length
        for f in o.data.polygons:
            f.use_smooth=True

    def rug(m):
        # Inlaid wool motifs follow the surface of the pile. Each yarn colour is
        # one mesh, including the guard stripes, border rosettes, and field vines.
        box(m,0,.16,.004,3.49,3.3,.009,.004)
        rug_rng=random.Random(46)
        palette=[(.064,.035,.022),(.341,.172,.079),(.478,.337,.213),(.106,.115,.074),(.225,.112,.057)]
        if library:
            palette=[(.011,.021,.026),(.264,.128,.036),(.489,.281,.104),(.048,.118,.118),(.192,.061,.014)]
        yarn=[material('Carded wool',t,.92,0,(85,92,109)) for t in palette]
        groups=[([],[]) for _ in yarn]
        def petal(x,y,a,r,w,colour,level):
            vs,fs=groups[colour]
            i=len(vs)
            for u,v in ((0,0),(.26,-.62),(.58,-1),(.82,-.59),(1,0),(.83,.59),(.57,1),(.28,.65)):
                vs.append((x+r*u*cos(a)-w*v*sin(a),y+r*u*sin(a)+w*v*cos(a),.00861+level*.000082))
            fs.append(tuple(range(i,i+8)))
        def flower(x,y,r,c,l):
            angle=rug_rng.uniform(0,pi)
            for i in range(8):
                a=angle+i*pi/4
                petal(x,y,a,r,.218*r,0,l)
                petal(x,y,a,.908*r,.157*r,c,l+1)
                petal(x,y,a+.211,.482*r,.084*r,2,l+2)
        for sign in (-1,1):
            for inset,w,c in ((.007,.012,0),(.023,.01,2),(.036,.007,1),(.104,.119,0),
                              (.173,.008,1),(.185,.006,2),(.196,.009,0),(.21,.006,1)):
                box(yarn[c],sign*(1.745-inset),.16,.00859,w,3.3-2*inset+w,.00016)
                box(yarn[c],0,.16+sign*(1.65-inset),.00859,3.49-2*inset-w,w,.00016)
            for j in range(-15,16):
                flower(sign*1.642,.16+j*.102,.052,1 if j%2 else 2,2)
                flower(j*.103,.16+sign*1.545,.049,2 if j%2 else 1,2)
        pitch=.192 if home else .328
        for j in range(-7,8):
            for i in range(-8,9):
                x=pitch*(i+(j%2)*.5)
                y=pitch*j+.16
                if abs(x)>1.46 or abs(y-.16)>1.351: continue
                for side in (-1,1):
                    angle=math.atan2(1,side*.5)
                    if abs(x+pitch*.5*side)>1.506 or y+pitch>1.593: continue
                    for k in range(7):
                        u=k/7
                        px=x+pitch*(side*.5*u+.076*sin(2*pi*u))
                        py=y+pitch*u
                        a=math.atan2(1,.5*side+.47*cos(2*pi*(u+.071)))
                        petal(px,py,a,pitch*.205,pitch*.016,3,1)
                        if 1<=k<=5:
                            petal(px,py,a+(-1)**k*1.31,pitch*.204,pitch*.046,3 if k%2 else 4,2)
                            petal(px,py,a+(-1)**k*1.31,pitch*.164,pitch*.019,2,3)
                    flower(x+pitch*.25*side,y+.5*pitch,.13*pitch,1,4)
                flower(x,y,pitch*(.368 if j%2 else .29),1 if i%2 or library else 4,4)
        if home:
            for side in (-1,1):
                for i in range(-23,24):
                    x=i*.063
                    for sign in (-1,1):
                        petal(x,.16+side*1.427,-side*pi/2+sign*.68,.048,.009,3,2)
                        petal(x,.16+side*1.427,-side*pi/2+sign*.68,.037,.004,2,3)
                    if i%2==0:
                        flower(x,.16+side*1.39,.026,1,3)
            # Secondary palmettes, countercurves and guard leaves between the
            # primary diamonds. Their outlines and fills sit in the same pile.
            for j in range(-7,7):
                for i in range(-8,8):
                    x=pitch*(i+.5*(1-j%2))
                    y=.16+j*pitch
                    if abs(x)>1.41 or abs(y-.16)>1.339: continue
                    c=rug_rng.choice([1,2,3,4])
                    for side in (-1,1):
                        for k in range(12):
                            u=k/11
                            a=pi*(u-.5)
                            px=x+side*(.069-.036*cos(a))
                            py=y+.078*sin(a)
                            angle=math.atan2(.078*cos(a),side*.036*sin(a))
                            petal(px,py,angle,.018,.003,0,1)
                            if k%2:
                                petal(px,py,angle+side*1.22,.029,.008,c,2)
                                petal(px,py,angle+side*1.22,.022,.003,2,3)
                    flower(x,y,.046,c,4)
                    for side in (-1,1):
                        petal(x,y+.028*side,pi/2*side,.052,.014,3,3)
                        petal(x,y+.031*side,pi/2*side,.041,.008,2,4)
        if library:
            # Alternating split leaves fill the gaps between medallions.
            fringe=random.Random(972)
            for j in range(-4,4):
                for i in range(-4,5):
                    x=pitch*(i+.5*(1-j%2))
                    y=.16+(j+.015)*pitch
                    if abs(x)>1.4 or abs(y-.16)>1.22: continue
                    for side in (-1,1):
                        for k in range(10):
                            v=.1*k
                            t=pi*(v-.5)
                            a=math.atan2(.149*cos(t),.072*side*sin(t))
                            px=x+side*(.095-.072*cos(t))
                            py=y+.149*sin(t)
                            petal(px,py,a,.048,.006,1,1)
                            if k%2:
                                petal(px,py,a+side*1.28,.068,.017,fringe.choice((1,3,4)),2)
                                petal(px,py,a+side*1.28,.051,.006,2,3)
                    flower(x,y,.041,4,4)
        for fabric,(verts,faces) in zip(yarn,groups):
            if verts:
                mesh(fabric,verts,faces)

    page_stock=[material('Book edges',c,.79,0,(2,2,88)) for c in
                [(.223,.154,.084),(.472,.329,.161),(.322,.211,.109)]]
    gilt=material('Aged leaf',(.56,.272,.062),.531,.54,grain=(45,42,36))
    covers=[material('Morocco',color,.54,0,(32,32,32)) for color in
            [(.069,.012,.007),(.135,.046,.019),(.026,.014,.009),(.125,.072,.031),(.041,.054,.029),(.035,.029,.022)]]
    if library:
        s.view_settings.exposure=0
        s.view_settings.look="AgX - Medium High Contrast"
        s.world.color=(.0022,.0017,.0014)
    elif upright:
        s.view_settings.exposure=.60
        s.view_settings.look='AgX - High Contrast'
        glare.inputs['Strength'].default_value=.05
        s.world.color=(.62,.62,.62)
        violin_from=len(s.objects)
        set_down=Matrix.Translation((.145,-.07,-.036)) @ Matrix.Translation((.268,.14,1.281)) @ Matrix.Rotation(.072,4,'Y') @ Matrix.Translation((-.268,-.14,-1.281))
        varnish=cabinet('Violin flame maple',(.196,.030,.005),'X',.32)
        varnish.node_tree.nodes['Principled BSDF'].inputs['Coat Weight'].default_value=.18
        platevarnish=cabinet('Violin quartered spruce',(.155,.021,.003),'X',.28)
        platevarnish.node_tree.nodes['Principled BSDF'].inputs['Coat Weight'].default_value=.23
        # Violin ribs, plates, neck and fittings share the slope of the support.
        violin_start=len(s.objects)
        outline=[(.066,0),(.072,.036),(.086,.057),(.113,.078),(.146,.083),(.177,.075),
                 (.193,.08),(.196,.067),(.21,.055),(.233,.051),(.25,.057),(.263,.08),
                 (.267,.088),(.277,.085),(.309,.102),(.343,.104),(.38,.092),(.408,.063),(.422,.026),(.424,0)]
        body=[(x,-y) for x,y in outline]+outline[-2:0:-1]
        varnish.node_tree.nodes['Principled BSDF'].inputs['Specular IOR Level'].default_value=.20
        # Dense Catmull-Rom interpolated violin outline and continuous arch.
        # The upper and lower plates actually curve to the ribs rather than slabs.
        nbody=len(body); mold=[]
        for i in range(nbody):
            p0,p1,p2,p3=(np.array(body[k%nbody]) for k in (i-1,i,i+1,i+2))
            for t in np.linspace(0,1,6,endpoint=False):
                mold.append(tuple(.5*((2*p1)+(-p0+p2)*t+(2*p0-5*p1+4*p2-p3)*t*t+(-p0+3*p1-3*p2+p3)*t*t*t)))
        ribs=prism(varnish,(0,.14,1.302),[(.244+(x-.244)*.981,y*.962) for x,y in mold],.031,.00075)
        def arched_plate(upper):
            N=len(mold); pts=[]; faces=[]; zbase=1.3205 if upper else 1.2835; sign=1 if upper else -1
            for j,u in enumerate(np.linspace(.011,1,20)):
                for x,y in mold:
                    x2=.244+(x-.244)*u; y2=y*u
                    h=.0060*(1-u*u)**1.5+.0023*sin(pi*u)**2
                    pts.append((x2,.14+y2,zbase+sign*h))
            for j in range(19):
                for i in range(N):
                    k=(i+1)%N; f=(j*N+i,j*N+k,(j+1)*N+k,(j+1)*N+i)
                    faces.append(f[::-1] if upper else f)
            faces.append(tuple(range(N)) if upper else tuple(range(N))[::-1])
            o=mesh(platevarnish if upper else varnish,pts,faces)
            smooth_by_angle(o,.7);o.modifiers.new('Spruce plate thickness','SOLIDIFY').thickness=.0028
        arched_plate(True);arched_plate(False)
        for zz in (1.2835,1.3205):
            cord(varnish,[(x,.14+y,zz) for x,y in mold],.0018,True)
        box(varnish,-.011,.14,1.302,.167,.026,.027,.005)
        prism(ebony,(0,.14,1.324),[(-.092,-.012),(.197,-.023),(.197,.023),(-.092,.012)],.008,.002)
        rod(varnish,(-.093,.14,1.308),(-.16,.14,1.285),.013)
        for side in (-1,1):
            ball(varnish,-.164,.14+side*.009,1.285,.021,(1,.54,1))
            ball(oak,-.164,.14+side*.02,1.285,.008)
        # Bridge feet, waist and crowned string support.
        for side in (-1,1):
            box(linen,.261,.14+side*.016,1.327,.008,.011,.008,.002)
            rod(linen,(.261,.14+.016*side,1.328),(.261,.14+.006*side,1.348),.0038)
            rod(linen,(.261,.14+.006*side,1.348),(.261,.14+.018*side,1.36),.0031)
        box(linen,.261,.14,1.36,.006,.041,.005,.002)
        box(ebony,.377,.14,1.331,.089,.036,.014,.006)
        ball(ebony,.392,.091,1.333,.039,(1,.79,.18))
        for i in range(4):
            y=.131+i*.006
            rod(brass,(-.092,y,1.328),(.261,y,1.362),.00069)
            rod(brass,(.261,y,1.362),(.363,y,1.339),.00069)
            x=-.137+.012*i
            rod(ebony,(x,.113,1.3),(x,.167,1.3),.003)
            ball(ebony,x,.11 if i%2 else .17,1.3,.008,(1,.63,1.3))
        # Tilt all components as one rigid instrument around the contact point.
        pivot=Vector((.268,.14,1.281))
        slope=Matrix.Translation(pivot) @ Matrix.Rotation(-.155,4,'Y') @ Matrix.Translation(-pivot)
        for piece in list(s.objects)[violin_start:]:
            piece.matrix_basis=slope @ piece.matrix_basis
        for piece in list(s.objects)[violin_from:]: piece.matrix_basis=set_down @ piece.matrix_basis
    else:
        s.view_settings.exposure=.396 if upright else -1.384
        s.view_settings.look="AgX - High Contrast"
        wall=.613 if upright else 2.68
        def wall_run(m,y,z,d,h,b=0):
            for x,w in ([(.54,6)] if home else [(-4.17,4.0),(1.077,4.28)]):
                box(m,x,y,z,w,d,h,b)
        wall_run(plaster,wall,1.9,.15,3.8)
        for z,b,d in [(.05,.10,.031),(.116,.029,.041),(.138,.015,.03)]:
            wall_run(cream,wall-.08,z,d,b,.004)
        if home:
            rug(material('Fawn wool',(.209,.137,.084),.83,0,(69,69,69)))
            box(cream,0,wall-.168,.373,5,.398,.741,.012)
            for x in (-2.15,-1.64,-1.13,-.62,-.11,.4,.91,1.42,1.93):
                box(plaster,x,wall-.367,.373,.495,.063,.674,.009)
                box(cream,x,wall-.404,.373,.424,.029,.59,.009)
                ball(brass,x+.157,wall-.443,.578,.019)
            for side in (-1,1):
                x=side*1.295
                for off in (-.437,.437):
                    box(cream,x+off,wall-.195,1.72,.067,.375,1.968,.008)
                for row in range(5):
                    z=.754+row*.466
                    box(cream,x,wall-.194,z,.91,.367,.045,.006)
                    if row%2:
                        books(x-.34,wall-.186,z+.023,.38)
                    # Mix bowls, handled urns, stacked folios, and specimen pots.
                    celadon=material('Crackle glaze',(.234,.239,.169),.344,0,(31,31,34),coat=.23)
                    salt=material('Salt glaze',(.453,.354,.223),.529,0,(11,17,17),coat=.11)
                    zb=z+.024
                    for col in range(1 if row%2 else 3):
                        # Leave a clear bay for the book runs, turned wood and stacked saucers.
                        offsets=[(.283,-.028,-.283),(.282,),(.226,.031,-.265),(.308,),(.303,.002,-.26)]
                        xx=x+offsets[row][col]+.007*sin(side*2.1+row+col*2)
                        yy=wall-.229+rnd(-.035,.017)
                        if (row+col+(1 if side>0 else 0))%5==0:
                            for j in range(3):
                                box(pick(covers),xx,yy,zb+.019+j*.037,.192,.184,.036,.004).rotation_euler.z=rnd(-.06,.06)
                            zb+=.112
                        r=rnd(.054,.098)*(1+.136*sin(side*4+col+row))
                        r=min(r,.087)
                        h=rnd(1.53,2.88)*r
                        if row==2 and col==1:
                            h*=1.24
                        kind=pick([0,1,2,3])
                        profiles=[[(0,.57),(.07,.71),(.38,1),(.66,.94),(.82,.49),(.96,.43),(1,.51)],
                                  [(0,.62),(.08,.67),(.2,.85),(.38,.98),(.453,.99)],
                                  [(0,.43),(.08,.46),(.26,.92),(.46,1),(.63,.42),(.78,.21),(1,.223)],
                                  [(0,.72),(.49,.92),(.57,.98),(.66,.94)]]
                        finish=pick([oak,salt,celadon,cream,brass])
                        if finish==brass and row==0: finish=celadon
                        profile=profiles[kind]
                        top,lip=profile[-1]
                        lathe(finish,(xx,yy,zb),[(a*h,b*r) for a,b in profile+[(top,lip-.084),(top-.18,lip-.17)]],32,False)
                        if kind==3:
                            for leaf in range(17):
                                stem=Vector((xx,yy,zb+h*.6))
                                end=stem+Vector((rnd(-.088,.088),rnd(-.089,.089),rnd(.049,.14)))
                                rod(covers[4],stem,end,.0016,5)
                                ball(covers[4],*end,.038,(.53,.175,1)).rotation_euler=(end-stem).to_track_quat('Z','Y').to_euler()
                        zb=z+.024
            box(oak,0,wall-.134,1.66,1.433,.086,1.63,.014)
            box(linen,0,wall-.19,1.66,1.394,.036,1.593)
            for i in range(24):
                box(pick([plaster,oak,cream,linen,black]),rnd(-.55,.55),wall-.217-i*.001,rnd(1.19,2.19),rnd(.03,.25),.002,rnd(.043,.51))
            # Arched windows and a sofa to the left.
            window_start=len(s.objects)
            sky=material('Daylight',(.613,.78,.943),glow=4.81)
            box(sky,-6.8,6,1.5,.03,22,11).visible_shadow=False
            for i in range(3):
                yy=1.723-i*1.25
                for j in range(-2,3):
                    rod(ebony,(-2.477,yy+j*.27,.12),(-2.477,yy+j*.27,1.36),.009 if abs(j)<2 else .031)
                for j in range(4):
                    rod(ebony,(-2.477,yy-.546,.28+j*.36),(-2.477,yy+.546,.28+j*.36),.009)
                pts=[(-2.48,yy+.55*cos(i*pi/48),1.36+.55*sin(i*pi/48)) for i in range(49)]
                # Outer arch mouldings are added with the plaster reveals.
                for j in range(1,6):
                    rod(ebony,(-2.48,yy+.204*cos(pi*j/6),1.36+.204*sin(pi*j/6)),pts[8*j],.009)
            window_parts=list(s.objects)[window_start:]
            box(linen,-1.838,.727,.322,.868,2.33,.31,.066)
            box(linen,-2.13,.727,.64,.331,2.327,.638,.105)
            # Arm rolls and seat pads are built below with their sewn edges.
            backrests=[]
            for j in range(3):
                y=.134+j*.596
                # Reserve the placement for the cushion mesh after curve creation.
                backrests.append((pick([linen,cream,covers[-2]]),y,rnd(-.3,.3),rnd(-.21,.21)))
            light((-2.42,.318,1.362),161,(.85,.925,1),3.42,(0,.318,1.362),1.85).visible_glossy=False
            light((-2.02,1.92,2.66),44,(1,.84,.72),.52,(0,0,.163))
        else:
            # Two framed works, shaded reading light, printed volumes and violin.
            for x,z,w,h in [(-.124,1.635,.48,.686),(.458,1.78,.353,.413)]:
                box(oak,x,.509,z,w,.047,h,.004)
                box(cream,x,.483,z,w-.032,.013,h-.032)
                box(linen,x,.474,z,w*.58,.006,h*.54)
                ball(covers[-2],x+.02,.464,z+.028,.052,(1,.06,1))
            x=1.309
            rod(brass,(x,.074,0),(x,.074,1.536),.014)
            rod(oak,(x,.074,.207),(x,.074,1.089),.021)
            rod(brass,(x,.074,.002),(x,.074,.039),.176)
            lathe(material('Lampshade',(.84,.61,.392),glow=.56),(x,.074,1.245),[(0,.219),(.29,.213)],64,False)
            light((x,.074,1.245),3,warm,.119)
            rod(brass,(-.496,.152,1.196),(-.496,.152,1.219),.089)
            rod(brass,(-.496,.152,1.21),(-.426,.154,1.521),.007)
            lathe(cream,(-.427,.149,1.521),[(-.112,.072),(-.068,.069),(0,.021)],48,False).rotation_euler.y=-.59
            spine_angles=[]
            # Stagger the leading edges to support the sloped violin back.
            for j in range(3):
                cover=pick(covers)
                yaw=rnd(-.04,.04) if j<2 else .002
                spine_angles.append(yaw)
                x=.245+j*.067
                for material_layer,off,thick,span,deep in [(cover,-.011,.004,.295,.197),
                        (paper,0,.018,.288,.193),(cover,.011,.004,.295,.197)]:
                    box(material_layer,x,.169,1.21+.026*j+off,span,deep,thick,.001).rotation_euler.z=yaw
                box(cover,x+.098*sin(yaw),.169-.098*cos(yaw),1.21+.026*j,.295,.009,.026,.004).rotation_euler.z=yaw
            varnish=material('Maple varnish',(.21,.031,.004),.27,0,(1,17,2),coat=.55)
            # Violin ribs, plates, neck and fittings share the slope of the support.
            violin_start=len(s.objects)
            outline=[(.066,0),(.072,.036),(.086,.057),(.113,.078),(.146,.083),(.177,.075),
                     (.193,.08),(.196,.067),(.21,.055),(.233,.051),(.25,.057),(.263,.08),
                     (.267,.088),(.277,.085),(.309,.102),(.343,.104),(.38,.092),(.408,.063),(.422,.026),(.424,0)]
            body=[(x,-y) for x,y in outline]+outline[-2:0:-1]
            prism(varnish,(0,.14,1.302),body,.034,.002)
            for z in (1.283,1.321):
                prism(varnish,(0,.14,z),body,.005,.0015)
            box(varnish,-.011,.14,1.302,.167,.026,.027,.005)
            prism(ebony,(0,.14,1.324),[(-.092,-.012),(.197,-.023),(.197,.023),(-.092,.012)],.008,.002)
            rod(varnish,(-.093,.14,1.308),(-.16,.14,1.285),.013)
            for side in (-1,1):
                ball(varnish,-.164,.14+side*.009,1.285,.021,(1,.54,1))
                ball(oak,-.164,.14+side*.02,1.285,.008)
            # Bridge feet, waist and crowned string support.
            for side in (-1,1):
                box(linen,.261,.14+side*.016,1.327,.008,.011,.008,.002)
                rod(linen,(.261,.14+.016*side,1.328),(.261,.14+.006*side,1.348),.0038)
                rod(linen,(.261,.14+.006*side,1.348),(.261,.14+.018*side,1.36),.0031)
            box(linen,.261,.14,1.36,.006,.041,.005,.002)
            box(ebony,.377,.14,1.331,.089,.036,.014,.006)
            ball(ebony,.392,.091,1.333,.039,(1,.79,.18))
            for i in range(4):
                y=.131+i*.006
                rod(brass,(-.092,y,1.328),(.261,y,1.362),.00069)
                rod(brass,(.261,y,1.362),(.363,y,1.339),.00069)
                x=-.137+.012*i
                rod(ebony,(x,.113,1.3),(x,.167,1.3),.003)
                ball(ebony,x,.11 if i%2 else .17,1.3,.008,(1,.63,1.3))
            # Tilt all components as one rigid instrument around the contact point.
            pivot=Vector((.268,.14,1.281))
            slope=Matrix.Translation(pivot) @ Matrix.Rotation(-.155,4,'Y') @ Matrix.Translation(-pivot)
            for piece in list(s.objects)[violin_start:]:
                piece.matrix_basis=slope @ piece.matrix_basis
            # Coil-woven basket and soft instrument case
            basket=material('Seagrass',(.47,.239,.071),.68,0,(48,48,48))
            for j in range(23):
                lathe(basket,(.949,-.03,.015+j*.016),[(-.009,.139),(0,.149),(.009,.139)],60,False)
            for i in range(42):
                rod(linen,(.949+.146*cos(i*.15),-.03+.146*sin(i*.15),.01),(.949+.146*cos(i*.15),-.03+.146*sin(i*.15),.376),.004)
            box(leather,.884,.24,.33,.27,.148,.671,.071).rotation_euler.y=-.153
            light((-1.746,.828,1.29),29,(.982,.942,.878),.599,(.074,-.468,.18),1.355).visible_glossy=False
        light((1.506,-1.1,2.364),21 if upright else 34,(1,.843,.637),.739,(0,0,.86),1.54)
        light((-.64,-2.47,1.486),17 if upright else 28,(.85,.89,1),2.17,(0,0,.82),.63)


    if upright:
        # Solved from the photo (2400 x 3600). The frame covers its rows 730 to 3290
        # and continues the room to both sides.
        camera_at=Vector((2.345,-2.382,1.070))
        YAW,FOCAL,HORIZON,INSET=math.radians(-37.42),3563,1782,.62
        RIGHT=Vector((cos(YAW),-sin(YAW),0)); AHEAD=Vector((sin(YAW),cos(YAW),0)); UP=Vector((0,0,1))
        def ray(px,py): return AHEAD+RIGHT*((px-1200)/FOCAL)+UP*((HORIZON-py)/FOCAL)
        def on(px,py,y):
            d=ray(px,py)
            return camera_at+d*((y-camera_at.y)/d.y)
        FRAME=2560*16/9
        portrait(camera_at,camera_at+AHEAD,36*FOCAL/FRAME,3.2)
        camera.data.shift_x=(FRAME/2-1200-INSET*(FRAME-2400))/FRAME
        camera.data.shift_y=-(2010-HORIZON)/FRAME
        camera.rotation_euler=Matrix((RIGHT,UP,-AHEAD)).transposed().to_euler()
        camera.data.dof.focus_distance=3.0
    else:
        # Solved from the reference. Rays are addressed in a 768 x 512 window with
        # its principal point on the horizon. The sixteen by nine frame continues
        # the room on both sides, mostly to the right.
        camera_at=Vector((-.417,-3.629,1.274))
        YAW,ROLL,FOCAL,HORIZON,INSET=math.radians(3),.0097,980,196,.25
        RIGHT=Vector((cos(YAW),-sin(YAW),0)); AHEAD=Vector((sin(YAW),cos(YAW),0)); UP=Vector((0,0,1))
        RU=RIGHT*cos(ROLL)-UP*sin(ROLL); UU=UP*cos(ROLL)+RIGHT*sin(ROLL)
        def ray(px,py): return AHEAD+RU*((px-384)/FOCAL)+UU*((HORIZON-py)/FOCAL)
        def on(px,py,y):
            d=ray(px,py)
            return camera_at+d*((y-camera_at.y)/d.y)
        FRAME=512*16/9
        portrait(camera_at,camera_at+AHEAD,36*FOCAL/FRAME,8)
        camera.data.shift_x=(FRAME/2-384-INSET*(FRAME-768))/FRAME
        camera.data.shift_y=-(256-HORIZON)/FRAME
        camera.rotation_euler=Matrix((RU,UU,-AHEAD)).transposed().to_euler()
        camera.data.dof.focus_distance=3.55


    # Mouldings, scrollwork, inlay, cording, and hand-woven cane.
    def lettering(m,pos,txt,size,rot=0):
        c=bpy.data.curves.new('Inscription','FONT')
        c.body=txt
        c.align_x='CENTER'
        c.size=size
        c.extrude=.00025
        c.materials.append(m)
        obj('Inscription',c,pos).rotation_euler=(pi/2,0,rot)

    if upright:
        violin_from=len(s.objects)
        # Curling sound holes with round eyes, double purfling and end pin.
        for side in (-1,1):
            for shift in (.032,.037):
                line=[slope @ Vector((x,.14+side*(shift+.009*sin(5.71*(x-.215)/.074)),1.324))
                      for x in np.linspace(.215,.289,29)]
                cord(ebony,line,.0018)
                for end in (line[0],line[-1]):
                    ball(ebony,*end,.0032,(1,1,.26))
            cord(oak,[slope @ Vector((x,.14+side*y,1.318)) for x,y in outline],.0014)
        ball(ebony,*(slope @ Vector((.426,.14,1.303))),.005)
        # A routed volute and chamfered pegs on the instrument.
        for side in (-1,1):
            scroll=[slope @ Vector((-.164+(.019-.00148*t)*cos(t),.14+side*.0206,1.285+(.019-.00148*t)*sin(t))) for t in np.linspace(0,3.4*pi,72)]
            cord(varnish,scroll,.00197)
        for i in range(4):
            nut=slope @ Vector((-.135+.012*i,.106 if i%2 else .174,1.3))
            ball(brass,*nut,.00186)
        for j in range(2):
            a=slope @ Vector((.247+j*.028,.114,1.326))
            b=slope @ Vector((.258+j*.006,.114,1.361))
            rod(paper,a,b,.0028)
        for z in (1.281,1.324):
            cord(ebony,[slope @ Vector((x,.14+y*.965,z)) for x,y in body],.00085,True)
        for piece in list(s.objects)[violin_from:]: piece.matrix_basis=set_down @ piece.matrix_basis


    def home_upright():
        """Living room laid out from the photo's own perspective. Dimensions come
        from unprojecting its pixels, so the piano, doorway and lamp agree."""
        dice=random.Random(7)
        def since(start): return list(s.objects)[start:]
        def away(px,py,depth): return camera_at+ray(px,py)*depth
        WALL,CEIL=.5,2.449
        IN0,IN1,HEAD=-2.69,-1.17,2.035        # doorway, inside faces
        HX=-3.275                              # plane of the entrance wall
        paint=material('Blue grey paint',(.46,.52,.535),.82,0,(240,240,240))
        nt=paint.node_tree
        cloud=nt.nodes.new('ShaderNodeTexNoise')
        cloud.inputs['Scale'].default_value=6.8
        cloud.inputs['Detail'].default_value=6
        nt.links.new(nt.nodes.new('ShaderNodeTexCoord').outputs['Object'],cloud.inputs[0])
        tones=nt.nodes.new('ShaderNodeValToRGB')
        for e,x,col in zip(tones.color_ramp.elements,(.28,.72),((.308,.346,.355,1),(.333,.372,.383,1))):
            e.position=x; e.color=col
        nt.links.new(cloud.outputs[0],tones.inputs[0])
        micro=nt.nodes.new('ShaderNodeTexNoise'); micro.inputs['Scale'].default_value=230; micro.inputs['Detail'].default_value=3.5; micro.inputs['Roughness'].default_value=.75
        nt.links.new(nt.nodes.new('ShaderNodeTexCoord').outputs['Object'],micro.inputs[0])
        pigment=nt.nodes.new('ShaderNodeValToRGB'); pigment.color_ramp.elements[0].color=(.67,.70,.73,1); pigment.color_ramp.elements[1].color=(1.16,1.14,1.12,1)
        nt.links.new(micro.outputs[0],pigment.inputs[0]); mix=nt.nodes.new('ShaderNodeMixRGB'); mix.blend_type='MULTIPLY'; mix.inputs[0].default_value=.25
        nt.links.new(tones.outputs[0],mix.inputs[1]); nt.links.new(pigment.outputs[0],mix.inputs[2]); nt.links.new(mix.outputs[0],nt.nodes['Principled BSDF'].inputs['Base Color'])
        nt.nodes['Bump'].inputs['Strength'].default_value=.26; nt.nodes['Bump'].inputs['Distance'].default_value=.00027
        trim=material('Satin trim',(.86,.835,.80),.36)
        white=material('Ceiling white',(.84,.79,.75),.86)
        straw=material('Hall yellow',(.78,.57,.215),.8,0,(150,150,150))
        enamel=material('Door enamel',(.68,.69,.68),.4)
        # ------------------------------------------------------------------ shell
        def flat(m,x0,x1,y0,y1,z0,z1): return box(m,(x0+x1)/2,(y0+y1)/2,(z0+z1)/2,x1-x0,y1-y0,z1-z0)
        flat(paint,IN1,4.6,WALL,WALL+.12,0,CEIL); flat(paint,HX-.15,IN0,WALL,WALL+.12,0,CEIL); flat(paint,IN0,IN1,WALL,WALL+.12,HEAD,CEIL)
        flat(white,HX-.1,4.6,-4.2,3.4,CEIL,CEIL+.05)
        # Crown: bed mould, cove and cap in one extruded section
        crown=[(0,2.362),(-.012,2.362),(-.016,2.374)]+[(-.016-.052*(1-cos(a)),2.376+.05*sin(a)) for a in np.linspace(0,pi/2,9)]+[(-.074,2.428),(-.08,2.432),(-.084,CEIL+.01),(0,CEIL+.01)]
        side_profile(trim,.6,[(WALL+y,z) for y,z in crown],8.0,.0012)
        base=[(0,0),(-.017,0),(-.017,.168),(-.013,.178),(-.013,.186),(-.007,.198),(0,.2)]
        def skirting(x0,x1): side_profile(trim,(x0+x1)/2,[(WALL+y,z) for y,z in base],x1-x0,.001)
        skirting(IN1+.075,4.6); skirting(HX,IN0-.075)
        # Return register set into the skirting
        vent_start=len(s.objects)
        dark_=material('Vent recess',(.18,.166,.151),.72)
        for x0,x1 in ((.98,1.33),(1.395,1.745)):
            flat(dark_,x0,x1,WALL-.0185,WALL-.0165,.045,.168)
            for k in range(15):
                b=box(trim,(x0+x1)/2,WALL-.021,.049+k*.0083,x1-x0,.0085,.0016); b.rotation_euler.x=.35
            for x in (x0-.004,x1+.004): flat(trim,x-.006,x+.006,WALL-.026,WALL-.014,.036,.176)
            for z in (.04,.172): flat(trim,x0-.01,x1+.01,WALL-.026,WALL-.014,z-.006,z+.006)
        vent_parts=since(vent_start)
        # Cased opening
        for side,x in ((-1,IN0),(1,IN1)):
            a,b=sorted((x,x+side*.075))
            flat(trim,a,b,WALL-.02,WALL,0,HEAD+.0); flat(trim,b-.012 if side>0 else a,b if side>0 else a+.012,WALL-.03,WALL,0,HEAD+.083)
            flat(trim,*sorted((x,x+side*.02)),WALL-.012,WALL+.14,0,HEAD+.02)
            flat(trim,a,b,WALL+.12,WALL+.14,0,HEAD+.08)
        flat(trim,IN0-.075,IN1+.075,WALL-.02,WALL,HEAD,HEAD+.075); flat(trim,IN0-.075,IN1+.075,WALL-.03,WALL,HEAD+.071,HEAD+.083)
        flat(trim,IN0,IN1,WALL-.012,WALL+.14,HEAD-.0,HEAD+.02)
        # ------------------------------------------------------------------- hall
        flat(straw,HX-.12,HX,WALL+.12,1.43,0,CEIL); flat(straw,HX-.12,HX,2.335,3.4,0,CEIL); flat(straw,HX-.12,HX,1.43,2.335,2.122,CEIL)
        flat(straw,HX,-.85,3.3,3.4,0,CEIL); flat(straw,-.9,-.85,WALL+.12,3.4,0,CEIL)
        flat(trim,HX,HX+.017,WALL+.12,1.43,0,.13)
        for a,b in ((1.43,1.485),(2.28,2.335)):
            flat(trim,HX-.02,HX+.018,a,b,0,2.122)
        flat(trim,HX-.02,HX+.018,1.43,2.335,2.052,2.122); flat(trim,HX-.02,HX+.026,1.42,2.345,2.112,2.126)
        # Entrance door with a shaped light, unprojected from the photo
        shape=[(1.623,1.592),(1.652,1.602),(1.682,1.624),(1.725,1.644),(1.76,1.676),(1.785,1.712),(1.805,1.755),(1.825,1.79),(1.85,1.822),(1.88,1.857),(1.92,1.888),(1.955,1.903),(1.99,1.909),(2.025,1.905),(2.05,1.889),(2.064,1.86),(2.08,1.826),(2.105,1.802),(2.142,1.79),
               (2.142,1.172),(2.112,1.150),(2.092,1.115),(2.078,1.07),(2.05,1.025),(1.726,1.027),(1.71,1.068),(1.69,1.1),(1.66,1.122),(1.623,1.133)]
        leaf=[]
        n=len(shape); cy,cz=1.883,1.46
        outer=[]
        for y,z in shape:
            # Project each point of the light onto the edge of the leaf.
            dy,dz=y-cy,z-cz; k=min((.3975/abs(dy)) if dy else 9,((2.05-cz) if dz>0 else cz-.012)/abs(dz) if dz else 9)
            outer.append((cy+dy*k,cz+dz*k))
        corners=[(1.4855,2.05),(2.2805,2.05),(2.2805,.012),(1.4855,.012)]
        V=[(HX-.006,y,z) for y,z in shape]+[(HX-.006,y,z) for y,z in outer]+[(HX-.046,y,z) for y,z in shape]
        F=[(i,(i+1)%n,n+(i+1)%n,n+i) for i in range(n)]+[(i,2*n+i,2*n+(i+1)%n,(i+1)%n) for i in range(n)]
        mesh(enamel,V,F)
        for y,z in corners:
            near_=sorted(range(n),key=lambda i:math.hypot(outer[i][0]-y,outer[i][1]-z))[:2]
            mesh(enamel,[(HX-.006,y,z)]+[(HX-.006,*outer[i]) for i in near_],[(0,1,2)])
        flat(enamel,HX-.05,HX-.0065,1.4855,1.60,.012,2.05); flat(enamel,HX-.05,HX-.0065,2.17,2.2805,.012,2.05); flat(enamel,HX-.05,HX-.0065,1.4855,2.2805,.012,1.0); flat(enamel,HX-.05,HX-.0065,1.4855,2.2805,1.93,2.05)
        cord(enamel,[(HX-.004,y,z) for y,z in shape],.007,True)
        for z in (.273,1.05,1.829):
            rod(bronze,(HX+.006,1.487,z-.05),(HX+.006,1.487,z+.05),.0075); flat(bronze,HX-.004,HX+.002,1.488,1.505,z-.05,z+.05)
        ball(hardware,HX+.05,2.215,.95,.028); rod(hardware,(HX,2.215,.95),(HX+.05,2.215,.95),.011)
        flat(oak,HX,HX+.07,1.44,2.33,0,.016)
        # Outside: bright overcast, with the blue reveal of the porch at one side
        glow=material('Porch daylight',(.97,.985,1),.9,0,glow=5.5); porch=material('Porch paint',(.25,.46,.50),.8,glow=.42)
        flat(glow,HX-.75,HX-.74,.8,3.2,.2,2.6)
        flat(porch,HX-.36,HX-.05,2.115,2.13,.9,2.1); flat(porch,HX-.36,HX-.05,1.95,2.13,1.93,1.96)
        # ------------------------------------------------------------------ floors
        tones=[(.405,.194,.064),(.48,.231,.078),(.51,.260,.092),(.44,.208,.069),(.54,.298,.108),(.33,.146,.046)]
        boards=[cabinet('Oak strip',t,'X',.294) for t in tones]
        for m in boards:
            b_=m.node_tree.nodes['Principled BSDF'].inputs; b_['Coat Weight'].default_value=.225; b_['Specular IOR Level'].default_value=.32
        y=-4.2+.0286
        while y<WALL+.1:
            x=-3.3-dice.uniform(0,1.4); lo=-3.3 if y<WALL-.02 else IN0; hi=4.4 if y<WALL-.02 else IN1
            while x<hi:
                L=dice.choice((.55,.8,1.1,1.5,1.9,2.4))*dice.uniform(.85,1.15); a,b=max(lo,x),min(hi,x+L)
                if b-a>.02: m=boards[5] if dice.random()<.075 else dice.choice(boards[:5])
                x+=L
            y+=.0572
        floor_rng=random.Random(173)
        y=-4.2
        while y<WALL+.1:
            w_=floor_rng.choice((.049,.054,.058,.063,.068)); yc=y+w_/2
            x=-3.3-floor_rng.uniform(0,1.4); lo=-3.3 if yc<WALL-.02 else IN0; hi=4.4 if yc<WALL-.02 else IN1
            seam=floor_rng.uniform(.0005,.00115)
            while x<hi:
                L=floor_rng.choice((.55,.8,1.1,1.5,1.9,2.4))*floor_rng.uniform(.85,1.15); a,b=max(lo,x),min(hi,x+L)
                if b-a>.02:
                    m=boards[5] if floor_rng.random()<.068 else floor_rng.choice(boards[:5])
                    end_gap=floor_rng.uniform(.00045,.0014)
                    box(m,(a+b)/2,yc,-.0102+floor_rng.uniform(-.00022,.00022),b-a-end_gap,w_-seam,.02,.00055)
                x+=L
            y+=w_
        flat(material('Subfloor',(.03,.016,.008),.9),-3.4,4.6,-4.2,WALL+.1,-.05,-.0202)
        stone=material('Hall tile',(.72,.68,.62),.42,0,(3,5,3)); grout=material('Grout',(.48,.44,.39),.9)
        flat(grout,HX,-.9,WALL+.08,3.3,-.03,-.0035)
        for i in range(8):
            for j in range(9):
                box(stone,HX+.155+.305*i,WALL+.235+.305*j,-.0065,.3005,.3005,.011,.0012)
        flat(boards[3],IN0,IN1,WALL+.055,WALL+.12,-.012,.006)
        # --------------------------------------------------------------------- rug
        def persian():
            W_,H_=4.3,2.6
            cream,red,blue,taupe,rose=(205,194,179),(158,66,54),(75,94,104),(146,127,114),(188,126,110)
            c=Cloth(W_,H_,860,cream,31); r=c.r
            def band(v0,v1,col):
                for pts in ([(v0,v0),(W_,v0),(W_,v1),(v1,v1)],[(v0,v0),(v0,H_),(v1,H_),(v1,v1)]): c.poly(pts,col)
            def spot(side,u,v): return (u,v) if side==0 else (v,u)
            band(0,.056,red)
            band(.055,.060,taupe); band(.112,.117,taupe); band(.123,.127,blue)
            band(.300,.304,blue); band(.311,.316,taupe)
            c.poly([(.32,.32),(W_,.32),(W_,H_),(.32,H_)],red)
            def star(p,R,a0,col,core):
                pts=[]
                for i in range(16):
                    q=a0+i*pi/8; k=R*(1 if i%2==0 else .56); pts.append((p[0]+k*cos(q),p[1]+k*sin(q)))
                c.poly(pts,col); c.poly([(p[0]+(x-p[0])*.66,p[1]+(y-p[1])*.66) for x,y in pts],cream)
                c.flower(p,R*.42,core,rose,col,3,8)
                for i in range(8):
                    q=a0+i*pi/4; c.leaf((p[0]+R*.9*cos(q),p[1]+R*.9*sin(q)),q,R*.55,R*.13,r.uniform(-.4,.4),3,col,taupe,blue,.0012)
            def palmette(p,R,a,col,edge):
                for q in (-1.25,-.75,-.3,.3,.75,1.25): c.leaf(p,a+q,R*(1.15-.25*abs(q)),R*.26,q*.5,4,col,rose,edge,.0014)
                c.flower(p,R*.55,rose,cream,red,4,9); c.disc(p,R*.14,red)
            for side,limit in ((0,W_),(1,H_)):
                for k in range(int(limit/.036)):
                    u=.07+.036*k; c.flower(spot(side,u,.086),.0155,taupe,(188,170,152),(140,122,108),2,5)
                pitch=.35; m=int(limit/pitch)+1
                for k in range(m):
                    u=.215+pitch*k; p=spot(side,u,.213)
                    if k%2==0: palmette(p,.098,(pi/2 if side==0 else 0)+(pi if k%4 else 0),(196,152,134),taupe)
                    else: star(p,.086,0,blue,red)
                    stem=[spot(side,u+.05+(pitch-.1)*t,.213+.055*sin(2*pi*t)*(1 if k%2 else -1)) for t in np.linspace(0,1,24)]
                    c.line(stem,(120,122,122),.0055,.004)
                    for j in (4,9,14,19):
                        q=stem[j]; a=math.atan2(q[1]-stem[j-2][1],q[0]-stem[j-2][0])
                        c.leaf(q,a+(1 if j%2 else -1)*1.05,.052,.012,.4,3,r.choice((blue,taupe,rose)),(176,160,146),(104,96,90),.001)
            for i in range(12):
                for j in range(8):
                    p=(.52+.37*i+(.185 if j%2 else 0),.50+.27*j)
                    if (i+j)%2: palmette(p,.105,pi/2*(1 if j%2 else -1),cream,blue)
                    else: star(p,.085,.2,blue,(196,120,98))
                    for q in (.5,2.6,3.7,5.8):
                        st=c.spine(p,q,.22,1.6 if q<3 else -1.6); c.line(st[14:],cream,.007,.004)
                        for k_ in (22,30,38): c.leaf(st[k_],q+1.2+k_*.05,.06,.014,.5,3,cream,(206,190,170),blue,.001)
            c.soften(.0035,.022,.975,cream,.02,.07)
            m=c.finish('Hand knotted wool',.95,.03,(240,240),.7,.13,1,.05)
            return m
        wool=persian()
        X0,Y0=-2.45,-.63; nx,ny=90,50
        P=np.zeros((ny,nx,3)); U=np.zeros((ny,nx,2))
        for i in range(ny):
            for j in range(nx):
                u,v=4.3*j/(nx-1),2.6*i/(ny-1); P[i,j]=(X0+u+.004*sin(v*5),Y0-v+.0035*sin(u*3.1)*(v<.4),.0105+.0012*sin(7*u+3*v)); U[i,j]=(u,2.6-v)
        r_=grid(wool,P,U,True); r_.modifiers.new('Pile','SOLIDIFY').thickness=.0095
        binding=material('Rug binding',(.44,.075,.045),.95,0,(230,230,230))
        cord(binding,[(X0+4.3*t,Y0+.0035*sin(4.3*t*3.1)+.002,.0075) for t in np.linspace(0,1,200)],.0062); cord(binding,[(X0-.002,Y0-2.6*t,.0075) for t in np.linspace(0,1,100)],.0062)
        # ----------------------------------------------------------- framed pieces
        blackwood=cabinet('Black frame',(.012,.010,.009),'Z',.38)
        x0,x1,z0,z1=-.335,.247,1.215,1.845
        for a,b,c_,d in ((x0,x1,z1-.02,z1),(x0,x1,z0,z0+.02),(x0,x0+.02,z0,z1),(x1-.02,x1,z0,z1)): flat(blackwood,a,b,WALL-.036,WALL-.002,c_,d)
        mat_=material('Museum board',(.86,.84,.83),.8); flat(mat_,x0+.01,x1-.01,WALL-.018,WALL-.004,z0+.01,z1-.01)
        card=material('Printed card',(.66,.66,.67),.7); flat(card,-.112,.068,WALL-.0195,WALL-.017,1.485,1.64)
        inkm=material('Card ink',(.05,.05,.05),.7)
        for z,a,b in ((1.592,-.09,-.05),(1.592,-.03,.055),(1.560,-.1,-.045),(1.560,-.035,.03),(1.527,-.03,.01),(1.527,.018,.06)):
            u=a
            while u<b: 
                w=dice.uniform(.003,.009); flat(inkm,u,min(b,u+w),WALL-.0201,WALL-.0193,z,z+.0028); u+=w+.0022
        pane=bpy.data.materials.new('Picture glass'); pane.use_nodes=True
        nt=pane.node_tree; nt.nodes.clear(); tr=nt.nodes.new('ShaderNodeBsdfTransparent'); gl=nt.nodes.new('ShaderNodeBsdfGlossy'); gl.inputs['Roughness'].default_value=.02
        fr=nt.nodes.new('ShaderNodeFresnel'); fr.inputs[0].default_value=1.12; mx=nt.nodes.new('ShaderNodeMixShader'); nt.links.new(fr.outputs[0],mx.inputs[0]); nt.links.new(tr.outputs[0],mx.inputs[1]); nt.links.new(gl.outputs[0],mx.inputs[2]); nt.links.new(mx.outputs[0],nt.nodes.new('ShaderNodeOutputMaterial').inputs[0])
        mesh(pane,[(x0+.02,WALL-.024,z0+.02),(x1-.02,WALL-.024,z0+.02),(x1-.02,WALL-.024,z1-.02),(x0+.02,WALL-.024,z1-.02)],[(0,1,2,3)])
        # Collage of cut type strips
        def collage():
            c=Cloth(.42,.42,3600,(197,186,150),44); r=c.r
            for _ in range(26):
                x,y=r.uniform(-.02,.38),r.uniform(0,.42); w,h=r.uniform(.05,.16),r.uniform(.02,.07); c.d.rectangle([x*c.k,y*c.k,(x+w)*c.k,(y+h)*c.k],fill=c.rgb([v+r.uniform(-14,14) for v in (204,193,158)]))
            for k in range(34):
                p=(r.gauss(.13,.035),r.gauss(.2,.09)); q=.014+r.random()*.02; t=r.uniform(.25,.7); c.d.ellipse([(p[0]-q)*c.k,(p[1]-q*1.8)*c.k,(p[0]+q)*c.k,(p[1]+q*1.8)*c.k],fill=c.rgb((206-6*t,192-4*t,132-26*t)))
            from PIL import ImageFilter, ImageDraw
            c.im=c.im.filter(ImageFilter.GaussianBlur(.013*c.k)); c.d=ImageDraw.Draw(c.im)
            rows=58
            for i in range(rows):
                y=.003+.42*i/rows; x=.002; ink=r.choice(((52,48,42),(64,58,48),(78,70,56)))
                while x<.418:
                    w=r.choice((.0010,.0013,.0016)); 
                    if r.random()<.93: c.d.rectangle([x*c.k,(y+.0008*r.random())*c.k,(x+w)*c.k,(y+.0048)*c.k],fill=c.rgb([v+r.uniform(-10,24) for v in ink]))
                    x+=.0044
            for a,b,c0,d,col in ((.128,.196,0,.078,(24,88,86)),(.404,.42,.30,.36,(30,46,54)),(.396,.42,.36,.42,(196,180,160)),(.30,.31,.395,.41,(30,46,54))):
                c.d.rectangle([a*c.k,c0*c.k,b*c.k,d*c.k],fill=c.rgb(col))
            for k in range(9):
                y=.012+.006*k; c.d.arc([.142*c.k,(.012)*c.k,(.142+.004*k+.01)*c.k,(.05)*c.k],150,320,fill=(16,52,54),width=max(1,int(.0016*c.k)))
            return c.finish('Paper collage',.8,0,(300,300),.25,.03,1,.12)
        piece=collage(); cx0,cx1,cz0,cz1=.413,.836,1.638,2.06
        flat(blackwood,cx0,cx1,WALL-.045,WALL-.002,cz0,cz1)
        grid(piece,[[(cx0,WALL-.0456,cz1),(cx1,WALL-.0456,cz1)],[(cx0,WALL-.0456,cz0),(cx1,WALL-.0456,cz0)]],[[(0,.42),(.42,.42)],[(0,0),(.42,0)]],True,smooth=False)
        # ------------------------------------------------------------- floor lamp
        nickel=material('Brushed nickel',(.60,.55,.48),.27,.95,(90,90,3)); L=Vector((1.323,.224,0))
        top_=material('Spun nickel',(.74,.67,.57),.258,.82,(92,92,2)); top_.node_tree.nodes['Principled BSDF'].inputs['Anisotropic'].default_value=.8
        ntb=top_.node_tree; ntb_nodes=ntb.nodes; bs_=ntb_nodes['Principled BSDF'].inputs
        xy=ntb_nodes.new('ShaderNodeVectorMath'); xy.operation='MULTIPLY'; xy.inputs[1].default_value=(1,1,0)
        ntb.links.new(ntb_nodes.new('ShaderNodeTexCoord').outputs['Object'],xy.inputs[0])
        rad=ntb_nodes.new('ShaderNodeVectorMath'); rad.operation='LENGTH'; ntb.links.new(xy.outputs[0],rad.inputs[0])
        freq=ntb_nodes.new('ShaderNodeMath'); freq.operation='MULTIPLY'; freq.inputs[1].default_value=3150; ntb.links.new(rad.outputs['Value'],freq.inputs[0])
        ring=ntb_nodes.new('ShaderNodeMath'); ring.operation='SINE'; ntb.links.new(freq.outputs[0],ring.inputs[0])
        brush=ntb_nodes.new('ShaderNodeBump'); brush.inputs['Strength'].default_value=.22; brush.inputs['Distance'].default_value=.000035; ntb.links.new(ring.outputs[0],brush.inputs['Height']); ntb.links.new(brush.outputs[0],bs_['Normal'])
        polished=material('Lamp nickel rim',(.69,.64,.56),.21,.94)
        base_disc=lathe(top_,L,[(0,.150),(.0013,.153),(.003,.154),(.020,.154),(.023,.155),(.027,.1545),(.029,.151),(.031,.146),(.0315,.02),(.0315,.001)],144)
        base_disc.data.materials.append(polished)
        for f in base_disc.data.polygons:
            if abs(f.normal.z)<.22: f.material_index=1
        lathe(nickel,L+Vector((0,0,.033)),[(0,.016),(.003,.0165),(.006,.012),(.007,.007)],40)
        stem_start=len(s.objects)
        rod(nickel,L+Vector((0,0,.03)),L+Vector((0,0,.13)),.0075); rod(nickel,L+Vector((0,0,1.2)),L+Vector((0,0,1.5)),.0072)
        wrap=cabinet('Oxblood wood',(.115,.018,.012),'Z',.36)
        for a,b in ((.122,.4805),(.4835,.8505),(.8535,1.216)): lathe(wrap,L+Vector((0,0,a)),[(0,.0135),(.0008,.0142),(b-a-.0008,.0142),(b-a,.0135)],40)
        for z in (.482,.852): lathe(nickel,L+Vector((0,0,z-.0015)),[(0,.0137),(.003,.0137)],40)
        for piece in since(stem_start):
            piece.matrix_basis=Matrix.Translation(L) @ Matrix.Rotation(-.022,4,'Y') @ Matrix.Translation(-L) @ piece.matrix_basis
        L.x-=.030
        linen_shade=bpy.data.materials.new('Drum linen'); linen_shade.use_nodes=True; nt=linen_shade.node_tree; bs=nt.nodes['Principled BSDF'].inputs
        bs['Base Color'].default_value=(.74,.61,.49,1); bs['Roughness'].default_value=.9; bs['Transmission Weight'].default_value=0
        tl=nt.nodes.new('ShaderNodeBsdfTranslucent'); tl.inputs[0].default_value=(.82,.66,.49,1); mx=nt.nodes.new('ShaderNodeMixShader'); mx.inputs[0].default_value=.38
        slub=nt.nodes.new('ShaderNodeTexNoise'); slub.inputs['Scale'].default_value=1; slub.inputs['Detail'].default_value=4; mp=nt.nodes.new('ShaderNodeVectorMath'); mp.operation='MULTIPLY'; mp.inputs[1].default_value=(24,24,440); tc=nt.nodes.new('ShaderNodeTexCoord')
        nt.links.new(tc.outputs['Object'],mp.inputs[0]); nt.links.new(mp.outputs[0],slub.inputs[0]); ramp=nt.nodes.new('ShaderNodeValToRGB'); ramp.color_ramp.elements[0].color=(.66,.535,.42,1); ramp.color_ramp.elements[1].color=(.80,.685,.555,1); ramp.color_ramp.elements[0].position=.3; ramp.color_ramp.elements[1].position=.7
        warp2=nt.nodes.new('ShaderNodeVectorMath'); warp2.operation='MULTIPLY'; warp2.inputs[1].default_value=(330,330,24)
        weft=nt.nodes.new('ShaderNodeTexNoise'); weft.inputs['Scale'].default_value=1; weft.inputs['Detail'].default_value=2
        nt.links.new(tc.outputs['Object'],warp2.inputs[0]); nt.links.new(warp2.outputs[0],weft.inputs[0])
        yarn=nt.nodes.new('ShaderNodeMath'); yarn.operation='MULTIPLY'; nt.links.new(slub.outputs[0],yarn.inputs[0]); nt.links.new(weft.outputs[0],yarn.inputs[1])
        remap=nt.nodes.new('ShaderNodeMapRange'); remap.inputs['From Min'].default_value=.08; remap.inputs['From Max'].default_value=.48; nt.links.new(yarn.outputs[0],remap.inputs[0])
        nt.links.new(remap.outputs[0],ramp.inputs[0]); nt.links.new(ramp.outputs[0],bs['Base Color'])
        yarn_bump=nt.nodes.new('ShaderNodeBump'); yarn_bump.inputs['Strength'].default_value=.24; yarn_bump.inputs['Distance'].default_value=.00021; nt.links.new(yarn.outputs[0],yarn_bump.inputs['Height']); nt.links.new(yarn_bump.outputs[0],bs['Normal']); nt.links.new(nt.nodes['Principled BSDF'].outputs[0],mx.inputs[1]); nt.links.new(tl.outputs[0],mx.inputs[2]); nt.links.new(mx.outputs[0],nt.nodes['Material Output'].inputs[0])
        lathe(linen_shade,L+Vector((0,0,1.372)),[(0,.2555),(.268,.2515)],128,False)
        for z,r0 in ((1.373,.2557),(1.639,.2517)): hoop(linen_shade,L.x,L.y,z,r0,.0022)
        for k in range(3):
            a=.5+2*pi*k/3; rod(nickel,(L.x,L.y,1.402),(L.x+.253*cos(a),L.y+.253*sin(a),1.38),.0016)
        lathe(blackwood,L+Vector((0,0,1.36)),[(0,.012),(.01,.016),(.05,.016)],24); ball(material('Lamp glass',(.9,.88,.85),.3),L.x,L.y,1.47,.032,(1,1,1.3))
        q=L+Vector((-.028,-.04,0))
        for k in range(34): ball(nickel,q.x,q.y,1.392-k*.0062,.0016)
        ball(nickel,q.x,q.y,1.178,.0065)
        flex=material('White flex',(.80,.78,.75),.45)
        cord(flex,[tuple(away(px,py,1)*0+camera_at+ray(px,py)*((.004-camera_at.z)/ray(px,py).z)) for px,py in ((2100,3090),(2085,3075),(2100,3058),(2160,3045),(2180,3030),(2160,3010),(2080,3003),(2020,2998))],.0027)
        cord(flex,[tuple(camera_at+ray(px,py)*((.004-camera_at.z)/ray(px,py).z)) for px,py in ((1480,3015),(1520,3018),(1560,3024),(1610,3020))],.0027)
        # -------------------------------------------------------------- desk lamp
        satin=material('Satin gold',(.60,.40,.15),.3,.92,(60,60,4)); D=Vector((-.516,.17,1.197))
        lathe(satin,D,[(0,.112),(.001,.115),(.021,.115),(.024,.112),(.0245,.01)],96)
        rod(satin,D+Vector((0,0,.02)),D+Vector((0,0,.30)),.0072)
        piv=D+Vector((0,-.012,.292)); rod(satin,piv+Vector((-.034,0,0)),piv+Vector((.034,0,0)),.0125); rod(satin,D+Vector((0,.0,.268)),D+Vector((0,0,.31)),.0125)
        lo=away(462,1495,3.52); hi=away(507,1365,3.52)
        rod(satin,hi,lo,.0042); rod(satin,lo+(hi-lo)*.42,lo-(hi-lo)*.12,.0088)
        cap,mouth=away(546,1205,3.5),away(572,1340,3.48)
        ax=(mouth-cap).normalized(); turnm=ax.to_track_quat('Z','Y').to_matrix().to_4x4()
        frosted=material('Frosted glass',(.90,.90,.92),.42); g_=frosted.node_tree.nodes['Principled BSDF'].inputs; g_['Transmission Weight'].default_value=.85; g_['IOR'].default_value=1.2; g_['Emission Color'].default_value=(1,1,1,1); g_['Emission Strength'].default_value=.03
        def turned_(m,prof,n=64,cap_=True):
            o=lathe(m,(0,0,0),prof,n,cap_); o.matrix_world=Matrix.Translation(cap)@turnm; return o
        turned_(satin,[(-.022,.026),(-.02,.028),(.022,.030),(.03,.031)]); 
        turned_(frosted,[(.022,.029),(.04,.033),(.065,.041),(.09,.051),(.11,.062),(.125,.071),(.132,.076),(.130,.0765),(.121,.0695),(.106,.0605),(.086,.0495),(.062,.0395),(.026,.027)],64,False)
        bulb_=ball(material('Pearl bulb',(.93,.92,.90),.3),0,0,0,.028); bulb_.matrix_world=Matrix.Translation(cap+ax*.085)
        rod(satin,cap+ax*.0,piv,.004)
        # ----------------------------------------------------------------- volumes
        black_cloth=material('Black book cloth',(.009,.008,.008),.7); black_cloth.node_tree.nodes['Principled BSDF'].inputs['Specular IOR Level'].default_value=.12; block=material('Coated pages',(.80,.76,.70),.6,0,(2,2,300)); pale_cloth=material('Ivory book cloth',(.74,.70,.63),.6)
        for m,x0,x1,y0,y1,z0,h,ang in ((black_cloth,.125,.60,.05,.35,1.1975,.0235,0),(pale_cloth,.115,.545,.07,.34,1.2215,.019,.02)):
            for z in (z0+.0012,z0+h-.0012): flat(m,x0,x1,y0,y1,z-.0012,z+.0012)
            flat(m,x0,x1,y0-.0005,y0+.002,z0,z0+h); flat(block,x0+.004,x1-.004,y0+.002,y1-.004,z0+.0022,z0+h-.0022)
        foil=material('Spine foil',(.75,.73,.70),.4)
        def words(m,x,y,z,txt,h):
            c=bpy.data.curves.new('Spine','FONT'); c.body=txt; c.size=h; c.extrude=.0002; c.materials.append(m); obj('Spine',c,(x,y,z)).rotation_euler=(pi/2,0,0)
        words(foil,.195,.0487,1.2045,'NOCTURNES',.013); words(foil,.31,.0487,1.2055,'A CENTURY OF AMERICAN PIANO MUSIC',.0088); words(inkm,.17,.0687,1.2275,'Sonatas',.009); words(inkm,.36,.0687,1.2275,'Etudes for Violin',.007)
        # ------------------------------------------------------------------- bench
        B=Vector((-.012,-.206,0)); hx,hy=.257,.150
        satinblack=cabinet('Bench ebony',(.011,.0088,.0078),'Z',.33); hide=material('Bench hide',(.010,.010,.010),.38,0,(95,95,95)); h_=hide.node_tree.nodes['Principled BSDF'].inputs; h_['Specular IOR Level'].default_value=.29
        hn=hide.node_tree; hc=hn.nodes.new('ShaderNodeTexCoord')
        pores_=hn.nodes.new('ShaderNodeTexVoronoi'); pores_.inputs['Scale'].default_value=1450; pores_.distance='EUCLIDEAN'; hn.links.new(hc.outputs['Object'],pores_.inputs[0])
        grain_bump=hn.nodes.new('ShaderNodeBump'); grain_bump.inputs['Distance'].default_value=.00014; grain_bump.inputs['Strength'].default_value=.36
        hn.links.new(pores_.outputs['Distance'],grain_bump.inputs['Height']); hn.links.new(grain_bump.outputs[0],h_['Normal'])
        for sx in (-1,1):
            for sy in (-1,1):
                square_post(satinblack,B.x+sx*hx,B.y+sy*hy,[(0,.0165,.0165),(.004,.0185,.0185),(.022,.0185,.0185),(.028,.0135,.0135),(.034,.0132,.0132),(.36,.0215,.0215),(.40,.0215,.0215)],.0015)
        for sy in (-1,1): flat(satinblack,B.x-hx,B.x+hx,B.y+sy*hy-.011,B.y+sy*hy+.011,.318,.392)
        for sx in (-1,1): flat(satinblack,B.x+sx*hx-.011,B.x+sx*hx+.011,B.y-hy,B.y+hy,.318,.392)
        flat(dark_,B.x-.22,B.x+.22,B.y-.13,B.y+.13,.37,.396)
        adjust=material('Bench blackened steel',(.035,.031,.027),.47,.69)
        for sy in (-1,1):
            yy=B.y+sy*.108
            for sx in (-1,1):
                pa=Vector((B.x+sx*.204,yy,.381)); pb=Vector((B.x-sx*.194,yy,.416)); delta=pb-pa
                arm=box(adjust,*((pa+pb)/2),delta.length,.006,.013,.0013); arm.rotation_euler=delta.to_track_quat('X','Z').to_euler()
            rod(adjust,(B.x,yy-.009,.398),(B.x,yy+.009,.398),.0065,18)
            for sx in (-1,1):
                rod(adjust,(B.x+sx*.19,yy-.009,.412),(B.x+sx*.19,yy+.009,.412),.005,18)
        flat(blackwood,B.x-.27,B.x+.27,B.y-.16,B.y+.16,.411,.418)
        for sx in (-1,1):
            rod(nickel,(B.x+sx*.215,B.y-.125,.39),(B.x+sx*.16,B.y-.125,.415),.005)
        SW,SD=.288,.185; n1,n2=150,110; top=np.zeros((n2,n1,3)); tufts=[(x+.007*sin(y*37+x*20),y+.004*sin(x*29)) for x in (-.155,0,.155) for y in (-.072,.076)]
        r=np.random.RandomState(3)
        for i in range(n2):
            for j in range(n1):
                u,v=2*j/(n1-1)-1,2*i/(n2-1)-1; x,y=SW*u,SD*v
                e=max(0,1-(abs(u)**8+abs(v)**7)); z=.456+.018*e**.48+.0055*(1-u*u)*(1-v*v)
                for tx,ty in tufts:
                    d=math.hypot(x-tx,y-ty); a=math.atan2(y-ty,x-tx)
                    z-=.0108*math.exp(-(d/.030)**2)+.0033*math.exp(-(d/.075)**2)*(1+.56*sin(4*a+tx*40+ty*17)+.27*sin(9*a+tx*11))
                # Narrow irregular radial leather creases are strongest at the
                # dimples, then fade into uninterrupted stretched upholstery.
                z-=.0013*max(0,sin(5*a+tx*24+ty*11))**9*math.exp(-((d-.035)/.030)**2)
                top[i,j]=(B.x+x,B.y+y,z)
        top[...,2]+=ripple(top*np.array((1,1.4,0)),26,.0022,5)
        grid(hide,top,top[...,:2],False)
        edge=np.concatenate((top[0],top[1:,-1],top[-1,-2::-1],top[-2:0:-1,0])); m_=len(edge); wallp=np.zeros((14,m_,3)); mid_=edge[:,:2].mean(0)
        for k in range(14):
            q=k/13; b_=.0034*sin(pi*q)**.7; dirs=np.stack((np.clip((edge[:,0]-mid_[0])/SW,-1,1)**5,np.clip((edge[:,1]-mid_[1])/SD,-1,1)**5),1)
            wallp[k,:,:2]=edge[:,:2]+dirs*b_; wallp[k,:,2]=edge[:,2]*(1-q)+.417*q
        wallp[1:-1]+=ripple(wallp[1:-1],35,.00135,8)[...,None]*np.array((1,1,.3))
        grid(hide,wallp,np.stack((arclen(wallp,1),wallp[...,2]),-1),False,True)
        welting=material('Bench hide welting',(.007,.0065,.0065),.38,0,(130,130,130))
        cord(welting,[tuple(p) for p in edge],.0028,True); cord(welting,[tuple(p) for p in wallp[-2]],.0025,True)
        tucked=material('Recessed leather buttons',(.0055,.0055,.0054),.54)
        for tx,ty in tufts: ball(tucked,B.x+tx,B.y+ty,top[int((ty/SD+1)/2*(n2-1)),int((tx/SW+1)/2*(n1-1)),2]+.0004,.0062,(1,1,.32))
        for k,(a,b,r0) in enumerate(((.255,.294,.008),(.292,.299,.024),(.299,.325,.0315),(.325,.329,.028))): rod(blackwood,(B.x+a,B.y-.03,.372),(B.x+b,B.y-.03,.372),r0,40)
        for k in range(40):
            a=2*pi*k/40; rod(blackwood,(B.x+.301,B.y-.03+.0315*cos(a),.372+.0315*sin(a)),(B.x+.324,B.y-.03+.0315*cos(a),.372+.0315*sin(a)),.00125,6)
        # --------------------------------------------------------- basket and case
        C=Vector((.965,.262,0)); fib=[]
        for col in ((.81,.60,.38),(.93,.76,.54),(.75,.51,.285),(.53,.29,.115),(.92,.71,.46)):
            m=material('Water hyacinth',col,.5,0,(280,250,17)); m.node_tree.nodes['Bump'].inputs['Strength'].default_value=.47; m.node_tree.nodes['Bump'].inputs['Distance'].default_value=.0011
            nt_=m.node_tree; multi=nt_.nodes.new('ShaderNodeVectorMath'); multi.operation='MULTIPLY'; multi.inputs[1].default_value=(65,65,9)
            nt_.links.new(nt_.nodes.new('ShaderNodeTexCoord').outputs['Object'],multi.inputs[0])
            dye=nt_.nodes.new('ShaderNodeTexNoise'); dye.inputs['Scale'].default_value=1; dye.inputs['Detail'].default_value=3; nt_.links.new(multi.outputs[0],dye.inputs[0])
            tone=nt_.nodes.new('ShaderNodeValToRGB'); tone.color_ramp.elements[0].color=tuple(v*.83 for v in col)+(1,); tone.color_ramp.elements[1].color=tuple(min(v*1.10,1) for v in col)+(1,)
            nt_.links.new(dye.outputs[0],tone.inputs[0])
            ribcoord=nt_.nodes.new('ShaderNodeVectorMath'); ribcoord.operation='MULTIPLY'; ribcoord.inputs[1].default_value=(560,710,25)
            nt_.links.new(nt_.nodes.new('ShaderNodeTexCoord').outputs['Object'],ribcoord.inputs[0])
            fibre=nt_.nodes.new('ShaderNodeTexNoise'); fibre.inputs['Scale'].default_value=1; fibre.inputs['Detail'].default_value=2.5; fibre.inputs['Distortion'].default_value=.18; nt_.links.new(ribcoord.outputs[0],fibre.inputs[0])
            ftones=nt_.nodes.new('ShaderNodeValToRGB'); ftones.color_ramp.elements[0].position=.25; ftones.color_ramp.elements[0].color=(.37,.25,.145,1); ftones.color_ramp.elements[1].position=.72; ftones.color_ramp.elements[1].color=(1.12,1.12,1.10,1); nt_.links.new(fibre.outputs[0],ftones.inputs[0])
            glaze_=nt_.nodes.new('ShaderNodeMixRGB'); glaze_.blend_type='MULTIPLY'; glaze_.inputs[0].default_value=.58; nt_.links.new(tone.outputs[0],glaze_.inputs[1]); nt_.links.new(ftones.outputs[0],glaze_.inputs[2]); nt_.links.new(glaze_.outputs[0],nt_.nodes['Principled BSDF'].inputs['Base Color'])
            grain=nt_.nodes.new('ShaderNodeBump'); grain.inputs['Strength'].default_value=.62; grain.inputs['Distance'].default_value=.00018; nt_.links.new(fibre.outputs[0],grain.inputs['Height']); nt_.links.new(grain.outputs[0],nt_.nodes['Principled BSDF'].inputs['Normal']); fib.append(m)
        def strand(seed):
            r=np.random.RandomState(seed); a,b=23,40; P=np.zeros((a,b,3))
            for i in range(a):
                t=i/(a-1); w=max(.025,sin(pi*(.03+.94*t)))**.58*(1+.18*(t-.5))*(1+.043*sin(t*7.2+seed))
                for j in range(b):
                    q=2*pi*j/b
                    twist=q+.12*sin(pi*t+seed*.51)+.12*(t-.5)
                    ridge=1+.051*sin(6*q+1.5*t+seed)+.042*sin(11*q-.9*t)+.035*sin(17*q+2.8*t)
                    # Broad flattened ribbed strip, with compression grooves
                    # where the natural folded fibers turn over.
                    fold=1-.15*math.exp(-((cos(twist)-.24)/.09)**2)-.095*math.exp(-((cos(twist)+.47)/.10)**2)
                    P[i,j]=(.0112*w*cos(twist)*ridge+.0028*sin(pi*t),.0069*w*sin(twist)*ridge*fold,.0239*(2*t-1))
            return P
        kinds=[]
        for k in range(14):
            o=grid(fib[(0,1,2,4,0,3,1,4,2,0,1,4,3,2)[k]],strand(k),np.zeros((23,40,2)),False,True); kinds.append(o.data); bpy.data.objects.remove(o)
        def radius_(z): return .160+.026*sin(pi*min(1,(z+.02)/.43))**.8-.004*(z>.33)
        rows=14; N=31
        for i in range(rows):
            z=.018+.0263*i
            for j in range(2*N):
                a=2*pi*(j+.5+.28*(i%2)+.08*sin(1.8*i))/(2*N)+.014*sin(3*i+j)*.5; sgn=1 if j%2 else -1
                R=radius_(z)+.0026*cos(2*a+.9)+.0012*sin(5*a+z*14)+dice.uniform(-.0024,.0012)
                o=bpy.data.objects.new('Weave',dice.choice(kinds)); s.collection.objects.link(o)
                o.matrix_world=Matrix.Translation(C+Vector((R*cos(a),R*sin(a),z+dice.uniform(-.002,.002))))@Matrix.Rotation(a-pi/2,4,'Z')@Matrix.Rotation(sgn*-.48+dice.uniform(-.12,.12),4,'Y')@Matrix.Rotation(dice.uniform(-.16,.16),4,'X')@Matrix.Diagonal((dice.uniform(.89,1.12),dice.uniform(.84,1.12),dice.uniform(.90,1.11),1))
        for j in range(72):
            a=2*pi*j/72; R=radius_(.375)
            o=bpy.data.objects.new('Rim',dice.choice(kinds)); s.collection.objects.link(o)
            o.matrix_world=Matrix.Translation(C+Vector((R*cos(a),R*sin(a),.379+.003*sin(3*a))))@Matrix.Rotation(a-pi/2,4,'Z')@Matrix.Rotation(1.12+dice.uniform(-.1,.1),4,'Y')@Matrix.Scale(.98,4)
        for j in range(72):
            a=2*pi*(j+.45)/72
            R=radius_(.375)-.012+.0018*cos(2*a+.9)
            o=bpy.data.objects.new('Inner braided lip',kinds[(j*5+3)%len(kinds)]); s.collection.objects.link(o)
            o.matrix_world=Matrix.Translation(C+Vector((R*cos(a),R*sin(a),.373+.0027*sin(3*a))))@Matrix.Rotation(a-pi/2,4,'Z')@Matrix.Rotation(-1.05,4,'Y')@Matrix.Scale(.80,4)
        lathe(material('Basket lining',(.088,.042,.016),.9),C,[(.004,.12),(.01,.158),(.2,.176),(.36,.166)],48,False)
        toward=Vector((camera_at.x-C.x,camera_at.y-C.y,0)).normalized(); across=Vector((-toward.y,toward.x,0))
        for sgn in (1,-1):
            mid_h=C+toward*sgn*.158
            loop_=[mid_h+across*(.062*cos(t))+Vector((0,0,.352+.098*sin(t)**.8))+toward*sgn*.012*sin(t) for t in np.linspace(.0,pi,44)]
            cord(fib[1],[tuple(p) for p in loop_],.0115)
            for k in range(1,43,2):
                t=(loop_[k+1]-loop_[k-1]).normalized()
                q=t.to_track_quat('Z','Y').to_matrix()
                band=lathe(dice.choice(fib),(0,0,0),[(-.0065,.0116),(-.0052,.0127),(.0046,.0129),(.0062,.0116)],32,False)
                band.matrix_world=Matrix.Translation(loop_[k])@q.to_4x4()
        nylon=material('Ballistic nylon',(.013,.012,.011),.81,0,(900,900,900)); piping_=material('Case webbing',(.006,.006,.006),.8,0,(600,600,600)); pull=material('Zip metal',(.35,.33,.30),.3,.9)
        start=len(s.objects)
        def section(z):
            t=(z-.05)/.65; w=.150-.046*t; d=.078-.012*t
            if z>.645: k=math.sqrt(max(0,1-((z-.645)/.055)**2)); w*=.62+.38*k; d*=.72+.28*k
            return w,d
        zs=np.r_[np.linspace(.05,.645,28),.645+.055*np.sin(np.linspace(.08,pi/2,16))]; P=[]
        for z in zs:
            w,d=section(z); P.append([(w*math.copysign(abs(cos(a))**.26,cos(a)),d*math.copysign(abs(sin(a))**.26,sin(a)),z) for a in np.linspace(0,2*pi,73)[:-1]])
        P=np.array(P); P+=ripple(P,16,.0035,4)[...,None]*np.array((1,1,0)); grid(nylon,P,np.stack((arclen(P,1),P[...,2]),-1),False,True); mesh(nylon,[tuple(p) for p in P[-1]],[tuple(range(72))])
        for frac in (-.62,.62):
            path=[]
            for z in zs: w,d=section(z); path.append((-w*1.0,d*frac,z))
            for z in zs[::-1]: w,d=section(z); path.append((w*1.0,d*frac,z))
            cord(piping_,path,.0042)
        path=[]
        for z in zs: w,d=section(z); path.append((-w*1.012,0,z))
        for z in zs[::-1]: w,d=section(z); path.append((w*1.012,0,z))
        cord(piping_,path,.003)
        zipper=material('Oxidized small zipper teeth',(.066,.058,.049),.47,.70)
        for z in np.linspace(.14,.635,51):
            w,d=section(z); x=w*1.012
            rod(zipper,(x,-.004,z),(x,.004,z),.00065,6)
        flat(nylon,-.085,.07,-.088,-.066,.2,.52); cord(piping_,[(-.085,-.088,.2),(-.085,-.088,.52),(.07,-.088,.52),(.07,-.088,.2)],.0028)
        body=since(start); place=Matrix.Translation((.951,.24,.03))@Matrix.Rotation(-.62,4,'Z')@Matrix.Rotation(-.10,4,'Y')
        for o in body: o.matrix_world=place@o.matrix_basis
        # Shoulder strap with a ribbed pad
        strap=[away(px,py,d) for px,py,d in ((1750,2325,2.80),(1725,2365,2.77),(1690,2420,2.74),(1650,2500,2.71),(1600,2580,2.68),(1530,2660,2.66),(1482,2715,2.65),(1462,2755,2.65),(1470,2780,2.65),(1510,2790,2.66),(1560,2762,2.67),(1610,2705,2.69),(1650,2640,2.72),(1680,2600,2.76))]
        # World-space attachments follow the transformed fabric case; coarse strap
        # curvature remains camera-traced, while sewn hardware is local to the case.
        anchor_hi=place@Vector((.112,-.066,.586)); anchor_lo=place@Vector((.130,-.067,.372))
        strap[0]=anchor_hi; strap[1]=anchor_hi.lerp(strap[2],.37)
        strap[-1]=anchor_lo; strap[-2]=anchor_lo.lerp(strap[-3],.43)
        pts=[]
        for i in range(len(strap)-1):
            p0,p1,p2,p3=[strap[max(0,min(len(strap)-1,i+k))] for k in (-1,0,1,2)]
            for q in np.linspace(0,1,8)[:-1]: pts.append(.5*(2*p1+(p2-p0)*q+(2*p0-5*p1+4*p2-p3)*q*q+(3*p1-p0-3*p2+p3)*q**3))
        pts.append(strap[-1])
        def ribbon(m,pts,w,th):
            rows=[]
            for i,p in enumerate(pts):
                t=(pts[min(len(pts)-1,i+1)]-pts[max(0,i-1)]).normalized(); view=(camera_at-p).normalized(); side=t.cross(view).normalized(); side=(side+Vector((0,.25,0))).normalized()
                rows.append([tuple(p-side*w/2),tuple(p),tuple(p+side*w/2)])
            P_=np.array(rows); uv=np.zeros((len(rows),3,2)); uv[...,0]=np.linspace(0,w,3)[None,:]; uv[...,1]=np.r_[0,np.cumsum([float((pts[i]-pts[i-1]).length) for i in range(1,len(pts))])][:,None]
            o=grid(m,P_,uv); o.modifiers.new('Band','SOLIDIFY').thickness=th; return o
        webbing=material('Strap webbing',(.020,.019,.019),.8,0,(700,700,700))
        wn=webbing.node_tree; uvn=wn.nodes.new('ShaderNodeTexCoord'); uvsep=wn.nodes.new('ShaderNodeSeparateXYZ'); wn.links.new(uvn.outputs['UV'],uvsep.inputs[0])
        def weave_component(axis,freq):
            scale=wn.nodes.new('ShaderNodeMath');scale.operation='MULTIPLY';scale.inputs[1].default_value=freq
            wn.links.new(uvsep.outputs[axis],scale.inputs[0]);wave=wn.nodes.new('ShaderNodeMath');wave.operation='SINE';wn.links.new(scale.outputs[0],wave.inputs[0]);return wave.outputs[0]
        a_=weave_component('X',9800); b_=weave_component('Y',6800)
        tex=wn.nodes.new('ShaderNodeMath');tex.operation='MULTIPLY';wn.links.new(a_,tex.inputs[0]);wn.links.new(b_,tex.inputs[1])
        colors=wn.nodes.new('ShaderNodeValToRGB'); colors.color_ramp.elements[0].color=(.009,.009,.009,1);colors.color_ramp.elements[1].color=(.034,.031,.029,1)
        wn.links.new(tex.outputs[0],colors.inputs[0]);wn.links.new(colors.outputs[0],wn.nodes['Principled BSDF'].inputs['Base Color'])
        weave_bump=wn.nodes.new('ShaderNodeBump');weave_bump.inputs['Strength'].default_value=.34;weave_bump.inputs['Distance'].default_value=.00016;wn.links.new(tex.outputs[0],weave_bump.inputs['Height']);wn.links.new(weave_bump.outputs[0],wn.nodes['Principled BSDF'].inputs['Normal'])
        selvedge=material('Strap selvedge',(.045,.043,.041),.82); ribbon(webbing,pts,.027,.002)
        def offset(pts,w,lift):
            row=[]
            for i,p in enumerate(pts):
                t=(pts[min(len(pts)-1,i+1)]-pts[max(0,i-1)]).normalized(); view=(camera_at-p).normalized(); side=t.cross(view).normalized(); side=(side+Vector((0,.25,0))).normalized(); row.append(tuple(p+side*w+view*lift))
            return row
        for w_ in (-.0095,.0095): cord(selvedge,offset(pts,w_,.002),.0011); pad_=pts[64:88]; ribbon(nylon,pad_,.033,.0065)
        for k in range(2,len(pad_)-2,2): ribbon(selvedge,[pad_[k]+(camera_at-pad_[k]).normalized()*.0055,pad_[k].lerp(pad_[k+1],.35)+(camera_at-pad_[k]).normalized()*.0055],.024,.0012)
        # Small dark sewn tabs and rounded rectangular swivel rings at the ends.
        for q,sg in ((anchor_hi,-1),(anchor_lo,1)):
            body_=q+(place.to_3x3()@Vector((-.007,.005,sg*.021)))
            ribbon(webbing,[body_,q,body_+(place.to_3x3()@Vector((0,0,-sg*.009)))],.018,.003)
            tangent=(camera_at-q).normalized(); side=Vector((0,0,1)).cross(tangent).normalized(); up=tangent.cross(side).normalized()
            r0=.0045; w=.0105; hh=.0065
            corners=[(-w,-hh),(w,-hh),(w,hh),(-w,hh),(-w,-hh)]
            cord(pull,[tuple(q+side*a+up*b+tangent*.005) for a,b in corners],.00115,True)
            swivel=q+tangent*.006+up*(sg*.014)
            rod(pull,q+up*(sg*.006),swivel,.0017,14)
        # Rectangular strap slider (a short bar, not a second unattached O-ring).
        q=pts[18]; t=(pts[20]-pts[16]).normalized(); view=(camera_at-q).normalized(); side=t.cross(view).normalized(); q+=view*.003
        for axis in (-1,1): rod(pull,q+side*(axis*.009)-t*.008,q+side*(axis*.009)+t*.008,.00125,14)
        for axis in (-1,0,1): rod(pull,q+t*(axis*.008)-side*.009,q+t*(axis*.008)+side*.009,.00125,14)
        # Folded zipper pulls anchored on the side seam.
        for z in (.48,.31):
            a=place@Vector((section(z)[0]*1.01,-.004,z)); b=a+place.to_3x3()@Vector((.006,-.003,-.018)); rod(pull,a,b,.00155,14)
        # ------------------------------------------------------ bow on the ledge
        bow_a,bow_b=Vector((-.363,-.050,.862)),Vector((.483,-.050,.858)); stick=[bow_a.lerp(bow_b,t)+Vector((0,-.004+.010*sin(pi*t),.0)) for t in np.linspace(0,1,40)]
        cord(material('Pernambuco',(.045,.014,.007),.3),[tuple(p) for p in stick],.0034)
        hair=material('Bow hair',(.82,.80,.74),.5); mesh(hair,[(-.345,-.066,.8605),(.42,-.066,.8565),(.42,-.056,.8565),(-.345,-.056,.8605)],[(0,1,2,3)])
        flat(ebony,.40,.455,-.068,-.046,.849,.866); rod(nickel,(.456,-.052,.858),(.487,-.052,.858),.0045); flat(pale_cloth,-.352,-.33,-.066,-.05,.857,.866); flat(nickel,.39,.402,-.069,-.054,.852,.862)
        # ------------------------------------------------------------ left window
        y0,y1,z0,z1=-1.75,-.27,.62,2.12; X=-3.3
        flat(paint,X-.1,X,-4.2,y0,0,CEIL); flat(paint,X-.1,X,y1,WALL,0,CEIL); flat(paint,X-.1,X,y0,y1,0,z0); flat(paint,X-.1,X,y0,y1,z1,CEIL)
        for a,b,c_,d in ((y0-.08,y0,z0-.08,z1+.08),(y1,y1+.08,z0-.08,z1+.08),(y0-.08,y1+.08,z1,z1+.08)): flat(trim,X-.02,X+.02,a,b,c_,d)
        flat(trim,X-.02,X+.05,y0-.1,y1+.1,z0-.03,z0); flat(trim,X-.02,X+.016,y0-.08,y1+.08,z0-.1,z0-.03)
        for y in (y0+.02,(y0+y1)/2,y1-.02): flat(trim,X-.06,X-.02,y-.02,y+.02,z0,z1)
        for z in (z0+.02,(z0+z1)/2,z1-.02): flat(trim,X-.06,X-.02,y0,y1,z-.02,z+.02)
        side_=[(y,z) for y,z in base]
        left_y=(-4.2+WALL)/2
        p_=prism(trim,(0,0,0),[(X-y,z) for y,z in base],WALL+4.2,.001)
        p_.rotation_euler.x=pi/2; p_.location.y=left_y
        flat(trim,X+.015,X+.020,-4.2,WALL,.007,.018)
        for y,z,d in ((X+.012,2.375,.024),(X+.035,2.41,.05),(X+.042,2.438,.084)): flat(trim,X,X+d,-4.2,WALL,z-.012,z+.014)
        sash=material('Window enamel satin',(.78,.80,.79),.46)
        for yy in (y0+.014,y1-.014):
            flat(sash,X-.075,X-.049,yy-.012,yy+.012,z0+.018,z1-.018)
        for zz in (z0+.018,z1-.018,(z0+z1)/2-.019,(z0+z1)/2+.019):
            flat(sash,X-.071,X-.052,y0+.015,y1-.015,zz-.008,zz+.008)
        # Protected laminated exterior glazing: modest pale sky variation
        # solely from procedural world coordinates, with the actual room lighting
        # sources retained exactly. The distant luminous surface isn't a photograph.
        sky=material('Overcast window sky',(.78,.88,.94),.94,glow=2.45)
        sn=sky.node_tree; sb=sn.nodes['Principled BSDF']
        sco=sn.nodes.new('ShaderNodeTexCoord'); ss=sn.nodes.new('ShaderNodeVectorMath');ss.operation='MULTIPLY';ss.inputs[1].default_value=(1,1.6,.7);sn.links.new(sco.outputs['Object'],ss.inputs[0])
        nn=sn.nodes.new('ShaderNodeTexNoise'); nn.inputs['Scale'].default_value=1.45;nn.inputs['Detail'].default_value=2;sn.links.new(ss.outputs[0],nn.inputs[0])
        sr=sn.nodes.new('ShaderNodeValToRGB');sr.color_ramp.elements[0].color=(.51,.64,.71,1);sr.color_ramp.elements[1].color=(.93,.95,.96,1);sr.color_ramp.elements[0].position=.24;sr.color_ramp.elements[1].position=.76
        sn.links.new(nn.outputs[0],sr.inputs[0]); sn.links.new(sr.outputs[0],sb.inputs['Emission Color'])
        sb.inputs['Emission Strength'].default_value=2.15
        flat(sky,X-.9,X-.89,-2.6,.6,.2,2.8)
        # ---- left return: actual lived-in furnishings, in the extra field
        # of view outside the tight reference photograph. Clear of the doorway.
        leaf_rng=random.Random(10719)
        clay=material('Sand glazed plant ceramic',(.34,.255,.174),.54,0,(310,310,390),coat=.085)
        soil=material('Dark potting soil',(.036,.024,.014),.94,0,(420,420,420))
        trunk_mat=material('Ficus natural bark',(.105,.066,.034),.77,0,(64,64,8))
        greens=[]
        for cc in ((.013,.048,.017),(.021,.074,.025),(.029,.109,.031),(.048,.137,.041),(.018,.065,.024)):
            m=material('Ficus evergreen',cc,.47,0,(72,95,80),coat=.055)
            bs_=m.node_tree.nodes['Principled BSDF'].inputs
            bs_['Subsurface Weight'].default_value=.045;bs_['Subsurface Radius'].default_value=(.5,.8,.3);bs_['Subsurface Scale'].default_value=.003
            greens.append(m)
        veinmat=material('Ficus fine leaf rib',(.095,.14,.043),.62)
        def woody_path(points,radii):
            n=12; verts=[]; faces=[]
            for i,(p,r) in enumerate(zip(points,radii)):
                t=(points[min(i+1,len(points)-1)]-points[max(0,i-1)]).normalized()
                ax=t.cross(Vector((0,1,0))).normalized()
                bx=t.cross(ax).normalized()
                verts.extend([tuple(p+(ax*cos(a)+bx*sin(a))*float(r)) for a in np.linspace(0,2*pi,n,endpoint=False)])
                if i:
                    for k in range(n):
                        j=(k+1)%n;faces.append(((i-1)*n+k,(i-1)*n+j,i*n+j,i*n+k))
            faces += [tuple(range(n))[::-1],tuple(range((len(points)-1)*n,len(points)*n))]
            o=mesh(trunk_mat,verts,faces);smooth_by_angle(o,.7)
        def living_plant(C,height,R,pot_h,seed):
            rng=random.Random(seed)
            # Actual fired pot has thick rolled lip, inner wall, exposed soil
            # and a separate low saucer casting a contact shadow.
            lathe(clay,C,[(0,R*.64),(.014,R*.83),(.023,R*.90),(.04,R*.89),(pot_h*.93,R),(pot_h*.98,R*1.02),(pot_h,R), (pot_h-.009,R*.90),(pot_h*.88,R*.89),(.036,R*.66)],80)
            lathe(clay,C,[(0,R*.75),(.008,R*1.04),(.014,R*1.06),(.021,R*1.02),(.022,R*.89),(.012,R*.88)],72,False)
            lathe(soil,C,[(pot_h-.021,R*.875),(pot_h-.016,R*.885)],64)
            for k in range(31):
                a=rng.uniform(0,2*pi);r=R*.83*math.sqrt(rng.random());z=C.z+pot_h-.016
                ball(soil,C.x+r*cos(a),C.y+r*sin(a),z+rng.uniform(-.001,.005),rng.uniform(.002,.005),(1,1,.4))
            stem_n=4
            for k in range(stem_n):
                az=k*2.34+.32;off=Vector((cos(az)*R*.19,sin(az)*R*.18,0))
                stem_h=height*(1 if k==0 else rng.uniform(.68,.86)); base=C+off+Vector((0,0,pot_h-.020))
                bend=Vector((cos(az)*height*.092,sin(az)*height*.065,0))
                path=[base+Vector((0,0,stem_h*t))+bend*t**1.7+Vector((.014*height*sin(5*t+k),.012*height*sin(7*t+k*.7),0))*t for t in np.linspace(0,1,26)]
                woody_path(path,[max(.0021*height,(.0093 if k==0 else .0069)*height*(1-.83*t)) for t in np.linspace(0,1,26)])
                layers=13 if k==0 else 10
                for q in range(layers):
                    u=.22+.76*(q/(layers-1)); idx=min(len(path)-1,round(u*(len(path)-1))); org=path[idx]
                    count=3 if q%3==1 else 2
                    for p in range(count):
                        ang=az+q*2.33+p*2.58+rng.uniform(-.31,.31)
                        reach=height*rng.uniform(.065,.128)*(1-.30*u)
                        stem_end=org+Vector((cos(ang)*reach,sin(ang)*reach,height*rng.uniform(.028,.073)))
                        woody_path([org,org.lerp(stem_end,.58)+Vector((0,0,.010*height)),stem_end],[.0025*height,.0018*height,.0010*height])
                        direction=Vector((cos(ang),sin(ang),rng.uniform(-.60,.64))).normalized(); side=Vector((-sin(ang),cos(ang),rng.choice((-1,1))*rng.uniform(.36,1.45))).normalized(); side=(side-direction*direction.dot(side)).normalized()
                        normal=side.cross(direction).normalized()
                        if normal.z<0:normal=-normal
                        length=height*rng.uniform(.17,.24)*(1-.26*u); width=length*rng.uniform(.54,.75)
                        leafverts=[];leaffaces=[]; rib=[]
                        nu,nv=18,9
                        for a in range(nu):
                            t=a/(nu-1); centre=stem_end+direction*(length*t)+Vector((0,0,-.19*length*t*t));rib.append(centre+normal*.001)
                            for b in range(nv):
                                v=2*b/(nv-1)-1; w=width*.5*sin(pi*t)**.73
                                crease=(1-abs(v))*.021*length*sin(pi*t)+.009*length*sin(13*t+q)*v*v*sin(pi*t)
                                leafverts.append(tuple(centre+side*(v*w)+normal*crease))
                                if a and b:
                                    kk=a*nv+b;leaffaces.append((kk-nv-1,kk-nv,kk,kk-1))
                        leaf=mesh(rng.choice(greens),leafverts,leaffaces)
                        for f in leaf.data.polygons:f.use_smooth=True
                        leaf.modifiers.new('Living leaf','SOLIDIFY').thickness=.00035
                        cord(veinmat,[tuple(a) for a in rib[1:-3]],.00050*height)
        # A narrow real rolled linen blind softens the otherwise undetailed top
        # of the window; it is behind the sash and leaves the bright opening.
        shadecloth=material('Oat woven window linen',(.68,.63,.55),.88,0,(340,250,340))
        rod(shadecloth,(X-.087,y0+.045,z1-.045),(X-.087,y1-.045,z1-.045),.023,28)
        blind=flat(shadecloth,X-.086,X-.081,y0+.038,y1-.038,z1-.29,z1-.047)
        rod(shadecloth,(X-.084,y0+.038,z1-.286),(X-.084,y1-.038,z1-.286),.0065,20)
        # Treatment B: modest narrow warm white-oak console with actual drawer,
        # tapered legs, lower stretcher and a small living plant, plus matted art.
        tablewood=cabinet('Warm satin walnut console',(.077,.040,.022),'Z',.41)
        topwood=cabinet('Console walnut quartersawn',(.106,.056,.034),'Y',.359,True)
        T=Vector((-3.104,.055,0));dx=.225;dy=.264
        box(topwood,T.x,T.y,.748,.33,.55,.034,.0035)
        for sx in (-1,1):
            for sy in (-1,1):
                square_post(tablewood,T.x+sx*.128,T.y+sy*.235,[(.006,.012,.013),(.026,.012,.013),(.12,.015,.015),(.62,.023,.023),(.708,.025,.025)],.0015)
        for sy in (-1,1):box(tablewood,T.x,T.y+sy*.228,.681,.256,.026,.112,.002)
        box(topwood,T.x+.139,T.y,.679,.025,.447,.096,.0024)
        knob=material('Aged bronze pull',(.28,.13,.044),.44,.82)
        for yy in (-.025,.025):rod(knob,(T.x+.152,T.y+yy,.680),(T.x+.170,T.y+yy,.680),.004,18)
        cord(knob,[(T.x+.17+.007*sin(a),T.y+.025*cos(a),.680-.009*sin(a)) for a in np.linspace(0,pi,25)],.0026)
        box(tablewood,T.x,T.y,.152,.255,.48,.020,.002)
        # Woven book textiles, pale book edges; modest stack on lower shelf.
        for j,col in enumerate(((.135,.092,.055),(.21,.17,.10),(.083,.11,.084))):
            cover=material('Linen book cover',col,.72,0,(290,290,290));z=.166+j*.022
            box(cover,T.x+.012,T.y-.026,z,.18,.27,.021,.0018)
            box(paper,T.x+.013,T.y-.026,z,.172,.249,.015,.001)
        living_plant(Vector((T.x+.005,T.y+.111,.766)),.395,.101,.144,17)
        bowlmat=material('Cream handthrown dish',(.71,.59,.45),.45,0,(290,290,290),coat=.1)
        lathe(bowlmat,Vector((T.x+.018,T.y-.135,.765)),[(0,.035),(.009,.055),(.025,.075),(.042,.081),(.044,.079),(.037,.072),(.010,.033)],48,False)
        # Modest framed original abstract made entirely from modeled panels.
        fy,fz=.08,1.575;fw,fh=.37,.47; xx=X+.013
        artwood=cabinet('Frame oak end grain',(.068,.031,.016),'Z',.39)
        mountboard=material('Ivory art mount',(.77,.72,.63),.91,0,(380,380,380))
        artpaper=material('Natural sketch ground',(.60,.54,.45),.90,0,(365,365,365))
        flat(mountboard,xx,xx+.014,fy-fw/2,fy+fw/2,fz-fh/2,fz+fh/2)
        flat(artpaper,xx+.015,xx+.017,fy-.125,fy+.125,fz-.175,fz+.175)
        for yy in (fy-fw/2,fy+fw/2):flat(artwood,xx-.003,xx+.030,yy-.008,yy+.008,fz-fh/2-.008,fz+fh/2+.008)
        for zz in (fz-fh/2,fz+fh/2):flat(artwood,xx-.003,xx+.030,fy-fw/2-.008,fy+fw/2+.008,zz-.008,zz+.008)
        def artpoly(col,pts):
            m=material('Original pigment',col,.95,0,(210,210,210))
            mesh(m,[(xx+.0174,fy+y,fz+z) for y,z in pts],[tuple(range(len(pts)))])
        artpoly((.29,.24,.15),[(-.115,-.165),(-.115,.016),(.048,.109),(.112,.052),(.112,-.165)])
        artpoly((.43,.31,.19),[(-.115,-.165),(.112,-.165),(.112,-.055),(-.020,.026)])
        artpoly((.65,.53,.35),[(-.115,.015),(-.022,.131),(.12,.171),(.12,.07),(.048,.108)])
        for i in range(5):
            q=.071+i*.018; cord(veinmat,[(xx+.018,fy+.02+q*cos(a),fz+.035+q*sin(a)) for a in np.linspace(pi*.82,pi*1.47,24)],.0009)
        # ------------------------------------------------------------------ light
        light((X+.10,-1.0,1.42),95,(.95,.975,1),1.45,(0,-.6,.6),1.45).visible_camera=False
        key=light((-2.35,-3.6,2.0),175,(1,.965,.915),1.15,(.35,.35,.8)); key.visible_camera=False
        light((1.6,-4.0,2.2),40,(1,.95,.9),2.4,(.2,.4,.9)).visible_camera=False
        bounce=light((2.28,-1.45,.66),11.1,(.84,.90,1),1.8,(1.6,.47,.37),.75)
        wallset=bpy.data.collections.new('Window return')
        for surface in s.objects:
            if surface.type=='MESH' and surface.active_material==paint: wallset.objects.link(surface)
        bounce.light_linking.receiver_collection=wallset
        bounce.visible_camera=False
        bounce.data.spread=math.radians(54)
        nonwall=bpy.data.collections.new('Left key excluding painted walls and floor')
        floordaylight=bpy.data.collections.new('Left daylight to floor and rug')
        for surface in s.objects:
            if surface.type!='MESH': continue
            if surface.active_material in boards or surface.active_material==wool:
                floordaylight.objects.link(surface)
            elif surface.active_material!=paint: nonwall.objects.link(surface)
        key.light_linking.receiver_collection=nonwall
        floor_soft=light((-2.35,-3.6,2.0),75,(1,.965,.915),1.15,(.35,.35,.8))
        floor_soft.visible_camera=False;floor_soft.light_linking.receiver_collection=floordaylight
        # Low, broad reflection illuminating the long-grain instrument side only.
        side_receivers=bpy.data.collections.new('Mahogany side soft return')
        for surface in s.objects:
            if surface.type=='MESH' and surface.active_material==sideplank:side_receivers.objects.link(surface)
        side_return=light((1.95,-.45,1.55),4.9,(1,.92,.85),1.25,(.65,.22,.75),1.75)
        side_return.visible_camera=False;side_return.light_linking.receiver_collection=side_receivers
        wallkey=light((-2.35,-3.6,2.0),94,(1,.978,.956),1.15,(.35,.35,.8))
        wallkey.visible_camera=False; wallkey.light_linking.receiver_collection=wallset
        grille_fill=light((1.8,-.88,.38),2.1,(1,.93,.80),.72,(1.36,.49,.11))
        grilleset=bpy.data.collections.new('Return register fill receivers')
        for ob in vent_parts: grilleset.objects.link(ob)
        grille_fill.light_linking.receiver_collection=grilleset; grille_fill.visible_camera=False
        light((-2.0,2.4,2.2),48,(1,.975,.94),1.0,(-2.6,1.4,.6)).visible_camera=False
        light((-1.9,1.3,2.42),20,(1,.97,.92),1.2,(-1.9,1.3,0)).visible_camera=False


    if upright:
        home_upright()



    def grand_library():
        dice=random.Random(2027)
        book_variation=random.Random(4166)
        linkset={}
        def only(emitter,parts,name):
            """Limit a light to one group of objects."""
            if name not in linkset:
                linkset[name]=bpy.data.collections.new(name)
                for o in parts: linkset[name].objects.link(o)
            emitter.light_linking.receiver_collection=linkset[name]
            return emitter
        def since(start): return list(s.objects)[start:]
        # Save only existing piano wooden fascia pieces before furnishing the room.
        bpy.context.view_layer.update()
        front_parts=[]; lower_parts=[]; harp_parts=[]
        for o in s.objects:
            if o.type=='MESH' and o not in keys and o.active_material in (brass,bronze,oak,ebony):
                bb=[o.matrix_world@Vector(p) for p in o.bound_box]; c=sum(bb,Vector())/8
                if abs(c.x)<.78 and .25<c.y<1.82 and .75<c.z<.92: harp_parts.append(o)
        for o in s.objects:
            if o.type=='MESH' and o not in keys and o.active_material in (case,quiet,edgewood,stile,brass,bronze,hardware):
                bb=[o.matrix_world@Vector(p) for p in o.bound_box]; c=sum(bb,Vector())/8
                if o.active_material in (case,quiet,edgewood,stile) and abs(c.x)<.60 and -.3<c.y<.23 and .50<c.z<1.00: front_parts.append(o)
                elif abs(c.x)<.85 and -.10<c.y<1.6 and .035<c.z<.58: lower_parts.append(o)
        # ---------------------------------------------------------------- finishes
        mahogany=cabinet('Library mahogany',(.125,.031,.018),'Z',.38)
        cornice=cabinet('Library mouldings',(.085,.021,.012),'X',.33)
        shelfwood=cabinet('Shelf edges',(.017,.0058,.0036),'X',.36)
        backboard=material('Gilded back panel',(.22,.119,.068),.66,0,(3,9,1.4))
        table_wood=cabinet('Table ebony',(.031,.015,.0085),'X',.29)
        leg_wood=cabinet('Table leg',(.019,.0095,.0059),'Z',.29)
        table_trim=cabinet('Table edge walnut',(.028,.014,.008),'X',.28)
        under_finish=cabinet('Lower case dark ebony',(.0105,.0090,.0072),'Z',.33,False,True)
        for part in lower_parts:
            if part.active_material in (case,quiet,edgewood,stile):
                part.active_material=under_finish
        column_wood=cabinet('Lamp burr',(.40,.190,.080),'Z',.33,True)
        lamp_bronze=material('Lamp bronze',(.33,.165,.052),.34,.82,(31,31,60))
        lamp_dark=material('Lamp frame',(.085,.036,.014),.33,.6,(31,31,60))
        void=material('Shadow',(.0006,.0005,.0005),1)
        void.node_tree.nodes['Principled BSDF'].inputs['Specular IOR Level'].default_value=0
        # ---------------------------------------------------------------- bookcase
        FRONT,BACK=2.03,2.33
        left,right=on(189,160,FRONT).x,on(607,160,FRONT).x
        def level(py): return on(398,py,FRONT).z
        span=right-left; mid=(left+right)/2
        shelves=[level(95),level(163),level(229)]
        tops=[level(36.5),level(104.5),level(175)]
        niche=level(12.5)
        box(backboard,mid,BACK+.02,1.75,span+.06,.03,2.5)
        for x in (left-.0125,right+.0125):
            box(mahogany,x,(FRONT+BACK)/2+.01,1.75,.025,BACK-FRONT,2.6)
            box(shelfwood,x+math.copysign(.004,x-mid),FRONT-.004,1.6,.032,.022,3.2,.003)
        strips=[]
        diffuser=material('Shelf diffuser',(1,.55,.20),.7,glow=.22)
        bright=material('Shelf lamp',(1,.69,.35),.7,glow=.74)
        for row,(z,top) in enumerate(zip(shelves,tops)):
            under=shelves[row-1]-.05 if row else top+.004
            thick=z-(tops[row+1] if row<2 else z-.05)
            box(shelfwood,mid,(FRONT+BACK)/2+.012,z-thick/2,span,BACK-FRONT-.016,thick,.003)
            box(cornice,mid,FRONT+.003,z-.012,span+.003,.019,.020,.0035)
            box(shelfwood,mid,FRONT+.001,z-thick+.011,span+.009,.020,.013,.003)
            box(cornice,mid,FRONT+.005,z-thick*.5,span-.008,.012,max(.006,thick-.026),.002)
            for dz,dy,h in ((0,-.006,.006),(-thick+.004,-.004,.007)):
                box(shelfwood,mid,FRONT+dy,z-.004+dz,span+.01,.012,h,.0015)
            # A warm diffuser and its bronze rail run along the head of the bay.
            box(bright,mid,BACK-.028,top-.009,span-.01,.012,.011,.002)
            box(shelfwood,mid,BACK-.047,top-.027,span-.004,.012,.007,.001)
            box(diffuser,mid,BACK-.022,top-.042,span-.01,.01,.008,.002)
            for q in (-1,0,1):
                gain=(.67,1.34,.92)[(q+1+row)%3]
                light((mid+q*span/3,BACK-.055,top-.012),.32,(1,.69,.36),span/3,(mid+q*span/3,BACK+.02,top-.1),.026)
                # A second strip behind the lip washes the feet of the spines.
                light((mid+q*span/3,FRONT+.02,z+.012),.63*gain,(1,.74,.45),span/3,(mid+q*span/3,FRONT+.075,z+.03),.012)
                light((mid+q*span/3,FRONT+.02,top-.02),.24*gain,(1,.74,.45),span/3,(mid+q*span/3,FRONT+.09,z+.09),.02)
        # Closed cupboard behind the piano
        # The photographed lower cupboard is closed, dark wood, not a flat
        # occlusion plane. Small raised panels catch subtle warm spill.
        cupboard_start=len(s.objects)
        cupboard_wood=cabinet('Lower cupboard',(.015,.0055,.003),'Z',.44)
        box(cupboard_wood,mid,FRONT+.065,.53,span,.065,1.05)
        for j in range(3):
            w=span/3-.012; cx=left+(j+.5)*span/3
            box(void,cx,FRONT+.026,.54,w+.004,.005,.94,.001)
            box(cupboard_wood,cx,FRONT+.020,.54,w,.012,.925,.002)
            box(cupboard_wood,cx,FRONT+.012,.54,w-.072,.008,.80,.004)
            for dx in (-1,1): box(cornice,cx+dx*(w-.06)/2,FRONT+.003,.54,.014,.013,.825,.002)
            for dz in (-1,1): box(cornice,cx,FRONT+.003,.54+dz*.408,w-.046,.013,.014,.002)
        cupboard=since(cupboard_start)
        # Deep cornice between the shelves and the display niche.
        head=tops[0]+.002
        for lo,hi,out in ((0,.028,.014),(.028,.036,.03),(.036,.082,.02),(.082,.09,.05),(.09,.118,.062),(.118,.126,.08)):
            lo,hi=head+lo*(niche-head)/.126,head+hi*(niche-head)/.126
            box(cornice,mid,FRONT-out/2+.1,(lo+hi)/2,span+.05+out*2,.2+out,hi-lo,.002)
        box(diffuser,mid,FRONT+.13,niche+.004,span-.02,.012,.006,.001)
        light((mid,FRONT+.16,niche+.03),1.3,(1,.68,.34),span,(mid,BACK,niche+.3),.03)
        coffer=material('Lacquer boxes',(.007,.006,.006),.3,0,(9,9,9),coat=.3)
        for a,b,h in ((216,286,.22),(455,570,.2)):
            xa,xb=on(a,8,FRONT+.12).x,on(b,8,FRONT+.12).x
            box(coffer,(xa+xb)/2,FRONT+.15,niche+h/2+.006,xb-xa,.2,h,.006)
        pearl=material('Pale glazed bowl',(.62,.5,.33),.3,0,coat=.4)
        bowl_at=on(362,12,FRONT+.13)
        lathe(pearl,(bowl_at.x,FRONT+.13,niche+.008),[(0,.07),(.012,.075),(.022,.06),(.05,.115),(.11,.16),(.16,.178),(.165,.176),(.12,.15),(.06,.1)],64,False)
        # ------------------------------------------------------------------- books
        hides={}
        def hide(kind,base,spread):
            m=material('Calf '+kind,base,.37 if kind in ('dark','brown','calf') else .50,0,(52,52,15))
            nt=m.node_tree; bs=nt.nodes['Principled BSDF'].inputs
            src=bs['Base Color'].links[0].from_socket
            hsv=nt.nodes.new('ShaderNodeHueSaturation')
            nt.links.new(src,hsv.inputs['Color'])
            remap=nt.nodes.new('ShaderNodeMapRange')
            remap.inputs[3].default_value=1-spread; remap.inputs[4].default_value=1+spread
            nt.links.new(nt.nodes.new('ShaderNodeObjectInfo').outputs['Random'],remap.inputs[0])
            nt.links.new(remap.outputs[0],hsv.inputs['Value'])
            nt.links.new(hsv.outputs[0],bs['Base Color'])
            bs['Specular IOR Level'].default_value=.43
            gloss_variation=nt.nodes.new('ShaderNodeMapRange')
            gloss_variation.inputs[3].default_value=.25 if kind in ('dark','brown','calf') else .38
            gloss_variation.inputs[4].default_value=.58 if kind in ('dark','brown','calf') else .63
            nt.links.new(nt.nodes.new('ShaderNodeObjectInfo').outputs['Random'],gloss_variation.inputs[0])
            nt.links.new(gloss_variation.outputs[0],bs['Roughness'])
            bs['Coat Weight'].default_value=.18 if kind in ('dark','brown','calf') else .055
            hides[kind]=m
        hide('tan',(.265,.132,.067),.52); hide('calf',(.125,.052,.026),.58); hide('brown',(.052,.024,.015),.52)
        hide('dark',(.017,.011,.008),.5); hide('vellum',(.62,.49,.28),.2); hide('ochre',(.25,.111,.041),.46)
        tooling=material('Spine tooling',(.73,.46,.15),.26,.78,(66,66,66))
        pages=material('Page block',(.5,.36,.2),.8,0,(2,2,120))
        def book(x,z,w,h,d,front,kind,style,foil,lean=0):
            """Bound book: shallow rounded spine, independent cover boards, exposed pages."""
            first=len(s.objects)
            w=max(.018,w)
            lv=[(0,0,0),(.006,.0009,0)]
            bands={0:(),1:(.16,.33,.5,.67,.84),2:(.12,.3,.62,.8),3:(.09,.91)}[style]
            labels={0:(),1:((.69,.8),),2:((.66,.76),),3:()}[style]
            cuts=[]
            for b in bands:
                half=.0032/h
                cuts+=[(b-half*1.7,b-half,.0002,0),(b-half,b+half,.0019,0)]
                if foil: cuts+=[(b+half*1.6,b+half*2.2,.0004,1),(b-half*2.4,b-half*1.8,.0004,1)]
            for a,b in labels:
                cuts.append((a,b,.0004,2))
                if foil: cuts+=[(a+.3*(b-a),a+.42*(b-a),.0006,1),(a+.62*(b-a),a+.72*(b-a),.0006,1)]
            if foil and style in (0,3): cuts+=[(.04,.048,.0004,1),(.952,.96,.0004,1),(.7,.706,.0004,1)]
            edges=sorted({0,.008,.992,1}|{round(v,5) for c in cuts for v in c[:2]})
            ring=17; verts=[]; faces=[]; mats=[]
            def around(rad,zz):
                pts=[]
                for i in range(ring):
                    t=pi*i/(ring-1)
                    bulge=min(.0075,w*.26)*sin(t)**.82
                    pts.append((x-(w/2+rad*.4)*cos(t)*(1 if 0<i<ring-1 else 1),front-bulge-rad*sin(t)**.5,zz))
                return [(x-w/2,front+.021,zz)]+pts+[(x+w/2,front+.021,zz)]
            for a,b in zip(edges,edges[1:]):
                c=(a+b)/2; rad,mt=0,0
                for lo,hi,r_,m_ in cuts:
                    if lo<=c<=hi: rad=max(rad,r_); mt=max(mt,m_)
                base=len(verts)
                verts+=around(rad,z+a*h)+around(rad,z+b*h)
                n=ring+2
                for i in range(n-1):
                    faces.append((base+i,base+i+1,base+n+i+1,base+n+i)); mats.append(mt if 2<=i<=ring-2 else 0)
                faces.append(tuple(base+n+i for i in range(n))); mats.append(0)
            data=bpy.data.meshes.new('Book')
            data.from_pydata(verts,[],faces)
            label=hides['calf'] if kind in ('tan','ochre','vellum') else hides['brown']
            for m in (hides[kind],tooling,label): data.materials.append(m)
            data.polygons.foreach_set('material_index',mats)
            data.polygons.foreach_set('use_smooth',[len(f)==4 for f in faces])
            obj('Book',data,(0,0,0))
            paper_h=h-.006 if dice.random()<.5 else h-.008
            board=.0024 if kind in ('dark','brown','calf') else .0020
            for side in (-1,1):
                box(hides[kind],x+side*(w/2-board/2),front+(d+.017)/2,z+h/2,board,d-.017,h,.00065)
            box(pages,x,front+(d+.020)/2,z+h/2,max(.011,w-board*2-.0013),d-.024,paper_h,.0003)
            # Some old bindings have a small dark recessed title field and
            # two or three fine abstract gilt lines (no invented book title).
            if foil and style in (1,2) and w>.030:
                y=front-min(.0075,w*.26)-.001
                box(label,x,y,z+h*.737,w*.56,.0015,h*.096,.00045)
                for t in (.710,.736,.759):
                    box(tooling,x,y-.0009,z+h*t,w*(.40 if t==.736 else .29),.0010,.00085,.0002)
            if lean:
                anchor=Vector((x+math.copysign(w*.4,lean),front,z))
                T=Matrix.Translation(anchor)@Matrix.Rotation(lean,4,'Y')@Matrix.Translation(-anchor)
                for o in since(first): o.matrix_world=T@o.matrix_basis
        # Runs of volumes: start and end across the shelf, kind, height, count.
        rows=[
            [(190,211,'tan',41,3),(211,229,'dark',46,2),(229,258,'brown',45,4),(259,281,'tan',38,5),(281,294,'dark',40,2),(294,326,'ochre',45,6),
             (326,342,'brown',38,3),(342,347,'ochre',45,1),(347,365,'tan',35,4),(365,382,'vellum',36,5),(382,400,'brown',45,3),(400,431,'tan',37,6),
             (431,461,'calf',42,5),(461,494,'ochre',42,6),(494,506,'ochre',46,2),(506,531,'brown',37,4),(531,551,'ochre',44,4),(551,584,'tan',43,6),(584,605,'calf',41,3)],
            [(190,198,'dark',31,2),(198,213,'brown',47,2),(213,229,'tan',41,3),(229,236,'ochre',38,1),(236,260,'tan',42,5),(260,277,'ochre',44,3),
             (277,295,'calf',43,3),(295,327,'ochre',45,6),(327,361,'tan',45,7),(361,400,'ochre',42,7),(400,460,'tan',43,11),(460,476,'ochre',42,3),
             (476,486,'dark',40,2),(486,501,'vellum',45,3),(501,530,'tan',41,6),(530,544,'calf',40,3),(544,559,'ochre',46,3),(559,574,'dark',49,2),
             (574,590,'ochre',48,3),(590,605,'calf',46,2)],
            [(190,215,'tan',38,5),(215,235,'ochre',35,4),(235,267,'ochre',41,6),(267,330,'tan',41,11),(330,364,'calf',36,6),(364,402,'tan',43,7),
             (402,426,'ochre',38,5),(426,441,'calf',50,6),(441,488,'dark',47,12),(488,503,'ochre',40,3),(503,527,'tan',41,5),(527,545,'calf',42,3),
             (545,571,'ochre',41,5),(571,605,'tan',45,6)]]
        unit=on(398,100,FRONT+.05).z-on(398,101,FRONT+.05).z
        for z,row in zip(shelves,rows):
            for p0,p1,kind,hp,count in row:
                x0=max(left+.004,on(p0,130,FRONT+.05).x); x1=min(right-.004,on(p1,130,FRONT+.05).x)
                matched=kind=='dark' or dice.random()<.27
                shares=[dice.uniform(.94,1.06) if matched else dice.uniform(.51,1.65) for _ in range(count)]
                style=dice.choice((0,0,1,3,3,2)); foil=dice.random()<.4; x=x0
                for q in shares:
                    ww=(x1-x0)*q/sum(shares)
                    hh=hp*unit*(dice.uniform(.985,1.01) if matched else dice.uniform(.78,1.07))
                    k=kind if matched or dice.random()<.66 else dice.choice(('tan','calf','brown','ochre'))
                    depth=dice.uniform(.15,.19); base_front=FRONT+.068+dice.uniform(-.018,.041)
                    gap=.003 if matched else min(ww*.18,book_variation.uniform(.004,.014))
                    if not matched and book_variation.random()<.12: gap=min(ww*.29,.020)
                    lean=(book_variation.choice((-1,1))*min(.015, gap*.34/max(hh,.08))) if not matched and gap>.008 else 0
                    book(x+ww/2,z+.001,ww-gap,hh,min(depth,BACK-base_front-.015),base_front,k,
                         style if matched else dice.choice((0,0,1,2,3,3)),foil,lean)
                    x+=ww
        # ----------------------------------------------------------- wall panelling
        wall=2.17
        def moulded(x0,x1,z0,z1,y,m=mahogany):
            """Bolection moulding mitred around a raised, bevelled field."""
            for inset,depth,r in ((0,.012,.011),(.018,.02,.013),(.034,.01,.007)):
                for z in (z0+inset,z1-inset):
                    box(cornice,(x0+x1)/2,y-depth/2,z,x1-x0-2*inset+r,depth,r*1.6,.004)
                for x in (x0+inset,x1-inset):
                    box(m,x,y-depth/2,(z0+z1)/2,r*1.6,depth,z1-z0-2*inset+r,.004)
            box(m,(x0+x1)/2,y-.004,(z0+z1)/2,x1-x0-.15,.016,z1-z0-.15,.007)
        for side in (-1,1):
            mark=len(s.objects)
            a,b=(on(86,150,wall).x-1.6,left-.03) if side<0 else (right+.03,on(690,150,wall).x+1.9)
            box(mahogany,(a+b)/2,wall+.03,1.6,b-a,.06,3.3)
            xa,xb=(on(129,230,wall).x,on(173,230,wall).x) if side<0 else (on(622,230,wall).x,on(674,230,wall).x)
            moulded(xa,xb,on(150,268,wall).z,2.75,wall)
            moulded(xa,xb,.25,on(150,300,wall).z,wall)
            rail(cornice,(a+b)/2,wall-.012,.09,b-a,.03,.18,.004)
        panel_right=since(mark)
        # ------------------------------------------------------------------ carpet
        # Fine matte cut-pile fibers are layered on the actual woven textile
        # coordinate. Retain the coarse cloth normal and vary its height
        # microscopically, not by reflecting painted texture colors.
        def pile_finish(m,scale_,distance_,strength_,sheen_):
            nt=m.node_tree; nodes=nt.nodes; link=nt.links.new; bs=nodes['Principled BSDF'].inputs
            uv=nodes.new('ShaderNodeUVMap');uv.uv_map='Cloth'
            fiber=nodes.new('ShaderNodeTexNoise');fiber.inputs['Scale'].default_value=scale_;fiber.inputs['Detail'].default_value=2;fiber.inputs['Roughness'].default_value=.73
            link(uv.outputs[0],fiber.inputs['Vector'])
            tuft=nodes.new('ShaderNodeTexVoronoi');tuft.feature='DISTANCE_TO_EDGE';tuft.inputs['Scale'].default_value=scale_*.58
            link(uv.outputs[0],tuft.inputs['Vector'])
            crossed=nodes.new('ShaderNodeMath');crossed.operation='MULTIPLY_ADD'
            link(fiber.outputs['Fac'],crossed.inputs[0]);crossed.inputs[1].default_value=.58;link(tuft.outputs['Distance'],crossed.inputs[2])
            fine=nodes.new('ShaderNodeBump');fine.inputs['Strength'].default_value=strength_;fine.inputs['Distance'].default_value=distance_
            link(crossed.outputs[0],fine.inputs['Height'])
            if bs['Normal'].links:link(bs['Normal'].links[0].from_socket,fine.inputs['Normal'])
            link(fine.outputs['Normal'],bs['Normal'])
            bs['Roughness'].default_value=.97;bs['Specular IOR Level'].default_value=.035
            bs['Sheen Weight'].default_value=sheen_;bs['Sheen Roughness'].default_value=.86
            return m
        # Applied only inside GrandLibrary. Procedural color remains woven artwork;
        # surface relief is independent of motif luminance.
        def fabric_surface(m, kind, detail):
            nt=m.node_tree; n=nt.nodes; link=nt.links.new
            bs=n['Principled BSDF'].inputs
            uv=next(x for x in n if x.type=='UVMAP')
            # Disconnect old rgb-as-height bump; it makes a printed pattern look embossed.
            # Cloth's existing woven image and color mapping remain unchanged.
            for l in list(bs['Normal'].links): nt.links.remove(l)
            def yarn(axis,frequency,distort):
                w=n.new('ShaderNodeTexWave');w.label='Measured yarn '+axis
                w.bands_direction=axis;w.inputs['Scale'].default_value=frequency/20
                w.inputs['Distortion'].default_value=distort;w.inputs['Detail Scale'].default_value=2.4
                link(uv.outputs[0],w.inputs['Vector'])
                return w.outputs['Fac']
            def noise(scales,detail_,rough_,label):
                v=n.new('ShaderNodeVectorMath');v.operation='MULTIPLY';v.inputs[1].default_value=(*scales,1) if len(scales)==2 else scales
                link(uv.outputs[0],v.inputs[0])
                t=n.new('ShaderNodeTexNoise');t.label=label;t.inputs['Scale'].default_value=1
                t.inputs['Detail'].default_value=detail_;t.inputs['Roughness'].default_value=rough_
                link(v.outputs[0],t.inputs['Vector']);return t.outputs['Fac']
            def mix(a,b,fac):
                u=n.new('ShaderNodeMixRGB');u.blend_type='MIX';u.inputs[0].default_value=fac
                link(a,u.inputs[1]);link(b,u.inputs[2]);return u.outputs[0]
            if kind=='rug':
                # Uneven cut-pile yarn tufts; rug pattern doesn't define height.
                low=noise((245,195),2,.75,'Mixed pile orientation')
                fine=noise((730,970),2,.66,'Dense felted wool tips')
                height=mix(low,fine,.58)
                strength=.37 if detail==1 else .46; distance=.00072 if detail==1 else .00095
                bs['Roughness'].default_value=.985;bs['Specular IOR Level'].default_value=.042
                bs['Sheen Weight'].default_value=.075;bs['Sheen Roughness'].default_value=.84;bs['Sheen Tint'].default_value=(.25,.36,.54,1)
            else:
                # Crossed warp and weft, slub irregularity at yarn scale and finer fuzz.
                freq=(780,1000) if kind=='drape' else (1050,880)
                product=n.new('ShaderNodeMath');product.operation='MULTIPLY'
                link(yarn('X',freq[0],1.3),product.inputs[0]);link(yarn('Y',freq[1],.85),product.inputs[1])
                q=noise((500,1050) if kind=='drape' else (950,750),2,.73,'Yarn slubs')
                height=mix(product.outputs[0],q,.63)
                strength=.26 if detail==1 else .38
                distance=(.00027 if kind=='drape' else .00038)*(1 if detail==1 else 1.15)
                if kind=='seat':
                    bs['Roughness'].default_value=.88 if detail==1 else .86
                    bs['Specular IOR Level'].default_value=.067
                    bs['Sheen Weight'].default_value=.14;bs['Sheen Tint'].default_value=(.61,.38,.22,1)
                    bs['Sheen Roughness'].default_value=.79
            bump=n.new('ShaderNodeBump');bump.label='Independent physical yarn height'
            bump.inputs['Strength'].default_value=strength
            bump.inputs['Distance'].default_value=distance
            link(height,bump.inputs['Height']);link(bump.outputs['Normal'],bs['Normal'])
            return m
        paint=random.Random(5)
        def carpet():
            c=Cloth(3.1,3.1,1080,(25,39,59),8); c.pointed=True; c.veins=4
            # Subtle navy ground scrolls, less contrasted than the gold pile.
            for i in range(245):
                p=(paint.uniform(0,3.1),paint.uniform(0,3.1));a=paint.uniform(0,6.28)
                tone=paint.choice([(27,45,64),(19,30,46),(38,56,81),(16,27,43),(25,41,61)])
                c.leaf(p,a,paint.uniform(.14,.42),paint.uniform(.035,.085),paint.uniform(-1.7,1.7),5,tone,tone,tone,.0006)
            # Interlinked small asymmetrical branches/tendrils, not oversized
            # hard flat islands floating on an empty smooth blue field.
            for p in c.scatter(46,.31):
                a=paint.uniform(0,6.28)
                for k in range(2):
                    curl=paint.choice((-1,1))*paint.uniform(1.6,3.4)
                    stem=c.spine(p,a+pi*k,paint.uniform(.30,.58),curl)
                    c.line(stem,(55,42,28),.011,.0035);c.line(stem,(128,99,61),.0065,.0025)
                    for j in (9,17,25,34,39):
                        q=stem[j];b=math.atan2(stem[j][1]-stem[j-2][1],stem[j][0]-stem[j-2][0])
                        tint=paint.choice([((129,99,57),(179,137,84)),((153,117,66),(193,151,94)),((114,86,49),(162,123,72))])
                        c.leaf(q,b+paint.choice((-1,1))*paint.uniform(.5,1.25),paint.uniform(.088,.194),paint.uniform(.029,.057),paint.uniform(-1.5,1.5),5,*tint,(70,51,32),.0012)
                    if paint.random()<.56:
                        tip=stem[-3]
                        c.flower(tip,paint.uniform(.022,.035),(129,101,61),(178,142,90),(73,54,34),4,6)
            for p in c.scatter(26,.46):
                a=paint.uniform(0,6.28)
                for k,(L,W) in enumerate(((.27,.078),(.22,.063),(.19,.061))):
                    tint=((139,109,67),(182,145,91)) if k%2==0 else ((128,99,62),(170,135,88))
                    c.leaf(p,a+(0,.82,-.84)[k],L*paint.uniform(.62,.92),W*.83,paint.uniform(-1.2,1.2),6,*tint,(76,53,34),.0014)
            c.soften(.0085,.12,.94,(25,39,59),.10,.060)
            m=c.finish('Knotted navy wool carpet',.97,.09,(1680,1880),.20,.10,1,.035)
            return fabric_surface(m,'rug',2)
        carpet=carpet()
        X=np.linspace(-4.2,4.2,150);Y=np.linspace(-3.4,2.2,112)
        P=np.stack(np.meshgrid(X,Y),-1)
        # Real shallow irregular pile surface; slight height rather than
        # smooth planar brightly illuminated islands.
        height_=.009+.00027*np.sin(P[...,0]*43+P[...,1]*18)*np.sin(P[...,1]*57-P[...,0]*9)+.00017*np.sin(P[...,0]*27-P[...,1]*36)
        P=np.concatenate((P,height_[...,None]),-1)
        turn=.88*np.array([[cos(.49),sin(.49)],[-sin(.49),cos(.49)]])
        field=[grid(carpet,P,P[...,:2]@turn+7)]
        # ---------------------------------------------------------------- curtains
        PLEAT=.17
        def drapery():
            # Connected woven damask: upright, alternating mirrored ogee
            # botanical vines, secondary curls and dense small leaves.
            # Long threads are woven into the ground, not isolated decals.
            c=Cloth(1.64,2.44,1400,(24,17,12),41);rr=c.r;c.pointed=True;c.veins=4
            def tint():
                return rr.choice([((77,53,34),(121,89,54)),((91,64,38),(138,102,62)),((68,48,31),(100,72,47)),((103,74,44),(145,109,66))])
            # Broad serpentine vine structure extends through the complete
            # repeat, with alternating formal half-medallions.
            for i in range(14):
                mid=(i+.5)*1.64/14
                phase=(i%2)*pi
                spine=[(mid+.014*sin(2*pi*y/.52+phase)+.0038*sin(2*pi*y/.26+phase),y) for y in np.linspace(-.18,2.62,260)]
                c.line(spine,(84,56,35),.0092,.0024);c.line(spine,(114,86,54),.0036,.00105)
                for j in range(-1,11):
                    yy=j*.23+(i%2)*.115;xx=mid+.014*sin(2*pi*yy/.52+phase)+.0038*sin(2*pi*yy/.26+phase)
                    side=(-1)**j
                    # Branch turns back toward its parent, actually linked
                    # at the root. Curled leaf tips form joined ogee medallions.
                    for turn in (side,-side):
                        start=(xx,yy);direct=pi/2+turn*rr.uniform(.72,1.08)
                        branch=c.spine(start,direct,rr.uniform(.073,.119),-turn*rr.uniform(1.1,2.2))
                        c.line(branch,(83,59,37),.0031,.0011)
                        for k,sg in ((9,-1),(17,1),(26,-1),(34,1)):
                            pos=branch[k];d=math.atan2(branch[k][1]-branch[k-2][1],branch[k][0]-branch[k-2][0])
                            c.leaf(pos,d+sg*rr.uniform(.49,.92),rr.uniform(.021,.048),rr.uniform(.007,.015),rr.uniform(-1.0,1.0),4,*tint(),(37,25,17),.00055)
                        tip=branch[-4]
                        c.leaf(tip,d+turn*.30,rr.uniform(.023,.044),.013,rr.uniform(-.7,.7),4,*tint(),(39,29,20),.00055)
                    # Central stylized palmette belongs to the continuous
                    # stem, with small leaf wings rather than a standalone rose.
                    base=(xx,yy+.015)
                    for k in (-1,0,1):
                        c.leaf(base,pi/2+k*.59,rr.uniform(.035,.066),rr.uniform(.014,.020),k*.38,5,*tint(),(46,31,20),.00075)
            # Secondary fine stalks woven between larger repeats.
            for i in range(14):
                xx=i*1.64/14+rr.uniform(-.008,.008)
                pts=[(xx+.012*sin(2*pi*y/.29+i),y) for y in np.linspace(-.18,2.62,190)]
                c.line(pts,(49,35,24),.0019,.00055)
                for j in range(16):
                    yy=j*.16+.035
                    x=xx+.012*sin(2*pi*yy/.29+i)
                    side=(-1)**(j+i)
                    c.leaf((x,yy),pi/2+side*.8,rr.uniform(.019,.036),rr.uniform(.005,.010),side*.45,3,(56,39,27),(84,60,39),(32,23,17),.0004)
            # Narrow muted bronze warp-column threads, broken irregularly in
            # color but never in geometry. Pattern reads as deep vertical
            # brocade rather than floating objects in each fold.
            for i in range(42):
                x=(i+.5)*1.64/42+rr.uniform(-.009,.009)
                warp=[(x+.0017*sin(y*12+i)+.0012*sin(y*37+i*.2),y) for y in np.linspace(-.09,2.53,246)]
                c.line(warp,rr.choice([(55,35,21),(65,40,22),(76,46,25),(95,56,28)]),rr.uniform(.0028,.0056),.00085)
                if i%3==0:
                    finewarp=[(v[0]+.0018,v[1]) for v in warp]
                    c.line(finewarp,(107,70,37),.0011,.00045)
            c.soften(.0012,.065,.95,(24,17,12),.07,.075)
            m=c.finish('Heavy woven bronze ogee brocade',.94,.10,(1860,1670),.18,.10,1,.045)
            m=fabric_surface(m,'drape',2)
            # Metallic yarn is present only in the brighter woven motif
            # and remains restrained. Diffuse velvet ground stays matte.
            nt=m.node_tree;bs=nt.nodes['Principled BSDF'].inputs
            node=nt.nodes;link=nt.links.new
            lumin=node.new('ShaderNodeRGBToBW');link(bs['Base Color'].links[0].from_socket,lumin.inputs[0])
            def ramp(lo,hi,inp):
                q=node.new('ShaderNodeMapRange');q.inputs[1].default_value=.008;q.inputs[2].default_value=.16
                q.inputs[3].default_value=lo;q.inputs[4].default_value=hi;link(lumin.outputs[0],q.inputs[0]);link(q.outputs[0],bs[inp])
            ramp(.0,.055,'Metallic');ramp(.965,.72,'Roughness');ramp(.052,.135,'Specular IOR Level');ramp(.084,.20,'Sheen Weight');bs['Sheen Tint'].default_value=(.74,.60,.45,1)
            bs['Sheen Roughness'].default_value=.84
            return m
        drapery=drapery()
        fabric_edge=material('Folded bronze cloth selvedge',(.047,.026,.013),.96,0,(220,210,220))
        def drape(x0,x1,y,pleats,seed,gather=None,z1=3.0):
            """Heavy pleated textile; variable top/bottom projected widths,
            non-uniform continuous S-folds, gravity drape and compressed tie.
            The pleat centerlines bend and fans open naturally as height changes."""
            rng=random.Random(seed);n=pleats*30;m=144
            top=np.array([rng.uniform(.51,1.48) for _ in range(pleats)])
            bot=np.array([t*rng.uniform(.57,1.65) for t in top])
            mid=np.array([.54*t+.46*b for t,b in zip(top,bot)])
            amp=np.array([rng.uniform(.59,1.42) for _ in range(pleats)])
            shape=np.array([rng.uniform(1.15,2.40) for _ in range(pleats)])
            waves=np.array([rng.uniform(-.75,.75) for _ in range(pleats)])
            phase=np.array([rng.uniform(0,2*pi) for _ in range(pleats)])
            sway=[rng.uniform(-1,1) for _ in range(pleats+1)]
            P=np.zeros((m,n,3))
            for i in range(m):
                f=i/(m-1);z=f*z1
                # Broad centerline drape changes the fold widths continuously:
                # tethered top, heavier midsection, softer spread at bottom.
                mix=f*f*(3-2*f)
                w=(1-mix)*bot+mix*top+.20*mid*np.sin(pi*f)*np.sin(phase+f*2.6)
                w=np.maximum(w,.22);edge=np.r_[0,np.cumsum(w)];edge/=edge[-1]
                pinch=gather[2]*math.exp(-((z-gather[1])/gather[3])**2) if gather else 0
                # A tied panel fans toward the knot and back out below.
                squeeze=1-.64*pinch
                for j in range(n):
                    q=j/(n-1)*pleats;k=min(pleats-1,int(q));g=q-k
                    # Strictly monotone x, continuous y at the common valleys.
                    asym=.07*waves[k]*sin(pi*g)
                    ug=g+.035*sin(2*pi*g)+asym
                    gg=g+.17*waves[k]*sin(pi*g)
                    crest=max(0,sin(pi*gg))**shape[k]
                    # An unequal shoulder on many folds makes cloth
                    # cross sections look less like perfect round tubes.
                    shoulder=.12*max(0,sin(2*pi*gg))**1.7 if waves[k]>.05 else .08*max(0,-sin(2*pi*gg))**2
                    u=edge[k]+(edge[k+1]-edge[k])*ug
                    sv=sway[k]*(1-g)+sway[k+1]*g
                    drift=.012*sv*sin(z*1.08+q*.30)+.007*sin(z*2.85+q*.49)+.003*sin(z*6.3+q*.72)
                    x=x0+(x1-x0)*u+drift
                    if gather:x=gather[0]+(x-gather[0])*squeeze
                    # Gravity softens depth near the hem, while the knot
                    # compresses but thickens the gathered fabric.
                    depth=.056*amp[k]*(.72+.23*sin(pi*f)+.20*cos(z*1.15+phase[k]))*(1+.38*pinch)
                    roll=depth*(crest+shoulder)
                    y_=y-roll+.010*sin(z*1.65+q*.39)+.004*sin(z*5.5+q*.71)-.039*pinch
                    # Light pooling at the floor, with a thick sewn hem.
                    hem=.004+.006*(.5+.5*sin(q*1.65+.3))
                    z_=z+hem*(1-f)**18
                    y_+=.012*sin(q*1.8)*(1-f)**20
                    P[i,j]=(x,y_,z_)
            # Use top-row fabric length rather than the projected width in
            # order to preserve the damask size around gathered folds.
            U=arclen(P[-1:],1).repeat(m,0);V=arclen(P,0)
            UV=np.stack((U+.23*seed,V+.31*seed),-1)
            ob=grid(drapery,P,UV)
            thick=ob.modifiers.new('Heavy textile thickness','SOLIDIFY');thick.thickness=.0015;thick.offset=0;thick.use_rim=True
            # The bias hem is part of the sewn edge, subtle at viewing scale.
            cord(fabric_edge,[tuple(v) for v in P[0,::2]+np.array((0,-.0009,.0011))],.0020)
            side=-1 if seed==3 else 0
            cord(fabric_edge,[tuple(v) for v in P[::2,side]+np.array((0,-.00085,0))],.00155)
            return ob
        first=len(s.objects)
        lx=on(109,150,1.95).x;rx=on(674,150,1.95).x
        drape(lx-1.25,lx,1.93,20,3,(on(118,300,1.93).x,on(118,300,1.93).z,.27,.68))
        tied=on(709,268,1.9)
        tie_ob=drape(rx,rx+.66,1.9,11,4,(tied.x,tied.z,.92,.51))
        coords=np.asarray([tuple(v.co) for v in tie_ob.data.vertices]);z0=coords[np.argmin(abs(coords[:,2]-tied.z)),2]
        cut=coords[abs(coords[:,2]-z0)<.002];tx0,tx1=cut[:,0].min(),cut[:,0].max()
        yy=cut[:,1].min()-.005;backy=cut[:,1].max()
        braid=material('Muted silk tieback',(.17,.087,.034),.83,0,(240,220,220))
        # Wrapped cord follows the actual compressed drape envelope with
        # gentle front sag and end turnback, not a floating straight line.
        sxorder=np.argsort(cut[:,0]);xv=cut[sxorder,0];yv=cut[sxorder,1]
        for dz in (-.003,.003):
            line=[]
            for f in np.linspace(0,1,65):
                x=tx0+(tx1-tx0)*f
                front_y=float(np.interp(x,xv,yv))
                expected=backy-(backy-yy)*sin(pi*f)**.68
                line.append((x,min(expected,front_y-.004),z0+dz-.012*sin(pi*f)))
            cord(braid,line,.00265)
        tie_end=(tx1-.012,backy-.010,z0-.004)
        cord(braid,[tie_end,(tie_end[0]+.007,tie_end[1]-.011,z0-.092)],.00325)
        tpos=(tie_end[0]+.007,tie_end[1]-.011,z0-.134)
        lathe(braid,tpos,[(0,.008),(.012,.010),(.042,.005),(.046,.005)],24)
        for j in range(16):
            a_=2*pi*j/16
            pts=[(tpos[0]+(.005+.004*f)*cos(a_+.10*f),tpos[1]+(.005+.004*f)*sin(a_+.10*f),tpos[2]+.043*(1-f)) for f in np.linspace(0,1,12)]
            cord(braid,pts,.00072)
        drape(on(735,150,2.02).x,rx+1.8,2.04,19,6)
        cloths=since(first)
        # ------------------------------------------------------------------ tables
        TY,TOP=1.38,None
        TOP=on(675,297,TY-.17).z
        table_edges=[]
        def side_table(x0,x1):
            cx,w=(x0+x1)/2,x1-x0
            box(table_wood,cx,TY,TOP-.011,w,.42,.022,.004)
            box(table_trim,cx,TY,TOP-.027,w-.022,.4,.01,.003)
            box(table_wood,cx,TY,TOP-.033,w-.031,.39,.009,.0028)
            box(table_wood,cx,TY,TOP-.082,w-.05,.366,.10,.002)
            box(void,cx,TY-.184,TOP-.081,w-.084,.002,.069,.001)
            box(table_wood,cx,TY-.186,TOP-.0805,w-.095,.005,.060,.0023)
            for dx in (-1,1): box(leg_wood,cx+dx*(w-.098)/2,TY-.189,TOP-.0805,.004,.003,.061,.001)
            for dz in (-1,1): box(table_trim,cx,TY-.189,TOP-.0805+dz*.027,w-.102,.004,.004,.001)
            # The apron is a real rail at the bottom; a little edge catch
            # reveals the actual mortise-and-tenon silhouette.
            box(table_trim,cx,TY-.190,TOP-.121,w-.068,.009,.009,.0015)
            table_edges.append(rod(case,(x0+.004,TY-.211,TOP-.003),(x1-.004,TY-.211,TOP-.003),.0035))
            box(table_wood,cx,TY-.187,TOP-.127,w-.05,.006,.01,.002)
            for x in (x0+.05,x1-.05):
                for y in (TY-.155,TY+.155):
                    Hleg=TOP-.03
                    square_post(leg_wood,x,y,[(.008,.021,.021),(.035,.022,.022),(.09,.022,.022),(Hleg*.76,.024,.024),(Hleg-.055,.0285,.0285),(Hleg-.005,.0285,.0285)],.003)
                    box(table_trim,x,y,Hleg-.078,.059,.059,.010,.0018)
        first=len(s.objects)
        side_table(on(74,300,TY-.2).x,on(262,300,TY-.2).x)
        side_table(on(612,297,TY-.2).x,on(756,297,TY-.2).x)
        tables=since(first)
        # ------------------------------------------------------------------- lamps
        silk=bpy.data.materials.new('Cream silk'); silk.use_nodes=True
        nt=silk.node_tree; n_,l_=nt.nodes,nt.links.new
        n_.clear()
        diff=n_.new('ShaderNodeBsdfDiffuse'); diff.inputs[0].default_value=(.46,.32,.19,1)
        trans=n_.new('ShaderNodeBsdfTranslucent'); trans.inputs[0].default_value=(.81,.66,.43,1)
        mixs=n_.new('ShaderNodeMixShader'); mixs.inputs[0].default_value=.69
        l_(diff.outputs[0],mixs.inputs[1]); l_(trans.outputs[0],mixs.inputs[2])
        l_(mixs.outputs[0],n_.new('ShaderNodeOutputMaterial').inputs[0])
        weave=n_.new('ShaderNodeTexNoise'); weave.inputs['Scale'].default_value=630
        weave.inputs['Detail'].default_value=2; weave.inputs['Roughness'].default_value=.64
        fabric_uv=n_.new('ShaderNodeTexCoord').outputs['UV']
        l_(fabric_uv,weave.inputs['Vector'])
        warp=n_.new('ShaderNodeTexWave'); warp.wave_type='BANDS'; warp.bands_direction='X'; warp.inputs['Scale'].default_value=230; warp.inputs['Distortion'].default_value=.40
        weft=n_.new('ShaderNodeTexWave'); weft.wave_type='BANDS'; weft.bands_direction='Y'; weft.inputs['Scale'].default_value=278; weft.inputs['Distortion'].default_value=.35
        l_(fabric_uv,warp.inputs['Vector']); l_(fabric_uv,weft.inputs['Vector'])
        crossed=n_.new('ShaderNodeMath'); crossed.operation='MULTIPLY'; l_(warp.outputs['Fac'],crossed.inputs[0]); l_(weft.outputs['Fac'],crossed.inputs[1])
        fiber=n_.new('ShaderNodeMath'); fiber.operation='MULTIPLY_ADD'; l_(weave.outputs['Fac'],fiber.inputs[0]); fiber.inputs[1].default_value=.44; l_(crossed.outputs[0],fiber.inputs[2])
        cloth_bump=n_.new('ShaderNodeBump'); cloth_bump.inputs['Strength'].default_value=.14; cloth_bump.inputs['Distance'].default_value=.00065
        l_(fiber.outputs[0],cloth_bump.inputs['Height'])
        l_(cloth_bump.outputs['Normal'],diff.inputs['Normal']); l_(cloth_bump.outputs['Normal'],trans.inputs['Normal'])
        seam_dark=material('Shade binding',(.05,.022,.009),.7)
        bulbs,shades=[],[]
        def table_lamp(px):
            base=on(px,290,TY); x,y=base.x,TY
            k=on(px,200,TY).z-on(px,201,TY).z                    # metres per photo pixel
            lowest=TOP+.44+(.066 if px<384 else .092); H=(71 if px<384 else 63)*k; R0,R1=54*k,31.5*k
            n,m=120,38; P=np.zeros((m,n,3))
            ribs=6; twist=pi/6+.11
            for i in range(m):
                t=i/(m-1)
                R=R1+(R0-R1)*((1-t)**1.75*.86+.14*(1-t))
                for j in range(n):
                    a=2*pi*j/n
                    q=((a-twist)%(2*pi/ribs))-pi/ribs
                    flat=cos(pi/ribs)/cos(q)
                    # Slightly tensioned panels between the binding ribs.
                    panel=math.cos(q*ribs/2)**2
                    r_=R*(1-.70*(1-flat))+.0025*panel*sin(pi*t)**1.25+.0006*sin(17*a+sin(t*2.5))*sin(pi*t)
                    hem=.0026*(1-(q/(pi/ribs))**2)*(1-t)**7
                    P[i,j]=(x+r_*cos(a),y+r_*sin(a),lowest+H*t-hem)
            silk_U=arclen(P,1)
            silk_V=arclen(P,0)
            shades.append(grid(silk,P,np.stack((silk_U,silk_V),-1),False,True))
            for r_i in range(ribs):
                a=twist+2*pi*r_i/ribs; j=int(round(a/(2*pi)*n))%n
                cord(seam_dark,[tuple(np.array((x,y,0))+(P[i,j]-np.array((x,y,0)))*np.array((1.004,1.004,1))) for i in range(m)],.0029)
            for i in (0,m-1): cord(seam_dark,[tuple(P[i,j]) for j in range(n)],.0032,True)
            rod(lamp_bronze,(x,y,lowest+H*.2),(x,y,lowest+H+.03),.004)
            lathe(lamp_bronze,(x,y,lowest+H+.012),[(0,.022),(.006,.024),(.01,.01),(.02,.008),(.028,.013),(.036,.009),(.046,.003)],24)
            # Square bronze column with inlaid burr panels on stepped feet.
            for z,w,h in ((.006,.158,.012),(.019,.138,.014),(.034,.112,.016),(.05,.094,.014)):
                box(lamp_bronze,x,y,TOP+z,w,w,h,.003)
            for sx in (-1,1):
                for sy in (-1,1): box(lamp_dark,x+sx*.0475,y+sy*.0475,TOP+.26,.015,.015,.406,.002)
            box(lamp_dark,x,y,TOP+.13,.074,.074,.2,.003)
            box(lamp_dark,x,y,TOP+.236,.112,.112,.012,.002)
            box(lamp_dark,x,y,TOP+.348,.091,.091,.212,.0027)
            box(column_wood,x,y-.046,TOP+.348,.073,.004,.177,.0022)
            for side in (-1,1):
                box(lamp_bronze,x+side*.038,y-.047,TOP+.348,.0025,.0028,.181,.0007)
                box(lamp_bronze,x,y-.047,TOP+.348+side*.091,.076,.0028,.0025,.0007)
            for z in (.066,.457):
                box(lamp_bronze,x,y,TOP+z,.12,.12,.008,.002)
            for z,w,h in ((.470,.134,.016),(.483,.146,.01),(.495,.07,.016)):
                box(lamp_bronze,x,y,TOP+z,w,w,h,.003)
            rod(lamp_bronze,(x,y,TOP+.49),(x,y,lowest+.1),.008)
            bulbs.append((light((x-.01,y-.095,lowest+H*.50),4.3,(1,.89,.68),.067),light((x,y,lowest+H*.3),41,(1,.80,.56),.075),light((x,y,lowest+H*.45),4,(1,.76,.48),.12)))
            return x,lowest
        first=len(s.objects)
        lamps_x=[table_lamp(149)[0],table_lamp(673)[0]]
        lamp_parts=since(first)
        # A few volumes lie beside the left lamp.
        for z,w,d,h,kind,dx in ((0,.27,.19,.026,'brown',.13),(.026,.24,.17,.02,'calf',.12),(0,.15,.2,.03,'dark',-.1)):
            x=lamps_x[0]+dx
            box(hides[kind],x,TY-.03,TOP+z+.0015,w,d,.003,.001); box(hides[kind],x,TY-.03,TOP+z+h-.0015,w,d,.003,.001)
            box(pages,x,TY-.028,TOP+z+h/2,w-.012,d-.008,h-.006)
            box(hides[kind],x-w/2,TY-.03,TOP+z+h/2,.004,d,h,.001)
        # ------------------------------------------------------------------- roses
        glass=bpy.data.materials.new('Clear glass'); glass.use_nodes=True
        gi=glass.node_tree.nodes['Principled BSDF'].inputs
        gi['Transmission Weight'].default_value=1; gi['Roughness'].default_value=.02; gi['IOR'].default_value=1.47; gi['Base Color'].default_value=(.97,.98,.96,1)
        RY=1.2
        rc=on(614,262,RY); k=on(614,200,RY).z-on(614,201,RY).z
        lathe(glass,(rc.x,RY,TOP),[(0,.05),(.004,.055),(.02,.075),(.06,.098),(.1,.1),(.122,.092),(.122,.089),(.1,.096),(.06,.094),(.022,.07),(.012,.03)],64,False)
        petals=material('Garden rose',(.93,.85,.68),.54)
        pn=petals.node_tree; pbs=pn.nodes['Principled BSDF'].inputs
        tint=pn.nodes.new('ShaderNodeValToRGB')
        tint.color_ramp.elements[0].position=.0; tint.color_ramp.elements[0].color=(.80,.69,.48,1)
        tint.color_ramp.elements[1].position=1.0; tint.color_ramp.elements[1].color=(.98,.92,.76,1)
        pn.links.new(pn.nodes.new('ShaderNodeObjectInfo').outputs['Random'],tint.inputs[0]); pn.links.new(tint.outputs[0],pbs['Base Color'])
        gi=petals.node_tree.nodes['Principled BSDF'].inputs
        gi['Subsurface Weight'].default_value=.16; gi['Subsurface Scale'].default_value=.006; gi['Specular IOR Level'].default_value=.2
        foliage=[material('Rose leaf',c,.45) for c in ((.02,.045,.012),(.035,.06,.016))]
        def rose(head,normal,size,seed,openness):
            r=random.Random(seed); T=normal.to_track_quat('Z','Y').to_matrix(); V=[];F=[]
            count=30
            for q in range(count):
                f=q/(count-1); a=q*2.399+r.uniform(-.2,.2)
                half=.95-.25*f; hgt=size*(.98-.3*f**1.5); rad=size*(.05+.55*f**.9)
                flare=openness*f*f; lean=r.uniform(-.06,.06)
                R_,C_=12,17
                for i in range(R_):
                    v=i/(R_-1)
                    for j in range(C_):
                        u=j/8-1
                        th=a+u*half*(.5+.5*sin(pi*min(1,v*.72+.1)))*(1-.22*v**6*u*u)
                        cup=rad*(.35+.65*sin(pi/2*min(1,v*1.5)))+size*flare*v**2.2
                        curl=size*.09*max(0,v-.75)*4*f
                        zz=-size*.42+hgt*v*(1-.09*u*u-.24*abs(u)**5)-curl*(.5+.5*u*u)+size*(lean+.02*sin(5*th))*v
                        V.append(head+T@Vector(((cup+curl)*cos(th),(cup+curl)*sin(th),zz)))
                        if i and j:
                            e=len(V)-1; F.append((e-C_-1,e-C_,e,e-1))
            o=mesh(petals,V,F)
            for p in o.data.polygons: p.use_smooth=True
            return o
        first=len(s.objects)
        crown=on(614,266,RY)
        blooms=0
        for j in range(35):
            f=(j+.5)/35; tilt=math.acos(1-f*1.2); az=j*2.39996+.3
            n_=Vector((sin(tilt)*cos(az),sin(tilt)*sin(az),max(-.25,cos(tilt))))
            size=dice.uniform(.051,.082)
            head=Vector((crown.x,RY,TOP+.195))+Vector((n_.x*56*k*.84,n_.y*.2,n_.z*58*k*.72))+Vector([dice.uniform(-.017,.017) for _ in range(3)])
            rose(head,(n_+Vector((dice.uniform(-.35,.35),-.3+dice.uniform(-.2,.2),.25+dice.uniform(-.2,.3)))).normalized(),size,j,dice.uniform(.04,.4))
        for j in range(40):
            az=dice.uniform(0,6.28); c_=Vector((crown.x+.2*cos(az),RY+.17*sin(az),TOP+.165+dice.uniform(-.03,.06)))
            leaf=ball(foliage[j%2],*c_,.045,(1,.45,.07)); leaf.rotation_euler=(dice.uniform(-.7,.7),dice.uniform(-.6,.6),az)
        rose_parts=since(first)
        rod(foliage[0],(crown.x,RY,TOP+.02),(crown.x,RY,TOP+.2),.045)
        # Small water glass at the far end of the table
        wx=on(716,285,TY-.02).x
        lathe(glass,(wx,TY-.02,TOP),[(0,.034),(.006,.036),(.05,.04),(.13,.05),(.13,.0475),(.05,.0375),(.014,.03)],48,False)
        # ---------------------------------------------------------------- loveseat
        def upholstery():
            c=Cloth(1.7,1.7,1400,(130,91,55),61); r=c.r
            for p in c.scatter(26,.27):
                a=r.uniform(0,6.28)
                for k in range(3):
                    curl=r.choice((-1,1))*r.uniform(1.2,2.6)
                    stem=c.spine(p,a+2.1*k,r.uniform(.16,.3),curl)
                    c.line(stem,(120,76,36),.0085,.003); c.line(stem,(172,126,80),.0055,.0018)
                    for j in (14,24,34):
                        q=stem[j]; b=math.atan2(q[1]-stem[j-2][1],q[0]-stem[j-2][0])
                        c.leaf(q,b+r.choice((-1,1))*r.uniform(.4,1.1),r.uniform(.07,.13),r.uniform(.022,.036),r.uniform(-1.2,1.2),4,
                               (184,142,94),(204,166,116),(150,100,56),.0009)
            for p in c.scatter(44,.205):
                a=r.uniform(0,6.28)
                for k in range(r.choice((3,4))):
                    c.leaf(p,a+1.7*k+r.uniform(-.3,.3),r.uniform(.12,.18),r.uniform(.036,.052),r.uniform(-.9,.9),5,
                           (192,152,102),(212,176,126),(152,104,60),.0011)
                c.flower(p,r.uniform(.05,.078),(200,162,112),(220,188,140),(156,110,66),4,8)
            c.soften(.006,.045,.93,(130,91,55),.10,.035)
            return fabric_surface(c.finish('Ochre damask',.87,.12,(920,1080),.18,.10,1.055,.060),'seat',2)
        damask=upholstery()
        def dyed(m,f):
            q=m.copy()
            for node in q.node_tree.nodes:
                if node.type=='MAP_RANGE' and node.inputs[4].default_value>.8:
                    node.inputs[3].default_value*=f; node.inputs[4].default_value*=f
            return q
        damask_back=dyed(damask,.69); damask_arm=dyed(damask,.61); damask_deck=dyed(damask,1.13)
        def pale_print():
            c=Cloth(1.1,1.1,1500,(151,115,75),66); r=c.r
            for p in c.scatter(20,.21):
                a=r.uniform(0,6.28)
                for k in range(4):
                    c.leaf(p,a+1.6*k,r.uniform(.1,.19),r.uniform(.035,.055),r.uniform(-1,1),5,(176,136,88),(190,152,104),(116,74,42),.0012)
                if r.random()<.5:
                    c.line(c.spine(p,a,r.uniform(.1,.22),r.uniform(-2.5,2.5)),(70,40,20),.004,.001)
                    c.leaf(p,a+.8,r.uniform(.06,.1),.018,r.uniform(-1,1),4,(96,58,28),(120,76,40),(62,36,18),.001)
            c.soften(.006,.05,.9,(151,115,75),.1,.06)
            return fabric_surface(c.finish('Pale damask',.88,.11,(950,1120),.18,.10,1,.060),'seat',2)
        pale=pale_print()
        def cushion_print():
            c=Cloth(1.1,1.1,1700,(104,66,42),62); r=c.r
            for p in c.scatter(26,.19):
                a=r.uniform(0,6.28)
                for k in range(5):
                    c.leaf(p,a+1.26*k,r.uniform(.11,.17),r.uniform(.034,.05),r.uniform(-1,1),5,(134,98,66),(154,118,84),(78,46,26),.0013)
                c.flower(p,r.uniform(.045,.07),(146,110,78),(166,130,96),(84,50,28),4,9)
            c.soften(.005,.04,.86,(104,66,42),.09,.045)
            a=np.asarray(c.im,dtype=np.float32);mid=np.array((110,71,45),dtype=np.float32)
            c.im=Image.fromarray(np.uint8(np.clip(mid+.78*(a-mid),0,255)))
            return fabric_surface(c.finish('Brocaded cushion',.88,.12,(950,1120),.18,.075,1,.060),'seat',2)
        brocaded=cushion_print()
        def toile():
            c=Cloth(1.1,1.1,1300,(34,45,58),63); r=c.r
            for p in c.scatter(62,.115):
                a=r.uniform(0,6.28)
                for k in range(3):
                    c.line(c.spine(p,a+2*k+.5,r.uniform(.12,.2),r.uniform(-2,2)),(196,178,140),.011,.003); c.leaf(p,a+2*k,r.uniform(.07,.13),r.uniform(.02,.036),r.uniform(-1.5,1.5),4,(190,172,134),(214,198,164),(30,36,44),.0014)
                if r.random()<.5: c.flower(p,r.uniform(.03,.05),(190,172,136),(216,202,170),(24,28,36),3,7)
            c.soften(.005,.04,.92,(34,45,58),.09,.08)
            return fabric_surface(c.finish('Blue floral linen',.91,.07,(1100,1100),.12,.09,1,.06),'seat',2)
        toile=toile()
        piping=material('Ochre welt',(.34,.13,.042),.82,0,(140,140,140))
        turned=math.radians(36.7)
        A_=Vector((cos(turned),sin(turned),0)); B_=Vector((-sin(turned),cos(turned),0)); O_=Vector((-.785,-.70,0))
        def seat(u,v,z): return O_+A_*u+B_*v+Vector((0,0,z))
        def seats(Q): 
            Q=np.asarray(Q,float)
            return np.array(O_)+Q[...,:1]*np.array(A_)+Q[...,1:2]*np.array(B_)+Q[...,2:]*np.array((0,0,1.))
        def onseat(px,py,v):
            d=ray(px,py); t=(O_+B_*v-camera_at).dot(B_)/d.dot(B_); q=camera_at+d*t-O_
            return q.dot(A_),v,q.z
        def smooth(t): return t*t*(3-2*t)
        def pad(outline,z0,z1,crown,bulge,seed,mat=damask,centre=None,welt=True,shift=(0,0)):
            """Stuffed cushion with a boxed border, welted top and bottom."""
            E=np.asarray(outline,float); n=len(E)
            c=np.asarray(centre if centre is not None else E.mean(0),float)
            T=np.roll(E,-1,0)-np.roll(E,1,0); T/=np.linalg.norm(T,axis=1)[:,None]; N=np.stack((T[:,1],-T[:,0]),1)
            rows=[]
            # The side front has a worn, gently bowed shape under sitting
            # pressure; the rear and T-wing edges retain firmer stuffing.
            boundary=np.zeros(n)
            if crown>0:
                ux,vx=E[:,0],E[:,1]
                boundary=(-.011*np.exp(-((ux-.08)/.22)**2-((vx-.04)/.16)**2)
                          -.008*np.exp(-((ux+.23)/.14)**2-((vx-.52)/.16)**2)
                          +.0026*np.sin(ux*16+vx*8+seed))
            for k in range(15):
                q=k/14; rows.append(np.c_[E+N*bulge*(sin(pi*q)**.6),z0+(z1-z0)*q+boundary*q])
            side=np.array(rows); side+=np.concatenate((N[None]*1.,np.zeros((1,n,1))),-1)*ripple(side,9,.004,seed)[...,None]
            arc=arclen(side[7:8],1).repeat(15,0)
            grid(mat,seats(side),np.stack((arc+shift[0]+.9,side[...,2]+shift[1]),-1),False,True)
            rows=[]
            for k in range(46):
                t=k/45; f=(1-t)**1.0
                p=c+(E-c)*f
                z=z1+crown*(1-f**3.4)-.0035*math.exp(-((1-f)/.03)**2)+boundary*f**2
                rows.append(np.c_[p,z])
            topm=np.array(rows); lift=ripple(topm*np.array((1,1,0)),7.5,.0075,seed+1)*(1-np.linspace(1,0,46)**6)[:,None]
            topm[...,2]+=lift
            if crown>0:
                u,v=topm[...,0],topm[...,1]
                topm[...,2]-=.036*np.exp(-(((u-.055)/.24)**2+((v-.34)/.20)**2))
                topm[...,2]-=.011*np.exp(-(((u+.25)/.11)**2+((v-.48)/.17)**2))
                # Small cloth folds gently taper near the squeezed front
                # of the seat, rather than regular noise across the whole.
                topm[...,2]+=.0050*np.sin(u*48+v*24)*np.exp(-((v-.105)/.088)**2)*np.clip(1-np.abs(u)/.44,0,1)
            grid(mat,seats(topm),topm[...,:2]+np.array(shift),False,True)
            if welt:
                for z,shift_z in ((z0+.002,np.zeros(n)),(z1,boundary)): cord(piping,[tuple(p) for p in seats(np.c_[E+N*.002,z+shift_z])],.0042,True)
        def outline(points,radius=.03,step=.012):
            """Round each corner of a polygon and space the points evenly."""
            out_=[]; n=len(points)
            for i,p in enumerate(points):
                p=np.array(p,float); a=np.array(points[i-1],float); b=np.array(points[(i+1)%n],float)
                da=(a-p)/np.linalg.norm(a-p); db=(b-p)/np.linalg.norm(b-p); r_=min(radius,np.linalg.norm(a-p)/2.05,np.linalg.norm(b-p)/2.05)
                for t in np.linspace(0,1,9): out_.append(p+da*r_*(1-t)**2+db*r_*t**2)
            out_=np.array(out_); loop_=np.r_[out_,out_[:1]]; l=np.r_[0,np.cumsum(np.linalg.norm(np.diff(loop_,axis=0),axis=1))]
            q=np.arange(0,l[-1]-step/2,step)
            return np.c_[np.interp(q,l,loop_[:,0]),np.interp(q,l,loop_[:,1])]
        chair_start=len(s.objects)
        # Deck, then a T-shaped seat cushion wrapping the front of both arms.
        pad(outline([(-.475,.035),(.475,.035),(.475,.7),(-.475,.7)],.04),.05,.285,.0,.006,5,damask_deck,welt=True,shift=(.3,.2))
        pad(outline([(-.485,0),(.485,0),(.485,.15),(.335,.17),(.335,.72),(-.335,.72),(-.335,.17),(-.485,.15)],.05),
            .287,.430,.067,.021,9,centre=(.025,.14),shift=(.1,.55))
        def arm(sign,seed):
            m,n=60,90; reach=.69; nose=.17; hw=.082; zb=.06; zc=.47
            def ring(v):
                zt=.653-.048*smooth(min(1,max(0,(.53-v)/.42)))+.005*sin(6*v+seed)
                radius=hw*(1.16-.28*smooth(min(1,max(0,(v-.18)/.51))))
                Q=np.zeros((n,3))
                for j in range(n):
                    g=j/(n-1)
                    if g<.3: u,z=-radius*.95,zb+(zt-radius-zb)*g/.3
                    elif g<.7:
                        a=pi*(1-(g-.3)/.4); u,z=radius*cos(a)*(1.12 if cos(a)>0 else 1),zt-radius+radius*sin(a)
                    else:
                        f=(g-.7)/.3; u,z=radius*(1.12-.23*smooth(min(1,f*4))),zt-radius-(zt-radius-zb)*f
                    Q[j]=(u,v,z)
                return Q
            rows=[]
            for i in range(26):
                phi=pi/2*(1-i/25); Q=ring(nose); f=cos(phi)
                Q[:,0]*=f**.62+1e-4; up_z=Q[:,2]>zc
                Q[up_z,2]=zc+(Q[up_z,2]-zc)*(f**.8)
                Q[:,1]=nose-.145*sin(phi)
                rows.append(Q)
            rows+=[ring(nose+(reach-nose)*(i/m)) for i in range(1,m+1)]
            P=np.array(rows); P[...,0]=sign*(.435+P[...,0])
            P+=ripple(P,11,.004,seed)[...,None]*np.array((1,.2,.5))
            crease=.0038*np.sin(P[...,1]*72+P[...,2]*23+seed)*np.exp(-((P[...,1]-.19)/.18)**2)*np.exp(-((P[...,2]-.51)/.085)**2)
            P[...,0]+=sign*crease
            U=arclen(P[60:61],1).repeat(len(P),0); V=arclen(P,0)
            grid(damask_arm,seats(P),np.stack((U+.37*seed,V+.23*seed),-1),sign<0)
            # Bias seam around the rolled front is sewn to the upholstery,
            # its path follows the actual changing cross-section.
            k=19
            seam=P[k].copy()
            seam[:,1]-=.0012
            cord(piping,[tuple(p) for p in seats(seam[8:-8:2])],.00155)
        arm(1,2); arm(-1,3)
        def back():
            m,n=90,80; P=np.zeros((m,n,3)); W=.53
            for i in range(m):
                u=W*(2*i/(m-1)-1); e=abs(u)/W
                close=math.sqrt(max(0,1-max(0,(e-.86)/.14)**2)); 
                zt=.868-.012*e**2-.045*max(0,u/W)**3-.06*(1-close); hw=.075*(.45+.55*close); v0=.8-.12*e**2.2
                for j in range(n):
                    g=j/(n-1)
                    if g<.42: f=g/.42; v,z=v0-hw-.13*(1-f)**1.2,.33+(zt-hw-.33)*f
                    elif g<.66: a=pi*(1-(g-.42)/.24); v,z=v0+hw*cos(a),zt-hw+hw*sin(a)
                    else: f=(g-.66)/.34; v,z=v0+hw*(1-.3*smooth(f)),zt-hw-(zt-hw-.05)*f
                    P[i,j]=(u*.90-.095,v-.035,z)
            P+=ripple(P,8,.004,17)[...,None]*np.array((.2,1,.4))
            U=arclen(P,0)[:,n//2:n//2+1].repeat(n,1); V=arclen(P[m//2:m//2+1],1).repeat(m,0)
            grid(damask_back,seats(P),np.stack((U+.2,V+.7),-1),True)
            for i in (0,m-1): 
                c=P[i].mean(0); grid(damask_back,seats(np.array([P[i],c+(P[i]-c)*.02])),np.stack((np.array([V[i],V[i]]),np.array([0*V[i],0*V[i]+.1])),-1),i>0)
            k=int(n*.54); cord(piping,[tuple(p) for p in seats(P[2:-2,k]+np.array((0,0,.002)))],.0045)
        back()
        def pillow(mat,corners,loft,seed,uvshift,welt=piping,slump=.034,pinch=.12,corner=.04):
            """Knife-edge pillow between four measured corners (TL, TR, BR, BL)."""
            n=72; C=np.array([tuple(c) for c in corners],float); r=np.random.RandomState(seed)
            u,v=np.meshgrid(np.linspace(0,1,n),np.linspace(0,1,n))
            x=2*u-1; y=2*v-1
            uu=.5+.5*x*(1-pinch*(1-y*y)*np.abs(x)**2); vv=.5+.5*y*(1-pinch*(1-x*x)*np.abs(y)**2)
            uu=.5+(uu-.5)*(1-corner*y**6); vv=.5+(vv-.5)*(1-corner*x**6)
            base=((1-uu)*(1-vv))[...,None]*C[0]+(uu*(1-vv))[...,None]*C[1]+(uu*vv)[...,None]*C[2]+((1-uu)*vv)[...,None]*C[3]
            N=np.cross(C[1]-C[0],C[3]-C[0]); N/=np.linalg.norm(N)
            if np.dot(N,np.array(camera_at)-C.mean(0))<0: N=-N
            env=np.clip((1-x**2)*(1-y**2),0,1)**.5
            # Folds radiate from the corners and die away over the stuffing.
            fold=0
            for cx_,cy_ in ((-1,-1),(1,-1),(1,1),(-1,1)):
                d=np.hypot(x-cx_,y-cy_); ang=np.arctan2(y-cy_,x-cx_)
                fold=fold+np.sin(ang*r.uniform(9,14)+r.uniform(0,6))*np.exp(-(d/.62)**2)
            edge=np.sin(x*r.uniform(16,22)+r.uniform(0,6))*np.abs(y)**9+np.sin(y*r.uniform(16,22)+r.uniform(0,6))*np.abs(x)**9
            dent=np.exp(-(((x-r.uniform(-.2,.2))/.5)**2+((y+.55)/.3)**2))
            contact=np.exp(-(((x+.34)/.36)**2+((y-.62)/.33)**2))
            depth=loft*env*(1+.10*fold+.20*edge-.22*dent-.14*contact)
            w=np.linalg.norm(C[1]-C[0]); h=np.linalg.norm(C[3]-C[0])
            base=base-np.array((0,0,slump))*(np.abs(x)**2*(1-v)*(1+.22*x))[...,None]
            UV=np.stack((u*w+uvshift[0],(1-v)*h+uvshift[1]),-1)
            for side in (1,-1): grid(mat,base+N*(side*depth)[...,None],UV,side>0)
            ring=np.concatenate((base[0],base[1:,-1],base[-1,-2::-1],base[-2:0:-1,0]))
            cord(welt,[tuple(p) for p in ring],.0038,True)
        S_=lambda px,py,v: seat(*onseat(px,py,v))
        pillow(pale,[S_(25,337,.60),S_(219,320,.60),S_(228,434,.47),S_(46,456,.47)],.093,4,(.55,.95),slump=.058,pinch=.16,corner=.065)
        pillow(brocaded,[S_(64,350,.45),S_(176,337,.45),S_(187,439,.31),S_(94,465,.31)],.078,8,(.33,.4),material('Dark welt',(.12,.05,.018),.8),slump=.052,pinch=.19,corner=.09)
        chair_parts=since(chair_start)
        nearer=Matrix.Translation(camera_at)@Matrix.Scale(.84,4)@Matrix.Translation(-camera_at)
        for o in chair_parts: o.matrix_world=nearer@o.matrix_basis
        # Blue floral chair standing behind the loveseat
        first=len(s.objects)
        pillow(toile,[on(-60,262,.42),on(74,258,.42),on(84,384,.36),on(-60,392,.36)],.10,12,(.1,.2),material('Blue welt',(.03,.045,.07),.8),.0,-.05,.16)
        blue_parts=since(first)
        # ------------------------------------------------------- lid, prop and desk
        first=len(s.objects)
        LY=.40
        low,tip,rear=on(190,267,LY),on(488,62,LY),on(335,222,LY+1.1)
        slope=(tip-low).normalized(); S=(tip-low).length
        up_=slope.cross(rear-low).normalized()
        if up_.z<0: up_=-up_
        deep=up_.cross(slope)
        if deep.y<0: deep=-deep
        frame=Matrix((slope,deep,up_)).transposed().to_4x4(); frame.translation=low
        def onlid(px,py):
            d=ray(px,py); q=camera_at+d*((low-camera_at).dot(up_)/d.dot(up_))-low
            return q.dot(slope),q.dot(deep)
        edge=[onlid(*p) for p in ((488,62),(488,73),(481,86),(470,101),(458,117),(446,130),(428,144),(405,162),(384,181),(360,202),(331,226),(302,238),(268,248),(236,256),(206,263),(190,267))]
        shape=[edge[0]]
        for i in range(len(edge)-1):
            p0,p1,p2,p3=(np.array(edge[max(0,min(len(edge)-1,i+k))]) for k in (-1,0,1,2))
            for q in np.linspace(0,1,9)[1:]:
                shape.append(tuple(.5*(2*p1+(p2-p0)*q+(2*p0-5*p1+4*p2-p3)*q*q+(3*p1-p0-3*p2+p3)*q**3)))
        lacquer=cabinet('Lid lacquer',(.0035,.0032,.003),'X',.23,False,True)
        nt=lacquer.node_tree; bsdf=nt.nodes['Principled BSDF']
        gloss=nt.nodes.new('ShaderNodeBsdfAnisotropic'); gloss.inputs['Color'].default_value=(.46,.44,.41,1)
        gloss.inputs['Roughness'].default_value=.24
        # Microscopic irregular polishing texture on the glossy finish.
        loc=nt.nodes.new('ShaderNodeTexCoord')
        fine=nt.nodes.new('ShaderNodeTexNoise'); fine.inputs['Scale'].default_value=180; fine.inputs['Detail'].default_value=3
        nt.links.new(loc.outputs['Object'],fine.inputs['Vector'])
        micro=nt.nodes.new('ShaderNodeBump'); micro.inputs['Strength'].default_value=.09; micro.inputs['Distance'].default_value=.00007
        nt.links.new(fine.outputs['Fac'],micro.inputs['Height']); nt.links.new(micro.outputs['Normal'],gloss.inputs['Normal'])
        dull=nt.nodes.new('ShaderNodeBsdfDiffuse'); dull.inputs[0].default_value=(.0040,.0037,.0033,1)
        polish=nt.nodes.new('ShaderNodeMixShader'); polish.inputs[0].default_value=.12
        # Hand-rubbed polish: long streaks along the board
        where=nt.nodes.new('ShaderNodeTexCoord'); run=nt.nodes.new('ShaderNodeVectorMath'); run.operation='MULTIPLY'; run.inputs[1].default_value=(3.5,3.8,2.9)
        haze_=nt.nodes.new('ShaderNodeTexNoise'); haze_.inputs['Scale'].default_value=2.5; haze_.inputs['Detail'].default_value=4; haze_.inputs['Roughness'].default_value=.53
        span=nt.nodes.new('ShaderNodeMapRange')
        for k_,v_ in ((1,.30),(2,.77),(3,.11),(4,.40)): span.inputs[k_].default_value=v_
        nt.links.new(where.outputs['Object'],run.inputs[0]); nt.links.new(run.outputs[0],haze_.inputs[0])
        nt.links.new(haze_.outputs[0],span.inputs[0]); nt.links.new(span.outputs[0],polish.inputs[0])
        glossmap=nt.nodes.new('ShaderNodeMapRange'); glossmap.inputs[1].default_value=.18; glossmap.inputs[2].default_value=.78
        glossmap.inputs[3].default_value=.20; glossmap.inputs[4].default_value=.31
        nt.links.new(haze_.outputs[0],glossmap.inputs[0]); nt.links.new(glossmap.outputs[0],gloss.inputs['Roughness'])
        nt.links.new(dull.outputs[0],polish.inputs[1]); nt.links.new(gloss.outputs[0],polish.inputs[2])
        nt.links.new(polish.outputs[0],nt.nodes['Material Output'].inputs[0])
        lid=prism(lacquer,(0,0,0),shape[:-1],.026,.003); lid.matrix_world=frame@Matrix.Translation((0,0,.013))
        # The folded front leaf stands on the hinge as a dark, tapering band.
        lower=[on(x,y,LY-.004) for x,y in ((172,268),(190,266.5),(232,242),(285,202.5),(350,157),(435,95),(489,60))]
        upper=[on(x,y,LY+.05) for x,y in ((165,256),(180,246),(210,225),(295,166),(340,135),(397,95),(484,55.5))]
        n_=61; q=np.linspace(0,1,n_)
        def along(pts):
            A=np.array([tuple(p) for p in pts]); l=np.r_[0,np.cumsum(np.linalg.norm(np.diff(A,axis=0),axis=1))]; l/=l[-1]
            return np.stack([np.interp(q,l,A[:,i]) for i in range(3)],1)
        L0,L1=along(lower),along(upper); back_=np.array((.004,.024,.006))
        ring=np.stack((L0,L0*.9+L1*.1+np.array((0,-.004,0)),L0*.1+L1*.9+np.array((0,-.004,0)),L1,L1+back_,L0+back_),1)
        grid(lacquer,ring,ring[...,:2],True,True)
        for i in (0,n_-1): mesh(lacquer,[tuple(p) for p in ring[i]],[tuple(range(6))])
        cord(edgewood,[tuple(p) for p in L1+np.array((0,-.001,.001))],.0028)
        hinge=L0+(L1-L0)*.06+np.array((0,-.006,0))
        hinge_parts=[cord(material('Hinge line',(.42,.20,.12),.35,.8),[tuple(p) for p in hinge[4:]],.0026),cord(case,[tuple(p) for p in L1[:26]+np.array((0,-.004,.001))],.003)]
        cord(edgewood,[tuple(p) for p in hinge[4:]-np.array((0,0,.011))],.003)
        for i in range(5,n_-2): hinge_parts.append(rod(bronze,hinge[i],hinge[i]*.35+hinge[i+1]*.65,.0036,10))
        a_,b_=on(462,130,.66),Vector((.625,.52,.93))
        prop=b_-a_; length=prop.length
        stick=square_post(stile,0,0,[(0,.0095,.008),(length*.5,.0115,.009),(length,.0125,.010)],.002)
        stick.matrix_world=Matrix.Translation(a_)@prop.to_track_quat('Z','Y').to_matrix().to_4x4()
        # Straight desk with lower wings behind the score
        DY=.19
        def desk_pt(px,py): return on(px,py,DY)
        wing=[(327,290),(327,238),(334,236),(398,236),(402,226),(410,218.5),(425,216.5),(545,214.5),(560,217),(566,226),(568,290)]
        pts=[(q.x,q.z) for q in (desk_pt(*p) for p in wing)]
        cz=sum(p[1] for p in pts)/len(pts)
        desk=prism(case,(0,DY+.012,cz),[(x,z-cz) for x,z in pts][::-1],.02,.003); desk.rotation_euler.x=pi/2
        top_z=.949
        rail(case,0,.1,top_z,1.43,.16,.012,.004)
        rail(edgewood,0,.022,top_z-.006,1.42,.012,.012,.004)
        # Low box at the treble end of the case
        bx0,bx1=on(577,283,.2).x,on(634,283,.2).x
        box(lacquer,(bx0+bx1)/2,.2,top_z+.012,bx1-bx0,.26,.03,.005)
        lid_parts=since(first)
        box(void,.1,1.75,.42,1.78,.3,.84)
        # -------------------------------------------------- original engraved score
        sheet_mat=material('Aged score',(.60,.50,.36),.86,0,(7,7,7))
        c0=on(491,250,.15).x; zlo,zhi=on(491,281,.12).z,on(491,219,.12).z; half=on(537,250,.15).x-c0
        def page(side,u,v,lift_=0):
            """Page coordinates run from the gutter and from the foot."""
            bow=.017*math.exp(-u*5.5)*u*9+.004*sin(pi*u)
            z=zlo+(zhi-zlo)*v+(.006*sin(pi*u)-.004*u)*(.3+.7*v)
            return (c0+side*half*u,.118+.3*(z-zlo)*.9-bow-lift_-(.002 if side<0 else 0),z)
        first=len(s.objects)
        for side in (-1,1):
            for layer in range(3):
                P=np.array([[page(side,u*(1+layer*.006),v,-.0015*layer) for u in np.linspace(0,1,30)] for v in np.linspace(0,1,8)])
                grid(sheet_mat,P,P[...,::2],side<0)
        V,F=[],[]
        def ink(side,pts):
            k=len(V); V.extend(page(side,u,v,.0009) for u,v in pts); F.append(tuple(range(k,k+len(pts))))
        engraver=random.Random(515); W_,H_=half,zhi-zlo
        def stroke(side,u0,v0,u1,v1,t):
            du,dv=(u1-u0)*W_,(v1-v0)*H_; l=math.hypot(du,dv); nx,ny=-dv/l*t/2/W_,du/l*t/2/H_
            ink(side,[(u0+nx,v0+ny),(u1+nx,v1+ny),(u1-nx,v1-ny),(u0-nx,v0-ny)])
        for side in (-1,1):
            flipu=(lambda u:1-u) if side<0 else (lambda u:u)
            for system in range(5):
                for staff in range(2):
                    y0=.885-.178*system-.078*staff; gap=.0085
                    for line in range(5):
                        for u in np.linspace(.09,.88,16)[:-1]: stroke(side,flipu(u),y0+line*gap,flipu(u+.79/15),y0+line*gap,.00028)
                    for bar in range(5): stroke(side,flipu(.09+.1975*bar),y0,flipu(.09+.1975*bar),y0+4*gap,.0004)
                    u=.135; height=engraver.uniform(1,5)
                    while u<.87:
                        group=engraver.choice((1,2,3,4,4)); start_u,heads=u,[]
                        for g in range(group):
                            height=max(-1,min(8,height+engraver.choice((-2,-1,-1,1,1,2))))
                            heads.append((u,y0+height*gap/2)); u+=engraver.uniform(.021,.03)
                        up=sum(h[1] for h in heads)/group<y0+2*gap; d=1 if up else -1
                        e0,e1=heads[0][1]+d*.036,heads[-1][1]+d*.036
                        for g,(hu,hv) in enumerate(heads):
                            ink(side,[(flipu(hu)+0.0019/W_*cos(a),hv+.00135/H_*sin(a+.35)) for a in np.linspace(0,2*pi,9)[:-1]])
                            e=e0+(e1-e0)*g/max(1,group-1)
                            stroke(side,flipu(hu+d*.0021/W_),hv,flipu(hu+d*.0021/W_),e,.00036)
                        if group>1:
                            for b in range(engraver.choice((1,1,2))):
                                stroke(side,flipu(heads[0][0]+d*.0021/W_),e0-d*b*.009,flipu(heads[-1][0]+d*.0021/W_),e1-d*b*.009,.0011)
                        u+=engraver.uniform(.012,.035)
            stroke(side,flipu(.38),.955,flipu(.6),.955,.0013) if side<0 else None
        mesh(material('Engraver ink',(.045,.034,.024),.8),V,F)
        score_parts=since(first)
        # ------------------------------------------------------------------- light
        # Two polished beads carry the long reflections across the front of the case.
        beads=[rod(case,(-.69,.012,.944),(.60,.012,.944),.0042),rod(case,(-.70,-.186,.697),(.70,-.186,.697),.0036),rod(case,(-.69,.03,.957),(.55,.03,.957),.003)]
        only(light((-.5,-1.6,2.6),120,(1,.9,.78),1.2,(0,0,.85),.3),beads+table_edges,'Bead light')
        only(light((-1.6,-1.2,1.9),24,(1,.8,.5),.5,(-.6,.4,1.4)),hinge_parts,'Hinge light')
        # Warm room sources, deliberately unequal and localized rather than
        # a broad rectangular specular patch: the light follows the traced lid.
        for (px,py),distance,power,width_,height_,color_ in (
                ((433,116),.93,.105,.25,.20,(1,.78,.51)),
                ((417,137),.98,.165,.22,.16,(1,.70,.39)),
                ((401,153),1.03,.095,.22,.14,(1,.64,.31)),
                ((368,176),1.17,.040,.28,.25,(1,.75,.47)),
                ((314,209),1.27,.034,.47,.29,(1,.75,.50))):
            su,dv=onlid(px,py)
            reflection_mid=low+slope*su+deep*dv+up_*.013
            view=(camera_at-reflection_mid).normalized(); reflected=(2*up_.dot(view)*up_-view).normalized()
            glow=light(reflection_mid+reflected*distance,power,color_,width_,reflection_mid,height_)
            glow.data.shape='ELLIPSE'; glow.visible_camera=False
            only(glow,[lid],'Lid polish reflection')
        # Real brass harp and string material carries a soft warm reflection
        # into the lid. Confined receiver group avoids changing key lighting.
        harp_light=light((.22,.54,1.36),8.0,(1,.76,.48),.62,(.04,.98,.83),.46); harp_light.visible_camera=False
        only(harp_light,harp_parts,'Interior harp bounce')
        harp_edge=light((-.45,.96,1.14),2.8,(1,.84,.62),.50,(-.14,.90,.84),.23); harp_edge.visible_camera=False
        only(harp_edge,harp_parts,'Interior harp bounce')
        fascia=light((-.36,-1.65,1.62),4.8,(1,.87,.74),1.7,(0,.02,.84),.20); fascia.visible_camera=False
        only(fascia,front_parts,'Fascia sheen')
        fascia_lower=[]
        for o in front_parts:
            bb=[o.matrix_world@Vector(p) for p in o.bound_box]; c=sum(bb,Vector())/8
            if .50<c.z<.71: fascia_lower.append(o)
        apr_f=light((-.20,-.80,.45),3.7,(1,.85,.73),1.5,(.03,-.06,.65),.44); apr_f.visible_camera=False; apr_f.visible_glossy=False
        only(apr_f,fascia_lower,'Lower fascia bounce')
        bounce=light((-.36,-.54,.17),8.0,(1,.83,.66),1.85,(.12,.38,.43),.72); bounce.visible_camera=False; bounce.visible_glossy=False
        only(bounce,lower_parts,'Subtle warm floor bounce')
        side_bounce=light((1.08,.12,.37),6.8,(1,.82,.64),1.2,(.53,.50,.32),.55); side_bounce.visible_camera=False; side_bounce.visible_glossy=False
        only(side_bounce,lower_parts,'Subtle warm floor bounce')
        leg_rim=light((1.10,-.40,.67),5.2,(1,.84,.68),1.05,(.39,.28,.30),.70); leg_rim.visible_camera=False; leg_rim.visible_glossy=False
        only(leg_rim,lower_parts,'Subtle warm floor bounce')
        drawer=light((.95,-.35,1.7),13.5,(1,.83,.65),1.55,(.95,1.1,TOP-.16),.85); drawer.visible_camera=False
        only(drawer,tables,'Cabinet polish')
        cabinet_fill=light((-1.30,-.1,1.5),9.0,(1,.84,.67),1.08,(-1.15,1.25,TOP-.19),.67); cabinet_fill.visible_camera=False; cabinet_fill.visible_glossy=False
        only(cabinet_fill,tables,'Cabinet polish')
        wallbounce=light((.18,1.15,.7),1.4,(1,.72,.52),1.2,(.1,2.05,.5),.56); wallbounce.visible_glossy=False; wallbounce.visible_camera=False
        only(wallbounce,cupboard,'Cupboard bounce')
        # Every group has a restrained source of its own. The visible lamps and
        # shelf strips stay the brightest things in the room.
        room_=[o for o in s.objects if o.type!='LIGHT' and o not in shades and not o.name.startswith('Shadow')]
        def under(o):
            b=[o.matrix_world@Vector(p) for p in o.bound_box]; m=sum(b,Vector())/8
            return m.z<.62 and abs(m.x)<.85 and .0<m.y<1.3 and max(p.z for p in b)>.05
        bpy.context.view_layer.update()
        room_=[o for o in room_ if not under(o)]
        away=[o for o in room_ if o not in panel_right]
        for inner,cone,through in bulbs:
            right=inner.location.x>0
            only(inner,shades,'Shade light'); only(cone,away if right else room_,'Spill R' if right else 'Lamp spill'); only(through,away if right else room_,'Spill R' if right else 'Lamp spill')
            # Light diffused by the silk leaves in every direction.
            if 'Shade blockers' not in linkset:
                linkset['Shade blockers']=bpy.data.collections.new('Shade blockers')
                for o in room_: linkset['Shade blockers'].objects.link(o)
            through.light_linking.blocker_collection=linkset['Shade blockers']
        def hidden(*a_): 
            e=light(*a_); e.visible_glossy=False; return e
        only(hidden((lamps_x[1]+.05,TY+.1,TOP+.62),30,(1,.80,.58),.1),panel_right,'Right panel light')
        only(hidden(nearer@Vector((-1.45,-.35,2.35)),19,(1,.91,.80),.50,nearer@Vector((-.85,-.4,.45))),chair_parts,'Loveseat light')
        only(hidden(nearer@Vector((-.55,-2.1,2.0)),1.9,(1,.85,.66),.5,nearer@Vector((-.9,-.4,.6))),chair_parts,'Loveseat light')
        only(hidden((-1.5,-.9,1.9),11,(1,.88,.72),.4,(-1.6,.4,.95)),blue_parts,'Blue chair light')
        only(hidden((1.3,.2,2.3),25.0,(1,.92,.79),1.75,(1.1,.7,0)),field,'Carpet light')
        only(hidden((-.2,.1,2.3),15.5,(1,.92,.83),1.45,(.2,1.0,0)),field,'Carpet light')
        only(hidden((-1.25,.2,2.0),10.1,(1,.87,.73),1.10,(-2.2,1.9,1.4),1.45),cloths,'Curtain light')
        only(hidden((1.3,.2,2.0),9.2,(1,.87,.73),1.10,(2.4,1.9,1.4),1.45),cloths,'Curtain light')
        for x_,y_,w_ in ((lamps_x[0]-.10,TY+.12,21),(lamps_x[1]+.12,TY+.12,16)):
            only(hidden((x_,y_,TOP+.46),w_,(1,.86,.68),.34,None),cloths,'Curtain light')
        only(hidden((.2,-1.6,1.95),25,(1,.88,.70),.4,(.13,.12,1.06)),score_parts,'Score light')
        only(hidden((.5,-.1,1.95),27,(1,.88,.66),.3,(.8,1.2,.95)),rose_parts,'Rose light')
        only(hidden((-1.2,.5,1.0),4.6,(1,.80,.53),.25,(lamps_x[0],TY,TOP+.25)),lamp_parts,'Lamp column light')
        only(hidden((.75,.5,1.0),4.6,(1,.80,.53),.25,(lamps_x[1],TY,TOP+.25)),lamp_parts,'Lamp column light')


    if library:
        grand_library()
        # A trace of cool ambience in the deepest tones, as film and sensors record.
        s.view_settings.use_curve_mapping=True
        s.view_settings.curve_mapping.black_level=(-.00015,-.0004,-.0016)
        s.view_settings.curve_mapping.update()


    # Generate menu cards directly from the same geometry, with no image input.

# Restrained manufacturer lettering. Geometry from Blender's included vector
# font, laid on the actual wood/ lacquer surface; no raster decal or emblem.
def vision_wordmark(map_vertex, max_width=.138, cap_height=.019, text_scale=1., crown_scale=1., crown_offset=.04475):
    font=bpy.data.curves.new('VISION metal letter outlines','FONT')
    font.body='V I S I O N'; font.align_x='CENTER'; font.align_y='CENTER'
    # Exact original archived P I A N O V I Z Bfont Regular curve attributes:
    # native .033 m font size, literal separating spaces, .00025 extrusion.
    font.size=.033; font.space_character=1.; font.extrude=.00025
    letter_obj=obj('VISION lettering source',font,(0,0,0))
    bpy.context.view_layer.update()
    dg=bpy.context.evaluated_depsgraph_get()
    data=bpy.data.meshes.new_from_object(letter_obj.evaluated_get(dg))
    bpy.data.objects.remove(letter_obj,do_unlink=True)
    mnx=min(v.co.x for v in data.vertices); mxx=max(v.co.x for v in data.vertices)
    mny=min(v.co.y for v in data.vertices); mxy=max(v.co.y for v in data.vertices)
    assert mxx>mnx and mxy>mny
    scale=text_scale  # full original physical scale on grands; fit upright ledge clearance
    for v in data.vertices:
        x=(v.co.x-(mnx+mxx)*.5)*scale
        y=(v.co.y-(mny+mxy)*.5)*scale
        d=v.co.z
        v.co=map_vertex(x,y,d)
    gold_mark=material('VISION original polished gilt',(.98,.56,.18),.16,.85)
    data.materials.append(gold_mark)
    mark=obj('VISION manufacturer mark',data,(0,0,0))
    # Exact historical original PianoViz fan crown: nine 20-sided gilt rods.
    # Source archive lines 1620/1621: j=-4..4, lower pitch 5 mm, upper
    # pitch 8 mm, center rise 31 mm minus 3 mm per radial step, r=1.4 mm.
    # The crown sits above the same centered real nameboard; transform each
    # end through that face so it is physically attached (not a flat overlay).
    crown=[]
    for j in range(-4,5):
        a=map_vertex(j*.005*crown_scale,crown_offset,.001*crown_scale)
        b=map_vertex(j*.008*crown_scale,crown_offset+(.031-abs(j)*.003)*crown_scale,.001*crown_scale)
        crown.append(rod(gold_mark,a,b,.0014*crown_scale,20))
    # One actual combined mesh keeps the existing restricted metal-light
    # receiver collection coupled to the emblem and text, never the keys.
    bpy.ops.object.select_all(action='DESELECT')
    for o in crown+[mark]: o.select_set(True)
    bpy.context.view_layer.objects.active=mark
    bpy.ops.object.join()
    mark.select_set(False)
    return mark

if stage:
    # Traditional maker lettering belongs centrally above the keyboard,
    # conformed to the actual polished concave grand fallboard. No cheek mark.
    face_y=[.004,.0015,.002,.0065,.0125,.0178,.0205,.0200,.0165,.0125]
    face_z=[.7735,.781,.790,.806,.828,.853,.876,.896,.9085,.9135]
    vision_wordmark(lambda x,z,d: (x,float(np.interp(.823+z,face_z,face_y))-.0011-d,.823+z),.148,.0231)
elif home:
    # Lay the letters on the curved concave nameboard instead of floating
    # a flat plane across its polished surface.
    face_y=[.004,.0015,.002,.0065,.0125,.0178,.0205,.0200,.0165,.0125]
    face_z=[.7735,.781,.790,.806,.828,.853,.876,.896,.9085,.9135]
    vision_wordmark(lambda x,z,d: (x,float(np.interp(.823+z,face_z,face_y))-.0011-d,.823+z),.148,.0231)
elif upright:
    # The front cover is a locally rotated wood panel; position below the
    # book ledge and follow its actual plane.
    mount=Matrix.Translation((0,.021,.863))@Matrix.Rotation(-.356,4,'X')
    vision_wordmark(lambda x,z,d: mount@Vector((x,-.0191-d,-.069+z)),.148,.0231,text_scale=.85,crown_scale=1.,crown_offset=.06175)
elif library:
    # Convex fallboard curve, centered on its broad face.
    brand=vision_wordmark(lambda x,z,d: (x,.006-.014*sin((.918-(.811+z))/.148*pi)-.0015-d,.811+z),.148,.0231)
    # Share actual fallboard's existing restricted illumination, not an
    # invented luminous/overlay material. Gold remains nonemissive.
    for cname in ('Fascia sheen','Lamp spill','Spill R'):
        receivers=bpy.data.collections.get(cname)
        if receivers is not None and brand.name not in receivers.objects: receivers.objects.link(brand)
    # Actual convex fascia center and broad reflected warm room bounce.
    # The original gold, Bfont size, outline and literal spacing stay intact.
    label_center=Vector((0,-.010,.846))
    label_view=(camera_at-label_center).normalized()
    label_normal=Vector((0,-1,0))
    label_reflect=(2*label_normal.dot(label_view)*label_normal-label_view).normalized()
    label_bounce=light(label_center+label_reflect*1.35,1.4,(1,.82,.57),.92,label_center,.60)
    label_bounce.data.shape='ELLIPSE'; label_bounce.visible_camera=False
    label_receivers=bpy.data.collections.new('Library maker gilt bounce')
    label_receivers.objects.link(brand)
    label_bounce.light_linking.receiver_collection=label_receivers

if '--previews' in sys.argv:
    (out/'cards').mkdir(exist_ok=True)
    s.render.resolution_x,s.render.resolution_y=320,180
    s.cycles.samples=18
    s.render.filepath=str(out/'cards'/(scene_name+'.png'))
    bpy.ops.render.render(write_still=True)
    s.render.resolution_x,s.render.resolution_y=width,height
    s.cycles.samples=samples

bpy.context.view_layer.update()
def render(name):
    s.render.filepath=str(out/(scene_name+name+'.png'))
    bpy.ops.render.render(write_still=True)

render('')
if '--keys' not in sys.argv:
    sys.exit(0)


# Group spaced pitches in the same render. Render the exact same crop for
# rest and poses so denoising and lens bloom agree when subtracting radiance.
import zlib
def bounds(k):
    coords=[]
    for angle in (0,.045):
        mat=Matrix.Translation(k.location) @ Matrix.Rotation(angle,4,'X')
        for pt in k.bound_box:
            a=world_to_camera_view(s,camera,mat @ Vector(pt))
            coords.append((a.x*width,(1-a.y)*height))
    pad=width*.0018
    lo=np.floor(np.min(coords,axis=0)-pad).astype(int)
    hi=np.ceil(np.max(coords,axis=0)+pad).astype(int)
    return (*lo,*hi)

rects=[bounds(k) for k in keys]
if library:
    # The polished treble cheek reflects the moving B7 across the top of
    # C8. Include that reflection through the edge of the final key.
    a,b,_,d=rects[-2]
    rects[-2]=(a,b,rects[-1][2],d)
x0,y0=np.min(rects,axis=0)[:2]-14
x1,y1=np.max(rects,axis=0)[2:]+14
s.render.use_border=True
s.render.use_crop_to_border=True
s.render.border_min_x=(x0+.2)/width
s.render.border_max_x=(x1+.2)/width
s.render.border_min_y=(height-y1+.2)/height
s.render.border_max_y=(height-y0+.2)/height
# The Stage Grand softboxes move a tight specular lobe over just a few
# pixels. Match room sampling and glare so subtracting two noisy bevels
# does not leave a black notch at the original highlight.
s.cycles.samples=min(samples,128 if stage else 24)
s.render.use_compositing=stage
def strip():
    render('_keys')
    im=np.asarray(Image.open(s.render.filepath),dtype=np.int16)
    assert im.shape==(y1-y0,x1-x0,3),im.shape
    return im

rest=strip()
poses=[[] for _ in keys]
groups=22 if stage else 10
if upright:
    # From this angle, the projected tail of a natural and the nose of
    # another key ten semitones away can occupy the same bounding rectangle.
    # Partition only the overlap by distance to the two projected key axes.
    # Otherwise a sliver of the second moving key gets baked into the first.
    def projected_axis(key):
        corners=np.asarray(key.bound_box)
        u,v,z=corners.min(axis=0)
        right,back,top=corners.max(axis=0)
        pts=[]
        for depth in (v,back):
            point=key.location+Vector(((u+right)*.5,depth,top))
            p=world_to_camera_view(s,camera,point)
            pts.append((p.x*width,(1-p.y)*height))
        return np.asarray(pts)

    owners=[]
    for g in range(groups):
        owner=np.full(rest.shape[:2],-1,dtype=np.int16)
        nearest=np.full(owner.shape,np.inf)
        for j in range(g,len(keys),groups):
            a,b,c,d=rects[j]
            start,end=projected_axis(keys[j])
            direction=end-start
            yy,xx=np.mgrid[b:d,a:c]
            uv=np.stack((xx+.5,yy+.5),axis=-1)-start
            along=np.clip((uv @ direction)/(direction @ direction),0,1)
            distance=((uv-along[...,None]*direction)**2).sum(axis=-1)
            area=np.s_[b-y0:d-y0,a-x0:c-x0]
            closer=distance<nearest[area]
            nearest[area][closer]=distance[closer]
            owner[area][closer]=j
        owners.append(owner)
for angle in (.023,.045):
    for g in range(groups):
        for j,k in enumerate(keys):
            k.rotation_euler.x=angle if j%groups==g else 0
        diff=strip()-rest
        for j in range(g,len(keys),groups):
            a,b,c,d=rects[j]
            delta=diff[b-y0:d-y0,a-x0:c-x0].copy()
            if upright:
                delta[owners[g][b-y0:d-y0,a-x0:c-x0]!=j]=0
            delta[np.max(abs(delta),axis=2)<6]=0
            poses[j].append(delta)
save_poses(out,rects,poses)

