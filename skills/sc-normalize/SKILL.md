---
name: sc-normalize
description: >-
  Normalise a single-cell count h5ad one of three fixed ways: log1p of
  library-size-scaled counts, analytic Pearson residuals (the model SCTransform
  v2 approximates), or dsb for ADT counts using empty droplets and isotype
  controls. Writes data/normalized.h5ad with the input counts kept, per-cell
  and per-feature tables, mean-variance, depth-vs-PC1 and value-distribution
  figures, a report and a reproducibility bundle. Fire on "normalise my
  counts", "Pearson residuals", "SCTransform-style normalisation", "dsb
  normalise the ADT", "denoise CITE-seq protein with empty droplets", "does
  depth still drive PC1". Do NOT fire for QC filtering (sc-qc), embedding and
  clustering (sc-embed, which does its own log1p), pseudobulk voom
  (pseudobulk-de), or R SCTransform itself.
license: MIT
metadata:
  version: "0.1.0"
  domain: transcriptomics
  tags:
    - single-cell
    - normalisation
    - Pearson residuals
    - SCTransform
    - dsb
    - CITE-seq
  inputs:
    - name: context
      type: string
      description: species, tissue or cell type, condition and dataset
      required: true
    - name: adata
      type: file
      format:
        - h5ad
      description: raw integer counts in X (RNA, or ADT of cells for dsb)
      required: true
    - name: empty_droplets
      type: file
      format:
        - h5ad
      description: ADT counts of empty droplets, same features (dsb only)
      required: false
  outputs:
    - name: normalized
      type: file
      format:
        - h5ad
      description: X and layers[--layer-out] normalised, layers["counts"] input
    - name: report
      type: file
      format:
        - md
      description: params, summary and captioned figures
    - name: result
      type: file
      format:
        - json
      description: PC1-depth correlation, sizes, params, chat summary
  dependencies:
    python: ">=3.11"
    packages:
      - scanpy
      - anndata
      - muon
      - scikit-learn
      - numpy
      - pandas
      - scipy
      - matplotlib
      - plotnine-extra
      - threadpoolctl
  demo_data:
    - path: examples/demo.h5ad
      description: synthetic RNA, 3 groups x 200 cells, 300 genes, wide depth spread
    - path: examples/demo_adt.h5ad
      description: ADT of the same 600 cells, 4 markers and 3 isotypes
    - path: examples/demo_empty.h5ad
      description: ADT of 2000 empty droplets, same 7 features
  endpoints:
    cli: python scripts/sc_normalize.py --adata {adata} --method {method} ... --outdir {outdir}
  trigger_keywords:
    - normalise counts
    - Pearson residuals
    - SCTransform
    - dsb ADT
    - CITE-seq protein normalisation
---

# sc-normalize

You are the dispatcher for **sc-normalize**. The script does the analysis; you
collect its arguments, run it, and explain its outputs.

## Agent boundary

Run `scripts/sc_normalize.py`. Never re-implement the analysis, change a
parameter, or pick a value the user has not given. If a required argument is
unknown, ask the user (these are grill questions), or run `--demo` only when the
user asks for a demo.

Then read `result.json` and relay `chat_summary_lines` and `preferred_artifacts`.
If the script prints `ERROR: ...` and exits 2, tell the user the message and the
argument it names. Do not work around it.

**Fire this skill when the user says any of:**
- "normalise my QC'd counts with Pearson residuals, theta 100"
- "compare log1p and Pearson residuals: does depth still drive PC1?"
- "dsb-normalise the ADT with these empty droplets and isotypes"

**Do NOT fire when:**
- the cells still need QC (use sc-qc first);
- the user wants a UMAP or clusters (sc-embed normalises by log1p itself);
- the data are pseudobulk counts for DE (pseudobulk-de runs voom);
- the user asks for R `SCTransform()` with `vars.to.regress` (out of scope).

## References

- `references/engine-scope.md`: what `log1p`, `pearson` and `dsb` run, how Pearson differs from SCTransform v2, scope limits. Read before naming a method in prose.
- `references/input-contract.md`: required content of each input file. Read when validating inputs or on an input error.
- `references/outputs.md`: output tree, table columns, figure descriptions. Read when locating or explaining an output.
- `references/gotcha-evidence.md`: corpus counts and sources behind the gotchas. Read when the user disputes one.
- `references/maintainer.md`: corpus sources, tests, citations, plot spec. The running agent does not need it.

## Parameters (all required; Recommended is the package default)

Ask these through the analysis contract: `${CLAUDE_PLUGIN_ROOT}/skills/lucid-coder/references/contracts.md`.

Each row is a grill question. Recommend the package default (package, version,
value) from the Package default column; list an alternative only with named
evidence or a yardstick (contracts.md, package-defaults-first). The user answers;
never fill one in. Method rows are
required for that method and refused for the others.

| Argument | Grill question | Package default | Demo-only value |
|---|---|---|---|
| `--adata` | Which h5ad holds the raw counts (ADT of cells for dsb)? | none: ask | `examples/demo.h5ad`; dsb: `examples/demo_adt.h5ad` |
| `--method` | Normalise by `log1p`, `pearson` residuals or ADT `dsb`? | none: ask | `pearson` |
| `--layer-out` | Which layer name gets the normalised values (not `counts`)? | none: ask | `normalized` |
| `--seed` | Which seed for the dsb GMM and the diagnostic PCA? | none: ask | `0` |
| `--reference` | Which genome build and annotation release named the genes (e.g. `GRCh38, GENCODE 44`)? For dsb, which antibody panel and release? Recorded in `result.json`. | none: ask | `synthetic demo features, no genome build` |
| `--context` | Species, tissue or cell type, condition and dataset? | none: ask | `synthetic demo: 3 groups x 200 cells, RNA and ADT, no real tissue` |
| `--target-sum` | log1p: to what total is each cell scaled first? | scanpy 1.12.4: normalize_total target_sum=None (median total counts) | `10000` |
| `--theta` | pearson: which NB overdispersion theta (100 in Lause et al.)? | scanpy 1.12.4: experimental.pp.normalize_pearson_residuals theta=100 | `100` |
| `--gene-id-col` | log1p/pearson: which `var` column holds the Ensembl gene ids (`var_names` are the symbols)? `none` if the source has no ids; `gene_id` is then NA. | none: ask | `gene_ids` |
| `--clip` | pearson: clip residuals to +-what (scanpy suggests sqrt(n cells))? | scanpy 1.12.4: experimental.pp.normalize_pearson_residuals clip=None (sqrt of the cell count) | `25` |
| `--empty-droplets` | dsb: which h5ad holds the ADT counts of empty droplets, and how were they chosen? | none: ask | `examples/demo_empty.h5ad` |
| `--isotype-controls` | dsb: which features are isotype controls (comma list)? | none: ask | `IgG1,IgG2a,IgG2b` |
| `--outdir` | Which new directory gets the outputs? It must not exist. | none: ask | `sc_normalize_demo` |

The last column is **demo-only, not defaults**. `--demo` alone pins all of them.
With `--demo`, only `--method` and `--outdir` may also be given; `--demo --method
dsb` switches to the ADT demo files.

## Workflow (fixed order)

1. **Validate** arguments and inputs; bad input gives `ERROR: <message>`, exit 2.
   Nothing is written before every check passes. Feature names and cell ids
   must be unique in `--adata` and `--empty-droplets` (`skillkit.check_unique`).
   For log1p/pearson, `skillkit.check_gene_ids` stops on a gene id shared by
   two symbols.
2. **Drop all-zero features** (zero counts in every cell); the count goes in
   `result.json` and the summary, and each stays in `gene_mean_variance.tsv`
   with `status` `not_detected` and NA statistics. Pearson residuals are 0/0 for them.
3. **Keep counts** in `layers["counts"]`.
4. **Normalise X** by `--method`:
   - `log1p`: `normalize_total(target_sum=--target-sum)`, `log1p`;
   - `pearson`: `normalize_pearson_residuals(theta=--theta, clip=--clip)`;
   - `dsb`: `mu.prot.pp.dsb(cells, empty, pseudocount=10, denoise_counts=True,
     isotype_controls=..., scale_factor="standardize", random_state=--seed)`.
5. **Copy** the normalised X into `layers[--layer-out]`: sparse for `log1p`
   (from sparse counts), dense for `pearson` and `dsb`.
6. **Diagnostics**: per-cell library size, normalised total and detected
   features; per-feature mean and variance before and after; PC1 from a
   2-component arpack PCA (seeded, all features, centred, unscaled) and its
   |Spearman rho| with library size.
7. **Figures** and report.

BLAS runs on one thread (`threadpoolctl`). Fixed constants: dsb pseudocount 10,
6 features in the value plot, 20 quantile bins for the trend line.

## Gotchas

Counts and sources: `references/gotcha-evidence.md`.

- **The model will want to pick `--theta` or `--clip` itself** ("scanpy uses
  100"). Do not. They are grill questions; quote Lause et al. and scanpy's sqrt(n) suggestion, then ask.
- **The model will want to call this SCTransform** in a methods section. Do not.
  Write "analytic Pearson
  residuals (Lause et al. 2021)", and note that SCTransform v2 approximates the
  same model.
- **The model will want to pick empty droplets by a UMI range itself.** Do not. Two sources give two
  ranges (`(1.2, 2.8)` from the corpus, `(1.5, 2.8)` from a kai muon tutorial). Which barcodes are empty is the user's
  call; ask for the file and how it was made.
- **The model will want to drop `--isotype-controls`** when the panel has none.
  Do not. Stop and tell
  the user; dsb without isotypes is a different correction and is not offered.
- **The model will want to feed normalised values back in** to fix `counts in X ... must be
  non-negative integers`. Do not. Ask where the raw counts are; this skill normalises
  them itself.
- **The model will want to copy between `.raw` and `.X`** to "restore" counts or stash a
  normalised copy. Do not. Raw counts live in `layers["counts"]` only; a log-normalised
  `X` cannot give counts back without its size factors. `np.expm1(X)` or
  `np.exp(X) - 1` gives size-normalised values, not counts. Ask for the raw counts.
- **The model will want to stash counts with `layers["counts"] = adata.X`** before normalising
  an input by hand. Do not. Without `.copy()`, the layer and `X` are one object, and
  `normalize_total` and `log1p` rewrite both when `X` is float, as `read_10x_h5`
  gives. The script keeps its own copy, so pass the raw file as it is.
- **The model will want to add `sc.pp.scale(max_value=10)`** as part of "normalising". Do not. Scaling
  is a separate, dense step for PCA. This skill's output is normalised, not
  scaled, and the DE skills refuse scaled data.
- **The model will want to guess what an unknown h5ad holds.** Do not. Check a few rows first: integers
  mean counts; `np.expm1(X[:5]).sum(1)` near one total means log1p-normalised;
  negative values mean residuals or scaled data. Then ask for the raw counts if
  `X` is not counts (source: kai,
  davidfischerlab/kai `prompt_manager.py`).
- **The model will want to call a dropped all-zero feature "not expressed".**
  Do not. Non-detection is
  not absence: the feature was not measured above zero in these cells, so
  downstream it is "not tested".
- **The model will want to guess `--reference`** from the gene names. Do not. Ask for the build and
  annotation release (or the ADT panel); it is recorded, never inferred.
- **The model will want to say depth "drives" PC1.** Do not. |rho| is a rank correlation, so write "PC1
  is associated with library size".
- **The model will want to read a high |rho| as a failure and switch method.**
  Do not. Report both runs;
  a cell type with more RNA can also tie PC1 to depth.
