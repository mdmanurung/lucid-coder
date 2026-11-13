# sc-de outputs

Read when you must describe a file, a column or the folder layout.

`de_results.tsv` has one row per input feature: mast `gene_symbol,
gene_id, log2_fc, se, stat, pvalue, padj, significant, status`; lm
`feature, estimate, se, stat, pvalue, padj, significant, status`. Sorted by padj,
then feature, NA last. `status` (house-style `data.status`) is `tested` for a
feature with a p-value; an untested feature keeps NA statistics and says why:
`not_detected` (mast: zero in every kept cell), `not_tested` (mast: under
`--min-frac`; lm: every row dropped or the term not estimable).

```
outdir/
├── report.md                  # params, summary, figures with captions
├── result.json                # mode, formula_fitted, n_cells + n_donors (mast) or n_samples (lm), dropped_by_level (lm rows lost to a missing value, per term level), context, reference, n_features, n_tested, status_counts, gene_id_col (mast), n_significant, significant_features, params, seed, chat_summary_lines, preferred_artifacts
├── tables/
│   └── de_results.tsv
├── figures/
│   ├── volcano.pdf
│   ├── volcano.png
│   ├── volcano.csv
│   ├── top_feature.pdf
│   ├── top_feature.png
│   └── top_feature.csv
└── reproducibility/
    ├── commands.sh            # argv as run, and the resolved command with every argument
    ├── environment.txt        # Python packages, Rscript path, R, MAST, lme4 versions
    └── checksums.sha256       # tables and figure PDFs; sha256sum -c from outdir
```

Figures come from the vendored `scripts/plots.py` (`plot_volcano`, `plot_box`,
`plot_scatter_fit`), saved by `save_panel` at 60 x 60 mm. No titles; captions
sit in `report.md`. In the mast box each point is one cell; the reference level
is blue, the other red, jitter ±0.2 box widths with `--seed`. `skillkit.py`,
`plots.py`, `theme.py` and `palettes.py` are byte copies of `templates/`.
