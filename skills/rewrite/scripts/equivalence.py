#!/usr/bin/env python3
"""Offline strict output-tree comparator; not an execution or approval service."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import sys
from pathlib import Path

CHUNK_BYTES = 1024 * 1024


class ComparisonError(ValueError):
    """The output tree cannot be compared safely under the strict policy."""


def digest_file(path: Path) -> tuple[int, str]:
    """Hash regular file bytes without loading the complete artifact into memory."""
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode):
        raise ComparisonError(f"not a regular file: {path.name}")
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        opened = os.fstat(stream.fileno())
        if (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino):
            raise ComparisonError(f"file replaced: {path.name}")
        for chunk in iter(lambda: stream.read(CHUNK_BYTES), b""):
            digest.update(chunk)
            size += len(chunk)
        after = os.fstat(stream.fileno())
    current = path.lstat()

    def identity(s):
        return (
            s.st_dev,
            s.st_ino,
            s.st_size,
            s.st_mtime_ns,
            s.st_ctime_ns,
            s.st_mode,
            s.st_nlink,
        )

    if (
        identity(before) != identity(after)
        or identity(after) != identity(current)
        or size != before.st_size
    ):
        raise ComparisonError(f"file changed during hashing: {path.name}")
    return size, digest.hexdigest()


def manifest(root: Path, *, allow_empty: bool = False) -> dict:
    """Capture all relative paths, directories and regular file hashes."""
    root = Path(root)
    if root.is_symlink() or not root.is_dir():
        raise ComparisonError("root must be an existing non-symlink directory")
    entries: list[dict] = []
    for directory, directories, files in os.walk(
        root, followlinks=False, onerror=lambda e: (_ for _ in ()).throw(e)
    ):
        directory = Path(directory)
        for name in sorted(directories + files):
            path = directory / name
            relative = path.relative_to(root).as_posix()
            mode = path.lstat().st_mode
            if stat.S_ISDIR(mode):
                entries.append(
                    {"path": relative, "type": "directory", "mode": stat.S_IMODE(mode)}
                )
            elif stat.S_ISREG(mode):
                size, digest = digest_file(path)
                entries.append(
                    {
                        "path": relative,
                        "type": "file",
                        "mode": stat.S_IMODE(mode),
                        "size": size,
                        "sha256": digest,
                    }
                )
            else:
                raise ComparisonError(f"symlink or special entry rejected: {relative}")
    entries.sort(key=lambda e: e["path"])
    if not allow_empty and not any(e["type"] == "file" for e in entries):
        raise ComparisonError("no output files; coverage cannot be established")
    return {
        "version": 2,
        "root_mode": stat.S_IMODE(root.lstat().st_mode),
        "entries": entries,
    }


def manifest_digest(value: dict) -> str:
    """Stable manifest hash; this does not canonicalize actual output bytes."""
    return hashlib.sha256(
        json.dumps(
            value, ensure_ascii=True, sort_keys=True, separators=(",", ":")
        ).encode()
    ).hexdigest()


def equal_bytes(left: Path, right: Path) -> bool:
    with left.open("rb") as a, right.open("rb") as b:
        while True:
            chunk_a, chunk_b = a.read(CHUNK_BYTES), b.read(CHUNK_BYTES)
            if chunk_a != chunk_b:
                return False
            if not chunk_a:
                return True


def compare(left: Path, right: Path, *, allow_empty: bool = False) -> dict:
    """Compare distinct isolated trees. Equal here is not a full refactor pass."""
    left, right = Path(left), Path(right)
    if left.is_symlink() or right.is_symlink():
        raise ComparisonError("symlink root rejected")
    left, right = left.resolve(strict=True), right.resolve(strict=True)
    if left == right or left in right.parents or right in left.parents:
        raise ComparisonError("comparison roots must be distinct and non-nested")
    baseline, candidate = (
        manifest(left, allow_empty=allow_empty),
        manifest(right, allow_empty=allow_empty),
    )

    # Reject shared inodes even when the shared file has a different name.
    # This is not a hostile-race defense; roots must remain isolated by caller.
    def file_inodes(root: Path, tree: dict) -> set[tuple[int, int]]:
        inodes = set()
        for entry in tree["entries"]:
            if entry["type"] == "file":
                file_stat = (root / entry["path"]).lstat()
                inodes.add((file_stat.st_dev, file_stat.st_ino))
        return inodes

    if file_inodes(left, baseline) & file_inodes(right, candidate):
        raise ComparisonError("shared file inode across roots")
    a = {entry["path"]: entry for entry in baseline["entries"]}
    b = {entry["path"]: entry for entry in candidate["entries"]}
    missing = sorted(a.keys() - b.keys())
    added = sorted(b.keys() - a.keys())
    changed, equal_files = (
        (["."] if baseline["root_mode"] != candidate["root_mode"] else []),
        0,
    )
    for name in sorted(a.keys() & b.keys()):
        if a[name] != b[name]:
            changed.append(name)
        elif a[name]["type"] == "file":
            # Direct byte comparison, not hash equality alone.
            if os.path.samefile(left / name, right / name):
                raise ComparisonError(f"shared file inode across roots: {name}")
            if equal_bytes(left / name, right / name):
                equal_files += 1
            else:
                changed.append(name)
    if baseline != manifest(left, allow_empty=allow_empty) or candidate != manifest(
        right, allow_empty=allow_empty
    ):
        raise ComparisonError("tree changed during comparison")
    return {
        "version": 2,
        "status": "equal" if not (missing or added or changed) else "different",
        "policy": "strict-byte",
        "scope": "offline tree comparison only; execution and coverage not verified",
        "baseline_manifest_sha256": manifest_digest(baseline),
        "candidate_manifest_sha256": manifest_digest(candidate),
        "identical_files": equal_files,
        "missing_paths": missing,
        "added_paths": added,
        "changed_paths": changed,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    capture = sub.add_parser("capture", help="Print complete manifest to stdout")
    capture.add_argument("root", type=Path)
    check = sub.add_parser("compare", help="Compare two existing isolated directories")
    check.add_argument("baseline", type=Path)
    check.add_argument("candidate", type=Path)
    args = parser.parse_args(argv)
    try:
        result = (
            manifest(args.root)
            if args.action == "capture"
            else compare(args.baseline, args.candidate)
        )
    except (OSError, ComparisonError) as error:
        print(json.dumps({"status": "blocked", "reason": str(error)}))
        return 2
    print(json.dumps(result, indent=2, ensure_ascii=True, sort_keys=True))
    return 1 if result.get("status") == "different" else 0


if __name__ == "__main__":
    sys.exit(main())
