# bysoftgen

Flat DXF (or a part described in JSON by an AI) → **Bystronic BySoft 7 laser part files (`.box`)**
plus an automatic **nest** on the sheet size you give, with an **MCP server** so any AI client can
drive it.

```
DXF / JSON part ──► contours (lines + arcs) ──► .box part per template ──► BySoft ──► NC for BySmart Fiber
                                     └──► nest on W × H sheet (preview PNG, sheet DXF, nest.json)
```

BySoft still opens the parts, applies its cutting rule set and writes the machine NC: this
tool never writes machine code itself.

## Install

```bash
pip install -e .          # Python 3.10+; needs ezdxf, numpy, scipy, matplotlib, mcp
```

## Templates (material + thickness + machine)

Each file in `templates/` is a real part exported from BySoft. Its material, machine, gas,
cutting rule set and NC parameter file are copied into every new part; only geometry, name,
sizes, areas and weights change. To add a material or thickness, export any one part of that
material/thickness from BySoft (gzip `.box`) into `templates/` with a clear name, e.g.
`SS304_1.5mm_N2_BySmart3015.box`.

```bash
bysoftgen templates
```

## Command line

```bash
# one DXF -> .box part(s)
bysoftgen part bracket.dxf --template AW5754_3mm_N2_ByAutonom3015 --out out/

# several DXFs with quantities, nested on a 3000 x 1500 sheet, rest of the sheet filled with brackets
bysoftgen nest panel.dxf:6 bracket.dxf:20 --sheet 3000x1500 --template AW5754_3mm_N2_ByAutonom3015 \
          --out job1/ --gap 5 --margin 10 --fill bracket
#   --no-rotate   keep every part at 0 degrees (grain / brushed finish)

# check written parts
python -m bysoftgen.verify job1/parts/*.box
```

Output of `nest`: `parts/*.box`, `sheet_N.png` (preview), `sheet_N.dxf` (placed parts, one layer
per part), `nest.json` (every placement: part, x, y, rotation; utilisation; measured minimum gap).

## MCP server (for Claude Desktop, Claude Code, Cursor, …)

```json
{
  "mcpServers": {
    "bysoftgen": {
      "command": "python",
      "args": ["-m", "bysoftgen.mcp_server"],
      "env": {
        "BYSOFTGEN_OUT": "C:/Users/<you>/bysoftgen_jobs",
        "BYSOFTGEN_TEMPLATES": "C:/path/to/bysoft-gen/templates"
      }
    }
  }
}
```

Tools: `list_templates`, `inspect_dxf`, `dxf_to_box`, `design_part` (JSON → DXF + .box, for
AI-designed flat parts: shapes `rect`, `circle`, `slot`, `polygon` with bulges), `nest_parts`,
and for remote clients `convert_dxf_text`, `list_job_files`, `get_job_file` (base64 download).

### Which AI can use it, and how

| Client | How it connects | Setup |
|---|---|---|
| Claude Desktop, Claude Code, Cursor, VS Code | local, stdio | JSON block above (Claude Code: `claude mcp add bysoftgen -- python -m bysoftgen.mcp_server`) |
| ChatGPT (developer mode, "apps") | remote, HTTPS URL | run HTTP mode + tunnel, add the URL as a custom app |
| claude.ai web / mobile | remote, HTTPS URL | same URL, added as a custom connector |

Remote mode (ChatGPT, claude.ai) needs the server reachable over HTTPS:

```bash
set BYSOFTGEN_TOKEN=<long random string>          # Windows; export ... on Linux/macOS
bysoftgen-mcp --http --port 8765 --allow-host <your-tunnel-host>
cloudflared tunnel --url http://127.0.0.1:8765    # or ngrok http 8765
# connector URL:  https://<your-tunnel-host>/<BYSOFTGEN_TOKEN>/mcp
```

The token in the path is the only lock: anyone with the URL can run the tools (they can only
read and write inside `BYSOFTGEN_OUT`). Stop the tunnel when you are not using it, and change
the token if the URL leaks.

## DXF rules

* Units from `$INSUNITS` (mm if missing). Lines, arcs, circles, polylines with bulges, splines
  and ellipses (flattened to 0.01 mm), block inserts.
* Layers whose name contains bend, text, dim, mark, etch, engrave, center, hidden, title,
  border are skipped. Open chains (bend lines, gaps in an outline) are left out and counted in
  `open_chains`: if a part is missing, look there first.
* One DXF may hold several parts; a contour inside a hole becomes its own part.

## What each generated part contains

Same structure as BySoft's own files: outer contour clockwise, holes counter-clockwise, tool
correction Left, straight lead-ins on the scrap side (small round holes pierced in the centre,
5 mm on the outline), holes cut first by nearest-neighbour route, outline last. No microjoints
(BySoft's rule set or the operator adds them). The validation state is left out so BySoft
validates the part itself.

## Status and limits (v0.1)

* **Not yet proven in BySoft.** First test: open `examples/out/job1/parts/826650A.box` and a new
  part (e.g. `bracket_150x90.box`) in BySoft, run the cutting check, and compare with the
  original 826650A.
* Nest is a raster planning nest (1–2 mm cells): it keeps at least the requested gap (checked on
  the real geometry and reported as `min_gap_mm`) and is a little conservative. Big sheets with
  hundreds of parts take about a minute with the default `effort="best"`.
* Not yet: export of the nest as a BySoft cutting plan (needs a sample plan file), STEP
  unfolding, bending (`.bendpart`).
