"""Input edge cases for scripts/longitudinal.py: NA text, imputation reruns.

R's readr reads "NA" as missing in every column and "NaN" as missing in a numeric
one, so the script must too: a row R would drop is dropped and counted here, and a
covariate R would see as missing asks for --missing.
"""

import json
import sys

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest
from test_longitudinal import SCRIPT, demo_variant, is_error, needs_r, run_with

# One row of the demo: F20, subject S01, visit 3.
ROW = {"feature": "F20", "subject": "S01", "time": "3"}


def set_cell(column, text):
    """Edit for demo_variant: `column` of ROW set to `text`."""

    def edit(d):
        hit = (
            (d["feature"] == ROW["feature"])
            & (d["subject"] == ROW["subject"])
            & (d["time"] == ROW["time"])
        )
        assert hit.sum() == 1
        d.loc[hit, column] = text
        return d

    return edit


def age_of_s03(text):
    def edit(d):
        d.loc[d["subject"] == "S03", "age"] = text
        return d

    return edit


@pytest.fixture(scope="module")
def blank_value(tmp_path_factory):
    """Reference run: ROW's value left empty, which the script drops and counts."""
    tmp = tmp_path_factory.mktemp("blank")
    completed = run_with(tmp, input=demo_variant(tmp, set_cell("value", "")))
    assert completed.returncode == 0, completed.stderr
    return tmp / "out"


@pytest.mark.parametrize("text", ["NA", "NaN"])
def test_na_text_covariate_asks_for_missing(tmp_path, text):
    path = demo_variant(tmp_path, age_of_s03(text))
    completed = run_with(tmp_path, input=path)
    assert is_error(completed, "formula covariates have missing values (age: 90 rows)")


@needs_r
def test_na_text_covariate_complete_case_matches_empty(tmp_path):
    runs = {}
    for name, text in [("empty", ""), ("na", "NA")]:
        (tmp_path / name).mkdir()
        path = demo_variant(tmp_path / name, age_of_s03(text))
        completed = run_with(tmp_path / name, input=path, missing="complete-case")
        assert completed.returncode == 0, completed.stderr
        runs[name] = tmp_path / name / "out"
    result = json.loads((runs["na"] / "result.json").read_text())
    assert result["n_rows_dropped"] == 90
    table = "tables/model_results.tsv"
    assert (runs["na"] / table).read_bytes() == (runs["empty"] / table).read_bytes()


@needs_r
@pytest.mark.parametrize(
    ("column", "text"),
    [
        ("value", "NA"),
        ("value", "NaN"),
        ("time", "NA"),
        ("subject", "NA"),
        ("subject", "nan"),
        ("feature", "NA"),
    ],
)
def test_na_text_row_is_dropped_and_counted(tmp_path, blank_value, column, text):
    path = demo_variant(tmp_path, set_cell(column, text))
    completed = run_with(tmp_path, input=path)
    assert completed.returncode == 0, completed.stderr
    out = tmp_path / "out"
    result = json.loads((out / "result.json").read_text())
    assert result["n_rows_dropped"] == 1
    # A row without a time has no visit to be counted under.
    by_time = {"1": 0, "2": 0, "3": 0 if column == "time" else 1}
    assert result["n_rows_dropped_by_time"] == by_time
    # The same row leaves the fit as when its value is empty.
    table = "tables/model_results.tsv"
    assert (out / table).read_bytes() == (blank_value / table).read_bytes()
    # S24's missed visit 2 is the only gap in every top feature.
    assert (out / "report.md").read_text().count("subjects with a gap: 1;") == 4


@pytest.mark.parametrize("text", ["NA", "NaN"])
def test_inf_covariate_beside_na_text_refused(tmp_path, text):
    def edit(d):
        d.loc[0, "age"] = text
        d.loc[1, "age"] = "inf"
        return d

    completed = run_with(tmp_path, input=demo_variant(tmp_path, edit))
    assert is_error(completed, "column 'age' has 1 infinite (Inf or -Inf) value(s)")


@needs_r
def test_impute_rerun_with_same_seed_is_identical(tmp_path):
    """mice is the one random draw; the same --seed gives the same pooled table."""

    def blank(d):
        d.loc[d["subject"].isin(["S03", "S07"]), "age"] = ""
        return d

    path = demo_variant(tmp_path, blank)
    tables = []
    for name in ["a", "b"]:
        (tmp_path / name).mkdir()
        completed = run_with(
            tmp_path / name, input=path, missing="impute", n_imputations="5"
        )
        assert completed.returncode == 0, completed.stderr
        tables.append((tmp_path / name / "out/tables/model_results.tsv").read_bytes())
    assert tables[0] == tables[1]


def test_pvalue_histogram_counts_p_of_0_and_1(tmp_path, monkeypatch):
    """The 20 bins span [0, 1] closed, so p = 0 and p = 1 are drawn, not lost."""
    sys.path.insert(0, str(SCRIPT.parent))
    import longitudinal

    table = pd.DataFrame(
        {"feature": ["a", "b", "c", "d", "e"], "pvalue": [0.0, 1.0, 1.0, 0.5, np.nan]}
    )
    plt.switch_backend("Agg")
    # Keep the figure the function closes, to read its bars.
    figs = []
    monkeypatch.setattr(longitudinal.plt, "close", figs.append)
    caption = longitudinal.pvalue_histogram(table, tmp_path, {"term": "time3"})
    assert "for 4 fitted features" in caption["pvalue_hist"]
    assert len(figs) == 1
    heights = [bar.get_height() for bar in figs[0].axes[0].patches]
    monkeypatch.undo()
    plt.close(figs[0])
    assert len(heights) == 20
    assert (heights[0], heights[-1], sum(heights)) == (1, 2, 4)
