# velocity: maintainer notes

Moved from SKILL.md so the agent reads only what it needs to run the script.

## Corpus sources

Row IDs from `docs/clawbio-determinism/parts/A_skin.md:37,38,68`, which give
each row's source file and line.

- A-an-29, scVelo merge, moments, velocity, velocity pseudotime.
- A-an-30, CellRank `VelocityKernel(adata)`, `compute_transition_matrix()`.
- A-pl-19, velocity stream and pseudotime scatter on the UMAP.

Checked against the public CellRank documentation (RNA velocity kernel,
initial and terminal states, fate probabilities): `VelocityKernel` then
`GPCCA`, `compute_macrostates`, `predict_terminal_states` or
`set_terminal_states`, and `compute_fate_probabilities`, as in steps 7-8.

## ClawBio mechanisms used

IDs from `docs/clawbio-determinism/parts/F_clawbio_patterns.md`.

| ID | Mechanism | Here |
|---|---|---|
| F-01, F-02 | Agent boundary, mandatory run path | "Agent boundary" above |
| F-04 | Bundled demo data | `examples/demo.h5ad`, `examples/make_demo.py` |
| F-05 | Input contract table | "Input contract" |
| F-06, F-07 | Fixed fail strings, `ERROR:` + exit 2, no traceback | `ERRORS` dict; one test per string |
| F-08, F-09 | Fixed output tree, output-contract test | "Output structure"; the test parses this tree |
| F-10, F-13, F-14 | Fixed plot spec, style, Agg | vendored `plots.py`, `theme.py` |
| F-16, F-17 | Seed as a flag, echoed into provenance | `--seed` in `commands.sh`, `result.json` |
| F-18, F-19, F-20 | `commands.sh`, environment, checksums | `reproducibility/` via `skillkit.py` |
| F-23 | Thresholds documented, no defaults | parameter table; `--stability-threshold` (CellRank default 0.96) |
| F-25, F-30 | "The model will want to ... Do not", "Do NOT fire when" | "Gotchas", "Agent boundary" |
| F-27 | One task | velocity + fates only; DPT/PAGA in trajectory |
| F-28 | Golden-value demo test | `tests/test_velocity.py` |
| F-33 | Structured result handoff | `chat_summary_lines`, `preferred_artifacts` |

F-03 (demo when no input) is replaced on purpose: the demo runs only when the
user asks for it.

## Running and testing

From the repository root, in the pinned pixi `dev` env (`pixi.toml`; it holds
the `velocity` feature):

```bash
PYTHONDONTWRITEBYTECODE=1 pixi run -e dev \
  python -m pytest -q -p no:cacheprovider skills/velocity/tests
```

`pixi.toml` caps numpy and pandas for every env; the caps are required. scvelo 0.3.4 stochastic velocity fails on numpy >= 2.4
(`leastsq_generalized` assigns a 1-element array to a scalar), and dynamical
mode fails on pandas 3 (`make_unique_list` passes a list to `pd.unique`).
Tested with scvelo 0.3.4, cellrank 2.3.3, scanpy 1.12.4, numpy 2.3, pandas 2.3.
The suite takes a few minutes: one demo run, one `auto` run, and a dynamical
smoke run on a 150-cell subset.

## Why this exists

- **Without it**: the agent writes a fresh scVelo notebook each time. The gene
  filter, HVG count and neighbour graph drift per run, terminal states get
  picked from a plot, and scvelo crashes on current numpy/pandas.
- **With it**: one tested script with pinned versions, a fixed step order and
  fixed figures. Every analysis choice is a named argument in `commands.sh`.

## Demo

`examples/make_demo.py` (seed 0) runs `scvelo.datasets.simulation` offline:
500 cells on one time axis `obs["true_t"]`, 50 genes, cut into 4 stages
(`s1`..`s4`) at quartiles of `true_t`. The simulated abundances are multiplied
by 10 and rounded to integer counts (velocity.py refuses non-integer layers);
X is the spliced counts; `X_umap` comes from a log-normalised copy. The file is about 173 kB.

`--demo` keeps 30 genes, names `s4` as the terminal state, and gives every
stage a mean fate probability of 1.00 towards it (one lineage). The Spearman
correlation of velocity pseudotime with `true_t` is 0.969 (3 decimals; 0.996
before the demo became integer counts); the test
computes it from `tables/velocity_pseudotime.tsv`, because real data have no
true time. Top velocity genes: G22, G30, G10, G34. With `--terminal-states auto
--n-states 3` the demo returns `s2` and `s3` (the earlier float demo returned `s1_2` and `s4`): GPCCA also marks a stable
early macrostate, which is why `auto` results need checking against the
pseudotime.

## Fixed plot spec

Figures come from the vendored `scripts/plots.py` (`plot_composition`),
`scv.pl.velocity_embedding_stream`, and plain matplotlib in the same theme,
saved by `save_panel` as PDF, PNG and source CSV. No titles; captions sit in
`report.md`. The UMAP captions name the PCs, highly variable genes,
neighbours and seed of the velocity graph, and say the UMAP came from the input
(no `min_dist` here). Group colours come from `categorical_palette` in group order (colour-blind safe, up to 23).

- `velocity_stream`: cells coloured by group, velocity streamlines on the UMAP;
  the CSV holds UMAP and projected velocity per cell.
- `umap_velocity_pseudotime`: cells coloured by velocity pseudotime (viridis).
- `fate_by_group`: stacked bar of mean fate probability per group, one segment
  per terminal state (`categorical_palette`). Probabilities lie in [0, 1], so the diverging
  `plot_heatmap` scale does not fit.
- `phase_portraits`: Ms against Mu for the 4 top genes, coloured by group;
  the dashed line is the steady-state ratio (`velocity_gamma`, or
  `fit_scaling * fit_gamma / fit_beta` for dynamical).

`scripts/skillkit.py`, `plots.py`, `theme.py` and `palettes.py` are byte copies
of `templates/`; a test fails when they drift.

## Citations

One per method choice.

- Spliced and unspliced counts as the velocity signal, steady-state ratio on
  the phase portraits: La Manno et al. (2018). RNA velocity of single cells.
  Nature 560:494-498. doi:10.1038/s41586-018-0414-6
- Stochastic and dynamical velocity, velocity graph and pseudotime (scVelo):
  Bergen et al. (2020). Generalizing RNA velocity to transient cell states
  through dynamical modeling. Nature Biotechnology 38:1408-1414.
  doi:10.1038/s41587-020-0591-3
- VelocityKernel, GPCCA terminal states and fate probabilities (CellRank 2):
  Weiler et al. (2024). CellRank 2. Nature Methods 21:1196-1205.
  doi:10.1038/s41592-024-02303-9

## Biology-core checks (2026-10-28)

- Applied: required `--context` (first `chat_summary_lines` entry, report
  header); `status` on `velocity_genes.tsv` via `skillkit.with_status`
  (`tested` = HVG subset fit by scVelo, `not_detected` = zero spliced and
  unspliced counts, `not_tested` = filtered), counted in `status_counts`;
  required `--gene-id-col` with `gene_id` beside `gene_symbol`
  (`check_gene_ids` in step 1); fate caption and summary say "predicted".
- Not applied: `check_compatible` (one input). Per-cell tables
  (`velocity_pseudotime.tsv`, `fate_probabilities.tsv`) and the per-group
  `fate_by_group.tsv` get no status column: they are not per-feature.
- A symbol with two ids cannot reach `check_gene_ids` here: unique
  `var_names` are checked first, so the ambiguity test duplicates an id.
- `examples/make_demo.py` adds `var["gene_ids"]` (`ENSG9<10 digits>.1`); the
  regenerated file matched the old X, layers, obs and `X_umap` exactly.
