"""Lines drawn on the surface from several directions."""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.environ.get('KLYV_SRC', os.path.dirname(HERE)), HERE]
import math, time, bpy, bmesh, klyv
from mathutils import Vector
from klyv import core, loop
import busts, poses
klyv.register(); bad = 0


def drawn(o, mid, ax, angles, wave=0, turns=2, jitter=0, out_from=False):
    """Hits on the model seen from around an axis, as (point, normal)."""
    ax = Vector(ax).normalized(); u, w, n = core.basis(ax); out = []
    for i, a in enumerate(angles):
        d = u * math.cos(a) + w * math.sin(a); at = Vector(mid) + n * (wave * math.sin(turns * a) + jitter * (-1) ** i)
        h = o.ray_cast(at, d) if out_from else o.ray_cast(at + d * 1e3, -d)     # a limb: from its middle
        assert h[0]; out.append((h[1], h[2]))
    return out


def test(name, o, pts, want=2, flip=False):
    global bad
    C = bpy.context; p = C.scene.klyv; p.source = o; t = time.time(); C.view_layer.update()
    try: klyv.cut_from_loop(C, pts)
    except core.KlyvError as e:
        ok = want == 0; bad += not ok; print('##', 'OK ' if ok else 'FEL', name, e); return
    p.kind = 'NONE'; bpy.ops.klyv.cut(); P = klyv.part_objects(o); n = len(P)
    vol = sum(core.volume(x.data) for x in P) / core.volume(o.data) if P else 1
    ok = n == want and all(x['klyv_ok'] for x in P); p.kind = 'PEG'; bpy.ops.klyv.cut(); P = klyv.part_objects(o)
    ok &= len(P) == want and all(x['klyv_ok'] for x in P); bad += not ok
    print('##', 'OK ' if ok else 'FEL', name, n, 'vol %.4f' % vol, [tuple(round(d) for d in x.dimensions) for x in P], p.report.replace('\n', ' / '), f'{time.time()-t:.1f}s')


def ring(n): return [2 * math.pi * i / n for i in range(n)]


for fused in (False, True):
    k = 'fused' if fused else 'shells'
    o, _ = busts.make(busts.plain, fused); test(f'neck 4 clicks {k}', o, drawn(o, (0, 0, 115), (0, 0, 1), ring(4)))
    o, _ = busts.make(busts.plain, fused); test(f'neck 3 clicks {k}', o, drawn(o, (0, 0, 115), (0, 0, 1), ring(3)))
    o, _ = busts.make(busts.plain, fused); test(f'neck wavy {k}', o, drawn(o, (0, 0, 113), (0, 0, 1), ring(60), 8))
    o, _ = busts.make(busts.plain, fused); test(f'neck shaky {k}', o, drawn(o, (0, 0, 115), (0, 0, 1), ring(90), 3, 2, .8))
    o, _ = busts.make(busts.plain, fused); test(f'chest slanted {k}', o, drawn(o, (0, 0, 80), (.4, .2, 1), ring(12), 4))
    o, _ = busts.make(busts.plain, fused); a = ring(40); test(f'half drawn, rest clicked {k}', o, drawn(o, (0, 0, 115), (0, 0, 1), a[:20] + a[27:28] + a[34:35], 4))
    o, _ = busts.make(busts.plain, fused); y = o.ray_cast((0, -500, 142), (0, 1, 0))[1]     # around the nose, on the face
    pts = []
    for a in ring(10):
        h = o.ray_cast((6 * math.cos(a), -500, 140 + 7 * math.sin(a)), (0, 1, 0)); pts.append((h[1], h[2]))
    test(f'nose {k}', o, pts)
bpy.ops.wm.read_factory_settings(use_empty=True)
o, _ = poses.make('A', 0, 1, 1); J = Vector((36, 2, 116)); S = Vector((14, 0, 134))
test('upper arm', o, drawn(o, (J + S) / 2, J - S, ring(5), out_from=True))
bpy.ops.wm.read_factory_settings(use_empty=True); o, _ = poses.make('A', 0, 1, 1); f = drawn(o, (J + S) / 2, J - S, ring(8), out_from=True); test('crossed', o, [f[i] for i in (0, 4, 1, 5, 2, 6, 3, 7)], 0)
print('fel', bad); sys.exit(bool(bad))
