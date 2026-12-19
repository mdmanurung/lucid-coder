"""Small semantic boundary validators. No authorization or host discovery here."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import PurePosixPath

HEX = re.compile(r"[0-9a-f]{64}\Z")
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\Z")
MAX_BYTES = 64 * 1024


def canonical_digest(obj):
    return hashlib.sha256(
        json.dumps(
            obj,
            sort_keys=True,
            ensure_ascii=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode()
    ).hexdigest()


def load_packet(raw: bytes):
    def pairs(items):
        result = {}
        for k, v in items:
            if k in result:
                raise ValueError(f"duplicate JSON key: {k}")
            result[k] = v
        return result

    # NaN, Infinity and -Infinity are not JSON: refuse them.
    def reject_constant(name):
        raise ValueError(name)

    if len(raw) > MAX_BYTES:
        raise ValueError("packet too large")
    obj = json.loads(
        raw.decode("utf-8"),
        object_pairs_hook=pairs,
        parse_constant=reject_constant,
    )
    if not isinstance(obj, dict):
        raise ValueError("packet must be an object")
    return obj


def path_ok(s):
    return (
        isinstance(s, str)
        and 0 < len(s) <= 512
        and not any(ord(c) < 32 or ord(c) == 127 for c in s)
        and not any(c in s for c in ("\\", ":", "$", "~"))
        and not any(
            x in ("", ".", "..", ".git", ".lucid-lab", ".mycelium-extra")
            for x in s.split("/")
        )
    )


def within(child, root):
    return (
        path_ok(child)
        and path_ok(root)
        and (
            PurePosixPath(child) == PurePosixPath(root)
            or PurePosixPath(root) in PurePosixPath(child).parents
        )
    )


def unique_paths(values, *, nonempty=False):
    return (
        isinstance(values, list)
        and (bool(values) or not nonempty)
        and len(values) <= 1000
        and all(path_ok(x) for x in values)
        and len(values) == len(set(values))
    )


def digest_ok(s):
    return isinstance(s, str) and bool(HEX.fullmatch(s))


def request_errors(req):
    """Semantic checks after schema validation; safe for malformed dictionaries."""
    errors = []
    if req.get("version") != 2 or req.get("operation") not in (
        "author",
        "review",
        "rewrite",
    ):
        errors.append("unsupported version/operation")
    rid = req.get("request_id")
    if not isinstance(rid, str) or not ID.fullmatch(rid) or rid == req.get("parent_id"):
        errors.append("invalid request/parent id")
    scope, writes = req.get("scope"), req.get("write_scope")
    if not unique_paths(scope, nonempty=True) or not unique_paths(writes):
        errors.append("invalid scope")
    elif any(not any(within(p, s) for s in scope) for p in writes):
        errors.append("write scope outside read scope")
    if req.get("operation") == "review" and writes != []:
        errors.append("review must be read only")
    if req.get("operation") == "rewrite":
        if (
            not writes
            or req.get("output_policy") != "strict-byte"
            or req.get("scientific_changes_allowed") is not False
        ):
            errors.append("strict rewrite contract missing")
        if not digest_ok(req.get("output_contract_sha256")):
            errors.append("frozen output contract missing")
    if req.get("governance") == "mx" and req.get("operation") != "review":
        p = req.get("plan_hash")
        if not isinstance(p, str) or not re.fullmatch(r"[0-9a-f]{8,64}", p):
            errors.append("MX plan reference missing")
    if req.get("governance") not in ("mx", "standalone"):
        errors.append("unknown governance")
    return errors


def output_errors(contract):
    errors = []
    roots, paths = contract.get("roots"), contract.get("required_files")
    if contract.get("version") != 2 or contract.get("policy") != "strict-byte":
        errors.append("strict output policy required")
    if not unique_paths(roots, nonempty=True) or not unique_paths(paths, nonempty=True):
        return errors + ["invalid roots/required files"]
    if any(within(a, b) for a in roots for b in roots if a != b):
        errors.append("overlapping roots")
    if any(not any(p != r and within(p, r) for r in roots) for p in paths):
        errors.append("required file outside output roots")
    if any(not any(p != r and within(p, r) for p in paths) for r in roots):
        errors.append("root with no required file")
    if contract.get("exclusions") != []:
        errors.append("strict contract cannot exclude required artifacts")
    if not unique_paths(contract.get("input_files"), nonempty=True):
        errors.append("invalid input list")
    elif any(
        within(p, r) or within(r, p) for p in contract["input_files"] for r in roots
    ):
        errors.append("input/output overlap")
    if (
        not isinstance(contract.get("candidate_runs"), int)
        or isinstance(contract.get("candidate_runs"), bool)
        or contract["candidate_runs"] not in (1, 2)
    ):
        errors.append("candidate run count must be 1 or 2")
    if (
        not isinstance(contract.get("stages"), list)
        or not contract["stages"]
        or not all(isinstance(s, str) and s.strip() for s in contract["stages"])
    ):
        errors.append("stage closure not declared")
    return errors


def context_errors(packet):
    errors = []
    if packet.get("status") not in ("complete", "partial", "blocked"):
        errors.append("invalid context status")
    for item in packet.get("items", []):
        src = item.get("source", {})
        a, b = src.get("line_start"), src.get("line_end")
        if (
            not path_ok(src.get("path"))
            or not isinstance(a, int)
            or not isinstance(b, int)
            or a < 1
            or b < a
            or not digest_ok(src.get("sha256"))
        ):
            errors.append("invalid source span")
        if item.get("authority") == "binding" and (
            item.get("status") not in ("approved", "confirmed")
            or not item.get("applicability")
        ):
            errors.append("unsupported binding decision")
        if (
            packet.get("status") == "complete"
            and item.get("status") in ("contested", "unknown")
            and item.get("consequential")
        ):
            errors.append("consequential unresolved context")
    return errors
