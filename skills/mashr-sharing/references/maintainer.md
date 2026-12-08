# mashr-sharing: maintainer notes

Moved from SKILL.md so the agent reads only what it needs to run the script.

## Fixed plot spec

Plain matplotlib in the vendored theme, saved by `save_panel` as PDF, PNG and
source CSV. No titles; captions sit in `report.md`.

- `sharing_heatmap`: K x K sharing, sequential white to red fixed at 0-1, values
  printed in each cell. Rows and columns keep `--de` order (not clustered); the
  caption says so.
- `significant_hist`: bars of genes per number of significant cell types, 1..K.
- `raw_vs_posterior`: the pair with the highest sharing (ties go to the first
  pair in name order). Left, raw effects; right, posterior means. Red genes pass
  `--lfsr-max` in either type; the dashed line is y = x.

`scripts/skillkit.py`, `plots.py`, `theme.py` and `palettes.py` are byte copies
of `templates/`; a test fails when they drift.

## Corpus sources

Row IDs from `docs/clawbio-determinism/parts/*.md`, which give each row's
source file and line.

| ID | What |
|---|---|
| C-an-15 | `run_mash(fit, coef='Age')`; `get_lfsr < 0.05` per gene and per cell type; `get_pm`, `get_psd`, `get_estimated_pi` |
| E-an-09 | `run_mash(res.dl, coef='TB_statusCASE')`; counts of genes with lfsr < 0.05 |
| C-an-40 | `cor.test(logFC_discovery, logFC_replication, method="spearman")` across cell types |

dreamlet's `run_mash` (the E-an-09 path) is documented in the dreamlet
reference manual and vignettes (diseaseneurogenomics.github.io/dreamlet). This
skill matches
its canonical covariances, `se = logFC / t` input and NA masking of unmeasured
cells. It differs in two ways. `V` stays at identity, where `run_mash` runs
`mash_estimate_corr_em`. `canonical+ed` adds ED covariances, which `run_mash`
does not fit.

## ClawBio mechanisms used

IDs from `docs/clawbio-determinism/parts/F_clawbio_patterns.md`.

| ID | Mechanism | Here |
|---|---|---|
| F-01, F-02 | Agent boundary, mandatory run path | "Agent boundary" above |
| F-04 | Bundled demo data | `examples/demo_*.tsv`, `examples/make_demo.py` |
| F-05 | Input contract table | "Input contract" |
| F-06, F-07 | Fixed fail strings, `ERROR:` + exit 2, no traceback | `ERRORS` dict, `skillkit.run`; one test per string |
| F-08, F-09 | Fixed output tree, output-contract test | "Output structure"; the test parses this tree |
| F-10, F-11, F-13, F-14 | Fixed plot spec, thresholds drawn, style, Agg | "Fixed plot spec", vendored `theme.py` |
| F-16, F-17 | Seed as a flag, echoed into provenance | `--seed` to `set.seed` and `mash`; `commands.sh`, `result.json` |
| F-18, F-19, F-20 | `commands.sh`, environment, checksums | `reproducibility/` via `skillkit`; R versions appended |
| F-23, F-26 | Thresholds documented, closed option sets | parameter table; `--align`, `--covariances` choices |
| F-25, F-30 | "The model will want to ... Do not", "Do NOT fire when" | "Gotchas", frontmatter |
| F-27 | One skill, one task | sharing only; DE comes from pseudobulk-de tables |
| F-28 | Golden-value demo test | `tests/test_mashr_sharing.py` |
| F-33 | Structured result handoff | `chat_summary_lines`, `preferred_artifacts` |

F-03 (demo when no input) is replaced on purpose: the demo runs only when the
user asks for it.

## Biology-core checks (2026-10-28)

All five apply. `--context` is required. `posterior.tsv` gains `status` via
`skillkit.with_status`: genes `--align intersect` drops stay as `not_tested`
rows; a gene a table never held gets no row there. `--gene-col` is gone: tables
need `gene_id` and `gene_symbol`, `check_gene_ids` runs on the union id map, and
an all-NA `gene_id` (pseudobulk-de `--gene-id-col none`) joins on symbols.
`check_compatible` replaces the old `no_genes` error and adds `n_shared_ids`.
The demo tables gained made-up `ENSG9...` ids from `examples/make_demo.py`; the
numeric columns are byte-identical, so the goldens hold. Ceiling: one id with
different symbols in two tables keeps the first table's symbol.

## Running and testing

The demo data come from `examples/make_demo.py` (seed 0): 4 cell types, 800
genes. `G0000`-`G0079` share one effect (±1.2) in all four; `G0080`-`G0159`
are specific, 20 per cell type in table order (±1.5); the rest are null. With
the demo values, 154 strong genes train ED. 153 genes pass lfsr < 0.05
somewhere: all 80 shared genes in all 4 types, and 73 specific genes in exactly
their own type. No null gene passes. Pairwise sharing is 0.67-0.70.
The demo pins `--fit-subset all`, so these goldens did not change. The `random` and
`strong` runs fit the mixture on a subset, then fix it for every gene (mashr
vignette workflow); their tests check the run, the record and the planted
shared genes, not exact counts.

The script finds Rscript from `RSCRIPT`, else `Rscript` on `PATH`. From the
repository root, in the pinned pixi `dev` env (`pixi.toml`; it holds the
`bioc-de` feature with mashr and ashr). The demo takes about a minute; R tests
skip without Rscript:

```bash
PYTHONDONTWRITEBYTECODE=1 pixi run -e dev \
  python -m pytest -q -p no:cacheprovider skills/mashr-sharing/tests
```

Regenerate the demo with `python examples/make_demo.py`; the golden values in
the tests change with it.

## Reference skills

Calls and gotchas agree with dreamlet's `run_mash` and the mashr reference
manual (`get_pm`, `get_lfsr`, `get_significant_results`).

## Citations

One per method choice.

- mash, its canonical and ED covariances, lfsr and pairwise sharing: Urbut,
  Wang, Carbonetto, Stephens (2019). Flexible statistical methods for
  estimating and testing effects in genomic studies with multiple conditions.
  Nature Genetics 51:187-195. doi:10.1038/s41588-018-0268-8
- The DE-table input path (`se = logFC / t`, NA for unmeasured cells), as in
  dreamlet's `run_mash`: Hoffman GE et al. (2026). Efficient differential
  expression analysis of large-scale single-cell transcriptomics data using
  Dreamlet. Nature Communications 17. doi:10.1038/s41467-026-75680-8
- Raw Spearman per pair (C-an-40): Spearman's rank correlation, `scipy.stats.spearmanr`;
  no paper is cited for it.
