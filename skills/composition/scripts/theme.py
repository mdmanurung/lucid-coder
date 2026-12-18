"""Figure theme and panel export for every figure script; theme.R is the twin."""

import sys
from pathlib import Path

import matplotlib
import numpy as np
from matplotlib import pyplot as plt
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.text import Text
from plotnine import ggplot, theme, theme_classic, theme_set

# One font hierarchy in pt, read by the theme and the text geoms in plots.py
# (user-approved 2026-11-10, after exactplot): main 8 for axis and legend text,
# small 6 for in-plot labels (the print floor), tiny 5 only for dense secondary
# text, large 10 for panel letters. theme.R holds the same values.
FONT_PT = {"main": 8, "small": 6, "tiny": 5, "large": 10}
# Page widths in mm: one journal column or the full double-column page.
PAGE_MM = {"single": 89, "double": 183}

# Type 42 embeds editable TrueType text instead of outlines. plotnine has no
# theme_pubr; theme_classic at 8 pt with the legend on top is its nearest twin
# (R: theme_pubr(base_size = 8)).
matplotlib.rcParams.update(
    {"pdf.fonttype": 42, "ps.fonttype": 42, "font.size": FONT_PT["main"]}
)
theme_set(theme_classic(base_size=FONT_PT["main"]) + theme(legend_position="top"))


def clipped_text(fig):
    """Texts that run off a matplotlib figure: titles, axis and tick labels, legend.

    Text clipped to a panel (in-plot point labels) is not counted.
    """
    renderer = FigureCanvasAgg(fig).get_renderer()
    fig.draw(renderer)
    # Matplotlib keeps tick labels outside the axis range; they are never drawn.
    undrawn = set()
    for ax in fig.axes:
        for axis in (ax.xaxis, ax.yaxis):
            low, high = sorted(axis.get_view_interval())
            slack = 1e-9 * max(abs(low), abs(high), 1)
            for tick in axis.get_major_ticks() + axis.get_minor_ticks():
                if not low - slack <= tick.get_loc() <= high + slack:
                    undrawn |= {id(tick.label1), id(tick.label2)}
    # One pixel of slack for antialiasing at the edge.
    canvas = fig.bbox.padded(1)
    clipped = []
    for text in fig.findobj(Text):
        has_clip = text.get_clip_box() is not None or text.get_clip_path() is not None
        shown = text.get_visible() and text.get_text().strip()
        if not shown or id(text) in undrawn or (text.get_clip_on() and has_clip):
            continue
        box = text.get_window_extent(renderer)
        if not (canvas.contains(box.x0, box.y0) and canvas.contains(box.x1, box.y1)):
            clipped.append(text.get_text())
    return clipped


def save_panel(plot, data, run_dir, name, width_mm, height_mm):
    """Write <run_dir>/<name>.pdf (vector), .png (review) and .csv (source data).

    `plot` is a plotnine ggplot, a plotnine_extra composition, or a matplotlib
    Figure. `data` is the same frame the panel was drawn from, so the table and
    the panel cannot drift apart. Text that runs off the canvas prints a WARNING
    line naming it.
    """
    run_dir = Path(run_dir)
    if not run_dir.is_dir():
        raise FileNotFoundError(
            f"save_panel: run_dir {run_dir} does not exist; create it before saving."
        )
    if isinstance(plot, ggplot):
        size = {"width": width_mm, "height": height_mm, "units": "mm", "verbose": False}
        plot.save(run_dir / f"{name}.pdf", **size)
        plot.save(run_dir / f"{name}.png", dpi=300, **size)
        # plotnine jitters seed 0 with the global numpy RNG: measure, then put the
        # RNG back, so the next figure draws as it would without the measurement.
        state = np.random.get_state()
        fig = (plot + theme(figure_size=(width_mm / 25.4, height_mm / 25.4))).draw()
        clipped = clipped_text(fig)
        plt.close(fig)
        np.random.set_state(state)
    elif isinstance(plot, Figure):
        plot.set_size_inches(width_mm / 25.4, height_mm / 25.4)
        plot.savefig(run_dir / f"{name}.pdf")
        plot.savefig(run_dir / f"{name}.png", dpi=300)
        clipped = clipped_text(plot)
    else:
        state = np.random.get_state()
        sized = plot + theme(figure_size=(width_mm / 25.4, height_mm / 25.4))
        fig = sized.draw()
        fig.savefig(run_dir / f"{name}.pdf")
        fig.savefig(run_dir / f"{name}.png", dpi=300)
        clipped = clipped_text(fig)
        plt.close(fig)
        np.random.set_state(state)
    if clipped:
        print(
            f"WARNING: figure {name}: text runs off the canvas: "
            + ", ".join(map(repr, clipped[:3]))
            + "; wrap it (plots.wrap_label), shorten it or widen the panel",
            file=sys.stderr,
        )
    data.to_csv(run_dir / f"{name}.csv", index=False)
    return run_dir / name
