# sc-normalize: maintainer notes

Moved from SKILL.md so the agent reads only what it needs to run the script.

## Corpus sources

Row IDs from `docs/clawbio-determinism/parts/*.md`
(`C_disease.md:12,42`, `E_methods.md:11,27,46`), which give each row's source
file and line.

| Row | Step |
|---|---|
| C-an-04 | SCTransform; the Python side is an rpy2 wrapper of R sctransform |
| C-an-34 | dsb on ADT via muon `pt.pp.dsb(..., isotype_controls=, random_state=)`, `dsb` layer into X |
| E-an-03 | voom on pseudobulk (out of scope, pseudobulk-de) |
| E-an-19 | GTestimate (out of scope, R only) |
| E-pl-04 | voom mean-variance trend plot |

Reference skills (`docs/pipeline-skills.md` table): `single-cell-best-practices`
(shifted log via `normalize_total` + `log1p`, and
`sc.experimental.pp.normalize_pearson_residuals`, the two RNA engines here);
`single-cell-recipes` (`references/advanced_snippets.md`, CITE GMM/DSB);
`scvi-tools` for the later scVI engine, not offered yet.

## ClawBio mechanisms used

IDs from `docs/clawbio-determinism/parts/F_clawbio_patterns.md`.

| ID | Mechanism | Here |
|---|---|---|
| F-01, F-02 | Agent boundary, mandatory run path | "Agent boundary" |
| F-04 | Bundled demo data | `examples/demo*.h5ad`, `examples/make_demo.py` |
| F-05 | Input contract table | "Input contract" |
| F-06, F-07 | Fixed fail strings, `ERROR:` + exit 2, no traceback | `ERRORS` dict and `skillkit`; one test per string |
| F-08, F-09 | Fixed output tree, output-contract test | "Output structure"; the test parses this tree |
| F-10, F-13, F-14 | Fixed plot spec, style, Agg | vendored `plots.py`, `theme.py` |
| F-16, F-17 | Seed as a flag, echoed into provenance | `--seed` in `commands.sh`, `result.json` |
| F-18, F-19, F-20 | `commands.sh`, environment, checksums | `reproducibility/` |
| F-23, F-26 | Parameters documented, closed option sets | parameter table; `--method` choices |
| F-25, F-30 | "The model will want to ... Do not", "Do NOT fire when" | "Gotchas", "Agent boundary" |
| F-27 | One skill, one task; hand off through outputs | `data/normalized.h5ad` |
| F-28 | Golden-value demo test | `tests/test_sc_normalize.py` |
| F-33 | Structured result handoff | `chat_summary_lines`, `preferred_artifacts` |

F-03 (demo when no input) is replaced on purpose: the demo runs only when the
user asks for it.

## Running and testing

From the repository root, in the pinned pixi `dev` env (`pixi.toml`):

```bash
PYTHONDONTWRITEBYTECODE=1 pixi run -e dev \
  python -m pytest -q -p no:cacheprovider skills/sc-normalize/tests
```

Demo golden values (`examples/make_demo.py`, seed 0):

- `--demo` (pearson): |Spearman rho| of PC1 with library size 0.2022, below
  the fixed 0.3; `--demo --method log1p` gives 0.9724, above 0.9.
- `--demo --method dsb`: CD3, CD19 and CD14 are above 3.5 in exactly their
  planted group (g1, g2, g3); CD16 and the isotypes stay below 3.5 everywhere.

Rebuild the demo with `pixi run -e dev python skills/sc-normalize/examples/make_demo.py`;
its asserts check each design promise, and the goldens in the test then need a
re-check.

Sparse inputs stay sparse in the diagnostics (issue 31): log1p values and the
counts go to arpack PCA and per-gene mean and variance without a dense copy.
log1p on `kang_2018.h5ad` (24,673 cells x 15,706 genes) peaks at about 1 GB.
Pearson residuals and dsb are dense by nature.

## Citations

One per method choice.

- `--method log1p`, `normalize_total` + `log1p`: Wolf, Angerer, Theis (2018).
  SCANPY. Genome Biology 19:15. doi:10.1186/s13059-017-1382-0
- `--method pearson`: Lause, Berens, Kobak (2021). Analytic Pearson residuals
  for normalization of single-cell RNA-seq UMI data. Genome Biology 22:258.
  doi:10.1186/s13059-021-02451-7
- SCTransform v2, the model pearson approximates (not run here): Choudhary,
  Satija (2022). Comparison and evaluation of statistical error models for
  scRNA-seq. Genome Biology 23:27. doi:10.1186/s13059-021-02584-9
- SCTransform v1 (not run here): Hafemeister, Satija (2019). Normalization and
  variance stabilization of single-cell RNA-seq data using regularized negative
  binomial regression. Genome Biology 20:296. doi:10.1186/s13059-019-1874-1
- `--method dsb`: Mulè, Martins, Tsang (2022). Normalizing and denoising protein
  expression data from droplet-based single cell profiling. Nature
  Communications 13:2099. doi:10.1038/s41467-022-29356-8
- The dsb implementation, `mu.prot.pp.dsb`: Bredikhin, Kats, Stegle (2022).
  MUON: multimodal omics analysis framework. Genome Biology 23:42.
  doi:10.1186/s13059-021-02577-8

## Biology-core checks (2026-10-28)

- `--context` is required and opens the report and `chat_summary_lines`.
- `gene_mean_variance.tsv` has a `status` column: an all-zero feature stays as
  `not_detected` with NA statistics; `result.json` has `status_counts`. Figures
  use tested features only.
- log1p/pearson take a required `--gene-id-col` (`none` writes NA `gene_id`);
  `check_gene_ids` runs before normalising. dsb does not take it: its features
  are antibodies, not genes. `examples/make_demo.py` now writes
  `var["gene_ids"]`; X, obs and var_names are unchanged.
- In an h5ad, `var_names` are unique, so the reachable ambiguous map is one id
  on two symbols (`duplicate gene ids`).
- The depth_pc1 caption says "tracks", not "drives"; a gotcha keeps |rho| at
  "associated with" (house-style `claims.strength`).
- `check_compatible` does not apply: the cells and empty droplets share
  features by a fixed-order check already.
