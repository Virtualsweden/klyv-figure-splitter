import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.environ.get('KLYV_SRC', os.path.dirname(HERE)), HERE]
import time, bpy, klyv; from klyv import core; from busts import *; klyv.register()
bad = 0; EN = dict(huvud='head', kropp='body', sockel='base')
for f in [f for f in ALL if f.__name__ in sys.argv[1:] or len(sys.argv) < 2]:   # name some to run only those
    for fused, scale in ((False, 1), (True, 1), (True, .005)):
        o, pin = make(f, fused, scale); C = bpy.context; p = C.scene.klyv; bpy.ops.klyv.use_active(); t = time.time()
        try: bpy.ops.klyv.bust()
        except RuntimeError as e: print(e)
        t = time.time() - t; cuts = {c['klyv_part']: c for c in klyv.cut_objects(C, o)}
        z = {k: c.matrix_world.translation.z for k, c in cuts.items()}; H = o.dimensions.z
        want = 2 if pin else 1; p.kind = 'NONE'; bpy.ops.klyv.cut(); P = klyv.part_objects(o)
        dg = C.evaluated_depsgraph_get(); bm, _ = core.load(o, dg); whole = core.bm_to_mesh(bm); v = core.volume(whole)
        ok = len(cuts) == want and len(P) == want + 1 and all(x['klyv_ok'] for x in P) and abs(sum(core.volume(x.data) for x in P) / v - 1) < 1e-3
        def span(x): return x['klyv_home'][2] - x.dimensions.z / 2, x['klyv_home'][2] + x.dimensions.z / 2
        S = {EN.get(x.name.split()[-1], x.name.split()[-1]): span(x) for x in P}; e = .03 * H
        nz = max(z.values()); ok &= S['head'][0] > nz - .1 * H and S['head'][1] > .97 * H and S['body'][1] < nz + .1 * H
        if pin: ok &= S['base'][0] < e and abs(S['base'][1] - pin) < e and S['body'][0] > min(z.values()) - .2 * H
        if pin: ok &= len(cuts) == 2 and abs(min(z.values()) - pin) < .02 * H
        p.kind = 'PEG'; bpy.ops.klyv.cut(); P = klyv.part_objects(o); ok &= len(P) == want + 1 and all(x['klyv_ok'] for x in P)
        bad += not ok
        print('##', 'OK ' if ok else 'FEL', f.__name__, 'fused' if fused else 'shells', scale, 'pin', pin, {k: round(x / scale, 1) for k, x in z.items()},
              [x.name for x in P], [tuple(round(d / scale) for d in x.dimensions) for x in P], p.report.replace('\n', ' / '), f'{t:.1f}s')
print('fel', bad); sys.exit(bool(bad))
