# signature-scoring: maintainer notes

Moved from SKILL.md so the agent reads only what it needs to run the script.

## Corpus sources

Reference skills checked against (`docs/pipeline-skills.md`): `decoupler` and
`S/decoupler-enrichment` (`dc.mt.aucell`, its `score_aucell` obsm key).

Row IDs from `docs/clawbio-determinism/parts/*.md`, which give each row's
source file and line.

| ID | What |
|---|---|
| A-an-14 | `sc.tl.score_genes(..., ctrl_size=1000, n_bins=25)`, then per-group means |
| A-an-15 | `score_genes` on OpenTargets GWAS sets, CONTROL_SIZE=1000, N_BINS=25 |
| B-an-24 | composite score from DEGs, per-sample score table |
| C-an-28 | `dc.mt.aucell(adata, net, tmin=3)`, scores from `obsm['score_aucell']` |
| C-an-30 | NNLS IFN scores per donor (out of scope here; per-donor summary kept) |
| D-an-16 | UCell module scores, `maxRank=2000` (the rank cut-off `--n-up` mirrors) |
| D-an-18 | curated gene list (pathway -> gene) averaged per group |
| A-pl-10 | score by group (violin there; box with sample points here, house-style `fig.wilke`) |
| A-pl-11 | score dot-matrix by cell type |
| B-pl-02 | UMAP feature plot, continuous colour |
| PIPELINES.md | "score vs random-gene-set control", the missing standard plot (`docs/clawbio-determinism/PIPELINES.md:119`) |

## ClawBio mechanisms used

IDs from `docs/clawbio-determinism/parts/F_clawbio_patterns.md`.

| ID | Mechanism | Here |
|---|---|---|
| F-01, F-02 | Agent boundary, mandatory run path | "Agent boundary" above |
| F-04 | Bundled demo data | `examples/demo.h5ad`, `examples/demo_gene_sets.tsv`, `examples/make_demo.py` |
| F-05 | Input contract table | "Input contract" |
| F-06, F-07 | Fixed fail strings, `ERROR:` + exit 2, no traceback | `ERRORS` dict, `skillkit.run`; one test per string |
| F-08, F-09 | Fixed output tree, output-contract test | "Output structure"; the test parses this tree |
| F-10, F-13, F-14 | Fixed plot spec, style, Agg | vendored `plots.py`, `theme.py` |
| F-16, F-17 | Seed as a flag, echoed into provenance | `--seed` in `commands.sh`, `result.json` |
| F-18, F-19, F-20 | `commands.sh`, environment, checksums | `reproducibility/` via `skillkit` |
| F-23, F-26 | Values documented, closed option sets | parameter table; `--method` choices; no defaults |
| F-25, F-30 | "The model will want to ... Do not", "Do NOT fire when" | "Gotchas", frontmatter |
| F-27 | One skill, one task | scoring only; group tests hand off to group-tests |
| F-28 | Golden-value demo test | `tests/test_signature_scoring.py` |
| F-33 | Structured result handoff | `chat_summary_lines`, `preferred_artifacts` |

F-03 (demo when no input) is replaced on purpose: the demo runs only when the
user asks for it.

## Running and testing

The demo data come from `examples/make_demo.py` (seed 0): groups `healthy`
(H1-H4) and `disease` (D1-D4), 50 cells per sample, 300 genes. `sig_up`
(G000-G009) is 4-fold up in disease cells; `sig_null` (G010-G019) is flat and
lists `GMISSING`, absent from the data. The demo finds 10 of 10 and 10 of 11
genes, reports `GMISSING`, and gives `beats_random` sig_up true
(`p_empirical` 1/51) and sig_null false. Every disease sample's sig_up mean is
above every healthy one. AUCell with `--n-up 30` gives the same verdicts.

The random-set control is expression-binned, as `sc.tl.score_genes` bins its
control genes (Tirosh et al. 2016): `--n-bins` (scanpy 1.12.4 default 25) cuts
genes by mean `X` and each random gene comes from the bin of one signature
gene. The earlier uniform draw is gone; `p_empirical` and `beats_random` were
re-checked against the demo goldens in the tests.

From the repository root, in the pinned pixi `dev` env (`pixi.toml`):

```bash
PYTHONDONTWRITEBYTECODE=1 pixi run -e dev \
  python -m pytest -q -p no:cacheprovider skills/signature-scoring/tests
```

## Fixed plot spec

Figures are saved by `save_panel` as PDF, PNG and source CSV, 60 mm high. No
titles; captions sit in `report.md`.

- `score_by_group_<set>` (`plots.plot_box`): one point per sample over a box
  without outliers, jittered ±0.2 box widths (`--seed`). Under 10 samples in
  any group (`plots.FEW_POINTS`) the box gives way to a bar at the median, and
  the caption opens "Dot plot" instead of "Box plot". The y title names the set
  and the unit (`a.u.` for score_genes, `AUC` for AUCell). Groups in
  `--group-col` order, coloured Paul Tol bright in that order. Width 40 mm plus
  20 mm per group.
- `score_umap_<set>` (matplotlib in the house theme, since `plot_embedding`
  takes only a categorical palette): cells at `X_umap`, colour the per-cell
  score on `plots.grey_to_red`, highest drawn last, rasterised; axes "UMAP 1"
  and "UMAP 2". Only when `X_umap` exists. The caption says the UMAP is the
  input's, made upstream.
- `random_control`: per set, the random sets' spreads as grey jittered points
  and the signature's spread as a red diamond (`#B2182B`).

`scripts/skillkit.py`, `plots.py`, `theme.py` and `palettes.py` are byte copies
of `templates/`; a test fails when they drift.

## Biology-core checks (2026-10-28)

- `--context` is required and opens the report and `chat_summary_lines`.
- `random_control.tsv` keeps every listed set with a `status`; sets under
  `--min-genes` are `not_tested` rows instead of stopping the run, which now
  stops only when every set is short. Per-cell and per-sample tables get none.
- Gene ids do not apply: no output table is keyed by gene (sets are the
  features), so there is no `--gene-id-col`. `--reference` stays.
- Compatible inputs do not apply: one h5ad, one gene-set file.
- Claim wording: a gotcha says a score is associated with a group, not a driver.

## Citations

One per method choice.

- `--method score_genes` and the expression-binned random control: Tirosh et
  al. (2016). Dissecting the multicellular ecosystem of metastatic melanoma by
  single-cell RNA-seq. Science 352:189-196. doi:10.1126/science.aad0501
- `sc.tl.score_genes`: Wolf, Angerer, Theis (2018). SCANPY: large-scale
  single-cell gene expression data analysis. Genome Biology 19:15.
  doi:10.1186/s13059-017-1382-0
- `--method aucell` (AUCell): Aibar et al. (2017). SCENIC: single-cell
  regulatory network inference and clustering. Nature Methods 14:1083-1086.
  doi:10.1038/nmeth.4463
- `dc.mt.aucell`: Badia-i-Mompel et al. (2022). decoupleR: ensemble of
  computational methods to infer biological activities from omics data.
  Bioinformatics Advances 2:vbac016. doi:10.1093/bioadv/vbac016
