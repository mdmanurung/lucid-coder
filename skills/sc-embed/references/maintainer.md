# sc-embed: maintainer notes

Moved from SKILL.md so the agent reads only what it needs to run the script.

## Corpus sources

Row IDs from `docs/clawbio-determinism/parts/*.md`, which give each row's
source file and line.

| Row | Step |
|---|---|
| A-an-04 | `normalize_total(target_sum=1e4)`, `log1p`, HVG with `batch_key` |
| A-an-05 | scVI integration (out of scope) |
| A-an-10 | neighbours, `umap(min_dist=)`, Leiden resolution |
| B-an-06 | normalise, HVG, scale, arpack PCA, Harmony (`max_iter_harmony=20`), kNN, UMAP |
| B-an-07 | Leiden at a set resolution |
| C-an-05 | scale, PCA, neighbours, `umap(random_state=0)`, `leiden(flavor="igraph", n_iterations=2)` |
| C-an-06 | Harmony on PCs replaces `X_pca` |
| C-an-10 | Leiden resolution chosen per analysis, `n_iterations=2` |
| D-an-04 | CCA integration (Seurat, out of scope) |
| D-an-05 | Harmony by donor after PCA |
| D-an-37 | HVG `n_top_genes` with `batch_key`; scVI grid (out of scope) |
| D-an-40 | neighbours on the integrated space, UMAP, Leiden resolution |

Reference skills (`docs/pipeline-skills.md` table): `single-cell-best-practices`
(`normalize_total`, `log1p`, `neighbors`, `umap`, batch-aware HVG). It
integrates with `sce.pp.harmony_integrate`; this skill calls
`harmonypy.run_harmony` directly because the scanpy wrapper transposes
harmonypy 2.x output. `single-cell-recipes` (`references/advanced_snippets.md`,
Harmony variants); `scvi-tools` for the later `--integration scvi` engine.

## ClawBio mechanisms used

IDs from `docs/clawbio-determinism/parts/F_clawbio_patterns.md`.

| ID | Mechanism | Here |
|---|---|---|
| F-01, F-02 | Agent boundary, mandatory run path | "Agent boundary" above |
| F-04 | Bundled demo data | `examples/demo.h5ad`, `examples/make_demo.py` |
| F-05 | Input contract table | "Input contract" |
| F-06, F-07 | Fixed fail strings, `ERROR:` + exit 2, no traceback | `ERRORS` dict and `skillkit`; one test per string |
| F-08, F-09 | Fixed output tree, output-contract test | "Output structure"; the test parses this tree |
| F-10, F-13, F-14 | Fixed plot spec, style, Agg | vendored `plots.py`, `theme.py` |
| F-16, F-17 | Seed as a flag, echoed into provenance | `--seed` in `commands.sh`, `result.json` |
| F-18, F-19, F-20 | `commands.sh`, environment, checksums | `reproducibility/` |
| F-23, F-26 | Parameters documented, closed option sets | parameter table; `--flavor`, `--integration` choices |
| F-25, F-30 | "The model will want to ... Do not", "Do NOT fire when" | "Gotchas", "Trigger" |
| F-27 | One skill, one task; hand off through outputs | `data/embedded.h5ad` feeds annotation and markers |
| F-28 | Golden-value demo test | `tests/test_sc_embed.py` |
| F-33 | Structured result handoff | `chat_summary_lines`, `preferred_artifacts` |

F-03 (demo when no input) is replaced on purpose: the demo runs only when the
user asks for it.

## Running and testing

From the repository root, in the pinned pixi `dev` env (`pixi.toml`):

```bash
PYTHONDONTWRITEBYTECODE=1 pixi run -e dev \
  python -m pytest -q -p no:cacheprovider skills/sc-embed/tests
```

Rebuild the demo with `pixi run -e dev python skills/sc-embed/examples/make_demo.py`;
its asserts check each design promise, and the golden values in the test then
need a re-check.

## Trigger

**Fire this skill when the user says any of:**
- "normalise, find HVGs, PCA, UMAP and Leiden on my QC'd h5ad"
- "integrate the batches with Harmony and cluster"
- "show the UMAP by batch and by cluster"
- "cluster the cells at resolution 0.8 with seed 0"

**Do NOT fire when:**
- the cells still need QC or doublet removal (use sc-qc first);
- the user wants scVI or scANVI integration (not built yet; see below);
- the question is cell-type labels, marker genes or DE between groups.

## Why this exists

- **Without it**: the agent writes a new scanpy block each time. HVG settings,
  the PC count, the seeds and the Leiden flavor drift, so clusters change
  between runs of the same data.
- **With it**: one tested script with a fixed step order and fixed seeds. Every
  choice is a named argument in `commands.sh`, and a rerun gives the same
  clusters.

## Demo

`examples/make_demo.py` (seed 0) simulates 2 batches x 3 groups x 100 cells
and 300 genes. Genes `G000`-`G059` mark the groups (`obs["true_group"]`).
Batch `b2` scales every gene by its own lognormal(0, 0.8) factor.

- `--demo` (Harmony): 3 clusters of 200 cells. Each cluster is one true group
  and half of each batch.
- `--demo --integration none`: 6 clusters of 94-106 cells, each over 93% one
  batch. The batch shift splits every group in two.

## Fixed plot spec

Figures come from the vendored `scripts/plots.py` and plain matplotlib in the
same theme, saved by `save_panel` as PDF, PNG and source CSV. No titles;
captions sit in `report.md`. Batch and cluster colours come from
`palettes.categorical_palette`, in category order: a colour-blind-safe set
with no repeat up to 23 levels (issue 29). Past 23 levels the 23 colours
cycle: `plots.levels_of` prints one `WARNING: palette:` line per figure, the run
finishes as before issue 29, and the caption of each such figure says "colours
repeat past 23 levels"; legends with more than 6
keys sit right of the panel in columns (`plots.legend_layout`).

- `pca_variance`: variance explained (%) per PC, dashed line at `--n-pcs`.
- `umap_batch`, `umap_cluster`: `plots.plot_embedding(axis_name="UMAP")`,
  rasterised points. Each caption names the PCs and representation, neighbours,
  `min_dist`, seed and integration (house-style `fig.text`).
- `batch_composition`: `plots.plot_composition`, % of each cluster's cells per
  batch.

`scripts/skillkit.py`, `plots.py`, `theme.py` and `palettes.py` are byte copies
of `templates/`; a test fails when they drift.

## Citations

One per method choice.

- Normalise, HVG, scale, PCA and neighbours (scanpy): Wolf, Angerer, Theis
  (2018). SCANPY. Genome Biology 19:15. doi:10.1186/s13059-017-1382-0
- `--integration harmony`: Korsunsky et al. (2019). Fast, sensitive and accurate
  integration of single-cell data with Harmony. Nature Methods 16:1289-1296.
  doi:10.1038/s41592-019-0619-0
- Leiden clustering: Traag, Waltman, van Eck (2019). From Louvain to Leiden:
  guaranteeing well-connected communities. Scientific Reports 9:5233.
  doi:10.1038/s41598-019-41695-z
- UMAP: McInnes, Healy, Melville (2018). UMAP: Uniform Manifold Approximation
  and Projection for Dimension Reduction. arXiv:1802.03426.
  doi:10.48550/arXiv.1802.03426

## Biology-core checks (2026-10-28)

- `--context` is required and opens the report and `chat_summary_lines`.
- A gotcha keeps a mixed batch UMAP at "mixed in the embedding" (house-style
  `claims.strength`); the report lines and captions had no causal wording.
- The status column and gene ids do not apply: the HVG flag stays in the h5ad
  `var`, and every table is keyed by cell or cluster, none by gene.
