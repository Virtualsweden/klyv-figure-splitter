"""Busts on a pin and a base. Each function returns the heights where the neck and the pin's top are."""
import bpy, bmesh, math
from mathutils import Vector, Matrix


def cone(bm, a, b, r0, r1, seg=32):
    a, b = Vector(a), Vector(b); d = b - a
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r0, radius2=r1, depth=d.length,
                          matrix=Matrix.Translation((a + b) / 2) @ d.to_track_quat('Z', 'Y').to_matrix().to_4x4())


def egg(bm, c, r, rot=0):
    bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=20, radius=1,
                              matrix=Matrix.Translation(c) @ Matrix.Rotation(rot, 4, 'X') @ Matrix.Diagonal((*r, 1)))


def upper(bm, z, lean=0, neck=13):
    """Chest with shoulders, neck and a head with nose and chin; z is the underside of the chest."""
    egg(bm, (0, 0, z + 28), (48, 25, 28))
    top = Vector((0, -math.sin(lean) * 45, z + 50 + math.cos(lean) * 45))
    cone(bm, (0, 0, z + 40), top, neck * 1.15, neck)
    egg(bm, top + Vector((0, -2, 12)), (20, 24, 29), lean)
    cone(bm, top + Vector((0, -22, 12)), top + Vector((0, -32, 8)), 4, 2)


def plain(bm): cone(bm, (0, 0, 0), (0, 0, 12), 35, 35); cone(bm, (0, 0, 10), (0, 0, 60), 5, 5); upper(bm, 50); return 50
def leaning(bm): cone(bm, (0, 0, 0), (0, 0, 12), 35, 35); cone(bm, (0, 0, 10), (0, 0, 60), 5, 5); upper(bm, 50, .45); return 50
def square(bm): cone(bm, (0, 0, 0), (0, 0, 20), 40, 40, 4); cone(bm, (0, 0, 18), (0, 0, 55), 9, 9, 4); upper(bm, 45); return 45


def heavy(bm):        # the base is the biggest part
    cone(bm, (0, 0, 0), (0, 0, 60), 60, 60); cone(bm, (0, 0, 58), (0, 0, 85), 8, 8); upper(bm, 75); return 75


def socle(bm):        # turned foot that narrows and flares
    for z, r0, r1 in ((0, 32, 32), (10, 30, 12), (20, 12, 10), (30, 10, 16)): cone(bm, (0, 0, z), (0, 0, z + 11), r0, r1)
    upper(bm, 38); return 37


def flat(bm):         # chest cut off flat, wide underside, pin in the middle
    cone(bm, (0, 0, 0), (0, 0, 10), 35, 35); cone(bm, (0, 0, 8), (0, 0, 50), 5, 5)
    cone(bm, (0, 0, 40), (0, 0, 72), 34, 30); cone(bm, (0, 0, 70), (0, 0, 110), 14, 12); egg(bm, (0, 0, 122), (20, 24, 29)); return 40


def hollow(bm):       # the chest hangs down around the pin like a bell
    cone(bm, (0, 0, 0), (0, 0, 10), 35, 35); cone(bm, (0, 0, 8), (0, 0, 72), 5, 5)
    n = 32; prof = [(40, 40), (36, 72), (14, 78), (14, 110), (0, 111)]; inner = [(34, 40), (30, 65), (0, 66)]
    def ring(r, z): return [bm.verts.new((r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n), z)) for i in range(n)] if r else [bm.verts.new((0, 0, z))]
    R = [ring(*p) for p in inner[::-1] + prof]
    for a, b in zip(R, R[1:]):
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new([a[0], b[j], b[i]][::1] if len(a) == 1 else [a[i], a[j], b[0]] if len(b) == 1 else [a[i], a[j], b[j], b[i]])
    bmesh.ops.recalc_face_normals(bm, faces=list({f for r in R for x in r for f in x.link_faces}))
    egg(bm, (0, 0, 122), (20, 24, 29)); return 66


def no_base(bm): upper(bm, 0); return None


ALL = (plain, leaning, square, heavy, socle, flat, hollow, no_base)


def make(f, fused=False, scale=1.0):
    """One object; fused joins the overlapping pieces into a single skin, like a sculpt."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bm = bmesh.new(); pin = f(bm); bmesh.ops.scale(bm, vec=(scale,) * 3, verts=bm.verts)
    me = bpy.data.meshes.new('m'); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(f.__name__, me); bpy.context.scene.collection.objects.link(o)
    if fused:
        m = o.modifiers.new('r', 'REMESH'); m.mode = 'VOXEL'; m.voxel_size = .8 * scale
        new = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get())); o.modifiers.clear(); o.data = new
    bpy.context.view_layer.objects.active = o; bpy.context.view_layer.update()
    return o, pin and pin * scale
