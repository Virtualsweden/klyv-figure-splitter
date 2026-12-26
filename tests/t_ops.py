import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.environ.get('KLYV_SRC', os.path.dirname(HERE)), HERE]
import sys,os; pass
import bpy, klyv, numpy as np
from mathutils import Vector
klyv.register()
from t_core import figure, reset, core
reset(); print(bpy.app.version_string)
f=figure(); bpy.context.view_layer.objects.active=f; p=bpy.context.scene.klyv
def info(): return [(o.name,[round(x) for x in o.dimensions],bool(o['klyv_ok'])) for o in klyv.part_objects(f,True)]
print(bpy.ops.klyv.use_active(), bpy.ops.klyv.suggest(), len(klyv.cut_objects(bpy.context,f)))
print(bpy.ops.klyv.cut(), info(), repr(p.report)); p.explode=.4
p.folder='/tmp/stl'; print(bpy.ops.klyv.export(), sorted(os.listdir('/tmp/stl')), os.path.getsize('/tmp/stl/'+os.listdir('/tmp/stl')[0]))
p.kind='DOWEL'; print(bpy.ops.klyv.cut(), len(info())); print(bpy.ops.klyv.restore(), len(info()), f.hide_get())
bpy.ops.klyv.remove_cut(name=''); p.preset='CUSTOM'; p.bed=(90,90,90); p.kind='PEG'
print(bpy.ops.klyv.grid(), len(klyv.cut_objects(bpy.context,f)), bpy.ops.klyv.cut(), info(), p.report)
bpy.ops.klyv.restore(); bpy.ops.klyv.remove_cut(name='')
bpy.context.view_layer.objects.active=f; bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='DESELECT'); bpy.ops.object.mode_set(mode='OBJECT')
for v in f.data.vertices: v.select=abs(v.co.z-95)<.6
bpy.ops.object.mode_set(mode='EDIT'); print(bpy.ops.klyv.from_selection(), bpy.ops.klyv.cut(), info(), p.report)
bpy.ops.klyv.restore(); bpy.ops.klyv.remove_cut(name='')
bpy.ops.klyv.add_plane(axis='2'); o=klyv.cut_objects(bpy.context,f)[0]; o.location.z=500; print(bpy.ops.klyv.cut(), info(), p.report)
klyv.unregister(); print('klart')
