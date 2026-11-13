# longitudinal: output fields

Read when the user asks what a column or `result.json` key means.

`model_results.tsv` has one row per feature: feature, estimate, se, df, t,
num_df, f, pvalue, padj, significant, singular, converged, n_obs, n_subjects,
fit_message. `num_df` and `f` are filled only for the spline joint test, which
leaves estimate, se and t empty and draws no forest plot.

`result.json` keys: context, term, n_features, n_fitted, n_significant,
n_singular, n_not_converged, n_rows_dropped, n_rows_dropped_by_time,
time_knots, missing_covariates, significant/singular/not_converged/failed
features, params, seed, chat_summary_lines, preferred_artifacts.
