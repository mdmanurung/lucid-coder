# Changelog

Versions follow the `version` field in `package.json` and `.claude-plugin/plugin.json`.
Dated entries record what changed on `main` between versions.

## Unreleased

### 2026-11-26: 1.0 release blockers
- pseudobulk-de and every skill that calls `check_replication` stop under 2 donors, and pseudobulk-de stops under 2 donors in either compared contrast level.
- sc-de `--mode mast` stops on a contrast that does not vary within donors (cells of the two compared levels) unless the formula has `(1|donor)` or `--cell-level-p accept` is passed; the choice is written to `result.json` and the report.
- velocity: a fate-probability solver error gives a fixed `ERROR:` and exit 2, and no partial outdir is left.
- A missing or blank donor, sample or design label stops pseudobulk-de, sc-de `--mode mast`, composition, milo-da, variance-partition, sc-qc, signature-scoring and ccc `--sample`, instead of forming a group of its own.
- Pipeline skills reject Inf, and NaN where NaN is not a supported missing value.
- Added `CITATION.cff` and this changelog.

### 2026-11-24: evaluation fixes (PR #28)
- Learned rules load in their own SessionStart and SubagentStart hook with a 9,000-character budget.
- Every result-changing setting of the pipeline skills is a required argument; fixed package defaults are listed per skill.
- CI runs the pipeline skill suites in the pixi `dev` env.
- Eval gates 03 and 05 test results; arm order is seeded and interleaved.

## 0.5.0
- Earlier history: see `ROADMAP.md` and `git log`.
