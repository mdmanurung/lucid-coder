# Scoring and output details

Read this when explaining a score, a p-value, a dropped source or a table column.

## Prune

Each source's targets present in the data are counted as `n_targets`. In cells
mode a gene counts only when some cell has a nonzero value, because decoupler
drops all-zero genes. Sources under `--tmin` go to `sources_dropped.tsv`. None
left stops the run (`no_sources`). `result.json` reports `n_matched` distinct
network targets in the data out of `n_in_resource` distinct targets (demo: 93 of
99).

## Score

Both modes call `dc.mt.ulm` or `dc.mt.mlm` with `tmin=--tmin`.

- cells: one score per cell and source, then `dc.tl.rankby_group(...,
  reference="rest", method=--rank-method)` per group. `score` is the group
  mean; `stat`, `pvalue`, `padj` are the group-vs-rest test, BH within group.
- contrast: one score per source for the `--stat-col` vector (`empty=False`).
  BH across sources. decoupler returns BH p for ULM and raw p for MLM; the
  script rebuilds the other one (ULM raw p from the t value with genes - 2 df),
  and a test checks `BH(pvalue) == padj` for both.

## Top sources

Cells: the first `--n-top` per group by `stat` (most active against the rest).
Contrast: the `--n-top` by absolute score.

## Tables

`activity.tsv` columns: cells `source, group, score, stat, pvalue, padj,
status, n_targets`, sorted by group (category order), then `stat` descending,
then source; contrast `source, contrast, score, pvalue, padj, status,
n_targets`, sorted by score descending, then source. Every network source has a
row: scored sources have `status` `tested`; sources under `--tmin` follow as one
`not_tested` row each, sorted by source, with NA group, statistics and p-values
(never 0). Figures use only `tested` rows. `result.json` `status_counts` counts
sources per status. `sources_dropped.tsv` is `source, n_targets`, sorted by
source.

`result.json` keys: input, n_cells or n_genes, n_sources_scored,
n_sources_dropped, status_counts, n_matched, n_in_resource, top_sources, method,
seed, params, context, reference, chat_summary_lines, preferred_artifacts.
