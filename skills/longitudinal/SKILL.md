---
name: longitudinal
description: >-
  Longitudinal mixed models per feature on repeated sample-level values (CLR
  cell-type frequencies, pseudobulk vst or log CPM, signature scores, Olink
  NPX): one lmerTest `lmer(value ~ time + covariates + (1|subject))` per
  feature, the named coefficient tested with Satterthwaite df, BH or Bonferroni
  across features, singular and unconverged fits flagged per feature, subject
  trajectory, forest and p-value figures, a report and a reproducibility bundle.
  Fire on "mixed model per gene over visits", "lmer per cell type with a random
  subject intercept", "does the CLR frequency change over time", "time effect
  across visits per feature", "longitudinal Olink with lme4". Do NOT fire for a
  two-visit paired test without covariates (group-tests), raw counts that need
  pseudobulk DE (pseudobulk-de, dreamlet), compositional models (crumblr,
  scCODA), random slopes or nested random effects, GLMMs, or survival models.
license: MIT
metadata:
  version: "0.1.0"
  domain: statistics
  tags:
    - lme4
    - lmerTest
    - mixed model
    - longitudinal
    - repeated measures
    - satterthwaite
  inputs:
    - name: context
      type: string
      description: species, tissue or cell type, condition and dataset
      required: true
    - name: input
      type: file
      format:
        - tsv
      description: long table, one value per feature, subject and time
      required: true
  outputs:
    - name: report
      type: file
      format:
        - md
      description: parameters, fit counts and captioned figures
    - name: result
      type: file
      format:
        - json
      description: counts, significant, singular and unconverged features, chat summary
  dependencies:
    python: ">=3.11"
    packages:
      - numpy
      - pandas
      - scipy
      - matplotlib
      - plotnine-extra
    r:
      - lme4
      - lmerTest
      - reformulas
      - readr
      - dplyr
      - purrr
      - forcats
      - mice  # --missing impute only
  demo_data:
    - path: examples/demo.tsv
      description: synthetic, 24 subjects x 3 visits, 30 features, 6 planted time effects, 1 singular fit
  endpoints:
    cli: python scripts/longitudinal.py --input {input} --formula ... --outdir {outdir}
  trigger_keywords:
    - mixed model per feature
    - lmer per gene
    - random intercept per subject
    - longitudinal visits
    - time effect over visits
---

# Longitudinal mixed models

You are the dispatcher for **longitudinal**: collect arguments, run the scripts,
explain the outputs.

## Agent boundary

Run `scripts/longitudinal.py`; it calls `scripts/lmer.R` through Rscript. Never
re-implement the model, change a threshold, the formula or the reference time,
or pick a value the user has not given. Ask for any unknown required argument
(these are grill questions);
run `--demo` only when asked.

Then read `result.json` and relay `chat_summary_lines` and `preferred_artifacts`.
Always report singular and unconverged counts. On `ERROR: ...` with exit
2, tell the user the message and the argument it names; never work around it.

## Input contract

`--input` is a long TSV with columns `feature`, `subject`, `time` and numeric
`value` (`examples/demo.tsv`). Every other `--formula` name is a covariate
column; text becomes factors with sorted levels, numbers stay numeric.

One row per feature, subject and time. A row missing
`feature`, `subject`, `time` or `value` is dropped and counted. A missing
covariate stops the run until the user answers `--missing`. Labels are read as
text, so `01` stays `01`. Values are already on the scale to model (CLR, vst, log CPM, NPX); none is
transformed.

Required checks (docs/pipeline-skills.md): unique
(feature, subject, time) rows, fixed-design rank, `(1|subject)` as the unit, no
`--reference`, drops counted per time. Details: `references/checks.md`.

## Parameters (all required; Recommended is the package default)

Ask each row as a grill question via the analysis contract
(`${CLAUDE_PLUGIN_ROOT}/skills/lucid-coder/references/contracts.md`); never
fill one in.

| Argument | Grill question | Package default | Demo-only value |
|---|---|---|---|
| `--context` | Species, tissue or cell type, condition and dataset? It opens the report and the chat summary. | none: ask | `synthetic demo: 24 subjects, 3 visits, 30 features, no real tissue` |
| `--input` | Which TSV holds the values? | none: ask | `examples/demo.tsv` |
| `--formula` | Which fixed covariates beside time? Form `value ~ time + covariates + (1\|subject)`; `a:b` and `a*b` allowed, no other random term. | none: ask | `value ~ time + age + (1\|subject)` |
| `--time-type` | Is time visits (`factor`, one coefficient per visit against the reference), a linear trend (`numeric`, one slope) or a curved trend (`spline`, natural spline)? | none: ask | `factor` |
| `--knots` | Only for `spline`: how many interior knots? At most distinct times minus 2; they sit at time quantiles, the same for every feature, and `result.json` records them. | none: ask | not asked |
| `--reference-time` | Which visit is the baseline? For `numeric`, time is shifted so this value is 0; the slope is unchanged. For `spline` it must be a number the fit does not use. | none: ask | `1` |
| `--value-unit` | What unit or scale is `value` on (e.g. `CLR`, `NPX, log2`)? It labels the y and forest x axes. | none: ask | `a.u.` |
| `--time-unit` | What unit is `time` in (e.g. `visit`, `week`, `day`)? It labels the x axis. | none: ask | `visit` |
| `--term` | Which coefficient is tested? `time<level>` for a visit (`time3` = visit 3 minus the reference), `time` for a slope; for `spline`, `time` is the joint F test of all spline columns. | none: ask | `time3` |
| `--missing` | Only when a formula covariate has a missing value: drop those rows (`complete-case`) or impute them (`impute`: `mice`, Rubin's rules)? No default; the run stops and names the covariate until answered. | none: ask | not asked |
| `--adjust` | Correct across features with `bh` (FDR) or `bonferroni` (FWER)? | none: ask | `bh` |
| `--padj-max` | Which adjusted-p cutoff marks a feature significant? | none: ask | `0.05` |
| `--n-plot` | How many top features get a trajectory figure? | none: ask | `4` |
| `--seed` | Which seed is recorded? lmer draws none; it is set for provenance. | none: ask | `0` |
| `--outdir` | Which new directory gets the outputs? It must not exist. | none: ask | given by the user |

The last column is **demo-only, not defaults**. `--demo` pins all of them;
beside it only `--outdir` may be given. Ask `--knots` only for spline time and
`--missing` only after the run reports a missing covariate; giving either
otherwise is an error.

`references/example.md` has a full command. Demo, only when asked:

```bash
python scripts/longitudinal.py --demo --outdir demo_out
```

## Workflow (fixed order)

1. **Validate** arguments: value ranges; `--formula` has `value` on the left,
   `time` and exactly one `(1|subject)` on the right, and only column names,
   `:` or `*` otherwise. `--reference-time` is numeric for `numeric` and
   `spline`; `--knots` goes with `spline` only.
2. **Read** the TSV: keep `feature`, `subject`, `time`, `value` and the formula's
   columns; drop rows with a missing value and count them per time; refuse a
   repeated (feature, subject, time), an absent factor reference time and a
   rank-deficient fixed design. For `spline`, place the knots once for all
   features.
3. **Fit** each feature in `lmer.R` with `lmerTest::lmer(formula, data)` (REML);
   record the `--term` statistics, `isSingular()`, convergence and every lme4
   message. An erroring fit keeps its row with NA statistics. `--term` must be a
   fixed-effect model-matrix column or the run stops and lists the valid names;
   a factor's reference is its first level, and numeric time is `time - reference`.
   Read `references/fit-details.md` for the fit fields, spline time or
   `--missing impute`.
4. **Correct** across the features with a p-value (`--adjust`); NA stays NA.
   Singular and unconverged fits stay in the family.
5. **Call** significance: `padj < --padj-max`. Sort by padj, then feature, NA last.
6. **Draw** a trajectory figure for each of the `--n-plot` lowest-padj features,
   a forest plot of the top 20 and the p-value histogram. Specs in
   `references/figures.md`.

## Output structure

One `model_results.tsv` row per feature; columns and `result.json` keys are in
`references/outputs.md`. A spline run fills `num_df` and `f` only, leaves
`estimate`, `se` and `t` empty and draws no forest plot. Figures are named by padj rank, `top01` to
`top<n-plot>`; the demo draws four.

```
outdir/
├── report.md                  # params, fit counts, figures with padj captions
├── result.json                # keys in references/outputs.md
├── tables/
│   └── model_results.tsv
├── figures/
│   ├── top01.pdf
│   ├── top01.png
│   ├── top01.csv
│   ├── top02.pdf
│   ├── top02.png
│   ├── top02.csv
│   ├── top03.pdf
│   ├── top03.png
│   ├── top03.csv
│   ├── top04.pdf
│   ├── top04.png
│   ├── top04.csv
│   ├── forest.pdf
│   ├── forest.png
│   ├── forest.csv
│   ├── pvalue_hist.pdf
│   ├── pvalue_hist.png
│   └── pvalue_hist.csv
└── reproducibility/
    ├── commands.sh            # argv as run, and the resolved command with every argument
    ├── environment.txt        # Python, R, lme4 and lmerTest versions
    └── checksums.sha256       # tables and figure PDFs; sha256sum -c from outdir
```

## Gotchas

The model will want each of these. Do not.

- **Subtract baseline** and test change scores between groups. In a
  parallel-group design, model the follow-up value with baseline as a covariate
  (Harrell, R Workflow "analysis": "it is not appropriate to compute change from baseline").
- **Drop singular or unconverged features.** They stay in the table, the BH
  family and the report counts; tell the user how many and let them decide what to do with them.
- **Fit `lme4::lmer` or call `anova()`** for p-values. lme4 gives no df or p;
  the script uses lmerTest's Satterthwaite test on the one `--term`.
- **Put subject in as a fixed effect** or run an unpaired test across visits.
  Repeated visits of one subject are not independent; `(1|subject)` is required.
- **Change the reference visit or `--term`** after seeing results, or try
  `numeric` when `factor` finds little. The user fixes both before the run.
- **Add random slopes or `(1|batch)`.** Only a random subject intercept is
  fitted; a richer model is a new question.
- **"Fix" an unconverged fit** with another optimizer, `allFit()` or rescaled
  covariates. Report the flagged features; an optimizer check is a follow-up.
- **Trust a random intercept over a handful of subjects.** Below about 6 the
  subject variance is biased low and singular fits are common
  (glmm-practical-guide); say so for a small `n_subjects`.
- **Add significance stars** to a trajectory figure; each caption has padj and
  its family.
- **Join a subject's points across a missed visit.** A bridge invents a
  trajectory; the line breaks and the caption counts the gaps.
- **Say time or treatment "drives" or "causes" a change.** The `--term`
  estimate is change over visits in this cohort, associated with time; without
  a control arm it is not a treatment effect (house-style `claims.strength`).
- **Read padj as the chance the feature changed.** padj bounds an error rate,
  not the probability of the hypothesis.
- **Read the red mean line as the model fit.** It is the raw mean per time; the
  estimate adjusts for covariates.
- **Pick `--missing` itself** or impute "to keep the rows". Complete-case
  applies unless the user chooses otherwise. If they pick `impute`, read
  `references/fit-details.md` and tell them its limits (covariates fixed within
  subject only, no spline joint test).
- **Read spline knots as change points.** They are quantiles of time that shape
  the basis; the joint test asks whether any change over time exists, not where.

Maintainer notes: `references/maintainer.md`.
