import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.environ.get('KLYV_SRC', os.path.dirname(HERE)), HERE]
import sys,math; pass
import t_core as T, bpy, numpy as np, bmesh
from t_core import core, go, plane, obj, Vector, Matrix
T.reset(); print(bpy.app.version_string)
def lasso(pts,mode='FRONT',depth=5,persp=False):   # x,z seen along +y
    pts=core.simple_loop(pts); k=1.25 if persp else 1
    return dict(name='L',kind='LASSO',near=[Vector((x,-150,z)) for x,z in pts],far=[Vector((x*k,150,z*k)) for x,z in pts],mode=mode,depth=depth,connector='',flip=False)
def el(cx,cz,rx,rz,n=60): return [(cx+rx*math.cos(a),cz+rz*math.sin(a)) for a in np.linspace(0,2*math.pi,n,endpoint=False)]
fig=T.figure()
go('hand',fig,[lasso(el(52,62,17,17))],2); go('hand persp',fig,[lasso(el(47,56,17,17),persp=True)],2)
go('huvud+hand+plan',fig,[lasso(el(0,113,24,22)),lasso(el(52,62,17,17)),plane((0,0,60),(0,0,1))],6)
go('ben x2',fig,[lasso(el(0,-8,34,22))],3)
go('plugg',fig,[lasso(el(0,70,7,7),'DEPTH',8)],2); go('genom',fig,[lasso(el(0,70,7,7),'THROUGH')],2)
def two(b):
    bmesh.ops.create_cube(b,size=40); bmesh.ops.create_cube(b,size=1,matrix=Matrix.Translation((0,-40,0))@Matrix.Diagonal((12,12,70,1)))
    bmesh.ops.create_cube(b,size=1,matrix=Matrix.Translation((0,-21,-38))@Matrix.Diagonal((12,50,8,1)))
t2=obj('t2',two)
r=go('framför',t2,[lasso(el(0,8,30,20),'FRONT')],4); print([len(m.polygons) for m in r['parts']])
go('allt',t2,[lasso(el(0,8,30,20),'THROUGH')],5)
go('miss',fig,[lasso(el(90,110,5,5))],1)
# eight and an overlapping end
a=np.linspace(0,2*math.pi*1.12,70); go('överlapp',fig,[lasso([(52+17*math.cos(t)*(1+.03*t),62+17*math.sin(t)*(1+.03*t)) for t in a])],2)
