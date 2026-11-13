# Outputs

Read this when explaining or locating an output file, a table column or a figure.

## Output structure

`per_cell_summary.tsv` is sorted by cell; `gene_mean_variance.tsv` by feature.
`gene_mean_variance.tsv` keeps every input feature: `status` is `tested`, or
`not_detected` for an all-zero feature (NA statistics, left out of the
figures). `gene_id` (log1p/pearson only) is NA under `--gene-id-col none`.

```
outdir/
├── report.md                  # params, summary, figures with captions
├── result.json                # method, n_cells, n_features, n_features_dropped, status_counts, gene_id_col, pc1_depth_abs_spearman, layer_out, seed, params, reference, context, chat_summary_lines (first: "Context: ..."), preferred_artifacts
├── data/
│   └── normalized.h5ad        # X normalised (log1p sparse; pearson, dsb dense), layers["counts"] input, layers[--layer-out] = X
├── tables/
│   ├── per_cell_summary.tsv   # cell, library_size, normalised_total, n_detected, pc1
│   └── gene_mean_variance.tsv # feature, gene_id (not dsb), mean_counts, var_counts, mean_normalised, var_normalised, status
├── figures/
│   ├── mean_variance.pdf
│   ├── mean_variance.png
│   ├── mean_variance.csv
│   ├── depth_pc1.pdf
│   ├── depth_pc1.png
│   ├── depth_pc1.csv
│   ├── top_variable_values.pdf
│   ├── top_variable_values.png
│   ├── top_variable_values.csv
│   ├── isotype_vs_background.pdf   # dsb only
│   ├── isotype_vs_background.png   # dsb only
│   └── isotype_vs_background.csv   # dsb only
└── reproducibility/
    ├── commands.sh            # argv as run, and the resolved command with every argument
    ├── environment.txt        # Python and package versions
    └── checksums.sha256       # tables and figure PDFs; sha256sum -c from outdir
```

Figures come from the vendored `plots.py` (`plot_scatter_fit`) and matplotlib in
the same theme, saved by `save_panel`; captions sit in `report.md`.

- `mean_variance` (E-pl-04, voom-like): log10 variance against log10 mean count
  per feature, counts (left, Poisson line) and normalised (right), binned-median
  trend.
- `depth_pc1`: PC1 against log10 library size, linear fit and 95% CI.
- `top_variable_values`: box plots of normalised values for the 6 features with
  the highest normalised variance.
- `isotype_vs_background` (dsb): per-cell median protein log(count + 10)
  against mean isotype log(count + 10). The median stands in for dsb's GMM
  background mean, which muon does not return.

`scripts/skillkit.py`, `plots.py`, `theme.py` and `palettes.py` are byte copies
of `templates/`; a test fails when they drift.
