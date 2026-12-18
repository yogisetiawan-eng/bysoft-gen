"""Read a flat DXF into Parts (one outer contour plus its holes each).

Lines, arcs, circles, light-weight and 2D polylines (with bulges), splines and ellipses
(flattened to short lines) and block inserts are used. Text, dimensions, hatches and
anything on a layer whose name matches `skip_layers` are ignored. Open chains (bend
lines, centre lines, unfinished geometry) are reported and left out."""
from __future__ import annotations

import math
import re
from pathlib import Path

import ezdxf
import numpy as np
from matplotlib.path import Path as MPath

from .geometry import Contour, Part

DEFAULT_SKIP = r"(?i)(bend|text|dim|mark|etch|engrav|center|centre|hidden|title|border|defpoints)"
TOL = 0.01  # mm, endpoint joining tolerance
UNIT_SCALE = {0: 1.0, 1: 25.4, 2: 304.8, 4: 1.0, 5: 10.0, 6: 1000.0}  # $INSUNITS -> mm


def _entity_segments(e, flat_tol):
    """Yield (p1, p2, bulge) for one DXF entity."""
    t = e.dxftype()
    if t == "LINE":
        s, en = e.dxf.start, e.dxf.end
        yield (s.x, s.y), (en.x, en.y), 0.0
    elif t == "ARC":
        c, r = e.dxf.center, e.dxf.radius
        a1, a2 = math.radians(e.dxf.start_angle), math.radians(e.dxf.end_angle)
        sweep = (a2 - a1) % (2 * math.pi) or 2 * math.pi
        p1 = (c.x + r * math.cos(a1), c.y + r * math.sin(a1))
        if sweep > math.pi * 1.999:  # full circle drawn as an arc
            mid = (c.x - r * math.cos(a1), c.y - r * math.sin(a1))
            yield p1, mid, 1.0
            yield mid, p1, 1.0
            return
        p2 = (c.x + r * math.cos(a2), c.y + r * math.sin(a2))
        yield p1, p2, math.tan(sweep / 4)
    elif t == "CIRCLE":
        c, r = e.dxf.center, e.dxf.radius
        yield (c.x + r, c.y), (c.x - r, c.y), 1.0
        yield (c.x - r, c.y), (c.x + r, c.y), 1.0
    elif t == "LWPOLYLINE":
        pts = list(e.get_points("xyb"))
        n = len(pts)
        rng = range(n) if e.closed else range(n - 1)
        for i in rng:
            x1, y1, b = pts[i]
            x2, y2, _ = pts[(i + 1) % n]
            yield (x1, y1), (x2, y2), b
    elif t == "POLYLINE" and e.is_2d_polyline:
        vs = list(e.vertices)
        n = len(vs)
        rng = range(n) if e.is_closed else range(n - 1)
        for i in rng:
            a, b_ = vs[i], vs[(i + 1) % n]
            yield (a.dxf.location.x, a.dxf.location.y), (b_.dxf.location.x, b_.dxf.location.y), a.dxf.bulge
    elif t in ("SPLINE", "ELLIPSE"):
        pts = [(p.x, p.y) for p in e.flattening(flat_tol)]
        for i in range(len(pts) - 1):
            yield pts[i], pts[i + 1], 0.0


def _collect(msp, skip_re, flat_tol):
    segs = []
    for e in msp:
        if skip_re and skip_re.search(e.dxf.get("layer", "0") or "0"):
            continue
        if e.dxftype() == "INSERT":
            segs += _collect(e.virtual_entities(), skip_re, flat_tol)
            continue
        for p1, p2, b in _entity_segments(e, flat_tol):
            if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) > 1e-9:
                segs.append((p1, p2, b))
    return segs


def _chain(segs, tol=TOL):
    """Join segments end to end into closed contours. Returns (contours, open_chains)."""
    unused = list(range(len(segs)))
    starts = np.array([s[0] for s in segs]) if segs else np.zeros((0, 2))
    ends = np.array([s[1] for s in segs]) if segs else np.zeros((0, 2))
    used = np.zeros(len(segs), bool)
    closed, open_chains = [], []
    for i0 in unused:
        if used[i0]:
            continue
        used[i0] = True
        p_first, p_cur, b0 = segs[i0]
        verts = [(p_first[0], p_first[1], b0)]
        while True:
            if math.hypot(p_cur[0] - p_first[0], p_cur[1] - p_first[1]) < tol and len(verts) > 1:
                verts.append((p_first[0], p_first[1], 0.0))
                closed.append(Contour(verts))
                break
            free = ~used
            ds = np.hypot(*(starts - p_cur).T); ds[~free] = np.inf
            de = np.hypot(*(ends - p_cur).T); de[~free] = np.inf
            js, je = int(np.argmin(ds)) if len(ds) else -1, int(np.argmin(de)) if len(de) else -1
            if js >= 0 and ds[js] < tol and (je < 0 or ds[js] <= de[je]):
                used[js] = True
                p1, p2, b = segs[js]
                verts.append((p_cur[0], p_cur[1], b))
                p_cur = p2
            elif je >= 0 and de[je] < tol:
                used[je] = True
                p1, p2, b = segs[je]
                verts.append((p_cur[0], p_cur[1], -b))  # walked backwards
                p_cur = p1
            else:
                verts.append((p_cur[0], p_cur[1], 0.0))
                open_chains.append(verts)
                break
        # first vertex bulge sits on verts[0]; later vertices were appended with the bulge of
        # the segment that starts there, so shift: vertex k carries bulge of segment k
    fixed = []
    for c in closed:
        v = c.verts
        # v[0] = (start, b_seg0); v[k] = (start of seg k, b_seg k) for k >= 1 -> already right
        fixed.append(Contour(v))
    return fixed, open_chains


def read_dxf(path, skip_layers: str | None = DEFAULT_SKIP, flat_tol: float = 0.01, scale: float | None = None):
    """Return (parts, report) from a flat DXF."""
    doc = ezdxf.readfile(str(path))
    if scale is None:
        scale = UNIT_SCALE.get(doc.header.get("$INSUNITS", 4), 1.0)
    skip_re = re.compile(skip_layers) if skip_layers else None
    segs = _collect(doc.modelspace(), skip_re, flat_tol)
    if scale != 1.0:
        segs = [((a[0] * scale, a[1] * scale), (b[0] * scale, b[1] * scale), bl) for a, b, bl in segs]
    contours, open_chains = _chain(segs)
    contours = [c for c in contours if c.area() > 1e-3]
    parts = build_parts(contours, Path(path).stem)
    report = dict(segments=len(segs), closed_contours=len(contours), open_chains=len(open_chains),
                  parts=len(parts), scale_to_mm=scale)
    return parts, report


def build_parts(contours, stem):
    """Nesting depth decides the role: even depth = outer contour of a part, odd = hole."""
    contours = sorted(contours, key=lambda c: -c.area())
    polys = [MPath(c.sample(0.5)) for c in contours]
    probe = [c.sample(0.5)[0] for c in contours]
    parent = [-1] * len(contours)
    depth = [0] * len(contours)
    for i in range(len(contours)):
        for j in range(i - 1, -1, -1):  # smallest larger contour containing it
            if polys[j].contains_point(probe[i], radius=1e-6) or polys[j].contains_point(probe[i], radius=-1e-6):
                parent[i] = j
                depth[i] = depth[j] + 1
                break
    outers = [i for i in range(len(contours)) if depth[i] % 2 == 0]
    parts = []
    for n, i in enumerate(outers, 1):
        holes = [contours[k] for k in range(len(contours)) if parent[k] == i and depth[k] % 2 == 1]
        name = stem if len(outers) == 1 else f"{stem}_{n}"
        parts.append(Part(name, contours[i], holes).normalized())
    return parts


def write_dxf(parts_with_xform, path, sheet=None):
    """Write parts (already placed) to a DXF, one layer per part name. `sheet` = (w, h)."""
    doc = ezdxf.new(setup=True)
    doc.header["$INSUNITS"] = 4
    msp = doc.modelspace()
    if sheet:
        msp.add_lwpolyline([(0, 0), (sheet[0], 0), (sheet[0], sheet[1]), (0, sheet[1])], close=True,
                           dxfattribs={"layer": "SHEET", "color": 8})
    for p in parts_with_xform:
        for c in [p.outer, *p.holes]:
            msp.add_lwpolyline([(x, y, b) for x, y, b in c.verts[:-1]], format="xyb", close=True,
                               dxfattribs={"layer": p.name})
    doc.saveas(str(path))
