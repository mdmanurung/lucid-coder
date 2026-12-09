"""Input edge cases for scripts/group_tests.py: missing values and NA text.

An empty cell is missing, and so is a label "nan" or "<NA>": the row is dropped
and counted, never tested as a label of its own. The text "NA" is an ordinary
label, and "NA" or "NaN" in a numeric column is refused, as at base.
"""

import json
import sys

import matplotlib.pyplot as plt
import pandas as pd
import pytest
from test_group_tests import DEMO, SCRIPT, is_error, run_with

# The covariate tests use the pre rows only and no group arguments.
CORRELATION = {"drop": ["--group-col", "--levels", "--pair-col"], "test": "spearman"}


def variant(tmp_path, column, text, subject="D01_post", source=DEMO):
    """`source` with `column` of feature F20, `subject` set to `text`; its path."""
    data = pd.read_csv(source, sep="\t", dtype=str, keep_default_na=False)
    hit = (data["feature"] == "F20") & (data["subject"] == subject)
    assert hit.sum() == 1
    data.loc[hit, column] = text
    path = tmp_path / f"{column}_{text or 'empty'}.tsv"
    data.to_csv(path, sep="\t", index=False)
    return str(path)


def run_case(tmp_path, name, path, **changes):
    (tmp_path / name).mkdir()
    completed = run_with(tmp_path / name, input=path, **changes)
    assert completed.returncode == 0, completed.stderr
    out = tmp_path / name / "out"
    return json.loads((out / "result.json").read_text()), out / "tables" / "tests.tsv"


@pytest.mark.parametrize(
    ("column", "text"),
    [("donor", "nan"), ("subject", "<NA>"), ("feature", "<NA>")],
)
def test_missing_label_row_is_dropped_and_counted(tmp_path, column, text):
    # Reference: the same row with an empty value, which is dropped and counted.
    _, blank = run_case(tmp_path, "blank", variant(tmp_path, "value", ""))
    result, tests = run_case(tmp_path, "na", variant(tmp_path, column, text))
    assert result["n_rows_dropped"] == 1
    assert result["n_missing_dropped_by_group"] == {"pre": 0, "post": 1}
    assert tests.read_bytes() == blank.read_bytes()


def test_na_text_donor_is_kept(tmp_path):
    result, _ = run_case(tmp_path, "na", variant(tmp_path, "donor", "NA"))
    assert result["n_rows_dropped"] == 0


def test_na_text_subject_is_kept(tmp_path):
    # A subject id takes no part in the paired test: the tests match the demo.
    _, demo = run_case(tmp_path, "demo", str(DEMO))
    result, tests = run_case(tmp_path, "na", variant(tmp_path, "subject", "NA"))
    assert result["n_rows_dropped"] == 0
    assert tests.read_bytes() == demo.read_bytes()


def test_na_text_level_is_a_group(tmp_path):
    data = pd.read_csv(DEMO, sep="\t", dtype=str, keep_default_na=False)
    data["visit"] = data["visit"].replace({"pre": "NA"})
    path = tmp_path / "visit_na.tsv"
    data.to_csv(path, sep="\t", index=False)
    _, demo = run_case(tmp_path, "demo", str(DEMO))
    result, tests = run_case(tmp_path, "na", str(path), levels="NA,post")
    assert result["n_rows_dropped"] == 0
    columns = ["feature", "pvalue", "padj"]
    expected = pd.read_csv(demo, sep="\t")[columns]
    pd.testing.assert_frame_equal(pd.read_csv(tests, sep="\t")[columns], expected)


@pytest.mark.parametrize("text", ["NA", "NaN"])
def test_na_text_value_is_refused(tmp_path, text):
    (tmp_path / "run").mkdir()
    completed = run_with(tmp_path / "run", input=variant(tmp_path, "value", text))
    assert is_error(completed, "column 'value' must be numeric")


@pytest.mark.parametrize("text", ["NA", "NaN"])
def test_na_text_covariate_is_refused(tmp_path, text):
    pre = tmp_path / "pre.tsv"
    data = pd.read_csv(DEMO, sep="\t", dtype=str)
    data[data["visit"] == "pre"].to_csv(pre, sep="\t", index=False)
    path = variant(tmp_path, "age", text, subject="D01_pre", source=pre)
    completed = run_with(tmp_path, input=path, covariate="age", **CORRELATION)
    assert is_error(completed, "column 'age' must be numeric")


def test_figure_takes_tied_values_and_few_points(tmp_path):
    """Every value equal (zero range) and 3 points a group: a dot plot, all drawn."""
    sys.path.insert(0, str(SCRIPT.parent))
    import group_tests

    data = pd.DataFrame(
        {
            "feature": "F01",
            "subject": [f"S{i}" for i in range(6)],
            "value": 1.0,
            "cohort": ["healthy"] * 3 + ["disease"] * 3,
        }
    )
    table = pd.DataFrame(
        {"feature": ["F01"], "pvalue": [1.0], "padj": [1.0], "hodges_lehmann": [0.0]}
    )
    p = {
        "n_plot": 4,
        "adjust": "bh",
        "group_col": "cohort",
        "pair_col": None,
        "covariate": None,
        "seed": 0,
        "value_unit": "a.u.",
    }
    plt.switch_backend("Agg")
    captions = group_tests.draw_figures(
        tmp_path, data, table, p, ["healthy", "disease"]
    )
    assert list(captions) == ["top01"]
    assert captions["top01"].startswith("Dot plot with medians of F01 per cohort")
    drawn = pd.read_csv(tmp_path / "top01.csv")
    assert len(drawn) == 6 and drawn["F01"].eq(1.0).all()
