"""Input edge cases for scripts/gene_programs.py: missing ids and labels, the
SKILL.md example, the h5ad hand-off and a clean tree.

Run from the repository root with pytest; helpers come from test_gene_programs.py.
"""

import json
import re
import sys

import anndata as ad
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score
from test_gene_programs import (  # noqa: F401 - fixture
    DEMO,
    SCRIPT,
    SKILL_DIR,
    demo_out,
    edited_demo,
    is_error,
    run,
    run_with,
)

sys.path.insert(0, str(SCRIPT.parent))
from gene_programs import REQUIRED  # noqa: E402


def example_commands():
    """Non-demo commands of the script in the SKILL.md bash blocks, one line each."""
    text = (SKILL_DIR / "SKILL.md").read_text()
    blocks = re.findall(r"```bash\n(.*?)```", text, re.S)
    lines = "\n".join(blocks).replace("\\\n", " ").splitlines()
    return [x for x in lines if SCRIPT.name in x and "--demo" not in x]


def test_skill_md_example_has_every_required_flag():
    commands = example_commands()
    assert commands
    for command in commands:
        flags = set(re.findall(r"--[a-z-]+", command))
        missing = [k for k in REQUIRED if f"--{k.replace('_', '-')}" not in flags]
        assert missing == [], command


def test_missing_gene_id_exits_2(tmp_path):
    def blank_id(adata):
        ids = adata.var["gene_ids"].astype(object)
        ids.iloc[1] = np.nan
        adata.var["gene_ids"] = ids

    completed = run_with(tmp_path, adata=edited_demo(tmp_path, blank_id))
    assert is_error(completed, "1 gene symbol(s) have no gene id: G001")


def test_demo_reports_no_unlabelled_cells(demo_out):  # noqa: F811
    result = json.loads((demo_out / "result.json").read_text())
    assert result["n_unlabelled"] == 0
    assert "have no group label" not in (demo_out / "report.md").read_text()


def test_missing_group_label_is_counted_not_moved(tmp_path):
    """A cell with no --groupby label is in no group, still an AUC negative in
    every group, and its count is reported."""

    def unlabel(adata):
        adata.obs.loc[adata.obs_names[0], "group"] = np.nan

    completed = run_with(tmp_path, adata=edited_demo(tmp_path, unlabel))
    assert completed.returncode == 0, completed.stderr
    out = tmp_path / "out"
    result = json.loads((out / "result.json").read_text())
    assert result["n_cells"] == 180 and result["n_unlabelled"] == 1
    line = "1 cells have no group label"
    assert line in (out / "report.md").read_text()
    assert any(line in x for x in result["chat_summary_lines"])
    # Recompute one AUC from usage.tsv with the unlabelled cell as a negative.
    usage = pd.read_csv(out / "tables" / "usage.tsv", sep="\t")
    by_group = pd.read_csv(out / "tables" / "program_by_group.tsv", sep="\t")
    assert by_group.groupby("program")["n_cells"].sum().eq(179).all()
    gp1 = usage[usage["program"] == "GP1"]
    expected = roc_auc_score(gp1["group"] == "g1", gp1["usage"])
    row = by_group[(by_group["program"] == "GP1") & (by_group["group"] == "g1")]
    assert np.isclose(row["auc"].item(), expected)


def test_numeric_groupby_with_missing_label(tmp_path):
    """A float --groupby with NaN: the NaN cell is no group, as in a categorical."""

    def numeric(adata):
        codes = adata.obs["group"].cat.codes.astype(float) + 1
        codes.iloc[0] = np.nan
        adata.obs["group"] = codes.to_numpy()

    completed = run_with(tmp_path, adata=edited_demo(tmp_path, numeric))
    assert completed.returncode == 0, completed.stderr
    out = tmp_path / "out"
    result = json.loads((out / "result.json").read_text())
    assert result["n_unlabelled"] == 1
    by_group = pd.read_csv(out / "tables" / "program_by_group.tsv", sep="\t")
    assert sorted(by_group["group"].astype(str).unique()) == ["1.0", "2.0", "3.0"]


def test_programs_h5ad_reloads_with_the_table_values(demo_out):  # noqa: F811
    adata = ad.read_h5ad(demo_out / "data" / "programs.h5ad")
    usage = pd.read_csv(demo_out / "tables" / "usage.tsv", sep="\t")
    wide = usage.pivot(index="cell", columns="program", values="usage")
    saved = adata.obsm["usage"].loc[wide.index, wide.columns]
    assert np.allclose(saved.to_numpy(), wide.to_numpy())
    loadings = pd.read_csv(demo_out / "tables" / "gene_loadings.tsv", sep="\t")
    scores = adata.varm["gene_scores"].reset_index(names="gene")
    long = scores.melt(id_vars="gene", var_name="program", value_name="h5ad")
    joined = loadings.merge(long, on=["program", "gene"], validate="1:1")
    assert len(joined) == 900
    assert np.allclose(joined["score"], joined["h5ad"])
    assert adata.var["highly_variable"].sum() == 200
    assert (adata.X != ad.read_h5ad(DEMO).X).nnz == 0


def test_run_leaves_the_skill_tree_clean(tmp_path):
    before = sorted(p for p in SKILL_DIR.rglob("*") if "__pycache__" not in p.parts)
    completed = run("--demo", "--outdir", str(tmp_path / "out"))
    assert completed.returncode == 0, completed.stderr
    after = sorted(p for p in SKILL_DIR.rglob("*") if "__pycache__" not in p.parts)
    assert after == before
