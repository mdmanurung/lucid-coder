"""Executable proof of local evidence collection on trusted synthetic fixtures.

Not a security sandbox, MX gate adapter, or arbitrary-command service. Never run
untrusted code, clinical data or production workflows with this demonstrator.
"""

from __future__ import annotations

import inspect
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from contracts import canonical_digest, output_errors, request_errors
from equivalence import compare, manifest, manifest_digest
from evidence import verify_rewrite


def files(root):
    return {e["path"]: e for e in manifest(root, allow_empty=True)["entries"]}


def changed(a, b):
    return sorted(p for p in set(a) | set(b) if a.get(p) != b.get(p))


def file_fingerprint(root, names):
    entries = files(root)
    selected = [entries.get(p) for p in sorted(names)]
    if any(e is None or e["type"] != "file" for e in selected):
        raise ValueError("missing or nonregular input")
    return canonical_digest(selected)


def code_fingerprint(root):
    return manifest_digest(manifest(root))


def run_fixture(
    request,
    contract,
    original,
    candidate,
    inputs,
    truth,
    behavior,
    *,
    reported_paths=None,
    argv=None,
    env=None,
    timeout=5,
    check_definition=None,
):
    """Collect actual executions in fresh directories, return evidence and errors.

    Source trees must contain only trusted fixture code; check callables are owned
    by the test author. All state is temporary. No receipt is forged or implied.

    LC port: `argv`, `env`, `timeout` and `check_definition` default to the
    bundle values. A caller that passes them (rewrite.py) gets the same gates;
    all four are bound into the environment, command and check digests.
    """
    if request.get("governance") != "standalone":
        raise ValueError("demo cannot authorize MX execution")
    errors = request_errors(request) + output_errors(contract)
    if errors or request["output_contract_sha256"] != canonical_digest(contract):
        raise ValueError("invalid fixture contract: " + "; ".join(errors))
    original, candidate, inputs = map(Path, (original, candidate, inputs))
    observed_paths = changed(files(original), files(candidate))
    # Use one fixed command and actual interpreter; no shell or packet-supplied argv.
    argv = [sys.executable, "-B", "code/main.py"] if argv is None else list(argv)
    env = (
        {
            "PATH": os.defpath,
            "PYTHONHASHSEED": "0",
            "TZ": "UTC",
            "LC_ALL": "C",
            "PYTHONNOUSERSITE": "1",
        }
        if env is None
        else dict(env)
    )
    env_digest = canonical_digest(
        {
            "env": env,
            "python": sys.version,
            "platform": sys.platform,
            "timeout": timeout,
        }
    )
    code_a, code_b = code_fingerprint(original), code_fingerprint(candidate)
    input_digest = file_fingerprint(inputs, contract["input_files"])
    # Synthetic oracle identity from external check definitions; no
    # source-derived expected values.
    check_digest = canonical_digest(
        [inspect.getsource(truth), inspect.getsource(behavior)]
        if check_definition is None
        else check_definition
    )
    obs = dict(
        request_sha256=canonical_digest(request),
        contract_sha256=canonical_digest(contract),
        changed_paths=observed_paths,
        reported_changed_paths=observed_paths
        if reported_paths is None
        else reported_paths,
        baseline_code_sha256=code_a,
        candidate_code_sha256=code_b,
        inputs_sha256=input_digest,
        environment_sha256=env_digest,
        command_sha256=canonical_digest(argv),
        check_definition_sha256=check_digest,
        baseline_runs=[],
        candidate_runs=[],
        comparisons=[],
        checks=[],
    )
    # LC port: candidate runs go first and every run root is deleted after its
    # checks, so a candidate cannot copy original outputs from a sibling run
    # root (the bundle order allowed `../baseline-1/outputs`). Run roots and
    # artifact copies get random names in two separate temporary folders.
    # Not a sandbox: an absolute path into the checkout stays readable.
    with (
        tempfile.TemporaryDirectory(prefix="lc-fixtures-") as tmp,
        tempfile.TemporaryDirectory() as vault,
    ):
        scratch = Path(tmp)
        roots = {}
        for kind, source, n in [
            ("candidate", candidate, contract["candidate_runs"]),
            ("baseline", original, 2),
        ]:
            for i in range(n):
                rid = f"{kind}-{i + 1}"
                root = Path(tempfile.mkdtemp(dir=scratch)) / "run"
                shutil.copytree(source, root)
                for name in contract["input_files"]:
                    dest = root / name
                    if dest.exists():
                        raise ValueError("input collides with source")
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(inputs / name, dest)
                before = files(root)
                if any(
                    any(p == r or p.startswith(r + "/") for r in contract["roots"])
                    for p in before
                ):
                    raise ValueError("preexisting output root")
                try:
                    completed = subprocess.run(
                        argv,
                        cwd=root,
                        env=env,
                        capture_output=True,
                        timeout=timeout,
                        check=False,
                    )
                    exit_code, timed_out = completed.returncode, False
                except subprocess.TimeoutExpired:
                    exit_code, timed_out = -1, True
                after = files(root)
                outside = [
                    p
                    for p in changed(before, after)
                    if not any(
                        p == r or p.startswith(r + "/") for r in contract["roots"]
                    )
                ]
                outputs = [
                    p
                    for p, e in after.items()
                    if e["type"] == "file"
                    and any(p.startswith(r + "/") for r in contract["roots"])
                ]
                # Store isolated copies of output trees outside run root; not
                # shared with other runs.
                artifact = Path(tempfile.mkdtemp(dir=vault))
                for name in contract["roots"]:
                    if (root / name).is_dir():
                        (artifact / name).parent.mkdir(parents=True, exist_ok=True)
                        shutil.copytree(root / name, artifact / name)
                roots[rid] = artifact
                try:
                    after_inputs = file_fingerprint(root, contract["input_files"])
                except ValueError:
                    after_inputs = None
                obs[kind + "_runs"].append(
                    dict(
                        run_id=rid,
                        exit_code=exit_code,
                        timed_out=timed_out,
                        code_sha256=code_fingerprint(source),
                        environment_sha256=env_digest,
                        command_sha256=canonical_digest(argv),
                        inputs_before_sha256=input_digest,
                        inputs_after_sha256=after_inputs,
                        workspace_writes_outside_outputs=outside,
                        output_files=sorted(outputs),
                        manifest_sha256=manifest_digest(
                            manifest(artifact, allow_empty=True)
                        ),
                    )
                )
                for check_kind, check in [
                    ("independent-truth", truth),
                    ("public-behavior", behavior),
                ]:
                    try:
                        ok = check(root, completed if not timed_out else None) is True
                    except Exception:
                        ok = False
                    obs["checks"].append(
                        dict(
                            run_id=rid,
                            kind=check_kind,
                            exit_code=0 if ok else 1,
                            definition_sha256=check_digest,
                            evidence_sha256=canonical_digest(
                                {"run": rid, "kind": check_kind, "passed": ok}
                            ),
                        )
                    )
                shutil.rmtree(root.parent)
        for rid, artifact in roots.items():
            if rid == "baseline-1":
                continue
            result = compare(roots["baseline-1"], artifact, allow_empty=True)
            obs["comparisons"].append(
                dict(
                    left="baseline-1",
                    right=rid,
                    files_compared=result["identical_files"],
                    **{
                        k: result[k]
                        for k in (
                            "status",
                            "missing_paths",
                            "added_paths",
                            "changed_paths",
                        )
                    },
                )
            )
    obs["current_candidate_code_sha256"] = code_fingerprint(candidate)
    return obs, verify_rewrite(request, contract, obs)
