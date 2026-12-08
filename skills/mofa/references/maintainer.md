# mofa: maintainer notes

Moved from SKILL.md so the agent reads only what it needs to run the script.

## Corpus sources

Row ID from `docs/clawbio-determinism/parts/C_disease.md:40`, which gives each
step's source file and line.

| Row | Procedure |
|---|---|
| C-an-32 | `create_mofa` on a long table of four views (rna, adt, olink, tf) |
| C-an-32 | `data_opts$scale_views <- TRUE` |
| C-an-32 | `model_opts$num_factors <- 6`, default likelihoods (gaussian) |
| C-an-32 | `run_mofa(..., use_basilisk = TRUE)`, default training options (no seed set) |
| C-an-32 | `get_factors`, joined to sample metadata |
| C-an-32 | `r2_per_factor` table and `plot_variance_explained(x = "view", y = "factor")` |
| C-an-32 | `glm(value ~ status + age)` per factor, BH (here: one covariate per test) |
| C-an-32 | `ggboxplot` of Factor1 by status with jitter |
| C-an-32 | `plot_weights(nfeatures = 10, scale = TRUE)` per view |

Checked against the public mofaflex documentation, the torch successor of
mofapy2. It seeds training through `TrainingOptions(seed=)`; this skill keeps
mofapy2 and passes `--seed` to `set_train_options(seed=)` the same way.

## ClawBio mechanisms used

IDs from `docs/clawbio-determinism/parts/F_clawbio_patterns.md`.

| ID | Mechanism | Here |
|---|---|---|
| F-01, F-02 | Agent boundary, mandatory run path | "Agent boundary" above |
| F-04 | Bundled demo data | `examples/demo_*.tsv`, `examples/make_demo.py` |
| F-05 | Input contract table | "Input contract" |
| F-06, F-07 | Fixed fail strings, `ERROR:` + exit 2, no traceback | `ERRORS` dict and `skillkit`; one test per string |
| F-08, F-09 | Fixed output tree, output-contract test | "Output structure"; the test parses this tree |
| F-10, F-11, F-13, F-14 | Fixed plot spec, style, Agg | vendored `plots.py`, `theme.py` |
| F-16, F-17 | Seed as a flag, echoed into provenance | `--seed` in `commands.sh`, `result.json` |
| F-18, F-19, F-20 | `commands.sh`, environment, checksums | `reproducibility/`, with thread pins |
| F-23, F-26 | Thresholds documented, closed option sets | parameter table; `--scale-views`, `--convergence`, likelihood choices |
| F-25, F-30 | "The model will want to ... Do not", "Do NOT fire when" | "Gotchas", "Trigger" |
| F-27 | One skill, one task | factor model and one-covariate tests; no covariate regression |
| F-28 | Golden-value demo test | `tests/test_mofa.py` |
| F-33 | Structured result handoff | `chat_summary_lines`, `preferred_artifacts` |

F-03 (demo when no input) is replaced on purpose: the demo runs only when the
user asks for it.

## Biology-core checks (2026-10-28)

Applied: required `--context`; `check_compatible` on sample ids across `--view`
files (`n_shared_ids`; views share samples, not features, so features are not
compared); the factor-mechanism gotcha now cites `claims.strength`. Not applied:
the `status` column, because MOFA models every input feature and `weights.tsv`
already lists each one; gene ids, because view features are generic and
view-prefixed (`rna_001`), not a gene-keyed result.

## Running and testing

From the repository root, in the pinned pixi `dev` env (`pixi.toml`; it holds
the `mofa` feature):

```bash
PYTHONDONTWRITEBYTECODE=1 pixi run -e dev \
  python -m pytest -q -p no:cacheprovider skills/mofa/tests
```

Tested with mofapy2 0.7.5. Regenerate the demo with
`python examples/make_demo.py`; the golden values in the tests change with it.

### Demo

`examples/make_demo.py` (seed 0) writes 60 samples (30 healthy, 30 disease)
and three views: `rna` (200 features), `adt` (40) and `tf` (80). Three factors
are planted, each loading on a random half of a view's features over N(0, 1)
noise: A is shared by all views and is 1.5 higher in disease, B is shared by
rna and adt, and C is specific to tf. `age` is null.

The `--demo` run trains 6 factors; 3 are active at 5%:
- Factor1 (A) explains adt, rna and tf (R² 27.1, 34.0, 33.5%);
- Factor2 (B) explains adt and rna (25.9, 13.9%);
- Factor3 (C) explains tf (25.3%).

Factor4-6 stay below 2% in every view and are flagged, not dropped. Factor1 is
the only factor tied to group (Kruskal-Wallis padj 0.0002); no factor is tied
to age. These are the demo's `--assoc-cols group,age`; the summary line names
the test used (Kruskal-Wallis for group) and the `--assoc-cols` BH family.

`--donor-col` is not part of the demo (60 samples, one per donor). The tests
`test_donor_col_*` pair adjacent samples into donors (`group` is constant within
a pair, `age` is not) to cover the averaging and the `varies_within_donor` error.

## Why this exists

- **Without it**: each analysis hand-scales views, leaves the seed to the
  clock, drops factors silently by an R² cutoff, and reads Factor 1 as "the
  disease factor" from a plot.
- **With it**: one tested script. Every choice is a named argument in
  `commands.sh`, the seed and threads are recorded, low factors are flagged
  but kept, and the group test is in a table with padj.

## Fixed plot spec

Figures are saved by `save_panel` as PDF, PNG and source CSV, with no titles
and no significance stars.

- `variance_explained`: factor x view heatmap, 60 x 60 mm, drawn with
  matplotlib, not `plots.plot_heatmap`. R² is never negative, so it uses the
  sequential `grey_to_red` map from `plots.py`, from 0 to the largest R², in
  place of the house diverging scale. Rows stay in factor order and views in
  name order, not clustered; the caption says so.
- `factor1_vs_factor2`: `plots.plot_embedding` with points enlarged, ticks
  restored and free aspect, coloured by group, 80 x 60 mm; `axis_name="Factor"`
  gives axes "Factor 1" and "Factor 2". The caption names the factor count,
  view scaling and seed.
- `weights_<factor>`: Cleveland dot chart (plots.py has none) of the
  `--n-top-features` largest absolute weights per view, coloured by view, with
  a dashed line at 0. Weights are not rescaled to [-1, 1], unlike the corpus
  `plot_weights(scale = TRUE)`.
- `box_<factor>`: `plots.plot_box`, one jittered point (±0.2, `--seed`) per
  sample, y titled "<factor> score (a.u.)"; under 10 samples in a group it
  draws points and a median, no box. The caption carries the test used for
  the group (Kruskal-Wallis or Spearman) and its padj, or says the group is not
  tested.

Group and view colours come from one fixed Tol list keyed by the sorted labels;
more than 7 groups or views is an error. `scripts/plots.py`, `theme.py`,
`palettes.py` and `skillkit.py` are byte copies of `templates/`; a test fails
when they drift.

## Citations

One per method choice.

- Factor model with per-view likelihoods and variance explained per view:
  Argelaguet et al. (2018). Multi-Omics Factor Analysis. Mol Syst Biol
  14:e8124. doi:10.15252/msb.20178124
- mofapy2 variational inference (`entry_point`, the model this skill trains):
  Argelaguet et al. (2020). MOFA+. Genome Biology 21:111.
  doi:10.1186/s13059-020-02015-1
- BH across the `--assoc-cols` family: Benjamini, Hochberg (1995). Controlling
  the false discovery rate. JRSS B 57:289-300.
  doi:10.1111/j.2517-6161.1995.tb02031.x
