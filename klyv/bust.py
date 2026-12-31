# SPDX-License-Identifier: GPL-3.0-or-later
"""Find the neck of a bust, and the place where the pin from the base meets the body."""
import math

import numpy as np
from mathutils import Vector

from . import auto
from .auto import SIGN, contours, section
from .core import inside

UP = np.array([0.0, 0.0, 1.0])


def profile(b, n=160):
    """The biggest outline at each height: (height, size, section)."""
    z0, out = b.v[:, 2].min(), []
    for i in range(1, n):
        z = z0 + b.H * i / n
        cs = [k for k in contours(b.v, b.t, b.v[:, 2] - z + 1e-9 * b.H) if SIGN * k["n"][2] > .5]
        if cs:
            k = max(cs, key=lambda c: c["A"])
            out.append((z, math.sqrt(k["A"] / math.pi), k))
    return out


def waists(r):
    """Indices of the narrow places, one for each dip in the profile."""
    out = []
    for i in range(1, len(r) - 1):
        if r[i] > r[i - 1] or r[i] > r[i + 1]:
            continue
        if out and r[out[-1]:i + 1].max() < 1.12 * max(r[out[-1]], r[i]):
            if r[i] < r[out[-1]]:            # the same dip, only deeper
                out[-1] = i
            continue
        out.append(i)
    return [i for i in out if r[:i].max() > 1.12 * r[i] and r[i + 1:].max() > 1.12 * r[i]]


def pick(r, dips, total):
    """Which dip is the pin and which is the neck? Returns (pin, neck), each may be None."""
    best = None
    for a, i in enumerate(dips):
        for j in dips[a + 1:]:
            body, head, base = r[i:j].max(), r[j:].max(), r[:i].max()
            if body < 1.6 * r[i] or body < 1.3 * r[j]:
                continue
            score = math.log(body / r[i]) + math.log(base / r[i]) + math.log(body / r[j]) + math.log(head / r[j])
            if best is None or score > best[0]:
                best = (score, i, j)
    if best:
        _s, i, j = best
        top = i + int(r[i:j].argmax())        # a turned foot may have several: take the one by the body
        return max(k for k in dips if k == i or (i < k < top and r[k] < 1.5 * r[i])), j
    if not dips:
        return None, None
    i = min(dips, key=lambda k: r[k] / min(r[:k].max(), r[k + 1:].max()))
    if i < total * .5 and r[i + 1:].max() > 3 * r[i]:
        return i, None                        # hair or a hood hides the neck
    return None, i


def pin_top(b, solid, k, limit):
    """Follow the pin up to where the body starts around it. Returns (centre, radius)."""
    c, R = k["c"].copy(), k["R"]
    ring = [(math.cos(a * math.pi / 12), math.sin(a * math.pi / 12)) for a in range(24)]

    def free(c):
        r = R * 1.25
        return sum(inside(solid, Vector((c[0] + r * x, c[1] + r * y, c[2]))) for x, y in ring) <= 2

    step = b.H / 250
    while c[2] + step < limit:
        nxt = c + UP * step
        s = section(b.v, b.t, nxt, UP, R, .6, 1.3)
        if s is not None:                     # the pin may lean
            nxt[:2] = s["c"][:2]
        if not free(nxt):
            lo, hi = c, nxt
            for _ in range(7):
                mid = (lo + hi) / 2
                lo, hi = (mid, hi) if free(mid) else (lo, mid)
            c = lo
            break
        c = nxt
    return c - UP * b.H * 1e-3, R


def find(b, solid):
    """Dict with a cut (centre, normal, radius) for each of neck and pin that is found."""
    prof = profile(b)
    if len(prof) < 10:
        return {}
    r = np.array([p[1] for p in prof])
    pin, neck = pick(r, waists(r), len(prof))
    out = {}
    if pin is not None:
        # the chest may hang down around the pin, so its widest place is no limit
        c, R = pin_top(b, solid, prof[pin][2], prof[-1 if neck is None else neck][0])
        out["pin"] = (Vector(c), Vector(UP), R * 1.22)
    if neck is not None:
        k = prof[neck][2]
        k = auto._refine(b.v, b.t, dict(k, n=k["n"] * SIGN))
        n = Vector(k["n"] * SIGN)
        out["neck"] = (Vector(k["c"]), n if n.z > 0 else -n, k["R"] * 1.18)
    return out
