---
name: variance-partition
description: >-
  Variance partitioning of pseudobulk gene expression across sample covariates
  with R variancePartition: voomWithDreamWeights, then fitExtractVarPartModel
  with categorical covariates as random effects (1|x) and continuous ones as
  fixed, after a canCorPairs collinearity gate. Writes per-gene variance
  fractions, a median summary, the canonical-correlation matrix, a violin plot,
  percent bars and a heatmap. Fire on "variance partition", "variancePartition",
  "fitVarPart", "plotVarPart", "how much variance does donor explain",
  "which covariates drive expression", "covariate selection before DE",
  "canCorPairs". Do NOT fire for differential expression (use pseudobulk-de),
  for PCA-only covariate screens, for cell-level variance (no pseudobulk), or
  for cell-type composition.
license: MIT
metadata:
  version: "0.1.0"
  domain: transcriptomics
  tags:
    - pseudobulk
    - variance partitioning
    - variancePartition
    - mixed models
    - covariates
  inputs:
    - name: counts
      type: file
      format:
        - tsv
      description: genes x samples summed raw counts (pseudobulk-de tables/pseudobulk_counts.tsv)
      required: false
    - name: meta
      type: file
      format:
        - tsv
      description: one row per sample, formula columns (pseudobulk-de tables/sample_meta.tsv)
      required: false
    - name: adata
      type: file
      format:
        - h5ad
      description: cell-level AnnData with raw integer counts, summed per sample
      required: false
    - name: gene_id_col
      type: string
      description: var column of Ensembl gene ids, or none (--adata input)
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
      description: top covariate, median fractions, top genes per term, params
  dependencies:
    python: ">=3.11"
    packages:
      - numpy
      - pandas
      - matplotlib
      - plotnine-extra
      - anndata
      - scipy
    r:
      - variancePartition
      - edgeR
      - lme4
  demo_data:
    - path: examples/demo_counts.tsv
      description: synthetic, 12 donors x ctrl/stim, 120 genes, planted donor/condition/noise genes
    - path: examples/demo_meta.tsv
      description: sample, donor, condition, rin
  endpoints:
    cli: python scripts/variance_partition.py --counts {counts} --meta {meta} ... --outdir {outdir}
  trigger_keywords:
    - variance partition
    - variancePartition
    - fitVarPart
    - fitExtractVarPartModel
    - plotVarPart
    - canCorPairs
---

# Variance partition

You are the dispatcher for **variance-partition**. The script does the analysis;
you collect its arguments, run it, and explain its outputs.

## Agent boundary

Run `scripts/variance_partition.py`. Never re-implement the analysis, change a
threshold, or pick a value the user has not given. If a required argument is
unknown, ask the user (these are grill questions), or run `--demo` only when the
user asks for a demo.

Then read `result.json` and relay `chat_summary_lines` and `preferred_artifacts`.
If the script prints `ERROR: ...` and exits 2, tell the user the message and the
argument it names. Do not work around it.

Environment: pixi feature `bioc-de` (`pixi install -e bioc-de`, from `templates/pixi.toml`).

## Inputs and parameters

Give `--counts` with `--meta`, or `--adata` with `--gene-id-col`, `--sample-col`,
`--donor-col` and `--min-cells`. Giving both is an error. A `(1|x)` term is
categorical, even when its values look numeric. A plain term must be numeric; a
categorical plain term is an error.

All arguments are required and have no script defaults; each is a grill question
with the package default as Recommended (the Package default column in
`references/parameters.md`).
`--demo` alone pins the demo-only values (not defaults): `--formula "~ (1|donor)
+ (1|condition) + rin"`, `--min-frac 0.1`, `--n-top 5`, `--max-cancor 0.9`,
`--seed 0`. With `--demo`, only `--outdir` may also be given.

- Read `references/inputs.md` for file formats and the required checks (unique
  ids, gene ids, design rank, donor versus sample, reference record).
- Read `references/parameters.md` before you ask for arguments: it has every
  argument, its grill question and the example commands.

## Workflow (fixed order)

1. **Validate** arguments and input; bad input gives `ERROR: <message>`, exit 2.
   The formula accepts only `name` and `(1|name)` terms joined by `+`, at most 23 (the largest colour-blind-safe palette).
   Unique gene and sample ids; fewer than 3 `--counts` samples stops the run.
2. **Pseudobulk** (`--adata` only): sum raw counts per `--sample-col`, then drop
   samples with fewer than `--min-cells` cells, as in pseudobulk-de. Fewer than
   3 samples left stops the run; then the donor-versus-sample check.
3. **Keep genes** detected (count > 0) in at least `--min-frac` of the kept
   samples' cells (`--adata`) or of the samples (`--counts`). The design rank of
   the plain terms is checked here.
4. **Collinearity**: `canCorPairs(formula, meta)`. Any pair above
   `--max-cancor` stops the run before the outdir exists; the error lists every
   pair's value. Every refusal leaves no outdir.
5. **Normalise**: `DGEList`, `calcNormFactors` (TMM), `voomWithDreamWeights`
   with the formula.
6. **Fit** `fitExtractVarPartModel(vobj, formula, meta)`, one mixed model per gene.
7. **Summarise**: median and mean fraction per term; terms ordered as
   `sortCols` does (median descending, Residuals last). Top genes per term: the
   `--n-top` largest fractions, ties by gene name.
8. **Draw** the three figures, then write report, result and reproducibility.

## Output structure

Read `references/outputs.md` for the table columns, `status` values and
`result.json` keys. `variance_fractions.tsv` has one row per input gene; a
tested row sums to 1.

```
outdir/
├── report.md
├── result.json
├── tables/
│   ├── variance_fractions.tsv
│   ├── summary.tsv
│   └── cancor.tsv
├── figures/
│   ├── variance_violin.pdf
│   ├── variance_violin.png
│   ├── variance_violin.csv
│   ├── percent_bars.pdf
│   ├── percent_bars.png
│   ├── percent_bars.csv
│   ├── cancor_heatmap.pdf
│   ├── cancor_heatmap.png
│   └── cancor_heatmap.csv
└── reproducibility/
    ├── commands.sh
    ├── environment.txt
    └── checksums.sha256
```

## Gotchas

- **The model will want to write a categorical covariate as a fixed effect**
  (`~ donor + condition`) because DE formulas look like that. Do not.
  variancePartition needs `(1|donor)`; the script refuses the fixed form.
- **The model will want to raise `--max-cancor` or drop a term** when the
  collinearity check stops the run. Do not. Report the pairs and values from
  the error message; which term to drop is the user's call.
- **The model will want to read a variance fraction as an effect size or a
  test.** Do not. A fraction is a share of variance, not an effect size, a fold
  change or a probability: a small, consistent shift can explain a large share.
  It has no p-value; DE between conditions goes to pseudobulk-de.
- **The model will want to say a term "drives" a gene's expression** because
  it explains a large fraction. Do not. A fraction is variance attributed to the
  term under this formula, an association, not a cause or a mechanism
  (house-style `claims.strength`).
- **The model will want to guess `--reference`** from gene symbols. Do not. Ask
  the user for the genome build and annotation release.
- **The model will want to compare fractions across runs with different
  formulas.** Do not. Fractions are shares of one model's total; adding a term
  changes every other share.
- **The model will want to pass log-normalised values or CPM** to `--counts`.
  Do not. The script needs raw summed counts; voom does the normalisation.
- **The model will want to fill in a missing argument** with a "standard" value
  (0.1, 10 cells, 0.9). Do not. Ask, or run `--demo` only when asked for one.

## Maintainer notes

Corpus sources, ClawBio mechanisms, tests, citations and the plot spec are in `references/maintainer.md`. The agent running the script does not need them.
