"""Purpose: drive one strict rewrite: assess, stage, verify, apply or discard.
Inputs:  a review record (assess); request.json and contract.json (stage);
         run.json with the exact argv and two check commands (verify)
Outputs: <stage>/frozen.json, original/, candidate/, inputs/ (stage);
         <stage>/evidence.json (verify); JSON on stdout for every action
Run:     python scripts/rewrite.py <action> ...; see SKILL.md for the flow.
Notes:   Standalone local evidence only. It is not an MX receipt and grants
         no approval. MX-governed requests are refused by the runner; they
         need the host collector, which does not exist yet. Never commits,
         never resets, never touches the checkout except in `apply`.
"""

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from contracts import canonical_digest, load_packet, output_errors, request_errors
from craft import triage
from equivalence import ComparisonError
from fixture_runner import code_fingerprint, run_fixture

# Craft triage result -> rewrite outcome reported to the user.
OUTCOME = {
    "no-change": "no-change",
    "propose-minimal-change": "candidate",
    "insufficient-evidence": "insufficient-evidence",
    "stale-review": "stale-review",
    "route-scientific-correction": "route-scientific-correction",
}
# Which evidence error belongs to which gate (spec 06: four conjunctive gates).
GATE_OF = {
    "direct comparison failed": "1-output-tree",
    "output manifests differ": "1-output-tree",
    "comparison coverage incomplete": "1-output-tree",
    "wrong compared-file count": "1-output-tree",
    "incomplete or unexpected output coverage": "1-output-tree",
    "missing output manifest": "1-output-tree",
    "inputs changed": "3-behavior-scope",
    "unexpected workspace writes": "3-behavior-scope",
    "actual change outside write scope": "3-behavior-scope",
    "reported change list differs from actual diff": "3-behavior-scope",
    "missing actual changed paths": "3-behavior-scope",
    "scientific/behavior checks missing": "4-science",
    "scientific/behavior check failed or stale": "4-science",
}
GATES = ["1-output-tree", "2-execution", "3-behavior-scope", "4-science"]


def emit(result, ok):
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if ok else 1


def read_packet(path):
    return load_packet(Path(path).read_bytes())


def scope_files(root, scope):
    """Sorted (path, sha256) of every regular file under the scope paths."""
    rows = []
    for name in scope:
        top = root / name
        paths = [top] if top.is_file() else sorted(top.rglob("*"))
        for p in paths:
            if p.is_symlink():
                raise ValueError(f"symlink in scope: {p.relative_to(root)}")
            if p.is_file():
                digest = hashlib.sha256(p.read_bytes()).hexdigest()
                rows.append([p.relative_to(root).as_posix(), digest])
    if not rows:
        raise ValueError("scope holds no files")
    return sorted(rows)


def copy_paths(root, names, dest):
    for name in names:
        source, target = root / name, dest / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.is_dir():
            shutil.copytree(source, target, symlinks=True)
        else:
            shutil.copy2(source, target)


# assess -----------------------------------------------------------------------


def assess(args):
    root = Path(args.root).resolve()
    observed = canonical_digest(scope_files(root, args.scope))
    try:
        verdict = triage(read_packet(args.record), observed_source_digest=observed)
    except ValueError as error:
        return emit({"outcome": "invalid-record", "reason": str(error)}, False)
    outcome = OUTCOME[verdict]
    result = {"outcome": outcome, "observed_source_digest": observed}
    if outcome == "no-change":
        result["note"] = "no edit, no receipt; scientific and output scope not tested"
    return emit(result, outcome in ("no-change", "candidate"))


def digest(args):
    root = Path(args.root).resolve()
    return emit(
        {"source_digest": canonical_digest(scope_files(root, args.scope))}, True
    )


# stage ------------------------------------------------------------------------


def stage(args):
    root, stage_dir = Path(args.root).resolve(), Path(args.stage_dir).resolve()
    request, contract = read_packet(args.request), read_packet(args.contract)
    errors = request_errors(request) + output_errors(contract)
    if request.get("operation") != "rewrite":
        errors.append("not a rewrite")
    if request.get("output_contract_sha256") != canonical_digest(contract):
        errors.append("output contract digest mismatch")
    if any(
        root / s == stage_dir or root / s in stage_dir.parents
        for s in request.get("scope", [])
    ):
        errors.append("stage dir inside the scope")
    if errors:
        return emit({"status": "blocked", "errors": errors}, False)
    # A run dir is never overwritten.
    stage_dir.mkdir(parents=True, exist_ok=False)
    for side in ("original", "candidate"):
        copy_paths(root, request["scope"], stage_dir / side)
    copy_paths(root, contract["input_files"], stage_dir / "inputs")
    frozen = {
        "request": request,
        "contract": contract,
        "root": str(root),
        "original_files": scope_files(root, request["scope"]),
    }
    (stage_dir / "frozen.json").write_text(json.dumps(frozen, indent=2, sort_keys=True))
    return emit({"status": "staged", "edit_here": str(stage_dir / "candidate")}, True)


# verify -----------------------------------------------------------------------


def command_check(check_argv, streams):
    """A check callable for run_fixture: the command passes when it exits 0."""

    def check(root, completed):
        if completed is None:
            return False
        for name in ("stdout", "stderr"):
            (streams / name).write_bytes(getattr(completed, name))
        (streams / "exit_code").write_text(str(completed.returncode))
        env = {"PATH": "/usr/bin:/bin", "LC_REWRITE_STREAMS": str(streams)}
        done = subprocess.run(
            check_argv, cwd=root, env=env, capture_output=True, check=False
        )
        return done.returncode == 0

    return check


def check_definition(checks):
    """Bind each check's argv and the bytes of every file it names."""
    files = {}
    for check_argv in checks.values():
        for part in check_argv:
            if Path(part).is_absolute() and Path(part).is_file():
                files[part] = hashlib.sha256(Path(part).read_bytes()).hexdigest()
    return {"checks": checks, "files": files}


def gate_report(errors):
    failed = {GATE_OF.get(e, "2-execution") for e in errors}
    return {gate: ("fail" if gate in failed else "pass") for gate in GATES}


def verify(args):
    stage_dir = Path(args.stage_dir).resolve()
    frozen = json.loads((stage_dir / "frozen.json").read_text())
    run = read_packet(args.run)
    checks, argv = run.get("checks", {}), run.get("argv")
    if not (isinstance(argv, list) and argv and all(isinstance(a, str) for a in argv)):
        return emit(
            {"status": "blocked", "reason": "run argv must be a list of strings"}, False
        )
    # Missing coverage: without an independent truth check nothing can pass.
    if set(checks) != {"independent-truth", "public-behavior"}:
        missing = sorted({"independent-truth", "public-behavior"} - set(checks))
        return emit(
            {"status": "insufficient-evidence", "missing_checks": missing}, False
        )
    with tempfile.TemporaryDirectory(prefix="lc-rewrite-streams-") as tmp:
        streams = Path(tmp)
        try:
            observations, errors = run_fixture(
                frozen["request"],
                frozen["contract"],
                stage_dir / "original",
                stage_dir / "candidate",
                stage_dir / "inputs",
                command_check(checks["independent-truth"], streams),
                command_check(checks["public-behavior"], streams),
                argv=argv,
                env=run.get("env"),
                timeout=run.get("timeout", 5),
                check_definition=check_definition(checks),
            )
        except (ValueError, OSError, ComparisonError) as error:
            return emit({"status": "blocked", "reason": str(error)}, False)
    baseline_ids = {r["run_id"] for r in observations["baseline_runs"]}
    wrong_baseline = sorted(
        c["run_id"]
        for c in observations["checks"]
        if c["run_id"] in baseline_ids
        and c["kind"] == "independent-truth"
        and c["exit_code"] != 0
    )
    if not errors:
        status = "pass"
    elif wrong_baseline:
        status = "blocked-known-wrong-baseline"
    else:
        status = "blocked"
    result = {
        "status": status,
        "governance": frozen["request"]["governance"],
        "authority": "local evidence only; not an MX receipt",
        "gates": gate_report(errors),
        "errors": errors,
        "wrong_baseline_runs": wrong_baseline,
        "changed_paths": observations["changed_paths"],
        "runs": [
            r["run_id"]
            for r in observations["baseline_runs"] + observations["candidate_runs"]
        ],
    }
    evidence = {**result, "observations": observations}
    (stage_dir / "evidence.json").write_text(
        json.dumps(evidence, indent=2, sort_keys=True)
    )
    return emit(result, status == "pass")


# apply and discard ------------------------------------------------------------


def apply(args):
    root, stage_dir = Path(args.root).resolve(), Path(args.stage_dir).resolve()
    frozen = json.loads((stage_dir / "frozen.json").read_text())
    evidence = json.loads((stage_dir / "evidence.json").read_text())
    observations = evidence["observations"]
    errors = []
    if evidence["status"] != "pass" or evidence["errors"]:
        errors.append("evidence did not pass all four gates")
    if str(root) != frozen["root"]:
        errors.append("checkout differs from the staged one")
    if (
        code_fingerprint(stage_dir / "candidate")
        != observations["candidate_code_sha256"]
    ):
        errors.append("candidate changed after verification")
    if scope_files(root, frozen["request"]["scope"]) != frozen["original_files"]:
        errors.append(
            "checkout scope changed since stage; your edits are kept, stage again"
        )
    if errors:
        return emit({"status": "blocked", "errors": errors}, False)
    candidate = stage_dir / "candidate"
    paths = observations["changed_paths"]
    for name in [p for p in paths if (candidate / p).exists()]:
        if (candidate / name).is_dir():
            (root / name).mkdir(parents=True, exist_ok=True)
        else:
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(candidate / name, root / name)
    # Deletions deepest first, so a removed folder is empty when it goes.
    for name in sorted(
        [p for p in paths if not (candidate / p).exists()], reverse=True
    ):
        (root / name).rmdir() if (root / name).is_dir() else (root / name).unlink()
    note = "files written; nothing committed"
    return emit(
        {"status": "applied", "paths": observations["changed_paths"], "note": note},
        True,
    )


def discard(args):
    stage_dir = Path(args.stage_dir).resolve()
    if not (stage_dir / "frozen.json").is_file():
        return emit({"status": "blocked", "reason": "not a rewrite stage dir"}, False)
    shutil.rmtree(stage_dir)
    return emit({"status": "discarded", "note": "checkout untouched"}, True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="action", required=True)
    p = sub.add_parser("digest", help="digest of the scoped source files")
    p.add_argument("--root", required=True)
    p.add_argument("--scope", nargs="+", required=True)
    p = sub.add_parser("assess", help="craft triage of a review record")
    p.add_argument("--root", required=True)
    p.add_argument("--scope", nargs="+", required=True)
    p.add_argument("--record", required=True)
    p = sub.add_parser("stage", help="freeze contract, copy original and candidate")
    for flag in ("--root", "--request", "--contract", "--stage-dir"):
        p.add_argument(flag, required=True)
    p = sub.add_parser("verify", help="run original twice, candidate by risk, gate")
    p.add_argument("--stage-dir", required=True)
    p.add_argument("--run", required=True)
    p = sub.add_parser("apply", help="write a passed candidate into the checkout")
    p.add_argument("--root", required=True)
    p.add_argument("--stage-dir", required=True)
    p = sub.add_parser("discard", help="delete the stage dir; checkout untouched")
    p.add_argument("--stage-dir", required=True)
    args = parser.parse_args(argv)
    action = {"digest": digest, "assess": assess, "stage": stage, "verify": verify}
    action.update(apply=apply, discard=discard)
    return action[args.action](args)


if __name__ == "__main__":
    sys.exit(main())
