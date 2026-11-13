---
name: pseudobulk-de
description: >-
  Pseudobulk differential expression for one cell type from a single-cell h5ad:
  sums raw counts per sample, filters samples and genes, runs DESeq2 (PyDESeq2 or
  R) or dreamlet (repeated measures, random effects) with a design formula and contrast, and writes tables, five fixed figures,
  a report and a reproducibility bundle. Fire on "pseudobulk DE", "pseudo-bulk
  differential expression", "DESeq2 per cell type", "DE between conditions in
  T cells", "sum counts per donor/sample and test", "paired by patient DE",
  "dreamlet", "repeated measures pseudobulk", "random effect for donor".
  Do NOT fire for cell-level DE (Wilcoxon or t-test between cells, marker genes,
  rank_genes_groups), bulk RNA-seq without cells (a genes x samples matrix
  already), or composition questions (cell-type proportions, differential
  abundance).
license: MIT
metadata:
  version: "0.1.0"
  domain: transcriptomics
  tags:
    - single-cell
    - pseudobulk
    - differential expression
    - DESeq2
    - PyDESeq2
    - dreamlet
  inputs:
    - name: adata
      type: file
      format:
        - h5ad
      description: cell-level AnnData with raw integer counts in X or a layer
      required: true
    - name: gene_id_col
      type: string
      description: var column of Ensembl gene ids, or none when the source has none
      required: true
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
      description: counts, top genes, params, chat summary
  dependencies:
    python: ">=3.11"
    packages:
      - anndata
      - numpy
      - pandas
      - scipy
      - matplotlib
      - plotnine-extra
      - pydeseq2
  demo_data:
    - path: examples/demo.h5ad
      description: synthetic, 7 patients x ctrl/stim, 2 cell types, 300 genes
  endpoints:
    cli: python scripts/pseudobulk_de.py --adata {adata} ... --outdir {outdir}
  trigger_keywords:
    - pseudobulk
    - pseudo-bulk
    - pseudobulk differential expression
    - DESeq2 per cell type
    - sum counts per sample
    - donor-level DE
    - dreamlet
    - repeated measures
---

# Pseudobulk DE

You are the dispatcher for **pseudobulk-de**. The script does the analysis; you
collect arguments, run it, and explain outputs.

## Agent boundary

Run `scripts/pseudobulk_de.py`. Never re-implement the analysis, change a
threshold, or pick a value the user has not given. If a required argument is
unknown, ask the user (these are grill questions), or run `--demo` only when the
user asks for a demo.

Then relay `chat_summary_lines` and `preferred_artifacts` from `result.json`.
On `ERROR: ...` (exit 2), tell the user the message and the argument it names.
Do not work around it.

Environment: pixi feature `bioc-de` for the dreamlet and deseq2 engines (`pixi install -e bioc-de`, from `templates/pixi.toml`); on osx-arm64 also run `pixi run -e bioc-de setup-r`.

## Input contract

Raw non-negative integer counts in `X` or `--layer`; one Ensembl id per symbol,
none duplicated (`none` writes `gene_id` as NA, never a guessed id). Code a
categorical factor as strings in `obs`; a numeric column is a continuous
covariate in every engine. Designs are additive (`~ a + b`), plus random
intercepts `(1|x)` for dreamlet. The contrast factor must be a fixed term.

Read `references/input-contract.md` before checking an h5ad: it lists the `obs`
columns (design terms and donor constant within a sample) with examples.

## Parameters (all required; Recommended is the package default)

Ask via the analysis contract: `${CLAUDE_PLUGIN_ROOT}/skills/lucid-coder/references/contracts.md`.

Each row is a grill question. Recommend the package default (package, version,
value) from the Package default column; list an alternative only with named
evidence or a yardstick (contracts.md, package-defaults-first). The user answers;
never fill one in.

| Argument | Grill question | Package default | Demo-only value |
|---|---|---|---|
| `--adata` | Which h5ad holds the cells? | none: ask | `examples/demo.h5ad` |
| `--layer` (optional) | Which layer holds the raw counts? Absent means `X`. | none: ask | absent (`X`) |
| `--gene-id-col` | Which var column holds the Ensembl gene ids (or `none` if the source has none)? | none: ask | `gene_ids` |
| `--cell-type-col` | Which obs column holds the cell-type labels? `none` when the input is already one population: all cells are tested, no subset. | none: ask | `cell_type` |
| `--cell-type` | Which cell type do we test? With `--cell-type-col none`, the label the report gives that population. | none: ask | `T` |
| `--sample-col` | Which obs column names the sample (one library per donor and condition)? | none: ask | `sample` |
| `--donor-col` | Which obs column names the donor? A donor with several kept samples needs a donor term in `--design` (fixed or `(1|donor)`). | none: ask | `patient` |
| `--design` | Which design formula? Does a subject give more than one sample (then `(1|subject)`, dreamlet), and which covariates enter? (tut: the liana Kang tutorial omits the patient term for paired data.) | none: ask | `~ patient + condition`; with `--engine dreamlet`, `~ condition + (1|patient)` |
| `--contrast` | Which factor, numerator and denominator (`factor,numerator,denominator`)? | none: ask | `condition,stim,ctrl` |
| `--min-cells` | How many cells must a sample have in this cell type to be kept? This skill has no count floor, so ask whether a low-count sample should be dropped by hand before the run. | none: ask | `10` |
| `--min-frac` | In what fraction of this cell type's cells must a gene be detected? | none: ask | `0.1` |
| `--padj-max` | Which adjusted-p cutoff marks a gene significant? | none: ask | `0.05` |
| `--lfc-min` | Which absolute log2 fold change must a significant gene exceed? | none: ask | `1.0` |
| `--seed` | Which seed? (Recorded; neither DESeq2 path draws random numbers.) | none: ask | `0` |
| `--engine` | PyDESeq2 (`python`), R DESeq2 (`r`) or dreamlet (`dreamlet`)? Omit only with a `(1|x)` design, which selects dreamlet. | none: ask | `python` |
| `--reference` | Which genome build and annotation release were the counts made with (e.g. `GRCh38, GENCODE 44`)? Never guess it. | none: ask | `synthetic demo, no genome` |
| `--context` | Species, tissue or cell type, condition and dataset? Printed first in the report and summary. | none: ask | `synthetic demo: 7 patients, ctrl vs stim T cells, no real tissue` |
| `--outdir` | Which new directory gets the outputs? It must not exist. | none: ask | `pseudobulk_de_demo` |

The last column is **demo-only, not defaults**. `--demo` alone pins all of them;
only `--engine` and `--outdir` may join it, any other analysis argument is an
error. `--demo --engine dreamlet` swaps the design to `~ condition + (1|patient)`.

## Workflow (fixed order)

1. **Validate** arguments and input; bad input gives `ERROR: <message>`, exit 2.
2. **Subset** to `--cell-type` in `--cell-type-col`; skipped when `--cell-type-col none`.
3. **Sum** raw counts per `--sample-col` value.
4. **Drop** samples with fewer than `--min-cells` cells, recorded per contrast
   level (`dropped_by_level`).
5. **Check the design** on the kept samples: no aliased fixed-effect terms
   (`check_design_rank`); a donor with several samples needs a donor term
   (`check_replication`). Either failure stops the run.
6. **Keep genes** detected (count > 0) in at least `--min-frac` of that cell
   type's cells in the samples kept in step 4. Others are not tested.
7. **Test** with `--design` and `--contrast`. `--engine python` = PyDESeq2,
   `--engine r` = DESeq2 via Rscript; both use independent filtering with
   `alpha = --padj-max` and no LFC shrinkage. `--engine dreamlet` = dreamlet via
   Rscript; it has no independent filtering, so `--padj-max` acts only in step 8.
8. **Call significance**: `padj < --padj-max` and `|log2FC| > --lfc-min`.
   A gene with `padj` NA (independent filtering, outlier) is not significant.

## Output structure

`de_results.tsv` has one row per input gene. `status` is `tested` for genes
passing step 6, `not_detected` (zero in every cell of the kept samples) or
`not_tested` for genes filtered by `--min-frac`; a filtered gene keeps NA
statistics. Plots use tested genes only.

Read `references/outputs.md` for the file tree, columns, `status_counts` and
`result.json` keys.

## Gotchas

- **The model will want to fake a cell-type column** (pass `--cell-type-col
  condition`, or write a tagged copy of the h5ad) when the input holds one
  population. Do not. Pass `--cell-type-col none` and name the population in
  `--cell-type`.
- **The model will want to re-run DE in-session** (a quick PyDESeq2 or
  `scanpy` call) to "check" or extend a result. Do not. The script's tables are
  the result; a second run has no fixed filters or provenance.
- **The model will want to drop the patient term** when a paired design gives
  few hits or a convergence warning. Do not. Dropping it changes the estimand
  from within-patient to between-group. Ask the user. Do not copy the liana
  tutorial, which fits `condition` alone on paired patients.
- **The model will want to pre-filter the pseudobulk with `filter_by_expr`**
  (or `filter_genes`) before the script, as decoupler's tutorials do. Do not.
  The script filters by `--min-frac`, and DESeq2 filters again independently. A
  third filter changes which genes are tested and goes unrecorded.
- **The model will want to wrap a run in `%%capture` or `quiet=True`.** Do not;
  that hides convergence and Cook's warnings. Read `result.json` and the log.
- **The model will want to relax `--padj-max` or `--lfc-min`** after seeing few
  significant genes. Do not. Thresholds are the user's answers, fixed before the
  run; report the count as is.
- **The model will want to use a cell-level Wilcoxon test** (`rank_genes_groups`)
  because it is faster or gives more hits. Do not. Cells are not replicates;
  the sample is the unit of inference.
- **The model will want to fill in a missing argument** with a "standard" value
  (0.05, 10 cells, 10%). Do not. Ask, or run `--demo` only when the user asked.
- **The model will want to recount by hand** for a question about one
  intermediate step (samples kept, genes passing the filter). Do not: run the
  script and read `n_samples` and `n_genes_tested` from `result.json`. Count detection over
  cells, not pseudobulk samples (11/456, not 11/9299).
- **The model will want to fit a repeated-measures design with DESeq2** by
  passing `--engine python` or `r` with `(1|patient)`, or by making the random
  term fixed to dodge the error. Do not. Repeated measures default to dreamlet;
  a fixed patient term is the user's call, so ask.
- **The model will want to read a DE gene as a change inside each cell.** Do
  not. A pseudobulk change is a bulk change: a shift in subtype mix within the
  cell type gives the same signal. Run `composition` before calling it
  cell-intrinsic.
- **The model will want to call a gene absent** because its `status` is not
  `tested`. Do not. Non-detection is not absence: a gene below `--min-frac` was
  filtered and is `not_tested`.
- **The model will want to say the condition "drives" or "regulates" a DE
  gene.** Do not. A DE call is an association between the gene's pseudobulk
  expression and the contrast in this design; without a perturbation it is not a
  mechanism (house-style `claims.strength`).
- **The model will want to drop `--donor-col` or the donor term** to get past
  the `more than one sample` error. Do not. Samples from one donor are not
  independent; ask for a fixed or `(1|donor)` term.
- **The model will want to guess `--reference`** from the gene names. Do not;
  ask which build and release made the counts.
- **The model will want to feed normalised or log values** to "fix" a
  `counts ... must be non-negative integers` error. Do not. Point `--layer` at the
  raw counts or ask the user where they are. A layer named `normalised_counts`
  holds normalised values, not counts; DESeq2 and dreamlet need raw counts.

## Engine rule: repeated measures use dreamlet

When a subject contributes more than one sample, dreamlet is the default method.
The script enforces this through the design:

- A random-effect term `(1|x)` in `--design` selects `--engine dreamlet` when
  `--engine` is omitted.
- `--engine python` or `r` with a random-effect term fails:
  `--design has the random-effect term (1|x): repeated measures need --engine dreamlet, not --engine python`.
- A fixed-effect design (`~ patient + condition`) still needs an explicit `--engine`.

Read `references/dreamlet-engine.md` for how `scripts/dreamlet.R` builds the
input, turns its filters off, sets the contrast and maps columns.

## CLI reference

Read `references/cli.md` for a full command, the repeated-measures form and `--demo`.

## Maintainer notes

Corpus sources, plot spec, tests: `references/maintainer.md`. Tutorial counts behind the questions and gotchas: `references/tutorial-evidence.md`. Not needed to run.
