# SPDX-License-Identifier: GPL-3.0-or-later
"""Find head, arms and legs on a standing figure and place one cut on each."""
import math

import numpy as np
from mathutils import Vector

from . import auto
from .auto import SIGN, contours, geodesic, section
from .core import labels, mesh_arrays

_cache = {}


class Body:
    """Light copy of the model with everything needed to measure along its surface."""

    def __init__(self, mesh):
        self.v, self.t, self.e = v, t, e = mesh
        w = np.linalg.norm(v[e[:, 0]] - v[e[:, 1]], axis=1)
        self.nbr = [[] for _ in v]
        for (i, j), x in zip(e.tolist(), w.tolist()):
            self.nbr[i].append((j, x))
            self.nbr[j].append((i, x))
        ta = np.linalg.norm(np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]]), axis=1) / 2
        self.area = np.bincount(t.ravel(), np.repeat(ta / 3, 3), len(v))
        self.deg = np.maximum(np.bincount(e.ravel(), minlength=len(v)), 1)
        self.H = float(np.ptp(v[:, 2]))

    def dist(self, src):
        return geodesic(self.v, self.nbr, int(src))

    def smooth(self, d, n=6):
        e, N = self.e, len(d)
        for _ in range(n):
            acc = np.bincount(e[:, 0], d[e[:, 1]], N) + np.bincount(e[:, 1], d[e[:, 0]], N)
            d = .5 * d + .5 * acc / self.deg
        return d


def find_tips(b):
    """Ends of the body: vertices that are far from everything else around them."""
    N = len(b.v)
    src = int(np.linalg.norm(b.v - b.v.mean(0), axis=1).argmin())
    near = b.dist(src)
    total, first = np.zeros(N), near
    for _ in range(24):                      # spread sources evenly over the surface
        d = b.dist(near.argmax())
        near = np.minimum(near, d)
        total += d
    base = int(total.argmin())
    total = b.smooth(total, 3)
    dbase = b.dist(base)
    order, tips = np.argsort(-total), []
    nb = [np.array([j for j, _w in x]) for x in b.nbr]
    for i in order:
        if len(tips) >= 14:
            break
        if len(nb[i]) == 0 or total[nb[i]].max() > total[i]:
            continue
        d = b.dist(i)
        if any(d[t] < .13 * b.H for t, _d in tips):
            continue
        tips.append((int(i), d))
    return tips, base, dbase


def trace(b, tip, d, base):
    """Follow a limb from its tip towards the body. Returns a list of cross sections."""
    f = b.smooth(d)
    stop, step = f[base], b.H / 90
    out, lv = [], step * 1.5
    total = b.area.sum()
    while lv < stop:
        g = f - lv + 1e-9 * b.H
        cs = contours(b.v, b.t, g)
        if cs:
            k = max(cs, key=lambda c: c["L"])
            out.append(dict(lv=lv, L=k["L"], c=k["c"], n=k["n"] * SIGN, R=k["R"],
                            area=b.area[g < 0].sum() / total))
        lv += step
    return out


def limb_end(b, tr):
    """Index where the limb runs into the body: the sharpest lasting growth of the outline."""
    L = np.array([k["L"] for k in tr])
    n = len(L)
    w = max(3, int(round(.06 * b.H / (tr[1]["lv"] - tr[0]["lv"])))) if n > 1 else 3
    best = None
    for i in range(3, n - 2):
        if tr[i]["lv"] < .13 * b.H:
            continue
        ratio = L[i + 2:i + 2 + w].min() / np.median(L[max(0, i - w):i + 1])
        if ratio > 1.3 and (best is None or ratio > best[0]):
            best = (ratio, i)
    if best is None:
        return None
    i = best[1]
    ref = np.median(L[max(0, i - w):i + 1])
    while i > 3 and L[i] > 1.2 * ref:          # step back to before the growth starts
        i -= 1
    return i


def leg_end(b, tr, other):
    """The way along the skin between the feet turns at the crotch, so half of it is one leg."""
    lv = other / 2
    return max((i for i, k in enumerate(tr) if k["lv"] <= lv), default=None)


def neck(b, tr):
    """Index of the narrowest outline below the widest part of the head."""
    L = np.array([k["L"] for k in tr])
    best, top = None, 0.0
    for i in range(len(L)):
        if tr[i]["area"] > .4 or L[i] > 3 * b.H:
            break
        top = max(top, L[i])
        if L[i] > 1.35 * (L[best] if best is not None else 1e18):
            break                            # out on the shoulders
        if tr[i]["area"] > .015 and L[i] < .97 * top and (best is None or L[i] < L[best]):
            best = i
    return best if best is not None else limb_end(b, tr)


def measure(obj, depsgraph):
    """The light copy of any model, kept until the model changes."""
    key = (obj.name, len(obj.data.vertices), tuple(x for r in obj.matrix_world for x in r))
    if _cache.get("key") != key:
        body = Body(auto.proxy(obj, depsgraph, 12000))
        _cache.clear()
        _cache.update(key=key, body=body)
    return _cache["body"]


def analyse(obj, depsgraph):
    """Dict of limbs: head, arm1, arm2, leg1, leg2, each with its cross sections."""
    b = measure(obj, depsgraph)
    if "limbs" in _cache:
        return b, _cache["limbs"]
    tips, base, dbase = find_tips(b)
    v, H = b.v, b.H
    z0 = v[:, 2].min()
    limbs = {}

    # legs: the two low ends that are furthest apart along the surface
    low = [t for t in tips if v[t[0], 2] < z0 + .22 * H]
    pair = max(((x, y) for i, x in enumerate(low) for y in low[:i]),
               key=lambda p: p[0][1][p[1][0]] - .3 * abs(v[p[0][0], 2] - v[p[1][0], 2]), default=None)
    if pair and pair[0][1][pair[1][0]] < .45 * H:
        pair = None                         # joined at the feet, for example by a base
    feet = list(pair) if pair else []
    # head: high up and close to the middle of the body
    trunk = v[dbase < .16 * H].mean(0)
    mid = trunk[:2]
    top = [t for t in tips if v[t[0], 2] > z0 + .55 * H]
    column = np.linalg.norm(v[:, :2] - mid, axis=1) < .13 * H
    if column.any():
        i = int(np.where(column, v[:, 2], -1e30).argmax())
        top.append((i, b.dist(i)))
    head = max(top, key=lambda t: v[t[0], 2] - 1.1 * np.linalg.norm(v[t[0], :2] - mid), default=None)
    used = feet + ([head] if head else [])
    if head:
        tr = trace(b, head[0], head[1], base)
        i = neck(b, tr)
        if i is not None:
            limbs["head"] = dict(tr=tr, end=i, tip=head[0])
    for f in feet:
        tr = trace(b, f[0], f[1], base)
        i = leg_end(b, tr, f[1][(feet[0] if f is feet[1] else feet[1])[0]])
        if i is not None:
            limbs[f"leg{1 + ('leg1' in limbs)}"] = dict(tr=tr, end=i, x=v[f[0], 0], tip=f[0])
    # arms: the longest slim limbs among the other ends, one per side
    arms = []
    for t in tips:
        if any(u[1][t[0]] < .2 * H for u in used):
            continue
        tr = trace(b, t[0], t[1], base)
        i = limb_end(b, tr)
        if i is None or tr[i]["lv"] < .16 * H or tr[i]["c"][2] < z0 + .58 * H:
            continue
        arms.append(dict(tr=tr, end=i, x=v[t[0], 0], d=t[1], tip=t[0], len=tr[i]["lv"]))
    # a hand and the weapon in it are close along the skin, two hands are not
    pair = max(((x, y) for i, x in enumerate(arms) for y in arms[:i]),
               key=lambda p: p[0]["d"][p[1]["tip"]], default=None)
    if pair and pair[0]["d"][pair[1]["tip"]] > .5 * H:
        across = pair[0]["d"][pair[1]["tip"]] / 2 - .1 * H      # not further in than the shoulders
        for a in pair:
            a["end"] = min(a["end"], max(i for i, k in enumerate(a["tr"]) if i < 4 or k["lv"] <= across))
        got = list(pair)
    else:
        got = sorted(arms, key=lambda a: -a["len"])[:1]
    for i, a in enumerate(got):
        limbs[f"arm{i + 1}"] = a
    for kind in ("arm", "leg"):             # number 1 is always the one furthest to -X
        one, two = limbs.get(kind + "1"), limbs.get(kind + "2")
        if one and two and one["x"] > two["x"]:
            limbs[kind + "1"], limbs[kind + "2"] = two, one
    _cache["limbs"] = limbs
    return b, limbs


def place(b, limb, pos):
    """Cut on a limb. pos 0 is at the body, 1 at the tip. Returns (centre, normal, radius)."""
    tr, end = limb["tr"], limb["end"]
    lv = tr[end]["lv"] * (1 - pos)
    order = sorted(range(end + 1), key=lambda i: (abs(tr[i]["lv"] - lv), i))
    for i in order[:max(6, end // 2)]:
        k = tr[i]
        # the limb's own direction, from the sections around this one
        lo, hi = tr[max(0, i - 4)], tr[min(end, i + 4)]
        axis = hi["c"] - lo["c"]
        axis /= np.linalg.norm(axis) or 1
        n = k["n"] if k["n"] @ axis > 0 else -k["n"]
        n = n + axis
        n /= np.linalg.norm(n) or 1
        s = section(b.v, b.t, k["c"], n, k["R"], .5, 1.45)
        if s is None:
            continue
        best = s
        rnd, amp = np.random.default_rng(1), .16
        for _ in range(50):                  # tilt a little towards the shortest outline
            m = best["n"] * SIGN + rnd.normal(0, amp, 3)
            m /= np.linalg.norm(m)
            if m @ n < .85:
                continue
            q = section(b.v, b.t, s["c"], m, s["R"], .6, 1.3)
            if q and q["L"] < best["L"] * .998:
                best = q
            else:
                amp *= .96
        return Vector(best["c"]), Vector(best["n"] * SIGN), best["R"] * 1.18
    return None


def cut_at(b, point, inward):
    """Shortest cut around the model under a clicked point. Returns (centre, normal, radius)."""
    from mathutils.bvhtree import BVHTree
    v, t = b.v, b.t
    tree = BVHTree.FromPolygons(v.tolist(), t.tolist(), all_triangles=True)
    p, d = Vector(point), Vector(inward).normalized()
    near, no, _i, _d = tree.find_nearest(p)
    d = (-no + d * .3).normalized()
    hit = tree.ray_cast(near + d * b.H * 2e-3, d)[0]
    if hit is None:
        return None
    c = np.array((near + hit) / 2)
    best = None
    for i in range(160):                     # directions spread evenly over a half sphere
        z = (i + .5) / 160
        a = i * 2.399963
        r = math.sqrt(1 - z * z)
        n = np.array([r * math.cos(a), r * math.sin(a), z])
        for k in contours(v, t, (v - c) @ n + 1e-9 * b.H):
            rel = np.linalg.norm(k["c"] - c)
            if SIGN * (k["n"] @ n) > .5 and rel < k["R"] * .8 and (best is None or k["L"] < best["L"]):
                if (np.linalg.norm(np.array(near) - k["c"])) < k["R"] * 1.6:
                    best = k
    if best is None:
        return None
    best = auto._refine(v, t, dict(best, n=best["n"] * SIGN))
    n = Vector(best["n"] * SIGN)
    return Vector(best["c"]), n, best["R"] * 1.18
