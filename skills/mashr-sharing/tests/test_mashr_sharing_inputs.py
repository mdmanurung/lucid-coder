"""Input edge cases for scripts/mashr_sharing.py: pseudobulk-de tables fed straight
in, empty tables, missing gene ids, a same-seed rerun and a clean tree.

Run from the repository root with pytest; helpers come from test_mashr_sharing.py.
"""

import json
import os
import subprocess
import sys

import pandas as pd
import pytest
from test_mashr_sharing import (
    DE,
    SKILL_DIR,
    demo_table,
    is_error,
    needs_r,
    run,
    run_with,
    write_table,
)

PSEUDOBULK = SKILL_DIR.parent / "pseudobulk-de"
PSEUDOBULK_ARGS = {
    "--adata": str(PSEUDOBULK / "examples" / "demo.h5ad"),
    "--gene-id-col": "gene_ids",
    "--cell-type-col": "cell_type",
    "--sample-col": "sample",
    "--donor-col": "patient",
    "--design": "~ patient + condition",
    "--contrast": "condition,stim,ctrl",
    "--min-cells": "10",
    "--min-frac": "0.1",
    "--padj-max": "0.05",
    "--lfc-min": "1",
    "--seed": "0",
    "--engine": "python",
    "--reference": "synthetic demo, no genome",
    "--context": "synthetic demo",
}


@pytest.fixture(scope="module")
def pseudobulk_tables(tmp_path_factory):
    """de_results.tsv of the pseudobulk-de demo for T and B cells, as written."""
    if not PSEUDOBULK.is_dir():
        pytest.skip("no pseudobulk-de beside this skill")
    tmp = tmp_path_factory.mktemp("pseudobulk")
    tables = {}
    for cell_type in ["T", "B"]:
        argv = [x for kv in PSEUDOBULK_ARGS.items() for x in kv]
        out = tmp / cell_type
        completed = subprocess.run(
            [
                sys.executable,
                str(PSEUDOBULK / "scripts" / "pseudobulk_de.py"),
                *argv,
                "--cell-type",
                cell_type,
                "--outdir",
                str(out),
            ],
            capture_output=True,
            text=True,
            check=False,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )
        assert completed.returncode == 0, completed.stderr
        tables[cell_type] = out / "tables" / "de_results.tsv"
    return tables


# Issue 21: rows pseudobulk-de did not test have NA statistics; mashr drops them.
@needs_r
def test_pseudobulk_tables_go_straight_in(tmp_path, pseudobulk_tables):
    untested = {
        ct: int((pd.read_csv(path, sep="\t")["status"] != "tested").sum())
        for ct, path in pseudobulk_tables.items()
    }
    assert all(untested.values())
    de = [x for ct, path in pseudobulk_tables.items() for x in ("--de", f"{ct}={path}")]
    completed = run_with(tmp_path, de=de)
    assert completed.returncode == 0, completed.stderr
    result = json.loads((tmp_path / "out" / "result.json").read_text())
    assert result["rows_dropped_untested"] == untested
    post = pd.read_csv(tmp_path / "out" / "tables" / "posterior.tsv", sep="\t")
    tested = post[post["status"] == "tested"]
    assert len(tested) and tested["raw_effect"].notna().all()


def test_all_untested_table_refused(tmp_path):
    table = demo_table("B").assign(status="not_tested")
    de = ["--de", write_table(tmp_path, "B", table), *DE[2:]]
    completed = run_with(tmp_path, de=de)
    assert is_error(completed, "the --de table for 'B' has no tested rows")


def test_empty_table_refused(tmp_path):
    de = ["--de", write_table(tmp_path, "B", demo_table("B").iloc[:0]), *DE[2:]]
    completed = run_with(tmp_path, de=de)
    assert is_error(completed, "the --de table for 'B' has no tested rows")


@pytest.mark.parametrize("text", ["None", "nan", "<NA>"])
def test_missing_gene_id_text_refused(tmp_path, text):
    table = demo_table("B")
    table.loc[0, "gene_id"] = text
    de = ["--de", write_table(tmp_path, "B", table), *DE[2:]]
    completed = run_with(tmp_path, de=de)
    assert is_error(completed, "1 rows of the --de table for 'B' have no gene_id")


ARGS_RANDOM = {
    "--context": "synthetic demo, 4 cell types",
    "--effect-col": "log2_fc",
    "--se-col": "lfc_se",
    "--align": "intersect",
    "--covariances": "canonical",
    "--null-corr": "identity",
    "--fit-subset": "random",
    "--fit-n": "200",
    "--strong-lfsr": "0.05",
    "--lfsr-max": "0.05",
    "--sharing-factor": "0.5",
    "--reference": "synthetic demo genes, no genome build",
    "--seed": "0",
}


@needs_r
def test_random_fit_subset_rerun_is_identical(tmp_path):
    """BC23: --fit-subset random draws genes with --seed; one seed, one table."""
    tables = []
    for name in ["a", "b"]:
        completed = run(
            *DE,
            *[x for kv in ARGS_RANDOM.items() for x in kv],
            "--outdir",
            str(tmp_path / name),
        )
        assert completed.returncode == 0, completed.stderr
        tables.append((tmp_path / name / "tables" / "posterior.tsv").read_bytes())
    assert tables[0] == tables[1]


@needs_r
def test_run_leaves_the_skill_tree_clean(tmp_path):
    before = sorted(p for p in SKILL_DIR.rglob("*") if "__pycache__" not in p.parts)
    completed = run("--demo", "--outdir", str(tmp_path / "out"))
    assert completed.returncode == 0, completed.stderr
    after = sorted(p for p in SKILL_DIR.rglob("*") if "__pycache__" not in p.parts)
    assert after == before
