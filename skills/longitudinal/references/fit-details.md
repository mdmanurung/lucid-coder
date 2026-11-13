# longitudinal: fit details

Read when the user picks `--time-type spline` or `--missing impute`, or asks how
a fit, its flags or the joint test work.

## Per-feature fit (`scripts/lmer.R`)

`lmerTest::lmer(formula, data)` with REML (the lme4 default). Factor time has the
reference as its first level; numeric time is `time - reference`. `--term` must
be a fixed-effect column of the model matrix, or the run stops and lists the
valid names.

Each fit records estimate, SE, Satterthwaite df, t and p for `--term`,
`isSingular()`, whether the optimizer converged, and every lme4 warning or
message. A fit that errors keeps its row with NA statistics and the error text.

## Spline time

Time is the `splines::ns()` basis on the interior knots (columns `time1` to
`time<knots+1>`). The knots sit at time quantiles over all rows, placed once for
every feature. `--term time` is the joint Satterthwaite F test of those columns
(`lmerTest::contest`); it records num_df, F, denominator df and p.

## Imputation (`--missing impute`)

Rows missing only a covariate stay in the table. Each feature runs `mice`
(m = 5, seeded) on one row per subject holding the imputed covariates and the
subject's mean value. The model is fitted on each completed table and the
`--term` coefficient is pooled with Rubin's rules (`mice::pool.scalar`, the mean
Satterthwaite df as the complete-data df). A feature is singular if any
imputation is, and converged only if all are.

Limits to tell the user when they pick it: it handles covariates fixed within a
subject only (a varying one stops the run), uses only the imputed covariates and
the subject's mean value as predictors, and cannot pool the spline joint test.
