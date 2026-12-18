from reportlab.lib.pagesizes import A4
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, PageBreak,
                                Preformatted, KeepTogether)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.units import mm

NAVY = colors.HexColor("#1F3A5F"); LIGHT = colors.HexColor("#EEF3F9"); GREY = colors.HexColor("#6B6B6B")
ss = getSampleStyleSheet()
H1 = ParagraphStyle("H1", parent=ss["Heading1"], fontSize=16, textColor=NAVY, spaceBefore=6, spaceAfter=6)
H2 = ParagraphStyle("H2", parent=ss["Heading2"], fontSize=12.5, textColor=NAVY, spaceBefore=8, spaceAfter=4)
B = ParagraphStyle("B", parent=ss["BodyText"], fontSize=10.5, leading=14.5, spaceAfter=5)
SM = ParagraphStyle("SM", parent=B, fontSize=9, leading=12, textColor=GREY)
BUL = ParagraphStyle("BUL", parent=B, leftIndent=14, bulletIndent=4, spaceAfter=2)
CODE = ParagraphStyle("CODE", fontName="Courier", fontSize=8.6, leading=11, backColor=LIGHT,
                      borderPadding=6, leftIndent=4, rightIndent=4, spaceBefore=4, spaceAfter=8)
TC = ParagraphStyle("TC", parent=B, fontSize=9.5, leading=12.5, spaceAfter=0)
TH = ParagraphStyle("TH", parent=TC, textColor=colors.white, fontName="Helvetica-Bold")

def p(t, s=B): return Paragraph(t, s)
def bullets(items): return [Paragraph(i, BUL, bulletText="•") for i in items]
def steps(items, start=1): return [Paragraph(i, BUL, bulletText=f"{n}.") for n, i in enumerate(items, start)]
def code(t): return Preformatted(t.strip("\n"), CODE)
def table(rows, widths):
    data = [[Paragraph(c, TH) for c in rows[0]]] + [[Paragraph(c, TC) for c in r] for r in rows[1:]]
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), NAVY), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
                           ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#C9D3E0")),
                           ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    return t
def img(path, w):
    from PIL import Image as PI
    iw, ih = PI.open(path).size
    return Image(path, width=w, height=w * ih / iw)

def footer(c, d):
    c.saveState(); c.setFont("Helvetica", 8); c.setFillColor(GREY)
    c.drawString(18*mm, 10*mm, "bysoftgen user guide · v0.1 · internal")
    c.drawRightString(A4[0] - 18*mm, 10*mm, f"Page {d.page}")
    c.restoreState()

s = []
s += [p("From prompt to laser-ready file", ParagraphStyle("T", parent=H1, fontSize=22, spaceAfter=2)),
      p("User guide for <b>bysoftgen</b>: describe a flat sheet-metal part in plain words, let an AI design it, "
        "and get a BySoft 7 part file (.box) and a nested sheet, ready to open in BySoft for the BySmart Fiber 3015.", B),
      p("Version 0.1 · December 2026", SM), Spacer(1, 6)]

s += [p("1. How it works", H2),
      table([["Step", "Who / what", "Result"],
             ["1. Prompt", "You describe the part in words", "Sizes, holes, slots, material, quantity"],
             ["2. Design", "Your AI (Claude or ChatGPT) turns the words into a part description", "Exact geometry in mm"],
             ["3. Generate", "bysoftgen, called by the AI", ".box part file, DXF, preview picture"],
             ["4. Nest", "bysoftgen", "Parts arranged on your sheet size, % of sheet used"],
             ["5. Check and cut", "You, in BySoft", "BySoft cutting check, then NC to the laser"]],
            [28*mm, 78*mm, 68*mm]),
      Spacer(1, 4),
      p("bysoftgen never sends anything to the machine. It writes files that <b>BySoft</b> opens; BySoft applies the "
        "cutting rule set for the material and writes the NC program, exactly as with a part drawn by hand.", B)]

s += [p("2. Before you start", H2),
      *bullets(["<b>Material template.</b> Every part is written with a template: one real part exported from BySoft "
                "for that material, thickness and machine. The first template is <b>3 mm AW5754 aluminium, nitrogen</b>. "
                "For another material or thickness, export any one part of it from BySoft as .box and add it to the "
                "<font face='Courier'>templates</font> folder (ask the tool owner).",
                "<b>Access.</b> The code is in a private GitHub repository (yogisetiawan-eng/bysoft-gen). "
                "Ask Yose for access, or use the shared computer where it is already installed.",
                "<b>Status.</b> Version 0.1: the first parts are still being proven in BySoft. Always run BySoft's "
                "cutting check before cutting, and report anything BySoft rejects."])]

s += [PageBreak(), p("3. Writing a good prompt", H1),
      p("The AI can only draw what you tell it. A good prompt gives every number a laser needs. Use this checklist:", B),
      table([["Item", "What to give", "Example"],
             ["Material", "Alloy and thickness (must match a template)", "3 mm aluminium AW5754"],
             ["Outer shape", "Width × height in mm, corner radius or chamfer", "160 × 100 mm, 10 mm rounded corners"],
             ["Holes", "Diameter or bolt size, and position", "4 × M6 clearance, 12 mm in from each edge"],
             ["Slots", "Width × length, direction, position", "8 × 30 mm vertical slots, 45 mm either side of centre"],
             ["Cut-outs", "Shape, size, position", "40 mm round cable hole in the centre"],
             ["Quantity", "A number, or \"fill the sheet\"", "Fill a 2500 × 1250 sheet"],
             ["Sheet", "Sheet size and gap between parts (default 5 mm, 10 mm edge margin)", "2500 × 1250 mm, 5 mm gap"],
             ["Grain", "Only if direction matters (brushed finish)", "Do not rotate the parts"]],
            [24*mm, 76*mm, 74*mm]),
      Spacer(1, 6), p("Rules of thumb", H2),
      *bullets(["Give positions from an edge or from the centre (\"12 mm from the left and bottom edges\"). "
                "The AI places the part's lower-left corner at 0, 0.",
                "Say the bolt size and let the AI use the standard clearance hole (table below), or give the diameter yourself.",
                "Keep holes and slots at least the sheet thickness wide, and keep at least one sheet thickness of "
                "material between a hole and an edge or another hole. Check smaller features with the laser operator.",
                "Bend lines are not supported yet (flat parts only). For a bent part, give the flat pattern size."]),
      table([["Bolt", "M3", "M4", "M5", "M6", "M8", "M10"],
             ["Clearance hole, medium fit (mm)", "3.4", "4.5", "5.5", "6.6", "9.0", "11.0"]],
            [58*mm] + [19.3*mm]*6),
      Spacer(1, 8), p("Prompt template (copy, fill in, paste into your AI)", H2),
      code("""Use the bysoftgen tools. Design a flat laser part and make it ready for BySoft.
Material/template: 3 mm AW5754 aluminium (AW5754_3mm_N2_ByAutonom3015)
Part name: <short_name_no_spaces>
Outer shape: <W> x <H> mm, <R> mm corner radius
Holes: <count> x <diameter or bolt size>, at <positions>
Slots / cut-outs: <sizes and positions>
Then: show me the preview picture, nest <quantity | fill the sheet> on a
<W> x <H> mm sheet with 5 mm gap, and tell me the sheet use and file locations.""")]

s += [PageBreak(), p("4. Worked example", H1),
      p("<b>Prompt:</b> \"Wall plate for a CCTV camera, 3 mm aluminium, 160 × 100 mm with 10 mm rounded corners. "
        "Four M6 wall-screw holes 12 mm in from the edges, a 40 mm cable hole in the middle, and two vertical "
        "8 × 30 mm adjustment slots 45 mm either side of centre. Fill a 2500 × 1250 sheet.\"", B),
      p("<b>What the AI sends to the generator</b> (you do not need to write this; it is shown so you can check it):", B),
      code("""{"name": "cctv_wall_plate",
 "outer": {"type": "rect", "w": 160, "h": 100, "r": 10},
 "holes": [{"type": "circle", "cx": 12,  "cy": 12, "d": 6.6},
           {"type": "circle", "cx": 148, "cy": 12, "d": 6.6},
           {"type": "circle", "cx": 12,  "cy": 88, "d": 6.6},
           {"type": "circle", "cx": 148, "cy": 88, "d": 6.6},
           {"type": "circle", "cx": 80,  "cy": 50, "d": 40},
           {"type": "slot", "cx": 35,  "cy": 50, "length": 30, "width": 8, "angle": 90},
           {"type": "slot", "cx": 125, "cy": 50, "length": 30, "width": 8, "angle": 90}]}"""),
      KeepTogether([img("example_part.png", 105*mm), p("Preview returned by the generator: check every size before going on.", SM)]),
      p("<b>Result:</b> cctv_wall_plate.box (BySoft part, 0.114 kg), cctv_wall_plate.dxf, and a nest of "
        "<b>161 plates on one 2500 × 1250 sheet, 72.5 % of the sheet used</b>, with at least 6 mm between parts.", B),
      img("example_nest.png", 170*mm)]

s += [PageBreak(), p("5. From files to the laser", H1),
      *steps(["Open the preview picture and check sizes, holes and positions against your prompt. If anything is "
              "wrong, tell the AI what to change; it regenerates the files.",
              "Find the files in the jobs folder (default <font face='Courier'>bysoftgen_jobs\\&lt;job name&gt;</font> "
              "in your user folder): <font face='Courier'>&lt;part&gt;.box</font>, the DXF, and for a nest "
              "<font face='Courier'>sheet_1.png</font>, <font face='Courier'>sheet_1.dxf</font> and "
              "<font face='Courier'>nest.json</font>.",
              "In BySoft, import or open the .box part(s). BySoft shows the part with its material and machine already set.",
              "Run BySoft's cutting check. Let BySoft add microjoints and adjust lead-ins if its rule set asks for it.",
              "Nest in BySoft (use the bysoftgen nest picture as the target layout and quantity), create the cutting "
              "plan and send it to the BySmart Fiber as usual.",
              "Report any BySoft warning or rejection to the tool owner with the .box file attached."]),
      Spacer(1, 6), p("What each generated part contains", H2),
      p("The same structure as BySoft's own parts: outline cut last, holes first along a short route, lead-ins starting "
        "in the scrap (small round holes pierced in the centre), tool correction on the scrap side, and the material, "
        "machine, gas, rule set and parameter file copied from the template. No microjoints are added.", B)]

s += [PageBreak(), p("6. Connect your AI to the generator", H1),
      p("The generator is an <b>MCP server</b>: a standard way for AI apps to use tools. Pick the row that matches your AI.", B),
      table([["Your AI", "Connection", "Effort"],
             ["Claude Desktop (Windows / Mac)", "Local, on your PC", "5 minutes, recommended"],
             ["Claude Code", "Local, one command", "1 minute"],
             ["ChatGPT (Business / Enterprise / Edu, developer mode)", "Web address (HTTPS)", "Needs the server running + a tunnel"],
             ["claude.ai in a browser or the Claude mobile app", "Web address (HTTPS), custom connector", "Same as ChatGPT"]],
            [72*mm, 56*mm, 46*mm]),
      Spacer(1, 6), p("A. Install once (on the PC that will run the generator)", H2),
      *steps(["Install Python 3.10 or newer (python.org, tick \"Add to PATH\").",
              "Get the code: clone the private repository, or copy the shared <font face='Courier'>bysoft-gen</font> folder.",
              "In a terminal inside that folder run:"]),
      code("pip install -e .\nbysoftgen templates          # should list the 3 mm AW5754 template"),
      p("B. Claude Desktop", H2),
      p("Open Claude Desktop → Settings → Developer → Edit Config (the file is "
        "<font face='Courier'>%APPDATA%\\Claude\\claude_desktop_config.json</font> on Windows) and add:", B),
      code(r"""{
  "mcpServers": {
    "bysoftgen": {
      "command": "python",
      "args": ["-m", "bysoftgen.mcp_server"],
      "env": {
        "BYSOFTGEN_OUT": "C:/Users/<you>/bysoftgen_jobs",
        "BYSOFTGEN_TEMPLATES": "C:/<path>/bysoft-gen/templates"
      }
    }
  }
}"""),
      p("Restart Claude Desktop. The tools appear under the tools (plug) icon; then paste the prompt template from section 3.", B),
      p("C. Claude Code", H2),
      code('claude mcp add bysoftgen ^\n   -e BYSOFTGEN_OUT="C:/Users/<you>/bysoftgen_jobs" ^\n   -- python -m bysoftgen.mcp_server')]

s += [PageBreak(),
      p("D. ChatGPT, claude.ai web and mobile (remote)", H2),
      p("These apps run in the cloud, so they cannot start a program on your PC. You run the generator as a small "
        "web server and give the AI a private HTTPS address to it.", B),
      *steps(["Choose a long random token (for example 30 letters and digits). Anyone who knows the address can use the tools.",
              "Start the server (Windows terminal):"]),
      code("set BYSOFTGEN_TOKEN=<your-long-token>\nset BYSOFTGEN_OUT=C:\\Users\\<you>\\bysoftgen_jobs\n"
           "bysoftgen-mcp --http --port 8765 --allow-host <tunnel-host-name>"),
      *steps(start=3, items=["In a second terminal, open an HTTPS tunnel, for example Cloudflare's free quick tunnel "
              "(<font face='Courier'>cloudflared tunnel --url http://127.0.0.1:8765</font>) or ngrok. "
              "It prints a host name such as <font face='Courier'>abc-123.trycloudflare.com</font>; restart step 2 with that name "
              "after <font face='Courier'>--allow-host</font> if you did not know it yet.",
              "Your connector address is <font face='Courier'>https://&lt;tunnel-host-name&gt;/&lt;your-long-token&gt;/mcp</font>",
              "<b>ChatGPT:</b> Settings → Apps / Connectors → Advanced → turn on Developer mode, then create an app with "
              "that address and no authentication (a workspace admin may need to allow developer mode).",
              "<b>claude.ai:</b> Settings → Connectors → Add custom connector, paste the same address.",
              "In a chat, enable the connector and use the prompt template. Remote AIs cannot see your disk, so they use "
              "<font face='Courier'>convert_dxf_text</font> to send a DXF and <font face='Courier'>get_job_file</font> "
              "to hand back the .box or picture; the files are also saved in your jobs folder."]),
      p("Keep it safe", H2),
      *bullets(["Close the tunnel when you are done; the address stops working at once.",
                "Never post the address or token in shared chats or documents. If it leaks, choose a new token and restart.",
                "Prefer the local setup (Claude Desktop / Claude Code) whenever you are at the PC."]),
      p("E. Without any AI connection", H2),
      p("Anyone can use the command line directly with DXF files from CAD:", B),
      code("bysoftgen part my_part.dxf --template AW5754_3mm_N2_ByAutonom3015 --out out\n\n"
           "bysoftgen nest a.dxf:10 b.dxf:4 --sheet 2500x1250 ^\n"
           "   --template AW5754_3mm_N2_ByAutonom3015 --out job1 --fill a\n\n"
           "python -m bysoftgen.verify job1\\parts\\*.box")]

s += [PageBreak(), p("7. Tool reference", H1),
      table([["Tool", "What it does"],
             ["list_templates", "Lists materials / thicknesses / machines available"],
             ["design_part", "Part from a description (rect, circle, slot, polygon) → DXF + .box + preview"],
             ["inspect_dxf", "Checks a DXF: parts found, sizes, holes, open outlines"],
             ["dxf_to_box", "DXF on the PC → .box + preview"],
             ["convert_dxf_text", "DXF content sent as text (remote AIs) → .box + preview"],
             ["nest_parts", "Parts and quantities (or fill) on a sheet size → sheet picture, sheet DXF, nest.json"],
             ["list_job_files / get_job_file", "List and download a job's files (remote AIs)"]],
            [48*mm, 126*mm]),
      Spacer(1, 8), p("8. Troubleshooting", H2),
      table([["Problem", "Fix"],
             ["The AI does not see the tools", "Restart the AI app after editing the config; check that "
              "<font face='Courier'>python -m bysoftgen.mcp_server</font> starts without errors in a terminal."],
             ["\"template not found\"", "Use a name from list_templates, or add the material's .box template."],
             ["A DXF part is missing or has no holes", "The outline has gaps. inspect_dxf shows open_chains above 0; close the outline in CAD."],
             ["Bend lines or text are cut", "Put them on layers named BEND, TEXT, DIM or MARK; those layers are ignored."],
             ["Parts nest with too much space", "Lower the gap (keep it above the sheet thickness), or allow rotation."],
             ["Nest takes long", "Big sheets with hundreds of parts take about a minute; this is normal."],
             ["BySoft rejects or warns", "Send the .box and the BySoft message to the tool owner."],
             ["ChatGPT / claude.ai cannot connect", "Is the server running, the tunnel open, the host name in --allow-host, "
              "and the token in the address exactly right?"]],
            [55*mm, 119*mm]),
      Spacer(1, 10),
      p("Owner: Yose (Yogi). Code: github.com/yogisetiawan-eng/bysoft-gen (private).", SM)]

doc = SimpleDocTemplate("bysoftgen_user_guide.pdf", pagesize=A4, leftMargin=18*mm, rightMargin=18*mm,
                        topMargin=16*mm, bottomMargin=18*mm, title="bysoftgen user guide",
                        author="Yose (Yogi)", subject="Prompt to laser-ready BySoft file")
doc.build(s, onFirstPage=footer, onLaterPages=footer)
