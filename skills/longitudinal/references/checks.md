# longitudinal: required checks

Read when the user asks why a run stopped or what the script verifies.

- **Unique ids**: a repeated (feature, subject, time) row stops the run
  (`duplicate_rows`); in a long table that is the uniqueness check.
- **Design rank**: the formula's fixed terms (time and covariates, one row per
  subject and time) go through `skillkit.check_design_rank`; a covariate aliased
  with time, such as a batch that equals the visit, stops the run before R.
- **Donor versus sample**: the subject is the unit and `(1|subject)` is
  required, so repeated visits are never treated as independent.
- **No `--reference`**: features are generic (frequencies, scores, NPX), so no
  genome build is recorded. Gene-level input belongs in `pseudobulk-de`.
- **Drops per group**: rows dropped for a missing value are counted per time in
  `result.json` (`n_rows_dropped_by_time`).
