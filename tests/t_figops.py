import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.environ.get('KLYV_SRC', os.path.dirname(HERE)), HERE]
import sys,os,re; pass
import klyv,bpy; from poses import *; klyv.register()
ic={i.identifier for i in bpy.types.UILayout.bl_rna.functions['label'].parameters['icon'].enum_items}
print('okända ikoner',[x for x in re.findall(r"'([A-Z][A-Z_0-9]{2,})'",' '.join(re.findall(r"icon=.*",open(os.path.join(os.path.dirname(HERE),'klyv','__init__.py')).read()))) if x not in ic and x not in('PLANE','RIBBON','LASSO')])
for pose,det,st in(('T',0,1),('A',1.6,1.25),('ner',1,1),('zombie',1.6,1.25),('upp',1,1),('steg',1.6,1.25)):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    o,_=make(pose,det,st); bpy.context.view_layer.objects.active=o; p=bpy.context.scene.klyv
    bpy.ops.klyv.use_active(); bpy.ops.klyv.figure(); n=len(klyv.cut_objects(bpy.context,o)); bpy.context.view_layer.update()
    bpy.ops.klyv.cut(); P=klyv.part_objects(o)
    print(pose,'snitt',n,'delar',[x.name for x in P],'täta',all(x['klyv_ok'] for x in P),'|',p.report.replace('\n',' / '))
# sliders, hand moved cut stays
c={x['klyv_role']:x for x in klyv.cut_objects(bpy.context,o)}; bpy.ops.klyv.restore()
z=lambda k:[round(v*170) for v in c[k].location]
print('före',z('arm1'),z('arm2')); klyv.select_only(bpy.context,[c['arm1']]); bpy.ops.klyv.slide(inward=False); bpy.context.view_layer.update(); m=z('arm1')
p.arm_pos=60; print('efter',z('arm1'),z('arm2'),'orörd' if m==z('arm1') else 'FEL'); p.use_legs=False; print([x.name for x in klyv.cut_objects(bpy.context,o)])
# click tool geometry: click on forearm and shin from the front
from klyv import figure; b,L=figure.analyse(o,bpy.context.evaluated_depsgraph_get())
for k,i in(('arm2',.6),('leg1',.6),('leg2',.3)):
    tr=L[k]['tr']; q=tr[int(L[k]['end']*(1-i))]; s=Vector(q['c'])+Vector((0,-q['R']*2,0)); r=figure.cut_at(b,s,(0,1,0)); print('klick',k,[round(x*170) for x in q['c']],'->',r and [round(x*170) for x in r[0]],r and round(r[2]*170))
