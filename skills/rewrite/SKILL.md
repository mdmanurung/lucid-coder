---
name: rewrite
description: >-
  Experimental, off unless asked by name. Strict rewrite of scoped analysis
  code for readability or maintainability with every output byte preserved:
  craft assessment first (no-change, insufficient-evidence or one candidate),
  a frozen output contract, the original run twice and the candidate once or
  twice in fresh copies, and four gates (raw output tree, actual execution,
  behaviour and write scope, independent scientific checks on both
  revisions). Fire ONLY when the user explicitly asks to rewrite, refactor or
  tidy named code with outputs unchanged ("/lucid-coder:rewrite", "refactor
  this script without changing its outputs", "tidy 02_fit.R, same results").
  Do NOT fire for new code, bug fixes, style review (use review), formatting
  alone, changes meant to alter results, or on your own initiative.
argument-hint: "<path ...> [why it is hard to read or change]"
---

# Strict rewrite with output preserved

**Experimental and off by default.** Start only on an explicit user request
for this skill or for a rewrite with outputs unchanged, or when a
mycelium-extra skill the user invoked delegates here. Never start it from a
review finding, a hook or your own judgement.

A request to rewrite is permission to assess one bounded change. It is not a
requirement to change code. This skill never grants approval, never commits,
never resets the checkout and never loops: one candidate per request.

The driver is `${CLAUDE_PLUGIN_ROOT}/skills/rewrite/scripts/rewrite.py`
(standard library, Python 3.11 or newer). Its JSON formats are in
`references/formats.md`. Every action prints JSON; exit 0 means pass,
`no-change` or `candidate`.
If CLAUDE_PLUGIN_ROOT is unset (e.g. in Antigravity), use the plugin root directory (two directories above this SKILL.md).

## Pick the mode first

- **Standalone** (no `.lucid-lab/gate.json` in the project): local
  evidence only. Say in the reply: "Standalone: local
  evidence, not an MX receipt." A call to a lucid-lab skill fails with
  `Unknown skill`; continue standalone and say so.
- **Unmigrated** (only the older `.mycelium-extra/gate.json`): the lucid-lab
  gate is off and writes no receipts, but `rewrite.py` still refuses a
  `standalone` request. Ask the user to run `ll migrate --repo <root>`, which
  turns the gate on (MX mode).
- **MX mode** (gate present; `stage` and `verify` refuse a `standalone`
  request there): only the user's typed approvals (`approve`,
  `approve plan <hash>`, `approve freeze <hash>`) authorise governed runs.
  Never type, paraphrase or pre-fill an approval. lucid-lab's user-only
  skills cannot be called from here; ask the user to run them.

## Flow

### 1. Craft assessment

Read the scoped code, its consumers and the house rules. Fill a review record
(`references/formats.md`): all five dimensions C1 to C5, each `finding`,
`no-issue`, `not-applicable` or `not-assessed` with a reason. A finding names
the reader task, the observed burden at `path:start-end`, the minimal change,
the expected benefit and the trade-offs. Then:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/skills/rewrite/scripts/rewrite.py" digest --root . --scope <paths>
python3 "${CLAUDE_PLUGIN_ROOT}/skills/rewrite/scripts/rewrite.py" assess --root . --scope <paths> --record <record.json>
```

`assess` logs each verdict (`~/.cache/lucid-coder/rewrite-assessments.jsonl`,
or `$LC_REWRITE_STATE`). `stage` needs a logged `candidate` verdict for the
same record and source; a logged `no-change` blocks staging that source, and
one logged after stage blocks verify and apply.
Only the user removes a log line to override it.

| `outcome` | Do |
|---|---|
| `no-change` | Stop. No edit, no stage dir, no receipt. Report the scope you read and what stays untested. |
| `insufficient-evidence` | Stop. Name the missing coverage (no oracle, a dimension not assessed, outputs you cannot list). Never call the code good. |
| `stale-review` | The code changed since the record. Reread and redo step 1 once. |
| `route-scientific-correction` | Stop. Report the defect as a separate scientific task (step 7). |
| `candidate` | Go on. |

### 2. Freeze the output contract

Before any edit, list from the code and its workflow every output the scope
produces, downstream stages and intermediates included: the output roots, each
required file, the input files and the stage names. Show the contract to the
user. Set `candidate_runs` to 2 when the code draws random numbers, runs in
parallel, uses a GPU or feeds a reported result, else 1; say which and why.
Name the independent truth check: a known answer or invariant set by the user,
a test already in the repo or a published value. It is never the current
output. With no such check, report `insufficient-evidence`; writing one is a
separate task the user approves. Checks live outside the write scope.

### 3. Stage copies; never a git worktree

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/skills/rewrite/scripts/rewrite.py" stage --root . \
  --request request.json --contract contract.json --run run.json \
  --record <record.json> --stage-dir <new dir>
```

`stage` refuses an existing folder. It freezes into `frozen.json`: the request
(with the record digest), the contract, the hashes of the scope and inputs,
and the run spec (argv, env, timeout, both checks). It copies each file a
check names into a read-only `checks/` folder and runs the checks from there.
A check naming a path inside the write scope is refused. It copies the scope
into `original/` and `candidate/`. Make the smallest change that delivers the finding, in
`candidate/` only. The user's checkout stays untouched, so their edits are
safe. Never use `git worktree`, `git stash`, `git reset` or `git checkout` to
stage: a script run from a git worktree of the project is not seen by the
lucid-lab gate (no deny, no receipt). In standalone mode put the stage
dir outside the checkout (the scratchpad). In MX mode put it inside a gated
path of the project checkout, so the gate sees each run.

### 4. Run and gate

The parent session runs this, on the project checkout. A subagent shares the
parent's grant and leaves receipts, but keep governed runs in the parent. A
read-only reviewer subagent stays read-only through its tool allowlist (no
Bash, Edit or Write), not through the gate.

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/skills/rewrite/scripts/rewrite.py" verify --stage-dir <dir>
```

`verify` uses only the frozen run spec; a `--run` file that differs is
refused. It first checks that `original/` and `inputs/` still match their
stage hashes. It runs the candidate first, then the original twice, each in a
fresh copy that is deleted after its checks. After all runs it rehashes the
check copies and their sources; any change fails gate 4. It passes only when all four gates pass:

1. **Output tree**: every run's output roots are byte-identical to the first
   original run, with the same paths, file types, modes and empty folders, and
   exactly the contract's files. No symlinks, no shared inodes.
2. **Execution**: two original runs and `candidate_runs` candidate runs, all
   exit 0 within the timeout, with the code, inputs, environment and argv they
   were frozen with.
3. **Behaviour and scope**: inputs unchanged, no write outside the output
   roots, the diff inside the write scope and as reported, and the
   public-behaviour check passes on every run.
4. **Science**: the independent truth check passes on every run of both
   revisions.

### 5. Pass: apply, do not commit

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/skills/rewrite/scripts/rewrite.py" apply --root . --stage-dir <dir>
```

`apply` does not trust `evidence.json`. It reruns the evidence checks on the
frozen request and contract, recomputes the changed paths and digests from
`original/` and `candidate/`, and refuses a path outside the write scope. It
writes only when the candidate, the staged original and the checkout's scope
are unchanged since verify and stage. If the user edited the scope in
the meantime, it refuses and keeps their edits. Show the diff and the gate
report; the user commits.

### 6. Fail or no gain: discard, do not retry

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/skills/rewrite/scripts/rewrite.py" discard --stage-dir <dir>
```

Report which gate failed and the `errors`. Do not edit the candidate to make a
gate pass, and never change expected outputs or checks to match it. If the
candidate no longer improves the reader task, discard and report `no-change`.
`discard` deletes only a folder `stage` made (its marker file and the path in
`frozen.json` must match); the checkout is untouched.

### 7. Known-wrong baseline

`status: blocked-known-wrong-baseline` means the original fails the truth
check. The rewrite stops, even if the outputs match byte for byte. Report it
as a separate scientific correction: to lucid-lab (`/lucid-lab:grill`
plans it; the user approves) or, standalone, to the user. Do not fix it under
a readability label. A new baseline comes after the approved correction.

## MX mode: what binds and what is missing

The user's approved plan must name each exact argv: the two original runs, the
candidate runs and both check commands, as validation bindings. A changed
script needs `freeze <hash>` and the user's `approve freeze <hash>`. Acceptance
needs each run's receipt line in `.lucid-lab/receipts.jsonl` with the
current approval instance and session (`evidence.py` rejects any run without
`receipt_ref` and a matching `approval_instance`). The collector that builds
these observations from receipts does not exist yet, and the local runner
refuses MX requests. So an MX-mode rewrite currently ends `blocked` at gate 2.
Say so; offer the standalone result only labelled "local evidence, not an MX
receipt".

## Limits to state in every report

- Not a sandbox. It cannot see a file written then deleted during a run,
  network use, reads of absolute paths into the checkout, or writes by
  absolute path outside the run copy. Writes to the check files are caught
  by the rehash; other such writes are not.
- `evidence.json` is not signed. `apply` recomputes the digests and paths,
  but it does not rerun the checks; their exit codes come from the file.
- Byte equality is not proof of scientific truth or of determinism; report the
  number of runs observed.
- Gzip, PDF or HDF5 outputs with embedded timestamps fail gate 1; that is a
  real difference, not a tolerance to relax.
