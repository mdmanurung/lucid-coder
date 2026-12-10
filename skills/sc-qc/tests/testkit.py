"""Helpers every pipeline skill's pytest suite shares.

Each skill vendors a byte-identical copy as tests/testkit.py, so the folder
still runs alone (docs/pipeline-skills.md).
"""

import os
import re
import subprocess
import sys


def run(script, *argv, env=None):
    """Run a skill script; return the CompletedProcess with text stdout and stderr."""
    return subprocess.run(
        [sys.executable, str(script), *argv],
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", **(env or {})},
    )


def run_demo(script, outdir):
    """Run `script --demo` into outdir, fail on a non-zero exit, return outdir."""
    completed = run(script, "--demo", "--outdir", str(outdir))
    assert completed.returncode == 0, completed.stderr
    return outdir


def is_error(completed, message):
    """True when the script refused with `ERROR: message`, exit 2, no traceback."""
    return (
        completed.returncode == 2
        and f"ERROR: {message}" in completed.stderr
        and "Traceback" not in completed.stderr
    )


def contract_paths(skill_dir):
    """File paths listed in the SKILL.md output tree, relative to outdir."""
    text = (skill_dir / "SKILL.md").read_text()
    tree = text.split("## Output structure")[1].split("```")[1]
    paths, stack = [], []
    for line in tree.splitlines():
        match = re.search(r"[├└]── (\S+)", line)
        if not match:
            continue
        depth = match.start() // 4
        stack[depth:] = [match.group(1)]
        if not match.group(1).endswith("/"):
            paths.append("".join(stack))
    return paths
