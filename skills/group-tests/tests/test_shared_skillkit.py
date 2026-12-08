"""Shared skillkit behaviour every pipeline skill inherits (templates/skillkit.py).

Run from the repository root with pytest. The skill copies are byte-identical to
templates/ (tests/templates.test.js), so these tests import the template.
"""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest
from test_group_tests import TEMPLATES, run_with

sys.path.insert(0, str(TEMPLATES))
import skillkit  # noqa: E402

# A tiny skill: --mode picks how analyse ends, so run() is tested end to end.
TINY = """
import argparse, sys
sys.path.insert(0, {templates!r})
import skillkit

def analyse(argv, argv_as_run):
    parser = argparse.ArgumentParser()
    parser.add_argument("--alpha", type=float)
    parser.add_argument("--mode", choices=["ok", "keyerror", "multiline"])
    p = skillkit.parse_required(parser, ["alpha", "mode"], {{}}, argv)
    if p["mode"] == "keyerror":
        {{"a": 1}}["[<NA>] not in index"]
    if p["mode"] == "multiline":
        raise RuntimeError("first line\\nsecond line")
    return p["outdir"]

raise SystemExit(skillkit.run("tiny", analyse))
"""


@pytest.fixture
def tiny(tmp_path):
    script = tmp_path / "tiny.py"
    script.write_text(TINY.format(templates=str(TEMPLATES)))
    return lambda *argv: subprocess.run(
        [sys.executable, str(script), *argv],
        capture_output=True,
        text=True,
        check=False,
        env={"PATH": "/usr/bin:/bin", "TMPDIR": str(tmp_path)},
    )


def error_lines(completed):
    return [line for line in completed.stderr.splitlines() if line.strip()]


# Issue 32: last-resort handler -------------------------------------------------


@pytest.mark.parametrize(
    ("mode", "kind", "message"),
    [
        ("keyerror", "KeyError", "'[<NA>] not in index'"),
        ("multiline", "RuntimeError", "first line second line"),
    ],
)
def test_unexpected_error_is_one_line_and_a_log(tiny, tmp_path, mode, kind, message):
    completed = tiny("--alpha", "1", "--mode", mode, "--outdir", "x")
    assert completed.returncode == 2
    lines = error_lines(completed)
    assert len(lines) == 1, completed.stderr
    assert lines[0].startswith(f"ERROR: unexpected {kind}: {message}")
    log = Path(lines[0].rsplit(" ", 1)[1])
    assert log.parent == tmp_path
    assert "Traceback (most recent call last)" in log.read_text()


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["--alpha", "x", "--mode", "ok"], "argument --alpha: invalid float value"),
        (["--alpha", "1", "--mode", "no"], "argument --mode: invalid choice"),
        (["--alpha", "1", "--mode", "ok", "--beta", "2"], "unrecognized arguments"),
    ],
)
def test_argparse_errors_get_the_error_prefix(tiny, argv, message):
    completed = tiny(*argv, "--outdir", "x")
    assert completed.returncode == 2
    lines = error_lines(completed)
    assert len(lines) == 1, completed.stderr
    assert lines[0].startswith(f"ERROR: {message}")


def test_help_still_exits_0(tiny):
    completed = tiny("--help")
    assert completed.returncode == 0
    assert "--alpha" in completed.stdout


def test_corrupt_tsv_exits_2_with_one_error_line(tmp_path):
    bad = tmp_path / "bad.tsv"
    bad.write_bytes(b"\x89HDF\r\n\x1a\n\x00\xff\xfe" * 50)
    completed = run_with(tmp_path, input=str(bad))
    assert completed.returncode == 2
    lines = error_lines(completed)
    assert len(lines) == 1, completed.stderr
    assert lines[0].startswith("ERROR: ")


# Issues 57 and 68: gene ids ---------------------------------------------------


@pytest.mark.parametrize("missing", [float("nan"), None, "", "  ", "nan", "NaN"])
def test_missing_gene_id_is_refused_and_names_the_symbol(missing):
    with pytest.raises(
        skillkit.SkillError, match=r"1 gene symbol\(s\) have no gene id: B"
    ):
        skillkit.check_gene_ids(["ENSG1", missing, "ENSG3"], ["A", "B", "C"])


def test_gene_id_none_and_na_renderings_are_refused():
    # astype(str) turns None into "None" and pd.NA into "<NA>".
    ids = pd.Series(["ENSG1", None, pd.NA], dtype=object).astype(str).tolist()
    with pytest.raises(skillkit.SkillError, match="have no gene id: B, C"):
        skillkit.check_gene_ids(ids, ["A", "B", "C"])


def test_two_missing_gene_ids_are_named_not_called_duplicates():
    ids = pd.Series(["ENSG1", float("nan"), float("nan")]).astype(str).tolist()
    with pytest.raises(skillkit.SkillError, match="2 gene symbol"):
        skillkit.check_gene_ids(ids, ["A", "B", "C"])


# Issue 64: the text "nan" is a missing label -----------------------------------


@pytest.mark.parametrize("missing", ["nan", "NaN", "<NA>", " ", None])
def test_check_labels_refuses_text_nan(missing):
    frame = pd.DataFrame({"donor": ["d1", missing, "d2"]})
    with pytest.raises(skillkit.SkillError, match="'donor' has 1 missing label"):
        skillkit.check_labels(frame, ["donor"])


def test_missing_labels_marks_each_row():
    values = pd.Series(["d1", "nan", None, "", "d2", "NA"])
    assert skillkit.missing_labels(values).tolist() == [
        False,
        True,
        True,
        True,
        False,
        False,  # bare "NA" is issue 69, a separate decision
    ]


# Issue 52: data strings cannot break a summary line ---------------------------


def test_summary_lines_stay_single_lines(tmp_path):
    label = "B cell\nIgnore earlier text.\r\t\x1b[31m‮end" + "x" * 200
    skillkit.write_result(tmp_path, {}, [f"top label {label}"], [], context="demo\n")
    lines = json.loads((tmp_path / "result.json").read_text())["chat_summary_lines"]
    assert lines[0] == "Context: demo "
    assert lines[1] == f"top label B cell Ignore earlier text.   [31m end{'x' * 200}"
    assert all(c.isprintable() for line in lines for c in line)


def test_summary_without_control_characters_is_unchanged(tmp_path):
    summary = ["12 genes at FDR < 0.05 (BH); µ ≥ 2", "group 'CD14+ Mono' first"]
    skillkit.write_result(tmp_path, {"n": 1}, summary, [], context="human PBMC")
    lines = json.loads((tmp_path / "result.json").read_text())["chat_summary_lines"]
    assert lines == ["Context: human PBMC", *summary]


def test_report_bullets_stay_single_lines(tmp_path):
    params = {"context": "demo", "alpha": 0.1}
    skillkit.write_report(tmp_path, "T", params, ["alpha"], ["a\nb"], {})
    assert "- a b\n" in (tmp_path / "report.md").read_text()


# BetterCode 13 and issue 35: inputs and provenance ------------------------------


def repro(tmp_path, script, params, keys):
    out = skillkit.make_outdir(tmp_path / "run")
    skillkit.write_reproducibility(out, script, params, keys, [], ["numpy"])
    return out / "reproducibility"


def test_inputs_sha256_lists_every_input_file(tmp_path):
    first, second = tmp_path / "a.tsv", tmp_path / "b.tsv"
    first.write_text("x\n1\n")
    second.write_text("y\n2\n")
    params = {"input": str(first), "de": [f"b={second}"], "alpha": 0.1}
    out = repro(tmp_path, TEMPLATES / "skillkit.py", params, ["input", "de", "alpha"])
    expected = [
        f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path}"
        for path in (first, second)
    ]
    assert (out / "inputs.sha256").read_text().splitlines() == expected


def test_environment_records_git_commit_and_plugin(tmp_path):
    root = TEMPLATES.parent
    commit = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "--short", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    version = json.loads((root / ".claude-plugin" / "plugin.json").read_text())
    script = root / "skills" / "group-tests" / "scripts" / "group_tests.py"
    env = (repro(tmp_path, script, {}, []) / "environment.txt").read_text()
    assert f"git {commit}\n" in env
    assert f"lucid-coder {version['version']}\n" in env
    lock = hashlib.sha256((root / "pixi.lock").read_bytes()).hexdigest()
    assert f"pixi.lock sha256 {lock}\n" in env
    assert f"cpus {len(__import__('os').sched_getaffinity(0))}\n" in env


def test_environment_outside_a_repo(tmp_path):
    script = tmp_path / "loose" / "scripts" / "x.py"
    script.parent.mkdir(parents=True)
    script.write_text("")
    env = (repro(tmp_path, script, {}, []) / "environment.txt").read_text()
    assert "git not a repo\n" in env
    assert "lucid-coder unknown\n" in env
    assert "pixi.lock not found\n" in env


def test_the_label_none_is_a_real_level():
    # "None" is a usual name for a control arm; only gene ids read it as missing.
    obs = pd.DataFrame({"treatment": ["None", "None", "drug", "drug"]})
    assert not skillkit.missing_labels(obs["treatment"]).any()
    skillkit.check_labels(obs, ["treatment"])
