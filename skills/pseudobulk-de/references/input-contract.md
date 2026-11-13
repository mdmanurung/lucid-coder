# pseudobulk-de: input contract

Moved from SKILL.md. Read it when checking whether an h5ad fits the script.

| Input | Format | Required content | Example |
|---|---|---|---|
| `--adata` | `.h5ad` | raw counts (non-negative integers) in `X`, or in `--layer` | `examples/demo.h5ad` |
| cell-level `obs` | columns | `--cell-type-col`, `--sample-col`, `--donor-col`, every `--design` term | `cell_type`, `sample`, `patient`, `condition` |
| design terms, donor | obs columns | constant within each sample (sample-level) | `patient`, `condition` |
| ids | `obs_names` | unique | `cell0000` |
| gene ids | `var_names` (symbols), var `--gene-id-col` (Ensembl ids) | one id per symbol, no duplicate ids (`skillkit.check_gene_ids`, house-style `data.ids`); `none` writes `gene_id` as NA, never a guessed id | `G000`, `gene_ids` |
| contrast factor | obs column | a `--design` term holding both contrast levels | `condition` with `stim`, `ctrl` |

Code a categorical factor as strings in `obs`. A numeric column enters the
design as a continuous covariate in every engine. Only additive designs
(`~ a + b`) are accepted, plus random intercepts `(1|x)` for dreamlet
(`~ condition + (1|patient)`). The contrast factor must be a fixed term.

