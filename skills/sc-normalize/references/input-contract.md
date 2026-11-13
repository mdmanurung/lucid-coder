# Input contract

Read this when validating a user's files or when the script reports an input error.

| Input | Format | Required content | Example |
|---|---|---|---|
| `--adata` | `.h5ad` | raw counts (non-negative integers) in `X`; no cell with zero counts. RNA for `log1p`/`pearson`, ADT of cells for `dsb` | sc-qc `data/qc_filtered.h5ad`, `examples/demo.h5ad` |
| `--empty-droplets` | `.h5ad` | ADT counts of empty droplets in `X`, the same features in the same order as `--adata`, no barcode shared with `--adata` | `examples/demo_empty.h5ad` |
| gene ids | `var[--gene-id-col]` | log1p/pearson: Ensembl gene ids, one per symbol in `var_names`; no id shared by two symbols | `gene_ids` in `examples/demo.h5ad` |
| isotypes | `var_names` | every `--isotype-controls` name is a feature of `--adata` | `IgG1,IgG2a,IgG2b` |
