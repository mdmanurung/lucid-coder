"""Shared plot helpers every pipeline skill inherits (templates/plots.py, theme.py).

Issues 29 and 39: a palette never repeats a colour silently, and legends and long
labels stay on the canvas. Run from the repository root with pytest.
"""

import sys

import numpy as np
import pandas as pd
import pytest
from test_sc_embed import TEMPLATES, run_with

sys.path.insert(0, str(TEMPLATES))
from plotnine import theme  # noqa: E402

from palettes import categorical_palette  # noqa: E402
from plots import plot_box, plot_composition, plot_embedding, wrap_label  # noqa: E402
from theme import clipped_text, save_panel  # noqa: E402

# Ten colours used round-robin, as sc-embed did before issue 29.
TEN = ["#4477AA", "#EE6677", "#228833", "#CCBB44", "#66CCEE"]
TEN += ["#AA3377", "#BBBBBB", "#332288", "#999933", "#882255"]
LONG = "HALLMARK_INTERFERON_ALPHA_RESPONSE score, sample mean (a.u.)"


def drawn(plot, width_mm, height_mm):
    """The matplotlib figure save_panel would write, at its size."""
    return (plot + theme(figure_size=(width_mm / 25.4, height_mm / 25.4))).draw()


def cells(labels, n=400):
    rng = np.random.default_rng(0)
    return pd.DataFrame(
        {
            "x": rng.normal(size=n),
            "y": rng.normal(size=n),
            "label": rng.choice(labels, n),
        }
    )


def test_a_repeated_colour_warns_and_draws(capsys):
    """A cycled palette (gene-programs, composition, sc-embed past 23) still draws."""
    labels = [f"c{i}" for i in range(12)]
    wrapped = {lab: TEN[i % len(TEN)] for i, lab in enumerate(labels)}
    plot = plot_embedding(cells(labels), "x", "y", "label", wrapped, axis_name="UMAP")
    err = capsys.readouterr().err
    assert err.count("WARNING: palette:") == 1, err
    assert "2 of 12 levels reuse a colour (c0 and c10 share #4477AA)" in err
    assert drawn(plot, 89, 75) is not None


def test_a_seven_level_cycled_box_palette_draws(capsys):
    """composition cycles 6 group colours; a 7th level warns and draws."""
    levels = [f"t{i}" for i in range(7)]
    rows = pd.DataFrame({"g": np.repeat(levels, 3), "v": np.arange(21.0)})
    pal = {lab: TEN[i % 6] for i, lab in enumerate(levels)}
    plot = plot_box(rows, "g", "v", pal, jitter_width=0.2, seed=1, value_label="v")
    assert "t0 and t6 share #4477AA" in capsys.readouterr().err
    assert drawn(plot, 89, 60) is not None


def test_sixteen_categorical_colours_draw():
    labels = [f"c{i}" for i in range(16)]
    pal = categorical_palette(labels)
    plot = plot_embedding(cells(labels), "x", "y", "label", pal, axis_name="UMAP")
    assert drawn(plot, 89, 75) is not None


@pytest.mark.parametrize("n", [8, 16, 23])
def test_many_long_legend_labels_stay_on_the_canvas(n):
    labels = [f"patient_{1000 + i}_ctrl" for i in range(n)]
    pal = categorical_palette(labels)
    plot = plot_embedding(cells(labels), "x", "y", "label", pal, axis_name="UMAP")
    assert clipped_text(drawn(plot, 89, 75)) == []


def test_many_composition_labels_stay_on_the_canvas():
    labels = [f"patient_{1000 + i}_ctrl" for i in range(16)]
    counts = pd.DataFrame(
        {"sample": np.repeat(["S1", "S2"], 16), "label": labels * 2, "n": 5}
    )
    plot = plot_composition(counts, "sample", "label", "n", categorical_palette(labels))
    assert clipped_text(drawn(plot, 89, 60)) == []


def box(value_label, seed=1):
    rows = pd.DataFrame({"g": ["a"] * 5 + ["b"] * 5, "v": np.arange(10.0)})
    pal = {"a": "#4477AA", "b": "#EE6677"}
    return plot_box(
        rows, "g", "v", pal, jitter_width=0.2, seed=seed, value_label=value_label
    )


def test_clipped_text_finds_a_long_axis_title():
    assert clipped_text(drawn(box(LONG), 80, 60)) == [LONG]


def test_wrapped_label_fits_the_panel():
    label = wrap_label(LONG, 50)
    assert "\n" in label
    assert "".join(label.split()) == "".join(LONG.split())  # no character lost
    assert clipped_text(drawn(box(label), 80, 60)) == []


def test_wrap_label_keeps_a_short_label():
    assert wrap_label("sig_up score, sample mean (a.u.)", 50) == (
        "sig_up score, sample mean (a.u.)"
    )


def test_save_panel_warns_on_clipped_text(tmp_path, capsys):
    save_panel(box(LONG), pd.DataFrame({"v": [1]}), tmp_path, "box", 80, 60)
    err = capsys.readouterr().err
    assert f"WARNING: figure box: text runs off the canvas: {LONG!r}" in err
    assert (tmp_path / "box.pdf").exists()


def test_save_panel_is_quiet_when_text_fits(tmp_path, capsys):
    save_panel(box("v (a.u.)"), pd.DataFrame({"v": [1]}), tmp_path, "box", 80, 60)
    assert capsys.readouterr().err == ""


def rng_position():
    """The global numpy RNG state as (key, position) for comparison."""
    _, key, pos, *_ = np.random.get_state()
    return key.tolist(), pos


def test_the_text_check_leaves_the_jitter_rng_alone(tmp_path):
    """plotnine jitters seed 0 from the global numpy RNG, so an extra draw in
    save_panel would move every later box plot (checksummed demo figures)."""
    data = pd.DataFrame({"v": [1]})
    np.random.seed(1)
    save_panel(box("v (a.u.)", seed=0), data, tmp_path, "measured", 80, 60)
    after_save_panel = rng_position()
    np.random.seed(1)
    plot, size = box("v (a.u.)", seed=0), {"width": 80, "height": 60, "units": "mm"}
    plot.save(tmp_path / "plain.pdf", verbose=False, **size)
    plot.save(tmp_path / "plain.png", dpi=300, verbose=False, **size)
    assert after_save_panel == rng_position()


def test_corrupt_h5ad_exits_2_with_one_error_line(tmp_path):
    bad = tmp_path / "bad.h5ad"
    bad.write_bytes(b"\x89HDF\r\n\x1a\n" + b"\x00" * 64)
    completed = run_with(tmp_path, adata=str(bad))
    assert completed.returncode == 2
    lines = [line for line in completed.stderr.splitlines() if line.strip()]
    assert len(lines) == 1, completed.stderr
    assert lines[0].startswith("ERROR: unexpected ")
