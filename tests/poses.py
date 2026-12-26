import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.environ.get('KLYV_SRC', os.path.dirname(HERE)), HERE]
import sys; pass
import bpy,bmesh,math,numpy as np
from mathutils import Vector,Matrix,noise
def make(pose,detail=0,stout=1.0,scale=1/170):
    """Realistic proportions, 170 high. returns obj, joints"""
    J=dict(hip=(0,0,90),chest=(0,0,130),neck=(0,0,146),head=(0,0,160))
    P={'T':dict(e=(45,0,136),h=(75,0,136),k=(11,0,48),f=(12,0,5)),
       'A':dict(e=(36,2,116),h=(50,-2,92),k=(13,0,48),f=(17,0,5)),
       'ner':dict(e=(27,2,110),h=(31,-4,84),k=(10,0,48),f=(11,0,5)),
       'zombie':dict(e=(22,-22,130),h=(18,-52,134),k=(11,-6,48),f=(13,4,5)),
       'upp':dict(e=(34,0,152),h=(30,0,182),k=(12,0,48),f=(14,0,5)),
       'steg':dict(e=(28,14,114),h=(33,-6,96),k=(10,-16,50),f=(11,-20,5))}[pose]
    mb=bpy.data.metaballs.new('m'); mb.resolution=1.3; mb.threshold=.3; o=bpy.data.objects.new('mb',mb); bpy.context.scene.collection.objects.link(o)
    def cap(a,b,r0,r1,n):
        for i in range(n):
            t=i/(n-1); e=mb.elements.new(); e.co=Vector(a).lerp(Vector(b),t); e.radius=(r0+(r1-r0)*t)*1.45*stout
    cap((-6,0,92),(6,0,92),9,9,4); cap((0,0,95),(0,0,128),10,11,8); cap((-10,0,133),(10,0,133),8,8,5)
    cap((0,0,140),(0,0,150),4.5,4.5,4); cap((0,-1,158),(0,-1,164),8.5,8.5,3)
    for s in(-1,1):
        m=lambda p,mir=1:(p[0]*s,p[1]*(s if pose=='steg' else 1),p[2])
        cap((14*s,0,134),m(P['e']),5.5,4.3,9); cap(m(P['e']),m(P['h']),4.3,3.2,9)
        h=Vector(m(P['h'])); d=(h-Vector(m(P['e']))).normalized(); cap(h,h+d*9,3.8,2.6,4)
        cap((8*s,0,88),m(P['k']),8,5.5,12); cap(m(P['k']),m(P['f']),5.5,4,12); f=Vector(m(P['f'])); cap(f,f+Vector((0,-14,-1)),4,3.4,5)
    dg=bpy.context.evaluated_depsgraph_get(); dg.update()
    me=bpy.data.meshes.new_from_object(o.evaluated_get(dg),depsgraph=dg); bpy.data.objects.remove(o)
    if detail:
        bm=bmesh.new(); bm.from_mesh(me); bm.normal_update()
        for v in bm.verts: v.co+=v.normal*detail*(noise.noise(v.co*.22)*1.5+noise.noise(v.co*.8)*.5)
        for s in(-1,1): # flared trouser leg and sleeve shells
            k=Vector((P['k'][0]*s,P['k'][1]*(s if pose=='steg' else 1),P['k'][2]))
            bmesh.ops.create_cone(bm,cap_ends=True,segments=30,radius1=11,radius2=8.5,depth=22,matrix=Matrix.Translation(k+Vector((0,0,12))))
        bm.to_mesh(me)
    me.transform(Matrix.Scale(scale,4)); f=bpy.data.objects.new(pose,me); bpy.context.scene.collection.objects.link(f); return f,P
