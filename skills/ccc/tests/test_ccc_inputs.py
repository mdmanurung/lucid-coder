"""Edge-input tests for ccc.py: unlabelled cells, gene ids, docs.

Helpers come from test_ccc.py; run from skills/ccc with pytest.
"""

import importlib.util
import json

import numpy as np
from test_ccc import SCRIPT, SKILL_DIR, edited_demo, is_error, run_with


def test_unlabelled_cell_is_counted(tmp_path):
    """A cell with no --groupby label is counted in result.json and the summary."""

    def blank(adata):
        labels = adata.obs["cell_type"].astype(object)
        labels.iloc[-1] = np.nan
        adata.obs["cell_type"] = labels.astype("category")

    completed = run_with(tmp_path, adata=edited_demo(tmp_path, blank))
    assert completed.returncode == 0, completed.stderr
    result = json.loads((tmp_path / "out" / "result.json").read_text())
    assert (result["n_unlabelled"], result["n_cells"]) == (1, 120)
    line = "1 cell(s) with no cell_type label are in no group"
    assert line in result["chat_summary_lines"][1]


def test_numeric_group_labels_run(tmp_path):
    """Integer labels are cast to text, not lost as missing (3 groups, not 0)."""

    def numeric(adata):
        adata.obs["cell_type"] = adata.obs["cell_type"].cat.codes.astype(int)

    completed = run_with(tmp_path, adata=edited_demo(tmp_path, numeric))
    assert completed.returncode == 0, completed.stderr
    result = json.loads((tmp_path / "out" / "result.json").read_text())
    assert (result["n_groups"], result["n_unlabelled"]) == (3, 0)
    pair = [(r["source"], r["target"]) for r in result["top_interactions"]]
    assert pair == [("0", "1"), ("0", "1")]


def test_demo_counts_no_unlabelled_and_fits_its_figures(tmp_path):
    completed = run_with(tmp_path)
    assert completed.returncode == 0, completed.stderr
    assert "WARNING: figure" not in completed.stderr
    result = json.loads((tmp_path / "out" / "result.json").read_text())
    assert result["n_unlabelled"] == 0
    assert not any("label" in line for line in result["chat_summary_lines"])


def test_long_cell_type_names_fit_the_figures(tmp_path):
    """Long labels get their own room; no title or legend runs off the canvas."""

    def rename(adata):
        adata.obs["cell_type"] = adata.obs["cell_type"].cat.rename_categories(
            lambda c: f"{c} classical monocyte"
        )

    completed = run_with(tmp_path, adata=edited_demo(tmp_path, rename))
    assert completed.returncode == 0, completed.stderr
    assert "WARNING: figure" not in completed.stderr


def test_missing_gene_id_refused(tmp_path):
    """A NaN gene id stops the run and names the symbol, not a 'nan' id."""

    def blank(adata):
        ids = adata.var["gene_ids"].astype(object)
        ids.iloc[1] = np.nan
        adata.var["gene_ids"] = ids

    completed = run_with(tmp_path, adata=edited_demo(tmp_path, blank))
    assert is_error(completed, "1 gene symbol(s) have no gene id: LIG2")


def test_skill_md_example_gives_every_required_flag(monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPT.parent))
    spec = importlib.util.spec_from_file_location("ccc", SCRIPT)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    text = (SKILL_DIR / "SKILL.md").read_text()
    example = text.split("```bash")[1].split("\n\n")[0]
    assert "python scripts/ccc.py" in example
    for key in script.REQUIRED:
        assert f"--{key.replace('_', '-')} " in example, key
