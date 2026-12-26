import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.environ.get('KLYV_SRC', os.path.dirname(HERE)), HERE]
import sys; pass
import klyv,bpy; from poses import *; from klyv import core; klyv.register()
n=bad=0
for pose in('T','A','ner','zombie','upp','steg'):
  for det,st in((.6,1),(1.3,1.1),(2,1.3)):
   for ap,lp in((20,15),(5,0),(50,50)):
    bpy.ops.wm.read_factory_settings(use_empty=True); o,_=make(pose,det,st); bpy.context.view_layer.objects.active=o; p=bpy.context.scene.klyv
    bpy.ops.klyv.use_active(); p.arm_pos=ap; p.leg_pos=lp; bpy.ops.klyv.figure(); bpy.context.view_layer.update()
    r=core.run(o,[klyv.read_cut(c) for c in klyv.cut_objects(bpy.context,o)],klyv.settings(bpy.context),bpy.context.evaluated_depsgraph_get())
    ok=len(r['parts'])==6 and len({(c['male'],c['female']) for c in r['connectors']})==5 and all(core.is_closed(m) for m in r['parts'])
    # every peg must really be there, and every hole really be empty
    for c in r['connectors']:
        q=c['p']+c['n']*c['f']*.5
        m=core.inside(core.bvh_of(r['parts'][c['male']]),q); T=core.bvh_of(r['parts'][c['female']]).tree; H=[T.ray_cast(q,d) for d in core._DIRS]; f=any(h[3] is not None and h[1].dot(d)>0 for h,d in zip(H,core._DIRS)) or T.find_nearest(q)[3]<min(c['r']*.86,c['f']*.45)
        if not m or f: ok=False
    n+=1; bad+=not ok
    if not ok or r['notes']: print('OK ' if ok else 'FEL',pose,det,ap,lp,len(r['parts']),len(r['connectors']),r['notes'],p.report)
print('figurer',n,'fel',bad)
