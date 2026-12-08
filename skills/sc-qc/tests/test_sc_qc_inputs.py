"""Cell conservation, reruns and input guards for scripts/sc_qc.py.

Run from the repository root with pytest.
"""

import hashlib
import json

import anndata as ad
import pandas as pd
import pytest
from test_sc_qc import DEMO, is_error, run, run_with, write_h5ad


@pytest.fixture(scope="module")
def demo_runs(tmp_path_factory):
    """Two --demo runs with the same seed, and the input's sha256 around them."""
    before = hashlib.sha256(DEMO.read_bytes()).hexdigest()
    outs = [tmp_path_factory.mktemp(name) / "out" for name in ("first", "second")]
    for out in outs:
        completed = run("--demo", "--outdir", str(out))
        assert completed.returncode == 0, completed.stderr
    after = hashlib.sha256(DEMO.read_bytes()).hexdigest()
    return outs, before, after


def test_cells_are_conserved_per_sample(demo_runs):
    """Per sample: cells before = kept + removed, and the input is unchanged."""
    (out, _), before, after = demo_runs
    assert before == after
    raw = ad.read_h5ad(DEMO)
    per_sample = pd.read_csv(
        out / "tables" / "cells_per_sample.tsv", sep="\t", index_col="sample"
    )
    # Independent recompute of the per-sample input counts.
    n_input = raw.obs["sample"].astype(str).value_counts()
    assert per_sample["n_cells_before"].to_dict() == n_input.to_dict()
    removed = (
        per_sample["n_failed_qc"]
        + per_sample["n_doublets"]
        - per_sample["n_failed_and_doublet"]
    )
    assert (per_sample["n_cells_after"] + removed).to_dict() == n_input.to_dict()

    filtered = ad.read_h5ad(out / "data" / "qc_filtered.h5ad")
    n_kept = filtered.obs["sample"].astype(str).value_counts()
    assert n_kept.to_dict() == per_sample["n_cells_after"].to_dict()
    # Kept cells carry their input counts unchanged.
    assert (filtered.X != raw[filtered.obs_names].X).nnz == 0
    result = json.loads((out / "result.json").read_text())
    assert result["n_cells_before"] == raw.n_obs == n_input.sum()


def test_rerun_is_identical(demo_runs):
    """Scrublet is seeded: the same seed gives byte-identical tables."""
    (first, second), _, _ = demo_runs
    for name in ["qc_per_cell.tsv", "cells_per_sample.tsv"]:
        a, b = (out / "tables" / name for out in (first, second))
        assert a.read_bytes() == b.read_bytes(), name


@pytest.mark.parametrize("text", ["nan", "", "<NA>"])
def test_text_missing_sample_label_refused(tmp_path, text):
    """A text form of a missing label is not a sample of its own (finding 17)."""
    adata = ad.read_h5ad(DEMO)
    sample = adata.obs["sample"].astype(str)
    sample.iloc[:40] = text
    adata.obs["sample"] = sample
    completed = run_with(tmp_path, adata=write_h5ad(tmp_path, adata))
    assert is_error(completed, "column 'sample' has 40 missing label(s)")


def test_no_cells_refused(tmp_path):
    adata = ad.read_h5ad(DEMO)[:0].copy()
    completed = run_with(tmp_path, adata=write_h5ad(tmp_path, adata))
    assert is_error(completed, "--adata has 0 cells")
    assert not (tmp_path / "out").exists()
