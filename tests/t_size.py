"""Chosen peg sizes: measured in the finished parts."""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.environ.get('KLYV_SRC', os.path.dirname(HERE)), HERE]
import bpy, bmesh, numpy as np, klyv, busts
klyv.register(); bad = 0
def check(what, ok, *info):
    global bad; bad += not ok; print('##', 'OK ' if ok else 'FEL', what, *info)
def width(o, z, at=(0, 0)):
    """Across the flats at a height, through the middle."""
    M = o.matrix_world; v = np.array([(M @ x.co)[:] for x in o.data.vertices]); m = (abs(v[:, 2] - z) < 6) & (np.hypot(v[:, 0] - at[0], v[:, 1] - at[1]) < 15); return v[m]
for shape, seg in (('ROUND', 0), ('SQUARE', 4), ('HEX', 6)):
    for unit in ('1', '10'):
        bpy.ops.wm.read_factory_settings(use_empty=True); C = bpy.context; k = 1 / float(unit); bpy.ops.mesh.primitive_cube_add(size=60 * k); o = C.object; p = C.scene.klyv; p.unit = unit; p.source = o
        klyv.new_plane(C, o, *((__import__('mathutils').Vector((0, 0, 0)), __import__('mathutils').Vector((0, 0, 1)), 60 * k)), True); p.shape = shape; p.auto_size = False; p.diameter = 10; p.length = 12; p.count = 1
        bpy.ops.klyv.cut(); P = klyv.part_objects(o); pegs = [x for x in P if max(x.dimensions.z, 0) > 31 * k]; x = pegs[0]; v = np.array([(x.matrix_world @ q.co)[:] for q in x.data.vertices]); s = np.sign((v[:, 2].max() + v[:, 2].min())); tip = v[(v[:, 2] * -s > .01 * k)][:, :2]
        c = tip.mean(0); e = max(tip - c, key=lambda q: np.linalg.norm(q)); r = np.linalg.norm(e); w = 2 * r * (np.cos(np.pi / seg) if seg else 1) / k
        check(f'{shape} unit {unit}', abs(w - 10) < .15 and '10.0 × 12.0 mm' in p.sizes and all(q['klyv_ok'] for q in P), round(w, 2), p.sizes, p.report)
o, _ = busts.make(busts.plain); C = bpy.context; p = C.scene.klyv; p.source = o; bpy.ops.klyv.bust(); N = next(c for c in klyv.cut_objects(C, o) if c.name == 'Neck')
bpy.ops.klyv.cut(); auto = p.sizes; check('automatic listed', auto.count('\n') == 1, repr(auto))
N.klyv.own_size = True; check('starts at the last size', f'{N.klyv.diameter:.1f} × {N.klyv.length:.1f}' in auto, N.klyv.diameter, N.klyv.length); N.klyv.diameter = 7; N.klyv.length = 15; bpy.ops.klyv.cut()
check('one cut only', 'Neck: 7.0 × 15.0 mm' in p.sizes and [l for l in p.sizes.split('\n') if 'Neck' not in l] == [l for l in auto.split('\n') if 'Neck' not in l], repr(p.sizes))
N.klyv.diameter = 60; 
try: bpy.ops.klyv.cut()
except RuntimeError as e: print(e)
check('too big', 'at most' in p.report and 'Neck' not in p.sizes, p.report); fit = float(p.report.split('at most ')[1].split(' ')[0]); N.klyv.diameter = fit; bpy.ops.klyv.cut(); check('advice fits', f'Neck: {fit:.1f}' in p.sizes, fit, p.sizes.replace('\n', ' / '), p.report)
for kind in ('DOWEL', 'BALL'):
    p.kind = kind; N.klyv.diameter = 7; bpy.ops.klyv.cut(); check(kind, 'Neck: 7.0' in p.sizes and all(x['klyv_ok'] for x in klyv.part_objects(o)), p.sizes.replace('\n', ' / '))
p.kind = 'MAGNET'; N.klyv.magnet_d = 8; N.klyv.magnet_h = 3; N.klyv.count = 1; Q = next(c for c in klyv.cut_objects(C, o) if c.name == 'Pin'); p.magnet_d = 2; p.magnet_h = 1; bpy.ops.klyv.cut()
check('magnets of two sizes', 'Neck: 8.3 × 3.2 mm' in p.sizes and 'Pin: 2.3 × 1.2 mm' in p.sizes, repr(p.sizes), p.report)
p.kind = 'PEG'; N.klyv.diameter = 4; N.klyv.length = 6; N.klyv.count = 3; Q.klyv.own_size = True; Q.klyv.diameter = 2; Q.klyv.length = 5; Q.klyv.connector = 'DOWEL'; before = len(klyv.part_objects(o)); bpy.ops.klyv.cut()
M = next(x for x in klyv.part_objects(o) if 'head' in x.name); check('every cut its own', 'Neck: 4.0 × 6.0 mm' in p.sizes and 'Pin: 2.0 × 5.0 mm' in p.sizes and all(x['klyv_ok'] for x in klyv.part_objects(o)), repr(p.sizes), p.report)
import types; run = klyv.core.run; seen = []; klyv.core.run = lambda *a: seen.append(run(*a)) or seen[-1]; bpy.ops.klyv.cut(); n = [c['cut'] for c in seen[0]['connectors']]; klyv.core.run = run; check('three in the neck', n.count('Neck') == 3, n)
print('fel', bad); sys.exit(bool(bad))
