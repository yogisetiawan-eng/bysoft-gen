"""Command line:

  bysoftgen templates
  bysoftgen part  bracket.dxf --template AW5754_3mm_N2_ByAutonom3015 --out out/
  bysoftgen nest  bracket.dxf:10 panel.dxf:4 --sheet 3000x1500 --template ... --out job1/ [--fill bracket]
"""
from __future__ import annotations

import argparse
import json

from . import api


def main(argv=None):
    ap = argparse.ArgumentParser(prog="bysoftgen", description="DXF -> BySoft 7 laser parts and nests")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("templates", help="list material/machine templates")
    p = sub.add_parser("part", help="convert a flat DXF to .box part file(s)")
    p.add_argument("dxf"); p.add_argument("--template", required=True); p.add_argument("--out", default="out")
    n = sub.add_parser("nest", help="convert and nest several DXFs on a sheet")
    n.add_argument("items", nargs="+", help="file.dxf[:qty]")
    n.add_argument("--sheet", required=True, help="WxH in mm, e.g. 3000x1500")
    n.add_argument("--template", required=True); n.add_argument("--out", default="nest_out")
    n.add_argument("--gap", type=float, default=5.0); n.add_argument("--margin", type=float, default=10.0)
    n.add_argument("--res", type=float, default=None, help="raster cell in mm (default 1 or 2)")
    n.add_argument("--no-rotate", action="store_true", help="keep parts at 0 degrees (grain direction)")
    n.add_argument("--fill", default=None, help="part name to repeat until the sheet is full")
    a = ap.parse_args(argv)

    if a.cmd == "templates":
        print(json.dumps(api.list_templates(), indent=2))
    elif a.cmd == "part":
        print(json.dumps(api.dxf_to_box(a.dxf, a.template, a.out), indent=2, default=float))
    else:
        items = []
        for it in a.items:
            path, _, q = it.partition(":")
            items.append(dict(source=path, qty=int(q or 1)))
        w, h = (float(v) for v in a.sheet.lower().split("x"))
        r = api.nest_job(items, w, h, a.template, a.out, gap=a.gap, margin=a.margin, res=a.res,
                         rotations=(0,) if a.no_rotate else (0, 90, 180, 270), fill_with=a.fill)
        print(json.dumps({k: v for k, v in r.items() if k != "sheets"} |
                         {"sheets": [{k: v for k, v in s.items() if k != "placements"} for s in r["sheets"]]},
                         indent=2, default=float))


if __name__ == "__main__":
    main()
