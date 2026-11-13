# sc-de design notes

Read when the user asks why a choice was made.

- Lm mode runs in R `lm`, not Python statsmodels. R builds the design matrix from the formula (factor contrasts, relevel) exactly as the corpus did, R is already needed for MAST, and `lm` is a deterministic QR fit with no new Python dependency.
- Corpus notes behind the parameter questions:
  - `--n-cells-per-donor`: 15 kai notebooks sample a data frame with no seed, and 58 call `np.random.choice` with no seed. This script always seeds with `--seed`.
  - `--min-frac`: kai's MAST tutorials drop only all-zero genes. The fraction is the user's.
  - `--cdr`: kai's only MAST tutorials, 3 notebooks in one repo, include it: `~treatment + ngeneson`.
- Corpus notes behind the gotchas:
  - 26 of 2,845 kai notebooks test a condition at cell level. Tutorials call `rank_genes_groups(groupby="disease")`; that is no reason to copy them.
  - 11 of 2,845 kai notebooks gave sensible results from a scaled `X` only because `.raw` held log values. scanpy silently tests `.raw` when it exists.
