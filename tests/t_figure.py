import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.environ.get('KLYV_SRC', os.path.dirname(HERE)), HERE]
import sys,time; pass
import bpy; from poses import *; from klyv import figure as F
bpy.ops.wm.read_factory_settings(use_empty=True); print(bpy.app.version_string)
bad=0; POS=float(sys.argv[1])
for det,st in((0,1),(1,1),(1.6,1.25)):
  for pose in('T','A','ner','zombie','upp','steg'):
    o,P=make(pose,det,st); t=time.time(); S=170
    b,L=F.analyse(o,bpy.context.evaluated_depsgraph_get()); r=[]
    for k in('head','arm1','arm2','leg1','leg2'):
        if k not in L: r.append(k+' SAKNAS'); bad+=1; continue
        q=F.place(b,L[k],0.0 if k=='head' else POS)
        if not q: r.append(k+' INGEN'); bad+=1; continue
        r.append(f"{k}({q[0][0]*S:.0f},{q[0][1]*S:.0f},{q[0][2]*S:.0f} R{q[2]*S:.0f})")
    print(pose,det,st,'%.1fs'%(time.time()-t),' '.join(r),flush=True); bpy.data.objects.remove(o)
print('fel',bad)
