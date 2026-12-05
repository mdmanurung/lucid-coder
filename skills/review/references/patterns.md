# Paired patterns for craft findings (experimental)

Read only the pattern whose "applies when" line matches a finding you have
already observed. Never read this file to look for findings.

Each pattern pairs a common friction with an alternative, says what the
alternative buys, and says when to leave the code alone. Neither side is the
right answer in general. A pattern is not a fix to paste, and none has shown
a benefit to readers yet. A rewrite that follows one still needs an explicit
user request and must keep the original outputs byte for byte. Changing what
the code accepts, rejects or writes is a correction, not a refactor; it goes
to the user as a scientific finding.

R snippets assume the libraries and objects are loaded; no R test runs them.
The Python toy pairs for P01, P04, P05 and P06 run in
`skills/review/tests/test_patterns.py`, on fixed valid inputs only.

| ID | Applies when | Dimensions |
|---|---|---|
| P01 | keyed metadata meets a matrix | C1 C5 |
| P02 | a count matrix is made dense | C2 C5 |
| P03 | a wrapper hides the model formula or contrast | C1 C3 |
| P04 | several meaningful steps sit in one expression | C1 C2 |
| P05 | a result-changing value is scattered as literals | C3 |
| P06 | the same scientific step is pasted per group | C3 C4 |
| P07 | a function wraps one call, or a long body hides a coherent routine | C2 C4 |
| P08 | a stage finds its input by scanning a folder | C2 C3 |
| P09 | a plot call transforms its data inline | C1 C2 |
| P10 | errors are swallowed, or checks exceed the budget | C1 C5 |

## P01: align metadata by name

Friction: `m <- meta[match(colnames(counts), meta$id), ]`, then a model many
lines later. The reader cannot see which key orders the rows.

Alternative, with the same matching on unique, complete IDs:

```r
sample_order <- match(colnames(counts), meta$id)
sample_meta <- meta[sample_order, , drop = FALSE]
stopifnot("meta rows match counts" = identical(sample_meta$id, colnames(counts)))
```

Gain: the key mapping sits next to the data it orders. The `stopifnot()` is
the house's one alignment check. Adding it where none existed changes what
the script does with bad input, so it is a correction, not a refactor.
Leave it: when the one-line `match()` already sits beside its consumer.

## P02: keep counts sparse

Friction: `totals <- colSums(as.matrix(counts))` on a sparse matrix.

Alternative: `totals <- Matrix::colSums(counts)`, when the installed class
supports it.

Gain: no dense copy of a large matrix. Check that names, type and the
written values match; a method change can alter `NA` handling or summation
order. Leave it: when the matrix is small and dense already.

## P03: show the model

Friction: `fit <- fit_model(dge, sample_meta, settings)`, where `settings`
hides the formula.

Alternative, only when the model and preprocessing stay identical:

```r
MODEL_FORMULA <- ~ age + condition # condition effect adjusted for age
design <- model.matrix(MODEL_FORMULA, data = sample_meta)
fit <- edgeR::glmQLFit(dge, design)
```

Gain: formula, data and fit are visible together. Confirm factor levels,
contrasts, offsets, weights and dispersion settings did not move. Leave it:
when the wrapper hides a correct, repeated, complex fit; then expose the
formula as an argument instead of inlining the algorithm.

## P04: name the stages

Friction: filter, count and normalise in one chain, so the denominator is
invisible.

Alternative:

```r
eligible_cells <- cell_meta |>
  filter(condition != "Unknown")
cell_counts <- eligible_cells |>
  count(donor_id, cell_type, name = "n")
cell_freq <- cell_counts |>
  mutate(freq = n / sum(n), .by = donor_id)
```

Gain: each intermediate can be inspected, and the denominator is named.
Keep grouping, sort order and missing-value behaviour. Leave it: for a short
obvious chain, or when memory forces one pass; add a comment per stretch.

## P05: one owner per parameter

Friction: the same QC threshold typed as `20` in two decisions.

Alternative: `MIN_CELLS <- 20` at the top with its reason, used by both.

Gain: one place to change it. Two equal numbers can be two separate
scientific choices; never merge them on equality alone, ask. Package
defaults and one-use values stay inline. In a pipeline the config file may
be the owner; in a package, a function argument.

## P06: one map over the groups

Friction: three near-identical blocks for conditions A, B and C.

Alternative: one named vector of conditions driving one `map()` and one
combine, as in the persona's worked example.

Gain: shared logic changes in one place. Keep output order, empty-group
behaviour and random-number use. Each output file keeps its own write line.
Leave it: when the groups need different models.

## P07: abstraction that earns its place

Friction: `prepare(x, config, mode = "special")` wraps one library call and
hides what it does.

Alternative: call the library directly with visible inputs. Or, when the
code is a real repeated or complex operation, one well-named function such
as `aggregate_donor_counts(counts, donor_ids)`.

Gain: the reader sees the operation, not a name for it. Run the abstraction
decision test. In analysis code the three-call rule decides; in package code
a single-use helper can be clearer than a long body.

## P08: explicit stage inputs

Friction: stage B globs an output folder and takes the newest file.

Alternative: a declared input in the workflow engine, pointing at stage A's
named output.

Gain: the graph is traceable and a change stays local. If the original picks
by timestamp, changing that choice is a correction. Leave it: for a small
exploratory script; do not add a workflow engine for one.

## P09: build the plot frame, then plot

Friction: `ggplot(transform_for_plot(df, opts), aes(...))`, where the
transform drops rows unseen.

Alternative: a named `plot_df` built in the notebook, then a short plotting
call that only maps and styles.

Gain: the plotted values can be inspected and saved as source data. Keep
factor order, size and fonts. A new source-data file is a new output and
needs its own request. Leave it: when the transform is one obvious step.

## P10: fail where it matters, nowhere else

Friction: `try: ... except Exception: return None`, or a block of input
audits around a library call.

Alternative: let the specific error surface with its context. Cut checks
down to the house check budget.

Gain: no silent loss of samples and no false comfort. Changing error
behaviour is observable, so it is usually a bug fix rather than a strict
refactor. Keep recovery that a pipeline or package documents and tests.
Never suppress warnings globally.
