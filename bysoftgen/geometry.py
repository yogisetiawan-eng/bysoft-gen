"""Closed contours made of straight and arc segments, stored the way BySoft stores them:
a list of vertices (x, y, bulge), where the bulge on vertex i describes the segment from
vertex i to vertex i+1 (bulge = tan(arc angle / 4), positive = counter-clockwise, 0 = line).
The last vertex repeats the first."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np


@dataclass
class Contour:
    verts: list  # [(x, y, bulge), ...], closed: last point == first point, last bulge unused

    # ---------- basic measures
    def segments(self):
        v = self.verts
        for i in range(len(v) - 1):
            yield (v[i][0], v[i][1]), (v[i + 1][0], v[i + 1][1]), v[i][2]

    def signed_area(self) -> float:
        """Shoelace on the vertices plus the circular segment of every arc (CCW positive)."""
        a = 0.0
        for (x1, y1), (x2, y2), b in self.segments():
            a += 0.5 * (x1 * y2 - x2 * y1)
            if abs(b) > 1e-12:
                th = 4 * math.atan(b)  # signed included angle
                c = math.hypot(x2 - x1, y2 - y1)
                if c < 1e-12:
                    continue
                r = c / (2 * abs(math.sin(th / 2)))
                a += 0.5 * r * r * (th - math.sin(th))
        return a

    def area(self) -> float:
        return abs(self.signed_area())

    def is_ccw(self) -> bool:
        return self.signed_area() > 0

    def reversed(self) -> "Contour":
        v = self.verts
        pts = [(x, y) for x, y, _ in v][::-1]
        bul = [b for _, _, b in v[:-1]][::-1]
        out = [(pts[i][0], pts[i][1], -bul[i]) for i in range(len(bul))] + [(pts[-1][0], pts[-1][1], 0.0)]
        return Contour(out)

    def oriented(self, ccw: bool) -> "Contour":
        return self if self.is_ccw() == ccw else self.reversed()

    # ---------- sampling
    def sample(self, step: float = 0.5) -> np.ndarray:
        pts = []
        for (x1, y1), (x2, y2), b in self.segments():
            if abs(b) < 1e-12:
                pts.append((x1, y1))
                continue
            th = 4 * math.atan(b)
            c = math.hypot(x2 - x1, y2 - y1)
            r = c / (2 * abs(math.sin(th / 2)))
            cx, cy = arc_center((x1, y1), (x2, y2), b)
            a1 = math.atan2(y1 - cy, x1 - cx)
            n = max(4, int(abs(th) * r / step))
            for k in range(n):
                a = a1 + th * k / n
                pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        pts.append((self.verts[-1][0], self.verts[-1][1]))
        return np.array(pts)

    def bbox(self):
        p = self.sample(0.2)
        return p[:, 0].min(), p[:, 1].min(), p[:, 0].max(), p[:, 1].max()

    def is_circle(self) -> bool:
        return len(self.verts) == 3 and all(abs(abs(v[2]) - 1) < 1e-6 for v in self.verts[:2])

    # ---------- transforms
    def transformed(self, dx=0.0, dy=0.0, rot_deg=0.0) -> "Contour":
        c, s = math.cos(math.radians(rot_deg)), math.sin(math.radians(rot_deg))
        return Contour([(c * x - s * y + dx, s * x + c * y + dy, b) for x, y, b in self.verts])

    def point_on(self, seg: int, t: float):
        """Point and unit tangent at fraction t of segment seg."""
        (x1, y1), (x2, y2), b = list(self.segments())[seg]
        if abs(b) < 1e-12:
            d = np.array([x2 - x1, y2 - y1])
            return np.array([x1, y1]) + t * d, d / np.linalg.norm(d)
        th = 4 * math.atan(b)
        cx, cy = arc_center((x1, y1), (x2, y2), b)
        r = math.hypot(x1 - cx, y1 - cy)
        a = math.atan2(y1 - cy, x1 - cx) + t * th
        p = np.array([cx + r * math.cos(a), cy + r * math.sin(a)])
        tg = np.array([-math.sin(a), math.cos(a)]) * (1 if th > 0 else -1)
        return p, tg


def arc_center(p1, p2, b):
    (x1, y1), (x2, y2) = p1, p2
    th = 4 * math.atan(b)
    c = math.hypot(x2 - x1, y2 - y1)
    r = c / (2 * abs(math.sin(th / 2)))
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
    d = math.sqrt(max(r * r - c * c / 4, 0.0))
    nx, ny = -(y2 - y1) / c, (x2 - x1) / c  # left normal of the chord
    # centre lies left of the chord for a CCW arc under 180 deg, right for one over 180 deg
    s = 1 if (b > 0) == (abs(th) < math.pi) else -1
    return mx + s * d * nx, my + s * d * ny


@dataclass
class Part:
    name: str
    outer: Contour
    holes: list = field(default_factory=list)

    def normalized(self) -> "Part":
        """Outer clockwise and holes counter-clockwise (BySoft's convention with tool
        correction Left), moved so the bounding box starts at (0, 0)."""
        x0, y0, _, _ = self.outer.bbox()
        o = self.outer.oriented(ccw=False).transformed(-x0, -y0)
        hs = [h.oriented(ccw=True).transformed(-x0, -y0) for h in self.holes]
        return Part(self.name, o, hs)

    def transformed(self, dx, dy, rot):
        return Part(self.name, self.outer.transformed(dx, dy, rot), [h.transformed(dx, dy, rot) for h in self.holes])

    @property
    def size(self):
        x0, y0, x1, y1 = self.outer.bbox()
        return x1 - x0, y1 - y0

    @property
    def exterior_area(self):
        return self.outer.area()

    @property
    def effective_area(self):
        return self.outer.area() - sum(h.area() for h in self.holes)
