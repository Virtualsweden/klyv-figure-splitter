# SPDX-License-Identifier: GPL-3.0-or-later
"""Cuts along a closed line drawn on the surface, from as many directions as needed."""
import math

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from .lang import t as tr
from .core import KlyvError, _area2, _contains, basis, mesh_arrays, triangulate

CROSSED = "The line crosses itself, draw it again"


def surface(obj, depsgraph):
    """Search tree of the model in world space."""
    me = bpy.data.meshes.new_from_object(obj.evaluated_get(depsgraph), depsgraph=depsgraph)
    me.transform(obj.matrix_world)
    v, t = mesh_arrays(me)[:2]
    bpy.data.meshes.remove(me)
    return BVHTree.FromPolygons(v.tolist(), t.tolist(), all_triangles=True)


def bridge(tree, a, b, mid, step, depth=0):
    """Points on the surface between two drawn ones, following it around corners."""
    (p, n), (q, m) = a, b
    if (q - p).length <= step or depth > 7:
        return []
    c, way = (p + q) / 2, (n + m) / 2
    out = c - mid
    # seen from opposite sides the normals cancel out: then away from the middle is outward
    way = way + (out.normalized() if out.length > 1e-9 else Vector()) * (1 - min(way.length, 1))
    chord = (q - p).normalized()
    way = way - chord * way.dot(chord)
    if way.length < 1e-6:
        return []
    way.normalize()
    reach = (q - p).length * 1.5
    found = None
    co, no, _i, _d = tree.ray_cast(c, way, reach)
    if co is not None and no.dot(way) > 0:       # inside the model: out to the skin
        found = co, no
    else:
        co, no, _i, _d = tree.ray_cast(c, -way, reach)
        if co is not None and no.dot(way) > 0:   # over a hollow: down to it
            found = co, no
    if found is None:
        found = c, way
    return bridge(tree, a, found, mid, step, depth + 1) + [found] + bridge(tree, found, b, mid, step, depth + 1)


def trace(tree, pts, size):
    """Even, smooth, closed line on the surface through drawn (point, normal) pairs."""
    keep = [pts[0]]
    for p in pts[1:]:
        if (p[0] - keep[-1][0]).length > size * 1e-3:
            keep.append(p)
    if len(keep) > 1 and (keep[0][0] - keep[-1][0]).length < size * 1e-3:
        keep.pop()
    if len(keep) < 3:
        return None
    mid = sum((p for p, _n in keep), Vector()) / len(keep)
    step = max(sum((keep[i][0] - keep[i - 1][0]).length for i in range(len(keep))) / 60, size * 2e-3)
    full = []
    for i, p in enumerate(keep):
        full += [p] + bridge(tree, p, keep[(i + 1) % len(keep)], mid, step)
    p = np.array([q[0][:] for q in full])
    p = np.vstack([p, p[:1]])
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
    if s[-1] < size * 5e-3:
        return None
    n = int(min(160, max(48, s[-1] / (size * .006))))
    at = np.linspace(0, s[-1], n, endpoint=False)
    p = np.stack([np.interp(at, s, p[:, k]) for k in range(3)], 1)
    for _ in range(2):                           # smooth, then back onto the skin
        for _k in range(4):
            p = p * .5 + (np.roll(p, 1, 0) + np.roll(p, -1, 0)) * .25
        for i in range(n):
            co, _no, _i, _d = tree.find_nearest(Vector(p[i]), s[-1] / n * 3)
            if co is not None:
                p[i] = co[:]
    return p


def skin(loop, exact=False):
    """Smooth surface stretched over a closed line, like a soap film. The first vertices are
    the line itself. Returns (vertices, triangles). exact: the line follows the mesh step by
    step and may fold a little when seen from above, so it is laid out along a smoother one."""
    p = np.asarray(loop, float)
    n = len(p)
    c = p.mean(0)
    normal = np.cross(p - c, np.roll(p, -1, 0) - c).sum(0)
    ln = np.linalg.norm(normal)
    length = np.linalg.norm(p - np.roll(p, 1, 0), axis=1).sum()
    if ln < length ** 2 * 1e-3:
        raise KlyvError(tr(CROSSED))
    u, w, z = (np.array(x) for x in basis(Vector(normal / ln)))
    flat = np.stack([(p - c) @ u, (p - c) @ w], 1)
    if exact:
        at = np.cumsum(np.linalg.norm(p - np.roll(p, 1, 0), axis=1)) / length * 2 * math.pi
        last = np.stack([np.cos(at), np.sin(at)], 1) * length / 2 / math.pi      # a circle always works
        for rounds in (3, 12, 50, 200, None):
            if rounds is None:
                flat = last if _area2(flat) > 0 else last * (1, -1)
            else:
                for _ in range(rounds):
                    flat = flat * .5 + (np.roll(flat, 1, 0) + np.roll(flat, -1, 0)) * .25
            try:
                xy, t, inner = _layout(flat, length)
            except KlyvError:
                if rounds is None:
                    raise
                continue
            break
        # a side between two points of the line may already be an edge of the model: give it a middle
        half = {(int(x), int(y)): k for k, f in enumerate(t) for x, y in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0]))}
        mids = {}
        for x, y in half:
            if x < y < n and y - x not in (1, n - 1):
                mids[x, y] = mids[y, x] = n + inner + len(mids) // 2
        out = []
        for f in t.tolist():
            ring = []
            for x, y in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
                ring += [x] + ([mids[x, y]] if (x, y) in mids else [])
            first = next((k for k, x in enumerate(ring) if x >= n + inner), 0)      # fan from a middle
            ring = ring[first:] + ring[:first]
            out += [(ring[0], ring[k], ring[k + 1]) for k in range(1, len(ring) - 1)]
        t = np.array(out)
        q = np.vstack([p, np.zeros((inner + len(mids) // 2, 3))])
        _relax(q, t, n)
        return q, t
    xy, t, inner = _layout(flat, length)
    h = np.concatenate([(p - c) @ z, np.zeros(inner)])
    _relax(h, t, n)
    return c + xy[:, :1] * u + xy[:, 1:] * w + h[:, None] * z, t


def _layout(flat, length):
    """Triangles filling a closed 2D line, with even points inside: (points, triangles, how many inside)."""
    n = len(flat)
    segs = [(i, (i + 1) % n) for i in range(n)]
    if _area2(flat) < 0:
        segs = [(b, a) for a, b in segs]
    gap = max(length / n * 1.3, float(np.ptp(flat, axis=0).max()) / 34)
    lo, hi = flat.min(0), flat.max(0)
    grid = [np.array((x + (gap / 2 if j % 2 else 0), y)) for j, y in enumerate(np.arange(lo[1], hi[1], gap * .87))
            for x in np.arange(lo[0], hi[0], gap)]
    a, b = flat, np.roll(flat, -1, 0)
    d = b - a

    def clear(q):
        t = np.clip(((q - a) * d).sum(1) / np.maximum((d * d).sum(1), 1e-30), 0, 1)
        return np.linalg.norm(a + d * t[:, None] - q, axis=1).min() > gap * .6
    inner = [q for q in grid if _contains(flat, q) and clear(q)]
    xy = np.vstack([flat] + ([np.array(inner)] if inner else []))
    tris = triangulate(xy, segs)
    if tris is None:
        raise KlyvError(tr(CROSSED))
    t = np.array(tris)
    return xy, t, len(inner)


def _relax(h, t, n):
    """Set everything after the first n rows to the mean of its neighbours."""
    N = len(h)
    if N == n:
        return
    A = np.zeros((N, N))
    for i, j in ((0, 1), (1, 2), (2, 0)):
        A[t[:, i], t[:, j]] = A[t[:, j], t[:, i]] = 1
    L = np.diag(A.sum(1)) - A
    used = np.arange(n, N)[A[n:].sum(1) > 0]
    h[used] = np.linalg.solve(L[np.ix_(used, used)], A[np.ix_(used, np.arange(n))] @ h[:n])


def blade(v, t, n, margin, thick):
    """Closed, very thin solid around a skin, reaching a margin outside the drawn line."""
    fn = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]])
    vn = np.zeros_like(v)
    for k in range(3):
        np.add.at(vn, t[:, k], fn)
    vn /= np.maximum(np.linalg.norm(vn, axis=1), 1e-30)[:, None]
    p = v[:n]
    along = np.roll(p, -1, 0) - np.roll(p, 1, 0)
    out = np.cross(along, vn[:n])
    out /= np.maximum(np.linalg.norm(out, axis=1), 1e-30)[:, None]
    if ((p - p.mean(0)) * out).sum() < 0:
        out = -out
    for _ in range(3):
        out = out * .5 + (np.roll(out, 1, 0) + np.roll(out, -1, 0)) * .25
    N = len(v)
    allv = np.vstack([v, p + out * margin])
    alln = np.vstack([vn, vn[:n]])
    edges = {(int(a), int(b)) for f in t for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0]))}
    rim = [(a, b) for a, b in edges if (b, a) not in edges]
    top = t.tolist()
    for a, b in rim:                             # a and b are both on the drawn line
        top += [(b, a, N + a), (b, N + a, N + b)]
    M = len(allv)
    faces = [tuple(f) for f in top] + [(c + M, b + M, a + M) for a, b, c in top]
    for a, b in rim:
        a, b = N + a, N + b
        faces += [(b, a, a + M), (b, a + M, b + M)]
    me = bpy.data.meshes.new("klyv_blade")
    me.from_pydata(np.vstack([allv + alln * thick / 2, allv - alln * thick / 2]).tolist(), [], faces)
    me.update()
    return me
