# gene-programs: maintainer notes

Moved from SKILL.md so the agent reads only what it needs to run the script.

## Corpus sources

Row IDs from `docs/clawbio-determinism/parts/*.md`, which give each row's
source file and line.

| ID | What |
|---|---|
| C-an-29 | NMF gene programs, usage tables, starCAT and Spectra |
| B-an-28 | NMF projection of CD4 T programs, top-20 genes per factor |
| D-an-20 | GP discovery (flashier EBMF), L cells × GP, F genes × GP |
| D-an-22 | NMF/topic-model fit with a fixed seed, structure plots |
| D-an-23 | One-vs-rest AUC of GP loading per group |
| D-an-24 | Active cell: loading / per-GP max > 0.1 |
| D-an-21, D-an-25 | Fixed-loading projection; activation shift (out of scope here) |
| D-pl-28 | GP × group mean loading heatmap |
| D-pl-29 | Structure plot of GP usage per cell by group |
| D-pl-30 | AUC swarm per GP by lineage |
| D-pl-34 | Row-centred mean-activity heatmap |

Checked against the reference skills `cnmf` and `hdwgcna` (`docs/pipeline-skills.md`
table) and the cNMF paper (Kotliar et al. 2019, below). The engine follows cNMF's steps:
`n_iter` replicates (here `--n-replicates`; cnmf advises 100-200 for real
data), Frobenius loss (cnmf's default `beta_loss`), the local-density filter
(`density_threshold`) and the z-scored `gene_spectra_score`. hdWGCNA builds
co-expression modules on metacells, a different model; its kME and hub genes
are not computed here.

## ClawBio mechanisms used

IDs from `docs/clawbio-determinism/parts/F_clawbio_patterns.md`.

| ID | Mechanism | Here |
|---|---|---|
| F-01, F-02 | Agent boundary, mandatory run path | "Agent boundary" above |
| F-04 | Bundled demo data | `examples/demo.h5ad`, `examples/make_demo.py` |
| F-05 | Input contract table | "Input contract"; unique ids, `--reference` in `result.json` |
| F-06, F-07 | Fixed fail strings, `ERROR:` + exit 2, no traceback | `ERRORS` dict, `skillkit.run`; one test per string |
| F-08, F-09 | Fixed output tree, output-contract test | "Output structure"; the test parses this tree |
| F-10, F-11, F-13, F-14 | Fixed plot spec, thresholds drawn, style, Agg | vendored `plots.py`, `theme.py`; AUC 0.5 line |
| F-16, F-17 | Seed as a flag, echoed into provenance | `--seed` in `commands.sh`, `result.json` |
| F-18, F-19, F-20 | `commands.sh`, environment, checksums | `reproducibility/` via `skillkit` |
| F-23, F-26 | Thresholds documented, no defaults | parameter table |
| F-25, F-30 | "The model will want to ... Do not", "Do NOT fire when" | "Gotchas", frontmatter |
| F-27 | One skill, one task | programs at one k; no k sweep, no donor-level tests |
| F-28 | Golden-value demo test | `tests/test_gene_programs.py` |
| F-33 | Structured result handoff | `chat_summary_lines`, `preferred_artifacts` |

F-03 (demo when no input) is replaced on purpose: the demo runs only when the
user asks for it.

## Running and testing

The engine re-implements cNMF's consensus with sklearn instead of depending on
the `cnmf` package: cNMF writes a file tree per run and drives its own
multiprocessing, which fights the fixed output tree and single-thread pinning.
BLAS and OpenMP run on one thread (`threadpoolctl`), so reruns give identical
tables. Ceilings: the pairwise distance matrix is `(k·n-replicates)²` and NMF
cost grows with cells × HVGs × replicates; subsample cells upstream if a run is
too slow.

The demo data come from `examples/make_demo.py` (seed 0): groups `g1`-`g3`, 60
cells each, 300 genes. `G000`-`G009` are planted program P1 (mostly in `g1`),
`G010`-`G019` P2 (`g2`), `G020`-`G029` P3 (`g3`), `var["program_of"]`. With the
demo values all 60 replicate components pass the filter, 20 per program, and the
top 10 genes of `GP1`, `GP2`, `GP3` are exactly P2, P1, P3; each program's best
group has AUC 1.

From the repository root, in the pinned pixi `dev` env (`pixi.toml`):

```bash
PYTHONDONTWRITEBYTECODE=1 pixi run -e dev \
  python -m pytest -q -p no:cacheprovider skills/gene-programs/tests
```

## Citations

One per method choice. scikit-learn (`NMF`, `KMeans`) is Pedregosa et al.
(2011), JMLR 12:2825-2830, which has no DOI.

- Consensus NMF (replicates, density filter, consensus spectra,
  `gene_spectra_score`): Kotliar et al. (2019). Identifying gene expression
  programs of cell-type identity and cellular activity with single-cell RNA-Seq.
  eLife 8:e43803. doi:10.7554/eLife.43803
- NMF with Frobenius loss: Lee, Seung (1999). Learning the parts of objects by
  non-negative matrix factorization. Nature 401:788-791. doi:10.1038/44565
- `solver="cd"`: Cichocki, Phan (2009). Fast local algorithms for large scale
  nonnegative matrix and tensor factorizations. IEICE Trans Fundam E92-A:708-721.
  doi:10.1587/transfun.E92.A.708
- `--hvg-flavor seurat`: Satija et al. (2015). Spatial reconstruction of
  single-cell gene expression data. Nat Biotechnol 33:495-502.
  doi:10.1038/nbt.3192
- `--hvg-flavor cell_ranger`: Zheng et al. (2017). Massively parallel digital
  transcriptional profiling of single cells. Nat Commun 8:14049.
  doi:10.1038/ncomms14049
- `normalize_total`, `log1p`, `highly_variable_genes`: Wolf, Angerer, Theis
  (2018). SCANPY. Genome Biology 19:15. doi:10.1186/s13059-017-1382-0
- One-vs-rest AUC: Hanley, McNeil (1982). The meaning and use of the area under
  a receiver operating characteristic (ROC) curve. Radiology 143:29-36.
  doi:10.1148/radiology.143.1.7063747
- Stability silhouette: Rousseeuw (1987). Silhouettes: a graphical aid to the
  interpretation and validation of cluster analysis. J Comput Appl Math
  20:53-65. doi:10.1016/0377-0427(87)90125-7

## Biology-core checks (2026-10-28)

- `--context` is required and opens the report and `chat_summary_lines`.
- `gene_loadings.tsv` keeps every input gene: a gene with no counts gets one
  `not_detected` row with NA program and score; `status_counts` (per gene) in
  `result.json`. Figures and `top_genes.tsv` use scored genes only.
- Gene ids: required `--gene-id-col` (or `none`); `check_gene_ids` runs before
  any analysis and replaces the `var_names` uniqueness check, so a duplicated
  symbol with two ids stops as ambiguous. `gene_id` sits beside `gene` in
  `gene_loadings.tsv` and `top_genes.tsv`; the `gene` column keeps its name.
  The demo's `var["gene_ids"]` comes from `examples/make_demo.py`; X and the
  goldens are unchanged.
- A gotcha keeps claims at "associated with" (house-style `claims.strength`).
- `check_compatible` does not apply: one input.
