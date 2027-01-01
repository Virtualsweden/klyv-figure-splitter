# SPDX-License-Identifier: GPL-3.0-or-later
"""Find natural places to cut: short loops around the body that part off much surface."""
import heapq
import math
import random

import bpy
import numpy as np
from mathutils import Vector

from .lang import t as tr
from .core import KlyvError, labels, mesh_arrays


SIGN = 1      # outline direction of solid sections, given faces that point outwards


def fingerprint(obj, depsgraph):
    """Changes as soon as the shape does, also through sculpting or a modifier."""
    me = obj.evaluated_get(depsgraph).data
    co = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", co)
    return obj.name, len(co), hash(co.tobytes()), tuple(x for r in obj.matrix_world for x in r)


def proxy(obj, depsgraph, faces=9000):
    """Light, fused, watertight stand-in for the model, in world space."""
    me = bpy.data.meshes.new_from_object(obj.evaluated_get(depsgraph), depsgraph=depsgraph)
    me.transform(obj.matrix_world)
    v = mesh_arrays(me)[0]
    if not len(v):
        raise KlyvError(tr("The object has no faces"))
    tmp = bpy.data.objects.new("klyv_proxy", me)
    bpy.context.scene.collection.objects.link(tmp)
    try:
        m = tmp.modifiers.new("r", 'REMESH')
        m.mode = 'VOXEL'
        m.voxel_size = float(np.linalg.norm(np.ptp(v, axis=0))) / 170
        t = tmp.modifiers.new("t", 'TRIANGULATE')
        d = tmp.modifiers.new("d", 'DECIMATE')
        dg = bpy.context.evaluated_depsgraph_get()
        dg.update()
        d.show_viewport = False
        dg = bpy.context.evaluated_depsgraph_get()
        dg.update()
        n = len(tmp.evaluated_get(dg).data.polygons)
        d.show_viewport = True
        d.ratio = min(1.0, faces / max(n, 1))
        dg.update()
        out = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg), depsgraph=dg)
    finally:
        bpy.data.objects.remove(tmp)
        bpy.data.meshes.remove(me)
    v, t, e, _u = mesh_arrays(out)
    bpy.data.meshes.remove(out)
    if len(t) < 50:
        raise KlyvError(tr("The model is too thin to analyse"))
    lab = labels(len(v), e)
    ids, cnt = np.unique(lab, return_counts=True)
    keep = lab == ids[cnt.argmax()]
    idx = np.cumsum(keep) - 1
    return v[keep], idx[t[keep[t[:, 0]]]], idx[e[keep[e[:, 0]]]]


def geodesic(v, nbr, src):
    d = [math.inf] * len(v)
    d[src] = 0.0
    q = [(0.0, src)]
    while q:
        a, i = heapq.heappop(q)
        if a > d[i]:
            continue
        for j, w in nbr[i]:
            b = a + w
            if b < d[j]:
                d[j] = b
                heapq.heappush(q, (b, j))
    d = np.array(d)
    d[~np.isfinite(d)] = 0
    return d


def contours(v, t, f):
    """Closed curves where f crosses 0. Each: length, centre, normal, radius, a crossing edge."""
    pos = f > 0
    s = pos[t].sum(1)
    tri = t[(s == 1) | (s == 2)]
    if not len(tri):
        return []
    # rotate so that corner 0 is alone on its side
    p = pos[tri]
    lone_pos = p.sum(1) == 1
    lone = np.where(lone_pos[:, None], p, ~p).argmax(1)
    r = np.arange(len(tri))
    a, b, c = tri[r, lone], tri[r, (lone + 1) % 3], tri[r, (lone + 2) % 3]

    def cross(i, j):
        w = f[i] / (f[i] - f[j])
        return v[i] + (v[j] - v[i]) * w[:, None]
    p0, p1 = cross(a, b), cross(a, c)
    p0, p1 = np.where(lone_pos[:, None], p0, p1), np.where(lone_pos[:, None], p1, p0)
    n = len(v)
    e0 = np.minimum(a, b) * n + np.maximum(a, b)
    e1 = np.minimum(a, c) * n + np.maximum(a, c)
    keys, inv = np.unique(np.concatenate([e0, e1]), return_inverse=True)
    i0, i1 = inv[:len(e0)], inv[len(e0):]
    lab = labels(len(keys), np.stack([i0, i1], 1))[i0]
    out = []
    for g in np.unique(lab):
        m = lab == g
        q0, q1 = p0[m], p1[m]
        seg = np.linalg.norm(q1 - q0, axis=1)
        L = seg.sum()
        if m.sum() < 5 or L <= 0:
            continue
        mid = ((q0 + q1) * .5 * seg[:, None]).sum(0) / L
        ar = np.cross(q0 - mid, q1 - mid).sum(0) / 2
        A = np.linalg.norm(ar)
        if A <= 0:
            continue
        nn = ar / A
        rel = q0 - mid
        rel = rel - (rel @ nn)[:, None] * nn
        k = np.nonzero(m)[0][0]
        out.append(dict(L=L, c=mid, n=nn, A=A, R=float(np.linalg.norm(rel, axis=1).max()),
                        edge=(int(a[k]), int(b[k])), edges=(a[m], b[m], c[m])))
    return out


_cache = {}


def slide(obj, depsgraph, co, no, radius, step):
    """Move a cut along the limb it sits on. Returns (centre, normal, radius) or None."""
    key = fingerprint(obj, depsgraph)
    if _cache.get("key") != key:
        _cache.update(key=key, mesh=proxy(obj, depsgraph))
    v, t, _e = _cache["mesh"]
    c, n, R = np.array(co, float), np.array(no, float), radius / 1.18
    k = section(v, t, c, n, R, .4, 2.2)
    if k is None:
        return None
    c, R = k["c"], k["R"]
    way, left = math.copysign(1, step), abs(step)
    while left > 1e-9:
        d = min(left, R * .4)
        left -= d
        k = section(v, t, c + n * way * d, n, R, .5, 1.7)
        if k is None:
            return None
        along = (k["c"] - c) * way           # turn with the limb
        m = n + along / (np.linalg.norm(along) or 1) * .5
        m /= np.linalg.norm(m)
        k = section(v, t, k["c"], m, R, .5, 1.7) or k
        c, n, R = k["c"], k["n"] * SIGN, k["R"]
    return Vector(c), Vector(n), R * 1.18


def section(v, t, c, n, R, small=.55, large=1.5):
    """The plane section nearest to c, if it is a tidy one of about the expected size."""
    best = None
    for k in contours(v, t, (v - c) @ n + 1e-9):
        d = np.linalg.norm(k["c"] - c)
        # material must be inside the outline (not a gap between shells), and of similar size
        if SIGN * (k["n"] @ n) > .5 and R * small < k["R"] < R * large and d < R * .6 and (best is None or d < best[0]):
            best = (d, k)
    return best[1] if best else None


def suggest(obj, depsgraph, parts):
    """Up to parts-1 cuts, best first: dicts with co, no, radius, score."""
    v, t, e = proxy(obj, depsgraph)
    N = len(v)
    el = np.linalg.norm(v[e[:, 0]] - v[e[:, 1]], axis=1)
    nbr = [[] for _ in range(N)]
    for (i, j), w in zip(e.tolist(), el.tolist()):
        nbr[i].append((j, w))
        nbr[j].append((i, w))
    ta = np.linalg.norm(np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]]), axis=1) / 2
    va = np.bincount(t.ravel(), np.repeat(ta / 3, 3), N)
    total = va.sum()

    s0 = int(np.linalg.norm(v - v.mean(0), axis=1).argmax())
    d0 = geodesic(v, nbr, s0)
    s1 = int(d0.argmax())
    d1 = geodesic(v, nbr, s1)
    s2 = int(np.minimum(d0, d1).argmax())
    cand = []
    for d in (d0, d1, geodesic(v, nbr, s2)):
        for _ in range(6):                      # smooth away the zigzag of edge paths
            acc = np.bincount(e[:, 0], d[e[:, 1]], N) + np.bincount(e[:, 1], d[e[:, 0]], N)
            deg = np.bincount(e.ravel(), minlength=N)
            d = .5 * d + .5 * acc / np.maximum(deg, 1)
        for lv in np.linspace(d.min(), d.max(), 90)[1:-1]:
            f = d - lv + 1e-9
            up = f > 0
            same = e[up[e[:, 0]] == up[e[:, 1]]]
            lab = labels(N, same)
            cs = contours(v, t, f)
            links = [(int(lab[k["edge"][0]]), int(lab[k["edge"][1]])) for k in cs]
            for i, k in enumerate(cs):
                if k["A"] < k["L"] ** 2 * .02:
                    continue
                seen, stack = {links[i][0]}, [links[i][0]]
                while stack:
                    x = stack.pop()
                    for m, (a, b) in enumerate(links):
                        if m != i and x in (a, b):
                            y = b if x == a else a
                            if y not in seen:
                                seen.add(y)
                                stack.append(y)
                if links[i][1] in seen:         # a handle: this loop alone parts nothing
                    continue
                side = np.isin(lab, list(seen))
                a = va[side].sum()
                if min(a, total - a) < total * .012:
                    continue
                q = section(v, t, k["c"], k["n"], k["R"])
                if q is None or q["L"] > k["L"] * 1.6:
                    continue
                q["side"] = side
                q["touch"] = np.unique(np.concatenate(k["edges"]))
                cand.append(q)
    if not cand:
        return []
    side = np.array([c["side"] for c in cand])
    L2 = np.array([c["L"] for c in cand]) ** 2
    pieces = [np.ones(N, bool)]
    out = []
    while len(out) < parts - 1:
        best = None
        for pi, pc in enumerate(pieces):
            w = va * pc
            a = side @ w
            sc = np.minimum(a, w.sum() - a) / L2
            sc[np.minimum(a, w.sum() - a) < total * .012] = 0
            for i in np.argsort(-sc)[:60]:
                if sc[i] <= 0 or (best and sc[i] <= best[0]):
                    break
                if pc[cand[i]["touch"]].mean() > .9:
                    best = (sc[i], i, pi)
                    break
        if best is None or best[0] < .12:
            break
        sc, i, pi = best
        pc = pieces.pop(pi)
        pieces += [pc & side[i], pc & ~side[i]]
        k = _refine(v, t, cand[i])
        # which way along the normal does the bigger part of the model lie?
        tv = cand[i]["touch"]
        plus = side[i][tv[(v[tv] - k["c"]) @ k["n"] > 0]].mean() > .5
        a = va[side[i]].sum()
        k["body"] = 1 if (a > total / 2) == bool(plus) else -1
        out.append((sc, k))
    return [dict(co=Vector(k["c"]), no=Vector(k["n"]), radius=k["R"] * 1.18, score=float(s), body=k["body"])
            for s, k in out]


def _refine(v, t, k):
    """Tilt and slide the plane a little towards the shortest section."""
    rnd = random.Random(1)
    best = section(v, t, k["c"], k["n"], k["R"]) or k
    c0, R = k["c"], k["R"]
    amp = .25
    for _ in range(70):
        n = best["n"] + np.array([rnd.gauss(0, amp) for _ in range(3)])
        n /= np.linalg.norm(n)
        c = best["c"] + n * rnd.gauss(0, amp) * R * .5
        if np.linalg.norm(c - c0) > R * .5 or n @ k["n"] < .75:
            continue
        q = section(v, t, c, n, R)
        if q and q["L"] < best["L"] * .998:
            best = q
        else:
            amp *= .97
    return best
