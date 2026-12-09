"""Purpose: RNA velocity (scVelo) and fate probabilities (CellRank 2) from an h5ad.
Inputs:  --adata <file.h5ad> with spliced/unspliced layers, X_umap, a group column
         and a var column of Ensembl ids (--gene-id-col, or none)
Outputs: <outdir>/report.md, result.json, data/, tables/, figures/, reproducibility/
Run:     python scripts/velocity.py --demo --outdir demo_out
Notes:   Every analysis argument is required; --demo alone pins the demo values.
         Steps run in a fixed order; see SKILL.md. Bad input: "ERROR: ..." and exit 2.
"""

import os

# One thread for BLAS and numba before numpy loads: same numbers on any host.
for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(var, "1")
os.environ.setdefault("NUMBA_NUM_THREADS", "1")

import argparse  # noqa: E402
import warnings  # noqa: E402
from pathlib import Path  # noqa: E402
from unittest import mock  # noqa: E402

import anndata as ad  # noqa: E402
import cellrank as cr  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import pygpcca._gpcca  # noqa: E402
import pygpcca._sorted_schur  # noqa: E402
import scanpy as sc  # noqa: E402
import scvelo as scv  # noqa: E402
from matplotlib.collections import LineCollection  # noqa: E402
from plotnine import element_text, theme  # noqa: E402
from scipy import sparse  # noqa: E402
from scipy.sparse import linalg  # noqa: E402

from palettes import categorical_palette  # noqa: E402
from plots import plot_composition  # noqa: E402
from skillkit import (  # noqa: E402
    check_finite,
    check_gene_ids,
    check_labels,
    check_rules,
    check_unique,
    fail,
    make_outdir,
    parse_required,
    run,
    seed_everything,
    with_status,
    write_report,
    write_reproducibility,
    write_result,
)
from theme import save_panel  # noqa: E402

# pygpcca 1.0.4 imports warnings only if sys.warnoptions is empty; under an
# inherited PYTHONWARNINGS (cellrank sets it) or -W its warn() is a NameError.
# Drop this line once pygpcca imports warnings unconditionally.
pygpcca._gpcca.warnings = pygpcca._sorted_schur.warnings = warnings

SKILL_DIR = Path(__file__).resolve().parents[1]
REQUIRED = [
    "adata",
    "gene_id_col",
    "mode",
    "min_shared_counts",
    "n_top_genes",
    "hvg_flavor",
    "use_rep",
    "n_pcs",
    "n_neighbors",
    "kernel_model",
    "groupby",
    "terminal_states",
    "context",
    "reference",
    "seed",
]
OPTIONAL = ["n_states", "stability_threshold"]
# Demo-only values, not defaults: SKILL.md lists them under the same label.
DEMO = {
    "adata": str(SKILL_DIR / "examples" / "demo.h5ad"),
    "gene_id_col": "gene_ids",
    "mode": "stochastic",
    "min_shared_counts": 10,
    "n_top_genes": 30,
    "hvg_flavor": "seurat",
    "use_rep": "X_pca",
    "n_pcs": 10,
    "n_neighbors": 30,
    "kernel_model": "deterministic",
    "groupby": "stage",
    "terminal_states": "s4",
    "n_states": None,
    "stability_threshold": None,
    "context": "synthetic demo: scVelo simulation, 500 cells, 4 stages, no real tissue",
    "reference": "synthetic demo, no genome build",
    "seed": 0,
    "outdir": "velocity_demo",
}
ERRORS = {
    "bad_value": "{arg} must be {rule}, got {value}",
    "auto_needs_n_states": "--terminal-states auto needs --n-states",
    "n_states_unused": "--n-states is used only with --terminal-states auto",
    "threshold_needed": "--terminal-states auto needs --stability-threshold",
    "threshold_unused": "--stability-threshold is used only with --terminal-states "
    "auto",
    "bad_counts": "layer {layer!r} must hold non-negative integer counts",
    "negative_x": "X has {n} negative value(s); X must hold counts or log-normalised "
    "values",
    "zero_x": "X is all zero; X must hold counts or log-normalised values",
    "no_unspliced": "layer 'unspliced' is all zero; velocity needs unspliced counts",
    "no_rep": "obsm[{rep!r}] not found; name an existing representation, or "
    "X_pca to compute one",
    "rep_too_narrow": "--n-pcs {n_pcs} exceeds the {width} columns of obsm[{rep!r}]",
    "missing_file": "input file not found: {path}",
    "missing_layer": "layer not found: {layer}; velocity needs spliced and "
    "unspliced counts (velocyto, STARsolo or alevin-fry)",
    "no_umap": "obsm['X_umap'] not found; run sc-embed or sc.tl.umap first",
    "missing_column": "obs column not found: {col}",
    "missing_id_column": "var column not found: {col}; name the column of Ensembl "
    "gene ids, or pass --gene-id-col none if the source has none",
    "one_group": "obs column {col!r} has {n} group(s); fates need at least 2",
    "terminal_absent": "terminal states not in obs column {col!r}: {groups}",
    "too_few_genes": "--n-top-genes {n_top} exceeds the {n_kept} genes left after "
    "--min-shared-counts {min_shared}",
    "too_many_pcs": "--n-pcs {n_pcs} must be below min(cells, genes) = {limit}",
    "macrostates_failed": "GPCCA could not form {n} macrostates ({reason}); "
    "ask the user for another --n-states",
    "no_terminal": "no macrostate of {n} has stability >= {t}; "
    "ask the user for another --n-states or name the terminal groups",
    "fates_failed": "fate probabilities failed (CellRank solver gmres, tol 1e-6, "
    "row-sum tol 1e-3): {reason}; try other terminal states or --n-states, or ask "
    "the user about a direct solver",
}
PACKAGES = [
    "scvelo",
    "cellrank",
    "anndata",
    "scanpy",
    "numpy",
    "pandas",
    "scipy",
    "matplotlib",
    "plotnine",
]
# Fixed method settings (package defaults, listed in SKILL.md): scVelo and
# CellRank options not named below stay at their 0.3.4 and 2.3.3 defaults.
# Gene rank for the phase portraits: scVelo's own fit score per mode.
SCORE = {"stochastic": "velocity_r2", "dynamical": "fit_likelihood"}
N_PHASE_GENES = 4
PSEUDOTIME = "velocity pseudotime"


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--adata")
    parser.add_argument("--gene-id-col")
    parser.add_argument("--mode")
    parser.add_argument("--min-shared-counts", type=int)
    parser.add_argument("--n-top-genes", type=int)
    parser.add_argument("--hvg-flavor", choices=["seurat", "cell_ranger"])
    parser.add_argument("--use-rep")
    parser.add_argument(
        "--kernel-model", choices=["deterministic", "stochastic", "monte_carlo"]
    )
    parser.add_argument("--stability-threshold", type=float)
    parser.add_argument("--n-pcs", type=int)
    parser.add_argument("--n-neighbors", type=int)
    parser.add_argument("--groupby")
    parser.add_argument("--terminal-states")
    parser.add_argument("--n-states", type=int)
    parser.add_argument("--context")
    parser.add_argument("--reference")
    parser.add_argument("--seed", type=int)
    return parse_required(parser, REQUIRED, DEMO, argv, optional=OPTIONAL)


def check_values(p):
    """Return the terminal groups as a list, or None for `auto`."""
    rules = [
        ("--mode", p["mode"], p["mode"] in SCORE, "stochastic or dynamical"),
        (
            "--min-shared-counts",
            p["min_shared_counts"],
            p["min_shared_counts"] >= 0,
            "an integer >= 0",
        ),
        ("--n-top-genes", p["n_top_genes"], p["n_top_genes"] >= 2, "an integer >= 2"),
        ("--n-pcs", p["n_pcs"], p["n_pcs"] >= 2, "an integer >= 2"),
        ("--n-neighbors", p["n_neighbors"], p["n_neighbors"] >= 2, "an integer >= 2"),
        ("--seed", p["seed"], p["seed"] >= 0, "an integer >= 0"),
    ]
    check_rules(ERRORS, rules)
    auto = p["terminal_states"] == "auto"
    if auto and p["n_states"] is None:
        fail(ERRORS, "auto_needs_n_states")
    if not auto and p["n_states"] is not None:
        fail(ERRORS, "n_states_unused")
    if auto and p["stability_threshold"] is None:
        fail(ERRORS, "threshold_needed")
    if not auto and p["stability_threshold"] is not None:
        fail(ERRORS, "threshold_unused")
    if auto:
        threshold = p["stability_threshold"]
        if not 0 < threshold <= 1:
            fail(
                ERRORS,
                "bad_value",
                arg="--stability-threshold",
                rule="in (0, 1]",
                value=threshold,
            )
        if p["n_states"] < 2:
            fail(
                ERRORS,
                "bad_value",
                arg="--n-states",
                rule="an integer >= 2",
                value=p["n_states"],
            )
        return None
    terminal = [g.strip() for g in p["terminal_states"].split(",") if g.strip()]
    if not terminal:
        fail(
            ERRORS,
            "bad_value",
            arg="--terminal-states",
            rule="a comma list of groups or auto",
            value=repr(p["terminal_states"]),
        )
    return terminal


def load(p, terminal):
    """Step 1: read the h5ad and check every field the later steps use."""
    path = Path(p["adata"])
    if not path.is_file():
        fail(ERRORS, "missing_file", path=path)
    adata = ad.read_h5ad(path)
    check_unique(adata.var_names, "gene names")
    check_unique(adata.obs_names, "cell ids")
    id_col = p["gene_id_col"]
    if id_col != "none" and id_col not in adata.var.columns:
        fail(ERRORS, "missing_id_column", col=id_col)
    ids = None if id_col == "none" else adata.var[id_col].astype(str).tolist()
    id_map = check_gene_ids(ids, adata.var_names.tolist())
    # X is normalised and ranked for HVGs, so it needs the same check as the layers.
    check_finite(adata.X, "X")
    x = adata.X.data if sparse.issparse(adata.X) else np.asarray(adata.X)
    n_negative = int((x < 0).sum())
    if n_negative:
        fail(ERRORS, "negative_x", n=n_negative)
    if not x.any():
        fail(ERRORS, "zero_x")
    for layer in ("spliced", "unspliced"):
        if layer not in adata.layers:
            fail(ERRORS, "missing_layer", layer=layer)
        counts = adata.layers[layer]
        values = counts.data if sparse.issparse(counts) else np.asarray(counts)
        # NaN is refused: the moments and the velocity fit have no missing value.
        check_finite(values, f"layer {layer!r}")
        if not (np.all(values >= 0) and np.all(values == np.round(values))):
            fail(ERRORS, "bad_counts", layer=layer)
        if layer == "unspliced" and not np.any(values):
            fail(ERRORS, "no_unspliced")
    if "X_umap" not in adata.obsm:
        fail(ERRORS, "no_umap")
    # The stream plot runs after the outdir is made; NaN there would leave it half.
    check_finite(adata.obsm["X_umap"], "obsm 'X_umap'")
    if p["use_rep"] in adata.obsm:
        check_finite(adata.obsm[p["use_rep"]], f"obsm {p['use_rep']!r}")
    col = p["groupby"]
    if col not in adata.obs.columns:
        fail(ERRORS, "missing_column", col=col)
    # Step 2: every cell needs a group; groups become categorical and an existing
    # category order is kept.
    check_labels(adata.obs, [col])
    if not isinstance(adata.obs[col].dtype, pd.CategoricalDtype):
        adata.obs[col] = adata.obs[col].astype(str).astype("category")
    adata.obs[col] = adata.obs[col].cat.remove_unused_categories()
    levels = list(adata.obs[col].cat.categories)
    if len(levels) < 2:
        fail(ERRORS, "one_group", col=col, n=len(levels))
    absent = [g for g in terminal or [] if g not in levels]
    if absent:
        fail(ERRORS, "terminal_absent", col=col, groups=", ".join(absent))
    return adata, levels, id_map


def preprocess(adata, p):
    """Steps 3-4: gene filter, normalise, HVG subset, PCA, neighbours, moments.

    Returns the input gene ids and zero-count genes, for the status column.
    """
    genes_input = adata.var_names.tolist()
    counts = adata.layers["spliced"].sum(axis=0) + adata.layers["unspliced"].sum(axis=0)
    zero = set(adata.var_names[np.asarray(counts).ravel() == 0])
    scv.pp.filter_genes(adata, min_shared_counts=p["min_shared_counts"])
    if p["n_top_genes"] > adata.n_vars:
        fail(
            ERRORS,
            "too_few_genes",
            n_top=p["n_top_genes"],
            n_kept=adata.n_vars,
            min_shared=p["min_shared_counts"],
        )
    rep = p["use_rep"]
    if rep in adata.obsm:
        width = adata.obsm[rep].shape[1]
        if p["n_pcs"] > width:
            fail(ERRORS, "rep_too_narrow", n_pcs=p["n_pcs"], width=width, rep=rep)
    elif rep != "X_pca":
        fail(ERRORS, "no_rep", rep=rep)
    else:
        limit = min(adata.n_obs, p["n_top_genes"])
        if p["n_pcs"] >= limit:
            fail(ERRORS, "too_many_pcs", n_pcs=p["n_pcs"], limit=limit)
    # X is already normalised and logged when uns["log1p"] is set (sc-embed output):
    # scVelo then scales only the layers that still hold counts, inside moments().
    if "log1p" not in adata.uns:
        scv.pp.normalize_per_cell(adata)
        sc.pp.log1p(adata)
    sc.pp.highly_variable_genes(
        adata, n_top_genes=p["n_top_genes"], flavor=p["hvg_flavor"], subset=True
    )
    # An existing representation is used as it is; only X_pca is ever computed.
    if rep not in adata.obsm:
        sc.pp.pca(adata, n_comps=p["n_pcs"], random_state=p["seed"])
    sc.pp.neighbors(
        adata,
        n_pcs=p["n_pcs"],
        n_neighbors=p["n_neighbors"],
        use_rep=rep,
        random_state=p["seed"],
    )
    scv.pp.moments(adata, n_pcs=None, n_neighbors=None)
    return genes_input, zero


def fates(adata, terminal, p):
    """Steps 7-8: VelocityKernel, GPCCA terminal states, fate probabilities."""
    vk = cr.kernels.VelocityKernel(adata).compute_transition_matrix(
        model=p["kernel_model"], n_jobs=1, show_progress_bar=False
    )
    g = cr.estimators.GPCCA(vk)
    if terminal is None:
        try:
            g.compute_macrostates(n_states=p["n_states"], cluster_key=p["groupby"])
        except ValueError as exc:
            fail(ERRORS, "macrostates_failed", n=p["n_states"], reason=exc)
        try:
            g.predict_terminal_states(
                method="stability", stability_threshold=p["stability_threshold"]
            )
        except ValueError:
            fail(ERRORS, "no_terminal", n=p["n_states"], t=p["stability_threshold"])
    else:
        # Every cell of a named group is absorbing (the dict form of the API).
        col = adata.obs[p["groupby"]]
        g.set_terminal_states(
            states={s: adata.obs_names[col == s].tolist() for s in terminal},
            cluster_key=p["groupby"],
        )
    # CellRank 2.3.3 defaults: gmres, tol 1e-6, check_sum_tol 1e-3. On real data
    # gmres can return negative or non-normalised rows; stop with a fixed error.
    try:
        g.compute_fate_probabilities(
            solver="gmres", use_petsc=False, n_jobs=1, show_progress_bar=False
        )
    except ValueError as exc:
        fail(ERRORS, "fates_failed", reason=exc)
    lineages = g.fate_probabilities
    probs = pd.DataFrame(
        np.asarray(lineages), index=adata.obs_names, columns=list(lineages.names)
    )
    # Lineage objects do not round-trip through h5ad; store a plain array.
    adata.obsm["lineages_fwd"] = probs.to_numpy()
    adata.uns["lineages_fwd_names"] = list(probs.columns)
    adata.uns.pop("eigendecomposition_fwd", None)
    adata.obs["term_states_fwd"] = adata.obs["term_states_fwd"].astype(str)
    return probs


def fate_notes(means, terminal):
    """Caption text for fates that hold by construction, not by the data.

    `means` is the mean fate probability per group (rows) and terminal state.
    """
    if means.shape[1] == 1:
        return " With one terminal state every fate is 100% by construction."
    notes = ""
    if terminal:
        notes += (
            " Each terminal group reads 100% towards its own state because its cells"
            " are set absorbing."
        )
    rounded = means.round(3)
    for _, same in rounded.groupby(list(rounded.columns), sort=False):
        if len(same) > 1:
            notes += (
                f" {', '.join(same.index)} have the same mean fate vector to 3 "
                "decimals; the fates do not separate them."
            )
    return notes


def frame_umap(ax):
    ax.set_aspect("equal", adjustable="datalim")
    ax.set_xticks([])
    ax.set_yticks([])
    ax.set_xlabel("UMAP 1")
    ax.set_ylabel("UMAP 2")


def phase_slope(var, mode):
    """Steady-state ratio Mu / Ms of each gene's fit, drawn on its phase portrait."""
    if mode == "stochastic":
        return var["velocity_gamma"]
    # scVelo's dynamical model fits u / scaling; steady state is u = gamma/beta s.
    return var["fit_scaling"] * var["fit_gamma"] / var["fit_beta"]


def draw_figures(figures, adata, p, levels, pal, cells, by_group, top):
    col = p["groupby"]
    umap = pd.DataFrame(adata.obsm["X_umap"][:, :2], columns=["UMAP 1", "UMAP 2"])
    umap[col] = adata.obs[col].to_numpy()
    umap[["velocity UMAP 1", "velocity UMAP 2"]] = adata.obsm["velocity_umap"][:, :2]

    adata.uns[f"{col}_colors"] = [pal[lv] for lv in levels]
    fig, ax = plt.subplots(layout="constrained")
    scv.pl.velocity_embedding_stream(
        adata,
        basis="umap",
        color=col,
        ax=ax,
        show=False,
        title="",
        legend_loc="right margin",
        size=8,
        alpha=0.6,
        linewidth=0.6,
        arrow_size=0.6,
        frameon=True,
    )
    frame_umap(ax)
    # scVelo leaves NaN line widths on stream segments where the grid holds too
    # little mass; Agg draws them as nothing, the PDF backend refuses them.
    for stream in ax.collections:
        if isinstance(stream, LineCollection):
            widths = np.asarray(stream.get_linewidths(), dtype=float)
            stream.set_linewidths(np.nan_to_num(widths, nan=0.0))
    save_panel(fig, umap, figures, "velocity_stream", 120, 89)
    plt.close(fig)

    umap[PSEUDOTIME] = cells.loc[adata.obs_names, PSEUDOTIME].to_numpy()
    fig, ax = plt.subplots(layout="constrained")
    dots = ax.scatter(
        umap["UMAP 1"],
        umap["UMAP 2"],
        s=2,
        c=umap[PSEUDOTIME],
        cmap="viridis",
        rasterized=True,
    )
    fig.colorbar(dots, ax=ax, label=PSEUDOTIME)
    frame_umap(ax)
    save_panel(fig, umap, figures, "umap_velocity_pseudotime", 89, 75)
    plt.close(fig)

    fate_pal = categorical_palette(by_group["terminal_state"].cat.categories)
    plot = plot_composition(
        by_group,
        col,
        "terminal_state",
        "fate probability",
        fate_pal,
        x_label="group",
        y_label="share of fate probability",
        fill_label="terminal state",
    ) + theme(axis_text_x=element_text(rotation=45, ha="right"))
    save_panel(plot, by_group, figures, "fate_by_group", 89, 70)

    slope = phase_slope(adata.var, p["mode"])
    phase = pd.concat(
        [
            pd.DataFrame(
                {
                    "gene": gene,
                    "cell": adata.obs_names,
                    col: adata.obs[col].to_numpy(),
                    "Ms": adata[:, gene].layers["Ms"].ravel(),
                    "Mu": adata[:, gene].layers["Mu"].ravel(),
                }
            )
            for gene in top
        ]
    )
    fig, axes = plt.subplots(1, len(top), layout="constrained", squeeze=False)
    for ax, gene in zip(axes.flat, top, strict=True):
        g = phase[phase["gene"] == gene]
        ax.scatter(g["Ms"], g["Mu"], s=2, c=[pal[lv] for lv in g[col]], rasterized=True)
        xs = np.array([0, g["Ms"].max()])
        ax.plot(xs, slope[gene] * xs, ls="--", lw=0.6, c="black")
        ax.annotate(gene, (0.02, 0.9), xycoords="axes fraction")
        ax.set_xlabel("spliced (Ms)")
    axes.flat[0].set_ylabel("unspliced (Mu)")
    save_panel(fig, phase, figures, "phase_portraits", 45 * len(top), 45)
    plt.close(fig)


def analyse(argv, full_argv):
    # Read the input and check the arguments -----------------------------------
    p = parse_args(argv)
    terminal = check_values(p)
    adata, levels, id_map = load(p, terminal)
    col = p["groupby"]
    seed_everything(p["seed"])
    sc.settings.n_jobs = 1
    scv.settings.verbosity = 0
    cr.settings.logging_level = "ERROR"

    # Preprocess ---------------------------------------------------------------
    # Preprocess before make_outdir: its gene and PC checks leave no outdir.
    if Path(p["outdir"]).exists():
        make_outdir(p["outdir"])  # fails now, not after the slow steps
    genes_input, zero = preprocess(adata, p)
    n_genes_input = len(genes_input)

    # Velocity, graph and pseudotime -------------------------------------------
    # Steps 5-6: velocity, velocity graph, velocity pseudotime, UMAP projection.
    if p["mode"] == "dynamical":
        scv.tl.recover_dynamics(adata, n_jobs=1, show_progress_bar=False)
    scv.tl.velocity(adata, mode=p["mode"])
    scv.tl.velocity_graph(adata, n_jobs=1, show_progress_bar=False)
    # scVelo calls eigsh with no start vector; scipy 1.18 then seeds ARPACK from
    # OS entropy and pseudotime drifts ~1e-5 between runs. Pin a seeded v0;
    # drop the patch once scVelo passes v0 or a random_state itself.
    eigsh = linalg.eigsh
    v0 = np.random.default_rng(p["seed"]).uniform(-1, 1, adata.n_obs)
    with mock.patch.object(linalg, "eigsh", lambda m, **kw: eigsh(m, v0=v0, **kw)):
        scv.tl.velocity_pseudotime(adata)
    scv.tl.velocity_embedding(adata, basis="umap")

    # Fate probabilities -------------------------------------------------------
    probs = fates(adata, terminal, p)
    states = list(probs.columns)

    # Cell and group tables ----------------------------------------------------
    # The outdir is made only after every step that can fail, so none is left half.
    outdir = make_outdir(p["outdir"])
    (outdir / "data").mkdir()

    groups = adata.obs[col].astype(str).to_numpy()
    cells = pd.DataFrame(
        {
            "cell": adata.obs_names,
            col: groups,
            PSEUDOTIME: adata.obs["velocity_pseudotime"].to_numpy(),
        }
    ).sort_values("cell")
    cells.rename(columns={PSEUDOTIME: "velocity_pseudotime"}).to_csv(
        outdir / "tables" / "velocity_pseudotime.tsv", sep="\t", index=False
    )
    cells = cells.set_index("cell", drop=False)

    fate_table = probs.assign(cell=probs.index, **{col: groups})[
        ["cell", col, *states]
    ].sort_values("cell")
    fate_table.to_csv(
        outdir / "tables" / "fate_probabilities.tsv", sep="\t", index=False
    )
    means = probs.assign(**{col: groups}).groupby(col)[states].mean().reindex(levels)
    by_group = (
        means.rename_axis(index=col, columns="terminal_state")
        .stack()
        .rename("fate probability")
        .reset_index()
    )
    by_group[col] = pd.Categorical(by_group[col], categories=levels)
    by_group["terminal_state"] = pd.Categorical(
        by_group["terminal_state"], categories=states
    )
    n_cells = adata.obs[col].value_counts()
    by_group["n_cells"] = n_cells.loc[by_group[col]].to_numpy()
    by_group = by_group.sort_values([col, "terminal_state"]).reset_index(drop=True)
    by_group.rename(columns={"fate probability": "mean_fate_probability"}).to_csv(
        outdir / "tables" / "fate_by_group.tsv", sep="\t", index=False
    )

    # Gene table, top genes and the object -------------------------------------
    score = SCORE[p["mode"]]
    fitted = adata.var.filter(regex="^(velocity|fit)_").rename_axis("gene_symbol")
    # Genes filtered out (counts, HVG) were never fit: NA stats and a status.
    reasons = {
        g: "not_detected" if g in zero else "not_tested"
        for g in genes_input
        if g not in adata.var_names
    }
    genes = with_status(fitted.reset_index(), genes_input, "gene_symbol", reasons)
    genes.insert(0, "gene_id", genes["gene_symbol"].map(id_map))
    genes = genes.sort_values("gene_symbol")
    genes.to_csv(
        outdir / "tables" / "velocity_genes.tsv", sep="\t", index=False, na_rep="NA"
    )
    status_counts = genes["status"].value_counts().to_dict()
    top = (
        genes[genes["status"] == "tested"]
        .sort_values([score, "gene_symbol"], ascending=[False, True])["gene_symbol"]
        .head(N_PHASE_GENES)
        .tolist()
    )
    adata.write_h5ad(outdir / "data" / "velocity.h5ad")

    # Draw the figures ---------------------------------------------------------
    pal = categorical_palette(levels)
    plt.switch_backend("Agg")
    draw_figures(outdir / "figures", adata, p, levels, pal, cells, by_group, top)

    # Report text --------------------------------------------------------------
    medians = cells.groupby(col)[PSEUDOTIME].median().loc[levels]
    mode_note = "steady-state model" if p["mode"] == "stochastic" else "dynamical model"
    graph = (
        f"velocity graph on {p['n_pcs']} PCs of {p['use_rep']} "
        f"({adata.n_vars} highly variable genes, {p['hvg_flavor']}), "
        f"{p['n_neighbors']} neighbours, seed {p['seed']}; UMAP from the input "
        "X_umap, not recomputed"
    )
    notes = fate_notes(means, terminal)
    how = (
        f"every cell of {', '.join(terminal)} absorbing"
        if terminal
        else f"GPCCA on {p['n_states']} macrostates, "
        f"stability >= {p['stability_threshold']}"
    )
    captions = {
        "velocity_stream": f"UMAP of {adata.n_obs} cells coloured by {col}, with "
        f"scVelo velocity ({mode_note}) projected as streamlines ({graph}); arrows "
        "are a model projection, not measured movement.",
        "umap_velocity_pseudotime": f"UMAP of {adata.n_obs} cells coloured by "
        "scVelo velocity pseudotime (0 at the inferred root cells, 1 at the end "
        f"points; {graph}).",
        "fate_by_group": f"Mean CellRank predicted fate probability per {col} group "
        f"towards each of {len(states)} terminal states ({how}; "
        f"{p['kernel_model']} kernel); bars sum to 100%; "
        "a model prediction, not observed lineage." + notes,
        "phase_portraits": f"Phase portraits of the {len(top)} genes with the "
        f"highest {score}: smoothed unspliced (Mu) against spliced (Ms) per cell, "
        f"moments over {p['n_neighbors']} neighbours, coloured by group; the dashed "
        "line is the fitted steady-state ratio.",
    }
    summary = [
        f"{adata.n_obs} cells, {adata.n_vars} of {n_genes_input} genes tested "
        f"(the rest filtered, not tested), {p['mode']} velocity; top "
        f"genes by {score}: {', '.join(top)}.",
        "Median velocity pseudotime by group: "
        + ", ".join(f"{lv} {v:.3f}" for lv, v in medians.items())
        + ".",
        f"Terminal states: {', '.join(states)} ({how}); fates are model predictions."
        + notes,
    ]

    # Write report, result and provenance --------------------------------------
    keys = [*REQUIRED, *OPTIONAL]
    write_report(outdir, f"Velocity: {p['mode']} model", p, keys, summary, captions)
    result = {
        "n_cells": adata.n_obs,
        "n_genes": adata.n_vars,
        "n_genes_input": n_genes_input,
        "status_counts": status_counts,
        "gene_id_col": p["gene_id_col"],
        "mode": p["mode"],
        "terminal_states": states,
        "top_genes": top,
        "median_velocity_pseudotime": medians.round(6).to_dict(),
        "params": p,
        "seed": p["seed"],
    }
    artifacts = [
        "report.md",
        "tables/fate_by_group.tsv",
        "figures/velocity_stream.png",
    ]
    write_result(
        outdir,
        result,
        summary,
        artifacts,
        context=p["context"],
        reference=p["reference"],
    )
    write_reproducibility(outdir, __file__, p, keys, full_argv, PACKAGES)
    return outdir


if __name__ == "__main__":
    raise SystemExit(run("velocity", analyse))
