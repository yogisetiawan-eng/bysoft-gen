"""True-shape nesting on a raster: parts are drawn into a grid at `res` mm per cell and placed
one by one at the left-most, then lowest free position (so the used strip of the sheet stays
as short as possible and the rest stays one clean remnant). Rotations are tried in 90-degree
steps. Holes stay free, so small parts can drop into the holes of big ones.

It is a planning nest: BySoft can still re-nest the plan with its own engine."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from matplotlib.path import Path as MPath
from scipy.ndimage import binary_dilation
from scipy.signal import fftconvolve

from .geometry import Part


@dataclass
class Placement:
    part: str
    x: float  # mm, lower-left of the rotated part's bounding box on the sheet
    y: float
    rot: int  # degrees CCW
    placed: Part = None

    def as_dict(self):
        return dict(part=self.part, x=round(self.x, 3), y=round(self.y, 3), rotation=self.rot)


@dataclass
class Sheet:
    width: float
    height: float
    placements: list = field(default_factory=list)

    def utilisation(self, parts_by_name):
        used = sum(parts_by_name[p.part].effective_area for p in self.placements)
        return used / (self.width * self.height)

    def used_length(self):
        if not self.placements:
            return 0.0
        return max(p.placed.outer.bbox()[2] for p in self.placements)


def _oriented(part: Part, rot: int) -> Part:
    q = part.normalized().transformed(0, 0, rot)
    x0, y0, _, _ = q.outer.bbox()
    return q.transformed(-x0, -y0, 0)


def _raster(part: Part, res: float) -> np.ndarray:
    w, h = part.size
    nx, ny = int(math.ceil(w / res)) + 1, int(math.ceil(h / res)) + 1
    xs = (np.arange(nx) + 0.5) * res
    ys = (np.arange(ny) + 0.5) * res
    X, Y = np.meshgrid(xs, ys)
    pts = np.c_[X.ravel(), Y.ravel()]
    m = MPath(part.outer.sample(res / 2)).contains_points(pts)
    for hl in part.holes:
        m &= ~MPath(hl.sample(res / 2)).contains_points(pts)
    m = m.reshape(ny, nx)
    # cell-centre test misses cells the edge only grazes: grow by one cell to stay safe
    return binary_dilation(m, iterations=1) | m


def _disk(r_cells: int):
    r = max(r_cells, 0)
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    return (xx * xx + yy * yy) <= r * r


def _nest_once(parts, quantities, sheet_w, sheet_h, *, gap, margin, res, rotations, max_sheets, fill_with,
               prefer="left", shapes_cache=None):
    by_name = {p.name: p for p in parts}
    W, H = int(math.floor(sheet_w / res)), int(math.floor(sheet_h / res))
    # both masks are already grown by about one cell, so one cell less of dilation still keeps the gap;
    # measure_clearance() checks the real gap on the finished nest
    g = max(int(math.ceil(gap / res)) - 1, 0)
    mcells = int(math.ceil(margin / res))

    shapes = shapes_cache if shapes_cache is not None else {}  # (name, rot) -> (Part, mask, dilated mask)
    for p in parts:
        for r in rotations:
            if (p.name, r) in shapes:
                continue
            q = _oriented(p, r)
            m = _raster(q, res)
            md = binary_dilation(np.pad(m, g), structure=_disk(g)) if g > 0 else m
            shapes[(p.name, r)] = (q, m, md)

    queue = []
    for name, n in sorted(quantities.items(), key=lambda kv: -by_name[kv[0]].exterior_area):
        queue += [name] * int(n)

    def new_sheet():
        occ = np.zeros((H, W), bool)
        occ[:mcells, :] = occ[-mcells:, :] = True if mcells else False
        if mcells:
            occ[:, :mcells] = True
            occ[:, -mcells:] = True
        return Sheet(sheet_w, sheet_h), occ

    def try_place(occ, name):
        best = None
        occ_f = occ.astype(np.float32)
        for r in rotations:
            q, m, md = shapes[(name, r)]
            h, w = m.shape
            if h > H or w > W:
                continue
            conv = fftconvolve(occ_f, m[::-1, ::-1].astype(np.float32), mode="valid")
            free = conv < 0.5
            if not free.any():
                continue
            cols = np.where(free.any(axis=0))[0]
            j = cols[0]
            i = np.where(free[:, j])[0][0]
            key = (j + w, i) if prefer == "left" else (i + h, j)  # fill along X, or row by row
            if best is None or key < best[0]:
                best = (key, r, i, j)
        return best

    def commit(sheet, occ, name, r, i, j):
        q, m, md = shapes[(name, r)]
        x, y = j * res, i * res
        sheet.placements.append(Placement(name, x, y, r, q.transformed(x, y, 0)))
        h, w = md.shape
        i0, j0 = i - g, j - g
        a0, b0 = max(i0, 0), max(j0, 0)
        a1, b1 = min(i0 + h, H), min(j0 + w, W)
        occ[a0:a1, b0:b1] |= md[a0 - i0:a1 - i0, b0 - j0:b1 - j0]

    sheets, unplaced = [], []
    sheet, occ = new_sheet()
    sheets.append(sheet)
    pending = list(queue)
    while pending:
        name = pending.pop(0)
        best = try_place(occ, name)
        if best is None:
            if not sheet.placements or len(sheets) >= max_sheets:
                unplaced.append(name)
                continue
            sheet, occ = new_sheet()
            sheets.append(sheet)
            best = try_place(occ, name)
            if best is None:
                unplaced.append(name)
                continue
        _, r, i, j = best
        commit(sheet, occ, name, r, i, j)

    if fill_with:
        while True:
            best = try_place(occ, fill_with)
            if best is None:
                break
            _, r, i, j = best
            commit(sheet, occ, fill_with, r, i, j)
    return sheets, unplaced, dict(res_mm=res, gap_mm=gap, margin_mm=margin, strategy=f"{prefer}, rotations {list(rotations)}")


def nest(parts: list, quantities: dict, sheet_w: float, sheet_h: float, *, gap: float = 5.0, margin: float = 10.0,
         res: float | None = None, rotations=(0, 90, 180, 270), max_sheets: int = 20, fill_with: str | None = None,
         effort: str = "best"):
    """Place parts on as few sheets as needed.

    quantities: {part_name: count}. fill_with: optional part name to repeat until the last
    sheet is full (the "auto array" mode). effort "best" tries several strategies (fill along
    X or row by row; free rotation, or every copy at 0 or at 90 degrees, which gives tidy
    arrays) and keeps the best; "fast" runs one. Returns (sheets, unplaced, info)."""
    if res is None:
        res = 1.0 if sheet_w * sheet_h <= 1.0e6 else 2.0
    rots = tuple(rotations)
    rot_sets = [rots]
    if effort == "best" and len(rots) > 1:
        rot_sets += [r for r in [(0, 180), (90, 270)] if set(r) <= set(rots) and r != rots]
    prefs = ["left", "bottom"] if effort == "best" else ["left"]
    cache, best, tried = {}, None, []
    for rs in rot_sets:
        for pref in prefs:
            out = _nest_once(parts, quantities, sheet_w, sheet_h, gap=gap, margin=margin, res=res, rotations=rs,
                             max_sheets=max_sheets, fill_with=fill_with, prefer=pref, shapes_cache=cache)
            sheets, unplaced, info = out
            by = {p.name: p for p in parts}
            placed_area = sum(by[p.part].effective_area for s in sheets for p in s.placements)
            last = sheets[-1]
            # fewer unplaced, fewer sheets, more parts/area, then shortest strip used on the last sheet
            score = (len(unplaced), len(sheets), -placed_area, last.used_length())
            tried.append(dict(strategy=info["strategy"], sheets=len(sheets), unplaced=len(unplaced),
                              placed_area_mm2=round(placed_area), last_sheet_used_mm=round(last.used_length(), 1)))
            if best is None or score < best[0]:
                best = (score, out)
    sheets, unplaced, info = best[1]
    info["strategies_tried"] = tried
    return sheets, unplaced, info


def nest_report(sheets, parts):
    by_name = {p.name: p for p in parts}
    out = []
    for k, s in enumerate(sheets, 1):
        counts = {}
        for p in s.placements:
            counts[p.part] = counts.get(p.part, 0) + 1
        out.append(dict(sheet=k, size_mm=[s.width, s.height], parts=counts, total=len(s.placements),
                        **measure_clearance(s),
                        utilisation_pct=round(100 * s.utilisation(by_name), 1),
                        used_length_mm=round(s.used_length(), 1),
                        placements=[p.as_dict() for p in s.placements]))
    return out


def measure_clearance(sheet, step=0.5):
    """Smallest real distance between any two placed parts, and from any part to the sheet edge (mm)."""
    from scipy.spatial import cKDTree
    outlines = []
    for k, p in enumerate(sheet.placements):
        pts = np.vstack([p.placed.outer.sample(step)] + [h.sample(step) for h in p.placed.holes])
        outlines.append(pts)
    edge = min(min(o[:, 0].min(), o[:, 1].min(), sheet.width - o[:, 0].max(), sheet.height - o[:, 1].max())
               for o in outlines) if outlines else float("nan")
    gap = float("inf")
    trees = [cKDTree(o) for o in outlines]
    boxes = [(o[:, 0].min(), o[:, 1].min(), o[:, 0].max(), o[:, 1].max()) for o in outlines]
    for a in range(len(outlines)):
        for b in range(a + 1, len(outlines)):
            A, B = boxes[a], boxes[b]
            if A[0] - B[2] > gap or B[0] - A[2] > gap or A[1] - B[3] > gap or B[1] - A[3] > gap:
                continue
            d, _ = trees[b].query(outlines[a], k=1)
            gap = min(gap, float(d.min()))
    return dict(min_gap_mm=round(gap, 2) if gap != float("inf") else None, min_edge_mm=round(float(edge), 2))
