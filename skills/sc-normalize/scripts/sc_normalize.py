"""Purpose: normalise one count h5ad by log1p, analytic Pearson residuals or ADT dsb.
Inputs:  --adata <file.h5ad> with raw integer counts in X (RNA, or ADT for dsb);
         --empty-droplets <file.h5ad> with ADT counts of empty drops (dsb only)
Outputs: <outdir>/report.md, result.json, data/normalized.h5ad, tables/, figures/,
         reproducibility/
Run:     python scripts/sc_normalize.py --demo --outdir demo_out
Notes:   Every analysis argument is required; --demo alone pins the demo values.
         Steps run in a fixed order; see SKILL.md. Bad input: "ERROR: ..." and exit 2.
"""

import argparse
import warnings
from pathlib import Path

import anndata as ad
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import sparse, stats
from threadpoolctl import threadpool_limits

from plots import plot_scatter_fit
from skillkit import (
    check_finite,
    check_gene_ids,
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
from theme import save_panel

SKILL_DIR = Path(__file__).resolve().parents[1]
EXAMPLES = SKILL_DIR / "examples"
REQUIRED = ["adata", "method", "layer_out", "seed", "reference", "context"]
METHOD_ARGS = {
    "log1p": ["target_sum", "gene_id_col"],
    "pearson": ["theta", "clip", "gene_id_col"],
    "dsb": ["empty_droplets", "isotype_controls", "dsb_pseudocount"],
}
OPTIONAL = list(dict.fromkeys(k for keys in METHOD_ARGS.values() for k in keys))
# --gene-id-col value for a source with no gene ids: gene_id is then written as NA.
NO_IDS = "none"
# Demo-only values, not defaults: SKILL.md lists them under the same label.
DEMO = {
    "method": "pearson",
    "layer_out": "normalized",
    "seed": 0,
    "reference": "synthetic demo features, no genome build",
    "context": "synthetic demo: 3 groups x 200 cells, RNA and ADT, no real tissue",
    "outdir": "sc_normalize_demo",
}
DEMO_BY_METHOD = {
    "log1p": {
        "adata": str(EXAMPLES / "demo.h5ad"),
        "target_sum": 1e4,
        "gene_id_col": "gene_ids",
    },
    "pearson": {
        "adata": str(EXAMPLES / "demo.h5ad"),
        "theta": 100.0,
        "clip": 25.0,
        "gene_id_col": "gene_ids",
    },
    "dsb": {
        "adata": str(EXAMPLES / "demo_adt.h5ad"),
        "empty_droplets": str(EXAMPLES / "demo_empty.h5ad"),
        "isotype_controls": "IgG1,IgG2a,IgG2b",
        "dsb_pseudocount": 10.0,
    },
}

ERRORS = {
    "bad_value": "{arg} must be {rule}, got {value}",
    "method_needs": "--method {method} needs: {flags}",
    "method_unused": "--method {method} does not use: {flags}",
    "missing_file": "input file not found: {path}",
    "missing_var_column": "var column not found in --adata: {col}; name the column "
    "of Ensembl gene ids, or pass --gene-id-col none",
    "bad_counts": "counts in X of {path} must be non-negative integers (raw counts)",
    "empty_cells": "{n} cells have zero total counts; filter them first (sc-qc)",
    "too_few": "--adata has {n} {what}; the PC1 diagnostic needs more than {pcs}",
    "too_few_empty": "--empty-droplets has {n} droplets; dsb needs 2 or more",
    "isotype_missing": "isotype controls not in the ADT features: {names}",
    "panel_mismatch": "--adata and --empty-droplets must have the same features "
    "in the same order",
    "barcode_overlap": "{n} barcodes are in both --adata and --empty-droplets",
    "flat_empty": "features with zero variance in the empty droplets: {names}",
}

# Fixed method settings, listed in SKILL.md: dsb standardises by the empty
# droplets and regresses out the technical component (denoise_counts=True,
# scale_factor="standardize"; Mule et al. 2022, muon 0.2.0 defaults).
# Diagnostics only: PC1 from 2 seeded arpack PCs; the 6 most variable features
# in the value-distribution figure; 20 quantile bins for the mean-variance trend.
N_DIAG_PCS = 2
N_TOP_SHOWN = 6
TREND_BINS = 20
PACKAGES = [
    "scanpy",
    "anndata",
    "muon",
    "mudata",
    "scikit-learn",
    "numpy",
    "pandas",
    "scipy",
    "matplotlib",
    "threadpoolctl",
]


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--adata")
    parser.add_argument("--method", choices=list(METHOD_ARGS))
    parser.add_argument("--layer-out")
    parser.add_argument("--seed", type=int)
    parser.add_argument("--reference")
    parser.add_argument("--context")
    parser.add_argument("--gene-id-col")
    parser.add_argument("--target-sum", type=float)
    parser.add_argument("--theta", type=float)
    parser.add_argument("--clip", type=float)
    parser.add_argument("--empty-droplets")
    parser.add_argument("--isotype-controls")
    parser.add_argument("--dsb-pseudocount", type=float)
    p = parse_required(
        parser, REQUIRED, DEMO, argv, optional=OPTIONAL, demo_extra=("outdir", "method")
    )
    p = {k: p.get(k) for k in [*REQUIRED, *OPTIONAL, "outdir"]}
    if "--demo" in argv:
        p.update(DEMO_BY_METHOD[p["method"]])
    return p


def check_values(p):
    method = p["method"]
    needs = [k for k in METHOD_ARGS[method] if p[k] is None]
    if needs:
        flags = " ".join(f"--{k.replace('_', '-')}" for k in needs)
        fail(ERRORS, "method_needs", method=method, flags=flags)
    unused = [k for k in OPTIONAL if k not in METHOD_ARGS[method] and p[k] is not None]
    if unused:
        flags = " ".join(f"--{k.replace('_', '-')}" for k in unused)
        fail(ERRORS, "method_unused", method=method, flags=flags)
    rules = [
        ("--target-sum", p["target_sum"], "> 0"),
        ("--theta", p["theta"], "> 0"),
        ("--clip", p["clip"], "> 0"),
        ("--dsb-pseudocount", p["dsb_pseudocount"], "> 0"),
    ]
    for arg, value, rule in rules:
        if value is not None and value <= 0:
            fail(ERRORS, "bad_value", arg=arg, rule=rule, value=value)
    if p["seed"] < 0:
        fail(ERRORS, "bad_value", arg="--seed", rule="an integer >= 0", value=p["seed"])
    if p["layer_out"] in ("counts", ""):
        rule = "a layer name other than 'counts', which keeps the input"
        fail(ERRORS, "bad_value", arg="--layer-out", rule=rule, value=p["layer_out"])


def read_counts(path):
    path = Path(path)
    if not path.is_file():
        fail(ERRORS, "missing_file", path=path)
    adata = ad.read_h5ad(path)
    check_unique(adata.var_names, f"feature names in {path}")
    check_unique(adata.obs_names, f"cell ids in {path}")
    values = adata.X.data if sparse.issparse(adata.X) else np.asarray(adata.X)
    # NaN is refused: counts have no missing value.
    check_finite(values, f"X in {path}")
    if not (np.all(values >= 0) and np.all(values == np.round(values))):
        fail(ERRORS, "bad_counts", path=path)
    return adata


def read_gene_ids(adata, col):
    """{symbol: Ensembl id} from var[col]; var_names are the symbols."""
    if col == NO_IDS:
        return check_gene_ids(None, list(adata.var_names))
    if col not in adata.var.columns:
        fail(ERRORS, "missing_var_column", col=col)
    return check_gene_ids(adata.var[col].astype(str).tolist(), list(adata.var_names))


def read_inputs(p):
    """Cells, gene ids (RNA) or empty droplets (dsb); refused before the outdir."""
    adata = read_counts(p["adata"])
    n_empty_cells = int((np.asarray(adata.X.sum(axis=1)).ravel() == 0).sum())
    if n_empty_cells:
        fail(ERRORS, "empty_cells", n=n_empty_cells)
    n_detected = int((np.asarray(adata.X.sum(axis=0)).ravel() > 0).sum())
    for n, what in [(adata.n_obs, "cells"), (n_detected, "features with a count")]:
        if n <= N_DIAG_PCS:
            fail(ERRORS, "too_few", n=n, what=what, pcs=N_DIAG_PCS)
    if p["method"] != "dsb":
        return adata, None, read_gene_ids(adata, p["gene_id_col"])
    empty = read_counts(p["empty_droplets"])
    if empty.n_obs < 2:
        fail(ERRORS, "too_few_empty", n=empty.n_obs)
    if list(empty.var_names) != list(adata.var_names):
        fail(ERRORS, "panel_mismatch")
    isotypes = p["isotype_controls"].split(",")
    missing = [name for name in isotypes if name not in adata.var_names]
    if missing:
        fail(ERRORS, "isotype_missing", names=", ".join(missing))
    # muon silently drops empty droplets whose barcode is also a cell.
    overlap = int(empty.obs_names.isin(adata.obs_names).sum())
    if overlap:
        fail(ERRORS, "barcode_overlap", n=overlap)
    # A constant count gives SD 0 after log, so dsb would divide by zero.
    empty_counts = dense(empty.X)
    flat = empty.var_names[(empty_counts == empty_counts[0]).all(axis=0)]
    if len(flat):
        fail(ERRORS, "flat_empty", names=", ".join(flat))
    return adata, empty, None


def dense(x):
    return x.toarray() if sparse.issparse(x) else np.asarray(x)


def normalise(adata, empty, p):
    """Steps 3-5 in place: drop all-zero features, keep counts, normalise X."""
    # Imported here: scanpy and muon pull in numba (~20 s), which a refused run
    # does not need.
    import scanpy as sc

    keep = np.asarray(adata.X.sum(axis=0)).ravel() > 0
    dropped = list(adata.var_names[~keep])
    adata._inplace_subset_var(keep)
    if empty is not None:
        empty._inplace_subset_var(keep)
    adata.layers["counts"] = adata.X.copy()
    method = p["method"]
    if method == "log1p":
        sc.pp.normalize_total(adata, target_sum=p["target_sum"])
        sc.pp.log1p(adata)
    if method == "pearson":
        sc.experimental.pp.normalize_pearson_residuals(
            adata, theta=p["theta"], clip=p["clip"]
        )
    if method == "dsb":
        import muon as mu

        with warnings.catch_warnings():
            # No empty_counts_range: muon warns that every non-cell is empty,
            # which is what --empty-droplets holds.
            warnings.simplefilter("ignore", UserWarning)
            mu.prot.pp.dsb(
                adata,
                empty,
                pseudocount=p["dsb_pseudocount"],
                denoise_counts=True,
                isotype_controls=p["isotype_controls"].split(","),
                scale_factor="standardize",
                random_state=p["seed"],
            )
    # log1p keeps the sparse input sparse; residuals and dsb are dense anyway.
    if method != "log1p":
        adata.X = dense(adata.X)
    adata.layers[p["layer_out"]] = adata.X.copy()
    return dropped


def mean_var(x):
    """Per-column mean and variance (ddof=1); a sparse matrix stays sparse."""
    if not sparse.issparse(x):
        return x.mean(axis=0), x.var(axis=0, ddof=1)
    from sklearn.utils.sparsefuncs import mean_variance_axis

    mean, var = mean_variance_axis(sparse.csr_matrix(x, dtype=float), axis=0)
    return mean, var * x.shape[0] / (x.shape[0] - 1)


def tables(adata, seed):
    """Per-cell and per-feature summaries, plus PC1 of the normalised values.

    Sparse log1p values and counts stay sparse (issue 31: a dense copy of
    24,673 x 15,706 cells ran out of memory at 8 GB); arpack PCA centres them
    implicitly.
    """
    from sklearn.decomposition import PCA

    counts, x = adata.layers["counts"], adata.X
    per_cell = pd.DataFrame(
        {
            "cell": adata.obs_names,
            "library_size": np.asarray(counts.sum(axis=1)).ravel(),
            "normalised_total": np.asarray(x.sum(axis=1)).ravel(),
            "n_detected": np.asarray((counts > 0).sum(axis=1)).ravel(),
        }
    )
    pca = PCA(n_components=N_DIAG_PCS, svd_solver="arpack", random_state=seed)
    per_cell["pc1"] = pca.fit_transform(x)[:, 0]
    per_cell = per_cell.sort_values("cell", ignore_index=True)

    mean_counts, var_counts = mean_var(counts)
    mean_normalised, var_normalised = mean_var(x)
    per_feature = pd.DataFrame(
        {
            "feature": adata.var_names,
            "mean_counts": mean_counts,
            "var_counts": var_counts,
            "mean_normalised": mean_normalised,
            "var_normalised": var_normalised,
        }
    ).sort_values("feature", ignore_index=True)
    return per_cell, per_feature


def draw_figures(figures, adata, per_cell, per_feature, p, isotypes):
    method = p["method"]
    stages = {"counts": "var_counts", "normalised": "var_normalised"}
    long = pd.concat(
        [
            pd.DataFrame(
                {
                    "feature": per_feature["feature"],
                    "stage": stage,
                    "log10_mean_counts": np.log10(per_feature["mean_counts"]),
                    "log10_variance": np.log10(per_feature[col]),
                }
            )
            for stage, col in stages.items()
        ],
        ignore_index=True,
    )
    long = long[np.isfinite(long["log10_variance"])]
    fig, axes = plt.subplots(1, 2, sharex=True, layout="constrained")
    for ax, stage in zip(axes, stages, strict=True):
        part = long[long["stage"] == stage]
        ax.scatter(
            part["log10_mean_counts"], part["log10_variance"], s=2, c="0.5", lw=0
        )
        bins = pd.qcut(part["log10_mean_counts"], TREND_BINS, duplicates="drop")
        trend = part.groupby(bins, observed=True)[
            ["log10_mean_counts", "log10_variance"]
        ].median()
        ax.plot(trend["log10_mean_counts"], trend["log10_variance"], c="#B2182B")
        ax.set_xlabel("log10 mean count")
        ax.set_ylabel(f"log10 variance ({stage})")
    lims = axes[0].get_xlim()
    axes[0].plot(lims, lims, ls="--", lw=0.5, c="black")
    save_panel(fig, long, figures, "mean_variance", 183, 70)
    plt.close(fig)

    depth = pd.DataFrame(
        {
            "log10_library_size": np.log10(per_cell["library_size"]),
            "pc1": per_cell["pc1"],
        }
    )
    plot = plot_scatter_fit(
        depth,
        "log10_library_size",
        "pc1",
        x_label="log10 library size (counts)",
        y_label=f"PC1 ({method})",
    )
    save_panel(plot, depth, figures, "depth_pc1", 89, 70)

    top = per_feature.nlargest(N_TOP_SHOWN, "var_normalised")["feature"].tolist()
    values = pd.DataFrame(dense(adata[:, top].X), columns=top).melt(
        var_name="feature", value_name="value"
    )
    fig, ax = plt.subplots(layout="constrained")
    ax.boxplot(
        [values.loc[values["feature"] == f, "value"] for f in top],
        tick_labels=top,
        showfliers=False,
        medianprops={"color": "black"},
    )
    ax.set_xlabel("feature (by normalised variance)")
    ax.set_ylabel(f"normalised value ({method})")
    save_panel(fig, values, figures, "top_variable_values", 89, 70)
    plt.close(fig)

    if method != "dsb":
        return
    counts = dense(adata.layers["counts"]).astype(float)
    step_one = np.log(counts + p["dsb_pseudocount"])
    is_iso = adata.var_names.isin(isotypes)
    # ponytail: the median non-isotype log count stands in for dsb's per-cell
    # GMM background mean, which muon does not return; fine for panels where
    # most proteins are background in most cells.
    iso = pd.DataFrame(
        {
            "isotype_mean_log": step_one[:, is_iso].mean(axis=1),
            "background_median_log": np.median(step_one[:, ~is_iso], axis=1),
        }
    )
    plot = plot_scatter_fit(
        iso,
        "isotype_mean_log",
        "background_median_log",
        x_label=f"mean isotype log(count + {p['dsb_pseudocount']})",
        y_label=f"median protein log(count + {p['dsb_pseudocount']})",
    )
    save_panel(plot, iso, figures, "isotype_vs_background", 89, 70)


def analyse(argv, argv_run):
    # Read the input and check the arguments -----------------------------------
    p = parse_args(argv)
    check_values(p)
    seed_everything(p["seed"])
    adata, empty, gene_ids = read_inputs(p)
    features = list(adata.var_names)
    outdir = make_outdir(p["outdir"])
    method = p["method"]
    keys = [*REQUIRED, *METHOD_ARGS[method]]

    # Normalise and summarise --------------------------------------------------
    # One BLAS thread: dsb fits a GMM per cell and the PCA sums in a fixed order.
    with threadpool_limits(1):
        dropped = normalise(adata, empty, p)
        per_cell, per_feature = tables(adata, p["seed"])
    n_dropped = len(dropped)

    # Add status to the feature table ------------------------------------------
    # Dropped all-zero features stay as not_detected rows with NA statistics.
    per_feature = with_status(
        per_feature, features, "feature", dict.fromkeys(dropped, "not_detected")
    ).sort_values("feature", ignore_index=True)
    if gene_ids is not None:
        per_feature.insert(1, "gene_id", per_feature["feature"].map(gene_ids))
    tested = per_feature[per_feature["status"] == "tested"]

    # Write the data and tables ------------------------------------------------
    data = outdir / "data"
    data.mkdir()
    adata.write_h5ad(data / "normalized.h5ad")
    per_cell.to_csv(outdir / "tables/per_cell_summary.tsv", sep="\t", index=False)
    per_feature.to_csv(outdir / "tables/gene_mean_variance.tsv", sep="\t", index=False)

    # Draw the figures ---------------------------------------------------------
    rho = abs(stats.spearmanr(per_cell["library_size"], per_cell["pc1"])[0])
    isotypes = (p["isotype_controls"] or "").split(",")
    plt.switch_backend("Agg")
    draw_figures(outdir / "figures", adata, per_cell, tested, p, isotypes)

    # Report text --------------------------------------------------------------
    n_cells, n_features = adata.n_obs, adata.n_vars
    captions = {
        "mean_variance": f"Scatter of log10 variance against log10 mean count for "
        f"{n_features} features, raw counts (left, dashed line: Poisson, variance "
        f"= mean) and {method} values (right); red lines are binned medians.",
        "depth_pc1": f"Scatter of PC1 of the {method} values against log10 library "
        f"size for {n_cells} cells, with a linear fit and 95% CI; |Spearman rho| "
        f"= {rho:.3f}. A strong trend means PC1 still tracks depth.",
        "top_variable_values": f"Box plots of {method} values in {n_cells} cells for "
        f"the {N_TOP_SHOWN} features with the highest normalised variance; "
        "whiskers 1.5 IQR, outliers hidden.",
    }
    if method == "dsb":
        captions["isotype_vs_background"] = (
            "Scatter of each cell's median protein "
            f"log(count + {p['dsb_pseudocount']}) "
            f"against its mean isotype log count, {n_cells} cells, with a linear "
            "fit and 95% CI; a positive trend is the technical component dsb "
            "regresses out."
        )
    summary = [
        f"{n_cells} cells, {n_features} features normalised by {method} into "
        f"X and layers['{p['layer_out']}']; {n_dropped} all-zero features dropped.",
        f"|Spearman rho| of PC1 with library size: {rho:.3f}.",
    ]

    # Write report, result and provenance --------------------------------------
    write_report(outdir, f"Normalise ({method})", p, keys, summary, captions)
    write_result(
        outdir,
        {
            "method": method,
            "n_cells": n_cells,
            "n_features": n_features,
            "n_features_dropped": n_dropped,
            "status_counts": {
                k: int(v) for k, v in per_feature["status"].value_counts().items()
            },
            "gene_id_col": p["gene_id_col"],
            "pc1_depth_abs_spearman": round(float(rho), 4),
            "layer_out": p["layer_out"],
            "seed": p["seed"],
            "params": {k: p[k] for k in [*keys, "outdir"]},
        },
        summary,
        ["report.md", "figures/depth_pc1.png", "figures/mean_variance.png"],
        context=p["context"],
        reference=p["reference"],
    )
    write_reproducibility(outdir, __file__, p, keys, argv_run, PACKAGES)
    return outdir


if __name__ == "__main__":
    raise SystemExit(run("sc-normalize", analyse))
