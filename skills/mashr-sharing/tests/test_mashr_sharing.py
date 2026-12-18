"""CLI tests for scripts/mashr_sharing.py: demo goldens, output contract, fail strings.

Run from skills/mashr-sharing with pytest;
see references/maintainer.md for the R environment.
"""

import json
import os
import re
import shutil
import subprocess
from functools import partial
from pathlib import Path

import pandas as pd
import pytest

import testkit
from testkit import contract_paths, is_error

SKILL_DIR = Path(__file__).resolve().parents[1]
SCRIPT = SKILL_DIR / "scripts" / "mashr_sharing.py"
EXAMPLES = SKILL_DIR / "examples"
TEMPLATES = SKILL_DIR.parents[1] / "templates"
CELL_TYPES = ["B", "CD4T", "CD8T", "Mono"]
RSCRIPT = os.environ.get("RSCRIPT") or shutil.which("Rscript")
needs_r = pytest.mark.skipif(not RSCRIPT, reason="Rscript not found")

# Planted truth from examples/make_demo.py.
SHARED = {f"G{i:04d}" for i in range(80)}
SPECIFIC = {
    ct: {f"G{80 + 20 * k + i:04d}" for i in range(20)}
    for k, ct in enumerate(CELL_TYPES)
}

DE = [x for ct in CELL_TYPES for x in ("--de", f"{ct}={EXAMPLES / f'demo_{ct}.tsv'}")]
ARGS = {
    "--context": "synthetic demo, 4 cell types",
    "--effect-col": "log2_fc",
    "--se-col": "lfc_se",
    "--align": "intersect",
    "--covariances": "canonical",
    "--null-corr": "identity",
    "--fit-subset": "all",
    "--strong-lfsr": "0.05",
    "--lfsr-max": "0.05",
    "--sharing-factor": "0.5",
    "--reference": "synthetic demo genes, no genome build",
    "--seed": "0",
}


run = partial(testkit.run, SCRIPT)


def run_with(tmp_path, de=DE, env=None, drop=(), **changes):
    """Demo tables and arguments (canonical) with `changes` and `drop` applied."""
    args = {**ARGS, **{f"--{k.replace('_', '-')}": v for k, v in changes.items()}}
    argv = [x for k, v in args.items() if k not in drop for x in (k, v)]
    return run(*de, *argv, "--outdir", str(tmp_path / "out"), env=env)


def write_table(tmp_path, name, frame):
    path = tmp_path / f"{name}.tsv"
    frame.to_csv(path, sep="\t", index=False)
    return f"{name}={path}"


def demo_table(ct):
    return pd.read_csv(EXAMPLES / f"demo_{ct}.tsv", sep="\t")


@pytest.fixture(scope="module")
def demo_out(tmp_path_factory):
    if not RSCRIPT:
        pytest.skip("Rscript not found")
    out = tmp_path_factory.mktemp("demo") / "out"
    completed = run("--demo", "--outdir", str(out))
    assert completed.returncode == 0, completed.stderr
    return out


def test_demo_golden_values(demo_out):
    result = json.loads((demo_out / "result.json").read_text())
    assert result["n_genes"] == 800 and result["cell_types"] == CELL_TYPES
    assert result["n_strong"] == 154
    assert result["n_significant_any"] == 153
    assert result["n_shared_all"] == 80
    assert result["n_specific"] == 73
    assert result["significant_per_cell_type"] == {
        "B": 96,
        "CD4T": 99,
        "CD8T": 100,
        "Mono": 98,
    }
    assert result["scatter_pair"] == ["B", "Mono"]
    assert result["genes_dropped_by_align"] == dict.fromkeys(CELL_TYPES, 0)
    assert result["reference"] == "synthetic demo genes, no genome build"
    assert result["fit_subset"] == "all" and result["fit_n"] is None
    assert "mixture fitted on all genes" in result["chat_summary_lines"][1]
    assert result["seed"] == 0 and 3 <= len(result["chat_summary_lines"]) <= 4
    assert result["chat_summary_lines"][0].startswith("Context: synthetic demo")
    assert result["n_shared_ids"] == 800 and result["joined_on"] == "gene_id"
    assert result["status_counts"] == {"tested": 3200}
    post = pd.read_csv(demo_out / "tables" / "posterior.tsv", sep="\t")
    assert post.columns[:3].tolist() == ["gene_id", "gene_symbol", "cell_type"]
    assert post["gene_id"].str.startswith("ENSG9").all()
    n_sig = post[post["significant"]].groupby("gene_symbol")["cell_type"].agg(list)
    # Every shared gene is recovered in all four types; every one-type call is
    # a planted specific gene in its own cell type; no null gene passes.
    assert set(n_sig[n_sig.str.len() == 4].index) == SHARED
    assert (n_sig.str.len() == 1).sum() == 73
    for gene, types in n_sig[n_sig.str.len() == 1].items():
        assert gene in SPECIFIC[types[0]], gene
    assert set(n_sig.index) <= SHARED.union(*SPECIFIC.values())
    counts = pd.read_csv(demo_out / "tables" / "significant_counts.tsv", sep="\t")
    assert counts["n_genes"].tolist() == [73, 0, 0, 80]
    sharing = pd.read_csv(demo_out / "tables" / "pairwise_sharing.tsv", sep="\t")
    assert sharing["sharing"].between(0.67, 0.71).all() and len(sharing) == 6


def test_output_contract(demo_out):
    paths = contract_paths(SKILL_DIR)
    assert len(paths) == 19
    for rel in paths:
        assert (demo_out / rel).stat().st_size > 0, rel
    check = subprocess.run(
        ["sha256sum", "-c", "reproducibility/checksums.sha256"],
        cwd=demo_out,
        capture_output=True,
        text=True,
        check=False,
    )
    assert check.returncode == 0, check.stdout + check.stderr
    commands = (demo_out / "reproducibility" / "commands.sh").read_text()
    assert "--seed 0" in commands and commands.count("--de ") == 4


def test_rerun_is_identical(demo_out, tmp_path):
    completed = run("--demo", "--outdir", str(tmp_path / "again"))
    assert completed.returncode == 0, completed.stderr
    check = subprocess.run(
        ["sha256sum", "-c", str(demo_out / "reproducibility" / "checksums.sha256")],
        cwd=tmp_path / "again",
        capture_output=True,
        text=True,
        check=False,
    )
    assert check.returncode == 0, check.stdout


@needs_r
def test_intersect_drops_per_cell_type(tmp_path):
    de = ["--de", write_table(tmp_path, "B", demo_table("B").iloc[50:]), *DE[2:]]
    completed = run_with(tmp_path, de=de)
    assert completed.returncode == 0, completed.stderr
    result = json.loads((tmp_path / "out" / "result.json").read_text())
    assert result["genes_dropped_by_align"] == {
        "B": 0,
        "CD4T": 50,
        "CD8T": 50,
        "Mono": 50,
    }
    # Dropped genes stay in posterior.tsv as not_tested with NA statistics.
    assert result["status_counts"] == {"not_tested": 150, "tested": 3000}
    post = pd.read_csv(tmp_path / "out" / "tables" / "posterior.tsv", sep="\t")
    untested = post[post["status"] == "not_tested"]
    assert untested["pm"].isna().all() and untested["raw_effect"].isna().all()


@needs_r
def test_no_gene_ids_joins_on_symbols(tmp_path):
    """gene_id NA in every table (source without ids): join on symbols, id stays NA."""
    de = [
        x
        for ct in CELL_TYPES
        for x in (
            "--de",
            write_table(tmp_path, ct, demo_table(ct).assign(gene_id=pd.NA)),
        )
    ]
    completed = run_with(tmp_path, de=de)
    assert completed.returncode == 0, completed.stderr
    result = json.loads((tmp_path / "out" / "result.json").read_text())
    assert result["joined_on"] == "gene_symbol" and result["n_significant_any"] == 153
    post = pd.read_csv(tmp_path / "out" / "tables" / "posterior.tsv", sep="\t")
    assert post["gene_id"].isna().all()


@needs_r
def test_null_corr_em_estimates_v(tmp_path, demo_out):
    """identity writes V = 0 off the diagonal; em writes an estimated correlation."""
    identity = pd.read_csv(demo_out / "tables" / "null_corr.tsv", sep="\t")
    assert (identity["v"] == 0).all()
    completed = run_with(tmp_path, null_corr="em")
    assert completed.returncode == 0, completed.stderr
    em = pd.read_csv(tmp_path / "out" / "tables" / "null_corr.tsv", sep="\t")
    assert len(em) == len(identity) and em["v"].between(-1, 1).all()
    assert (em["v"] != 0).any()
    result = json.loads((tmp_path / "out" / "result.json").read_text())
    assert result["null_corr"] == "em"


@needs_r
def test_refusal_leaves_no_outdir(tmp_path):
    completed = run_with(tmp_path, covariances="canonical+ed", strong_lfsr="1e-300")
    assert completed.returncode == 2 and not (tmp_path / "out").exists()
    # Exit 2 alone also means a crash (ERROR: unexpected); require the refusal.
    refusal = r"^ERROR: \d+ genes pass --strong-lfsr 1e-300 in any cell type, fewer "
    assert re.search(refusal, completed.stderr, re.M), completed.stderr


@needs_r
def test_union_keeps_missing_genes(tmp_path):
    """Genes absent from one table stay NA there, and sharing has no NA."""
    de = [
        x
        for ct in CELL_TYPES[1:]
        for x in ("--de", f"{ct}={EXAMPLES / f'demo_{ct}.tsv'}")
    ]
    b = demo_table("B")
    de = ["--de", write_table(tmp_path, "B", b.iloc[50:]), *de]
    completed = run_with(tmp_path, de=de, align="union")
    assert completed.returncode == 0, completed.stderr
    post = pd.read_csv(tmp_path / "out" / "tables" / "posterior.tsv", sep="\t")
    assert len(post) == 4 * 800 - 50
    assert post["pm"].notna().all() and post["lfsr"].notna().all()
    sharing = pd.read_csv(
        tmp_path / "out" / "tables" / "pairwise_sharing.tsv", sep="\t"
    )
    assert sharing["sharing"].notna().all()
    spearman = pd.read_csv(tmp_path / "out" / "tables" / "raw_spearman.tsv", sep="\t")
    assert spearman.loc[spearman["cell_type_a"] == "B", "n_genes"].eq(750).all()


def test_missing_argument_fails_without_demo(tmp_path):
    assert is_error(
        run_with(tmp_path, drop=["--seed"]), "missing required arguments: --seed"
    )


def test_missing_fit_subset_fails(tmp_path):
    assert is_error(
        run_with(tmp_path, drop=["--fit-subset"]),
        "missing required arguments: --fit-subset",
    )


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"fit_subset": "random"}, "--fit-subset random needs --fit-n"),
        ({"fit_n": "100"}, "--fit-n is used only with --fit-subset random"),
        (
            {"fit_subset": "random", "fit_n": "1"},
            "--fit-n must be an integer >= 2, got 1",
        ),
        (
            {"fit_subset": "random", "fit_n": "801"},
            "--fit-n 801 is more than the 800 aligned genes",
        ),
    ],
)
def test_fit_subset_errors(tmp_path, changes, message):
    assert is_error(run_with(tmp_path, **changes), message)


@needs_r
@pytest.mark.parametrize(
    ("changes", "named"),
    [
        ({"fit_subset": "random", "fit_n": "300"}, "300 random genes (seed 0)"),
        ({"fit_subset": "strong"}, "strong genes"),
    ],
)
def test_fit_subset_runs_and_is_recorded(tmp_path, changes, named):
    completed = run_with(tmp_path, **changes)
    assert completed.returncode == 0, completed.stderr
    out = tmp_path / "out"
    result = json.loads((out / "result.json").read_text())
    assert result["fit_subset"] == changes["fit_subset"]
    assert named in result["chat_summary_lines"][1]
    # The fixed mixture still calls the planted shared genes in all four types.
    assert result["n_shared_all"] > 0 and result["status_counts"] == {"tested": 3200}
    commands = (out / "reproducibility" / "commands.sh").read_text()
    for key, value in changes.items():
        assert f"--{key.replace('_', '-')} {value}" in commands


def test_missing_context_fails(tmp_path):
    assert is_error(
        run_with(tmp_path, drop=["--context"]), "missing required arguments: --context"
    )


def test_demo_conflict(tmp_path):
    completed = run("--demo", "--seed", "1", "--outdir", str(tmp_path / "out"))
    assert is_error(completed, "--demo fixes the analysis arguments; drop: --seed")


def test_outdir_exists(tmp_path):
    (tmp_path / "out").mkdir()
    assert is_error(run_with(tmp_path), "outdir already exists")


@pytest.mark.parametrize(
    ("de", "changes", "message"),
    [
        (DE, {"lfsr_max": "1"}, "--lfsr-max must be in (0, 1), got 1.0"),
        (["--de", "B"], {}, "--de must be name=path, got 'B'"),
        (DE[:2] * 2, {}, "--de name 'B' is given twice"),
        (DE[:2], {}, "need --de for at least 2 cell types, got 1"),
        (["--de", "B=/no/such.tsv", *DE[2:]], {}, "input file not found: /no/such.tsv"),
        (DE, {"se_col": "se"}, "column 'se' not found in the --de table for 'B'"),
    ],
)
def test_argument_errors(tmp_path, de, changes, message):
    assert is_error(run_with(tmp_path, de=de, **changes), message)


@pytest.mark.parametrize(
    ("edit", "message"),
    [
        (
            lambda t: pd.concat([t, t.head(2)]),
            "2 genes repeat in the --de table for 'B', e.g. 'ENSG90000000000.1'",
        ),
        (
            lambda t: t.assign(
                log2_fc=t["log2_fc"].astype(object).where(t.index > 0, "x")
            ),
            "column 'log2_fc' in the --de table for 'B' must be numeric",
        ),
        (
            lambda t: t.assign(lfc_se=t["lfc_se"].where(t.index > 2, 0)),
            "3 rows of 'lfc_se' in the --de table for 'B' are <= 0",
        ),
        (
            lambda t: t.assign(gene_id=t["gene_id"].str.replace("ENSG9", "ENSG8")),
            "inputs share no gene ids; check they come from one study and reference",
        ),
        (
            lambda t: t.drop(columns="gene_id"),
            "the --de table for 'B' needs gene_id and gene_symbol columns",
        ),
        (
            lambda t: t.assign(gene_id=t["gene_id"].where(t.index > 0)),
            "1 rows of the --de table for 'B' have no gene_id",
        ),
        (
            lambda t: t.assign(gene_id=t["gene_id"].str.split(".").str[0]),
            "inputs use different gene id types (B: ensembl, CD4T: ensembl_versioned",
        ),
        (
            lambda t: t.assign(
                gene_symbol=t["gene_symbol"].where(t.index != 1, "G0000")
            ),
            "1 gene symbol(s) map to several gene ids: "
            "G0000 -> ENSG90000000000.1, ENSG90000000001.1",
        ),
        (
            lambda t: t.assign(gene_symbol=t["gene_symbol"].where(t.index != 0, "")),
            "1 rows of the --de table for 'B' have an empty gene_symbol",
        ),
    ],
)
def test_table_errors(tmp_path, edit, message):
    de = ["--de", write_table(tmp_path, "B", edit(demo_table("B"))), *DE[2:]]
    assert is_error(run_with(tmp_path, de=de), message)


def test_no_rscript(tmp_path):
    completed = run_with(tmp_path, env={"RSCRIPT": "", "PATH": str(tmp_path)})
    assert is_error(completed, "Rscript not found; set RSCRIPT or put Rscript on PATH")


def test_r_failed(tmp_path):
    completed = run_with(tmp_path, env={"RSCRIPT": shutil.which("false")})
    assert is_error(completed, "mash.R failed with exit 1")


def test_missing_r_package(tmp_path):
    # pixi and conda install mashr into R's own library, which no env var can hide,
    # so a stub Rscript answers as mash.R does when a package is missing.
    stub = tmp_path / "Rscript"
    stub.write_text("#!/bin/sh\necho 'R package not installed: mashr' >&2\nexit 3\n")
    stub.chmod(0o755)
    completed = run_with(tmp_path, env={"RSCRIPT": str(stub)})
    assert is_error(completed, "R package not installed: mashr; ask for it")


@needs_r
def test_too_few_strong(tmp_path):
    completed = run_with(tmp_path, covariances="canonical+ed", strong_lfsr="1e-300")
    assert is_error(
        completed,
        "0 genes pass --strong-lfsr 1e-300 in any cell type, fewer than the 4",
    )


@pytest.mark.skipif(not TEMPLATES.is_dir(), reason="no templates/ beside the skill")
@pytest.mark.parametrize(
    "rel",
    ["scripts/skillkit.py", "scripts/plots.py", "scripts/theme.py"]
    + ["scripts/palettes.py", "tests/testkit.py"],
)
def test_vendored_copies_match_templates(rel):
    vendored = (SKILL_DIR / rel).read_bytes()
    assert vendored == (TEMPLATES / Path(rel).name).read_bytes()


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
@pytest.mark.parametrize("column", ["log2_fc", "lfc_se"])
def test_non_finite_refused(tmp_path, bad, column):
    table = demo_table("B")
    table[column] = table[column].astype(float)
    table.loc[0, column] = bad
    de = ["--de", write_table(tmp_path, "B", table), *DE[2:]]
    completed = run_with(tmp_path, de=de)
    assert is_error(
        completed,
        f"column '{column}' in the --de table for 'B' must be numeric with no "
        "missing values",
    )


@needs_r
def test_tested_na_dropped_and_literal_na_symbol_kept(tmp_path):
    de_args = []
    for ct in CELL_TYPES:
        table = pd.read_csv(
            EXAMPLES / f"demo_{ct}.tsv", sep="\t", dtype=str, keep_default_na=False
        )
        table["status"] = "tested"
        table.loc[0, "gene_symbol"] = "NA"
        if ct == "B":
            table.loc[1, "log2_fc"] = "NA"
            table.loc[2, "lfc_se"] = "NA"
        de_args.extend(["--de", write_table(tmp_path, ct, table)])
    completed = run_with(tmp_path, de=de_args)
    assert completed.returncode == 0, completed.stderr
    res = json.loads((tmp_path / "out" / "result.json").read_text())
    assert res["rows_dropped_untested"]["B"] == 2
    assert res["rows_dropped_untested"]["CD4T"] == 0
    posterior = pd.read_csv(
        tmp_path / "out" / "tables" / "posterior.tsv",
        sep="\t",
        dtype={"gene_symbol": str},
        keep_default_na=False,
    )
    assert "NA" in set(posterior["gene_symbol"])


@pytest.mark.parametrize("bad", ["abc", "Inf"])
def test_non_numeric_string_refused(tmp_path, bad):
    table = pd.read_csv(
        EXAMPLES / "demo_B.tsv", sep="\t", dtype=str, keep_default_na=False
    )
    table.loc[0, "log2_fc"] = bad
    de = ["--de", write_table(tmp_path, "B", table), *DE[2:]]
    completed = run_with(tmp_path, de=de)
    assert is_error(
        completed,
        "column 'log2_fc' in the --de table for 'B' must be numeric with no "
        "missing values",
    )
