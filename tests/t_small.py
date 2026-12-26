import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.environ.get('KLYV_SRC', os.path.dirname(HERE)), HERE]
import sys; pass
import klyv,bpy,math,numpy as np; klyv.register()
from t_core import figure,reset,core
from mathutils import Matrix,Vector
reset(); f=figure(); f.data.transform(Matrix.Scale(1/154,4))
bpy.context.view_layer.objects.active=f; p=bpy.context.scene.klyv; p.source=f   # the user's case: unit left on 1 mm
bpy.ops.klyv.suggest()
def show(t):
    P=klyv.part_objects(f); print(t,len(P),[tuple(round(x*klyv.scale_mm(bpy.context)) for x in o.dimensions) for o in P],all(o['klyv_ok'] for o in P),'|',p.report)
for k in('PEG','DOWEL','MAGNET','BALL'):
    p.kind=k; print(bpy.ops.klyv.cut()); show(k)
p.kind='PEG'; p.unit='HEIGHT'; p.height=75; bpy.ops.klyv.cut(); show('75 mm')
p.folder='/tmp/stl2'; bpy.ops.klyv.export()
d=np.frombuffer(open('/tmp/stl2/figur_del_01.stl','rb').read()[84:],dtype=[('n','<f4',3),('v','<f4',(3,3)),('a','<u2')])['v'].reshape(-1,3); print('stl mm',np.ptp(d,axis=0).round(1))
# discs a bit too tight must still cut
bpy.ops.klyv.restore()
for o in klyv.cut_objects(bpy.context,f): o.scale*=.75
bpy.ops.klyv.cut(); show('trånga skivor')
