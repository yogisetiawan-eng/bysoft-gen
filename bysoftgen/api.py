"""High-level jobs shared by the command line and the MCP server."""
from __future__ import annotations

import json
import math
import tempfile
from pathlib import Path

from .box_writer import Template, part_to_box
from .dxf_import import read_dxf, write_dxf
from .geometry import Contour, Part
from .nest import nest, nest_report
from .render import draw_nest, draw_part

PKG_DIR = Path(__file__).resolve().parent.parent
DEFAULT_TEMPLATES = PKG_DIR / "templates"


# ---------------------------------------------------------------- templates
def list_templates(templates_dir=DEFAULT_TEMPLATES):
    out = []
    for p in sorted(Path(templates_dir).glob("*.box")):
        try:
            out.append(Template.load(p).summary())
        except Exception as e:  # a broken template should not hide the others
            out.append(dict(template=p.name, error=str(e)))
    return out


def _template(name_or_path, templates_dir=DEFAULT_TEMPLATES) -> Template:
    p = Path(name_or_path)
    if not p.exists():
        p = Path(templates_dir) / name_or_path
        if p.suffix != ".box":
            p = p.with_suffix(".box")
    if not p.exists():
        raise FileNotFoundError(f"template not found: {name_or_path}. Available: "
                                + ", ".join(t["template"] for t in list_templates(templates_dir)))
    return Template.load(p)


# ---------------------------------------------------------------- parts from geometry specs (for AI design)
def _shape(spec) -> Contour:
    t = spec.get("type", "polygon")
    if t == "circle":
        cx, cy, r = spec["cx"], spec["cy"], spec["d"] / 2
        return Contour([(cx + r, cy, 1.0), (cx - r, cy, 1.0), (cx + r, cy, 0.0)])
    if t == "rect":
        x, y, w, h = spec.get("x", 0), spec.get("y", 0), spec["w"], spec["h"]
        r = min(spec.get("r", 0), w / 2, h / 2)
        if r <= 0:
            return Contour([(x, y, 0), (x + w, y, 0), (x + w, y + h, 0), (x, y + h, 0), (x, y, 0)])
        b = math.tan(math.pi / 8)  # 90-degree corner
        return Contour([(x + r, y, 0), (x + w - r, y, b), (x + w, y + r, 0), (x + w, y + h - r, b),
                        (x + w - r, y + h, 0), (x + r, y + h, b), (x, y + h - r, 0), (x, y + r, b), (x + r, y, 0)])
    if t == "slot":  # obround from centre, overall length, width, angle
        cx, cy, L, W = spec["cx"], spec["cy"], spec["length"], spec["width"]
        a = math.radians(spec.get("angle", 0))
        hl = (L - W) / 2
        ux, uy = math.cos(a), math.sin(a)
        vx, vy = -uy, ux
        r = W / 2
        p1 = (cx - hl * ux - r * vx, cy - hl * uy - r * vy)
        p2 = (cx + hl * ux - r * vx, cy + hl * uy - r * vy)
        p3 = (cx + hl * ux + r * vx, cy + hl * uy + r * vy)
        p4 = (cx - hl * ux + r * vx, cy - hl * uy + r * vy)
        return Contour([(*p1, 0), (*p2, 1.0), (*p3, 0), (*p4, 1.0), (*p1, 0)])
    if t == "polygon":  # [[x, y] or [x, y, bulge], ...], open or closed
        pts = [tuple(v) + (0.0,) * (3 - len(v)) for v in spec["points"]]
        if (pts[0][0], pts[0][1]) != (pts[-1][0], pts[-1][1]):
            pts.append((pts[0][0], pts[0][1], 0.0))
        return Contour([(float(x), float(y), float(b)) for x, y, b in pts])
    raise ValueError(f"unknown shape type {t!r}; use circle, rect, slot or polygon")


def part_from_spec(spec: dict) -> Part:
    """spec = {"name": ..., "outer": shape, "holes": [shape, ...]} with shapes as in _shape()."""
    return Part(spec["name"], _shape(spec["outer"]), [_shape(h) for h in spec.get("holes", [])]).normalized()


def save_spec_as_dxf(spec: dict, path) -> str:
    write_dxf([part_from_spec(spec)], path)
    return str(path)


# ---------------------------------------------------------------- jobs
def load_parts(source) -> tuple[list, dict]:
    """source: a DXF path, or a dict part spec."""
    if isinstance(source, dict):
        return [part_from_spec(source)], dict(parts=1, from_spec=True)
    return read_dxf(source)


def dxf_to_box(dxf_path, template, out_dir, **opts):
    tpl = _template(template)
    parts, report = load_parts(dxf_path)
    out_dir = Path(out_dir)
    files = []
    for p in parts:
        info = part_to_box(p, tpl, out_dir / f"{p.name}.box", **opts)
        draw_part(p, out_dir / f"{p.name}.png")
        info["preview"] = str(out_dir / f"{p.name}.png")
        files.append(info)
    return dict(input_report=report, template=tpl.summary(), parts=files)


def nest_job(items, sheet_w, sheet_h, template, out_dir, *, gap=5.0, margin=10.0, res=None,
             rotations=(0, 90, 180, 270), fill_with=None, max_sheets=20, effort="best"):
    """items: [{"source": dxf path or part spec, "qty": n}, ...]. Writes per-part .box files,
    a DXF and PNG per sheet and nest.json into out_dir."""
    tpl = _template(template)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    parts, qty = [], {}
    for it in items:
        ps, _ = load_parts(it["source"])
        for p in ps:
            parts.append(p)
            qty[p.name] = qty.get(p.name, 0) + int(it.get("qty", 1))
    names = [p.name for p in parts]
    if len(set(names)) != len(names):
        raise ValueError(f"part names must be unique: {names}")
    if fill_with and fill_with not in names:
        raise ValueError(f"fill_with {fill_with!r} is not one of {names}")
    boxes = [part_to_box(p, tpl, out_dir / "parts" / f"{p.name}.box") for p in parts]
    sheets, unplaced, info = nest(parts, qty, sheet_w, sheet_h, gap=gap, margin=margin, res=res,
                                  rotations=tuple(rotations), fill_with=fill_with, max_sheets=max_sheets,
                                  effort=effort)
    rep = nest_report(sheets, parts)
    for k, s in enumerate(sheets, 1):
        write_dxf([p.placed for p in s.placements], out_dir / f"sheet_{k}.dxf", sheet=(sheet_w, sheet_h))
        draw_nest(s, out_dir / f"sheet_{k}.png",
                  f"Sheet {k}: {sheet_w:g} × {sheet_h:g} mm, {tpl.thickness:g} mm {tpl.ref_name('Material')}, "
                  f"{rep[k-1]['total']} parts, {rep[k-1]['utilisation_pct']}% used")
    result = dict(template=tpl.summary(), settings=dict(sheet_mm=[sheet_w, sheet_h], **info, rotations=list(rotations)),
                  part_files=boxes, sheets=rep, unplaced=unplaced,
                  files=dict(sheets_dxf=[str(out_dir / f"sheet_{k}.dxf") for k in range(1, len(sheets) + 1)],
                             previews=[str(out_dir / f"sheet_{k}.png") for k in range(1, len(sheets) + 1)]))
    (out_dir / "nest.json").write_text(json.dumps(result, indent=2, default=float))
    return result
