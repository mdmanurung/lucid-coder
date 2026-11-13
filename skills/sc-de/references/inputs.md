# sc-de input contract

Read when a user's file is refused or you must check which columns an argument needs.

| Input | Format | Required content | Example |
|---|---|---|---|
| `--adata` (mast) | `.h5ad` | log-normalised expression (`normalize_total` + `log1p`, or log2) in `X` or `--layer`; non-negative, not all integers | `examples/demo.h5ad` |
| `--gene-id-col` (mast) | var column | Ensembl gene ids (versioned as the source gives them); `var_names` are the symbols | `gene_ids`; `none` when the source has no ids |
| cell `obs` (mast) | columns | `--cell-type-col`, `--donor-col`, every `--formula` column | `cell_type`, `donor`, `condition` |
| `--input` (lm) | TSV, long | columns `sample`, `feature`, `value` (numeric) and every `--formula` column | `examples/demo_npx.tsv` |

Raw counts and scaled (negative) data are refused. A categorical column must
hold non-numeric labels; a numeric column enters as a continuous covariate.
In lm mode a row with a missing value is dropped and counted; one row per
(feature, sample). Mast: each symbol must map to one gene id
(`skillkit.check_gene_ids`, house-style `data.ids`), checked before anything
else; `--gene-id-col none` writes `gene_id` as NA, never a guessed id. Lm
features are proteins or assays named by the input, so lm takes no gene ids.

Gene ids are checked before anything else, so a many-to-one symbol map stops the run before the fit.

## Demo context strings

`--demo` pins `--context` to `synthetic demo: 6 donors, ctrl vs stim T cells, no real tissue` (mast) or `synthetic demo: 40 samples, disease vs healthy NPX, no real cohort` (lm).
