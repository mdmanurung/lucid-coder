# Handoff — lucid-coder 1.0: blockers merged, rc decisions next

**Written:** 2026-12-07 · **Merged:** PR #29 into `main` (rebase) · **Status:** blockers closed; version not bumped, no tag.

## Check first
Run `git log --oneline -8 origin/main` and `git status --short`. If either shows work this file does not mention, say so before anything else: State, Next action and Read first may be out of date, so re-check each against the code before acting on it.

## Goal
Release lucid-coder 1.0.0 (REVIEW-1.0.md section 6 exit criteria), then a software note.

## Next action
Take the 1.0.0-rc decisions in Open items, then bucket A in `TRIAGE-1.0.md`. PR #29 passed CI on 2026-12-07 (946 skill tests, full velocity suite included).

## State
- Commits: skillkit helpers; non-finite and label refusals; sc-de MAST gate; velocity; release files.
- Passed on the committed tree: 21 skill suites with no skips (velocity: 10-test subset), node 86 of 86. The intermediate commits were not tested one by one.
- NaN/Inf fuzz ran before the label fixes and was not rerun after them.
- Rerun needs R: put `.pixi/envs/dev/bin` on `PATH`. Scripts and logs: `../lucid-review-data/scratch/verify-20261207/`.
- Review findings: `FINDINGS.md` in that folder. Not fixed, not yet filed in `review-1.0/issues/`:
  - open scope question: composition and milo-da have no per-level donor floor (#28).
  - a literal string "nan" still counts as a donor.
  - `check_replication` still counts all levels for the pseudoreplication gate and the returned `n_donors`.
  - sc-de mast with a third contrast level ends in a plotting `KeyError`.
  - blank `--groupby` labels and gene ids (#14-16, #19-21), `NA` text read differently by Python and R (#1, #7, #9), unchecked `X_umap` (#13, #22, #23), mofa metadata (#10-12).
- Working notes stay untracked: `REVIEW-1.0.md`, `review-1.0/`, `BETTERCODE-PLAN.md`, `TRIAGE-1.0.md`, `data/`, `plans/`.
- Plugin cache is stale on this machine: reinstall after merge.

## Cleanup branch and simplification review (2026-12-07)
- Branch `chore/cleanup-lint-docs` (worktree `../wt-lc-cleanup`): lint fixes under `templates/ruff.toml`, a lint step in CI, nine stale doc statements and the skip baseline fixed. Local, not pushed.
- Not run: the new CI step on GitHub; the full velocity suite; `skills/trajectory` after its SKILL.md description changed.
- Comparison page: https://claude.ai/artifact/XQUFBLzd9PCrLanKKbBvdT. Prototypes, not applied: `../lucid-review-data/scratch/simplify-20261207/`.
- Verdicts: testkit worth planning; one-line argument rules in passing (velocity then reports a different error first when two arguments are wrong); dead code minor; one-call outputs drop. The argument-rules and dead-code prototypes both edit `gene_programs.py`.
- Ground-up plan review: `plans/GROUND_UP_REVIEW_20261207.md` in the main checkout (`plans/` is untracked).

## Locked decisions
- longitudinal, group-tests and sc-de lm drop rows with a blank subject or label and report the count; they do not refuse (user, 2026-12-07).
- A missing or blank donor, sample or design label refuses the run; donor gates and the 2-donor floor count only the two compared levels (user, 2026-12-07).
- Readability ranks above correctness for this plugin (user, 2026-11-01).
- Keep persona core + house tiers (5-1 blind, 2026-10-28).
- Rule caps: core.md 3327/3350, house.md 1153/1200, r.md 1487/1500; a new rule needs a cut.
- Do not bump to 1.0.0 or tag until the rc decisions and the CI run are in (review verdict, 2026-11-26).
- 2026-11-24 choices (user): learned rules in a second hook; trajectory takes `--root-cell` or `--root-rule`; velocity needs `--use-rep` and `--stability-threshold`; signature scoring uses binned nulls; mofa uses `--assoc-cols` plus `--donor-col`; settings exposed as arguments; longitudinal `--random` is required.
- BetterCode material: ideas only, no code copied; example-rnaseq has no licence.

## Dead ends — do not redo
- Gate-only comparison: baseline Opus passes every trap, so the arms do not separate (375 of 380 gated runs pass).
- `srun -t 90` on `short`: the limit is 60 min.
- Agent-launched background sruns: their logs stayed empty; run verification from the main thread.

## Suggested skills
- `atomic-commits` — split the blocker work into five commits once tests pass.
- `grilling` — the 1.0.0-rc decisions R1, R2, R6, R25 in `TRIAGE-1.0.md` bucket B.

## Read first
- `TRIAGE-1.0.md` — what is mechanical, what needs the user, the suggested order.
- `REVIEW-1.0.md:15-50` — verdict and blockers; section 3 holds the 32 decisions.
- `BETTERCODE-PLAN.md` sections 2-3 — 45 changes to adopt, plus D1 and D2.

## Open items
- 1.0.0-rc decisions R1 (MAST gate as built), R2 (cap question wording), R6 (donor floor 2), R25 (gmres or direct solver) — return after verification; lean (not a decision): confirm R1, R6; keep gmres.
- Task 07 MOCHA licence note, `eval/TASK-CATALOG.md:55` — before the tag; lean (not a decision): ask the MOCHA authors or drop the data.
- #3 second reader (`eval/results/second-reader.zip`), #4 fold learned rules — paper work; lean (not a decision): after 1.0.0.
- Bucket A in `TRIAGE-1.0.md` — after the blocker commit; lean (not a decision): batch by area, test each batch on SLURM.
