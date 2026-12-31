# Handoff — lucid-coder 1.0.0-rc.1 release candidate finalized

**Written:** 2026-12-31 · **Branch:** `main` (`1.0.0-rc.1` + standard-plots utility at `74b658b`) · **Status:** `1.0.0-rc.1` finalized and standard-plots registry + gap-proof CLI (`scripts/standard-plots.js`, `skills/figure-style/references/standard-plots.yaml`, wired into `figure-style`/`lucid-coder`/`review`) merged into `main` and reinstalled in Antigravity; ready for `1.0.0` bump and `v1.0.0` tag after RC soak.

## Acumen optimisation, in progress (2026-12-19)
- Full session handoff: `plans/handoff-acumen-skill-optimisation-2026-12-19.md`.
- STOPPED: SLURM array 26353351 ended with no fit complete; Codex usage limit until 2026-12-23 15:03. 1 replicate, max 3 epochs. Logs in `bench/opt/_check/acumen_fit_26353351_*.out`.
- Next: user picks Claude-only now or all six models after the reset; then resubmit; then port gains into `skills/` on a branch, following the port-back rules in `bench/opt/REVIEW.md`.
- Resume a stopped project: `cd bench/opt/_check && env -u SLURM_JOB_ID sbatch fit.sbatch ../<skill> --max-epochs 3 --replicates 1` (completed runs are skipped).
- Trial on `group-tests` (2 models): 3/4 with and without the skill; agents loaded it in 1-2 of 4 runs.
- Do not run plain `srun` from a session inside job 26341729.

## Check first
Run `git log --oneline -8 origin/main` and `git status --short`. If either shows work this file does not mention, say so before anything else.

## Goal
Release lucid-coder 1.0.0 (REVIEW-1.0.md section 6 exit criteria), then a software note.

## Next action
Confirm CI (`test`, `skills`, and `docs` workflows) on `v1.0.0-rc.1`, then decide when to bump `1.0.0-rc.1` to `1.0.0` and tag `v1.0.0`. Reinstall locally in Claude Code / Antigravity after pulling.

## State
- The branch holds the review fixes for TRIAGE bucket A and D, the maintainer harness, a refactor pass, a fresh-context review with its fixes, scanpy marker dot plots, and `vnext/integration` (added at the user's request, 2026-12-08). `CHANGELOG.md` lists the behaviour changes.
- Tests ran on SLURM on the branch head and in CI on `fac438f`; intermediate commits were not tested one by one. CI found a numba thread-count clash that only shows when all skills run in one pytest process; `skills/conftest.py` now fixes it.
- `improve/six-items` routing cases (`49e54e4`) and `harmonize-2026-12-19` (`fcbfa21`, `lucid-lab` rename and `outputs/.layout` step-folder rules) are merged into `main`.
- The testkit refactor (one shared `testkit.py` for the skill test suites) merged into `main` on 2026-12-10 at `1215f6c`, after all 23 suites (1,333 tests) passed; it adds one test to each suite. Two conflicts were resolved; the merge also dropped an `import re` that a newer test needed, now restored.
- Fuzz scripts and test logs: `../lucid-review-data/scratch/rc-20261208/`.
- Working notes archived out of the checkout to `../lucid-review-data/working-notes-20261219/` (`REVIEW-1.0.md`, `review-1.0/`, `BETTERCODE-PLAN.md`, `TRIAGE-1.0.md`, `data/`, `plans/`).
- The `package-loop` is done: all 21 skills have divider comments in `analyse()` (comments only, same syntax tree, demo outputs identical, you accepted each as better). The `exp/*` branches and the event log copy (`../lucid-review-data/scratch/rc-20261208/loop-tree-backup/`) stay for the record.
- Rerun needs R: put the main checkout's `.pixi/envs/dev/bin` on `PATH`.

## Locked decisions
- longitudinal, group-tests and sc-de lm drop rows with a blank subject or label and report the count; they do not refuse (user, 2026-12-07).
- A missing or blank donor, sample or design label refuses the run; donor gates and the 2-donor floor count only the two compared levels (user, 2026-12-07).
- Readability ranks above correctness for this plugin (user, 2026-11-01).
- Keep persona core + house tiers (5-1 blind, 2026-10-28).
- Rule caps: core.md 3444/3450, house.md 1240/1250, r.md 1487/1500; a new rule needs a cut.
- Do not bump to 1.0.0 or tag until the rc decisions and the CI run are in (review verdict, 2026-11-26).
- 2026-11-24 choices (user): learned rules in a second hook; trajectory takes `--root-cell` or `--root-rule`; velocity needs `--use-rep` and `--stability-threshold`; signature scoring uses binned nulls; mofa uses `--assoc-cols` plus `--donor-col`; settings exposed as arguments; longitudinal `--random` is required.
- BetterCode material: ideas only, no code copied; example-rnaseq has no licence.

## Dead ends — do not redo
- Gate-only comparison: baseline Opus passes every trap, so the arms do not separate (375 of 380 gated runs pass).
- `srun -t 90` on `short`: the limit is 60 min.
- Agent-launched background sruns: their logs stayed empty; run verification from the main thread.

## Read first
- `CHANGELOG.md`, `1.0.0-rc.1`.
- `../lucid-review-data/working-notes-20261219/TRIAGE-1.0.md` bucket B and C; `REVIEW-1.0.md` section 3.

## Open items
- Resolved in `1.0.0-rc.1` (2026-12-18 to 2026-12-19): R1 (MAST donor gate confirmed), R2 (`--n-cells-per-donor` cell-cap warning added), R6 (2-donor floor confirmed), R25 (`velocity` `gmres` default confirmed), Task 07 MOCHA GPL-3.0 / repo MIT licence notes settled, `lucid-lab` rename harmonized, Prettier formatting gate added.
- N1: should composition and milo-da refuse a compared level with one donor (issue 63)?
- N2: pseudobulk-de fits uncompared contrast levels; keep them in the donor gate and `n_donors` (issue 65)? DESeq2 and PyDESeq2 fit every sample given.
- N3: cells with no `--groupby` label are counted only; refuse or exclude them (issue 67)?
- N4: should group-tests read `NA` as missing, as the R skills do?
- N5: past 23 levels sc-embed repeats colours with a warning; sc-annotate, trajectory and velocity still fail there, as before this branch. Which behaviour for all?
- N6: should clipped figure text fail the run instead of warning?
- N7: add `coverage` and `hypothesis` to the dev env (BC42, BC43)?
- N8: checksum `report.md` and `result.json`, and make `commands.sh` paths relative (issue 35)?
- N9: cap long data labels in summaries (issue 52)?
- N10: sc-de mast runs with one donor and says so; refuse instead?
- N11: sc-normalize sparse path moved unchecked log1p diagnostics by up to 3.5e-5; accept?
- N12: lucid-coder x lucid-lab: read repo conventions through `lucid-lab:core` (`migrate`) or keep copying them (`keep`)?
- N13: issue 36's acceptance step, three nested headless sessions, is not run: they cost money. Run them?
- N14: issue 37 also asks for a visible line when the core text did not load. A killed hook cannot print; a second hook could report it. Build that?
- Remaining pre-1.0.0 / paper work: `#3` second reader, `#4` fold learned rules, and CI `1.0.0-rc.1` green check before tagging `v1.0.0`.
