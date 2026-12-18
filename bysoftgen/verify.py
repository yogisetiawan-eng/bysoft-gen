"""Checks on a written .box file: closed contours, orientation (outer clockwise, holes
counter-clockwise, as in BySoft's own files), lead-in pierce points on the scrap side and
inside the sheet of the part, and process order (holes before the outline)."""
from __future__ import annotations

import gzip
import sys
import xml.etree.ElementTree as ET

import numpy as np
from matplotlib.path import Path as MPath

from .geometry import Contour


def check_box(path):
    root = ET.fromstring(gzip.open(path).read())
    items = []
    for c in root.find("Geometries").findall("Contour"):
        con = Contour([(*map(float, v.get("Location").split()), float(v.get("Bulge", 0)))
                       for v in c.find("Vertices").findall("Vertex")])
        li = c.find("LeadIn")
        items.append(dict(c=con, seg=int(li.get("Segment")), pos=float(li.get("Position")),
                          lead=float(li.find("Shape").get("Length", 0)),
                          order=int(c.find("CuttingTech").get("ProcessOrder"))))
    items.sort(key=lambda d: -d["c"].area())
    outer, holes = items[0], items[1:]
    opath = MPath(outer["c"].sample(0.3))
    problems = []
    if outer["c"].is_ccw():
        problems.append("outer contour is counter-clockwise")
    for k, it in enumerate(items):
        c = it["c"]
        if (c.verts[0][0], c.verts[0][1]) != (c.verts[-1][0], c.verts[-1][1]):
            problems.append(f"contour {k} not closed")
        if k and not c.is_ccw():
            problems.append(f"hole {k} is clockwise")
        p, t = c.point_on(it["seg"], it["pos"])
        left = np.array([-t[1], t[0]])
        pierce = p + left * it["lead"]
        if k == 0:
            if opath.contains_point(pierce):
                problems.append("outer lead-in pierces inside the part")
        else:
            if not MPath(c.sample(0.2)).contains_point(pierce, radius=-1e-6) and \
               not MPath(c.sample(0.2)).contains_point(pierce, radius=1e-6):
                problems.append(f"hole {k} lead-in pierces outside its hole")
    if outer["order"] != max(i["order"] for i in items):
        problems.append("outline is not cut last")
    return dict(file=str(path), name=root.get("Name"), contours=len(items), problems=problems)


if __name__ == "__main__":
    for f in sys.argv[1:]:
        print(check_box(f))
