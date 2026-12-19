"""Purpose: drive one strict rewrite: assess, stage, verify, apply or discard.
Inputs:  a review record (assess, stage); request.json, contract.json and
         run.json with the exact argv and two check commands (stage)
Outputs: <stage>/frozen.json, original/, candidate/, inputs/, checks/ (stage);
         <stage>/evidence.json (verify); JSON on stdout for every action
Run:     python scripts/rewrite.py <action> ...; see SKILL.md for the flow.
Notes:   Standalone local evidence only. It is not an MX receipt and grants
         no approval. With `.lucid-lab/gate.json` (or the older
         `.mycelium-extra/gate.json`) in the root a request
         must be `mx`, and verify then blocks: the host collector that binds
         MX receipts does not exist yet. Never commits, never resets, never
         touches the checkout except in `apply`. Not a sandbox: a run can
         write by absolute path outside its run root and that is not seen.
"""

import argparse
import hashlib
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from contracts import (
    canonical_digest,
    load_packet,
    output_errors,
    request_errors,
    within,
)
from craft import triage
from equivalence import ComparisonError
from evidence import verify_rewrite
from fixture_runner import (
    changed,
    code_fingerprint,
    file_fingerprint,
    files,
    run_fixture,
)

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
    "check definition changed during runs": "4-science",
}
GATES = ["1-output-tree", "2-execution", "3-behavior-scope", "4-science"]
CHECK_KINDS = {"independent-truth", "public-behavior"}
MARKER = ".lc-rewrite-stage"
# lucid-lab's gate, then the path it had as mycelium-extra.
GATE_FILES = (Path(".lucid-lab/gate.json"), Path(".mycelium-extra/gate.json"))
NO_COLLECTOR = "MX mode: no host collector binds MX receipts yet; not verified"
# Verdicts that stick to a source digest: staging that source stays blocked.
STICKY = {"no-change", "route-scientific-correction"}


def assessment_log():
    default = Path.home() / ".cache" / "lucid-coder" / "rewrite-assessments.jsonl"
    return Path(os.environ.get("LC_REWRITE_STATE", default))


def logged_verdicts(source):
    log = assessment_log()
    lines = log.read_text().splitlines() if log.is_file() else []
    rows = [json.loads(line) for line in lines if line.strip()]
    return [r for r in rows if r.get("source_digest") == source]


def emit(result, ok):
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if ok else 1


def read_packet(path):
    return load_packet(Path(path).read_bytes())


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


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
                rows.append([p.relative_to(root).as_posix(), sha256(p)])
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


def governance_errors(root, request):
    """A project with the MX gate takes MX requests only."""
    gate, legacy = ((root / g).is_file() for g in GATE_FILES)
    if request.get("governance") == "mx" or not (gate or legacy):
        return []
    if gate:
        return ["lucid-lab gate present: governance must be mx"]
    return [
        "old .mycelium-extra/gate.json present and lucid-lab does not read it: "
        "run `ll migrate --repo <root>`; governance must be mx"
    ]


def stage_errors(stage_dir, frozen):
    """The staged original and inputs must still be what stage copied, and no
    later assessment of the same source may have said no-change."""
    errors = []
    sticky = {r["outcome"] for r in logged_verdicts(frozen["source_digest"])} & STICKY
    if sticky:
        errors.append(f"source assessed {', '.join(sorted(sticky))} after stage")
    scope, inputs = frozen["request"]["scope"], frozen["contract"]["input_files"]
    if scope_files(stage_dir / "original", scope) != frozen["original_files"]:
        errors.append("staged original changed since stage")
    if scope_files(stage_dir / "inputs", inputs) != frozen["input_files"]:
        errors.append("staged inputs changed since stage")
    return errors


def load_stage(stage_dir):
    frozen = json.loads((stage_dir / "frozen.json").read_text())
    marker = stage_dir / MARKER
    if (
        frozen.get("stage_dir") != str(stage_dir)
        or not marker.is_file()
        or marker.read_text() != frozen.get("marker")
    ):
        raise ValueError("not a stage dir made by rewrite.py stage")
    return frozen


# assess -----------------------------------------------------------------------


def assess(args):
    root = Path(args.root).resolve()
    observed = canonical_digest(scope_files(root, args.scope))
    record = read_packet(args.record)
    try:
        verdict = triage(record, observed_source_digest=observed)
    except ValueError as error:
        return emit({"outcome": "invalid-record", "reason": str(error)}, False)
    outcome = OUTCOME[verdict]
    result = {
        "outcome": outcome,
        "source_digest": observed,
        "record_sha256": canonical_digest(record),
    }
    if outcome == "no-change":
        result["note"] = "no edit, no receipt; scientific and output scope not tested"
    # stage reads this log: a no-change verdict on this source blocks staging it.
    log = assessment_log()
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a") as stream:
        stream.write(json.dumps(result, sort_keys=True) + "\n")
    return emit(result, outcome in ("no-change", "candidate"))


def digest(args):
    root = Path(args.root).resolve()
    return emit(
        {"source_digest": canonical_digest(scope_files(root, args.scope))}, True
    )


# stage ------------------------------------------------------------------------


def run_spec_errors(run, root, write_scope):
    argv, checks = run.get("argv"), run.get("checks", {})
    errors = []
    if not (isinstance(argv, list) and argv and all(isinstance(a, str) for a in argv)):
        errors.append("run argv must be a list of strings")
    if (
        not isinstance(run.get("timeout", 5), (int, float))
        or run.get("timeout", 5) <= 0
    ):
        errors.append("timeout must be a positive number")
    for kind, check_argv in checks.items():
        if not (isinstance(check_argv, list) and check_argv):
            errors.append(f"check {kind} must be a list of strings")
            continue
        for part in check_argv:
            p = Path(part)
            inside = (
                any(p.is_relative_to(root / w) for w in write_scope)
                if p.is_absolute()
                else any(within(part, w) for w in write_scope)
            )
            if inside:
                errors.append(f"check {kind} names a path inside the write scope")
    return errors


def freeze_checks(checks, dest):
    """Copy every absolute file a check names into dest, read-only; point at it."""
    dest.mkdir()
    frozen_checks, hashes, sources = {}, {}, {}
    for kind in sorted(checks):
        argv = []
        for i, part in enumerate(checks[kind]):
            p = Path(part)
            if p.is_absolute() and p.is_file() and i > 0:
                copy = dest / f"{kind}-{i}-{p.name}"
                shutil.copy2(p, copy)
                copy.chmod(0o444)
                hashes[str(copy)], sources[part] = sha256(copy), sha256(p)
                argv.append(str(copy))
            else:
                argv.append(part)
        frozen_checks[kind] = argv
    dest.chmod(0o555)
    return {"checks": frozen_checks, "files": hashes, "sources": sources}


def stage(args):
    root, stage_dir = Path(args.root).resolve(), Path(args.stage_dir).resolve()
    request, contract = read_packet(args.request), read_packet(args.contract)
    run, record = read_packet(args.run), read_packet(args.record)
    errors = request_errors(request) + output_errors(contract)
    errors += governance_errors(root, request)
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
    # Missing coverage: without both checks nothing can pass.
    missing = sorted(CHECK_KINDS - set(run.get("checks", {})))
    if missing:
        return emit(
            {"status": "insufficient-evidence", "missing_checks": missing}, False
        )
    errors = run_spec_errors(run, root, request["write_scope"])
    # Only a craft assessment of this exact source that found a change may stage.
    source = canonical_digest(scope_files(root, request["scope"]))
    try:
        verdict = OUTCOME[triage(record, observed_source_digest=source)]
    except ValueError as error:
        verdict = f"invalid-record: {error}"
    if verdict != "candidate":
        errors.append(f"assessment outcome is {verdict}, not candidate")
    logged = logged_verdicts(source)
    if not any(
        r["outcome"] == "candidate" and r["record_sha256"] == canonical_digest(record)
        for r in logged
    ):
        errors.append("record not assessed by rewrite.py assess for this source")
    sticky = sorted({r["outcome"] for r in logged} & STICKY)
    if sticky:
        errors.append(f"this source was assessed {', '.join(sticky)}; not staged")
    if errors:
        return emit({"status": "blocked", "errors": errors}, False)
    # A run dir is never overwritten.
    stage_dir.mkdir(parents=True, exist_ok=False)
    for side in ("original", "candidate"):
        copy_paths(root, request["scope"], stage_dir / side)
    copy_paths(root, contract["input_files"], stage_dir / "inputs")
    marker = secrets.token_hex(16)
    (stage_dir / MARKER).write_text(marker)
    frozen = {
        "request": {**request, "review_record_sha256": canonical_digest(record)},
        "contract": contract,
        "root": str(root),
        "stage_dir": str(stage_dir),
        "marker": marker,
        "source_digest": source,
        "original_files": scope_files(root, request["scope"]),
        "input_files": scope_files(root, contract["input_files"]),
        "run_spec_sha256": canonical_digest(run),
        "run": {
            "argv": run["argv"],
            "env": run.get("env"),
            "timeout": run.get("timeout", 5),
            "check_definition": freeze_checks(run["checks"], stage_dir / "checks"),
        },
    }
    (stage_dir / "frozen.json").write_text(json.dumps(frozen, indent=2, sort_keys=True))
    return emit({"status": "staged", "edit_here": str(stage_dir / "candidate")}, True)


# verify -----------------------------------------------------------------------


def command_check(check_argv, streams, timeout, base_env=None):
    """A check callable for run_fixture: the command passes when it exits 0."""

    def check(root, completed):
        if completed is None:
            return False
        for name in ("stdout", "stderr"):
            (streams / name).write_bytes(getattr(completed, name))
        (streams / "exit_code").write_text(str(completed.returncode))
        env = (
            dict(base_env)
            if base_env is not None
            else {
                "PATH": os.environ.get("PATH", os.defpath),
                "PYTHONHASHSEED": "0",
                "TZ": "UTC",
                "LC_ALL": "C",
                "PYTHONNOUSERSITE": "1",
            }
        )
        env["LC_REWRITE_STREAMS"] = str(streams)
        try:
            done = subprocess.run(
                check_argv,
                cwd=root,
                env=env,
                capture_output=True,
                check=False,
                timeout=timeout,
            )
        except (subprocess.TimeoutExpired, OSError):
            return False
        return done.returncode == 0

    return check


def check_files_changed(definition):
    """Rehash the frozen check copies and their sources after all runs."""
    copies = {p: sha256(p) if Path(p).is_file() else None for p in definition["files"]}
    sources = {
        p: sha256(p) if Path(p).is_file() else None for p in definition["sources"]
    }
    return copies != definition["files"] or sources != definition["sources"]


def gate_report(errors):
    failed = {GATE_OF.get(e, "2-execution") for e in errors}
    return {gate: ("fail" if gate in failed else "pass") for gate in GATES}


def verify(args):
    stage_dir = Path(args.stage_dir).resolve()
    try:
        frozen = load_stage(stage_dir)
    except (OSError, ValueError, KeyError) as error:
        return emit({"status": "blocked", "errors": [str(error)]}, False)
    spec = frozen["run"]
    errors = governance_errors(Path(frozen["root"]), frozen["request"])
    if (
        args.run
        and canonical_digest(read_packet(args.run)) != frozen["run_spec_sha256"]
    ):
        errors.append("run.json differs from the run spec frozen at stage")
    errors += stage_errors(stage_dir, frozen)
    if not errors and frozen["request"]["governance"] == "mx":
        errors.append(NO_COLLECTOR)
    if errors:
        return emit({"status": "blocked", "errors": errors}, False)
    definition = spec["check_definition"]
    with tempfile.TemporaryDirectory(prefix="lc-rewrite-streams-") as tmp:
        streams = Path(tmp)
        try:
            observations, errors = run_fixture(
                frozen["request"],
                frozen["contract"],
                stage_dir / "original",
                stage_dir / "candidate",
                stage_dir / "inputs",
                command_check(
                    definition["checks"]["independent-truth"],
                    streams,
                    spec["timeout"],
                    base_env=spec["env"],
                ),
                command_check(
                    definition["checks"]["public-behavior"],
                    streams,
                    spec["timeout"],
                    base_env=spec["env"],
                ),
                argv=spec["argv"],
                env=spec["env"],
                timeout=spec["timeout"],
                check_definition=definition,
            )
        except (ValueError, OSError, ComparisonError) as error:
            return emit({"status": "blocked", "reason": str(error)}, False)
    # A run may have rewritten a check by absolute path: no check result counts.
    if check_files_changed(definition):
        errors = sorted({*errors, "check definition changed during runs"})
    errors = sorted({*errors, *stage_errors(stage_dir, frozen)})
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


def apply_errors(root, stage_dir, frozen, evidence):
    """Recompute what can be recomputed; evidence.json is not authenticated."""
    request, contract, spec = frozen["request"], frozen["contract"], frozen["run"]
    obs = evidence.get("observations", {})
    original, candidate = stage_dir / "original", stage_dir / "candidate"
    errors = governance_errors(root, request)
    if request["governance"] == "mx":
        errors.append(NO_COLLECTOR)
    if evidence.get("status") != "pass" or evidence.get("errors"):
        errors.append("evidence did not pass all four gates")
    errors += [f"evidence: {e}" for e in verify_rewrite(request, contract, obs)]
    if str(root) != frozen["root"]:
        errors.append("checkout differs from the staged one")
    errors += stage_errors(stage_dir, frozen)
    recomputed = {
        "baseline_code_sha256": code_fingerprint(original),
        "candidate_code_sha256": code_fingerprint(candidate),
        "inputs_sha256": file_fingerprint(
            stage_dir / "inputs", contract["input_files"]
        ),
        "command_sha256": canonical_digest(spec["argv"]),
        "check_definition_sha256": canonical_digest(spec["check_definition"]),
        "changed_paths": changed(files(original), files(candidate)),
    }
    for key, value in recomputed.items():
        if obs.get(key) != value:
            errors.append(f"evidence {key} does not match the stage")
    paths = recomputed["changed_paths"]
    # within() also rejects absolute paths, "..", ".git" and control characters.
    if len(set(paths)) != len(paths) or not all(
        any(within(p, w) for w in request["write_scope"]) for p in paths
    ):
        errors.append("changed path unsafe or outside the write scope")
    if scope_files(root, request["scope"]) != frozen["original_files"]:
        errors.append(
            "checkout scope changed since stage; your edits are kept, stage again"
        )
    return errors, paths


def apply(args):
    root, stage_dir = Path(args.root).resolve(), Path(args.stage_dir).resolve()
    try:
        frozen = load_stage(stage_dir)
        evidence = json.loads((stage_dir / "evidence.json").read_text())
    except (OSError, ValueError, KeyError) as error:
        return emit(
            {"status": "blocked", "errors": [f"no usable stage: {error}"]}, False
        )
    errors, paths = apply_errors(root, stage_dir, frozen, evidence)
    if errors:
        return emit({"status": "blocked", "errors": sorted(set(errors))}, False)
    candidate = stage_dir / "candidate"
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
    return emit({"status": "applied", "paths": paths, "note": note}, True)


def discard(args):
    stage_dir = Path(args.stage_dir).resolve()
    try:
        load_stage(stage_dir)
    except (OSError, ValueError, KeyError):
        return emit({"status": "blocked", "reason": "not a rewrite stage dir"}, False)
    checks_dir = stage_dir / "checks"
    if checks_dir.exists():
        checks_dir.chmod(0o755)
        for dirpath, _, filenames in os.walk(checks_dir):
            Path(dirpath).chmod(0o755)
            for name in filenames:
                (Path(dirpath) / name).chmod(0o644)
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
    p = sub.add_parser("stage", help="freeze contract and run spec, copy the scope")
    for flag in ("--root", "--request", "--contract", "--run", "--record"):
        p.add_argument(flag, required=True)
    p.add_argument("--stage-dir", required=True)
    p = sub.add_parser("verify", help="run original twice, candidate by risk, gate")
    p.add_argument("--stage-dir", required=True)
    p.add_argument("--run", help="optional; refused unless equal to the frozen one")
    p = sub.add_parser("apply", help="write a passed candidate into the checkout")
    p.add_argument("--root", required=True)
    p.add_argument("--stage-dir", required=True)
    p = sub.add_parser("discard", help="delete the stage dir; checkout untouched")
    p.add_argument("--stage-dir", required=True)
    args = parser.parse_args(argv)
    action = {
        "digest": digest,
        "assess": assess,
        "stage": stage,
        "verify": verify,
        "apply": apply,
        "discard": discard,
    }
    return action[args.action](args)


if __name__ == "__main__":
    sys.exit(main())
