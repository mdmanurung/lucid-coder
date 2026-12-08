"""Structural review-record checks, not a quality judge or authorization gate.

This helper is an offline reference, not a new wire contract. The host must
independently observe the source revision, location and actual diff. It must
never infer scientific correctness or human benefit from this record alone.
"""

import re
from pathlib import PurePosixPath

DIMENSIONS = {"C1", "C2", "C3", "C4", "C5"}
STATUSES = {"finding", "no-issue", "not-applicable", "not-assessed"}


def text(value):
    return isinstance(value, str) and bool(value.strip())


def source_ok(location):
    if not isinstance(location, dict) or set(location) != {"path", "start", "end"}:
        return False
    p = location["path"]
    if (
        not text(p)
        or "\\" in p
        or ":" in p
        or any(x in ("", ".", "..") for x in p.split("/"))
    ):
        return False
    return (
        not PurePosixPath(p).is_absolute()
        and type(location["start"]) is int
        and type(location["end"]) is int
        and 1 <= location["start"] <= location["end"]
    )


def triage(record, *, observed_source_digest):
    """Return a conservative *review recommendation*, never permission to edit.

    Source_digest is compared to a separately observed digest; this does not
    authenticate the actual content of a model-written finding. Missing or
    unverified assessments never become 'no-change'. A known scientific
    problem takes precedence over craft. Uncertain findings remain blocked.
    """
    if set(record) != {"context", "source_digest", "scientific_status", "assessments"}:
        raise ValueError("unexpected or missing review field")
    if record["context"] not in {"analysis", "pipeline", "package", "mixed"}:
        raise ValueError("unknown context")
    if not isinstance(observed_source_digest, str) or not re.fullmatch(
        r"[a-f0-9]{64}", observed_source_digest
    ):
        raise ValueError("invalid observed digest")
    if record["source_digest"] != observed_source_digest:
        return "stale-review"
    if record["scientific_status"] not in {
        "known-defect",
        "unresolved",
        "no-known-defect",
    }:
        raise ValueError("unknown scientific status")
    if not isinstance(record["assessments"], list) or not record["assessments"]:
        raise ValueError("missing assessments")
    seen, findings = {}, 0
    incomplete = False
    for a in record["assessments"]:
        common = {"dimension", "status", "reason"}
        extra = {
            "location",
            "reader_task",
            "observed_burden",
            "minimal_change",
            "expected_benefit",
            "tradeoffs",
            "observation_status",
        }
        if (
            not isinstance(a, dict)
            or not common <= set(a)
            or a["dimension"] not in DIMENSIONS
            or a["status"] not in STATUSES
            or not text(a["reason"])
        ):
            raise ValueError("invalid assessment")
        dimension, status = a["dimension"], a["status"]
        if dimension in seen and (seen[dimension] != "finding" or status != "finding"):
            raise ValueError("contradictory or duplicate dimension assessment")
        seen[dimension] = status
        if a["status"] == "finding":
            if (
                set(a) != common | extra
                or not source_ok(a["location"])
                or not all(
                    text(a[k]) for k in extra - {"location", "observation_status"}
                )
                or a["observation_status"] not in {"observed", "hypothesis"}
            ):
                raise ValueError("finding lacks structured evidence or tradeoffs")
            findings += 1
            incomplete |= a["observation_status"] != "observed"
        else:
            if set(a) != common:
                raise ValueError("unexpected non-finding fields")
            incomplete |= a["status"] == "not-assessed"
    if findings > 10 or set(seen) != DIMENSIONS:
        raise ValueError("finding cap or missing dimension")
    if record["scientific_status"] == "known-defect":
        return "route-scientific-correction"
    if record["scientific_status"] == "unresolved" or incomplete:
        return "insufficient-evidence"
    if findings:
        return "propose-minimal-change"
    # All-not-applicable is not adequate evidence of good code.
    if all(a["status"] == "not-applicable" for a in record["assessments"]):
        return "insufficient-evidence"
    return "no-change"
