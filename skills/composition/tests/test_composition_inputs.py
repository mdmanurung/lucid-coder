"""Edge-input and conservation tests for composition.py.

Helpers come from test_composition.py; run from skills/composition with pytest.
Two tests call R (the demo fixture and the no-significant run).
"""

import json

import anndata as ad
import pandas as pd
from test_composition import DEMO, demo_out, is_error, run_with  # noqa: F401


def edited_demo(tmp_path, edit):
    adata = ad.read_h5ad(DEMO)
    edited = edit(adata)  # an AnnData with no cells is falsy, so test for None
    (adata if edited is None else edited).write_h5ad(tmp_path / "edited.h5ad")
    return str(tmp_path / "edited.h5ad")


def test_no_cells_refused(tmp_path):
    adata = edited_demo(tmp_path, lambda a: a[:0].copy())
    assert is_error(run_with(tmp_path, adata=adata), "--adata has no cells")


def test_sample_col_equal_to_label_col_refused(tmp_path):
    completed = run_with(tmp_path, sample_col="cell_type")
    assert is_error(
        completed, "--sample-col and --label-col name one column: cell_type"
    )


def test_one_level_term_refused(tmp_path):
    def one_level(adata):
        adata.obs["condition"] = "ctrl"

    completed = run_with(tmp_path, adata=edited_demo(tmp_path, one_level))
    assert is_error(
        completed, "column 'condition' has one level (ctrl); a term needs at least 2"
    )


def test_counts_and_proportions_conserve_cells(demo_out):  # noqa: F811
    """counts.tsv holds every kept cell; each proportions row sums to 1."""
    obs = ad.read_h5ad(DEMO).obs.astype(str)
    kept = obs[obs["cell_type"] != "pDC"]
    want = pd.crosstab(kept["sample"], kept["cell_type"]).rename_axis(
        index="sample", columns=None
    )
    counts = pd.read_csv(demo_out / "tables" / "counts.tsv", sep="\t", index_col=0)
    assert counts.shape == (16, 6)
    pd.testing.assert_frame_equal(counts, want.loc[counts.index, counts.columns])
    assert counts.sum(axis=1).to_dict() == kept["sample"].value_counts().to_dict()
    props = pd.read_csv(demo_out / "tables" / "proportions.tsv", sep="\t", index_col=0)
    pd.testing.assert_frame_equal(
        props, counts.div(counts.sum(axis=1), axis=0), rtol=1e-5
    )
    assert (props.sum(axis=1) - 1).abs().max() < 1e-5


def test_no_significant_label_still_draws_forest(tmp_path):
    """padj never under 1e-300: every label grey, the forest and boxes still drawn."""
    completed = run_with(tmp_path, padj_max="1e-300")
    assert completed.returncode == 0, completed.stderr
    out = tmp_path / "out"
    result = json.loads((out / "result.json").read_text())
    assert (result["n_significant"], result["significant"]) == (0, {})
    forest = pd.read_csv(out / "figures" / "effect_forest.csv")
    assert len(forest) == 6 and not forest["significant"].any()
    assert (out / "figures" / "effect_forest.png").stat().st_size > 0


def test_label_at_min_count_is_kept(tmp_path):
    """A label with exactly --min-count cells over all samples is tested."""
    n_pdc = int((ad.read_h5ad(DEMO).obs["cell_type"] == "pDC").sum())
    completed = run_with(tmp_path, min_count=str(n_pdc))
    assert completed.returncode == 0, completed.stderr
    out = tmp_path / "out" / "tables"
    counts = pd.read_csv(out / "counts.tsv", sep="\t", index_col=0)
    assert "pDC" in counts.columns and counts["pDC"].sum() == n_pdc
    da = pd.read_csv(out / "da_results.tsv", sep="\t").set_index("label")
    assert da.loc["pDC", "status"] == "tested"
