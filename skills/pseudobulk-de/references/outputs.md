# pseudobulk-de: output structure

Moved from SKILL.md. SKILL.md holds the status rule in short form. Read it when you must name a file, a column or a `result.json` key.

`de_results.tsv` has one row per input gene, `gene_id` beside `gene_symbol`.
`status` (house-style `data.status`) is `tested` for the genes passing step 6,
which went to the engine; `n_genes_tested` counts them. A gene the engine could
not fit stays `tested` with NA statistics. A gene filtered by `--min-frac` keeps
NA statistics with `not_detected` (zero in every cell of the kept samples) or
`not_tested`; `status_counts` in `result.json` counts each. Plots use tested
genes only. Tables and results are sorted by `padj`, then gene, NA last.
`pseudobulk_counts.tsv` starts with `gene_id` and `gene_symbol`, the
`--counts` form variance-partition reads; the R engines get a symbol-keyed copy.

```
outdir/
├── report.md                  # params, summary, figures with captions
├── result.json                # n_samples, n_donors, dropped_samples, dropped_by_level, context, reference, n_genes_tested, status_counts, gene_id_col, n_significant, top_genes, params, engine, seed, chat_summary_lines, preferred_artifacts
├── tables/
│   ├── pseudobulk_counts.tsv  # gene_id, gene_symbol, then kept samples: summed raw counts of tested genes
│   ├── sample_meta.tsv        # one row per kept sample, design terms
│   └── de_results.tsv         # gene_symbol, gene_id, base_mean, log2_fc, lfc_se, stat, pvalue, padj, status, significant
├── figures/
│   ├── sample_pca.pdf
│   ├── sample_pca.png
│   ├── sample_pca.csv
│   ├── pvalue_hist.pdf
│   ├── pvalue_hist.png
│   ├── pvalue_hist.csv
│   ├── ma.pdf
│   ├── ma.png
│   ├── ma.csv
│   ├── volcano.pdf
│   ├── volcano.png
│   ├── volcano.csv
│   ├── top_genes_heatmap.pdf
│   ├── top_genes_heatmap.png
│   └── top_genes_heatmap.csv
└── reproducibility/
    ├── commands.sh            # argv as run, and the resolved command with every argument
    ├── environment.txt        # Python and package versions; R and DESeq2 (r) or dreamlet, variancePartition, limma, edgeR, lme4 (dreamlet)
    └── checksums.sha256       # tables and figure PDFs; sha256sum -c from outdir
```

