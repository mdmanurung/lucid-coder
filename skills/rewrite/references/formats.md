# rewrite: file formats

All four files are strict JSON: duplicate keys, `NaN` and files over 64 KiB
are rejected. Paths are root-relative POSIX paths without `..`, `.git`,
`.lucid-lab` or `.mycelium-extra` parts. The checks are `scripts/contracts.py`
(`request_errors`, `output_errors`) and `scripts/craft.py` (`triage`).

## Review record (`assess`)

```json
{
  "context": "analysis",
  "source_digest": "<64 hex from rewrite.py digest>",
  "scientific_status": "no-known-defect",
  "assessments": [
    {"dimension": "C1", "status": "no-issue", "reason": "unit, filter and contrast visible"},
    {"dimension": "C2", "status": "finding", "reason": "output folder named three times",
     "location": {"path": "code/main.py", "start": 4, "end": 6},
     "reader_task": "change the output folder",
     "observed_burden": "three literal paths to edit",
     "minimal_change": "one output variable",
     "expected_benefit": "one definition to change",
     "tradeoffs": "none beyond output bytes",
     "observation_status": "observed"},
    {"dimension": "C3", "status": "no-issue", "reason": "..."},
    {"dimension": "C4", "status": "not-applicable", "reason": "no abstraction proposed"},
    {"dimension": "C5", "status": "no-issue", "reason": "..."}
  ]
}
```

- `context`: `analysis`, `pipeline`, `package` or `mixed`.
- `scientific_status`: `no-known-defect`, `unresolved` or `known-defect`.
- C1 scientific transparency, C2 local comprehensibility, C3 change locality,
  C4 abstraction economy, C5 predictability. All five, each once; at most 10
  findings.
- A `hypothesis` finding, a `not-assessed` dimension or all
  `not-applicable` give `insufficient-evidence`.

`assess` prints and logs `outcome`, `source_digest` and `record_sha256`.

## Request (`stage`)

```json
{
  "version": 2, "request_id": "r1", "parent_id": null,
  "operation": "rewrite", "governance": "standalone",
  "scope": ["code"], "write_scope": ["code"],
  "output_policy": "strict-byte", "scientific_changes_allowed": false,
  "output_contract_sha256": "<canonical sha256 of contract.json>",
  "plan_hash": null, "session_id": "s1"
}
```

`governance` is `standalone` or `mx`; `mx` needs the MX `plan_hash`. A plan
hash is a reference, never a grant. Get the contract digest with
`python3 -c 'import json,sys; sys.path.insert(0, "<skill>/scripts"); from contracts import canonical_digest; print(canonical_digest(json.load(open("contract.json"))))'`.

## Output contract (`stage`)

```json
{
  "version": 2, "policy": "strict-byte",
  "roots": ["outputs"],
  "required_files": ["outputs/n.tsv", "outputs/total.tsv"],
  "input_files": ["inputs/counts.tsv"],
  "stages": ["aggregate"],
  "exclusions": [],
  "candidate_runs": 1
}
```

`exclusions` must stay empty. Roots must not overlap each other or the inputs;
every root holds at least one required file.

`stage` adds `review_record_sha256` to the frozen copy of the request.

## Run (`stage`, frozen for `verify`)

```json
{
  "argv": ["/abs/path/python3.11", "-B", "code/main.py"],
  "checks": {
    "independent-truth": ["/abs/path/python3.11", "/abs/path/checks/truth.py"],
    "public-behavior": ["/abs/path/python3.11", "/abs/path/checks/behavior.py"]
  },
  "timeout": 60,
  "env": {"PATH": "/usr/bin:/bin", "LC_ALL": "C", "TZ": "UTC"}
}
```

- `argv` runs with the run copy as working directory. No shell.
- Each check runs in the run copy after the run, with the same timeout; exit 0
  is a pass. Every absolute file a check names (after the interpreter) is
  copied read-only into `<stage>/checks/` and the check runs that copy. A
  path inside the write scope, relative or absolute, is refused. It gets
  `LC_REWRITE_STREAMS`, a folder holding the run's `stdout`, `stderr` and
  `exit_code`. The hashes of the copies and their sources are bound into
  the check digest and rechecked after all runs.
- `env` replaces the environment (default: `PATH` = `os.defpath`, fixed
  hash seed, `TZ=UTC`, `LC_ALL=C`). It and `timeout` are bound into the
  environment digest.
- Without both checks, `stage` reports `insufficient-evidence` and makes no
  stage dir.

## Evidence (`<stage>/evidence.json`)

`status` (`pass`, `blocked`, `blocked-known-wrong-baseline`), `gates`,
`errors`, `wrong_baseline_runs`, `changed_paths`, `runs`, `authority` and the
full `observations` that `scripts/evidence.py` checked.
