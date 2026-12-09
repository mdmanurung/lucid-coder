"""Input edge cases for scripts/sc_annotate.py: degenerate inputs (issue 58), the
UMAP check (issue 70), missing labels, reruns, the h5ad hand-off, the SKILL.md
examples and a clean tree.

Run from the repository root with pytest; helpers come from test_sc_annotate.py.
"""

import re
import sys

import anndata as ad
import numpy as np
import pandas as pd
import pytest
import scanpy as sc
from matplotlib import pyplot as plt
from matplotlib.colors import Normalize
from matplotlib.text import Text
from scipy import sparse
from test_sc_annotate import (
    INGEST,
    QUERY,
    REFERENCE,
    SCRIPT,
    SKILL_DIR,
    demo_out,  # noqa: F401 - fixture
    is_error,
    run,
    run_with,
    write_h5ad,
    write_tsv,
)

sys.path.insert(0, str(SCRIPT.parent))
from sc_annotate import REQUIRED, marker_dotplot  # noqa: E402

from theme import clipped_text  # noqa: E402

MEAN, FRAC = "scaled mean expression", "fraction expressing"

ENGINES = {"celltypist": {}, "ingest": INGEST}


def example_commands():
    """Non-demo commands of the script in the SKILL.md bash blocks, one line each."""
    text = (SKILL_DIR / "SKILL.md").read_text()
    blocks = re.findall(r"```bash\n(.*?)```", text, re.S)
    lines = "\n".join(blocks).replace("\\\n", " ").splitlines()
    return [x for x in lines if SCRIPT.name in x and "--demo" not in x]


def test_skill_md_examples_have_every_required_flag():
    commands = example_commands()
    assert len(commands) == 2
    for command in commands:
        flags = set(re.findall(r"--[a-z-]+", command))
        missing = [k for k in REQUIRED if f"--{k.replace('_', '-')}" not in flags]
        assert missing == [], command


def all_zero(adata):
    adata.X = sparse.csr_matrix(adata.shape, dtype=adata.X.dtype)


@pytest.mark.parametrize("engine", list(ENGINES))
@pytest.mark.parametrize("which", ["query", "reference"])
def test_all_zero_counts_are_refused(tmp_path, engine, which):
    source, flag = (
        (QUERY, "query") if which == "query" else (REFERENCE, "reference_adata")
    )
    path = write_h5ad(tmp_path, source, all_zero)
    completed = run_with(tmp_path, **{flag: path}, **ENGINES[engine])
    assert is_error(completed, f"X of the {which} holds only zeros")


@pytest.mark.parametrize(
    ("which", "keep", "message"),
    [
        (
            "query",
            lambda a: a[:0],
            "the query has 0 cells and 158 genes; it needs both",
        ),
        (
            "reference",
            lambda a: a[:, :0],
            "the reference has 300 cells and 0 genes; it needs both",
        ),
    ],
)
def test_empty_h5ad_is_refused(tmp_path, which, keep, message):
    source, flag = (
        (QUERY, "query") if which == "query" else (REFERENCE, "reference_adata")
    )
    path = tmp_path / f"empty_{which}.h5ad"
    keep(ad.read_h5ad(source)).copy().write_h5ad(path)
    assert is_error(run_with(tmp_path, **{flag: str(path)}), message)


def test_header_only_markers_are_refused(tmp_path):
    path = write_tsv(tmp_path, [])
    assert is_error(run_with(tmp_path, markers=path), "--markers has no rows")


def test_empty_markers_file_is_refused(tmp_path):
    path = tmp_path / "markers.tsv"
    path.write_text("")
    completed = run_with(tmp_path, markers=str(path))
    assert is_error(completed, "--markers must be a TSV with columns label and gene")


@pytest.mark.parametrize("engine", list(ENGINES))
def test_missing_reference_label_is_refused(tmp_path, engine):
    def unlabel(adata):
        labels = adata.obs["cell_type"].astype(object)
        labels.iloc[0] = np.nan
        adata.obs["cell_type"] = labels

    path = write_h5ad(tmp_path, REFERENCE, unlabel)
    completed = run_with(tmp_path, reference_adata=path, **ENGINES[engine])
    assert is_error(completed, "column 'cell_type' has 1 missing label(s)")


@pytest.mark.parametrize("engine", list(ENGINES))
def test_missing_cluster_label_is_refused(tmp_path, engine):
    def unlabel(adata):
        adata.obs.loc[adata.obs_names[0], "cluster"] = np.nan

    path = write_h5ad(tmp_path, QUERY, unlabel)
    completed = run_with(tmp_path, query=path, **ENGINES[engine])
    assert is_error(completed, "column 'cluster' has 1 missing label(s)")


@pytest.mark.parametrize(
    "bad", [float("nan"), float("inf"), float("-inf")], ids=["nan", "inf", "-inf"]
)
def test_non_finite_umap_is_refused(tmp_path, bad):
    def plant(adata):
        adata.obsm["X_umap"][:3, 0] = bad

    completed = run_with(tmp_path, query=write_h5ad(tmp_path, QUERY, plant))
    message = "obsm['X_umap'] of the query has 3 non-finite (NaN, Inf or -Inf)"
    assert is_error(completed, message)


def test_one_cell_query_is_refused(tmp_path):
    path = tmp_path / "one_cell.h5ad"
    ad.read_h5ad(QUERY)[:1].copy().write_h5ad(path)
    completed = run_with(tmp_path, query=str(path))
    message = (
        "--majority-voting yes needs more than 50 query cells "
        "(CellTypist skips voting at 50 or fewer), got 1"
    )
    assert is_error(completed, message)


@pytest.mark.parametrize("engine", list(ENGINES))
def test_same_seed_rerun_gives_identical_tables(tmp_path, engine):
    for name in ("first", "second"):
        completed = run("--demo", "--engine", engine, "--outdir", str(tmp_path / name))
        assert completed.returncode == 0, completed.stderr
    for table in ("labels.tsv", "label_by_cluster.tsv"):
        first = (tmp_path / "first" / "tables" / table).read_bytes()
        assert (tmp_path / "second" / "tables" / table).read_bytes() == first, table


def test_annotated_h5ad_reloads_with_the_table_values(demo_out):  # noqa: F811
    annotated = ad.read_h5ad(demo_out / "data" / "annotated.h5ad")
    labels = pd.read_csv(demo_out / "tables" / "labels.tsv", sep="\t", index_col="cell")
    assert len(labels) == annotated.n_obs == 400
    obs = annotated.obs.loc[labels.index]
    assert (obs["transferred_label"].astype(str) == labels["label"]).all()
    assert np.allclose(obs["transferred_confidence"], labels["confidence"])
    assert (annotated.obsm["X_umap"] == ad.read_h5ad(QUERY).obsm["X_umap"]).all()


def test_undetected_marker_plots_as_zero_not_missing(tmp_path):
    """A marker with no counts in the query: scaled mean and fraction are 0."""

    def silence(adata):
        x = adata.X.toarray()
        x[:, list(adata.var_names).index("CD14")] = 0
        adata.X = sparse.csr_matrix(x)

    completed = run_with(tmp_path, query=write_h5ad(tmp_path, QUERY, silence))
    assert completed.returncode == 0, completed.stderr
    dots = pd.read_csv(tmp_path / "out" / "figures" / "marker_dotplot.csv")
    cd14 = dots[dots["gene"] == "CD14"]
    assert len(cd14) == dots["label"].nunique() > 0
    assert (cd14["scaled mean expression"] == 0).all()
    assert (cd14["fraction expressing"] == 0).all()


def test_run_leaves_the_skill_tree_clean(tmp_path):
    before = sorted(p for p in SKILL_DIR.rglob("*") if "__pycache__" not in p.parts)
    completed = run("--demo", "--outdir", str(tmp_path / "out"))
    assert completed.returncode == 0, completed.stderr
    after = sorted(p for p in SKILL_DIR.rglob("*") if "__pycache__" not in p.parts)
    assert after == before


def test_demo_figures_fit_their_canvas(tmp_path):
    """The dot plot's size legend and colourbar stay on the canvas."""
    completed = run("--demo", "--outdir", str(tmp_path / "out"))
    assert completed.returncode == 0, completed.stderr
    assert "WARNING: figure" not in completed.stderr


def check_dotplot(dp, long):
    """scanpy drew the frame's means as dot colours and fractions as dot sizes,
    labels down and genes across in the frame's order, with no text off the canvas,
    text at 5-7 pt and the figure 89-183 mm wide."""
    labels = list(long["label"].cat.categories)
    genes = list(long["gene"].cat.categories)
    wide = {
        v: long.pivot(index="label", columns="gene", values=v).loc[labels, genes]
        for v in (MEAN, FRAC)
    }
    assert isinstance(dp, sc.pl.DotPlot)
    assert list(dp.dot_color_df.index) == labels
    assert list(dp.dot_color_df.columns) == genes
    assert np.array_equal(dp.dot_color_df.to_numpy(), wide[MEAN].to_numpy())
    assert np.array_equal(dp.dot_size_df.to_numpy(), wide[FRAC].to_numpy())
    ax = dp.ax_dict["mainplot_ax"]
    assert [t.get_text() for t in ax.get_yticklabels()] == labels
    assert [t.get_text() for t in ax.get_xticklabels()] == genes
    # scanpy flattens labels x genes row by row into one scatter.
    dots = ax.collections[0]
    mean = wide[MEAN].to_numpy().ravel()
    colours = plt.get_cmap(dp.cmap)(Normalize(mean.min(), mean.max())(mean))
    assert np.allclose(dots.get_facecolors(), colours)
    frac = np.clip(wide[FRAC].to_numpy().ravel(), dp.dot_min, dp.dot_max)
    scaled = ((frac - dp.dot_min) / (dp.dot_max - dp.dot_min)) ** dp.size_exponent
    sizes = scaled * (dp.largest_dot - dp.smallest_dot) + dp.smallest_dot
    assert np.allclose(dots.get_sizes(), sizes)
    legend = dp.ax_dict["size_legend_ax"].get_xticklabels()
    assert max(int(t.get_text()) for t in legend) <= 100
    assert clipped_text(dp.fig) == []
    shown = [t for t in dp.fig.findobj(Text) if t.get_visible() and t.get_text()]
    assert all(5 <= t.get_fontsize() <= 7 for t in shown)
    assert 89 <= dp.fig.get_size_inches()[0] * 25.4 <= 183


def test_demo_dotplot_is_scanpy_with_the_csv_values(demo_out):  # noqa: F811
    long = pd.read_csv(demo_out / "figures" / "marker_dotplot.csv")
    for col in ["label", "gene"]:
        long[col] = pd.Categorical(long[col], categories=long[col].unique())
    dp = marker_dotplot(long)
    check_dotplot(dp, long)
    plt.close(dp.fig)


def test_dense_dotplot_fits_and_dots_do_not_touch():
    """30 labels x 40 genes: text on the canvas, each dot within its cell."""
    rng = np.random.default_rng(0)
    labels = [f"cell type {i}" for i in range(30)]
    genes = [f"GENE{i:02d}" for i in range(40)]
    long = pd.DataFrame(
        {
            "gene": pd.Categorical(np.tile(genes, 30), categories=genes),
            "label": pd.Categorical(np.repeat(labels, 40), categories=labels),
            MEAN: rng.uniform(0, 1, 1200),
            FRAC: rng.uniform(0, 1, 1200),
        }
    )
    dp = marker_dotplot(long)
    check_dotplot(dp, long)
    ax = dp.ax_dict["mainplot_ax"]
    box = ax.get_window_extent().transformed(dp.fig.dpi_scale_trans.inverted())
    pitch_pt = 72 * min(
        box.width / np.ptp(ax.get_xlim()), box.height / np.ptp(ax.get_ylim())
    )
    # Marker size is an area in pt^2: its diameter is the square root.
    assert np.sqrt(ax.collections[0].get_sizes().max()) < pitch_pt
    plt.close(dp.fig)
