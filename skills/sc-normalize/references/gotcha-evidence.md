# Gotcha evidence

Read this when the user pushes back on a gotcha in SKILL.md and you need the
source or the corpus counts behind it.

- `--target-sum`: `1e4` in 195 of 376 kai `normalize_total` notebooks, `1e6` in 19, unset (median) in 128.
- `--theta`, `--clip`: both kai Pearson notebooks keep scanpy's defaults; the choice is still the user's. Lause et al. use theta 100; scanpy suggests clip sqrt(n cells).
- Empty droplets: the corpus used `empty_counts_range=(1.2, 2.8)`; a kai muon tutorial uses `(1.5, 2.8)` (1 of 2 kai dsb notebooks). Two sources give two ranges.
- `np.expm1(X)` or `np.exp(X) - 1` gives size-normalised values, not counts; one kai tutorial even adds 1 instead of subtracting it (2 of 2,845 kai notebooks write such values where counts belong).
- `layers["counts"] = adata.X` without `.copy()` makes the layer and `X` one object (53 of 2,845 kai notebooks). `normalize_total` and `log1p` then rewrite both when `X` is float, as `read_10x_h5` gives.
- `sc.pp.scale(max_value=10)`: 87 of 530 kai `log1p` notebooks scale.
- Checking an unknown h5ad: source is kai, davidfischerlab/kai `prompt_manager.py`.
- "Associated with", not "drives": house-style `claims.strength`.
