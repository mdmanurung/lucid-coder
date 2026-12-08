"""Edge-input tests for tf_activity.py: missing labels, numeric labels, reruns, docs.

Helpers come from test_tf_activity.py; run from skills/tf-activity with pytest.
"""

import importlib.util
import re

import numpy as np
import pandas as pd
import pytest
from test_tf_activity import (
    EXAMPLES,
    SCRIPT,
    SKILL_DIR,
    edited_demo,
    is_error,
    result,
    run,
    run_with,
    written,
)


def test_missing_group_label_refused(tmp_path):
    """A cell with no --groupby label stops the run, not a KeyError traceback."""

    def blank(adata):
        labels = adata.obs["group"].astype(object)
        labels.iloc[0] = np.nan
        adata.obs["group"] = labels.astype("category")

    completed = run_with(tmp_path, adata=edited_demo(tmp_path, blank))
    assert is_error(completed, "column 'group' has 1 missing label(s)")


def test_numeric_group_labels_run(tmp_path):
    """Integer labels (leiden as int) are cast to strings, not lost as NaN."""

    def numeric(adata):
        adata.obs["group"] = adata.obs["group"].cat.codes.astype(int) + 1

    completed = run_with(tmp_path, adata=edited_demo(tmp_path, numeric))
    assert completed.returncode == 0, completed.stderr
    assert list(result(tmp_path / "out")["top_sources"]) == ["1", "2", "3"]
    assert result(tmp_path / "out")["top_sources"]["1"][0] == "TF1"


@pytest.mark.parametrize("mode", ["cells", "contrast"])
def test_zero_weight_source_refused(tmp_path, mode):
    """A source with only 0 weights stops the run before ulm divides by 0."""
    net = pd.read_csv(EXAMPLES / "demo_network.tsv", sep="\t")
    net.loc[net["source"] == "TF3", "weight"] = 0.0
    path = written(tmp_path, "net.tsv", net)
    completed = run_with(tmp_path, mode, network=path)
    assert is_error(completed, f"network {path}: sources with only zero weights: TF3")


@pytest.mark.parametrize("value", [0.0, 1.5])
def test_constant_stat_refused(tmp_path, value):
    de = pd.read_csv(EXAMPLES / "demo_de.tsv", sep="\t").assign(stat=value)
    path = written(tmp_path, "de.tsv", de)
    completed = run_with(tmp_path, "contrast", de_table=path)
    assert is_error(completed, f"DE table {path}: column stat is constant")


def test_demo_figures_fit_their_canvas(tmp_path):
    """The violin y titles fit the panel; save_panel warns on text off the canvas."""
    completed = run("--demo", "--outdir", str(tmp_path / "out"))
    assert completed.returncode == 0, completed.stderr
    assert "WARNING: figure" not in completed.stderr


def test_rerun_is_identical(tmp_path):
    for name in ("a", "b"):
        completed = run("--demo", "--outdir", str(tmp_path / name))
        assert completed.returncode == 0, completed.stderr
    for table in ("activity.tsv", "sources_dropped.tsv"):
        first = (tmp_path / "a" / "tables" / table).read_bytes()
        assert first == (tmp_path / "b" / "tables" / table).read_bytes(), table


def test_skill_md_examples_give_every_required_flag(monkeypatch):
    """Each SKILL.md example names every required flag and its mode's flags."""
    monkeypatch.syspath_prepend(str(SCRIPT.parent))
    spec = importlib.util.spec_from_file_location("tf_activity", SCRIPT)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    text = (SKILL_DIR / "SKILL.md").read_text()
    block = text.split("```bash")[1].split("```")[0]
    examples = [e for e in block.split("\n\n") if "--input " in e and "--demo" not in e]
    assert len(examples) == 2
    for example in examples:
        mode = re.search(r"--input (\w+)", example).group(1)
        for key in [*script.REQUIRED, *script.MODE_ARGS[mode]]:
            assert f"--{key.replace('_', '-')} " in example, (mode, key)
