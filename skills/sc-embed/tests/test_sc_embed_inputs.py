"""Input guards, figure colours and handoff checks for scripts/sc_embed.py.

Issues 29 and 32. Run from the repository root with pytest.
"""

import hashlib
import sys

import anndata as ad
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest
from scipy import sparse
from test_sc_embed import DEMO, SCRIPT, edited_demo, is_error, run_with

sys.path.insert(0, str(SCRIPT.parent))
import sc_embed  # noqa: E402


def umap_cells(n_clusters, n=480):
    """An embedded AnnData with `n_clusters` Leiden clusters and 2 batches."""
    rng = np.random.default_rng(0)
    clusters = [str(i) for i in range(n_clusters)]
    adata = ad.AnnData(
        X=np.zeros((n, 1), dtype=np.float32),
        obs=pd.DataFrame(
            {
                "batch": pd.Categorical(np.tile(["b1", "b2"], n // 2)),
                "leiden": pd.Categorical(np.resize(clusters, n), categories=clusters),
            },
            index=[f"c{i}" for i in range(n)],
        ),
    )
    adata.obsm["X_umap"] = rng.normal(size=(n, 2))
    adata.uns["pca"] = {"variance_ratio": np.full(10, 0.05)}
    by_cluster = (
        adata.obs.groupby(["leiden", "batch"], observed=False)
        .size()
        .rename("n_cells")
        .reset_index()
        .rename(columns={"leiden": "cluster"})
    )
    return adata, by_cluster


def test_sixteen_clusters_get_sixteen_colours(tmp_path):
    plt.switch_backend("Agg")
    adata, by_cluster = umap_cells(16)
    p = {"batch_key": "batch", "n_pcs": 5}
    sc_embed.draw_figures(tmp_path, adata, p, by_cluster)
    source = pd.read_csv(tmp_path / "umap_cluster.csv")
    assert source["cluster"].nunique() == 16
    colours = sc_embed.palette(adata.obs["leiden"].cat.categories)
    assert len(set(colours.values())) == 16


def test_twenty_four_clusters_cycle_23_colours(tmp_path, capsys):
    plt.switch_backend("Agg")
    adata, by_cluster = umap_cells(24)
    p = {"batch_key": "batch", "n_pcs": 5}
    sc_embed.draw_figures(tmp_path, adata, p, by_cluster)
    assert (tmp_path / "umap_cluster.pdf").exists()
    assert "WARNING: palette: 1 of 24 levels reuse a colour" in capsys.readouterr().err
    colours = sc_embed.palette(adata.obs["leiden"].cat.categories)
    assert len(set(colours.values())) == 23


@pytest.mark.parametrize("text", ["nan", "", "<NA>"])
def test_text_missing_batch_is_refused(tmp_path, text):
    def blank(adata):
        batch = adata.obs["batch"].astype(str)
        batch.iloc[0] = text
        adata.obs["batch"] = batch

    completed = run_with(tmp_path, adata=edited_demo(tmp_path, blank))
    assert is_error(completed, "obs column 'batch' has missing values")


@pytest.mark.parametrize(
    "edit",
    [
        lambda a: a[:0].copy(),
        lambda a: ad.AnnData(sparse.csr_matrix(a.shape), obs=a.obs, var=a.var),
    ],
    ids=["no_cells", "all_zero"],
)
def test_no_counts_is_refused(tmp_path, edit):
    """Zero cells, or cells whose counts are all zero, stop before the outdir."""
    path = tmp_path / "empty.h5ad"
    edit(ad.read_h5ad(DEMO)).write_h5ad(path)
    completed = run_with(tmp_path, adata=str(path))
    assert is_error(completed, "X has no nonzero count")
    assert not (tmp_path / "out").exists()


def test_embedded_h5ad_reloads_for_the_next_skill(tmp_path):
    """data/embedded.h5ad keeps the raw counts, log1p X and sorted Leiden labels."""
    digest = hashlib.sha256(DEMO.read_bytes()).hexdigest()
    completed = run_with(tmp_path)
    assert completed.returncode == 0, completed.stderr
    raw = ad.read_h5ad(DEMO)
    out = ad.read_h5ad(tmp_path / "out" / "data" / "embedded.h5ad")
    assert list(out.obs_names) == list(raw.obs_names)
    assert (out.layers["counts"] != raw.X).nnz == 0
    # Independent recompute: log1p of counts scaled to --target-sum 1e4.
    counts = raw.X.toarray().astype(float)
    expected = np.log1p(counts / counts.sum(axis=1, keepdims=True) * 1e4)
    assert np.allclose(out.X.toarray(), expected, atol=1e-5)
    leiden = out.obs["leiden"]
    assert isinstance(leiden.dtype, pd.CategoricalDtype)
    categories = list(leiden.cat.categories)
    assert categories == sorted(categories, key=int) and len(categories) > 0
    assert out.obsm["X_umap"].shape == (out.n_obs, 2)
    assert np.isfinite(out.obsm["X_umap"]).all()
    assert hashlib.sha256(DEMO.read_bytes()).hexdigest() == digest
