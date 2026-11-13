# variance-partition: output tables and result.json

Moved from SKILL.md. Read it when you explain a table or `result.json` key.

## Table details

`variance_fractions.tsv` has one row per input gene, sorted by gene symbol:
`gene_symbol`, `gene_id`, the terms in formula order, Residuals, `status`. A
tested row sums to 1. `status` (house-style `data.status`) is `tested`, or
`not_detected` (zero everywhere) or `not_tested` (under `--min-frac`) with NA
fractions; `status_counts` in `result.json` counts each. The summary table and
figures use tested genes only. `summary.tsv` is sorted by median fraction
descending. `cancor.tsv` keeps formula order on both axes.


The `result.json` keys are listed in the tree below.

The full tree with per-file comments:

```
outdir/
├── report.md                  # params, summary, figures with captions
├── result.json                # n_samples, n_donors, n_genes, status_counts, gene_id_col (--adata), dropped_samples, context, reference, top_covariate, median_fractions, max_cancor, top_genes, params, seed, chat_summary_lines, preferred_artifacts
├── tables/
│   ├── variance_fractions.tsv # gene_symbol, gene_id, one column per term, Residuals, status
│   ├── summary.tsv            # term, median_fraction, mean_fraction
│   └── cancor.tsv             # term x term canonical correlations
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
    ├── commands.sh            # argv as run, and the resolved command with every argument
    ├── environment.txt        # Python packages; R, variancePartition, limma, edgeR, lme4
    └── checksums.sha256       # tables and figure PDFs; sha256sum -c from outdir
```


