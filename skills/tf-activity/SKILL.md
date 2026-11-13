---
name: tf-activity
description: >-
  TF or pathway activity from a prior-knowledge network (CollecTRI, PROGENy or
  any source-target-weight TSV) with decoupler 2.x ULM or MLM. Two inputs: a
  log-normalised single-cell h5ad (score each cell, then each group against the
  rest) or a DE table (score one contrast's gene statistic). Writes an activity
  table, the sources dropped under tmin, a heatmap and violin plot (cells) or a
  bar plot (contrast), a report and a reproducibility bundle. Fire on "TF
  activity", "transcription factor activity", "CollecTRI", "PROGENy", "pathway
  activity", "decoupler ulm", "decoupler mlm", "which TFs drive this contrast".
  Do NOT fire for gene-set over-representation or GSEA (fgsea, ORA), for ATAC
  motif deviation or motif enrichment (chromVAR, ArchR, MOCHA), for building or
  downloading the network itself, or for raw counts that are not normalised.
license: MIT
metadata:
  version: "0.1.0"
  domain: transcriptomics
  tags:
    - transcription factor
    - pathway activity
    - decoupler
    - CollecTRI
    - PROGENy
  inputs:
    - name: context
      type: string
      description: species, tissue or cell type, condition and dataset
      required: true
    - name: network
      type: file
      format:
        - tsv
      description: source, target, weight edges, exported once with decoupler
      required: true
    - name: adata
      type: file
      format:
        - h5ad
      description: cell-level AnnData, log-normalised X (--input cells)
      required: false
    - name: de_table
      type: file
      format:
        - tsv
      description: one contrast, gene plus a statistic column (--input contrast)
      required: false
  outputs:
    - name: report
      type: file
      format:
        - md
      description: parameters, summary and captioned figures
    - name: result
      type: file
      format:
        - json
      description: counts, top sources, params, chat summary
  dependencies:
    python: ">=3.11"
    packages:
      - decoupler>=2.0
      - anndata
      - numpy
      - pandas
      - scipy
      - matplotlib
      - plotnine-extra
  demo_data:
    - path: examples/demo.h5ad
      description: synthetic, 3 groups x 60 cells, 300 genes; TF1 active in g1, TF2 in g2
    - path: examples/demo_network.tsv
      description: 8 sources; TF7 and TF8 fall under tmin 5
    - path: examples/demo_de.tsv
      description: Welch t per gene, g1 against g2
  endpoints:
    cli: python scripts/tf_activity.py --input {cells|contrast} --network {network} ... --outdir {outdir}
  trigger_keywords:
    - TF activity
    - CollecTRI
    - PROGENy
    - pathway activity
    - decoupler
---

# TF and pathway activity

You are the dispatcher for **tf-activity**: collect arguments, run the script,
explain its outputs.

## Agent boundary

Run `scripts/tf_activity.py`. Never re-implement the analysis, change a
threshold, or pick a value the user did not give. Ask for an unknown required
argument (grill questions), or run `--demo` only when the user asks.

Read `result.json` and relay `chat_summary_lines` and `preferred_artifacts`.
On `ERROR: ...` (exit 2), tell the user the message and the argument it names.
Never work around it.

## Inputs

Modes: `--input cells` (log-normalised h5ad, at least 2 groups of 2 cells) and
`--input contrast` (DE table with unique `gene` and a stat column). The network
is a source-target-weight TSV the user exports once. Read `references/inputs.md`
for the contract and export code, `references/commands.md` for example commands.

## Parameters (all required; Recommended is the package default)

Ask through the analysis contract `${CLAUDE_PLUGIN_ROOT}/skills/lucid-coder/references/contracts.md`.
Each row is a grill question. Recommend the package default (package, version,
value) from the Package default column; list an alternative only with named
evidence or a yardstick (contracts.md, package-defaults-first). The user answers;
never fill one in.

| Argument | Meaning | Grill question | Package default | Demo-only value |
|---|---|---|---|---|
| `--input` | `cells` or `contrast` | `cells` or `contrast`: score each cell of an h5ad, or one DE contrast? | none: ask | `cells` |
| `--network` | network TSV | Which exported network file (CollecTRI for TFs, PROGENy for pathways)? | none: ask | `examples/demo_network.tsv` |
| `--method` | `ulm` or `mlm` | Univariate (ULM, one source at a time) or multivariate (MLM, sources fitted jointly)? (tut: ULM 41 kai notebooks, MLM 12.) | none: ask | `ulm` |
| `--tmin` | minimum targets per source | How many of a source's targets must be in the data for it to be scored? (tut: kai keeps decoupler's default in all but 2 notebooks.) | decoupler 2.3.1: mt.ulm tmin=5 | `5` |
| `--n-top` | top sources in the figures | How many top sources per group (cells) or in total (contrast) go in the figures? | none: ask | `2` |
| `--reference` | genome build and annotation release of the gene names | Which genome build and annotation were the genes counted against (e.g. `GRCh38, GENCODE 44`)? | none: ask | `synthetic demo genes, no genome build` |
| `--context` | biological context of the data | Species, tissue or cell type, condition and dataset? | none: ask | `synthetic demo: 3 groups x 60 cells, no real tissue` |
| `--seed` | seed | Which seed? (Recorded; no step draws random numbers.) | none: ask | `0` |
| `--adata` (cells) | input h5ad | Which h5ad holds the log-normalised cells? | none: ask | `examples/demo.h5ad` |
| `--groupby` (cells) | obs column of groups | Which obs column holds the clusters or labels? | none: ask | `group` |
| `--rank-method` (cells) | `t-test_overestim_var`, `t-test` or `wilcoxon` | Which test (`t-test_overestim_var`, `t-test` or `wilcoxon`) compares each group's cell scores with the rest? (tut: `t-test_overestim_var` in 11 of 11 kai notebooks; context only.) | decoupler 2.3.1: tl.rankby_group method=t-test_overestim_var | `t-test_overestim_var` |
| `--limit` (cells) | heatmap colour saturation | At which absolute mean activity should the heatmap colours saturate? | none: ask | `3` |
| `--de-table` (contrast) | DE table | Which DE table holds the contrast? | none: ask | `examples/demo_de.tsv` |
| `--stat-col` (contrast) | statistic column | Which column to score: the Wald or t `stat`, or `log2_fc`? (tut: `stat` in all 11 kai notebooks that name a column; log fold change in 2.) | none: ask | `stat` |
| `--contrast` (contrast) | contrast label | What label names this contrast in the tables? | none: ask | `g1_vs_g2` |
| `--outdir` | new output directory | Which new directory gets the outputs? It must not exist. | none: ask | `tf_activity_demo` |

The last column is **demo-only, not defaults**. `--demo` pins the cells values;
`--demo --input contrast` pins the contrast values; only `--outdir` and `--input`
may join `--demo`. Arguments marked (cells) or (contrast) are required in that
mode and refused in the other.

## Workflow (fixed order)

1. **Validate** arguments, the mode's arguments and the network; bad input gives `ERROR: <message>`, exit 2.
2. **Load** the cells or the DE table (checks in `references/inputs.md`).
3. **Prune** sources with fewer than `--tmin` targets in the data to
   `sources_dropped.tsv`. None left stops the run (`no_sources`).
4. **Score** with `dc.mt.ulm` or `dc.mt.mlm` (`tmin=--tmin`): cells, per cell
   then each group against the rest; contrast, one score per source, BH across sources.
5. **Pick top sources**: cells, the first `--n-top` per group by `stat`;
   contrast, the `--n-top` by absolute score.
6. **Draw** the heatmap and violin plot (cells) or the bar plot (contrast).
7. **Write** report, result, reproducibility bundle.

Read `references/scoring.md` for prune counts, p-value details and table columns.

## Output structure

Every network source has a row in `activity.tsv`: `tested`, or `not_tested` with
NA statistics (never 0) under `--tmin`. Figures use only `tested` rows.

```
outdir/
├── report.md                  # params, summary, figures with captions
├── result.json                # counts, top sources, params, chat summary
├── tables/
│   ├── activity.tsv
│   └── sources_dropped.tsv
├── figures/
│   ├── activity_heatmap.pdf   # (cells)
│   ├── activity_heatmap.png   # (cells)
│   ├── activity_heatmap.csv   # (cells)
│   ├── activity_violin.pdf    # (cells)
│   ├── activity_violin.png    # (cells)
│   ├── activity_violin.csv    # (cells)
│   ├── activity_bar.pdf       # (contrast)
│   ├── activity_bar.png       # (contrast)
│   └── activity_bar.csv       # (contrast)
└── reproducibility/
    ├── commands.sh            # argv as run, resolved command with every argument
    ├── environment.txt        # Python and package versions
    └── checksums.sha256       # tables, figure PDFs; sha256sum -c from outdir
```

## Gotchas

- **Do not download CollecTRI or PROGENy inside the run.** The run is offline;
  export the network once (`references/inputs.md`) and pass the file,
  so the run records which network it used.
- **Do not pick PROGENy `top=500` or `5000` from a tutorial.** kai uses both and
  it changes every score. Ask, and put the value in the network file name (tut: 500 in 6 kai notebooks, 5000 in 8).
- **Do not lower `--tmin`** when a favourite TF lands in `sources_dropped.tsv`.
  Few targets give an unstable score; report it as dropped, ask before a rerun.
- **Do not read per-cell p-values as group significance.** Cells are the unit
  only when the condition was assigned to each cell (a per-cell perturbation);
  otherwise the donor is the unit, and cells-mode p-values only rank sources
  within a dataset. Condition effects go through pseudobulk-de, then
  `--input contrast`.
- **Do not read a ULM or MLM score as a probability** that the TF is active. It
  is a t-value of the target regression, signed by the network weights; an
  active source need not change every target.
- **Do not call a target outside the data "not regulated".** Non-detection is not
  absence: the gene was filtered or never measured, so it is "not tested";
  `n_matched` counts the targets that were.
- **Do not score a DE table's `padj` or `-log10(p)` column.** Score a signed
  statistic (`stat` or `log2_fc`), as the user chose; an unsigned column cannot
  say activated or repressed.
- **Do not say a top TF "drives", "causes" or "regulates" the contrast or
  cluster.** Activity is inferred from targets' expression and a prior network,
  not measured; say "predicted higher" or "scored higher" and "associated with"
  the group (`claims.strength`). Causation needs a perturbation.
- **Do not call a positive score "TF expression is up".** The score comes from the
  targets' values and signed weights; the TF's own transcript is not used.
- **Do not feed scaled or raw-count data** past the `does not look log-normalised`
  error. Ask for the log matrix. An h5ad whose `X` is scaled and
  whose `.raw` holds the log values fails here: old decoupler read `.raw`
  silently, but this script reads `X` only (tut: 12 of 2,845 kai notebooks pass `use_raw=False`).
- **Do not fill in a missing argument** with a "standard" value (ulm, tmin 5, the
  corpus `t-test_overestim_var`). Ask, or run `--demo` only when the user asked.

## Maintainer notes

Corpus sources, ClawBio mechanisms, tests, citations and the plot spec: `references/maintainer.md` (not needed to run the script).
