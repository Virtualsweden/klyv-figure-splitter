import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.environ.get('KLYV_SRC', os.path.dirname(HERE)), HERE]
import sys, time, math; pass
import bpy, bmesh, numpy as np
from mathutils import Vector, Matrix
from klyv import core, auto
def reset(): bpy.ops.wm.read_factory_settings(use_empty=True)
def obj(name, f):
    bm=bmesh.new(); f(bm); me=bpy.data.meshes.new(name); bm.to_mesh(me); o=bpy.data.objects.new(name,me); bpy.context.scene.collection.objects.link(o); return o
def dg(): d=bpy.context.evaluated_depsgraph_get(); d.update(); return d
def plane(co,no,local=None,kind='',flip=False): return dict(name='s',kind='PLANE',co=Vector(co),no=Vector(no),local=local,connector=kind,flip=flip)
def disc(co,no,r):
    u,w,n=core.basis(Vector(no)); return (Matrix.Translation(co)@Matrix((u*r,w*r,n*r)).transposed().to_4x4()).inverted()
def go(label,o,cuts,exp,**kw):
    st=core.Settings()
    for k,v in kw.items(): setattr(st,k,v)
    t=time.time(); r=core.run(o,cuts,st,dg()); 
    cl=[core.is_closed(m) for m in r['parts']+r['pins']]
    ov=0
    for c in r['connectors']:
        pa,pb=r['parts'][c['male']],r['parts'][c['female']]
        i,good=core.boolean(pa,pb,'INTERSECT')
        if i and not good:   # solver gave up: look for vertices inside the other part instead
            i=None
            for x,y in((pa,core.bvh_of(pb)),(pb,core.bvh_of(pa))):
                for v in x.vertices:
                    if core.inside(y,v.co) and y.find_nearest(v.co)[3]>.05: ov=1e9
        if i: ov=max(ov,abs(core.volume(i)))
    ov/=r['volume']
    ok=ov<1e-5 and len(r['parts'])==exp and all(cl)
    print('OK ' if ok else 'FAIL',label,'parts',len(r['parts']),'closed',all(cl),'overlap %.1e'%ov,'conn',len(r['connectors']),'vol %.4f'%(sum(core.volume(m) for m in r['parts'])/r['volume']),'%.1fs'%(time.time()-t),r['notes'],flush=True)
    return r
def figure(res=.8):
    mb=bpy.data.metaballs.new('m'); mb.resolution=res; mb.threshold=.3; o=bpy.data.objects.new('mb',mb); bpy.context.scene.collection.objects.link(o)
    def cap(a,b,r0,r1,n=14):
        for i in range(n):
            t=i/(n-1); e=mb.elements.new(); e.co=Vector(a).lerp(Vector(b),t); e.radius=(r0+(r1-r0)*t)*1.6
    cap((0,0,40),(0,0,75),13,16); cap((0,0,90),(0,0,102),6,6,6)
    e=mb.elements.new(); e.co=(0,0,112); e.radius=22
    for s in(-1,1):
        cap((s*16,0,82),(s*55,0,60),6,5); cap((s*9,0,36),(s*14,0,-20),8,6)
    me=bpy.data.meshes.new_from_object(o.evaluated_get(dg()),depsgraph=dg()); bpy.data.objects.remove(o)
    f=bpy.data.objects.new('figur',me); bpy.context.scene.collection.objects.link(f); return f
if __name__=='__main__':
    print(bpy.app.version_string)
    reset()
    cube=obj('cube',lambda b:bmesh.ops.create_cube(b,size=40))
    for k in('PEG','DOWEL','MAGNET','BALL','NONE'): go('cube '+k,cube,[plane((0,0,0),(0,0,1))],2,kind=k)
    for s in('SQUARE','HEX'): go('cube '+s,cube,[plane((0,0,3),(.2,.1,1))],2,shape=s,count=3)
    go('cube grid',cube,[plane((0,0,0),a) for a in((1,0,0),(0,1,0),(0,0,1))],8)
    go('cube manual',cube,[plane((0,0,0),(0,0,1))],2,auto_size=False,diameter=10,length=12)
    go('flip',cube,[plane((0,0,0),(0,0,1),flip=True)],2)
    go('coplanar',cube,[plane((0,0,20),(0,0,1))],1)
    def hollow(b):
        bmesh.ops.create_uvsphere(b,u_segments=48,v_segments=24,radius=30); g=bmesh.ops.create_uvsphere(b,u_segments=48,v_segments=24,radius=22)
        bmesh.ops.reverse_faces(b,faces=list({f for v in g['verts'] for f in v.link_faces}))
    go('hollow',obj('h',hollow),[plane((0,0,0),(0,0,1))],2)
    bpy.ops.mesh.primitive_torus_add(major_radius=30,minor_radius=8,major_segments=64,minor_segments=24); tor=bpy.context.object
    go('torus',tor,[plane((0,0,0),(1,0,0))],2)
    go('torus local (ring)',tor,[plane((0,30,0),(1,0,0),disc((0,30,0),(1,0,0),10))],1)
    def multi(b):
        bmesh.ops.create_uvsphere(b,u_segments=32,v_segments=16,radius=20)
        for x in(-1,1): bmesh.ops.create_icosphere(b,subdivisions=3,radius=5,matrix=Matrix.Translation((x*8,-18,6)))
        bmesh.ops.create_icosphere(b,subdivisions=3,radius=4,matrix=Matrix.Translation((0,-19,0)))
    go('shells',obj('ms',multi),[plane((0,0,0),(0,0,1))],2)
    def openb(b):
        bmesh.ops.create_uvsphere(b,u_segments=32,v_segments=16,radius=20); b.faces.ensure_lookup_table(); bmesh.ops.delete(b,geom=[b.faces[100],b.faces[200]],context='FACES')
    go('open',obj('op',openb),[plane((0,0,1),(0,0,1))],2)
    sc=obj('neg',lambda b:bmesh.ops.create_cube(b,size=1)); sc.scale=(-40,30,20); sc.rotation_euler=(.3,.2,.1); go('neg scale',sc,[plane((0,0,0),(1,0,0))],2)
    xs=np.linspace(-30,30,40); near=[Vector((x,-60,8*math.sin(x/8))) for x in xs]; far=[Vector((x,60,8*math.sin(x/8))) for x in xs]
    rb=dict(name='r',kind='RIBBON',near=near,far=far,connector='',flip=False)
    go('ribbon',cube,[rb],2); go('ribbon+plane',cube,[rb,plane((0,0,0),(1,0,0))],4)
    fig=figure(); print('fig faces',len(fig.data.polygons),core.is_closed(fig.data))
    t=time.time(); s=auto.suggest(fig,dg(),6); print('suggest %.1fs'%(time.time()-t))
    for q in s: print('  ',[round(x,1) for x in q['co']],[round(x,2) for x in q['no']],round(q['radius'],1),round(q['score'],2))
    cuts=[plane(q['co'],q['no'],disc(q['co'],q['no'],q['radius'])) for q in s]
    go('figure auto',fig,cuts,len(s)+1)
    if '--big' in sys.argv:
        m=fig.modifiers.new('s','SUBSURF'); m.levels=2; m.subdivision_type='SIMPLE'; print('big',len(fig.evaluated_get(dg()).data.polygons))
        t=time.time(); auto.suggest(fig,dg(),6); print('suggest %.1fs'%(time.time()-t)); go('big',fig,cuts,len(s)+1)
