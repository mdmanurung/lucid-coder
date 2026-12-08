# composition: maintainer notes

Moved from SKILL.md so the agent reads only what it needs to run the script.

## Corpus sources

Row IDs from `docs/clawbio-determinism/parts/*.md`, which give each row's
source file and line.

| Row | Procedure |
|---|---|
| E-an-10 (`E_methods.md:18`) | `crumblr(cellCounts(pb))`, `dream(cobj, form, colData(pb))`, `eBayes`, `topTable(coef=)` with `(1\|donor)` |
| B-an-15 (`B_pbmc.md:24`) | Cell counts per sample x label, CLR with a pseudocount |
| B-an-16 (`B_pbmc.md:25`) | Wilcoxon on CLR + BH (the test this skill replaces with a model) |
| C-an-20 (`C_disease.md:28`) | Paired Wilcoxon on frequencies, FDR |
| C-an-22 (`C_disease.md:30`) | CLR + `lmer(clr ~ time + ... + (1\|subject))` |
| C-an-23 (`C_disease.md:31`) | scCODA (later engine) |
| C-an-24 (`C_disease.md:32`) | Proportions from `xtabs(~ sample + celltype)`, `lm` per cell type |
| D-an-09 (`D_reflex.md:17`) | Count and proportion per group and cluster |
| A-pl-05 (`A_skin.md:54`) | Stacked proportion bar from a row-normalised crosstab |
| C-pl-08 (`C_disease.md:71`) | Stacked composition bar |
| D-pl-08 (`D_reflex.md:64`) | Stacked bar of category proportion per group |
| E-pl-15 (`E_methods.md:57`) | Per-sample fraction box by group |
| C-pl-19 (`C_disease.md:82`) | Effect plot of DA estimates (here a CI forest) |

## ClawBio mechanisms used

IDs from `docs/clawbio-determinism/parts/F_clawbio_patterns.md`.

| ID | Mechanism | Here |
|---|---|---|
| F-01, F-02 | Agent boundary, mandatory run path | "Agent boundary" above |
| F-04 | Bundled demo data | `examples/demo.h5ad`, `examples/make_demo.py` |
| F-05 | Input contract table | "Input contract" |
| F-06, F-07 | Fixed fail strings, `ERROR:` + exit 2, no traceback | `ERRORS` dict and `skillkit`; one test per string |
| F-08, F-09 | Fixed output tree, output-contract test | "Output structure"; the test parses this tree |
| F-10, F-11, F-13, F-14 | Fixed plot spec, style, Agg | vendored `plots.py`, `theme.py` |
| F-16, F-17 | Seed as a flag, echoed into provenance | `--seed` in `commands.sh`, `result.json` |
| F-18, F-19, F-20 | `commands.sh`, environment, checksums | `reproducibility/` |
| F-23, F-26 | Thresholds documented, no defaults | parameter table |
| F-25, F-30 | "The model will want to ... Do not", "Do NOT fire when" | "Gotchas", "Agent boundary" |
| F-27 | One skill, one task | composition only; no tree test, no scCODA |
| F-28 | Golden-value demo test | `tests/test_composition.py` |
| F-33 | Structured result handoff | `chat_summary_lines`, `preferred_artifacts` |

F-03 (demo when no input) is replaced on purpose: the demo runs only when the
user asks for it.

## Running and testing

The R step needs Rscript from `RSCRIPT` or `PATH`; the pixi `bioc-de` and `dev`
envs (`pixi.toml`) put one on `PATH` with crumblr and variancePartition.

```bash
python scripts/composition.py \
  --adata data/cells.h5ad --sample-col sample --label-col cell_type --donor-col donor \
  --formula "~ condition + (1|donor)" --coef conditionstim --group-col condition \
  --tau 1 --min-count 50 --padj-max 0.05 --seed 0 --outdir results/2026-10-27_da

python scripts/composition.py --counts counts.tsv --meta meta.tsv ...  # counts mode
python scripts/composition.py --demo --outdir demo_out                 # only on request
```

**Demo.** `examples/make_demo.py` (seed 0) writes 8 donors x ctrl/stim, 300-500
cells per sample, 7 labels; Mono is planted 3-fold up and B 3-fold down in stim,
and pDC has about 2 cells per sample. With the demo values: 16 samples from 8 donors, pDC
dropped, 6 labels tested, significant **Mono up** (logFC 1.08) and **B down**
(logFC -0.89); CD4 T, CD8 T, DC and NK are not (padj >= 0.16). Each R call takes
about 3 minutes here, most of it loading packages.

From the repository root, in the pinned pixi `dev` env (`pixi.toml`):

```bash
PYTHONDONTWRITEBYTECODE=1 pixi run -e dev \
  python -m pytest -q -p no:cacheprovider skills/composition/tests
```

Regenerate the demo with `python examples/make_demo.py`; the golden values in
the tests change with it.

## Citations

One per method choice.

- Precision-weighted CLR of cell counts: crumblr (Hoffman GE et al., count ratio
  uncertainty modeling), <https://DiseaseNeurogenomics.github.io/crumblr>. The
  package names no paper and no DOI.
- Linear mixed model with `(1|donor)`: Hoffman GE, Roussos P (2021). dream:
  powerful differential expression analysis for repeated measures designs.
  Bioinformatics 37:192-201. doi:10.1093/bioinformatics/btaa687
- Moderated t (`eBayes`, `topTable`): Ritchie ME et al. (2015). limma powers
  differential expression analyses for RNA-sequencing and microarray studies.
  Nucleic Acids Res 43:e47. doi:10.1093/nar/gkv007
- BH across labels: Benjamini Y, Hochberg Y (1995). Controlling the false
  discovery rate. J R Stat Soc B 57:289-300.
  doi:10.1111/j.2517-6161.1995.tb02031.x

## Biology-core checks (2026-10-28)

- `--context` is required and opens the report and `chat_summary_lines`.
- `da_results.tsv` has a `status` column: a label under `--min-count` stays as
  `not_tested` with NA statistics; `result.json` has `status_counts`. Figures use
  tested labels only.
- A gotcha keeps claims at "associated with" (house-style `claims.strength`).
- Gene ids and `check_compatible` do not apply: the tables are keyed by cell-type
  label and the skill reads one input.
