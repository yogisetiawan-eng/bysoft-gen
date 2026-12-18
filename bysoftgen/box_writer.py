"""Write BySoft 7 part files (.box: gzip-compressed XML) from Parts.

A working .box exported by BySoft is used as the template: its material, machine, gas,
cutting rule set, NC parameter file and advisor settings are copied unchanged, and only
the name, geometry, sizes, areas and weights are replaced. One template therefore stands
for one material + thickness + machine combination (see `templates/`)."""
from __future__ import annotations

import copy
import datetime as dt
import gzip
import math
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .geometry import Contour, Part

BOX_NS = "http://www.bystronic.com/bysoft7/scheme"
ET.register_namespace("box", BOX_NS)
Q = lambda tag: f"{{{BOX_NS}}}{tag}"


def _num(v: float) -> str:
    s = f"{v:.15g}"
    return "0" if s == "-0" else s


@dataclass
class Template:
    path: Path
    root: ET.Element

    @classmethod
    def load(cls, path):
        path = Path(path)
        return cls(path, ET.fromstring(gzip.open(path).read()))

    @property
    def thickness(self) -> float:
        return float(self.root.get("Thickness"))

    @property
    def density(self) -> float:  # kg / mm^3, derived from the template's own area and weight
        r = self.root
        return float(r.get("EffectiveWeight")) / (float(r.get("EffectiveArea")) * self.thickness)

    def ref_name(self, tag) -> str:
        el = self.root.find(tag)
        if el is None:
            return ""
        return el.get(Q("uri")).split("/")[-1].split("#")[0].replace("%20", " ")

    def ref_guid(self, tag) -> str:
        el = self.root.find(tag)
        return el.get(Q("uri")).split("#")[-1] if el is not None else ""

    def summary(self) -> dict:
        return dict(template=self.path.name, material=self.ref_name("Material"), thickness_mm=self.thickness,
                    machine=self.ref_name("CuttingMachine"), gas=self.ref_name("CuttingGasType"),
                    rule_set=self.ref_name("CuttingAdvisorSettings/CuttingRuleSet"),
                    nc_parameter_file=(self.root.get("NcParameterFile") or "").split("\\")[-1],
                    density_kg_m3=round(self.density * 1e9, 1))


# ---------------------------------------------------------------- lead-ins and order
def _lead_for(c: Contour, is_outer: bool, outer_lead: float, hole_lead: float):
    """(segment, position, length) for a straight lead-in that starts on the scrap side."""
    segs = list(c.segments())
    if not is_outer and c.is_circle():
        (x1, y1), (x2, y2), _ = segs[0]
        r = math.hypot(x2 - x1, y2 - y1) / 2
        # small round holes are pierced in the centre (as BySoft does); bigger ones get a normal lead
        return 0, 0.5, round(r, 4) if r <= outer_lead else hole_lead
    lengths = [math.hypot(p2[0] - p1[0], p2[1] - p1[1]) if abs(b) < 1e-12 else -1 for p1, p2, b in segs]
    k = int(np.argmax(lengths))
    if lengths[k] <= 0:  # no straight segment: start on the first arc
        k = 0
    if is_outer:
        return k, 0.5, outer_lead
    x0, y0, x1, y1 = c.bbox()
    return k, 0.5, round(min(hole_lead, 0.45 * min(x1 - x0, y1 - y0)), 3)


def _process_order(holes):
    """Greedy nearest-neighbour route through the holes, starting at the top-right corner."""
    if not holes:
        return []
    cent = np.array([h.sample(1.0)[:-1].mean(0) for h in holes])
    cur = cent[:, 0].max(), cent[:, 1].max()
    left = list(range(len(holes)))
    order = []
    while left:
        j = min(left, key=lambda i: math.hypot(cent[i, 0] - cur[0], cent[i, 1] - cur[1]))
        order.append(j)
        left.remove(j)
        cur = cent[j]
    return order


def _contour_el(c: Contour, lead, order, op_mode):
    el = ET.Element("Contour")
    vs = ET.SubElement(el, "Vertices")
    for i, (x, y, b) in enumerate(c.verts):
        a = {"Location": f"{_num(x)} {_num(y)}"}
        if i < len(c.verts) - 1 and abs(b) > 1e-12:
            a["Bulge"] = _num(b)
        ET.SubElement(vs, "Vertex", a)
    seg, pos, length = lead
    li = ET.SubElement(el, "LeadIn", {"Segment": str(seg), "Position": _num(pos), "Side": "Left"})
    ET.SubElement(li, "Shape", {Q("type"): "StraightLead", "Length": _num(length)})
    lo = ET.SubElement(el, "LeadOut", {"Segment": str(seg), "Position": _num(pos), "Side": "Left"})
    ET.SubElement(lo, "Shape", {Q("type"): "DirectLead"})
    ET.SubElement(el, "CuttingTech", {"ProcessOrder": str(order), "ToolCorrection": "Left",
                                      "OperationModeL": op_mode, "PierceModeL": "Normal"})
    return el


# ---------------------------------------------------------------- writer
def part_to_box(part: Part, template: Template, out_path, *, author="bysoftgen", db_path="IMPORT/BYSOFTGEN",
                outer_lead=5.0, hole_lead=3.0, outer_mode="OpMode1", hole_mode="OpMode4") -> dict:
    p = part.normalized()
    root = copy.deepcopy(template.root)
    t = template.thickness
    sx, sy = p.size
    ext, eff = p.exterior_area, p.effective_area
    rect = sx * sy
    rho = template.density
    now = dt.datetime.now().replace(microsecond=0).isoformat()
    mat_guid = template.ref_guid("Material")
    mach_guid = template.ref_guid("CuttingMachine")

    for k in ("ValidationState", "ValidationStateGeometry", "ValidationStateCutting"):
        root.attrib.pop(k, None)  # let BySoft validate the new part itself
    root.set("Guid", str(uuid.uuid4()))
    root.set("Name", p.name)
    root.set("CreatedAt", now); root.set("ChangedAt", now)
    root.set("CreatedBy", author); root.set("ChangedBy", author)
    root.set("Revision", "1")
    root.set("Properties", f"M|{mat_guid}|{_num(t)}|{_num(round(sx, 4))}|{_num(round(sy, 4))}|{mach_guid}||{_num(round(eff, 3))}")
    root.set("Bounds", f"0 0 {_num(sx)} {_num(sy)}")
    root.set("SizeX", _num(sx)); root.set("SizeY", _num(sy))
    root.set("EffectiveArea", _num(eff)); root.set("EffectiveWeight", _num(eff * t * rho))
    root.set("ExteriorArea", _num(ext)); root.set("ExteriorWeight", _num(ext * t * rho))
    root.set("RectangularArea", _num(rect)); root.set("RectangularWeight", _num(rect * t * rho))
    root.set("Path", db_path)

    geos = root.find("Geometries")
    for ch in list(geos):
        geos.remove(ch)
    order = _process_order(p.holes)
    for n, j in enumerate(order, 1):
        geos.append(_contour_el(p.holes[j], _lead_for(p.holes[j], False, outer_lead, hole_lead), n, hole_mode))
    geos.append(_contour_el(p.outer, _lead_for(p.outer, True, outer_lead, hole_lead), len(order) + 1, outer_mode))

    ET.indent(root, space="\t")
    xml = b'<?xml version="1.0" encoding="utf-8"?>\n' + ET.tostring(root, encoding="utf-8")
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(out_path, "wb", compresslevel=1) as f:
        f.write(xml)
    return dict(file=str(out_path), name=p.name, size_mm=[round(float(sx), 3), round(float(sy), 3)], holes=len(p.holes),
                effective_area_mm2=round(float(eff), 3), weight_kg=round(float(eff * t * rho), 4))


def read_box(path) -> Part:
    """Read the geometry of a .box part back into a Part (outer = largest contour)."""
    root = ET.fromstring(gzip.open(path).read())
    cs = []
    for c in root.find("Geometries").findall("Contour"):
        cs.append(Contour([(*map(float, v.get("Location").split()), float(v.get("Bulge", 0)))
                           for v in c.find("Vertices").findall("Vertex")]))
    cs.sort(key=lambda c: -c.area())
    return Part(root.get("Name"), cs[0], cs[1:])
