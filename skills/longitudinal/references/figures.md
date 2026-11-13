# longitudinal: figure spec

Read when the user asks about a figure, its caption or its source CSV.

Figures are matplotlib in the vendored `theme.py`, saved by `save_panel` as PDF,
PNG and source CSV, with no title and no significance stars.

- `topNN` (60 x 60 mm): one grey line and points per subject over time, with the
  raw mean per time and its t-based 95% CI in red. Factor time sits on visit
  positions in level order. A line never bridges a missed visit: each subject is
  drawn on the full visit grid (every factor level, or every time seen for
  numeric time) with NaN at a gap, so the line breaks there. The caption counts
  subjects with a gap and subjects dropped for having no values. `topNN.csv`
  holds that drawn grid (subject, x, value); an empty value is a break.
- `forest` (89 mm wide): estimate and 95% CI (`estimate ± t(0.975, df) · se`)
  for the 20 features with the lowest padj, lowest at the top, dashed line at 0.
  Red rows pass `--padj-max`; hollow points are singular or unconverged fits.
- `pvalue_hist` (89 x 70 mm): raw p-values in 20 bins.
