# Inputs and network export

Read this when checking a user's files or exporting a network.

## Input contract

| Input | Format | Required content | Example |
|---|---|---|---|
| `--network` | TSV | columns `source`, `target`, numeric `weight`; no duplicate source-target pair; other columns ignored | `collectri_human.tsv`; `examples/demo_network.tsv` |
| `--adata` (cells) | `.h5ad` | log-normalised `X` (`normalize_total` + `log1p`); not raw counts, not scaled | sc-embed's `data/embedded.h5ad`; `examples/demo.h5ad` |
| `--groupby` (cells) | obs column | at least 2 groups, each with at least 2 cells | `leiden`, `cell_type`; demo `group` |
| `--de-table` (contrast) | TSV | column `gene`, unique, and the `--stat-col` column; one contrast per file | pseudobulk-de's `tables/de_results.tsv`; `examples/demo_de.tsv` |

Gene names in the data must match the network's `target` names (symbols for
CollecTRI and PROGENy). Rows of the DE table with a missing or non-finite stat
are dropped and counted in the summary. Gene names, cell ids and DE-table genes
must be unique (`skillkit.check_unique`).

## Export a network

The skill does not download. Export each network once with decoupler and pass
the file (needs network access; CollecTRI's licence is academic by default):

```python
import decoupler as dc

dc.op.collectri(organism="human", remove_complexes=False, license="academic").to_csv(
    "collectri_human.tsv", sep="\t", index=False
)
dc.op.progeny(organism="human", top=500, thr_padj=0.05, license="academic").to_csv(
    "progeny_human_top500.tsv", sep="\t", index=False
)
```
