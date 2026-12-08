"""Input guards, sparse diagnostics and reruns for scripts/sc_normalize.py.

Issues 31, 32 and 57. Run from the repository root with pytest.
"""

import sys

import anndata as ad
import numpy as np
import pandas as pd
import pytest
from scipy import sparse
from test_sc_normalize import (
    ARGS,
    DSB_ARGS,
    EXAMPLES,
    SCRIPT,
    edited,
    is_error,
    result,
    run,
    run_with,
)

sys.path.insert(0, str(SCRIPT.parent))
import sc_normalize  # noqa: E402


def test_missing_gene_id_exits_2(tmp_path):
    def blank(adata):
        ids = adata.var["gene_ids"].astype(object)
        ids.iloc[1] = np.nan
        adata.var["gene_ids"] = ids

    completed = run_with(tmp_path, adata=edited(tmp_path, "demo.h5ad", blank))
    assert is_error(completed, "1 gene symbol(s) have no gene id: G001")
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("n", [0, 1, 2])
@pytest.mark.parametrize("base", [ARGS, DSB_ARGS], ids=["pearson", "dsb"])
def test_too_few_cells_refused(tmp_path, n, base):
    source = "demo.h5ad" if base is ARGS else "demo_adt.h5ad"
    path = tmp_path / "small.h5ad"
    ad.read_h5ad(EXAMPLES / source)[:n].copy().write_h5ad(path)
    completed = run_with(tmp_path, base=base, adata=str(path))
    message = f"--adata has {n} cells; the PC1 diagnostic needs more than 2"
    assert is_error(completed, message)


def test_too_few_detected_features_refused(tmp_path):
    def keep_two(adata):
        x = adata.X.toarray()
        x[:, 2:] = 0
        x[:, :2] += 1  # no cell is empty
        adata.X = sparse.csr_matrix(x)

    completed = run_with(tmp_path, adata=edited(tmp_path, "demo.h5ad", keep_two))
    message = "--adata has 2 features with a count; the PC1 diagnostic needs more"
    assert is_error(completed, message)


def test_no_empty_droplets_refused(tmp_path):
    path = tmp_path / "empty.h5ad"
    ad.read_h5ad(EXAMPLES / "demo_empty.h5ad")[:0].copy().write_h5ad(path)
    completed = run_with(tmp_path, base=DSB_ARGS, empty_droplets=str(path))
    assert is_error(completed, "--empty-droplets has 0 droplets; dsb needs 2 or more")


def test_tables_keep_a_sparse_matrix_sparse(monkeypatch):
    """Issue 31: log1p output stays sparse in the diagnostics (no dense copy)."""

    def no_dense(x):
        raise AssertionError("tables() densified a matrix")

    monkeypatch.setattr(sc_normalize, "dense", no_dense)
    rng = np.random.default_rng(0)
    counts = rng.poisson(rng.gamma(1.0, 1.0, (60, 40))).astype(float)
    counts[:, 0] += 1  # every cell has a count
    x = np.log1p(counts / counts.sum(axis=1, keepdims=True) * 1e4)
    adata = ad.AnnData(
        X=sparse.csr_matrix(x),
        obs=pd.DataFrame(index=[f"c{i:02d}" for i in range(60)]),
        var=pd.DataFrame(index=[f"g{i:02d}" for i in range(40)]),
    )
    adata.layers["counts"] = sparse.csr_matrix(counts)
    per_cell, per_feature = sc_normalize.tables(adata, seed=0)

    # Independent recompute on the dense arrays.
    assert np.allclose(per_cell["library_size"], counts.sum(axis=1))
    assert np.allclose(per_cell["normalised_total"], x.sum(axis=1))
    assert np.array_equal(per_cell["n_detected"], (counts > 0).sum(axis=1))
    assert np.allclose(per_feature["mean_counts"], counts.mean(axis=0))
    assert np.allclose(per_feature["var_counts"], counts.var(axis=0, ddof=1))
    assert np.allclose(per_feature["mean_normalised"], x.mean(axis=0))
    assert np.allclose(per_feature["var_normalised"], x.var(axis=0, ddof=1))
    centred = x - x.mean(axis=0)
    u, s, _ = np.linalg.svd(centred, full_matrices=False)
    assert np.allclose(np.abs(per_cell["pc1"]), np.abs(u[:, 0] * s[0]))


def test_dsb_rerun_is_identical(tmp_path):
    """dsb fits a GMM per cell; the same seed gives the same tables and values."""
    outs = [tmp_path / "first", tmp_path / "second"]
    for out in outs:
        completed = run("--demo", "--method", "dsb", "--outdir", str(out))
        assert completed.returncode == 0, completed.stderr
    for name in ["per_cell_summary.tsv", "gene_mean_variance.tsv"]:
        first, second = (out / "tables" / name for out in outs)
        assert first.read_bytes() == second.read_bytes(), name
    first, second = (ad.read_h5ad(out / "data" / "normalized.h5ad") for out in outs)
    assert np.array_equal(first.X, second.X)


def test_constant_feature_runs(tmp_path):
    """A feature with the same count in every cell has variance 0 (log10 -inf)."""

    def constant(adata):
        x = adata.X.toarray()
        x[:, 0] = 3
        adata.X = sparse.csr_matrix(x)

    completed = run_with(
        tmp_path,
        method="log1p",
        target_sum="10000",
        drop=("--theta", "--clip"),
        adata=edited(tmp_path, "demo.h5ad", constant),
    )
    assert completed.returncode == 0, completed.stderr
    assert result(tmp_path / "out")["status_counts"] == {"tested": 300}
    table = pd.read_csv(tmp_path / "out/tables/gene_mean_variance.tsv", sep="\t")
    row = table.set_index("feature").loc["G000"]
    assert row["mean_counts"] == 3 and row["var_counts"] == 0
    mean_variance = pd.read_csv(tmp_path / "out/figures/mean_variance.csv")
    assert np.isfinite(mean_variance["log10_variance"]).all()
    assert "G000" not in set(
        mean_variance.loc[mean_variance["stage"] == "counts", "feature"]
    )
