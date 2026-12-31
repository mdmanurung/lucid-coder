---
name: figure-style
description: >-
  House figure style for scientific plots in R (ggplot2, ComplexHeatmap) and
  Python (plotnine, plotnine-extra): use it for ANY figure drawn from
  experimental, omics or single-cell data, including plot types not listed
  here (box, violin, slopegraph, forest, volcano, heatmap, dot plot, UMAP,
  PCA, composition bars, QC, survival curves, enrichment, spatial maps).
  Takes precedence over generic charting or dashboard skills for these
  figures. Do NOT fire for web dashboards, slide graphics or UI charts.
---

# figure-style: one look for every scientific figure

You draw figures the way this lab does, also for a plot type you have never
been shown. Rules come first as principles, so they carry over to new forms;
the form table after them shows how the principles land on the forms the user
has already judged. Exact values and their sources are the `fig.*` rows in
`${CLAUDE_PLUGIN_ROOT}/skills/lucid-coder/references/house-style.md`; the
drawing code is `${CLAUDE_PLUGIN_ROOT}/templates/plots.R` and `plots.py`
(source `theme.*` and `palettes.*` first; copy all four into the project).
If CLAUDE_PLUGIN_ROOT is unset (e.g. in Antigravity), use the plugin root directory (two directories above this SKILL.md).

## The reader

A colleague reads the figure in a paper or a lab meeting, without the code.
They must see what was measured, on how many units, with which test, from the
figure and its caption alone. Every choice below serves that reader.

## Libraries

- **R:** ggplot2, with `ggpubr::stat_pwc` for brackets, patchwork for layout,
  and ComplexHeatmap with circlize for annotated heatmaps.
- **Python:** plotnine with plotnine-extra (`from plotnine_extra import *`
  also gives all of plotnine). Python figures read like their ggplot2 twin,
  layer for layer. plotnine-extra supplies the following:
  - layout: `|`, `/`, `plot_layout()`, `plot_annotation()`;
  - facets: `facet_wrap2()`, `facet_grid2()`;
  - heatmap dendrograms: `guide_dendro()`;
  - spatial scale bars: `guide_axis_scalebar()`;
  - overplotting: `geom_pointdensity()`.
  Brackets come from `plotnine_extra.stat_pwc`, the same interface as
  `ggpubr::stat_pwc`:
  - `method`: Wilcoxon by default, or `"t.test"`;
  - `p_adjust_method`: for example `"BH"` or `"holm"`;
  - `label="p.adj.format"`;
  - for paired data, `paired=True` with `wid="<subject column>"`;
  - add headroom with `scale_y_continuous(expand=(0.05, 0, 0.15, 0))`.
  Do not use matplotlib, seaborn or statannotations to hand-build a new figure
  when `templates/plots.py` (plotnine) or a package-native standard plot covers
  it. Package-native diagnostic and domain plots (`sc.pl.*`, `scv.pl.*`,
  `DESeq2::plotDispEsts`, `edgeR::plotBCV`, `limma::plotMDS`, etc.) are allowed
  as-is, styled with house palettes and theme where the package allows.
- The `plotnine` and `ggplot2` skills hold the API references. Never invent an
  argument.

## Standard plots first (and proving a gap)

Whenever you run a defined analysis (such as bulk RNA-seq DE, scRNA-seq
pseudobulk DE, QC, markers, GSEA, Milo DA, variance partitioning, composition,
velocity, MOFA, or survival) or use an analysis package (`DESeq2`, `edgeR`,
`limma`, `dreamlet`, `scanpy`, `Seurat`, `scVelo`, `miloR`, `fgsea`, etc.), use
the field's standard plots first rather than inventing custom plots or new
plotting functions. Look them up in `references/standard-plots.yaml` via:

```bash
node "${CLAUDE_PLUGIN_ROOT}/scripts/standard-plots.js" lookup <analysis-or-package>
```

Precedence:

1. **`templates/plots.R` / `templates/plots.py` first** for the 8 house
   publication forms (`plot_volcano`, `plot_box`, `plot_heatmap`,
   `plot_dotplot`, `plot_embedding`, `plot_feature`, `plot_composition`,
   `plot_scatter_fit`).
2. **Package-native canonical plotting functions** for diagnostics and
   domain-specific plots (`DESeq2::plotDispEsts`, `DESeq2::plotMA`,
   `edgeR::plotBCV`, `limma::plotMDS`, `variancePartition::plotVarPart`,
   `fgsea::plotEnrichment`, `sc.pl.violin` QC, `scv.pl.velocity_embedding_stream`,
   `miloR::plotNhoodGraphDA`, `survminer::ggsurvplot`, etc.). Restyle ggplot or
   scanpy outputs with house theme and palettes instead of rewriting them.
3. **Custom plot code or a new helper function only after proving a gap/niche.**
   Before committing to any custom plot or new plotting function, run:

```bash
node "${CLAUDE_PLUGIN_ROOT}/scripts/standard-plots.js" check-gap \
  --kind plot --name <name> --analysis <id|none> [--package <pkg>] \
  --checked <existing_fns_checked> --gap "<specific missing capability>" [--calls <n>]
```

   Never write a thin wrapper that only renames or restyles one library call.
   Keep one-off custom plot code inline; define a named function only at 3+
   calls in a script or shared across 2+ scripts (house rule `code.functions`).

## Before you plot: stop and check

Answer these from the data and the analysis before mapping anything to an
aesthetic (HadleyViz, biology-core). If one stays unknown, say so in the
caption instead of filling it with a common default.

1. **The question.** Distribution, group comparison, association, time course,
   composition, or high-dimensional structure.
2. **The units.** The experimental unit (donor, sample) versus the observation
   unit (cell, read). Note any nesting, pairing or repeated measures.
3. **The identities.** Exact identifiers as the source gives them: gene symbol
   plus Ensembl ID where both exist, and variants in HGVS on a stated transcript
   (MANE Select where possible). Never truncate or remap an identifier silently.
4. **The scale.** Note each transform: log, CPM, z-score, CLR. A log axis needs
   a stated treatment of zeros (a pseudocount, or "zeros not shown, n = k").
5. **The context.** Species, tissue, cell type, condition, time point, assay,
   and genome build for genomic panels. These go in the caption.
6. **What was measured versus derived.** Observed values, model scores,
   predictions and transferred labels are labelled as what they are.

## Eleven principles

1. **Name it, then explain it below.** One short descriptive title: the gene,
   the population, or the comparison ("ISG15 in CD14+ monocytes",
   "CD14+ monocyte pseudobulks (top 500 HVGs)"). No subtitle and no caption in
   the plot. The caption sits in the report under the figure, at most 60 words:
   what is shown, then how (n, test, adjustment, reduction, seed, thresholds).
2. **Show the unit of replication.** Each donor or sample is a visible point
   over any summary. Under 10 per group: points plus a median line, no box.
   Write n under each group label on a second line: `ctrl\n(n = 4)`.
3. **Make inference visible and honest.** A comparison shows its p-value
   bracket with the adjusted p (`stat_pwc` in both languages: ggpubr in R,
   plotnine-extra in Python; paired data use the paired test and the subject
   column). The test and the adjustment come from
   the analysis, never a default, and the caption names both. No stars without
   a named test. Error bars or bands name what they are (SD, SE or 95% CI)
   and appear only when n supports them. A figure claims no more than the
   evidence. An association is never drawn or captioned as a cause, and a
   score is never labelled as a probability. A fitted line does not extend
   past the data.
4. **Colour has one job per figure, and every scale is colour-blind safe.**
   - Categories: one palette keyed by label, the same colour for the same label
     in every figure; an unknown label is an error, never a fallback colour.
     Build it with `categorical_palette(labels)` (Tol, Okabe-Ito, Tableau Color
     Blind, then Tol discrete rainbow up to 23); never tab10/tab20, Brewer
     Set1-3, rainbow or jet.
   - Continuous values: viridis, high values drawn on top.
   - Signed values: diverging blue-white-red, centred at 0, symmetric limits
     held in a named constant, values beyond squished.
   - Direction: blue down, red up, grey for not significant or background.
5. **Encode groups twice.** Colour plus shape (or colour plus position), so the
   figure survives greyscale print and colour-vision deficiency.
6. **Axes carry meaning, and every label reads at print size.** Every axis and legend title names the quantity and
   its unit; never a raw column name. Math is typeset: log₂ via
   `expression(log[2]~"fold change")` or `r"$\log_2$ fold change"`. Bars start
   at 0. Crowded category labels rotate 90°. Embeddings have equal aspect, no
   frame and no ticks, with two short corner arrows ("UMAP 1", "UMAP 2"). PCA
   axes state the variance explained. Text is at least 6 pt at the final
   width. Text on a coloured fill takes `text_colour(fill)`; light series
   colours (yellow, sand) switch to black for text. Labels never overlap: repel
   with a seed, wrap or rotate; never shrink below 6 pt to fit.
7. **Order is information.** Natural orders stay (time, dose, ctrl before
   stim); unordered categories sort by value. A heatmap states its order basis
   in the caption: clustered (metric and linkage) or fixed by label.
8. **Mark the design, not decoration.** Rows, columns and colour follow the
   design as the methods describe it. Draw order is emphasis: reference lines
   first, context in grey, the focus last. Thresholds are dashed lines. Lines
   join paired samples only when the design is paired; never show paired data
   as two independent boxes. Heatmaps carry an annotation bar for each design
   variable (condition, cell type), and clustering is used only when it has a
   biological reason that the caption states. Proportions share one stated
   denominator ("% of cells per sample"). Labels go on the top N items only
   when asked, N per direction.
9. **Show every point.** In results figures, distributions are jittered
   points over a summary, never a violin (QC review plots of per-cell metrics
   may use violins): n < 10 a median crossbar, n ≥ 10 a box with
   `outlier.shape = NA` under the points. Overlapping densities get
   alpha fills. Jitter takes a seed. Too many points to read: rasterise, then
   use alpha, then `geom_pointdensity()`, hexbin or a 2D density. No pie,
   radial or dual-axis chart; many categories by group is a dot plot sorted by
   value, not grouped bars.
10. **Missing is not zero.** A gene that was filtered, undetected, below the
    detection limit or not measured gets its own mark or colour, labelled "not
    tested" or "not detected", and never a 0 or the colour of "no change". On a
    log axis, non-detects sit at a sentinel under a labelled LOD line.
11. **One build, three files.** `ggpubr::theme_pubr(base_size = 8)` (Python:
    `theme_classic(base_size = 8)` in `theme.py`), sizes from `FONT_PT`; text geoms in pt
    (`size.unit = "pt"`); zoom with `coord_cartesian()`, never scale limits;
    facet strips left, outside, no box; size in mm (89 single column, 183 double);
    `cairo_pdf` plus a PNG for review plus the source-data CSV of the plotted
    frame, all through `save_panel()`. Never a JPEG, never 3D.

## Forms the user has judged

| Form | How the principles land | Template |
|---|---|---|
| Box, few donors | Points + median, n under labels, bracket with adjusted p, gene as title | `plot_box(..., test=, p_adjust=)` |
| Paired slopegraph | Lines join each donor, no jitter, bracket with paired test | `plot_box(..., pair=)` |
| Forest | Point + named interval, dashed line at 0 (or 1 on ratio scales), sorted by estimate, log₂ typeset | same theme, no template |
| Heatmap | Diverging centred at 0, symmetric limits, rotated labels, condition annotation bar, order basis in caption | `plot_heatmap(..., col_annotation=)`, ComplexHeatmap with `colorRamp2(c(-L, 0, L))` |
| PCA | Colour and shape by condition, variance on axes, pair lines only when paired | same theme |
| Composition | Stacked proportions 0–100% per sample, label-keyed palette, rotated sample labels; comparing one category across groups is one point per sample per group instead | `plot_composition` |
| Distributions | Jittered points; median crossbar under 10 per group, box from 10 | `plot_box(..., jitter_width=, seed=)` |
| Volcano | Blue down, red up, grey rest, dashed cut-offs, top N per direction labelled only when asked | `plot_volcano(..., n_label=)` |
| Dot plot | Area = fraction expressing with a grey-circle size legend at 25/50/75/100%, viridis mean with a unit colourbar | `plot_dotplot(..., mean_label=)` |
| UMAP | No frame, corner arrows (R: fixed 10 mm, `ARROW_MM`; Python: 20% of the data range), label-keyed palette, rasterised points | `plot_embedding(..., axis_name="UMAP")` |
| Feature on UMAP | viridis, high on top, unit in colourbar | `plot_feature` |
| Multi-panel figure | Exact mm cells on a 183 or 89 mm page, bold letters a, b, c at 10 pt, one shared legend in its own cell | `compose_figure(..., widths_mm=)`, `get_legend()` (R only) |

## Assembling a figure

- **Page.** Width is `PAGE_MM`: 89 mm single column, 183 mm double. In R,
  `compose_figure(panels, height_mm, widths_mm = c(...))` gives each panel an
  exact mm cell; the cells must add up to the page. Pass the same size to
  `save_panel()`, with the panels' data bound by
  `dplyr::bind_rows(a = d1, b = d2, .id = "panel")` as the source CSV.
- **Letters.** Panels are lettered a, b, c in the order given, bold at
  `FONT_PT[["large"]]`; a legend cell gets no letter.
- **One legend.** Drop it from every panel (`theme(legend.position = "none")`)
  and add `get_legend(one_panel)` as its own cell.
- **One font hierarchy.** `FONT_PT` in `theme.*`: main 8 pt (axes, legends),
  small 6 pt (in-plot labels, the floor), tiny 5 pt (dense secondary text
  only), large 10 pt (letters). Never set a text size by hand.
- **Python.** No twin yet: lay out with plotnine-extra `|`, `/` and
  `plot_layout()`, at the same page widths and `FONT_PT`.

## A form not in the table

Run the stop-and-check above first, then work the form out from the data,
not from the form's usual look:

1. **What is one point?** Donor, sample, cell, gene. Show that unit (2, 9).
2. **What varies?** Categories, a continuous value, a signed effect, a
   direction. Pick the colour job (4) and encode groups twice (5).
3. **Is there a comparison?** Then show the test result and name it (3).
4. **Is there a design structure?** Pairing, batch, time: draw it (8).
5. **What is the order?** State it (7).
6. **Is anything missing or below detection?** Give it its own mark (10).
7. **Write the title, axes with units and the caption** (1, 6), and save the
   three files (11).

Worked examples of that procedure:

- **Kaplan–Meier curve.** Step function per group, label-keyed colours plus
  line type; a number-at-risk table under the x axis; CI band with alpha;
  censor marks; log-rank or Cox p in the plot, the test in the caption; x axis
  in days with its unit.
- **Correlation matrix.** Diverging centred at 0 with limits ±1; order by
  clustering, metric and linkage in the caption; the diagonal left blank.
- **Ridgeline of a marker per cluster.** Clusters in a stated order, alpha
  fills, a shared x axis with the unit, a median tick per ridge.
- **Spatial map.** Like an embedding: equal aspect, no frame, a scale bar in
  µm instead of axis arrows; continuous values in viridis.
- **GSEA running score.** Enrichment curve, a barcode rug of set members, NES
  and adjusted p in the plot, the gene set and ranking metric in the caption.

## Recipes

Exact ggplot2 calls for rules above (ggplot2 >= 3.5; R Graphics Cookbook 2e,
checked against the current API):

- **Per-facet text:** a data frame keyed by the facet column,
  `geom_text(aes(label = label), data = facet_labels)`; `annotate()` repeats in
  every facet.
- **Legend inside the panel:** `theme(legend.position = "inside",
  legend.position.inside = c(1, 1), legend.justification = c(1, 1))`.
- **A 95% interval from a mean:** `se * qt(0.975, n - 1)` with
  `n = sum(!is.na(x))`, never 1.96.
- **Dodged points, lines and intervals:** one object, `pd <- position_dodge(0.6)`,
  passed to every layer, or they misalign.
- **Log axes:** `scale_y_log10(labels = scales::label_log()) +
  annotation_logticks(sides = "l")`.
- **Fonts:** `cairo_pdf` embeds font subsets; do not add extrafont.

## Reviewing a figure

Critique before redesign (Riffomonas DAIJ): **Describe** what is drawn and for
whom, **Analyze** the encodings, **Interpret** what a reader would conclude,
**Judge** whether the figure supports its headline, then propose one
alternative. Rebuild from the raw data and check recomputed statistics against
the published ones before changing the form.

## The model will want to... Do not

- **…accept the library default title, legend title or axis label.** Do not:
  default labels are column names. Write each one.
- **…add a subtitle with n or the test.** Do not: n goes under the group
  labels and the test in the caption.
- **…use a rainbow, tab10/tab20, Brewer Set1 or the default categorical cycle.**
  Do not: use `categorical_palette()` keyed by label, or viridis.
- **…shrink text or let labels overlap to make them fit.** Do not: wrap,
  rotate or repel; 6 pt is the floor.
- **…draw a box for 4 donors, a violin in a results figure, or a bar with an
  error bar.** Do not:
  points plus a median crossbar under 10, a box under the points from 10.
- **…reach for a pie, a radial plot or a second y axis.** Do not: a dot plot
  or two aligned panels.
- **…set `ylim()` or `scale_y_continuous(limits = )` to zoom.** Do not: it
  drops rows before the statistics; use `coord_cartesian(ylim = )`.
- **…pick the test for the brackets itself.** Do not: the test and adjustment
  come from the analysis plan; ask if they are not stated.
- **…label every significant gene.** Do not: label the top N per direction
  only when asked.
- **…put a log axis on data with zeros, or fill missing cells with 0.** Do
  not: state the pseudocount or the dropped count, and draw "not tested" in its
  own colour.
- **…shorten an identifier to fit the axis.** Do not: keep the full symbol,
  accession or HGVS name, and rotate or wrap the labels instead.
- **…reach for matplotlib or seaborn in Python.** Do not hand-build figures in
  matplotlib or seaborn when `templates/plots.py` (plotnine) or a
  package-native standard plot covers them.
- **…invent a custom plot or plotting wrapper for a standard analysis.** Do
  not: run `scripts/standard-plots.js lookup <analysis-or-package>` first, use
  `templates/plots.*` for the 8 publication forms and the package's canonical
  plot for diagnostics and domain views.
- **…write a custom plot or new helper function without proving a gap.** Do
  not: run `scripts/standard-plots.js check-gap`, name the template and package
  functions checked, and prove what none of them supports; keep one-off gaps
  inline.
- **…caption a UMAP distance or a cluster gap as a biological distance.** Do
  not: embedding axes have no units, and the caption says so.

## Where the rules came from

The principles generalise the `fig.*` rows of the house style. The installed
`hadley-viz` skill gives the stop-and-check, the identities, log axes with
zeros, overplotting, denominators and the clustering rationale. The installed
`biology-core` skill gives measured versus derived, non-detection versus
absence, scores that are not probabilities, and context in the caption. The
Riffomonas Code Club (Pat Schloss, 2020-2026, reviewed by the user on
2026-10-28) gives no violins, the charts to avoid, coord
limits, pt text, left strips, design-led layout, draw order and LOD sentinels;
`theme_pubr` is the user's own pick from that review. The
other sources are the immgenT figure site for minimal in-plot text, Wilke's *Fundamentals of Data
Visualization* and data-to-viz for chart choice, the biology-skills review for
n and order, and the user's picks and notes on the figure gallery
(2026-10-28; all 13 forms picked the house-style reference, with the
refinements above). The bench result that motivated a separate skill: with
only the lucid-coder persona installed, agents loaded Claude Code's generic
dataviz skill for every figure task and never applied the house style.
