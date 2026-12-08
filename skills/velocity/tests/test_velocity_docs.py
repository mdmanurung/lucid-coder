"""SKILL.md recommended values match the installed package defaults (issue 42).

Each parameter row names its package default as `package version call(arg=value)`
so a session copies it; this test reads the installed signature.
"""

import ast
import inspect
import re
from importlib.metadata import version
from pathlib import Path

import cellrank
import scanpy
import scvelo

SKILL_MD = Path(__file__).resolve().parents[1] / "SKILL.md"
PACKAGES = {"scVelo": "scvelo", "scanpy": "scanpy", "CellRank": "cellrank"}
MODULES = {"scv": scvelo, "sc": scanpy, "cr": cellrank}
CALL = re.compile(
    r"(scVelo|scanpy|CellRank) ([\d.]+) `((?:scv|sc|cr)\.[\w.]+)\((\w+)=([^)`]*)\)`"
)
# Rows backed by a package default; the rest are data, design or seed questions.
WITH_DEFAULT = {
    "--mode",
    "--min-shared-counts",
    "--n-top-genes",
    "--hvg-flavor",
    "--use-rep",
    "--n-pcs",
    "--n-neighbors",
    "--kernel-model",
    "--n-states",
    "--stability-threshold",
}


def parameter_rows():
    table = SKILL_MD.read_text().split("## Parameters")[1].split("\n## ")[0]
    rows = {}
    for line in table.splitlines():
        match = re.match(r"\| `(--[\w-]+)` \| (.*) \|", line)
        if match:
            rows[match.group(1)] = match.group(2)
    return rows


def test_every_package_default_row_names_package_version_and_value():
    rows = parameter_rows()
    with_call = {arg for arg, text in rows.items() if CALL.search(text)}
    assert with_call == WITH_DEFAULT
    assert "No recommended value" in rows["--seed"]


def test_recommended_values_match_installed_signatures():
    calls = [m for text in parameter_rows().values() for m in CALL.finditer(text)]
    assert len(calls) >= len(WITH_DEFAULT)
    for package, pinned, path, arg, value in (m.groups() for m in calls):
        assert version(PACKAGES[package]) == pinned, path
        alias, *attrs = path.split(".")
        func = MODULES[alias]
        for attr in attrs:
            func = getattr(func, attr)
        default = inspect.signature(func).parameters[arg].default
        assert default == ast.literal_eval(value), (path, arg)
