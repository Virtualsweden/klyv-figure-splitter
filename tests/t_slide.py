import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.environ.get('KLYV_SRC', os.path.dirname(HERE)), HERE]
import sys; pass
import klyv,bpy; klyv.register()
from t_core import figure,reset
from mathutils import Matrix,Vector
reset(); f=figure()
for v in f.data.vertices:      # bend the right arm like an elbow
    if v.co.x>38: v.co.z-=(v.co.x-38)**2*.035
f.data.transform(Matrix.Scale(1/154,4)); S=154
bpy.context.view_layer.objects.active=f; p=bpy.context.scene.klyv; p.source=f; p.unit='HEIGHT'; p.height=150
bpy.ops.klyv.suggest()
for o in klyv.cut_objects(bpy.context,f): print(o.name,[round(x*S) for x in o.location],'body',o['klyv_body'],[round(x,2) for x in klyv.read_cut(o)['no']*o['klyv_body']])
arm=min(klyv.cut_objects(bpy.context,f),key=lambda o:-o.location.x); 
klyv.select_only(bpy.context,[arm])
def st(): return [round(x*S,1) for x in arm.location],[round(x,2) for x in klyv.read_cut(arm)['no']],'R',round(arm.scale[0]*S,1)
for d in [False]*5+[True]*9:
    try: r=bpy.ops.klyv.slide(inward=d)
    except RuntimeError as e: r=e
    print('in' if d else 'ut',r,*st())
bpy.context.view_layer.update()
print(bpy.ops.klyv.cut(),len(klyv.part_objects(f)),p.report)
