# SPDX-License-Identifier: GPL-3.0-or-later
"""Finds the line of a crease or an edge all the way around, such as where a neck meets a collar,
and cuts exactly along it: the surface itself is split there, nothing is smoothed or shaved off."""
import heapq
import math

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

from .core import MAIN, KlyvError, bm_size, bm_to_mesh, labels, load, mesh_arrays
from .loop import skin

LOW = .03            # price of a step along a perfect crease; 1 on a smooth surface


def fuse(bm):
    """Join overlapping shells into one skin, so that the crease between them becomes real edges."""
    me = bm_to_mesh(bm)
    v, _t, e, _u = mesh_arrays(me)
    if len(np.unique(labels(len(v), e))) < 2:
        bpy.data.meshes.remove(me)
        return bm
    o = bpy.data.objects.new("klyv_fuse", me)
    col = bpy.data.collections.new("klyv_none")
    bpy.context.scene.collection.objects.link(o)
    try:
        m = o.modifiers.new("b", 'BOOLEAN')
        m.solver, m.operation, m.operand_type, m.collection, m.use_self = 'EXACT', 'UNION', 'COLLECTION', col, True
        dg = bpy.context.evaluated_depsgraph_get()
        dg.update()
        r = bpy.data.meshes.new_from_object(o.evaluated_get(dg), depsgraph=dg)
    finally:
        bpy.data.objects.remove(o)
        bpy.data.meshes.remove(me)
        bpy.data.collections.remove(col)
    new = bmesh.new()
    new.from_mesh(r)
    bpy.data.meshes.remove(r)
    if not new.faces or any(not x.is_manifold for x in new.edges):
        new.free()
        return bm
    bm.free()
    return new


def dijkstra(nbr, src, goal, banned=()):
    """Cheapest way between two nodes as a list, or None. nbr(i) gives (node, price) pairs."""
    dist, prev, heap, done = {src: 0.0}, {}, [(0.0, src)], set(banned)
    while heap:
        d, i = heapq.heappop(heap)
        if i in done:
            continue
        if i == goal:
            out = [i]
            while out[-1] != src:
                out.append(prev[out[-1]])
            return out[::-1]
        done.add(i)
        for j, w in nbr(i):
            if j not in done and d + w < dist.get(j, 1e300):
                dist[j], prev[j] = d + w, i
                heapq.heappush(heap, (d + w, j))
    return None


class Ridge:
    """The model's surface with a measure of how creased it is everywhere."""

    def __init__(self, obj, depsgraph):
        bm = fuse(load(obj, depsgraph)[0])
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
        self.size = bm_size(bm)
        me = bm_to_mesh(bm)
        bm.free()
        v, t, e, _use = mesh_arrays(me)
        bpy.data.meshes.remove(me)
        self.v, self.t, self.tree = v, t, None
        self.kd = KDTree(len(v))
        for i, p in enumerate(v.tolist()):
            self.kd.insert(p, i)
        self.kd.balance()
        fn = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]])
        area = np.linalg.norm(fn, axis=1)
        fn = fn / np.maximum(area, 1e-300)[:, None]
        # both faces of every edge
        h = np.sort(np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]), axis=1)
        f = np.tile(np.arange(len(t)), 3)
        key = h[:, 0].astype(np.int64) * len(v) + h[:, 1]
        order = np.argsort(key, kind="stable")
        key, f, h = key[order], f[order], h[order]
        first = np.nonzero(np.r_[True, key[1:] != key[:-1]])[0]
        count = np.diff(np.r_[first, len(key)])
        self.e = e = h[first]
        self.key = key[first]
        f0, f1 = f[first], f[np.minimum(first + 1, len(f) - 1)]
        ang = np.arccos(np.clip((fn[f0] * fn[f1]).sum(1), -1, 1))
        mid = v[t].mean(1)
        hollow = ((mid[f1] - mid[f0]) * fn[f0]).sum(1) > 0       # the other face rises: a crease
        ang = np.where(count == 2, np.where(hollow, ang, -ang), 0)
        self.len = np.linalg.norm(v[e[:, 0]] - v[e[:, 1]], axis=1)
        # the bend around each vertex, spread over a few edges so that rounded creases count too
        n = len(v)
        bend, land = np.zeros(n), np.zeros(n)
        typical = float(np.median(self.len))
        self.r = r = max(self.size * .006, min(typical * 1.2, self.size * .02))
        for k in range(2):
            np.add.at(bend, e[:, k], ang * self.len / 2)
        for k in range(3):
            np.add.at(land, t[:, k], area / 6)
        deg = np.bincount(e.ravel(), minlength=n)
        for _ in range(min(40, max(1, round((r / typical) ** 2)))):
            for q in (bend, land):
                s = np.zeros(n)
                np.add.at(s, e[:, 0], q[e[:, 1]] / deg[e[:, 1]])
                np.add.at(s, e[:, 1], q[e[:, 0]] / deg[e[:, 0]])
                q *= .5
                q += s * .5
        bend = bend / np.maximum(land, 1e-300) * r
        around = np.zeros(n)
        for k in range(2):
            np.add.at(around, e[:, k], self.len)
        bend[around / np.maximum(deg, 1) > self.size * .025] = 0      # big faces: only real edges count
        self.sharp, self.soft = {}, {}
        for way in (1, -1):                      # 1 creases, -1 edges that stick out
            self.soft[way] = np.clip((bend * way - .12) / .5, 0, 1)
            own = np.clip((ang * way - .3) / .7, 0, 1)
            self.sharp[way] = np.maximum(own, self.soft[way][e].mean(1))
        # neighbours of every vertex: start[i]:start[i + 1] into other / edge
        a = np.concatenate([e[:, 0], e[:, 1]])
        o = np.argsort(a, kind="stable")
        self.other = np.concatenate([e[:, 1], e[:, 0]])[o].tolist()
        self.edge = np.tile(np.arange(len(e)), 2)[o].tolist()
        self.start = np.r_[0, np.cumsum(np.bincount(a, minlength=n))].tolist()
        a = t.ravel()
        o = np.argsort(a, kind="stable")
        self.faces = np.repeat(np.arange(len(t)), 3)[o]
        self.fstart = np.r_[0, np.cumsum(np.bincount(a, minlength=n))]

    def price(self, s):
        return LOW + (1 - LOW) * (1 - s) ** 2

    def snap(self, p, reach, only=0):
        """The clearest crease or edge near a point: (vertex, way). only: keep to one way."""
        found = self.kd.find_range(p, reach) or [self.kd.find(p)]
        best = None
        for _co, i, d in found:
            at = range(self.start[i], self.start[i + 1])
            for way in (only,) if only else (1, -1):
                s = max((float(self.sharp[way][self.edge[k]]) for k in at), default=0)
                s = (s + float(self.soft[way][i])) * (1 - .8 * d / max(reach, 1e-30)) * (1 if way > 0 else .5)
                if best is None or s > best[0]:
                    best = s, i, way
        return best[1], best[2]

    def edge_ids(self, a, b):
        a, b = np.minimum(a, b), np.maximum(a, b)
        return np.searchsorted(self.key, a.astype(np.int64) * len(self.v) + b)

    def gate(self, i, way):
        """A fence across the crease at a vertex. Returns (gate edge with its ends, distance
        from the gate for every edge the fence stands on)."""
        v, p = self.v, self.v[i]
        own = np.array(self.edge[self.start[i]:self.start[i + 1]])
        near = {j for _c, j, _d in self.kd.find_range(Vector(p), self.r * 3)} | {i}
        es = np.array(sorted({self.edge[k] for j in near for k in range(self.start[j], self.start[j + 1])}))
        d = v[self.e[es, 1]] - v[self.e[es, 0]]
        d = d / np.maximum(np.linalg.norm(d, axis=1), 1e-300)[:, None]
        off = np.linalg.norm(v[self.e[es]].mean(1) - p, axis=1) / max(self.r * 2, float(self.len[own].mean()))
        w = self.sharp[way][es] ** 4 * self.len[es] * np.exp(-off ** 2) + 1e-12
        ax = np.linalg.eigh((d * w[:, None]).T @ d)[1][:, -1]
        best, pick = -1, None                    # the edge at the vertex that follows the crease best
        for k in own.tolist():
            q = v[self.e[k]].sum(0) - 2 * p
            f = abs(q @ ax) / max(np.linalg.norm(q), 1e-300) * (.02 + float(self.sharp[way][k]) ** 2)
            if f > best:
                best, pick = f, k
        ends = v[self.e[pick]]
        if abs((ends[1] - ends[0]) @ ax) < .5 * np.linalg.norm(ends[1] - ends[0]):
            ax = (ends[1] - ends[0]) / np.linalg.norm(ends[1] - ends[0])
        mid = v[self.e[pick]].mean(0) * .9 + p * .1
        side = (v - mid) @ ax > 0
        ends = self.e[pick]
        if side[ends[0]] == side[ends[1]]:
            return None
        a, b = (int(x) for x in (ends if side[ends[0]] else ends[::-1]))
        # walk the fence outwards, face by face
        cut = side[self.t]
        crossing = np.nonzero(cut.any(1) & ~cut.all(1))[0]
        links = {}
        h = (v - mid) @ ax
        for tri in self.t[crossing]:
            pair = [(x, y) for x, y in ((tri[0], tri[1]), (tri[1], tri[2]), (tri[2], tri[0])) if side[x] != side[y]]
            ids = [int(self.edge_ids(np.int64(x), np.int64(y))) for x, y in pair]
            q = [v[x] + (v[y] - v[x]) * (h[x] / (h[x] - h[y])) for x, y in pair]
            w = float(np.linalg.norm(q[0] - q[1]))
            links.setdefault(ids[0], []).append((ids[1], w))
            links.setdefault(ids[1], []).append((ids[0], w))
        dist, heap = {pick: 0.0}, [(0.0, pick)]
        while heap:
            x, k = heapq.heappop(heap)
            if x > dist[k]:
                continue
            for j, w in links.get(k, ()):
                if x + w < dist.get(j, 1e300):
                    dist[j] = x + w
                    heapq.heappush(heap, (x + w, j))
        return a, b, dist

    def route(self, stops, way, fence, banned=()):
        cost = (self.price(self.sharp[way]) * self.len)
        start, other, edge = self.start, self.other, self.edge

        def nbr(i):
            return [(other[k], cost[edge[k]]) for k in range(start[i], start[i + 1]) if edge[k] not in fence]
        out, used = [stops[0]], set(banned)
        for a, b in zip(stops, stops[1:]):
            got = dijkstra(nbr, a, b, used - {a, b})
            if got is None:
                return None
            out += got[1:]
            used |= set(got)
        return out

    def worth(self, path, way):
        p = np.array(path)
        k = self.edge_ids(p, np.roll(p, -1))
        return float((self.price(self.sharp[way][k]) * self.len[k]).sum() / self.len[k].sum())

    def around(self, i, way):
        """The closed line through a vertex: (vertices, fence), or None."""
        g = self.gate(i, way)
        if g is None:
            return None
        a, b, dist = g
        best, last = None, None
        for share in (.02, .05, .1, .2, .35, .6):       # a short fence finds a button, a long one a neck
            fence = {k for k, d in dist.items() if d <= self.size * share}
            path = self.route([a, b], way, fence)
            if path is None:
                break
            if path == last or len(path) < 3:
                continue
            last = path
            w = self.worth(path, way)
            if best is None or w < best[0] * .85:
                best = w, path, fence
        return best and best[1:]

    def through(self, clicks, way):
        """The line through every clicked vertex: (vertices, those that must stay), or None."""
        got = self.around(clicks[0], way)
        if got is None:
            return None
        path, fence = got
        stops = [path[0], path[-1]]
        for c in clicks[1:]:
            if c in path:
                if c not in stops:
                    at = path.index(c)
                    k = next(k for k, s in enumerate(stops) if path.index(s) > at)
                    stops.insert(k, c)
                continue
            d = np.linalg.norm(self.v[path] - self.v[c], axis=1)
            at = int(d.argmin())
            k = next((k for k, s in enumerate(stops) if path.index(s) > at), len(stops) - 1)
            new = self.route(stops[:max(k, 1)] + [c] + stops[max(k, 1):], way, fence)
            if new is None:
                continue
            path = new
            stops.insert(max(k, 1), c)
        keep = {clicks[0]} if clicks[0] in path else {path[0]}
        return path, keep | (set(stops[1:-1]))

    def refine(self, path, keep, way):
        """Straighten the steps between vertices: the line may also pass through faces."""
        n = len(path)
        fixed = sorted(path.index(k) for k in keep)
        for _ in range(8):                       # halves never reach around the model
            gaps = [(b - a, a) for a, b in zip(fixed, fixed[1:] + [fixed[0] + n])]
            g, a = max(gaps)
            if len(fixed) >= 3 and g <= n / 3 or g < 4:
                break
            span = [(a + k) % n for k in range(g // 3, g - g // 3 + 1)]
            fixed = sorted(set(fixed) | {max(span, key=lambda k: self.soft[way][path[k]])})
        out, seen = [], set()
        for a, b in zip(fixed, fixed[1:] + [fixed[0] + n]):
            part = [path[k % n] for k in range(a, b + 1)]
            pts = self._fine(part, way)
            for p in pts[:-1]:
                k = tuple(np.round(p / (self.size * 1e-7)).astype(np.int64))
                if k in seen:
                    return self.v[path]
                seen.add(k)
                out.append(p)
        return np.array(out)

    def _fine(self, part, way, k=3):
        faces = np.zeros(0, int)
        vs = np.array(part)
        for _ in range(2):
            faces = np.unique(np.concatenate([self.faces[self.fstart[i]:self.fstart[i + 1]] for i in vs.tolist()]))
            vs = np.unique(self.t[faces])
        t = self.t[faces]
        ends = np.stack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]], 1).reshape(-1, 2)
        ends.sort(axis=1)
        ids = self.edge_ids(ends[:, 0], ends[:, 1])
        es, inv = np.unique(ids, return_inverse=True)
        f = (np.arange(k) + 1)[None, :, None] / (k + 1)
        a, b = self.e[es, 0], self.e[es, 1]
        soft = self.soft[way]
        pos = np.concatenate([self.v[vs], (self.v[a][:, None] * (1 - f) + self.v[b][:, None] * f).reshape(-1, 3)])
        sf = np.concatenate([soft[vs], (soft[a][:, None] * (1 - f[..., 0]) + soft[b][:, None] * f[..., 0]).ravel()])
        nv = len(vs)
        corner = np.searchsorted(vs, t)
        on = nv + inv.reshape(-1, 3)[:, :, None] * k + np.arange(k)[None, None]
        pairs = []
        for i in range(3):                       # across the face: from one side to another, or from a corner
            j = (i + 1) % 3
            x, y = np.repeat(on[:, i], k, 1), np.tile(on[:, j], (1, k))
            pairs.append(np.stack([x.ravel(), y.ravel()], 1))
            pairs.append(np.stack([np.repeat(corner[:, (i + 2) % 3], k), on[:, i].ravel()], 1))
        pairs = np.concatenate(pairs)
        w = np.linalg.norm(pos[pairs[:, 0]] - pos[pairs[:, 1]], axis=1) * self.price(sf[pairs].mean(1))
        # along the edges, which may be sharper than the ground around them
        line = np.concatenate([np.searchsorted(vs, a)[:, None], nv + np.arange(len(es) * k).reshape(-1, k),
                               np.searchsorted(vs, b)[:, None]], 1)
        along = np.stack([line[:, :-1].ravel(), line[:, 1:].ravel()], 1)
        wl = np.repeat(self.len[es] / (k + 1) * self.price(self.sharp[way][es]), k + 1)
        pairs, w = np.concatenate([pairs, along]), np.concatenate([w, wl])
        links = [[] for _ in range(len(pos))]
        for (x, y), c in zip(pairs.tolist(), w.tolist()):
            links[x].append((y, c))
            links[y].append((x, c))
        s, g = (int(np.searchsorted(vs, x)) for x in (part[0], part[-1]))
        got = dijkstra(links.__getitem__, s, g)
        return pos[got] if got else self.v[part]

    def line(self, clicks, way):
        """Closed line on the surface through the clicks, as points, and how clear the crease is at each."""
        got = self.through(clicks, way)
        if got is None:
            return None
        pts = self.refine(*got, way)
        clear = np.array([max((float(self.soft[way][i]) for _c, i, _d in self.kd.find_n(Vector(p), 3)), default=0) for p in pts])
        return pts, clear


    def free(self, pts):
        """Whether a cut face inside the line stays clear of the rest of the surface."""
        if self.tree is None:
            self.tree = BVHTree.FromPolygons(self.v.tolist(), self.t.tolist(), all_triangles=True)
        try:
            v, t = skin(pts, True)
        except KlyvError:
            return False
        return not _blocked(pts, v, t, self.tree, self.size)


# ------------------------------------------------------------------------ cut

def embed(bm, pts, size):
    """Make a closed line lying on the surface into edges of the mesh. Returns its vertices and
    edges in order, or None if the line is not on the surface. Faces must be triangles."""
    eps = size * 2e-5
    bm.faces.ensure_lookup_table()
    tree = BVHTree.FromBMesh(bm)
    spots, on_edge, in_face = [], {}, {}
    for p in pts:
        p = Vector(p)
        co, _n, fi, _d = tree.find_nearest(p, eps)
        if co is None:
            return None
        f = bm.faces[fi]
        v = min(f.verts, key=lambda x: (x.co - p).length)
        if (v.co - p).length < eps:
            spots.append(v)
            continue
        for e in f.edges:
            a, b = e.verts
            d = b.co - a.co
            s = (p - a.co).dot(d) / max(d.length_squared, 1e-300)
            if (a.co + d * s - p).length < eps:
                on_edge.setdefault(e, []).append((s, len(spots)))
                break
        else:
            if f in in_face:
                continue
            in_face[f] = (p, len(spots))
        spots.append(None)
    for f, (p, k) in list(in_face.items()):
        new = bmesh.ops.poke(bm, faces=[f])["verts"][0]
        new.co = p
        spots[k] = new
    for e, hits in on_edge.items():
        a, b = e.verts
        done = 0.0
        for s, k in sorted(hits):                # split off what lies before each point
            f = (s - done) / (1 - done)
            e, new = bmesh.utils.edge_split(e, a, f)
            if b not in e.verts:
                e = next(x for x in new.link_edges if b in x.verts)
            spots[k], a, done = new, new, s
    ring = [v for i, v in enumerate(spots) if v is not spots[i - 1]]
    if len(ring) < 3 or len(set(ring)) != len(ring):
        return None
    vs, es = [], []
    for a, b in zip(ring, ring[1:] + ring[:1]):
        e = bm.edges.get((a, b))
        if e is None:
            both = [f for f in a.link_faces if b in f.verts]
            if both:
                bmesh.utils.face_split(both[0], a, b)
                e = bm.edges.get((a, b))
        if e is None:
            return None
        vs.append(a)
        es.append(e)
    bmesh.ops.triangulate(bm, faces=list({f for v in vs for f in v.link_faces if len(f.verts) > 3}))
    return vs, es


def _blocked(line, v, t, tree, size):
    """True if the cut face runs into the model's surface somewhere else than along its own line."""
    kd = KDTree(len(line))                       # right at the line they may graze each other
    for i, x in enumerate(line):
        kd.insert(getattr(x, "co", x), i)
    kd.balance()
    film = BVHTree.FromPolygons(v.tolist(), t.tolist(), all_triangles=True)
    return any(kd.find(v[t[j]].mean(0))[2] > size * .015 for j in {j for _i, j in tree.overlap(film)})


def split(bm, pts, size):
    """Cut a piece exactly along a closed line on its surface and close both sides with the same
    face. Returns (new bmesh, vertices and triangles of the face, went well), or None if the line is not there."""
    new = bm.copy()
    new = fuse(new)
    bmesh.ops.triangulate(new, faces=new.faces[:])
    lay = new.verts.layers.int.get(MAIN) or new.verts.layers.int.new(MAIN)     # before any vertex is held
    ids = new.verts.layers.int.new("klyv_rim")
    got = embed(new, pts, size)
    if got is None:
        new.free()
        return None
    vs, es = got
    v, t = skin([x.co[:] for x in vs], True)
    n = len(vs)
    for x in new.verts:                          # the skin that is cut decides, loose shells follow
        x[lay] = 0
    stack, seen = [vs[0]], {vs[0]}
    while stack:
        x = stack.pop()
        x[lay] = 1
        for e in x.link_edges:
            o = e.other_vert(x)
            if o not in seen:
                seen.add(o)
                stack.append(o)
    tree = BVHTree.FromBMesh(new)
    new.faces.index_update()
    new.faces.ensure_lookup_table()
    clean = not _blocked(vs, v, t, tree, size)
    for i, x in enumerate(vs):
        x[ids] = i + 1
    bmesh.ops.split_edges(new, edges=es)
    open_edges = [e for e in new.edges if e.is_boundary and e.verts[0][ids] and e.verts[1][ids]]
    sides = {}
    for e in open_edges:                         # one rim runs along the line, the other against it
        lp = e.link_loops[0]
        a, b = lp.vert, lp.link_loop_next.vert
        fwd = (a[ids] % n) + 1 == b[ids]
        sides.setdefault(fwd, {}).update({a[ids] - 1: a, b[ids] - 1: b})
    if len(sides) != 2 or any(len(s) != n for s in sides.values()):
        new.free()
        return None
    along = {(int(a), int(b)) for f in t for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0]))}
    same = (0, 1) in along
    for fwd, rim in sides.items():
        verts = [rim[i] for i in range(n)]
        for q in v[n:]:
            x = new.verts.new(q)
            x[lay] = 1
            verts.append(x)
        for f in t.tolist():
            f = [verts[i] for i in (f[::-1] if fwd == same else f)]
            twin = new.faces.get(f)
            if twin is None:
                new.faces.new(f)
            else:                                # the line turns around one triangle: nothing is left of it here
                new.faces.remove(twin)
    for e in [e for e in new.edges if not e.link_faces]:
        new.edges.remove(e)
    for x in [x for x in new.verts if not x.link_edges]:
        new.verts.remove(x)
    new.verts.layers.int.remove(ids)
    new.normal_update()
    return new, v, t, clean
