# sc-qc: maintainer notes

Moved from SKILL.md so the agent reads only what it needs to run the script.

## Corpus sources

Row IDs from `docs/clawbio-determinism/CATALOGUE.md`, which gives each row's
source file and line.

| Row | What it shows |
|---|---|
| A-an-01 | `calculate_qc_metrics(qc_vars=["mt","ribo"])`, three threshold tiers |
| A-an-02 | CellBender before QC (out of scope here) |
| A-an-03 | Scrublet rate from the recovered-cell count |
| B-an-01 | Scrublet per sample, `random_state = 3030` |
| B-an-02 | mito < 10, genes 200-5000, drop `predicted_doublet` |
| C-an-01 | `min_genes = 200`, `MT-` flag |
| C-an-02 | Scrublet per 10x file, keep `== FALSE` |
| C-an-03 | DoubletDetection instead of Scrublet (not used) |
| D-an-02 | Scrublet per sample, drop called doublets |
| D-an-03 | Hard thresholds, drawn as lines on the QC plot |
| D-an-34 | Per-sample MAD outliers (`upper_thresh`, 3 MADs) |
| D-an-35 | Scrublet per sample in a helper |

The MAD rule mirrors the `is_outlier` / `is_upper_outlier` helpers of D-an-34:
two-sided on `log1p` counts and genes (5 MADs), upper on mito (3 MADs). One
change: that source thresholds mito on `log1p_total_counts_mt`; this skill uses
`pct_counts_mito`, so the limit reads as a percentage. D-an-35's cluster-level
BH doublet test is not ported.

Reference skills (`docs/pipeline-skills.md` table): `single-cell-rna-qc`
(`detect_outliers_mad`, median ± n MADs on counts, genes and % mito; it pools
all cells and works on the raw scale, where this skill runs per sample on
`log1p` with upper-only mito) and `single-cell-best-practices`
(`sc.pp.scrublet(adata, batch_key="sample")`, the per-sample call used here).

## ClawBio mechanisms used

IDs from `docs/clawbio-determinism/parts/F_clawbio_patterns.md`.

| ID | Mechanism | Here |
|---|---|---|
| F-01, F-02 | Agent boundary, mandatory run path | "Agent boundary" above |
| F-04 | Bundled demo data | `examples/demo.h5ad`, `examples/make_demo.py` |
| F-05 | Input contract table | "Input contract" |
| F-06, F-07 | Fixed fail strings, `ERROR:` + exit 2, no traceback | `ERRORS` dict; one test per string |
| F-08, F-09 | Fixed output tree, output-contract test | "Output structure"; the test parses this tree |
| F-10, F-11, F-13, F-14 | Fixed plot spec, thresholds drawn, style, Agg | "Fixed plot spec"; vendored `theme.py` |
| F-16, F-17 | Seed as a flag, echoed into provenance | `--seed` in `commands.sh`, `result.json` |
| F-18, F-19, F-20 | `commands.sh`, environment, checksums | `reproducibility/` |
| F-23, F-26 | Thresholds documented, closed option sets | parameter table; `--mode` choices; no defaults |
| F-25, F-30 | "The model will want to ... Do not", "Do NOT fire when" | "Gotchas", "Trigger" |
| F-27 | One skill, one task | stops at the filtered h5ad; normalisation is the next skill |
| F-28 | Golden-value demo test | `tests/test_sc_qc.py` |
| F-33 | Structured result handoff | `chat_summary_lines`, `preferred_artifacts` |

F-03 (demo when no input) is replaced on purpose: the demo runs only when the
user asks for it.

## Running and testing

From the repository root, in the pinned pixi `dev` env (`pixi.toml` pins
scanpy 1.12.4):

```bash
PYTHONDONTWRITEBYTECODE=1 pixi run -e dev \
  python -m pytest -q -p no:cacheprovider skills/sc-qc/tests
```

A demo run takes about a minute on this HPC, mostly numba compiling scanpy's
QC kernels. Scrublet output can shift across scanpy versions; the goldens are
for scanpy 1.12.4.

## Trigger

**Fire this skill when the user says any of:**
- "QC my scRNA-seq h5ad and remove doublets"
- "filter cells with more than 10% mito and fewer than 200 genes"
- "flag outlier cells at 3 MADs per sample"
- "run Scrublet per sample"

**Do NOT fire when:**
- the task is ambient RNA removal (CellBender, SoupX) or empty-droplet calling;
- the data are already filtered and the user wants normalisation, HVGs,
  embedding, clustering or annotation;
- the samples are bulk RNA-seq libraries.

## Why this exists

- **Without it**: the agent writes fresh QC code each time. Thresholds drift,
  Scrublet runs on the pooled object or without a seed, and one global cutoff
  hides a shallow sample.
- **With it**: one tested script with fixed steps, fixed file names and fixed
  figures. Every threshold is a named argument in `commands.sh`.

## Demo

`examples/make_demo.py` (seed 0) builds 3 samples (`S1`-`S3`, median 2500, 1500
and 4000 UMIs) of 345 cells and 533 genes (13 `MT-`, 20 `RPS`/`RPL`). Each sample
has 300 good cells from 5 populations, 20 low-quality cells (12% of the library,
40% mito) and 25 heterotypic doublets. `obs["planted"]` holds the truth.

`n_failed_qc` and `n_doublets` overlap (`n_failed_and_doublet`); the summary
reports the overlap and the total removed. A zero MAD for a sample and metric is
listed in `result.json` `zero_mad` and the report.

With `--demo` (mad 5/5/3, rate 0.08, auto threshold, Scrublet 30 PCs) 877 of 1035 cells are kept
(S1 289, S2 293, S3 295). 86 cells fail QC and Scrublet calls 83 doublets. Every
planted low-quality cell and doublet is removed. 23 good cells also go: the
synthetic mito fraction is so tight that 3 MADs sits near 3.7%. With
`--mode fixed` (genes 200-2500, counts >= 500, mito <= 10%) all 900 good cells
are kept.

## Fixed plot spec

Plain matplotlib in the vendored `theme.py`, saved by `save_panel` as PDF, PNG
and source CSV; the mito colour scale is `plots.grey_to_red`. No titles; a
sample name sits in the corner of each facet; captions are in `report.md`.

- `qc_violins`: genes and counts (log y) and % mito, one violin per sample,
  before filtering; each sample's limits as dashed segments.
- `counts_vs_genes`: counts against genes, log axes, one facet per sample with
  shared axes, coloured by % mito, that sample's limits dashed.
- `doublet_scores`: 40 bins from 0 to the highest score, one facet per sample,
  that sample's Scrublet threshold dashed.
- `cells_per_sample`: stacked counts per sample by `fate`; bar height is the
  count before QC.

`scripts/skillkit.py`, `plots.py`, `theme.py` and `palettes.py` are byte copies
of `templates/`; a test fails when they drift.

## Citations

One per method choice.

- Doublet calls, `sc.pp.scrublet` per sample: Wolock, Lopez, Klein (2019).
  Scrublet: computational identification of cell doublets in single-cell
  transcriptomic data. Cell Systems 8:281-291. doi:10.1016/j.cels.2018.11.005
- QC metrics, `sc.pp.calculate_qc_metrics`: Wolf, Angerer, Theis (2018). SCANPY.
  Genome Biology 19:15. doi:10.1186/s13059-017-1382-0
- `--mode mad`, per-sample MAD outliers on `log1p` counts and genes: Heumos et
  al. (2023). Best practices for single-cell analysis across modalities. Nat Rev
  Genet 24:550-572. doi:10.1038/s41576-023-00586-w

## Biology-core checks (2026-10-28)

- `--context` is required and opens the report and `chat_summary_lines`.
- A gotcha keeps doublets at "predicted" (house-style `claims.strength`); the
  report lines and captions had no causal wording.
- The status column and gene ids do not apply: every table is keyed by cell or
  sample, none by gene.
