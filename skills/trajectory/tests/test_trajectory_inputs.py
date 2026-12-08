"""Input guards and the saved h5ad for scripts/trajectory.py (issues 32, 70).

Run with the other trajectory tests; see references/maintainer.md.
"""

import json

import anndata as ad
import numpy as np
import pandas as pd
import pytest
from test_trajectory import DEMO, ROOT_CELL, broken_demo, demo_out, is_error, run_with  # noqa: F401


@pytest.mark.parametrize("bad", [np.nan, np.inf, -np.inf], ids=["nan", "inf", "-inf"])
def test_non_finite_umap_refused(tmp_path, bad):
    def edit(a):
        a.obsm["X_umap"][0, 0] = bad

    completed = run_with(tmp_path, adata=broken_demo(tmp_path, edit))
    assert is_error(
        completed, "obsm 'X_umap' has 1 non-finite (NaN, Inf or -Inf) value(s)"
    )
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("label", [np.nan, "nan", ""], ids=["NaN", "text-nan", "blank"])
def test_missing_group_label_refused(tmp_path, label):
    def edit(a):
        stage = a.obs["stage"].astype(object)
        stage.iloc[0] = label
        a.obs["stage"] = stage

    completed = run_with(tmp_path, adata=broken_demo(tmp_path, edit))
    assert is_error(
        completed,
        "column 'stage' has 1 missing label(s); fill or remove those rows before "
        "running",
    )
    assert not (tmp_path / "out").exists()


def test_saved_h5ad_matches_tables(demo_out):  # noqa: F811
    """data/trajectory.h5ad, which a later step reads, holds the tabled result."""
    saved = ad.read_h5ad(demo_out / "data" / "trajectory.h5ad")
    table = pd.read_csv(demo_out / "tables" / "pseudotime.tsv", sep="\t", index_col=0)
    assert saved.n_obs == len(table) == ad.read_h5ad(DEMO).n_obs
    assert np.allclose(
        saved.obs["dpt_pseudotime"], table.loc[saved.obs_names, "dpt_pseudotime"]
    )
    assert saved.obs_names[saved.uns["iroot"]] == ROOT_CELL
    edges = pd.read_csv(demo_out / "tables" / "paga_connectivities.tsv", sep="\t")
    levels = list(saved.obs["stage"].cat.categories)
    conn = saved.uns["paga"]["connectivities"].toarray()
    i = [levels.index(g) for g in edges["group_a"]]
    j = [levels.index(g) for g in edges["group_b"]]
    assert len(edges) == 6
    assert np.allclose(conn[i, j], edges["connectivity"])
    result = json.loads((demo_out / "result.json").read_text())
    assert result["n_cells"] == saved.n_obs
