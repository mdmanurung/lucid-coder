# variance-partition: maintainer notes

Moved from SKILL.md so the agent reads only what it needs to run the script.

## Fixed plot spec

Figures are matplotlib in the house theme, saved by `save_panel` as PDF, PNG
and source CSV. No titles; captions sit in `report.md`. Colours follow the
corpus (E-pl-01): `categorical_palette` for the terms in `sortCols` order (the corpus used Set1, which is not colour-blind safe), grey85
for Residuals.

- `variance_violin`: `plotVarPart` redrawn; one violin per term of percent
  variance explained over all genes, with a quartile box; y from 0 to 100.
- `percent_bars`: `plotPercentBars` redrawn; stacked horizontal bars for the top
  genes of each term, grouped by the term they top; a gene topping two terms is
  drawn once.
- `cancor_heatmap`: `plotCorrMatrix` redrawn with `plot_heatmap` (limit 1);
  canonical correlations lie in [0, 1], white to red. Rows and columns keep
  formula order (not clustered); the caption says so.

`scripts/skillkit.py`, `plots.py`, `theme.py` and `palettes.py` are byte copies
of `templates/`; a test fails when they drift.

## Corpus sources

Row IDs from `docs/clawbio-determinism/parts/*.md`, which give each row's
source file and line.

| ID | What |
|---|---|
| C-an-41 | covariate selection, then `fitExtractVarPartModel`, `plotVarPart` |
| E-an-06 | `fitVarPart(res.proc, form)`; form `~ (1|SubID) + (1|poolID) + (1|Sex) + scale(Age) + (1|Dx)` |
| E-an-16 | edgeR counts, `filterByExpr`, varpart per cell type |
| E-an-07 | gene-level variance fractions as a table joined to gene features |
| D-an-29 | variance partition of program loadings (eta^2) |
| — (dreamlet_analysis, `Nathan_NatImm_2021.Rmd`) | `canCorPairs(form, colData(pb))`, `plotCorrMatrix(C)` |
| — (dreamlet_analysis, `Nathan_NatImm_2021.Rmd`) | `fitExtractVarPartModel(cobj, form, colData(pb))` |
| E-pl-01, C-pl-15 | `plotVarPart(sortCols(res.vp))`, Set1 + grey85 |
| E-pl-02 | `plotPercentBars(vp[i,])`, genes by `which.max` per column |

API checked against the `dreamlet` reference skill ("Variance partitioning",
"fitVarPart") and the dreamlet vignette: `fitVarPart` runs
`fitExtractVarPartModel` per cell type on `processAssays` output; this skill has
one matrix, so it calls `voomWithDreamWeights`, then `fitExtractVarPartModel`.

## ClawBio mechanisms used

IDs from `docs/clawbio-determinism/parts/F_clawbio_patterns.md`.

| ID | Mechanism | Here |
|---|---|---|
| F-01, F-02 | Agent boundary, mandatory run path | "Agent boundary" above |
| F-04 | Bundled demo data | `examples/demo_*.tsv`, `examples/make_demo.py` |
| F-05 | Input contract table | "Input contract" |
| F-06, F-07 | Fixed fail strings, `ERROR:` + exit 2, no traceback | `ERRORS` dict, `skillkit.run`; one test per string |
| F-08, F-09 | Fixed output tree, output-contract test | "Output structure"; the test parses this tree |
| F-10, F-11, F-13, F-14 | Fixed plot spec, thresholds drawn, style, Agg | vendored `plots.py`, `theme.py` |
| F-16, F-17 | Seed as a flag, echoed into provenance | `--seed` in `commands.sh`, `result.json`, `set.seed` in R |
| F-18, F-19, F-20 | `commands.sh`, environment, checksums | `reproducibility/` via `skillkit` |
| F-23, F-26 | Thresholds documented, closed option sets | parameter table; formula grammar; no defaults |
| F-25, F-30 | "The model will want to ... Do not", "Do NOT fire when" | "Gotchas", frontmatter |
| F-27 | One skill, one task | variance fractions only; DE hands off to pseudobulk-de |
| F-28 | Golden-value demo test | `tests/test_variance_partition.py` |
| F-33 | Structured result handoff | `chat_summary_lines`, `preferred_artifacts` |

F-03 (demo when no input) is replaced on purpose: the demo runs only when the
user asks for it.

## Running and testing

The demo data come from `examples/make_demo.py` (seed 0): 12 donors, `ctrl` and
`stim` each, 24 samples, 120 genes, negative binomial counts. `G000`-`G019` are
donor-driven, `G020`-`G039` condition-driven, `G040`-`G059` pure noise; the
rest carry a moderate donor effect. `rin` has no effect. The demo keeps all 24
samples and 120 genes. Donor has the largest median fraction (0.606), then
Residuals (0.200), rin, condition. The top 5 genes for donor, condition and
Residuals all come from their planted blocks. donor and rin correlate at 0.761,
under the demo `--max-cancor 0.9`, because rin varies per sample while each
donor has two samples.

The R engine needs Rscript from `RSCRIPT` or `PATH`; the pixi `bioc-de` and
`dev` envs (`pixi.toml`) put one on `PATH` with variancePartition and edgeR. Each
R start loads variancePartition, which can take minutes on a shared filesystem.

From the repository root, in the pinned pixi `dev` env (`pixi.toml`):

```bash
PYTHONDONTWRITEBYTECODE=1 pixi run -e dev \
  python -m pytest -q -p no:cacheprovider skills/variance-partition/tests
```

## Reference skills

Calls and gotchas agree with the `dreamlet` reference skill (`fitVarPart`,
`plotVarPart`, `plotPercentBars`; dreamlet runs variancePartition
per cell type on voom weights, as this script does on one cell type).

## Biology-core checks (2026-10-28)

From `docs/pipeline-skills.md` "Biology-core checks". Applied:

- context: required `--context`, first line of the report and `chat_summary_lines`.
- status: `variance_fractions.tsv` keeps every input gene; genes under
  `--min-frac` get `not_detected` (zero everywhere) or `not_tested` with NA
  fractions. Medians, top genes and figures use tested genes only.
- donors: `--counts` mode takes `--donor-col` (a `--meta` column) and runs
  `check_replication` as `--adata` does; `n_donors` is no longer null.
- gene ids: `--counts` must start with `gene_id`, `gene_symbol` (fixed ERROR);
  `demo_counts.tsv` was regenerated by `examples/make_demo.py` with the same
  counts. An all-empty `gene_id` column means no ids. `--adata` takes a required
  `--gene-id-col`. `check_gene_ids` replaces `check_unique` on gene names. The
  R side is unchanged: `run_r` still writes a symbol-keyed `counts.tsv`, and the
  `gene_id` column joins the fractions in Python.
- claim wording: one gotcha says a fraction is attribution, not a cause.

Not applied: compatible inputs (`--counts` and `--meta` are joined on sample
ids, already checked by `samples_mismatch`). The description keeps the user
trigger phrase "which covariates drive expression".

## Citations

One per method choice.

- Variance fractions and canonical correlations (`fitExtractVarPartModel`,
  `canCorPairs`): Hoffman GE, Schadt EE (2016). variancePartition: interpreting
  drivers of variation in complex gene expression studies. BMC Bioinformatics
  17:483. doi:10.1186/s12859-016-1323-z
- `--voom yes` (`voomWithDreamWeights`): Hoffman GE, Roussos P (2021). dream.
  Bioinformatics 37:192-201. doi:10.1093/bioinformatics/btaa687; on voom: Law CW
  et al. (2014). voom. Genome Biol 15:R29. doi:10.1186/gb-2014-15-2-r29
- `--norm-method TMM`: Robinson MD, Oshlack A (2010). A scaling normalization
  method for differential expression analysis of RNA-seq data. Genome Biol
  11:R25. doi:10.1186/gb-2010-11-3-r25
- `calcNormFactors` and `--voom no` (`cpm(log = TRUE)`): Chen Y et al. (2025).
  edgeR v4. Nucleic Acids Res 53:gkaf018. doi:10.1093/nar/gkaf018
- Random-effect fits: Bates D et al. (2015). Fitting linear mixed-effects models
  using lme4. J Stat Softw 67(1). doi:10.18637/jss.v067.i01
