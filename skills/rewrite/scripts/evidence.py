"""Check typed observations supplied by a trusted collector, never agent booleans.

This is semantic validation, not a signature, approval or sandbox. A real host
adapter must construct observations from receipts, immutable snapshots and checks.
"""

from contracts import (
    canonical_digest,
    digest_ok,
    output_errors,
    request_errors,
    unique_paths,
    within,
)


def verify_rewrite(request, contract, observations):
    errors = request_errors(request) + output_errors(contract)
    if request.get("operation") != "rewrite":
        errors.append("not a rewrite")
    if request.get("output_contract_sha256") != canonical_digest(contract):
        errors.append("output contract digest mismatch")
    if observations.get("request_sha256") != canonical_digest(request):
        errors.append("stale request observation")
    if observations.get("contract_sha256") != canonical_digest(contract):
        errors.append("stale coverage observation")
    changed = observations.get("changed_paths")
    if not unique_paths(changed):
        errors.append("missing actual changed paths")
    elif any(
        not any(within(p, w) for w in request.get("write_scope", [])) for p in changed
    ):
        errors.append("actual change outside write scope")
    if observations.get("reported_changed_paths") != changed:
        errors.append("reported change list differs from actual diff")
    if request.get("governance") == "mx":
        # Host-only data. A plan hash is not an approval.
        approval = observations.get("approval", {})
        if (
            approval.get("plan_hash") != request.get("plan_hash")
            or not approval.get("instance_id")
            or approval.get("session_id") != request.get("session_id")
            or approval.get("status") != "current"
        ):
            errors.append("missing/current approval binding")
    baseline = observations.get("baseline_runs", [])
    candidate = observations.get("candidate_runs", [])
    runs = baseline + candidate
    ids = [r.get("run_id") for r in runs]
    if (
        len(baseline) < 2
        or len(candidate) < contract.get("candidate_runs", 2)
        or any(not x for x in ids)
        or len(set(ids)) != len(ids)
    ):
        errors.append("insufficient distinct executions")
    for field in (
        "baseline_code_sha256",
        "candidate_code_sha256",
        "inputs_sha256",
        "environment_sha256",
        "command_sha256",
        "check_definition_sha256",
    ):
        if not digest_ok(observations.get(field)):
            errors.append("missing fingerprint: " + field)
    for kind, group in (("baseline", baseline), ("candidate", candidate)):
        for run in group:
            if run.get("exit_code") != 0 or run.get("timed_out") is not False:
                errors.append("failed execution: " + str(run.get("run_id")))
            if run.get("code_sha256") != observations.get(kind + "_code_sha256"):
                errors.append("wrong executed code")
            for k in ("environment_sha256", "command_sha256"):
                if run.get(k) != observations.get(k):
                    errors.append("execution environment/command mismatch: " + k)
            inputs = observations.get("inputs_sha256")
            if (
                run.get("inputs_before_sha256") != inputs
                or run.get("inputs_after_sha256") != inputs
            ):
                errors.append("inputs changed")
            if run.get("workspace_writes_outside_outputs") != []:
                errors.append("unexpected workspace writes")
            if run.get("output_files") != sorted(contract.get("required_files", [])):
                errors.append("incomplete or unexpected output coverage")
            if not digest_ok(run.get("manifest_sha256")):
                errors.append("missing output manifest")
            if request.get("governance") == "mx" and (
                not run.get("receipt_ref")
                or run.get("approval_instance")
                != observations.get("approval", {}).get("instance_id")
            ):
                errors.append("missing run receipt binding")
    if len({r.get("manifest_sha256") for r in runs}) != 1:
        errors.append("output manifests differ")
    # Direct comparison of baseline 1 with all other runs; no claimed counters.
    expected_pairs = {(ids[0], x) for x in ids[1:]} if ids else set()
    comparisons = observations.get("comparisons", [])
    actual_pairs = [(c.get("left"), c.get("right")) for c in comparisons]
    if set(actual_pairs) != expected_pairs or len(actual_pairs) != len(expected_pairs):
        errors.append("comparison coverage incomplete")
    for comparison in comparisons:
        if comparison.get("status") != "equal" or any(
            comparison.get(k) != []
            for k in ("missing_paths", "added_paths", "changed_paths")
        ):
            errors.append("direct comparison failed")
        if comparison.get("files_compared") != len(contract.get("required_files", [])):
            errors.append("wrong compared-file count")
    # All required scientific and behavioral checks must pass on both revisions.
    checks = observations.get("checks", [])
    required = {
        (r, kind) for r in ids for kind in ("independent-truth", "public-behavior")
    }
    actual = [(c.get("run_id"), c.get("kind")) for c in checks]
    if set(actual) != required or len(actual) != len(required):
        errors.append("scientific/behavior checks missing")
    if any(
        c.get("exit_code") != 0
        or c.get("definition_sha256") != observations.get("check_definition_sha256")
        or not digest_ok(c.get("evidence_sha256"))
        for c in checks
    ):
        errors.append("scientific/behavior check failed or stale")
    # Detect a changed candidate after observation. Real host obtains fresh fingerprint.
    if observations.get("current_candidate_code_sha256") != observations.get(
        "candidate_code_sha256"
    ):
        errors.append("candidate changed after verification")
    return sorted(set(errors))
