import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.environ.get('KLYV_SRC', os.path.dirname(HERE)), HERE]
import sys; pass
import klyv,bpy,bmesh,math,random; klyv.register()
from t_core import figure,reset
from mathutils import Matrix,Vector,noise
reset(); f=figure(); bm=bmesh.new(); bm.from_mesh(f.data)
for v in bm.verts: v.co+=v.normal*(noise.noise(v.co*.25)*1.6+noise.noise(v.co*.9)*.5)
for s in(-1,1):   # separate boot, strap and trouser shells pushed into the body
    bmesh.ops.create_uvsphere(bm,u_segments=24,v_segments=16,radius=11,matrix=Matrix.Translation((s*14,-3,-20)))
    bmesh.ops.create_cone(bm,cap_ends=False,segments=40,radius1=12,radius2=9.5,depth=16,matrix=Matrix.Translation((s*10,0,30)))
rnd=random.Random(2); fs=list(bm.faces)
bmesh.ops.delete(bm,geom=rnd.sample(fs,12),context='FACES')
bmesh.ops.reverse_faces(bm,faces=rnd.sample(list(bm.faces),400))
bm.to_mesh(f.data); f.data.transform(Matrix.Scale(1/154,4)); bpy.context.view_layer.objects.active=f; p=bpy.context.scene.klyv; p.source=f
bpy.ops.klyv.suggest(); print(bpy.ops.klyv.cut())
P=klyv.part_objects(f); print(len(P),[(tuple(round(x*klyv.scale_mm(bpy.context)) for x in o.dimensions),bool(o['klyv_ok'])) for o in P]); print(p.report)
