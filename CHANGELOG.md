# Changelog

Versions follow the `version` field in `package.json` and `.claude-plugin/plugin.json`.
Dated entries record what changed on `main` between versions.

## 1.0.0-rc.1 (2026-12-19)

### 2026-12-19: lucid-lab harmonization and Prettier formatting

- Harmonized integration with `lucid-lab` (renamed from `mycelium-extra`): added the `outputs/.layout` step-folder and `NN_show` figure-script exception to `rules/core.md` and `rules/house.md`; updated `scripts/contract.js mycelium` to emit `lucid-lab.data_contract.v1`; updated `rewrite`, `review`, `align`, `lucid-coder`, and `contracts.md` to check `.lucid-lab/gate.json` and prompt `ll migrate --repo` on unmigrated `.mycelium-extra/gate.json` checkouts.
- Installed Prettier (`3.10.3`) with `.prettierrc.json` and `.prettierignore` (`npm run format`, `npm run format:check`), formatted repository JS, JSON, and workflow YAML files, and added `npm run format:check` to GitHub Actions CI.
- Hardened `scripts/stage-agy.js` to exclude `.pixi` and `node_modules` directories if present in subdirectories.

### 2026-12-18: Antigravity support, contract compiler, figure parity and handoff fixes

Plugin and Antigravity:
- Added native Antigravity plugin support: `hooks/agy.js` (`SessionStart` / `PreInvocation` protojson) and `scripts/stage-agy.js` (`npm run stage:agy`) staging `hooks/rules/*.md` and `hooks/provenance.json`, plus `.github/workflows/release-agy.yml`.
- Added `scripts/rules.js import [<file> | --from-claude] [--dry-run] [--json]`, richer `/lucid-coder status` output, workspace-aware `file-glob` learned-rule filtering, and Antigravity `transcript.jsonl` edit-turn nudge detection.
- Added plugin icons (`assets/logo.svg` for Antigravity, `.claude-plugin/icon.png` for Claude Code) and clarified MIT vs Task 07 GPL-3.0 licence boundaries.
- Confirmed `1.0.0-rc.1` analysis decisions (`R1`, `R2`, `R6`, `R25`).

Contracts and pipeline skills:
- Added `scripts/contract.js argv <file> [--outdir DIR] [--json]` to compile approved contracts into CLI flags, plus validated `card.yaml` definitions for `composition`, `enrichment`, `group-tests`, `longitudinal`, `mashr-sharing`, `milo-da`, `sc-de`, and `variance-partition` (9 cards total).
- Fixed shared runtime helpers in `templates/skillkit.py` (vendored to all 21 skills): unused `pd.Categorical` categories stripped in `check_levels()`/`check_design_rank()`, Markdown table pipe escaping in `write_report()`, `FILE_KEYS`-scoped `inputs.sha256` hashing, and `hooks/provenance.json` fallback in installed bundles.
- Fixed pipeline handoffs and edge cases: `tf-activity` `gene_symbol` contrast lookup + non-numeric `--stat-col` refusal; `mashr-sharing` `status == "tested"` `NA` effect/SE filtering + `gene_id` text masking; `gene-programs` `select_hvg()` zero-variance guard; `ccc`, `sc-annotate`, `signature-scoring` `keep_default_na=False` for literal `"NA"` symbols; `sc-embed` thread-env pinning before imports; `rewrite` `env` inheritance and read-only check cleanup; `eval/score.js` `R_ROOT` and pixi Python fallbacks.
- Implemented Python `compose_figure()` in `templates/plots.py` (`plotnine.composition`) and updated `templates/examples/01_fit-contrasts.{R,py}` and Quarto site docs.

### 2026-12-08: release-candidate fixes, review modes and rewrite

Every skill:
- A bad flag or value prints one `ERROR:` line and exits 2, with no usage block.
- An unguarded failure prints one line, `ERROR: unexpected <type>: <message>; traceback in <log>`, and exits 2. Before, it printed a traceback and exited 1.
- A gene symbol with a missing, blank, `nan` or `None` gene id stops the run; pass `--gene-id-col none` when the source has no ids.
- Where a blank donor, sample or design label already refuses the run, the text `nan` or `<NA>` now refuses too.
- Data strings in `report.md` and `chat_summary_lines` print as one line each; a newline in a label becomes a space.
- `reproducibility/` gains `inputs.sha256` for every input file, and `environment.txt` gains the git commit, the plugin version, the `pixi.lock` sha256 and the cpu count.
- In the shared plot helpers, long labels wrap, and a legend with more than 6 keys moves to the right in columns, so it no longer runs off the page. When shown labels share a palette colour, the helpers print one `WARNING: palette:` line and the figure is still drawn.

New refusals, each with a fixed `ERROR:` and exit 2:
- composition: no cells; `--sample-col` and `--label-col` naming one column; a design column with one level.
- milo-da: no cells; a design column with one level.
- variance-partition: a column with one level.
- sc-de lm: a `--formula` column with one value in the rows that enter the fit.
- sc-qc: an input with 0 cells.
- sc-normalize: fewer cells or genes than the PC1 diagnostic needs; dsb with fewer than 2 empty droplets.
- sc-embed: `X` with no nonzero count.
- sc-annotate: an empty query or reference; a layer of only zeros; an empty `--markers` table; `--majority-voting yes` with 50 query cells or fewer; a non-finite `X_umap`.
- enrichment: a rank column with fewer than 2 distinct values in a contrast.
- tf-activity: a network source with only zero weights; a constant `--stat-col`.
- mashr-sharing: a `--de` table with no tested rows.
- mofa: a view with no samples or no features; a missing group or donor label written as text; non-finite numeric metadata in `--assoc-cols`.
- velocity: negative values in `X`; an all-zero `X`; a non-finite `X_umap`.
- signature-scoring and trajectory: a non-finite `X_umap`.

Other skill changes:
- mofa says how many samples have no value in each `--assoc-cols` column (`n_missing_assoc`).
- sc-markers and sc-annotate draw `marker_dotplot` with scanpy (`sc.pl.DotPlot`, its default colour map). The plotted values and the figure CSV are unchanged; the panel is wider for many genes.
- mashr-sharing reads pseudobulk-de tables directly: rows whose `status` is not `tested` are dropped and counted per cell type.
- longitudinal and sc-de lm read `NA` text as missing, as R does, and a `nan` or `<NA>` label as missing too; the row is dropped and counted.
- group-tests reads a `nan` or `<NA>` label as missing; the row is dropped and counted. The text `NA` stays an ordinary label, and `NA` or `NaN` in `value` or the covariate still stops the run, as before.
- sc-de `--mode mast` and pseudobulk-de count the cells with no `--cell-type-col` label (`n_unlabelled` in `result.json`); `report.md` gets one line about them when there are any. No number changes.
- sc-de `--mode mast` with a third contrast level no longer ends in a `KeyError`.
- sc-markers, gene-programs and ccc count cells with no group label and report the number.
- mofa reports samples and missing values per view.
- sc-normalize keeps sparse input sparse, so large `log1p` runs need less memory.
- sc-embed gives each batch and cluster level its own colour, up to 23 levels. Past 23 the colours repeat: the run prints a `WARNING: palette:` line, finishes, and says so in `report.md`.
- velocity notes absorbing fate groups in the fate caption.
- `analyse()` in all 21 pipeline skills reads as named steps, with a divider comment per step. Comments only: the code parses to the same syntax tree, and the demo tables, `report.md` and `result.json` are identical.

Plugin:
- `/lucid-coder:review` gains `scientific`, `craft`, `architecture` and `documentation` modes. The default review is unchanged, and a review still edits nothing.
- `/lucid-coder:rewrite` (experimental, off by default) refactors code only when you ask for it, by name or as a refactor with outputs unchanged. It accepts a candidate only when outputs stay byte-identical and its checks pass, and it never commits.
- `/lucid-coder profile off|lightweight|standard|rigorous` sets a review profile per repo. The default, `off`, leaves the injected text unchanged.
- The README documents `LUCID_SUBAGENT_MATCHER`, which keeps the persona out of named reviewer subagents.
- The pixi template (`templates/pixi.toml`) adds `r-mice` for longitudinal.
- The hooks use `lucid-coder.yaml` only after `/lucid-coder:rules trust`, as for `lucid-coder.rules.json`; an untrusted or edited file makes the hook say so and ask which R and Python to use. A repo you cloned can no longer name the env Claude runs.
- `rules.js trust --show` prints both files with their sha256; `trust --sha256 <hash>` trusts the file with that hash. Outside a git repository it trusts `lucid-coder.yaml` in the current directory.
- In `lucid-coder.yaml`, `r` must name `R` or `Rscript` and `python` must name `python` or `python3`; another path makes the file malformed.
- `rules.js list` prints the characters the active rules use against the 9000-character learned-rule budget, and warns when rules exceed it; `/lucid-coder:rules` quotes both lines.
- Hook timeouts rise from 5 s to 30 s (SessionStart, SubagentStart and UserPromptSubmit), because a loaded node can spend most of 5 s starting.

Tests and CI:
- The skill CLI tests run each script with `PYTHONWARNINGS=error::FutureWarning` (`skills/conftest.py`), so a deprecated call in skill code fails its test. Four upstream warnings are ignored by message and module: liana (`observed=False`, `uns_keys`), celltypist (`scanpy.__version__`) and scVelo (`obsm_keys`).
- The CI skills job prints each skipped test (`-rs --no-fold-skipped`) and fails on any skip.
- `tests/skip-baseline.txt` names the 77 node tests allowed to skip on the GitHub runner, in place of a count; CI fails and names any other skipped test.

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
