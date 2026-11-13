# variance-partition: inputs and required checks

Moved from SKILL.md. Read it when the user gives an input file or a check stops the run.

## Input contract

Give one of two inputs: `--counts` with `--meta`, or `--adata` with
`--gene-id-col`, `--sample-col`, `--donor-col` and `--min-cells`. Giving both is an error.

| Input | Format | Required content | Example |
|---|---|---|---|
| `--counts` | TSV | columns `gene_id` (Ensembl; empty when the source has none) and `gene_symbol`, then one column per sample; non-negative integer summed counts | pseudobulk-de `tables/pseudobulk_counts.tsv`; `examples/demo_counts.tsv` |
| `--meta` | TSV | first column sample IDs, the same set as the `--counts` columns; every formula term | pseudobulk-de `tables/sample_meta.tsv`; `examples/demo_meta.tsv` |
| `--adata` | `.h5ad` | raw integer counts in `X`, or in `--layer`; one cell per row | one cell type's cells |
| `--gene-id-col` | var column | Ensembl gene ids; `var_names` are the symbols; `none` when the source has no ids | `gene_ids` |
| `--sample-col` | obs column | the sample each cell belongs to; every formula term is constant within a sample | `sample` |
| `--donor-col` | obs column | the donor each sample comes from; constant within a sample | `donor` |

A `(1|x)` term is categorical, even when its values look numeric. A plain term
must be numeric (a continuous covariate); a categorical plain term is an error,
because variancePartition needs categorical covariates as random effects.

Required checks (docs/pipeline-skills.md, adopted 2026-10-27):
- **Unique ids**: `skillkit.check_unique` stops on a repeated sample id in
  `--counts` (header read as written) and `--meta`, and on a repeated cell id in
  `--adata`.
- **Gene ids** (house-style `data.ids`): `skillkit.check_gene_ids` stops on a
  repeated gene id or a symbol with several ids. With no ids (`--gene-id-col
  none`, or an empty `gene_id` column) symbols must be unique and `gene_id` is
  written as NA, never guessed.
- **Design rank**: the plain (fixed) terms go through `skillkit.check_design_rank`;
  aliased numeric covariates stop the run. Random terms are checked by
  `--max-cancor`.
- **Donor versus sample** (`--adata`): `skillkit.check_replication` stops when a
  donor gives several samples and the formula has no donor term. `result.json`
  reports `n_donors` (null for `--counts`, whose donors the script cannot see:
  put `(1|donor)` in the formula yourself) and `n_samples`.
- **Reference record**: `--reference` (genome build and annotation release) is
  required and written to `result.json`.
- **Drops per group**: there is no contrast group here; dropped samples are
  listed by name (`dropped_samples`).

