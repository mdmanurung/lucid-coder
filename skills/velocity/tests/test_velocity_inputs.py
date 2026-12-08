"""Input guards, fate notes and the saved h5ad for scripts/velocity.py.

Issues 32, 41, 57 and 70. Run with the other velocity tests; see
references/maintainer.md.
"""

import sys

import anndata as ad
import numpy as np
import pandas as pd
import pytest
from test_velocity import SCRIPT, broken_demo, demo_out, is_error, run_with  # noqa: F401

sys.dont_write_bytecode = True
sys.path.insert(0, str(SCRIPT.parent))
import velocity  # noqa: E402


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


def test_negative_x_refused(tmp_path):
    def edit(a):
        x = np.asarray(a.X.toarray() if hasattr(a.X, "toarray") else a.X).copy()
        x[0, 0] = -1
        a.X = x

    completed = run_with(tmp_path, adata=broken_demo(tmp_path, edit))
    assert is_error(
        completed,
        "X has 1 negative value(s); X must hold counts or log-normalised values",
    )
    assert not (tmp_path / "out").exists()


def test_all_zero_x_refused(tmp_path):
    def edit(a):
        a.X = np.zeros(a.shape, dtype=np.float32)

    completed = run_with(tmp_path, adata=broken_demo(tmp_path, edit))
    assert is_error(
        completed, "X is all zero; X must hold counts or log-normalised values"
    )
    assert not (tmp_path / "out").exists()


def test_missing_gene_id_refused(tmp_path):
    def edit(a):
        ids = a.var["gene_ids"].astype(object)
        ids.iloc[1] = np.nan
        a.var["gene_ids"] = ids

    completed = run_with(tmp_path, adata=broken_demo(tmp_path, edit))
    assert is_error(
        completed,
        "1 gene symbol(s) have no gene id: G01; fill the ids, or pass "
        "--gene-id-col none if the source has none",
    )
    assert not (tmp_path / "out").exists()


def test_fate_notes_name_absorbing_and_shared_groups():
    means = pd.DataFrame(
        {"A": [0.4, 0.4004, 0.7, 1.0, 0.0], "B": [0.6, 0.5996, 0.3, 0.0, 1.0]},
        index=["early", "mid", "late", "A", "B"],
    )
    notes = velocity.fate_notes(means, ["A", "B"])
    assert "Each terminal group reads 100% towards its own state" in notes
    assert "early, mid have the same mean fate vector to 3 decimals" in notes
    assert "late" not in notes


def test_fate_notes_stay_quiet_on_distinct_auto_states():
    means = pd.DataFrame({"s2": [0.9, 0.2], "s3": [0.1, 0.8]}, index=["a", "b"])
    assert velocity.fate_notes(means, None) == ""


def test_demo_caption_says_one_state_is_100_percent(demo_out):  # noqa: F811
    note = "With one terminal state every fate is 100% by construction."
    report = (demo_out / "report.md").read_text()
    by_group = pd.read_csv(demo_out / "tables" / "fate_by_group.tsv", sep="\t")
    assert by_group["terminal_state"].unique().tolist() == ["s4"]
    assert np.allclose(by_group["mean_fate_probability"], 1)
    assert report.count(note) == 2  # the caption and the summary


def test_saved_h5ad_matches_tables(demo_out):  # noqa: F811
    """data/velocity.h5ad, which a later step reads, holds the tabled result."""
    saved = ad.read_h5ad(demo_out / "data" / "velocity.h5ad")
    fates = pd.read_csv(
        demo_out / "tables" / "fate_probabilities.tsv", sep="\t", index_col=0
    )
    times = pd.read_csv(
        demo_out / "tables" / "velocity_pseudotime.tsv", sep="\t", index_col=0
    )
    assert saved.n_obs == len(fates) == len(times) == 500
    assert list(saved.uns["lineages_fwd_names"]) == list(fates.columns[1:])
    assert np.allclose(
        saved.obsm["lineages_fwd"], fates.loc[saved.obs_names, fates.columns[1:]]
    )
    assert np.allclose(
        saved.obs["velocity_pseudotime"],
        times.loc[saved.obs_names, "velocity_pseudotime"],
    )
