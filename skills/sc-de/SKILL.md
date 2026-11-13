---
name: sc-de
description: >-
  Per-feature differential expression in two modes: a MAST hurdle model on the
  log-normalised cells of one cell type (seeded per-donor downsampling, optional
  cellular detection rate covariate, optional (1|donor) random effect), or a
  per-feature linear model with covariates on sample-level values such as Olink
  NPX. Writes one sorted DE table, a volcano and a top-feature figure, a report
  and a reproducibility bundle. Fire on "MAST DE", "single-cell DE with MAST",
  "zlm hurdle model", "cell-level DE with CDR", "Olink NPX lm with covariates",
  "linear model per protein adjusted for age and sex". Do NOT fire for
  pseudobulk DE from raw counts (use pseudobulk-de), marker genes per cluster
  (use sc-markers), covariate-free two-group tests or correlations (use
  group-tests), or composition questions.
license: MIT
metadata:
  version: "0.1.0"
  domain: transcriptomics
  tags:
    - single-cell
    - differential expression
    - MAST
    - linear model
    - Olink
  inputs:
    - name: adata
      type: file
      format:
        - h5ad
      description: cell-level AnnData, log-normalised expression (mast mode)
      required: false
    - name: input
      type: file
      format:
        - tsv
      description: long table, one value per feature and sample (lm mode)
      required: false
    - name: gene_id_col
      type: string
      description: var column of Ensembl gene ids, or none (mast mode)
      required: false
    - name: context
      type: string
      description: species, tissue or cell type, condition and dataset
      required: true
  outputs:
    - name: report
      type: file
      format:
        - md
      description: parameters, summary and captioned figures
    - name: result
      type: file
      format:
        - json
      description: counts, significant features, params, chat summary
  dependencies:
    python: ">=3.11"
    packages:
      - anndata
      - numpy
      - pandas
      - scipy
      - matplotlib
      - plotnine-extra
    r:
      - MAST
      - lme4
      - dplyr
      - purrr
  demo_data:
    - path: examples/demo.h5ad
      description: synthetic, 6 donors x ctrl/stim, T and Mono, 200 genes, 15 planted DE in T
    - path: examples/demo_npx.tsv
      description: synthetic NPX, 40 samples x 50 proteins, 8 planted status effects
  endpoints:
    cli: python scripts/sc_de.py --mode {mast|lm} ... --outdir {outdir}
  trigger_keywords:
    - MAST
    - zlm
    - hurdle model
    - cellular detection rate
    - Olink linear model
    - NPX lm
---

# Single-cell and proteomics DE

You are the dispatcher for **sc-de**: collect arguments, run the script, explain its outputs.

## Agent boundary

Run `scripts/sc_de.py`. Never re-implement the model, change a threshold, or
pick a value the user has not given. If an argument is unknown, ask the user
(these are grill questions). Run `--demo` only when the user asks for a demo.

Then relay `chat_summary_lines` and `preferred_artifacts` from `result.json`.
In `mast` mode, **state the unit of inference**: the p-values treat cells as
replicates, so they overstate the evidence when donors are the replication unit.
Point the user to `pseudobulk-de` for a donor-level test. On `ERROR: ...` with
exit 2, tell the user the message and the argument it names. Do not work around it.

**Fire this skill when the user says any of:** "run MAST on the T cells, stim vs
ctrl, with CDR"; "cell-level DE with a donor random effect"; "which Olink
proteins differ by status, adjusted for age, sex and BMI".

**Do NOT fire for:** raw counts to sum per sample (`pseudobulk-de`), cluster
markers (`sc-markers`), covariate-free tests (`group-tests`), cell-type proportions.

Environment: pixi feature `bioc-de` (`pixi install -e bioc-de`, from `templates/pixi.toml`).

## References

- `references/inputs.md`: read when an input is refused, or to check the columns, layer and gene ids an argument needs (mast checks one gene id per symbol first).
- `references/outputs.md`: read to describe `de_results.tsv` (sorted as in step 8; `status` is `tested`, `not_detected` or `not_tested`), `result.json`, the figures or the folder layout.
- `references/rationale.md`: read when asked why lm runs in R, or for corpus counts behind the questions and gotchas.
- `references/maintainer.md`: sources, tests, citations, plot spec; not needed to run the script.

## Parameters (all required; Recommended is the package default)

Ask these through the analysis contract: `${CLAUDE_PLUGIN_ROOT}/skills/lucid-coder/references/contracts.md`.

Each row is a grill question. Recommend the package default (package, version,
value) from the Package default column; list an alternative only with named
evidence or a yardstick (contracts.md, package-defaults-first). The user answers;
never fill one in. The last column is **demo-only,
not defaults**: `--demo` pins the mast values, `--demo --mode lm` the lm values.
Beside `--demo` only `--mode` and `--outdir` may be given.

| Argument | Grill question | Package default | Demo-only value (mast / lm) |
|---|---|---|---|
| `--mode` | Cells with MAST (`mast`) or samples with a linear model (`lm`)? | none: ask | `mast` / `lm` |
| `--formula` | Which right-hand side, e.g. `~ condition` or `~ status + age + sex`? A `(1\|donor)` term (mast) fits a glmer random effect: right for donors, slow (minutes per hundred genes). | none: ask | `~ condition` / `~ status + age + sex` |
| `--contrast-term` (mast), `--term` (lm) | Which term do we test: `column,level,reference` for a factor, or a numeric `column`? | none: ask | `condition,stim,ctrl` / `status,disease,healthy` |
| `--padj-max` | Which BH-adjusted p cutoff marks significance? | none: ask | `0.05` |
| `--lfc-min` | Which absolute effect (log2FC, or NPX for lm) must a hit exceed? | none: ask | `0.5` |
| `--seed` | Which seed fixes downsampling and plot jitter? | none: ask | `0` |
| `--context` | Species, tissue or cell type, condition and dataset? Printed first in report and summary. | none: ask | demo strings in `references/inputs.md` |
| `--reference` | Which genome build and annotation release (e.g. `GRCh38, GENCODE 44`) or Olink panel version? Recorded in `result.json`. | none: ask | `synthetic demo, no genome` |
| `--adata` (mast) | Which h5ad holds the cells? | none: ask | `examples/demo.h5ad` |
| `--gene-id-col` (mast) | Which var column holds the Ensembl gene ids (or `none` if the source has none)? | none: ask | `gene_ids` |
| `--layer` (mast, optional) | Which layer holds the log-normalised values? Absent means `X`. | none: ask | absent |
| `--log-base` (mast) | Is the expression natural log (`e`, scanpy `log1p`) or `2`? | none: ask | `e` |
| `--cell-type-col`, `--cell-type` (mast) | Which obs column and cell type? | none: ask | `cell_type`, `T` |
| `--donor-col` (mast) | Which obs column names the donor? | none: ask | `donor` |
| `--n-cells-per-donor` (mast) | Downsample to how many cells per donor (per term level), or `all`? | none: ask | `50` |
| `--min-frac` (mast) | In what fraction of the kept cells must a gene be detected? | none: ask | `0.1` |
| `--cdr` (mast) | Add the cellular detection rate (`cngeneson`) as a covariate, `yes` or `no`? | none: ask | `yes` |
| `--input` (lm) | Which long TSV holds the values? | none: ask | `examples/demo_npx.tsv` |
| `--outdir` | Which new directory gets the outputs? It must not exist. | none: ask | given by the user |

## Workflow (fixed order)

1. **Validate** arguments: `--mode` decides which arguments it needs; an extra
   one is an error. The term column must appear in `--formula`.
2. **Read** the input; check the columns and the term (both levels present, or
   numeric). Mast: subset to `--cell-type`, refuse raw counts or negative
   values, divide by ln 2 when `--log-base e` so every logFC is log2.
3. **Downsample** (mast): per `--donor-col` value (and per term level when the
   term is a factor), keep `--n-cells-per-donor` cells drawn with
   `numpy.random.default_rng(--seed)`; groups at or below the size keep all.
4. **CDR** (mast, `--cdr yes`): `cngeneson` = genes detected per kept cell over
   all genes, centred and scaled; `+ cngeneson` is appended to the formula.
5. **Filter genes** (mast): keep genes detected (> 0) in at least `--min-frac`
   of the kept cells.
6. **Fit** in R through Rscript. Mast: `zlm` (bayesglm with empirical Bayes; or
   `method = "glmer", ebayes = FALSE` when the formula has `|`), then
   `lrTest(fit, CoefficientHypothesis(term))`: stat and p are the hurdle
   (discrete + continuous) likelihood-ratio test, log2_fc and se come from
   `getLogFC`. Lm: `lm(value ~ formula)` per feature; estimate, se, t and p of
   the term coefficient. A factor term is relevelled so the reference is the
   given one. An unestimable term gives NA. Before the fit, cell ids must be unique and each
   gene symbol must map to one gene id (mast), and `skillkit.check_design_rank`
   runs on the fixed-effect columns of the fitted rows (formula without
   `(1|x)`, plus `cngeneson`); an aliased design stops the run.
7. **Adjust**: BH across the features with a p-value; NA stays NA.
8. **Call** significance: `padj < --padj-max` and `|effect| > --lfc-min`.
   Sort by padj, then feature, NA last.
9. **Draw** the volcano and the top-padj feature: a box per term level, or a
   scatter with a least-squares line for a numeric term.

## Gotchas

- **The model will want to run mast mode on donor-level conditions.** Do not.
  Cells are the unit only when the condition was assigned per cell (per-cell
  perturbation, such as a CRISPR guide). When it belongs to the donor or sample (disease, whole-sample
  stimulation), the donor is the unit: run `pseudobulk-de`, or at least add
  `(1|donor)`.
- **The model will want to point `--layer` at whatever `X` holds.** Do not.
  scanpy silently tests `.raw` when it exists. This script reads exactly
  `--layer` (or `X`) and never `.raw`, so ask which matrix holds the
  log-normalised values.
- **The model will want to read a filtered gene as unexpressed.** Do not. A gene
  under `--min-frac` was not tested; non-detection is not absence.
- **The model will want to report MAST p-values as donor-level evidence.** Do
  not. Cells of one donor are not independent, so cell-level p-values overstate
  the evidence when donors are the replication unit. The demo shows it: G141 is null
  but called significant from donor noise. State the unit, and point to
  `pseudobulk-de` (or a `(1|donor)` formula).
- **The model will want to drop `cngeneson` or `(1|donor)`** for more hits or
  speed. Do not. Both are the user's answers; ask.
- **The model will want to pass raw counts or scaled data** to fix the
  `log-normalised` error. Do not. MAST models log expression. Point `--layer` at the log-normalised values
  or ask the user where they are.
- **The model will want to call `FindMarkers(test.use = "MAST")` or `zlm`
  in-session** to check or extend a result. Do not. It lacks the fixed downsampling,
  filters and provenance.
- **The model will want to relax `--padj-max` or `--lfc-min`** after few hits.
  Do not; report the count as it is.
- **The model will want to read an lm coefficient as causal** or omit a
  covariate the user named. Do not. It is adjusted only for the formula's covariates.
- **The model will want to say the condition "drives" or "regulates" a
  significant gene.** Do not. A DE call says expression is associated with the
  term in this design; without a perturbation it is not a mechanism
  (house-style `claims.strength`).
