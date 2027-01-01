# SPDX-License-Identifier: GPL-3.0-or-later
"""Geometry for Klyv: cutting, capping, separating and joining. No UI code here."""
import math
import random

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import delaunay_2d_cdt

MAIN = "klyv_main"

from .lang import t as tr


class KlyvError(Exception):
    pass


# ---------------------------------------------------------------- mesh helpers

def mesh_arrays(me):
    """Vertices, triangles, edges and the number of faces on every edge."""
    v = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", v)
    me.calc_loop_triangles()
    t = np.empty(len(me.loop_triangles) * 3, np.int32)
    me.loop_triangles.foreach_get("vertices", t)
    e = np.empty(len(me.edges) * 2, np.int32)
    me.edges.foreach_get("vertices", e)
    le = np.empty(len(me.loops), np.int32)
    me.loops.foreach_get("edge_index", le)
    use = np.bincount(le, minlength=len(me.edges)) if len(le) else np.zeros(len(me.edges), int)
    return v.reshape(-1, 3).astype(np.float64), t.reshape(-1, 3), e.reshape(-1, 2), use


def is_closed(me):
    if not len(me.polygons):
        return False
    return bool((mesh_arrays(me)[3] == 2).all())


def volume(me):
    v, t, _e, _u = mesh_arrays(me)
    if not len(t):
        return 0.0
    v = v - v.mean(0)
    a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
    return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0)


def labels(n, edges):
    """Connected components: the smallest vertex index in each component."""
    lab = np.arange(n)
    if not len(edges):
        return lab
    a, b = edges[:, 0], edges[:, 1]
    while True:
        la, lb = lab[a], lab[b]
        m = la != lb
        if not m.any():
            return lab
        a, b, la, lb = a[m], b[m], la[m], lb[m]
        lab[np.maximum(la, lb)] = np.minimum(la, lb)
        while True:
            nxt = lab[lab]
            if (nxt == lab).all():
                break
            lab = nxt


def bm_to_mesh(bm, name="klyv_tmp"):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    return me


class Solid:
    """Search tree of a mesh that also knows its separate closed shells."""

    def __init__(self, v, t, e):
        self.tree = BVHTree.FromPolygons(v.tolist(), t.tolist(), all_triangles=True)
        self.find_nearest, self.ray_cast = self.tree.find_nearest, self.tree.ray_cast
        self.shells = None
        lab = labels(len(v), e)
        ids = np.unique(lab)
        if len(ids) > 1:
            self.shells = []
            tl = lab[t[:, 0]]
            order = np.argsort(tl, kind="stable")
            cut = np.nonzero(np.diff(tl[order]))[0] + 1
            for grp in np.split(order, cut):
                if len(grp):
                    q = v[t[grp]].reshape(-1, 3)
                    self.shells.append((q.min(0), q.max(0), t[grp], v, [None]))

    def overlap(self, other):
        return self.tree.overlap(other.tree)

    def around(self, p):
        """Trees of the shells whose bounds hold the point; walls that touch stay apart."""
        if self.shells is None:
            return [self.tree]
        out, q = [], np.array(p)
        for lo, hi, t, v, box in self.shells:
            if (q >= lo).all() and (q <= hi).all():
                if box[0] is None:
                    used, inv = np.unique(t, return_inverse=True)
                    box[0] = BVHTree.FromPolygons(v[used].tolist(), inv.reshape(-1, 3).tolist(),
                                                  all_triangles=True)
                out.append(box[0])
        return out


def bvh_of(me):
    v, t, e, _u = mesh_arrays(me)
    return Solid(v, t, e)


def bvh_tris(tris):
    n = len(tris)
    return BVHTree.FromPolygons(np.asarray(tris).reshape(-1, 3).tolist(),
                                np.arange(n * 3).reshape(-1, 3).tolist(), all_triangles=True)


_DIRS = [Vector(d).normalized() for d in ((.31, .83, .47), (-.71, .22, .67), (.13, -.52, -.84))]


def inside(solid, p):
    """Inside the solid, also where several closed shells overlap or one is a cavity."""
    trees, votes = solid.around(p), 0
    for d in _DIRS if trees else ():
        wind = 0
        for tree in trees:
            q = p
            for _ in range(200):
                co, no, _i, dist = tree.ray_cast(q, d)
                if dist is None:
                    break
                wind += 1 if no.dot(d) > 0 else -1
                q = co + d * max(1e-6 * max(abs(x) for x in co), 1e-9)
        votes += wind > 0
        if votes == 2:
            return True
    return False


def outer_bvh(me, joints, size):
    """Tree of the visible surface. Walls hidden inside another shell, such as the inner
    end of a sleeve, are left out near the cuts so that they do not push pegs away."""
    v, t, e, _u = mesh_arrays(me)
    full = Solid(v, t, e)
    if full.shells is None:
        return full, full
    a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
    mid = (a + b + c) / 3
    n = np.cross(b - a, c - a)
    ln = np.linalg.norm(n, axis=1)
    near = np.zeros(len(t), bool)
    for j in joints:
        if not j["planar"]:
            near[:] = True
            break
        q = np.asarray(j["tris"]).reshape(-1, 3)
        lo, hi = q.min(0), q.max(0)
        r = np.linalg.norm(hi - lo) / 2
        near |= (np.maximum(a, np.maximum(b, c)) >= lo - r).all(1) & \
                (np.minimum(a, np.minimum(b, c)) <= hi + r).all(1)
    near &= ln > 0
    keep = np.ones(len(t), bool)
    for i in np.nonzero(near)[0].tolist():
        if inside(full, Vector(mid[i] + n[i] / ln[i] * size * 2e-5)):
            keep[i] = False
    return full, BVHTree.FromPolygons(v.tolist(), t[keep].tolist(), all_triangles=True)


def basis(n):
    n = n.normalized()
    u = n.orthogonal().normalized()
    return u, n.cross(u), n


def load(obj, depsgraph):
    """World space bmesh of an object with modifiers applied, repaired if it leaks."""
    ev = obj.evaluated_get(depsgraph)
    me = bpy.data.meshes.new_from_object(ev, depsgraph=depsgraph)
    bm = bmesh.new()
    bm.from_mesh(me)
    bpy.data.meshes.remove(me)
    bm.transform(obj.matrix_world)
    if obj.matrix_world.determinant() < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    if not bm.faces:
        bm.free()
        raise KlyvError(tr("The object has no faces"))
    notes = []
    size = bm_size(bm)
    loose = [v for v in bm.verts if not v.link_faces]
    if loose:
        bmesh.ops.delete(bm, geom=loose, context='VERTS')
    if any(not e.is_manifold for e in bm.edges):
        bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=size * 1e-6)
        wire = [e for e in bm.edges if not e.link_faces]
        if wire:
            bmesh.ops.delete(bm, geom=wire, context='EDGES')
        holes = [e for e in bm.edges if e.is_boundary]
        if holes:
            bmesh.ops.holes_fill(bm, edges=holes, sides=0)
            notes.append(tr("The model had holes that were repaired"))
        if any(not e.is_manifold for e in bm.edges):
            notes.append(tr("The model is not fully watertight, check the parts"))
    if any(len(e.link_faces) == 2 and not e.is_contiguous for e in bm.edges):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        notes.append(tr("The normals were corrected"))
    return bm, notes


def bm_size(bm):
    c = np.array([v.co[:] for v in bm.verts])
    return float(np.linalg.norm(c.max(0) - c.min(0))) or 1.0


# ------------------------------------------------------------------- capping

def triangulate(pts, segs):
    """Triangles filling the region to the left of the directed segments, or None."""
    p = np.asarray(pts, float)
    p = (p - p.mean(0)) / (np.ptp(p, axis=0).max() or 1.0)
    vs, _e, fs, ov, _oe, _of = delaunay_2d_cdt([Vector(q) for q in p.tolist()], segs, [], 0, 0.0)
    if len(vs) != len(pts) or any(len(o) != 1 for o in ov):
        return None
    back = [o[0] for o in ov]
    tris, half = [], {}
    for f in fs:
        a, b, c = (back[i] for i in f)
        pa, pb, pc = p[a], p[b], p[c]
        if (pb[0]-pa[0])*(pc[1]-pa[1]) - (pb[1]-pa[1])*(pc[0]-pa[0]) < 0:
            b, c = c, b
        k = len(tris)
        tris.append((a, b, c))
        half[(a, b)] = half[(b, c)] = half[(c, a)] = k
    seg = set(segs)
    stack = [half[s] for s in seg if s in half]
    if len(stack) != len(seg):
        return None
    keep = set(stack)
    while stack:
        a, b, c = tris[stack.pop()]
        for s in ((a, b), (b, c), (c, a)):
            if s in seg:
                continue
            if (s[1], s[0]) in seg:
                return None
            k = half.get((s[1], s[0]))
            if k is None:
                return None
            if k not in keep:
                keep.add(k)
                stack.append(k)
    return [tris[k] for k in keep]


def _ear_clip(flat, sizes, segs):
    """Second try for outlines that touch or cross themselves; None if edges are left open."""
    from mathutils.geometry import tessellate_polygon
    loops, k = [], 0
    for n in sizes:
        loops.append([Vector((*q, 0)) for q in flat[k:k + n].tolist()])
        k += n
    tris = []
    for a, b, c in tessellate_polygon(loops):
        pa, pb, pc = flat[a], flat[b], flat[c]
        if (pb[0]-pa[0])*(pc[1]-pa[1]) - (pb[1]-pa[1])*(pc[0]-pa[0]) < 0:
            b, c = c, b
        tris.append((a, b, c))
    half = {}
    for a, b, c in tris:
        for h in ((a, b), (b, c), (c, a)):
            if h in half:
                return None
            half[h] = 1
    seg = set(segs)
    if any(s not in half for s in seg) or any(
            (b, a) not in half and (a, b) not in seg for a, b in half) or any((b, a) in half for a, b in seg):
        return None
    return tris


def _area2(p):
    x, y = p[:, 0], p[:, 1]
    return float((x * np.roll(y, -1) - np.roll(x, -1) * y).sum() / 2)


def _contains(poly, q):
    x, y = poly[:, 0], poly[:, 1]
    x2, y2 = np.roll(x, -1), np.roll(y, -1)
    m = (y > q[1]) != (y2 > q[1])
    if not m.any():
        return False
    xi = x[m] + (q[1] - y[m]) * (x2[m] - x[m]) / (y2[m] - y[m])
    return bool((xi > q[0]).sum() % 2)


def _tri2(flat, tri, mids):
    a, b, c = (mids[i] if i in mids else flat[i] for i in tri)
    return (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])


def plane_cut(bm, co, no, local, size):
    """Cut a closed bmesh with a plane, in place, and cap both sides.

    local: None for an endless plane, or a matrix from world to the unit disc. Then
    only sections that lie wholly inside the disc are cut.
    Returns (triangles of the cut surface, notes); triangles is None if nothing was cut.
    """
    no = no.normalized()
    bm.verts.ensure_lookup_table()
    c = np.array([v.co[:] for v in bm.verts])
    d = c @ np.array(no) - co.dot(no)
    if d.max() <= 0 or d.min() >= 0:
        return None, []
    # Step off vertices that lie exactly in the plane; they give degenerate sections.
    eps, shift = size * 1e-6, 0.0
    for k in range(40):
        s = size * 7e-6 * ((k + 1) // 2) * (1 if k % 2 else -1)
        if np.abs(d - s).min() > eps:
            shift = s
            break
    co = co + no * shift

    res = bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
                                 dist=eps * .5, plane_co=co, plane_no=no)
    out = {}
    for e in res["geom_cut"]:
        if not isinstance(e, bmesh.types.BMEdge) or len(e.link_loops) != 2:
            continue
        la, lb = e.link_loops
        sa = max(((v.co - co).dot(no) for v in la.face.verts), key=abs)
        sb = max(((v.co - co).dot(no) for v in lb.face.verts), key=abs)
        if sa * sb >= 0:
            continue
        if sa < 0:
            la, lb = lb, la
        out.setdefault(la.vert, []).append((la, lb))

    loops, broken = [], 0
    while out:
        start = next(iter(out))
        v, chain = start, []
        while v in out:
            la, lb = out[v].pop()
            if not out[v]:
                del out[v]
            chain.append((la, lb))
            v = la.link_loop_next.vert
            if v is start:
                break
        if v is start and len(chain) > 2:
            loops.append(chain)
        else:
            broken += 1
    notes = [tr("A cut passed through a leaking area")] if broken else []

    if local is not None:
        def within(chain):
            q = [local @ la.vert.co for la, _ in chain]
            return all(a.x * a.x + a.y * a.y <= 1.0 for a in q)
        def nearly(chain):
            # ragged outlines may poke out a little, as long as the disc sits on the section
            q = np.array([(local @ la.vert.co)[:2] for la, _ in chain])
            mid = (q.min(0) + q.max(0)) / 2
            return np.linalg.norm(mid) < .6 and np.linalg.norm(q, axis=1).max() < 1.7
        whole = [ch for ch in loops if within(ch)]
        rough = [ch for ch in loops if nearly(ch)]
        big = max(map(len, whole), default=0)
        loops = whole + [ch for ch in rough if ch not in whole] if rough and (
            not whole or max(map(len, rough)) > 3 * big) else whole
    if not loops:
        return None, notes

    # The cap of the + side faces -no. Its outline runs against the faces around it.
    u, w, _ = basis(-no)
    polys = []
    for ch in loops:
        pts = [la.vert.co.copy() for la, _ in reversed(ch)]
        polys.append((list(reversed(ch)), pts, np.array([(p.dot(u), p.dot(w)) for p in pts])))
    outer = [p for p in polys if _area2(p[2]) > 0]
    holes = [p for p in polys if _area2(p[2]) <= 0]
    regions = [[o] for o in outer]
    for h in holes:
        host = [r for r in regions if _contains(r[0][2], h[2][0])]
        if host:
            min(host, key=lambda r: _area2(r[0][2])).append(h)
    if not regions:
        return None, notes

    edges = [la.edge for r in regions for ch, _p, _q in r for la, _ in ch]
    bmesh.ops.split_edges(bm, edges=edges)

    surface = []
    for r in regions:
        chain = [x for ch, _p, _q in r for x in ch]
        pts = [x for _c, p, _q in r for x in p]
        flat = np.concatenate([q for _c, _p, q in r])
        segs, k = [], 0
        for ch, _p, _q in r:
            n = len(ch)
            segs += [(k + i, k + (i + 1) % n) for i in range(n)]
            k += n
        plus = [la.vert for la, _ in chain]
        minus = [lb.link_loop_next.vert for _, lb in chain]
        mat = chain[0][0].face.material_index
        tris = triangulate(flat, segs)
        if tris is None:
            tris = _ear_clip(flat, [len(ch) for ch, _p, _q in r], segs)
        if tris is None:
            # Outline crosses itself: fan every loop from its middle, which stays closed.
            tris, k, chains = [], 0, {}
            for ch, p, q in r:
                mid = sum(p, Vector()) / len(p)
                chains[len(pts)] = q.mean(0)
                pts.append(mid)
                plus.append(bm.verts.new(mid))
                minus.append(bm.verts.new(mid))
                n, m = len(ch), len(pts) - 1
                tris += [(k + i, k + (i + 1) % n, m) for i in range(n)]
                k += n
            ar = [_tri2(flat, q, chains) for q in tris]
            if -sum(x for x in ar if x < 0) > .02 * sum(abs(x) for x in ar):
                notes.append(tr("One cut face was uneven and was simplified"))
        for a, b, c3 in tris:
            for vs in ((plus[a], plus[b], plus[c3]), (minus[c3], minus[b], minus[a])):
                try:
                    f = bm.faces.new(vs)
                    f.material_index = mat
                    f.smooth = False
                except ValueError:
                    pass
            surface.append((pts[a][:], pts[b][:], pts[c3][:]))
    bm.normal_update()
    return np.array(surface), notes


# ------------------------------------------------------------- separate pieces

def _bm_labels(bm):
    bm.verts.index_update()
    me = bm_to_mesh(bm)
    v, _t, e, _u = mesh_arrays(me)
    bpy.data.meshes.remove(me)
    return v, labels(len(v), e)


def _subset(bm, keep):
    new = bm.copy()
    new.verts.ensure_lookup_table()
    bmesh.ops.delete(new, geom=[new.verts[i] for i in np.nonzero(~keep)[0].tolist()], context='VERTS')
    return new


def _sub_bvh(bm):
    return BVHTree.FromBMesh(bm)


def mark_main(bm):
    """Mark the biggest shell; loose shells such as eyes follow the part they sit on."""
    v, lab = _bm_labels(bm)
    lay = bm.verts.layers.int.get(MAIN) or bm.verts.layers.int.new(MAIN)
    ids = np.unique(lab)
    if len(ids) == 1:
        best = ids[0]
    else:
        best = max(ids, key=lambda i: np.linalg.norm(np.ptp(v[lab == i], axis=0)))
    main = (lab == best).tolist()
    for vert, m in zip(bm.verts, main):
        vert[lay] = 1 if m else 0


def initial_pieces(bm):
    """Shells that do not touch each other's bounds are separate models from the start."""
    v, lab = _bm_labels(bm)
    ids = np.unique(lab)
    if len(ids) > 1 and len(ids) <= 400:
        lo = np.array([v[lab == i].min(0) for i in ids])
        hi = np.array([v[lab == i].max(0) for i in ids])
        pairs = [(i, j) for i in range(len(ids)) for j in range(i)
                 if (lo[i] <= hi[j]).all() and (lo[j] <= hi[i]).all()]
        grp = labels(len(ids), np.array(pairs, int).reshape(-1, 2))
        if len(np.unique(grp)) > 1:
            of = grp[np.searchsorted(ids, lab)]
            out = [_subset(bm, of == g) for g in np.unique(grp)]
            bm.free()
            for b in out:
                mark_main(b)
            return out
    mark_main(bm)
    return [bm]


def _freed(bm, v, inv, count, plane, size):
    """Group shells by contact, for models built from several overlapping shells.

    The two new faces of a cut lie on each other, so the shells on either side are moved
    apart a hair first. Returns a group per shell, or None if the cut freed nothing.
    plane: (point, normal), or for a cut that left a gap: which of the shells it touched.
    """
    gapped = isinstance(plane, np.ndarray)
    no = np.zeros(3) if gapped else np.array(plane[1].normalized())
    d = v @ no if gapped else (v - np.array(plane[0])) @ no
    near, gap = size * 2e-4, size * 2e-5      # plane_cut may step off by size * 1.4e-4
    me = bm_to_mesh(bm)
    t = mesh_arrays(me)[1]
    bpy.data.meshes.remove(me)
    side = np.zeros(count, int)
    pts, trees = [], []
    for i in range(count):
        m = inv == i
        lo, hi = d[m].min(), d[m].max()
        side[i] = plane[i] if gapped else 1 if abs(lo) < near < hi else -1 if abs(hi) < near < -lo else 0
        q = v[m] + no * side[i] * gap
        pts.append(q)
        trees.append(BVHTree.FromPolygons(q.tolist(), (np.cumsum(m) - 1)[t[m[t[:, 0]]]].tolist(),
                                          all_triangles=True))
    if not gapped and (not (side > 0).any() or not (side < 0).any()):
        return None
    lo, hi = np.array([q.min(0) for q in pts]), np.array([q.max(0) for q in pts])

    def holds(a, b):                          # b lies wholly inside a, or a is its cavity
        p, votes = Vector(pts[b][0]), 0
        for way in _DIRS:
            q, n = p, 0
            for _ in range(200):
                at, _no, _i, dist = trees[a].ray_cast(q, way)
                if dist is None:
                    break
                n += 1
                q = at + way * size * 1e-6
            votes += n % 2
        return votes > 1

    pairs = [(i, j) for i in range(count) for j in range(i)
             if (lo[i] <= hi[j]).all() and (lo[j] <= hi[i]).all()
             and (trees[i].overlap(trees[j]) or holds(i, j) or holds(j, i))]
    grp = labels(count, np.array(pairs, int).reshape(-1, 2))
    free = np.unique(grp[side != 0])          # loose shells that were not cut follow the nearest
    if len(free) < 2:
        return None
    for g in np.setdiff1d(np.unique(grp), free):
        q = np.concatenate([pts[i] for i in np.nonzero(grp == g)[0]])
        q = [Vector(x) for x in q[np.linspace(0, len(q) - 1, min(24, len(q))).astype(int)]]
        best = min(np.nonzero(np.isin(grp, free))[0], key=lambda i: sum(trees[i].find_nearest(x)[3] for x in q))
        grp[grp == g] = grp[best]
    return grp


def separate(bm, size, plane=None):
    """Split a cut bmesh into its connected pieces."""
    v, lab = _bm_labels(bm)
    ids, inv = np.unique(lab, return_inverse=True)
    if len(ids) == 1:
        return [bm]
    lay = bm.verts.layers.int.get(MAIN)
    mark = np.array([x[lay] for x in bm.verts]) if lay else np.ones(len(v), int)
    is_main = np.zeros(len(ids), bool)
    np.logical_or.at(is_main, inv, mark == 1)
    diag = np.array([np.linalg.norm(np.ptp(v[inv == i], axis=0)) for i in range(len(ids))])
    is_main &= diag > size * 2e-3          # crumbs are not parts
    if not is_main.any():
        is_main[int(diag.argmax())] = True
    mains = np.nonzero(is_main)[0]
    # Shells that touch belong together. The biggest one may be whole while the cut has freed
    # another, such as a wheel. If clothes bridge the cut, the halves of the biggest decide.
    grp = None
    if callable(plane):
        plane = np.array([diag[i] > size * 2e-3 and plane(v[inv == i]) for i in range(len(ids))], int)
    if plane is not None and len(mains) < len(ids) <= 400:
        grp = _freed(bm, v, inv, len(ids), plane, size)
    if grp is not None and len(np.unique(grp[mains])) == len(mains):
        out = [_subset(bm, grp[inv] == g) for g in np.unique(grp)]
        bm.free()
        for b in out:
            mark_main(b)
        return out
    if len(mains) == 1:
        return [bm]
    owner = np.zeros(len(ids), int)
    owner[mains] = mains
    rest = np.nonzero(~is_main)[0]
    if len(rest):
        trees = {m: _sub_bvh(_subset(bm, inv == m)) for m in mains}
        for r in rest:
            pts = v[inv == r]
            pts = pts[np.linspace(0, len(pts) - 1, min(24, len(pts))).astype(int)]
            owner[r] = min(mains, key=lambda m: sum(trees[m].find_nearest(Vector(p))[3] for p in pts))
    of = owner[inv]
    out = [_subset(bm, of == m) for m in mains]
    bm.free()
    return out


# ------------------------------------------------------------------- booleans

def _solvers():
    have = {e.identifier for e in bpy.types.BooleanModifier.bl_rna.properties["solver"].enum_items}
    return (["MANIFOLD"] if "MANIFOLD" in have else []) + ["EXACT", "EXACT_SELF"]


def boolean(me_a, me_b, op, keep_box=False):
    """Boolean of two meshes as a new mesh; tries solvers until the result adds up."""
    sc = bpy.context.scene
    a = bpy.data.objects.new("klyv_a", me_a)
    b = bpy.data.objects.new("klyv_b", me_b)
    sc.collection.objects.link(a)
    sc.collection.objects.link(b)
    va, vb = volume(me_a), volume(me_b)
    lo, hi = {"UNION": (max(va, vb), va + vb), "DIFFERENCE": (va - vb, va),
              "INTERSECT": (0, min(va, vb))}[op]
    tol = max(abs(va) * 1e-3, 1e-12)
    closed = is_closed(me_a)
    best = merged = None
    box = np.array([v.co[:] for v in me_a.vertices])
    box = np.array([box.min(0), box.max(0)])
    diag = np.linalg.norm(box[1] - box[0])
    try:
        for s in _solvers():
            a.modifiers.clear()
            m = a.modifiers.new("b", 'BOOLEAN')
            m.operation, m.object = op, b
            m.solver = "EXACT" if s == "EXACT_SELF" else s
            if s == "EXACT_SELF":
                m.use_self = True
            dg = bpy.context.evaluated_depsgraph_get()
            dg.update()
            r = bpy.data.meshes.new_from_object(a.evaluated_get(dg), depsgraph=dg)
            vr = volume(r)
            ok = len(r.polygons) > 0 and lo - tol <= vr <= hi + tol
            if ok and (is_closed(r) or not closed):
                if best:
                    bpy.data.meshes.remove(best)
                return r, True
            # Shells that overlap (clothes sunk into a body) are fused by the solver, which
            # makes the volume smaller than the sum. That is fine if the shape is still there.
            if not ok and merged is None and len(r.polygons) and op != "INTERSECT" and is_closed(r) \
                    and va * .5 < vr <= hi + tol:
                nb = np.array([v.co[:] for v in r.vertices])
                grown = max((box[0] - nb.min(0)).max(), (nb.max(0) - box[1]).max())
                lost = max((nb.min(0) - box[0]).max(), (box[1] - nb.max(0)).max())
                if (op == "UNION" or grown < diag * 1e-3) and (not keep_box or lost < diag * 1e-3):
                    merged = r
                    continue
            if ok and best is None:
                best = r
            else:
                bpy.data.meshes.remove(r)
        if merged:
            if best:
                bpy.data.meshes.remove(best)
            return merged, True
        return best, False
    finally:
        bpy.data.objects.remove(a)
        bpy.data.objects.remove(b)


def ribbon_solid(near, far, size):
    """Solid on one side of a drawn ribbon, reaching past the whole model."""
    near, far = [Vector(p) for p in near], [Vector(p) for p in far]
    view = (far[len(far)//2] - near[len(near)//2]).normalized()
    chord = near[-1] - near[0]
    chord = (chord - view * chord.dot(view)).normalized()
    side = view.cross(chord)
    reach = size * 4

    def ring(r):
        a, b = r[0] - chord * reach, r[-1] + chord * reach
        return [a] + r + [b, b + side * reach, a + side * reach]
    rn, rf = ring(near), ring(far)
    n = len(rn)
    flat = np.array([(p.dot(chord), p.dot(side)) for p in rn])
    segs = [(i, (i + 1) % n) for i in range(n)]
    if _area2(flat) < 0:
        segs = [(b, a) for a, b in segs]
    tris = triangulate(flat, segs)
    if tris is None:
        raise KlyvError(tr("The drawn seam crosses itself, draw it again"))
    bm = bmesh.new()
    vn = [bm.verts.new(p) for p in rn]
    vf = [bm.verts.new(p) for p in rf]
    for a, b, c in tris:
        bm.faces.new((vn[a], vn[b], vn[c]))
        bm.faces.new((vf[c], vf[b], vf[a]))
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((vn[i], vn[j], vf[j], vf[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    me = bm_to_mesh(bm)
    bm.free()
    if volume(me) < 0:
        me.flip_normals()
    return me


def simple_loop(pts):
    """Remove crossings from a closed 2D outline, keeping the biggest loop."""
    p = [np.asarray(q, float) for q in pts]

    def crossing(p):
        n = len(p)
        a = np.array(p)
        d = np.roll(a, -1, axis=0) - a
        for i in range(n - 2):
            j = np.arange(i + 2, n if i else n - 1)
            if not len(j):
                continue
            w = a[j] - a[i]
            den = d[i, 0] * d[j, 1] - d[i, 1] * d[j, 0]
            with np.errstate(divide='ignore', invalid='ignore'):
                s = (w[:, 0] * d[j, 1] - w[:, 1] * d[j, 0]) / den
                t = (w[:, 0] * d[i, 1] - w[:, 1] * d[i, 0]) / den
            hit = np.nonzero((s >= 0) & (s <= 1) & (t >= 0) & (t <= 1))[0]
            if len(hit):
                k = hit[0]
                return i, int(j[k]), a[i] + d[i] * s[k]
        return None
    for _ in range(200):
        c = crossing(p) if len(p) > 3 else None
        if c is None:
            break
        i, j, x = c
        one, two = [x] + p[i+1:j+1], [x] + p[j+1:] + p[:i+1]
        p = max(one, two, key=lambda q: abs(_area2(np.array(q))) if len(q) > 2 else 0)
        keep = [q for k, q in enumerate(p) if np.linalg.norm(q - p[k-1]) > 1e-6]
        p = keep
    return np.array(p)


def lasso_axis(near, far):
    """View direction of a lasso: the normal of its flat near outline, pointing away."""
    c = sum(near, Vector()) / len(near)
    n = Vector()
    for i, p in enumerate(near):
        n += (p - c).cross(near[(i + 1) % len(near)] - c)
    n.normalize()
    return n if n.dot(far[0] - near[0]) > 0 else -n


def lasso_solid(near, far, depth=None):
    """Closed solid from a lasso, optionally ending at a depth along the view.
    Returns (mesh, wall triangles, back triangles)."""
    near, far = [Vector(p) for p in near], [Vector(p) for p in far]
    ax = lasso_axis(near, far)
    if depth is not None:
        far = [a + (b - a) * ((depth - a.dot(ax)) / (b - a).dot(ax)) for a, b in zip(near, far)]
    u, w, _ = basis(ax)
    flat = np.array([(p.dot(u), p.dot(w)) for p in near])
    n = len(near)
    segs = [(i, (i + 1) % n) for i in range(n)]
    if _area2(flat) < 0:
        segs = [(b, a) for a, b in segs]
    tris = triangulate(flat, segs)
    if tris is None:
        raise KlyvError(tr("The lasso crosses itself, draw it again"))
    walls = []
    for a, b in segs:          # counter clockwise seen along the axis
        walls += [(a, a + n, b + n), (a, b + n, b)]
    verts = near + far
    faces = [(c, b, a) for a, b, c in tris] + [(a + n, b + n, c + n) for a, b, c in tris] + \
            [f[::-1] for f in walls]
    me = bpy.data.meshes.new("klyv_lasso")
    me.from_pydata(verts, [], faces)
    me.update()
    if volume(me) < 0:
        me.flip_normals()
    xyz = np.array([v[:] for v in verts])
    back = [(a + n, b + n, c + n) for a, b, c in tris]
    return me, xyz[np.array(walls)], xyz[np.array(back)]


def lasso_reach(me, near, far, mode, depth):
    """How deep the lasso should cut, measured on the whole model. None = all the way."""
    if mode == "THROUGH":
        return None
    solid = lasso_solid(near, far)[0]
    if not bvh_of(me).overlap(bvh_of(solid)):
        bpy.data.meshes.remove(solid)
        return None
    r, _ok = boolean(me, solid, "INTERSECT")
    bpy.data.meshes.remove(solid)
    if r is None:
        return None
    v, _t, e, _u = mesh_arrays(r)
    bpy.data.meshes.remove(r)
    d = v @ np.array(lasso_axis(near, far))
    if mode == "DEPTH":
        return float(d.min()) + depth
    lab = labels(len(v), e)
    spans = sorted((d[lab == i].min(), d[lab == i].max()) for i in np.unique(lab))
    end = spans[0][1]
    for lo, hi in spans[1:]:       # stop at the first gap behind what is in front
        if lo > end + 1e-4 * (d.max() - d.min()):
            return float(lo + end) / 2
        end = max(end, hi)
    return None


def solid_cut(bm, solid, size):
    """Cut one piece with a closed solid. Returns (bmeshes or None if missed, all went well)."""
    me = bm_to_mesh(bm)
    if not bvh_of(me).overlap(bvh_of(solid)):
        bpy.data.meshes.remove(me)
        return None, True
    out = []
    good = True
    try:
        for op in ("INTERSECT", "DIFFERENCE"):
            r, ok = boolean(me, solid, op)
            if r is None:
                return None, True
            b = bmesh.new()
            b.from_mesh(r)
            bpy.data.meshes.remove(r)
            good &= ok
            out.append(b)
    finally:
        bpy.data.meshes.remove(me)
    bm.free()
    pieces = []
    for b in out:
        if b.verts.layers.int.get(MAIN) is None:
            mark_main(b)
        pieces += separate(b, size)
    return pieces, good


def loop_cut(bm, v, t, n, size):
    """Cut one piece along a skin whose first n vertices are the drawn line.
    Returns (bmeshes or None if missed, all went well)."""
    from .loop import blade
    thick = size * 5e-5
    film = BVHTree.FromPolygons(v.tolist(), t.tolist(), all_triangles=True)
    me = bm_to_mesh(bm)
    tree = bvh_of(me)
    wide = float(np.linalg.norm(np.ptp(v[:n], axis=0)))
    best, hit = None, False

    def touched(pts):
        return any(film.find_nearest(Vector(p), thick * 2)[0] is not None for p in pts.tolist())
    try:
        for margin in (.012, .03, .07):          # reach further out if the line missed a bump
            cutter = blade(v, t, n, wide * margin, thick)
            if not tree.overlap(bvh_of(cutter)):
                bpy.data.meshes.remove(cutter)
                continue
            hit = True
            r, ok = boolean(me, cutter, "DIFFERENCE")
            bpy.data.meshes.remove(cutter)
            if r is None:
                continue
            b = bmesh.new()
            b.from_mesh(r)
            bpy.data.meshes.remove(r)
            mark_main(b)
            got = separate(b, size, touched)
            if len(got) > 1:
                bm.free()
                return got, ok
            got[0].free()
    finally:
        bpy.data.meshes.remove(me)
    return ([bm] if hit else None), True


def exact_cut(bm, cut, size):
    """Cut one piece by splitting its surface along the line. None if the line is not on it."""
    from .ridge import split
    got = split(bm, cut["verts"][:cut["n"]], size)
    if got is None:
        return None, True
    new, cut["verts"], cut["tris"], ok = got
    bm.free()
    return separate(new, size), ok


# ----------------------------------------------------------------- connectors

def lathe(rings, segs, mat):
    """Closed solid from (z, radius) rings. A radius of 0 closes to a point."""
    bm = bmesh.new()
    prev = None
    for i, (z, r) in enumerate(rings):
        if r <= 1e-9:
            cur = [bm.verts.new(mat @ Vector((0, 0, z)))]
        else:
            cur = [bm.verts.new(mat @ Vector((r * math.cos(2*math.pi*(k+.5)/segs),
                                              r * math.sin(2*math.pi*(k+.5)/segs), z)))
                   for k in range(segs)]
        if prev is None:
            if len(cur) > 1:
                bm.faces.new(list(reversed(cur)))
        else:
            for k in range(segs):
                j = (k + 1) % segs
                q = [prev[k % len(prev)], prev[j % len(prev)], cur[j % len(cur)], cur[k % len(cur)]]
                q = list(dict.fromkeys(q))
                if len(q) > 2:
                    bm.faces.new(q)
        prev = cur
    if len(prev) > 1:
        bm.faces.new(prev)
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    return bm


SEGS = {"ROUND": 48, "SQUARE": 4, "HEX": 6}


def ball_rings(r, h, neck, below):
    """Neck from -below up into a ball of radius r centred at height h."""
    z0 = h - math.sqrt(max(r*r - neck*neck, 0))
    a0 = math.acos(max(-1, min(1, (h - z0) / r)))
    out = [(-below, neck)]
    for i in range(0, 17):
        a = a0 + (math.pi - a0) * i / 16
        out.append((h - r * math.cos(a), r * math.sin(a) if i < 16 else 0.0))
    return out


class Settings:
    """All lengths in scene units."""
    kind = "PEG"          # PEG, DOWEL, MAGNET, BALL, NONE
    shape = "ROUND"
    count = 0             # 0 = automatic
    auto_size = True
    diameter = 6.0
    length = 8.0
    clearance = 0.15
    magnet_d = 5.0
    magnet_h = 2.0
    mm = 1.0              # scene units per millimetre


def _joint_samples(j, orig):
    rnd = random.Random(7)
    tris = np.asarray(j["tris"], float)
    ar = np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1)
    if ar.sum() <= 0:
        return []
    cum = np.cumsum(ar / ar.sum())
    out = []
    # drawn surfaces reach far outside the model, so they need many more tries
    total = 900 if j["planar"] else 12000
    for i in range(total):
        k = min(int(np.searchsorted(cum, (i + rnd.random()) / total)), len(tris) - 1)
        s, t = math.sqrt(rnd.random()), rnd.random()
        a, b, c = tris[k]
        p = Vector(a * (1 - s) + b * s * (1 - t) + c * s * t)
        n = Vector(np.cross(b - a, c - a)).normalized()
        if n.length > .5 and (j["planar"] or inside(orig, p)):
            out.append((p, n))
    return rnd.sample(out, 900) if len(out) > 900 else out


def plan_connectors(parts, joints, orig, st, size, full):
    """Decide where every connector goes. parts: list of dicts with bvh, lo, hi, vol."""
    eps = size * 2e-4
    trees = [bvh_tris(j["tris"]) for j in joints]
    placed, todo, skipped, blocked, big = [], [], 0, 0, []

    def which(p):
        for i, q in enumerate(parts):
            if all(q["lo"][k] - eps <= p[k] <= q["hi"][k] + eps for k in range(3)) and inside(q["bvh"], p):
                return i
        return None

    for ji, j in enumerate(joints):
        kind = j["kind"] or st.kind
        if kind == "NONE":
            continue
        others = [t for i, t in enumerate(trees) if i != ji]
        auto = st.auto_size and not j.get("size")
        flat = math.cos(math.pi / SEGS[st.shape]) if kind in {"PEG", "DOWEL"} else 1     # width is measured on the flats

        def dist(p):
            d = orig.find_nearest(p)[3]
            for t in others:
                d = min(d, t.find_nearest(p)[3])
            return d

        def room(p, dr, part, r, want):
            wall = max(.8 * st.mm, .25 * r) if auto and kind != "MAGNET" else .5 * st.mm
            step, t, ok = max(r * .25, want / 40), 0.0, 0.0
            u, w, _ = basis(dr)
            ring = [(u * math.cos(k * math.pi / 4) + w * math.sin(k * math.pi / 4)) * r for k in range(8)]
            while t < want:
                t = min(want, t + step)
                q = p + dr * t
                if not inside(parts[part]["bvh"], q) or dist(q) < wall or \
                        any(dist(q + o) < wall for o in ring):
                    break
                if any(_seg_dist(q, a, b) < r + r2 + wall for a, b, r2 in placed):
                    break
                ok = t
            return ok

        def place(j, kind, smp, r, length, male, female, along):
            fits = [s for s in smp if s[0] >= r * 1.35 + .3 * st.mm]
            if not fits:
                return 0
            spread = max((s[1] - fits[0][1]).length for s in fits)
            want_n = (j.get("count") or 0 if j.get("size") else st.count) or (2 if spread > 5 * r and kind != "BALL" else 1)
            if want_n == 1:
                order = fits
            else:
                mid = sum((s[1] for s in fits), Vector()) / len(fits)
                order = [max(fits, key=lambda s: (s[1] - mid).length)]
                while len(order) < min(want_n * 3, len(fits)):
                    order.append(max(fits, key=lambda s: min((s[1] - o[1]).length for o in order)))
                order += fits[:60]
            need_m = {"PEG": min(length * .5, r), "BALL": r * .5}.get(kind, length)
            got = 0
            for _d, p, n in order[:100]:
                if got == want_n:
                    break
                if any(_seg_dist(p, s0, s1) < r + r2 + max(r, .8 * st.mm) for s0, s1, r2 in placed):
                    continue
                to_f = n if along else -n
                deep_f = room(p, to_f, female, r + st.clearance, length)
                if deep_f < (length * .999 if kind in {"MAGNET", "BALL"} else r):
                    continue
                deep_m = room(p, -to_f, male, r + st.clearance if kind == "DOWEL" else r, need_m)
                if deep_m < {"MAGNET": need_m * .999, "DOWEL": r, "BALL": need_m * .3}.get(kind, r * .25):
                    continue
                todo.append(dict(kind=kind, p=p.copy(), n=to_f.copy(), r=r, f=deep_f, m=deep_m,
                                 male=male, female=female, shape=st.shape, cut=j.get("name", ""), width=2 * r * flat))
                placed.append((p - to_f * deep_m, p + to_f * deep_f, r))
                got += 1
            return got

        groups = {}
        for p, n in _joint_samples(j, full):
            a, b = which(p + n * eps), which(p - n * eps)
            if a is None or b is None or a == b:
                continue
            if a > b:
                a, b, n = b, a, -n
            groups.setdefault((a, b), []).append((dist(p), p, n))

        for (a, b), smp in groups.items():
            if len(smp) < 8 and len(groups) > 1:
                continue
            mean = sum((s[2] for s in smp), Vector()) / len(smp)
            if j.get("lasso") and mean.length < .6:
                blocked += 1          # walls on all sides: a peg there would stop assembly
                continue
            smp.sort(key=lambda s: -s[0])
            d0, p0, n0 = smp[0]
            smp = [s for s in smp if s[2].dot(n0) > .9]
            if j["planar"]:           # climb to the true middle
                u, w, _ = basis(n0)
                step, rnd = d0 * .3, random.Random(3)
                for _k in range(60):
                    ang = rnd.random() * 2 * math.pi
                    q = p0 + (u * math.cos(ang) + w * math.sin(ang)) * step
                    dq = dist(q)
                    if dq > d0:
                        d0, p0 = dq, q
                    else:
                        step *= .93
                smp.insert(0, (d0, p0, n0))
            # the smaller part carries the peg unless flipped
            male, female = (a, b) if parts[a]["vol"] <= parts[b]["vol"] else (b, a)
            if j["flip"]:
                male, female = female, male

            if kind == "MAGNET":
                wide, deep = j.get("size") or (st.magnet_d, st.magnet_h)
                r, length = wide / 2 + st.clearance, deep + st.clearance
            elif auto:
                r = min(max(.42 * d0, 1.0 * st.mm), 8 * st.mm)
                length = r * 2.4
            else:
                wide, length = j.get("size") or (st.diameter, st.length)
                r = wide / 2 / flat
            if kind == "BALL":
                length = r * 1.6
            got = 0
            for _try in range(9):
                got = place(j, kind, smp, r, length, male, female, female == a)
                if got or kind == "MAGNET" or not auto or r * .8 < .5 * st.mm:
                    break
                r *= .8
                length *= .8
            if not got and not auto and kind != "MAGNET":     # too big: find out what would fit
                asked, n = r, len(todo)
                while r > .5 * st.mm and not got:
                    r *= .93
                    got = place(j, kind, smp, r, r * 1.6 if kind == "BALL" else length, male, female, female == a)
                if got:
                    del todo[n:], placed[n:]
                    big.append((j.get("name", ""), 2 * asked * flat / st.mm, 2 * r * flat / st.mm))
                    continue
            if not got:
                skipped += 1
    return todo, skipped, blocked, big


def _seg_dist(q, a, b):
    ab = b - a
    t = max(0.0, min(1.0, (q - a).dot(ab) / (ab.length_squared or 1)))
    return (a + ab * t - q).length


def connector_solids(c, st):
    """(solid to add to male, solid to remove from male, solid to remove from female, loose pin)"""
    u, w, n = basis(c["n"])
    mat = Matrix.Translation(c["p"]) @ Matrix((u, w, n)).transposed().to_4x4()
    seg, r, cl = SEGS[c["shape"]], c["r"], st.clearance
    # the clearance is measured on the flats, so widen the corners of square and hex pegs
    rs = r + cl / math.cos(math.pi / seg)
    over = max(r * .5, .5 * st.mm)
    ch = min(r * .25, c["f"] * .25)
    if c["kind"] == "PEG":
        d = c["f"] - cl if c["f"] > 4 * cl else c["f"] * .75
        return (lathe([(-c["m"], r), (d - ch, r), (d, r - ch)], seg, mat), None,
                lathe([(-over, rs), (c["f"], rs)], seg, mat), None)
    if c["kind"] == "DOWEL":
        a, b = c["m"] - cl, c["f"] - cl
        return (None, lathe([(-c["m"], rs), (over, rs)], seg, mat),
                lathe([(-over, rs), (c["f"], rs)], seg, mat),
                lathe([(-a, r - ch), (-a + ch, r), (b - ch, r), (b, r - ch)], seg, mat))
    if c["kind"] == "MAGNET":
        return (None, lathe([(-c["m"], r), (over, r)], 48, mat),
                lathe([(-over, r), (c["f"], r)], 48, mat), None)
    h, neck = r * .6, r * .55              # BALL: the mouth is narrower than the ball
    R = r + cl
    mouth = math.sqrt(R * R - h * h)
    z = [(-over, mouth * 1.12), (0, mouth * 1.12)]
    t0 = h - math.sqrt(max(R * R - mouth * mouth, 0))
    a0 = math.acos(max(-1, min(1, (h - t0) / R)))
    z += [(h - R * math.cos(a0 + (math.pi - a0) * i / 16),
           R * math.sin(a0 + (math.pi - a0) * i / 16) if i < 16 else 0.0) for i in range(1, 17)]
    return (lathe(ball_rings(r, h, neck, c["m"]), 40, mat), None, lathe(z, 40, mat), None)


def _merge(bms):
    out = bmesh.new()
    for b in bms:
        me = bm_to_mesh(b)
        b.free()
        out.from_mesh(me)
        bpy.data.meshes.remove(me)
    me = bm_to_mesh(out)
    out.free()
    return me


# ------------------------------------------------------------------ whole run

def run(obj, cuts, st, depsgraph):
    """Cut obj with every cut and fit connectors.

    cuts: dicts with name, kind (PLANE or RIBBON), connector, flip and either
    co, no, local or near, far. Returns dict(parts, pins, notes, joints).
    """
    bm, notes = load(obj, depsgraph)
    size = bm_size(bm)
    first = bm_to_mesh(bm)
    vol0 = volume(first)
    for cut in cuts:
        if cut["kind"] == "LASSO":
            cut["reach"] = lasso_reach(first, cut["near"], cut["far"], cut["mode"], cut["depth"])
    pieces = initial_pieces(bm)
    joints = []
    for cut in cuts:
        nxt, tris, hit = [], [], False
        solid = walls = back = None
        if cut["kind"] == "RIBBON":
            solid = ribbon_solid(cut["near"], cut["far"], size)
        elif cut["kind"] == "LASSO":
            solid, walls, back = lasso_solid(cut["near"], cut["far"], cut["reach"])
        for b in pieces:
            if cut["kind"] == "PLANE":
                t, nn = plane_cut(b, cut["co"], cut["no"], cut["local"], size)
                notes += nn
                if t is None:
                    nxt.append(b)
                    continue
                hit = True
                got = separate(b, size, (cut["co"], cut["no"]))
                if len(got) == 1:
                    notes.append(cut["name"] + tr(": the cut did not free a part (ring shape?)"))
                nxt += got
                tris.append(t)
            else:
                if cut["kind"] == "LOOP":
                    got = None
                    if cut.get("exact"):
                        got, ok = exact_cut(b, cut, size)
                    if got is None:
                        got, ok = loop_cut(b, cut["verts"], cut["tris"], cut["n"], size)
                    if got and len(got) == 1:
                        notes.append(cut["name"] + tr(": the cut did not free a part (ring shape?)"))
                else:
                    got, ok = solid_cut(b, solid, size)
                if got is None:
                    nxt.append(b)
                    continue
                hit = True
                if not ok:
                    notes.append(cut["name"] + tr(": check the cut face"))
                nxt += got
        pieces = nxt
        if solid:
            bpy.data.meshes.remove(solid)
        if not hit:
            notes.append(cut["name"] + tr(": missed the model") +
                         (tr(". The disc must enclose the whole cross section") if cut["kind"] == "PLANE" else ""))
            continue
        if cut["kind"] == "LASSO":
            plug = cut["mode"] == "DEPTH"      # a plug is joined at its flat bottom only
            joints.append(dict(tris=walls, planar=False, name=cut["name"], size=cut.get("size"), count=cut.get("count"), lasso=True, flip=cut["flip"],
                               kind="NONE" if plug else cut["connector"]))
            if plug:
                joints.append(dict(tris=back, planar=True, name=cut["name"], size=cut.get("size"), count=cut.get("count"), kind=cut["connector"], flip=cut["flip"]))
            continue
        if cut["kind"] == "RIBBON":
            n, f = cut["near"], cut["far"]
            q = []
            for i in range(len(n) - 1):
                a, b2, c, d = (tuple(x) for x in (n[i], n[i+1], f[i+1], f[i]))
                q += [(a, b2, c), (a, c, d)]
            tris = [np.array(q)]
        if cut["kind"] == "LOOP":
            tris = [cut["verts"][cut["tris"]]]
        joints.append(dict(tris=np.concatenate(tris), planar=cut["kind"] == "PLANE", name=cut["name"], size=cut.get("size"), count=cut.get("count"),
                           kind=cut["connector"], flip=cut["flip"]))

    parts = []
    for b in pieces:
        lay = b.verts.layers.int.get(MAIN)
        if lay:
            b.verts.layers.int.remove(lay)
        me = bm_to_mesh(b, obj.name)
        b.free()
        v = mesh_arrays(me)[0]
        parts.append(dict(me=me, bvh=bvh_of(me), lo=v.min(0), hi=v.max(0), vol=abs(volume(me))))
    parts.sort(key=lambda p: -p["vol"])

    todo, skipped, blocked, big = [], 0, 0, []
    if joints:
        full, orig = outer_bvh(first, joints, size)
        todo, skipped, blocked, big = plan_connectors(parts, joints, orig, st, size, full)
    bpy.data.meshes.remove(first)
    if blocked:
        notes.append(tr("A lassoed part slides straight in and got no connector, glue it"))
    for name, asked, fits in big:
        notes.append(name + tr(": a {:.1f} mm connector is too big, at most {:.1f} mm fits").format(asked, math.floor(fits * 10) / 10))
    if skipped:
        notes.append(tr("{} joint(s) were too small for a connector").format(skipped))
    add, sub, pins = {}, {}, []
    for c in todo:
        plus, mm, ff, pin = connector_solids(c, st)
        if plus:
            add.setdefault(c["male"], []).append(plus)
        if mm:
            sub.setdefault(c["male"], []).append(mm)
        sub.setdefault(c["female"], []).append(ff)
        if pin:
            pins.append(bm_to_mesh(pin, "Peg"))
            pin.free()
    for table, op in ((add, "UNION"), (sub, "DIFFERENCE")):
        for i, bms in table.items():
            single = [bm_to_mesh(b) for b in bms]
            tool = _merge(bms)
            r, ok = boolean(parts[i]["me"], tool, op, True)
            bpy.data.meshes.remove(tool)
            if r and ok:
                bpy.data.meshes.remove(parts[i]["me"])
                parts[i]["me"] = r
            else:                            # one at a time, so one failure does not cost the others
                if r:
                    bpy.data.meshes.remove(r)
                for tool in single:
                    r, ok = boolean(parts[i]["me"], tool, op, True)
                    if r is None:
                        notes.append(tr("Part {:02d}: a connector could not be added").format(i + 1))
                        continue
                    if not ok:
                        notes.append(tr("Part {:02d}: check the connector").format(i + 1))
                    bpy.data.meshes.remove(parts[i]["me"])
                    parts[i]["me"] = r
            for tool in single:
                bpy.data.meshes.remove(tool)
    return dict(parts=[p["me"] for p in parts], pins=pins, connectors=todo,
                notes=list(dict.fromkeys(notes)), volume=vol0, joints=len(joints))
