"""Input guards and missing-value counts for scripts/mofa.py (issues 32, 71).

Run with the other mofa tests; see references/maintainer.md.
"""

import json

import h5py
import numpy as np
import pandas as pd
import pytest
from test_mofa import VIEWS, demo_out, is_error, run_with, write_meta, write_view  # noqa: F401


def test_empty_view_refused(tmp_path):
    views = {**VIEWS, "rna": write_view(tmp_path, "rna", lambda t: t.iloc[:0])}
    completed = run_with(tmp_path, views=views)
    assert is_error(completed, "view 'rna' has no samples or no features")
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("bad", ["inf", "-inf"])
def test_metadata_inf_refused(tmp_path, bad):
    meta = write_meta(
        tmp_path, lambda m: m.assign(age=m["age"].astype(str).mask(m.index == 0, bad))
    )
    completed = run_with(tmp_path, metadata=meta)
    assert is_error(
        completed,
        "metadata column 'age' has 1 infinite (Inf or -Inf) value(s); "
        "remove or fix them before running",
    )
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("label", ["nan", "<NA>", " "])
def test_group_label_text_nan_refused(tmp_path, label):
    meta = write_meta(
        tmp_path, lambda m: m.assign(group=m["group"].mask(m.index == 0, label))
    )
    completed = run_with(tmp_path, metadata=meta)
    assert is_error(completed, "1 modelled samples have no value in 'group'")


def test_left_out_sample_without_group_is_counted(tmp_path):
    extra = pd.DataFrame({"sample": ["X1", "X2"], "group": ["disease", None]})
    meta = write_meta(tmp_path, lambda m: pd.concat([m, extra]))
    completed = run_with(tmp_path, metadata=meta)
    assert completed.returncode == 0, completed.stderr
    result = json.loads((tmp_path / "out" / "result.json").read_text())
    assert result["dropped_per_group"] == {"(no group)": 1, "disease": 1}
    assert "(left out): (no group) 1, disease 1." in result["chat_summary_lines"][1]


def test_missing_values_and_samples_per_view_reported(tmp_path):
    def edit(t):
        t = t.drop(index=["S59", "S60"])
        t.iloc[:5, 0] = np.nan
        return t

    views = {**VIEWS, "rna": write_view(tmp_path, "rna", edit)}
    completed = run_with(tmp_path, views=views)
    assert completed.returncode == 0, completed.stderr
    # Expected values recomputed from the files the run read.
    tables = {v: pd.read_csv(p, sep="\t", index_col=0) for v, p in views.items()}
    n_nan = {v: int(t.isna().sum().sum()) for v, t in sorted(tables.items())}
    n_samples = {v: len(t) for v, t in sorted(tables.items())}
    assert n_nan == {"adt": 0, "rna": 5, "tf": 0}
    result = json.loads((tmp_path / "out" / "result.json").read_text())
    assert result["n_missing_per_view"] == n_nan
    assert result["samples_per_view"] == n_samples == {"adt": 60, "rna": 58, "tf": 60}
    line = result["chat_summary_lines"][1]
    assert "missing values, modelled as missing: rna 5." in line


def test_demo_reports_no_missing_values(demo_out):  # noqa: F811
    result = json.loads((demo_out / "result.json").read_text())
    assert result["n_missing_per_view"] == {"adt": 0, "rna": 0, "tf": 0}
    assert result["samples_per_view"] == {"adt": 60, "rna": 60, "tf": 60}
    assert "missing values" not in (demo_out / "report.md").read_text()


def test_factors_table_matches_saved_model(demo_out):  # noqa: F811
    """factors.tsv, which a later step reads, holds the saved model's Z."""
    with h5py.File(demo_out / "data" / "model.hdf5", "r") as h5:
        group = h5["groups/groups"][0].decode()
        z = h5[f"expectations/Z/{group}"][:].T
        samples = [s.decode() for s in h5[f"samples/{group}"][:]]
    factors = pd.read_csv(demo_out / "tables" / "factors.tsv", sep="\t", index_col=0)
    assert factors.shape == z.shape == (60, 6)
    assert list(factors.index) == samples
    assert np.allclose(factors.to_numpy(), z, rtol=1e-5, atol=1e-6)


def test_missing_assoc_value_is_reported(tmp_path):
    meta = write_meta(tmp_path, lambda m: m.assign(age=m["age"].mask(m.index < 2)))
    completed = run_with(tmp_path, metadata=meta)
    assert completed.returncode == 0, completed.stderr
    out = tmp_path / "out"
    result = json.loads((out / "result.json").read_text())
    # Expected: the 2 blanked rows, which the association table also leaves out.
    assert result["n_missing_assoc"] == {"age": 2, "group": 0}
    table = pd.read_csv(out / "tables" / "factor_vs_metadata.tsv", sep="\t")
    assert set(table.loc[table["covariate"] == "age", "n"]) == {58}
    line = "samples with no value, left out of that column's tests: age 2."
    assert line in (out / "report.md").read_text()
