"""Pictures of parts and nests for checking by eye."""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

PALETTE = ["#8FB0DA", "#E8B27A", "#9FCFA8", "#D9A3C6", "#C9C27A", "#9AC7D1", "#C7A98E", "#B3B3E6"]


def draw_nest(sheet, path, title=None):
    names = sorted({p.part for p in sheet.placements})
    col = {n: PALETTE[i % len(PALETTE)] for i, n in enumerate(names)}
    w = 7.2
    fig, ax = plt.subplots(figsize=(w, max(2.2, w * sheet.height / sheet.width + 0.9)))
    ax.add_patch(plt.Rectangle((0, 0), sheet.width, sheet.height, fill=False, ec="#555555", lw=1))
    for p in sheet.placements:
        o = p.placed.outer.sample(1.0)
        ax.fill(o[:, 0], o[:, 1], color=col[p.part], ec="#1F3A5F", lw=0.4)
        for h in p.placed.holes:
            hs = h.sample(0.5)
            ax.fill(hs[:, 0], hs[:, 1], color="white", ec="#1F3A5F", lw=0.3)
    for n in names:
        ax.plot([], [], marker="s", ls="none", color=col[n], label=f"{n} × {sum(p.part == n for p in sheet.placements)}")
    ax.legend(loc="upper left", bbox_to_anchor=(1.0, 1.0), fontsize=7, frameon=False)
    ax.set_aspect("equal")
    ax.set_xlim(-10, sheet.width + 10)
    ax.set_ylim(-10, sheet.height + 10)
    ax.set_xlabel("Sheet X (mm)")
    ax.set_ylabel("Sheet Y (mm)")
    if title:
        ax.set_title(title, loc="left", fontsize=9)
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def draw_part(part, path, title=None):
    """Plan view of one part with overall size, for checking a design by eye."""
    w, h = part.size
    fig, ax = plt.subplots(figsize=(6, max(2.5, 6 * h / max(w, 1) + 0.8)))
    o = part.outer.sample(0.3)
    ax.fill(o[:, 0], o[:, 1], color="#DCE5F0", ec="#1F3A5F", lw=0.9)
    for hl in part.holes:
        hs = hl.sample(0.2)
        ax.fill(hs[:, 0], hs[:, 1], color="white", ec="#1F3A5F", lw=0.7)
    ax.set_aspect("equal")
    ax.margins(0.05)
    ax.set_xlabel("X (mm)")
    ax.set_ylabel("Y (mm)")
    ax.set_title(title or f"{part.name}: {w:g} x {h:g} mm, {len(part.holes)} cut-outs", loc="left", fontsize=9)
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)
