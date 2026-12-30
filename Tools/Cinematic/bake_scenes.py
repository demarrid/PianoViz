"""Build PianoViz fixed-camera sets and bake Cycles lighting and articulated key poses."""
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
        for e,fac in zip(ramp.color_ramp.elements,(.32,1.38)):
            e.position=.2 if fac<1 else .8
            e.color=(*(c*fac for c in color),1)
        link(noise.outputs[0],ramp.inputs[0])
        link(ramp.outputs[0],bs['Base Color'])
        bump=n.new('ShaderNodeBump')
        bump.inputs['Strength'].default_value=.21
        bump.inputs['Distance'].default_value=.00008 if coat else .00055
        link(noise.outputs[0],bump.inputs['Height'])
        link(bump.outputs[0],bs['Normal'])
        remap=n.new('ShaderNodeMapRange')
        remap.inputs[3].default_value=rough*.64
        remap.inputs[4].default_value=rough*1.36
        link(noise.outputs[0],remap.inputs[0])
        link(remap.outputs[0],bs['Roughness'])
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
case=material('Ebonized walnut' if upright else 'Black lacquer',(.012,.009,.008) if upright else (.002,.002,.003),.32 if upright else .104,0,(18,5,1) if upright else (11,12,16),coat=.2 if upright else .62)
ebony=material('Ebony',(.006,.006,.008),.21,coat=.36)
ivory=material('Keytops',(.86,.81,.69),.26,coat=.22)
ib=ivory.node_tree.nodes.get('Principled BSDF').inputs
ib['Subsurface Weight'].default_value=.16
ib['Subsurface Scale'].default_value=.002
felt=material('Felt',(.27,.008,.008),.87)
leather=material('Leather',(.013,.012,.011),.43,0,(115,115,115))
oak=material('Walnut',(.115,.044,.016),.34,0,(1,17,11),coat=.12)
linen=material('Linen',(.68,.53,.34),.78,0,(90,90,90))
plaster=material('Plaster',(.63,.597,.55),.84)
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
volume.inputs['Density'].default_value=.0015 if stage else .006 if library else .003
volume.inputs['Anisotropy'].default_value=.34
nt.links.new(volume.outputs[0],nt.nodes.get('Material Output').inputs['Volume'])
box(air,0,3,3,30,28,14)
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

light((0,-.423,1.158),1.65 if library else 3.7,(1,.893,.76),1.57,(0,-.063,.74),.046)
# Keyboard. The key tails pivot behind the fallboard. Origins are the balance pins.
keys=[]
step=.0235
white=-26
for pitch in range(21,109):
    black_key=pitch%12 in (1,3,6,8,10)
    if black_key:
        x=white*step+{1:-.002,3:.002,6:-.0025,8:0,10:.0025}[pitch%12]
        # The sloped nose catches the softbox as the accidental pivots.
        k=box(ebony,x,-.058,.74,.0127,.102,.034,.0019)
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
box(black,0,-.075,.702,1.28,.196,.023)
box(felt,0,-.012,.744,1.24,.006,.012)
box(case,0,-.034,.657,1.436,.28,.088,.007)
box(case,0,-.173,.688,1.43,.014,.031,.003)
box(gold,0,-.1805,.698,1.32,.001,.0016)
box(case,0,.035,.838,1.32,.076,.159,.007).rotation_euler.x=-.092
rod(brass,(-.65,-.011,.782),(.65,-.011,.782),.004)
for i in range(48):
    x=(i-23.5)*.026
    rod(gold,(x,-.011,.782),(x+.015,-.011,.782),.00435)
for sign in (-1,1):
    x=sign*.667
    box(case,x,-.062,.74,.107,.225,.083,.008)
    box(case,sign*.706,-.025,.715,.032,.302,.156,.01)
    box(gold,x,-.071,.782,.002,.17,.001)
    if upright:
        box(case,sign*.69,-.125,.351,.059,.059,.556,.004)
        box(case,sign*.69,.136,.068,.092,.62,.092,.008)
        rod(brass,(x-.03,-.125,.028),(x+.03,-.125,.028),.029)
    else:
        for xx,yy in [(sign*.633,.037)]+([(-.34,1.725)] if sign<0 else []):
            lathe(case,(xx,yy,0),[(.075,.032),(.127,.033),(.5,.053),(.54,.06),(.565,.08),(.605,.113),(.636,.115)])
            lathe(brass,(xx,yy,0),[(.048,.034),(.055,.038),(.064,.038),(.067,.034),(.12,.035),(.124,.039),(.13,.039)])
            for off in (-.024,.024):
                rod(gold,(xx+off-.009,yy,.031),(xx+off+.009,yy,.031),.031,40)
            rod(brass,(xx-.036,yy,.032),(xx+.036,yy,.032),.012)
    if not upright:
        rod(case,(sign*.083,.145,.13),(sign*.128,.14,.64),.019)
        rod(gold,(sign*.082,.132,.11),(sign*.082,.132,.604),.006)
        rod(case,(sign*.08,.165,.14),(sign*.1,.50,.615),.012)
py=.213 if upright else .14
box(case,0,py,.087,.257,.11,.08,.008)
for x in (-.059,0,.059):
    rod(gold,(x,py,.078),(x,py-.177,.055),.01)
    ball(brass,x,py-.164,.059,.02,(1,2.1,.52))
font=bpy.data.curves.new('Inlay','FONT')
font.body='P  I  A  N  O  V  I  Z'
font.align_x='CENTER'
font.size=.015
font.extrude=.00022
font.materials.append(gold)
obj('Gilt decal',font,(0,-.007,.824)).rotation_euler.x=pi/2-.092
for i in range(-3,4):
    z=.852
    rod(gold,(i*.002,-.007,z-.006),(i*.003,-.007,z+.009-.003*abs(i)),.00065)
if upright:
    box(case,0,.328,.603,1.44,.351,1.16,.006)
    box(case,0,.11,1.039,1.435,.212,.264,.005)
    box(case,0,.246,1.187,1.464,.544,.02,.004)
    box(case,0,-.018,.867,.62,.057,.012,.003)
    for x in (-.57,-.19,.19,.57):
        box(brass,x,-.003,.909,.039,.012,.02,.002)
else:
    # Bent rim, harp, copper strings, dampers and raised lid.
    rim=[(-.72,.068),(.72,.068),(.72,.65)]
    for i in range(1,61):
        t=i/60
        rim.append((.72-.763*(t*t*(3-2*t)),.65+1.015*t))
    rim.extend([(-.381+.338*cos(i*pi/30),1.665+.294*sin(i*pi/30)) for i in range(31)])
    prism(case,(0,0,.689),rim,.147,.009)
    prism(oak,(0,0,.78),rim,.055,.003)
    for a,b in zip(rim[1:],rim[2:]+rim[:1]):
        mid=(Vector(a)+Vector(b))*.5
        box(case,*mid,.853,(Vector(a)-Vector(b)).length+.003,.042,.19).rotation_euler.z=math.atan2(b[1]-a[1],b[0]-a[0])
    box(case,0,.107,.94,1.456,.146,.048,.008)
    box(case,0,.035,.912,1.383,.039,.02,.004)
    for x in (-.6,-.18,.22,.63):
        rod(brass,(x,.167,.846),(x-.08,1.72-(x+.6)*.78,.844),.032)
    for i in range(166):
        x=i*.00755-.63
        rod(brass,(x,.17,.863),(x-.042,1.73-max(0,x+.41)*.98,.866),.00097,6)
        box(ebony,x,.244,.881,.006,.081,.026)
    lid=prism(case,(0,0,0),rim,.038,.008)
    lid.matrix_world=Matrix.Translation((-.722,.11,.966)) @ Matrix.Rotation(-.564,4,'Y') @ Matrix.Translation((.72,0,0))
    rod(case,(.59,.51,.884),(.34,.52,1.637),.016)
    rod(gold,(.59,.51,.884),(.571,.51,.937),.017)
    for j in range(3):
        rod(gold,(-.724,.21+j*.62,.966),(-.724,.294+j*.62,.966),.008)
    for i in range(1):
        inset=i*.009
        rod(gold,(-.72,.174+inset,.96),(.491,.174+inset,1.727),.0016)
    desk=box(case,0,.178,1.08,.697,.024,.249,.012)
    desk.rotation_euler.x=-.29 if not stage else -.16
    box(case,0,.104,.986,.78,.111,.021,.006)
    if library:
        for side in (-1,1):
            page=box(paper,side*.114,.137,1.134,.228,.014,.284,.005)
            page.rotation_euler=(-.29,0,side*.085)
            for line in range(8):
                for j in range(5):
                    z=1.02+line*.029+j*.002
                    box(oak,side*.114,.119+(z-1.134)*.298,z,.191,.0004,.00043).rotation_euler.z=side*.085
# Upholstered bench
for x in (-.268,.268):
    for y in (-.791,-.452):
        box(case,x,y,.205,.046,.046,.403,.004)
        box(brass,x,y,.025,.048,.048,.046,.003)
box(case,0,-.62,.378,.616,.427,.081,.008)
box(leather,0,-.62,.437,.639,.447,.066,.025)
vs=[]
fs=[]
for i in range(91):
    for j in range(121):
        u,v=j/60-1,i/45-1
        x,y=u*.317,v*.221
        d=(x-.121*round(x/.121))**2+(y-.124*round(y/.124))**2
        z=.509-.017*math.exp(-d/.00045)-.032*(u**16+v**16)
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
        ball(leather,x*.121,y*.124-.62,.495,.01,(1,1,.32))
for x in (-.321,.321):
    rod(case,(x-.02,-.62,.382),(x+.02,-.62,.382),.042)

# Plank seams, bevels and independent grain variation.
floor_color=(.55,.316,.152) if stage else (.32,.141,.056)
planks=[material('Maple',tuple(x*f for x in floor_color),.41,0,(1.2,49,5),coat=.12) for f in (.81,.9,1,1.08,1.17)]
for i in range(-31,24 if stage else 40):
    start=rnd(-7,-5)
    for j in range(6):
        box(pick(planks),start+2.34*j,i*.112,-.028,2.339,.1114,.056,.0007)

def lamp(x,y,h):
    rod(brass,(x,y,h),(x,y,h+.43),.009)
    lathe(brass,(x,y,h),[(0,.108),(.012,.108),(.019,.1),(.023,.086),(.029,.086),(.036,.058),(.068,.045),(.092,.019)])
    lathe(oak,(x,y,h),[(.062,.035),(.084,.038),(.24,.048),(.251,.036),(.266,.042),(.271,.038)])
    shade=material('Silk',(1,.78,.44),.67,glow=2.8)
    lathe(shade,(x,y,h),[(.276,.176),(.312,.152),(.38,.124),(.48,.099),(.52,.094)],64,False)
    for z,r in [(.276,.177),(.52,.095)]:
        lathe(brass,(x,y,h),[(z-.003,r),(z+.003,r)],64,False)
    ball(brass,x,y,h+.544,.011)
    light((x,y,h+.256),12,warm,.08)
    light((x,y,h+.55),5,warm,.06)

def books(x,y,z,span):
    end=x+span
    while x<end-.068:
        w=rnd(.027,.066)
        h=rnd(.183,.29)
        yy=y+rnd(-.025,.015)
        box(pick(covers),x+w*.5,yy,z+h/2,w-.001,.18,h,.004)
        for pos in (.065,.158,.63,.827,.93):
            box(brass,x+w*.5,yy-.091,z+h*pos,w*.92,.002,.0026)
        for i in range(3):
            box(gold,x+w*.5,yy-.091,z+h*(.68+i*.045),rnd(.28,.72)*w,.001,.001)
        x+=w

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
    for f in o.data.polygons:
        f.use_smooth=True

def rug(m,trim):
    box(m,0,.16,.004,3.49,3.3,.009,.004)
    for j in range(8):
        for sign in (-1,1):
            box(trim,sign*(1.71-j*.014),.16,.009,.005,3.25-j*.028,.001)
            box(trim,0,.16+sign*(1.623-j*.014),.009,3.42-j*.028,.005,.001)
    # Repeating woven quatrefoils
    for j in range(-7,9):
        for i in range(-8,9):
            x,y=.18*i+.09*(j%2),.18*j+.06
            for a in range(4):
                t=a*pi/2+pi/4
                ball(trim,x+.041*cos(t),y+.041*sin(t),.009,.026,(1,.41,.05)).rotation_euler.z=t
            ball(trim,x,y,.009,.011,(1,1,.1))

covers=[material('Morocco',color,.54,0,(32,32,32)) for color in
        [(.069,.012,.007),(.135,.046,.019),(.026,.014,.009),(.125,.072,.031),(.041,.054,.029),(.035,.029,.022)]]
if stage:
    velvet=material('Crimson velvet',(.075,.0015,.004),.64)
    # Raked stalls, central aisle and tiered balcony boxes.
    s.view_settings.exposure=-.61
    box(oak,0,7,-.86,26,12,.06)
    for row in range(11):
        for col in range(-14,21):
            if col in (5,6,-8,17): continue
            x=col*.4
            y=2.87+row*.476+.009*(x-2)**2
            z=-.4+.063*row
            box(velvet,x,y,z,.372,.093,.346,.044).rotation_euler.x=-.12
            box(velvet,x,y-.173,z-.123,.348,.295,.075,.031)
            box(oak,x-.197,y-.126,z-.018,.036,.292,.039,.014)
    box(plaster,2,9,2.72,28,.32,7)
    for tier in range(3):
        z=.82+tier*1.52
        for level,h,depth,mat in [(0,.18,1.54,plaster),(.12,.051,1.65,brass),(.19,.094,1.59,cream),
                                  (.376,.29,1.5,plaster),(.55,.07,1.61,gold),(.611,.065,1.63,cream),(.661,.046,1.59,velvet)]:
            box(mat,2,8.36,z+level,28,depth,h,.016)
        for i in range(-12,16):
            x=i*.91
            box(cream,x,7.585,z+.38,.082,.155,.29,.013)
            for j in range(5):
                ball(brass,x+.155+j*.15,7.602,z+.377,.066,(1,.24,1.34))
            box(cream,x,8.47,z+1.01,.118,.35,.91,.015)
            for j in range(3):
                box(velvet,x+j*.298,7.945,z+.699,.27,.184,.136,.024)
            box(bulb,x,7.56,z-.04,.236,.14,.065,.024)
            light((x,7.47,z-.133),8,warm,.13,(x,8.76,z-.82),.17)
    light((1,4,3),117,(1,.68,.48),5,(2,8,2))
    light((-2,-1.4,4.2),487,(1,.805,.59),1.26,(0,0,.5))
    light((1.64,-2.1,2.7),163,(1,.88,.77),1.2,(0,0,.67),1.9)
    light((-.8,2,3.8),283,(1,.68,.36),2.8,(0,0,.7),.46)
    light((2.6,.4,1.65),46,(1,.82,.55),.39,(0,0,.9),1.85)
elif library:
    s.view_settings.exposure=-.47
    navy=material('Indigo wool',(.009,.021,.029),.94,0,(94,94,94))
    rug(navy,material('Ocher',(.164,.073,.013),.97,0,(82,82,82)))
    box(oak,0,2.81,1.85,9,.17,3.7)
    for side in (-1,1):
        curtain(side*2.05,2.12,1.52,3.3,navy)
        box(oak,1.23*side,2.438,1.5,.132,.408,3,.018)
        for j in range(-2,3):
            rod(brass,(side*1.23+j*.019,2.226,.1),(side*1.23+j*.019,2.226,2.94),.005)
        x=1.052*side
        box(oak,x,.426,.701,.462,.562,.078,.013)
        for a in (-1,1):
            for b in (-1,1):
                rod(oak,(x+a*.176,.426+b*.225,0),(x+a*.176,.426+b*.225,.68),.03)
        lamp(x,.426,.74)
    for row in range(7):
        z=.32+row*.366
        box(oak,0,2.419,z,2.367,.428,.04,.005)
        box(brass,0,2.204,z,2.367,.006,.004)
        books(-1.175,2.491,z+.02,2.36)
        light((0,2.288,z+.322),6,(1,.43,.12),2.26,(0,2.43,z+.127),.016)
        box(bulb,0,2.248,z+.335,2.33,.017,.008)
    light((-.45,-1.7,2.03),39,(1,.81,.59),1.45,(0,0,.85),.6)
    light((1.5,-.9,2.38),32,(1,.69,.39),.6,(0,0,.5),1.3)
    light((-.69,1.3,2.1),52,(1,.57,.24),1.15,(0,0,.9))
    light((2,-1.2,.78),7,(.43,.55,1),.5,(0,0,.7))
    s.world.color=(.006,.006,.008)
    # Damask reading chair in the near corner
    tapestry=material('Damask',(.218,.076,.018),.68,0,(25,25,25))
    box(tapestry,-1.219,-.343,.556,.654,.221,.826,.109).rotation_euler.y=-.19
    box(tapestry,-1.163,-.612,.403,.646,.645,.176,.081)
    for x in (-1.407,-.89):
        box(tapestry,x,-.63,.566,.149,.666,.173,.072)
    for x in (-1.38,-1.21,-1.04):
        for z in (.644,.778,.89):
            ball(brass,x,-.464,z,.008)
else:
    s.view_settings.exposure=-.42
    wall=.613 if upright else 2.68
    box(plaster,0,wall,1.9,6,.15,3.8)
    for z,b,d in [(.05,.10,.031),(.116,.029,.041),(.138,.015,.03)]:
        box(cream,0,wall-.08,z,5,d,b,.004)
    if home:
        rug(material('Fawn wool',(.156,.093,.055),.83,0,(69,69,69)),linen)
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
                for col in range(1 if row%2 else 3):
                    r=rnd(.047,.106)
                    lathe(pick([oak,linen,cream,brass]),(x+.232-col*.232,wall-.246,z+.023),
                        [(0,r*.57),(.031,r*.74),(.101,r),(.141,r*.91),(.201,r*.49),(.26,r*.43),(.267,r*.51)])
        box(oak,0,wall-.134,1.66,1.433,.086,1.63,.014)
        box(linen,0,wall-.19,1.66,1.394,.036,1.593)
        for i in range(24):
            box(pick([plaster,oak,cream,linen,black]),rnd(-.55,.55),wall-.217-i*.001,rnd(1.19,2.19),rnd(.03,.25),.002,rnd(.043,.51))
        # Arched windows and a sofa to the left.
        sky=material('Daylight',(.86,.935,1),glow=1.92)
        for i in range(3):
            yy=1.723-i*1.25
            box(sky,-2.51,yy,1.479,.03,1.242,2.96)
            for j in range(-2,3):
                rod(ebony,(-2.477,yy+j*.27,.12),(-2.477,yy+j*.27,1.36),.014 if abs(j)<2 else .045)
            for j in range(4):
                rod(ebony,(-2.477,yy-.546,.28+j*.36),(-2.477,yy+.546,.28+j*.36),.018)
            pts=[(-2.48,yy+.55*cos(i*pi/48),1.36+.55*sin(i*pi/48)) for i in range(49)]
            for a,b in zip(pts,pts[1:]):
                rod(ebony,a,b,.026)
                ball(ebony,*b,.026)
            for j in range(1,6):
                rod(ebony,(-2.48,yy,1.36),pts[8*j],.014)
        box(linen,-1.838,.727,.364,.868,2.33,.396,.095)
        box(linen,-2.13,.727,.64,.331,2.327,.638,.105)
        for y in (-.31,1.76):
            box(linen,-1.829,y,.591,.834,.227,.469,.11)
        for j in range(3):
            y=.134+j*.596
            box(cream,-1.771,y,.507,.661,.572,.151,.07)
            pillow=box(pick([linen,cream,covers[-2]]),-1.88,y,.752,.193,.495,.472,.095)
            pillow.rotation_euler=(rnd(-.3,.3),-.29,rnd(-.21,.21))
        light((-2.23,.239,1.725),136,(1,.824,.618),1.87,(0,0,.45),2.37)
        light((-2.02,1.92,2.66),243,(1,.762,.49),.318,(0,0,.163))
    else:
        # Two framed works, shaded reading light, printed volumes and violin.
        for x,z,w,h in [(-.124,1.635,.48,.686),(.458,1.78,.353,.413)]:
            box(oak,x,.509,z,w,.047,h,.004)
            box(cream,x,.483,z,w-.032,.013,h-.032)
            box(linen,x,.474,z,w*.58,.006,h*.54)
            ball(covers[-2],x+.02,.464,z+.028,.052,(1,.06,1))
        x=1.184
        rod(brass,(x,.074,0),(x,.074,1.536),.014)
        rod(oak,(x,.074,.207),(x,.074,1.089),.021)
        rod(brass,(x,.074,.002),(x,.074,.039),.176)
        lathe(material('Lampshade',(.84,.61,.392),glow=.56),(x,.074,1.245),[(0,.219),(.29,.213)],64,False)
        light((x,.074,1.245),16,warm,.119)
        rod(brass,(-.496,.152,1.196),(-.496,.152,1.219),.089)
        rod(brass,(-.496,.152,1.21),(-.426,.154,1.521),.007)
        lathe(cream,(-.427,.149,1.521),[(-.112,.072),(-.068,.069),(0,.021)],48,False).rotation_euler.y=-.59
        for j in range(3):
            box(pick(covers),.218,.16,1.21+.026*j,.304,.207,.026,.005).rotation_euler.z=rnd(-.11,.11)
        varnish=material('Maple varnish',(.34,.063,.009),.27,0,(1,17,2),coat=.55)
        for x,r in [(.155,.086),(.292,.103)]:
            ball(varnish,x,.14,1.304,r,(1.13,1,.36))
        box(varnish,.21,.14,1.304,.191,.115,.053,.022)
        box(oak,.008,.14,1.307,.286,.031,.028,.007)
        box(ebony,.043,.14,1.327,.328,.035,.008,.003)
        ball(varnish,-.142,.14,1.31,.022)
        for i in range(4):
            rod(brass,(-.127,.132+i*.005,1.333),(.373,.132+i*.005,1.348),.0006)
            rod(ebony,(-.12+i*.011,.109,1.313),(-.12+i*.011,.172,1.313),.004)
        box(paper,.263,.142,1.345,.005,.044,.028)
        # Coil-woven basket and soft instrument case
        basket=material('Seagrass',(.47,.239,.071),.68,0,(48,48,48))
        for j in range(23):
            lathe(basket,(.949,-.03,.015+j*.016),[(-.009,.139),(0,.149),(.009,.139)],60,False)
        for i in range(42):
            rod(linen,(.949+.146*cos(i*.15),-.03+.146*sin(i*.15),.01),(.949+.146*cos(i*.15),-.03+.146*sin(i*.15),.376),.004)
        box(leather,.884,.24,.33,.27,.148,.671,.071).rotation_euler.y=-.153
        light((-2.01,-.637,1.753),178,(1,.889,.744),1.386,(0,0,.57),2.09)
    light((1.506,-1.1,2.364),43,(1,.843,.637),.739,(0,0,.86),1.54)
    light((-.64,-2.47,1.486),39,(.85,.89,1),2.17,(0,0,.82),.63)


if library:
    # Small gold bindings and typeset texture on the prop, without playable notation.
    for side in (-1,1):
        for row in range(8):
            for j in range(18):
                dx=-.087+j*.0103
                z=1.024+row*.029+rnd(-.004,.004)
                y=.117+(z-1.134)*.298+side*.085*dx
                box(black,side*.114+dx,y,z,.003,.001,rnd(.002,.011))
    lathe(brass,(.848,.26,.74),[(0,.056),(.08,.064),(.105,.044)])
    for j in range(13):
        x=.849+rnd(-.085,.085)
        y=.26+rnd(-.081,.032)
        z=rnd(.946,1.038)
        rod(covers[-2],(.848,.26,.84),(x,y,z),.002)
        for k in range(9):
            a=k*2.4
            ball(paper,x+.021*cos(a),y+.02*sin(a),z+k*.001,.019,(1,.68,1.26)).rotation_euler=(.59*cos(a),.62*sin(a),a)
if home:
    # Olive branches by the window.
    lathe(oak,(-1.058,1.932,0),[(0,.118),(.238,.179),(.315,.143),(.331,.151)])
    leaves=[material('Olive',c,.55) for c in [(.071,.082,.013),(.184,.188,.03),(.033,.062,.008)]]
    for j in range(17):
        start=Vector((-1.058,1.932,.285))
        end=start+Vector((rnd(-.345,.33),rnd(-.17,.21),rnd(.67,1.28)))
        rod(oak,start,end,.006)
        for i in range(21):
            pos=start.lerp(end,rnd(.35,1))
            vec=Vector((rnd(-.079,.079),rnd(-.07,.067),rnd(-.049,.065)))
            rod(oak,pos,pos+vec,.0013,6)
            ball(pick(leaves),*(pos+vec),.042,(.49,.114,1)).rotation_euler=vec.to_track_quat('Z','Y').to_euler()
if stage:
    # Concentric arcs of gold marquetry on the raised lid.
    for j in range(14):
        last=None
        for i in range(57):
            a=i*pi/112
            q=lid.matrix_world @ Vector((-.675+(.72+.013*j)*(1-cos(a)),.102+(.99+.016*j)*(1-sin(a)),.0194))
            if last is not None:
                rod(gold,last,q,.0016,8)
            last=q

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
x0,y0=np.min(rects,axis=0)[:2]-14
x1,y1=np.max(rects,axis=0)[2:]+14
s.render.use_border=True
s.render.use_crop_to_border=True
s.render.border_min_x=(x0+.2)/width
s.render.border_max_x=(x1+.2)/width
s.render.border_min_y=(height-y1+.2)/height
s.render.border_max_y=(height-y0+.2)/height
s.cycles.samples=min(samples,24)
s.render.use_compositing=False
def strip():
    render('_keys')
    im=np.asarray(Image.open(s.render.filepath),dtype=np.int16)
    assert im.shape==(y1-y0,x1-x0,3),im.shape
    return im

rest=strip()
poses=[[] for _ in keys]
groups=10
for angle in (.023,.045):
    for g in range(groups):
        for j,k in enumerate(keys):
            k.rotation_euler.x=angle if j%groups==g else 0
        diff=strip()-rest
        for j in range(g,len(keys),groups):
            a,b,c,d=rects[j]
            delta=diff[b-y0:d-y0,a-x0:c-x0].copy()
            delta[np.max(abs(delta),axis=2)<6]=0
            poses[j].append(delta)
base=Image.open(out/(scene_name+'.png')).convert('RGBA')
data=bytearray(struct.pack('<II',width,height))
data.extend(base.tobytes('raw','BGRA'))
for (a,b,c,d),pair in zip(rects,poses):
    data.extend(struct.pack('<4i',a,b,c-a,d-b))
    for delta in pair:
        data.extend(delta.astype('<i2').tobytes())
with (out/(scene_name+'.pvrender')).open('wb') as f:
    f.write(struct.pack('<4sI',b'PV01',len(data)))
    f.write(zlib.compress(data,5))

