"""Models that are not figures, many of them built from overlapping shells."""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.environ.get('KLYV_SRC', os.path.dirname(HERE)), HERE]
import bpy, bmesh, math, klyv
from mathutils import Vector, Matrix
from klyv import figure, core
klyv.register()


def cone(bm, a, b, r0, r1):
    a, b = Vector(a), Vector(b); d = b - a
    bmesh.ops.create_cone(bm, cap_ends=True, segments=32, radius1=r0, radius2=r1, depth=d.length,
                          matrix=Matrix.Translation((a + b) / 2) @ d.to_track_quat('Z', 'Y').to_matrix().to_4x4())


def ball(bm, c, r): return bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=r, matrix=Matrix.Translation(c))['verts']
def cube(bm): bmesh.ops.create_cube(bm, size=100)
def longbox(bm): bmesh.ops.create_cube(bm, size=1, matrix=Matrix.Diagonal((400, 60, 60, 1)))
def bell(bm): ball(bm, (-50, 0, 0), 30); ball(bm, (50, 0, 0), 30); cone(bm, (-50, 0, 0), (50, 0, 0), 10, 10)
def bottle(bm): cone(bm, (0, 0, 0), (0, 0, 100), 30, 30); cone(bm, (0, 0, 99), (0, 0, 120), 30, 10); cone(bm, (0, 0, 119), (0, 0, 160), 10, 10)


def animal(bm):
    cone(bm, (-50, 0, 60), (50, 0, 60), 22, 22); ball(bm, (-50, 0, 60), 22); ball(bm, (50, 0, 60), 22)
    for x in (-45, 45):
        for y in (-14, 14): cone(bm, (x, y, 55), (x, y, 0), 8, 6)
    cone(bm, (55, 0, 65), (80, 0, 100), 10, 8); ball(bm, (85, 0, 105), 16)


def lying(bm): animal(bm); bmesh.ops.transform(bm, matrix=Matrix.Rotation(math.pi / 2, 4, 'X'), verts=bm.verts)
def tiny(bm): animal(bm); bmesh.ops.scale(bm, vec=(.01,) * 3, verts=bm.verts)


def ring(bm):
    n, m = 48, 16
    V = [[bm.verts.new(((60 + 15 * math.cos(b)) * math.cos(a), (60 + 15 * math.cos(b)) * math.sin(a), 15 * math.sin(b)))
          for b in [2 * math.pi * j / m for j in range(m)]] for a in [2 * math.pi * i / n for i in range(n)]]
    for i in range(n):
        for j in range(m): bm.faces.new((V[i][j], V[(i + 1) % n][j], V[(i + 1) % n][(j + 1) % m], V[i][(j + 1) % m]))


def hollow(bm):       # a neck with a cavity on a bigger body
    cone(bm, (0, 0, 0), (0, 0, 60), 60, 60); cone(bm, (0, 0, 55), (0, 0, 130), 20, 20)
    v = ball(bm, (0, 0, 95), 12); bmesh.ops.reverse_faces(bm, faces=list({f for x in v for f in x.link_faces}))


def bridged(bm):      # a rod inside the neck is not cut by the small disc, so nothing may come loose
    cone(bm, (0, 0, 0), (0, 0, 60), 90, 90); cone(bm, (0, 0, 55), (0, 0, 130), 20, 20); cone(bm, (25, 0, 50), (15, 0, 140), 8, 8)


def load(f):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bm = bmesh.new(); f(bm); me = bpy.data.meshes.new('m'); bm.to_mesh(me)
    o = bpy.data.objects.new(f.__name__, me); bpy.context.scene.collection.objects.link(o)
    bpy.context.view_layer.objects.active = o; bpy.ops.klyv.use_active()
    return o


bad = 0
def check(what, ok, *info):
    global bad
    bad += not ok; print('OK ' if ok else 'FEL', what, *info)


def cut(o):
    p = bpy.context.scene.klyv; p.kind = 'NONE'; bpy.ops.klyv.cut(); P = klyv.part_objects(o)
    ok = all(x['klyv_ok'] for x in P) and (not P or abs(sum(core.volume(x.data) for x in P) / core.volume(o.data) - 1) < 1e-3)
    p.kind = 'PEG'; bpy.ops.klyv.cut(); P = klyv.part_objects(o)
    return len(P), ok and all(x['klyv_ok'] for x in P), p.report.replace('\n', ' / ')


# model: a point to click from the front, parts from natural seams, parts from the click
for f, at, seams, click in ((cube, (0, 0, 20), 2, 2), (longbox, (60, 0, 0), 6, 2), (bell, (0, 0, 0), 5, 2), (animal, (45, 0, 20), 6, 2),
                            (bottle, (0, 0, 140), 2, 2), (lying, (45, 0, 10), 6, 2), (tiny, (.45, 0, .2), 6, 2), (ring, (60, 0, 0), 0, 0)):
    o = load(f); C = bpy.context
    try: bpy.ops.klyv.suggest()
    except RuntimeError: pass
    n, ok, r = cut(o) if klyv.cut_objects(C, o) else (0, True, '')
    check(f.__name__ + ' seams', ok and n == seams, n, r)
    if n: bpy.ops.klyv.restore()
    bpy.ops.klyv.remove_cut(name='')
    d = Vector((0, 1, 0)); co = o.ray_cast(Vector(at) - d * 500, d)[1]
    klyv.new_plane(C, o, *figure.cut_at(figure.measure(o, C.evaluated_depsgraph_get()), co, d), True)
    n, ok, r = cut(o); check(f.__name__ + ' click', ok and n == click, n, r)
o = load(ring)
for x in (0, 1): klyv.new_plane(bpy.context, o, Vector((60 - 120 * x, 0, 0)), Vector((0, 1, 0)), 25, True)
n, ok, r = cut(o); check('ring two cuts', ok and n == 2, n, r)
for f, want, radius in ((hollow, 2, 30), (bridged, 0, 22), (bridged, 2, 60)):
    o = load(f); klyv.new_plane(bpy.context, o, Vector((0, 0, 95)), Vector((0, 0, 1)), radius, True)
    n, ok, r = cut(o); check(f'{f.__name__} disc {radius}', ok and n == want, n, r)
# a cut moved by hand survives a new search
o = load(animal); bpy.ops.klyv.suggest(); c = klyv.cut_objects(bpy.context, o)[0]; c.location.z += 3; c.name = 'mine'; bpy.ops.klyv.suggest()
check('moved cut stays', 'mine' in bpy.data.objects); k = len(klyv.cut_objects(bpy.context, o)); bpy.ops.klyv.suggest()
check('no pile-up', k == len(klyv.cut_objects(bpy.context, o)))
print('fel', bad); sys.exit(bool(bad))
