"""MCP server: lets any MCP-capable AI (Claude Desktop, Claude Code, Cursor, ...) turn a flat
DXF or a part described in JSON into BySoft laser part files and a nest.

Run:  python -m bysoftgen.mcp_server        (stdio transport)
All paths are paths on the computer where this server runs."""
from __future__ import annotations

import logging
import os
from pathlib import Path

try:  # MCP Python SDK 2.x
    from mcp.server.mcpserver import MCPServer as _Server
except ImportError:  # SDK 1.x
    from mcp.server.fastmcp import FastMCP as _Server

from . import api

OUT_ROOT = Path(os.environ.get("BYSOFTGEN_OUT", Path.home() / "bysoftgen_jobs"))
TEMPLATES = Path(os.environ.get("BYSOFTGEN_TEMPLATES", api.DEFAULT_TEMPLATES))

logging.getLogger("ezdxf").setLevel(logging.WARNING)  # stdout/stderr noise off for stdio transport
mcp = _Server("bysoftgen")

SHAPES_HELP = (
    "Shapes: {type:'rect', x, y, w, h, r?} | {type:'circle', cx, cy, d} | "
    "{type:'slot', cx, cy, length, width, angle?} | {type:'polygon', points:[[x,y,bulge?],...]} "
    "where bulge = tan(arc angle/4), positive = counter-clockwise. Units mm."
)


def _out(job: str) -> Path:
    p = OUT_ROOT / job
    p.mkdir(parents=True, exist_ok=True)
    return p


@mcp.tool()
def list_templates() -> list:
    """List the material + thickness + machine templates. Every part is written with one of
    them; pick the one that matches the sheet you will cut."""
    return api.list_templates(TEMPLATES)


@mcp.tool()
def inspect_dxf(dxf_path: str) -> dict:
    """Read a flat DXF and report the parts found (size, holes, area) without writing files.
    Use it to check a DXF before converting: open chains usually mean gaps in the outline."""
    parts, rep = api.read_dxf(dxf_path)
    return dict(report=rep, parts=[dict(name=p.name, size_mm=[round(float(v), 3) for v in p.size],
                                        holes=len(p.holes), effective_area_mm2=round(float(p.effective_area), 2))
                                   for p in parts])


@mcp.tool()
def dxf_to_box(dxf_path: str, template: str, job: str = "parts") -> dict:
    """Convert a flat DXF into BySoft 7 part file(s) (.box) using a template from list_templates.
    Files go to <BYSOFTGEN_OUT>/<job>/. Open them in BySoft to cut-check and nest."""
    return api.dxf_to_box(dxf_path, template, _out(job))


@mcp.tool(description="Create a flat part from a JSON description (for AI-designed parts) and write it as "
                      "both DXF and BySoft .box. spec = {name, outer: shape, holes: [shape, ...]}. " + SHAPES_HELP)
def design_part(spec: dict, template: str, job: str = "designs") -> dict:
    out = _out(job)
    dxf = api.save_spec_as_dxf(spec, out / f"{spec['name']}.dxf")
    res = api.dxf_to_box(spec, template, out)
    res["dxf"] = dxf
    return res


@mcp.tool()
def nest_parts(items: list, sheet_width_mm: float, sheet_height_mm: float, template: str, job: str = "nest",
               gap_mm: float = 5.0, margin_mm: float = 10.0, allow_rotation: bool = True,
               fill_with: str | None = None) -> dict:
    """Nest parts on sheets of the given size. items = [{source: DXF path or part spec, qty: n}].
    fill_with = a part name to repeat until the last sheet is full. Writes per-part .box files,
    sheet_N.dxf and sheet_N.png previews and nest.json; returns utilisation per sheet."""
    r = api.nest_job(items, sheet_width_mm, sheet_height_mm, template, _out(job), gap=gap_mm, margin=margin_mm,
                     rotations=(0, 90, 180, 270) if allow_rotation else (0,), fill_with=fill_with)
    for s in r["sheets"]:
        s.pop("placements", None)  # full list is in nest.json
    return r


# ---------------------------------------------------------------- tools for remote AI clients
# (ChatGPT, claude.ai) that cannot see this computer's files: send DXF text in, fetch results out.
def _safe_job_path(job: str, filename: str = "") -> Path:
    base = OUT_ROOT.resolve()
    p = (OUT_ROOT / job / filename).resolve()
    if base not in p.parents and p != base:
        raise ValueError("path outside the jobs folder")
    return p


@mcp.tool()
def convert_dxf_text(dxf_text: str, name: str, template: str, job: str = "uploads") -> dict:
    """Same as dxf_to_box, but the DXF file content is passed as text (for AI clients that
    cannot reach this computer's files). `name` becomes the part name."""
    out = _out(job)
    if not name.replace("_", "").replace("-", "").isalnum():
        raise ValueError("name may contain letters, digits, - and _ only")
    path = out / f"{name}.dxf"
    path.write_text(dxf_text)
    return api.dxf_to_box(path, template, out)


@mcp.tool()
def list_job_files(job: str) -> list:
    """List the files a job wrote (parts, sheet DXF/PNG, nest.json)."""
    root = _safe_job_path(job)
    return [str(f.relative_to(root)) for f in sorted(root.rglob("*")) if f.is_file()]


@mcp.tool()
def get_job_file(job: str, filename: str) -> dict:
    """Return one job file as base64 (to download a .box, sheet DXF or preview PNG through the AI)."""
    import base64
    p = _safe_job_path(job, filename)
    data = p.read_bytes()
    if len(data) > 5_000_000:
        raise ValueError("file over 5 MB; copy it from the jobs folder instead")
    return dict(filename=filename, bytes=len(data), base64=base64.b64encode(data).decode())


def main(argv=None):
    """bysoftgen-mcp                 -> stdio (Claude Desktop, Claude Code, Cursor)
    bysoftgen-mcp --http [--port N]  -> HTTP for remote clients (ChatGPT developer mode, claude.ai
                                        custom connector) behind an HTTPS tunnel. Set BYSOFTGEN_TOKEN:
                                        the endpoint is then /<token>/mcp, so only people with the URL get in."""
    import argparse
    ap = argparse.ArgumentParser(prog="bysoftgen-mcp")
    ap.add_argument("--http", action="store_true")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--allow-host", action="append", default=[],
                    help="public host name of your tunnel, e.g. abc.trycloudflare.com (repeatable)")
    a = ap.parse_args(argv)
    if not a.http:
        mcp.run()
        return
    token = os.environ.get("BYSOFTGEN_TOKEN", "")
    if not token and a.host not in ("127.0.0.1", "localhost"):
        raise SystemExit("set BYSOFTGEN_TOKEN before serving on a non-local address")
    path = f"/{token}/mcp" if token else "/mcp"
    import uvicorn
    kw = dict(streamable_http_path=path)
    try:
        from mcp.server.transport_security import TransportSecuritySettings
        hosts = ["127.0.0.1:*", "localhost:*", *a.allow_host, *[f"{h}:*" for h in a.allow_host]]
        kw["transport_security"] = TransportSecuritySettings(enable_dns_rebinding_protection=True,
                                                             allowed_hosts=hosts,
                                                             allowed_origins=["https://chatgpt.com", "https://chat.openai.com", "https://claude.ai",
                                                                              "http://127.0.0.1:*", "http://localhost:*"])
    except ImportError:
        pass
    app = mcp.streamable_http_app(**kw)
    print(f"bysoftgen MCP on http://{a.host}:{a.port}{'/<token>/mcp' if token else '/mcp'}", flush=True)
    uvicorn.run(app, host=a.host, port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
