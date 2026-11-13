# pseudobulk-de: dreamlet engine

Moved from SKILL.md. Read it when the run uses `--engine dreamlet` or the user asks how dreamlet is called.

When a subject contributes more than one sample (repeated measures), dreamlet
is the default method. The script enforces this through the design:

- A random-effect term `(1|x)` in `--design` selects `--engine dreamlet` when
  `--engine` is omitted.
- `--engine python` or `--engine r` with a random-effect term fails:
  `--design has the random-effect term (1|x): repeated measures need --engine dreamlet, not --engine python`.
- A fixed-effect design (`~ patient + condition`) still needs an explicit `--engine`.

dreamlet fits a precision-weighted linear mixed model per gene (voom weights,
`variancePartition::dream`); see Hoffman et al. (2023) and the vignette
<https://diseaseneurogenomics.github.io/dreamlet/articles/dreamlet.html>. A
user-level `dreamlet` skill, if installed (`~/.claude/skills/dreamlet/SKILL.md`),
documents the same calls and the `~ condition + (1|donor_id)` form; this
plugin does not ship it.

How `scripts/dreamlet.R` runs it:

- **Input object.** Our counts are already summed per sample. The script
  rebuilds a cell-level SingleCellExperiment that sums back to them (per sample:
  the pseudobulk vector plus `n_cells - 1` zero cells) and calls
  `aggregateToPseudoBulk`. That sets the cell counts per sample
  (`int_colData(pb)$n_cells`, read by `cellCounts`) and the metadata
  `processAssays` reads, through the public API.
- **Filters off.** Steps 4 and 5 stay authoritative, so `processAssays` runs
  with `min.cells = 0` (keep every sample), `min.count = 0`, `min.prop = 0` and
  `min.total.count = 0` (`filterByExpr` keeps every gene), and
  `min.samples = 2` (never binds; step 4 already needs 2 samples per level).
  edgeR still drops an all-zero gene; it stays in the table as an NA row.
  `dreamlet()` gets no `min.cells`: dreamlet 1.8.0 accepts it but does not use it.
- **Contrast.** The contrast factor is relevelled to the denominator, so the
  coefficient is `<factor><numerator>` (e.g. `conditionstim`).
- **Columns.** `base_mean` = `AveExpr` (mean log2 CPM, not a normalised count),
  `log2_fc` = `logFC`, `lfc_se` = `logFC / t`, `stat` = `t`,
  `pvalue` = `P.Value`, `padj` = `adj.P.Val` (BH).


The script calls `processAssays`, `dreamlet` and `topTable(coef=, number=Inf)`.
