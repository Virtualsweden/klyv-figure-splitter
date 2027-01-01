"""Follow an edge: one click finds the crease, and the cut lies exactly on it."""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.environ.get('KLYV_SRC', os.path.dirname(HERE)), HERE]
import math, time, random, bpy, bmesh, numpy as np, klyv
from mathutils import Vector, noise
from mathutils.bvhtree import BVHTree
from klyv import core, ridge
import busts
klyv.register(); bad = 0


def lathe(prof, n, tilt=0, wave=0):
    """Turned body; heights tilt and wave around the axis so that no crease is flat."""
    bm = bmesh.new(); R = []
    for r, z in prof:
        R.append([bm.verts.new((r * math.cos(a), r * math.sin(a), z + tilt * r * math.cos(a) + wave * math.sin(3 * a))) for a in (2 * math.pi * i / n for i in range(n))] if r else [bm.verts.new((0, 0, z))])
    for a, b in zip(R, R[1:]):
        for i in range(n):
            j = (i + 1) % n; bm.faces.new([a[0], b[j], b[i]] if len(a) == 1 else [a[i], a[j], b[0]] if len(b) == 1 else [a[i], a[j], b[j], b[i]])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:]); return bm


def obj(bm, name, voxel=0):
    bpy.ops.wm.read_factory_settings(use_empty=True); me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    if voxel:
        m = o.modifiers.new('r', 'REMESH'); m.mode = 'VOXEL'; m.voxel_size = voxel
        new = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get())); o.modifiers.clear(); o.data = new
    bpy.context.view_layer.objects.active = o; bpy.context.view_layer.update(); return o


def test(name, o, click, truth, tol, reach=.03, more=(), want=2):
    """truth(p): distance from a point to the real crease."""
    global bad
    C = bpy.context; p = C.scene.klyv; p.source = o; C.view_layer.update(); t = time.time()
    R = ridge.Ridge(o, C.evaluated_depsgraph_get()); t1 = time.time() - t; i, way = R.snap(Vector(click), R.size * reach)
    L = R.line([i] + [R.snap(Vector(m), R.size * reach)[0] for m in more], way); t2 = time.time() - t - t1
    if L is None: bad += 1; print('## FEL', name, 'no line'); return
    pts, clear = L; d = np.array([truth(q) for q in pts]); around = abs(sum((lambda a: (a + math.pi) % (2 * math.pi) - math.pi)(math.atan2(*b[1::-1]) - math.atan2(*a[1::-1])) for a, b in zip(pts, np.roll(pts, -1, 0)))) / 2 / math.pi
    res = []
    for kind in ('NONE', 'PEG'):
        for c in klyv.cut_objects(C, o): bpy.data.objects.remove(c)
        klyv.line_cut(C, o, pts, True); p.kind = kind; before = core.volume(o.data); bpy.ops.klyv.cut(); P = klyv.part_objects(o)
        res.append((len(P), all(x['klyv_ok'] for x in P), sum(core.volume(x.data) for x in P) / before, p.report))
        if kind == 'NONE':                          # every point of the line is a vertex of both parts
            T = [BVHTree.FromPolygons([(x.matrix_world @ v.co)[:] for v in x.data.vertices], [f.vertices[:] for f in x.data.polygons]) for x in P]
            gap = max((b.find_nearest(Vector(q))[3] for b in T for q in pts[::7]), default=9)
    ok = d.max() < tol and around > .99 and all(r[0] == want and r[1] and 'Edge' not in r[3] for r in res) and gap < R.size * 1e-5
    bad += not ok
    print('##', 'OK ' if ok else 'FEL', name, f'{len(o.data.polygons)}f {len(pts)}p off max {d.max():.2f} mean {d.mean():.2f} turn {around:.2f} gap {gap:.1e}', [(r[0], r[1], round(r[2], 4)) for r in res], res[-1][3].replace('\n', ' / '), f'{t1:.1f}+{t2:.1f}s')


COLLAR = [(0, 0), (30, 0), (34, 20), (20, 50), (22, 60), (19, 60), (14, 51), (13, 70), (16, 80), (20, 95), (14, 112), (0, 118)]     # a standing collar, the crease is down inside it at r=14
def creased(r, z, tilt, wave):
    c = np.array([(r * math.cos(a), r * math.sin(a), z + tilt * r * math.cos(a) + wave * math.sin(3 * a)) for a in np.linspace(0, 2 * math.pi, 2000)])
    return lambda q: float(np.linalg.norm(c - q, axis=1).min())
def groove(o, tilt, wave):
    """Distance to the bottom of the collar's crease as it is in the mesh; remeshing fills the narrowest part."""
    v = np.array([x.co[:] for x in o.data.vertices]); a = np.arctan2(v[:, 1], v[:, 0]); r = np.hypot(v[:, 0], v[:, 1]); h = v[:, 2] - tilt * v[:, 0] - wave * np.sin(3 * a)
    m = (r > 13) & (r < 18.5) & (h > 49) & (h < 58); A = np.linspace(-math.pi, math.pi, 90); lo = [h[m & (abs(a - x) < .07)].min() for x in A]
    return lambda q: abs(q[2] - tilt * q[0] - wave * math.sin(3 * math.atan2(q[1], q[0])) - float(np.interp(math.atan2(q[1], q[0]), A, lo)))
def at(r, z, tilt, wave, a): return (r * math.cos(a), r * math.sin(a), z + tilt * r * math.cos(a) + wave * math.sin(3 * a))
only = sys.argv[1:]
def go(k): return not only or k in only
for tilt, wave in ((0, 0), (.3, 1.5)):
    if go('collar'):
        test(f'collar sharp {tilt}', obj(lathe(COLLAR, 48, tilt, wave), 'c'), at(15, 53, tilt, wave, .4), creased(14, 51, tilt, wave), .15)
        o = obj(lathe(COLLAR, 48, tilt, wave), 'c', .6); test(f'collar dense {tilt}', o, at(15, 53, tilt, wave, .4), groove(o, tilt, wave), 1.2 if tilt else .8)
if go('bust'):
    for fused in (False, True):
        o, _ = busts.make(busts.plain, fused); k = 'fused' if fused else 'shells'
        bm = bmesh.new(); busts.egg(bm, (0, 0, 78), (48, 25, 28)); E = BVHTree.FromBMesh(bm); bm.free()
        bm = bmesh.new(); busts.cone(bm, (0, 0, 90), (0, 0, 145), 13 * 1.15, 13); N = BVHTree.FromBMesh(bm); bm.free()
        h = o.ray_cast((0, -500, 107), (0, 1, 0)); test(f'neck meets chest {k}', o, h[1], lambda q: max(E.find_nearest(Vector(q))[3], N.find_nearest(Vector(q))[3]), .1 if not fused else 1.2)
if go('rough'):
    bm = lathe(COLLAR, 48, .3, 1.5); o = obj(bm, 'r', .5)
    new = [v.co + v.normal * .25 * noise.noise(v.co * .9) for v in o.data.vertices]; o.data.vertices.foreach_set('co', [x for c in new for x in c]); o.data.update()
    test('collar rough', o, at(15, 53, .3, 1.5, 2), groove(o, .3, 1.5), 1.2)
if go('gone'):                                      # the crease fades out on a quarter of the way
    bm = lathe([(0, 0), (30, 0), (30, 40), (14, 46), (14, 80), (0, 84)], 96)
    for v in bm.verts:
        a = math.atan2(v.co.y, v.co.x)
        if abs(a) < .8 and 39 < v.co.z < 41: v.co.x *= .5; v.co.y *= .5
    test('crease fades', obj(bm, 'g', .7), at(14.5, 47, 0, 0, 2.5), creased(14, 46, 0, 0), 4)
if go('rim'):                                       # the collar's own rim: a face across it would cut the neck
    o = obj(lathe(COLLAR, 48), 'i', .6); R = ridge.Ridge(o, bpy.context.evaluated_depsgraph_get())
    for name, q, want in (('crease', (15, 0, 53), True), ('rim', (22.5, 0, 60.5), False)):
        i, way = R.snap(Vector(q), 1.5); free = R.free(R.line([i], way)[0]); bad += free != want; print('##', 'OK ' if free == want else 'FEL', 'free', name, way, free)
if go('edge'): test('edge that sticks out', obj(lathe([(0, 0), (30, 0), (30, 40), (14, 40), (14, 80), (0, 84)], 64), 'e', .7), (29.5, 0, 40), creased(30, 40, 0, 0), 1.2, .01)
if go('more'):                                      # extra clicks pull the line; two exact cuts in one model; a moved and scaled object
    o = obj(lathe([(0, 0), (30, 0), (30, 40), (14, 46), (14, 80), (0, 84)], 96), 'm', .7); up = lambda a: (14 * math.cos(a), 14 * math.sin(a), 60)
    R = ridge.Ridge(o, bpy.context.evaluated_depsgraph_get()); i, way = R.snap(Vector(at(14.5, 47, 0, 0, 0)), 5); j = R.kd.find(up(2))[1]; k = R.kd.find(up(-1.5))[1]
    for name, c in (('one', [i, j]), ('two', [i, j, k])):
        L = R.line(c, way); hit = L and all(np.linalg.norm(L[0] - R.v[x], axis=1).min() < 1e-3 for x in c); bad += not hit; print('##', 'OK ' if hit else 'FEL', 'pulled', name, L and len(L[0]))
    C = bpy.context; C.scene.klyv.source = o; o.location = (40, -7, 3); o.rotation_euler = (.3, .2, 1); o.scale = (.5, .5, .5); C.view_layer.update(); R = ridge.Ridge(o, C.evaluated_depsgraph_get())
    for q, reach in (((14.5, 0, 47), 2), ((0, 29.8, 39.5), .8)): i, way = R.snap(o.matrix_world @ Vector(q), reach); klyv.line_cut(C, o, R.line([i], way)[0], True)
    bpy.ops.klyv.cut(); P = klyv.part_objects(o); ok = len(P) == 3 and all(x['klyv_ok'] for x in P); bad += not ok; print('##', 'OK ' if ok else 'FEL', 'two cuts', [tuple(round(d, 1) for d in x.dimensions) for x in P], C.scene.klyv.report)
print('fel', bad); sys.exit(bool(bad))
