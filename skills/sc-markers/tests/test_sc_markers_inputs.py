"""Input edge cases for scripts/sc_markers.py: missing ids and labels, numeric
--groupby columns, the SKILL.md example, plot inputs and a clean tree.

Run from the repository root with pytest; helpers come from test_sc_markers.py.
"""

import json
import re
import sys

import anndata as ad
import numpy as np
import pandas as pd
from scipy import sparse
from test_sc_markers import (  # noqa: F401 - fixture
    DEMO,
    PLANTED,
    SCRIPT,
    SKILL_DIR,
    demo_out,
    edited_demo,
    is_error,
    run,
    run_with,
)

sys.path.insert(0, str(SCRIPT.parent))
from sc_markers import REQUIRED  # noqa: E402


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
    assert "have no cluster label" not in (demo_out / "report.md").read_text()


def test_missing_groupby_label_is_counted_not_moved(tmp_path):
    """30 cells with no --groupby label stay in every rest set; the count is
    reported (FINDINGS 14). pct_out is recomputed here from the input."""
    unlabelled = [f"cell{i:03d}" for i in range(0, 150, 5)]

    def unlabel(adata):
        adata.obs.loc[unlabelled, "cluster"] = np.nan

    path = edited_demo(tmp_path, unlabel)
    completed = run_with(tmp_path, adata=path)
    assert completed.returncode == 0, completed.stderr
    out = tmp_path / "out"
    result = json.loads((out / "result.json").read_text())
    assert result["n_cells"] == 150 and result["n_unlabelled"] == 30
    line = "30 cells have no cluster label"
    assert line in (out / "report.md").read_text()
    assert any(line in x for x in result["chat_summary_lines"])
    adata = ad.read_h5ad(path)
    # Rest of c1: 80 labelled c2 and c3 cells plus all 30 unlabelled cells.
    rest = adata[~(adata.obs["cluster"] == "c1").to_numpy()]
    assert rest.n_obs == 110
    expected = np.asarray((rest[:, "G000"].X > 0).mean()).item()
    markers = pd.read_csv(out / "tables" / "markers.tsv", sep="\t")
    row = markers[(markers["group"] == "c1") & (markers["gene_symbol"] == "G000")]
    assert np.isclose(row["pct_out"].item(), expected)


def test_integer_groupby_column(tmp_path):
    """An integer --groupby (leiden stored as numbers) is cast to strings."""

    def integer(adata):
        adata.obs["cluster"] = adata.obs["cluster"].cat.codes.to_numpy() + 1

    completed = run_with(tmp_path, adata=edited_demo(tmp_path, integer))
    assert completed.returncode == 0, completed.stderr
    result = json.loads((tmp_path / "out" / "result.json").read_text())
    renamed = {str(i + 1): genes for i, genes in enumerate(PLANTED.values())}
    assert {g: set(v) for g, v in result["top_markers"].items()} == renamed


def test_float_groupby_with_missing_label(tmp_path):
    def numeric(adata):
        codes = adata.obs["cluster"].cat.codes.astype(float) + 1
        codes.iloc[0] = np.nan
        adata.obs["cluster"] = codes.to_numpy()

    completed = run_with(tmp_path, adata=edited_demo(tmp_path, numeric))
    assert completed.returncode == 0, completed.stderr
    result = json.loads((tmp_path / "out" / "result.json").read_text())
    assert result["n_groups"] == 3 and result["n_unlabelled"] == 1
    assert sorted(result["n_pass"]) == ["1.0", "2.0", "3.0"]


def test_all_groupby_labels_missing(tmp_path):
    def unlabel(adata):
        adata.obs["cluster"] = np.nan

    completed = run_with(tmp_path, adata=edited_demo(tmp_path, unlabel))
    assert is_error(completed, "--groupby cluster needs at least 2 groups, found 0")


def test_top_markers_table_matches_result(demo_out):  # noqa: F811
    result = json.loads((demo_out / "result.json").read_text())
    top = pd.read_csv(demo_out / "tables" / "top_markers.tsv", sep="\t")
    by_group = top.groupby("group")["gene_symbol"].agg(list).to_dict()
    assert by_group == result["top_markers"]


def test_heatmap_source_has_no_missing_values(demo_out):  # noqa: F811
    """Every top marker differs between groups, so no z-score divides by 0."""
    heat = pd.read_csv(demo_out / "figures" / "marker_heatmap.csv")
    assert len(heat) == 45
    assert heat.notna().all().all()


def test_one_cell_h5ad_is_refused(tmp_path):
    path = tmp_path / "one_cell.h5ad"
    ad.read_h5ad(DEMO)[:1].copy().write_h5ad(path)
    completed = run_with(tmp_path, adata=str(path))
    assert is_error(completed, "--groupby cluster needs at least 2 groups, found 1")


def test_run_leaves_the_skill_tree_clean(tmp_path):
    before = sorted(p for p in SKILL_DIR.rglob("*") if "__pycache__" not in p.parts)
    completed = run("--demo", "--outdir", str(tmp_path / "out"))
    assert completed.returncode == 0, completed.stderr
    after = sorted(p for p in SKILL_DIR.rglob("*") if "__pycache__" not in p.parts)
    assert after == before


def test_sparse_and_dense_x_agree(tmp_path):
    def dense(adata):
        adata.X = sparse.csr_matrix(adata.X).toarray()

    completed = run_with(tmp_path, adata=edited_demo(tmp_path, dense))
    assert completed.returncode == 0, completed.stderr
    result = json.loads((tmp_path / "out" / "result.json").read_text())
    assert {g: set(v) for g, v in result["top_markers"].items()} == PLANTED


def test_demo_figures_fit_their_canvas(tmp_path):
    """The dot plot's size legend and colourbar stay on the canvas."""
    completed = run("--demo", "--outdir", str(tmp_path / "out"))
    assert completed.returncode == 0, completed.stderr
    assert "WARNING: figure" not in completed.stderr
