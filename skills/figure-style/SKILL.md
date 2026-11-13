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

Draw figures the way this lab does, also for a plot type you have never been
shown. Rules are principles, so they carry over to new forms. Exact values and
sources are the `fig.*` rows in
`${CLAUDE_PLUGIN_ROOT}/skills/lucid-coder/references/house-style.md`; the
drawing code is `${CLAUDE_PLUGIN_ROOT}/templates/plots.R` and `plots.py`
(source `theme.*` and `palettes.*` first; copy all four into the project).

The reader is a colleague in a paper or a lab meeting, with the figure and
caption but not the code. They must see what was measured, on how many units,
with which test. Every choice below serves that reader.

## Libraries

- **R:** ggplot2, `ggpubr::stat_pwc` for brackets, patchwork for layout,
  ComplexHeatmap with circlize for annotated heatmaps.
- **Python:** plotnine with plotnine-extra, `plotnine_extra.stat_pwc` for
  brackets. Read `references/python-libraries.md` before writing Python: it
  lists the layout, facet and bracket arguments. Never use matplotlib, seaborn
  or statannotations for a new figure.
- The `plotnine` and `ggplot2` skills hold the API references. Never invent an
  argument.

## Before you plot: stop and check

This list comes from HadleyViz and biology-core. Answer these from the data and the analysis before mapping anything to an
aesthetic. If one stays unknown, say so in the caption; do not fill it with a
common default.

1. **The question.** Distribution, group comparison, association, time course,
   composition, or high-dimensional structure.
2. **The units.** The experimental unit (donor, sample) versus the observation
   unit (cell, read). Note nesting, pairing and repeated measures.
3. **The identities.** Exact identifiers as the source gives them: gene symbol
   plus Ensembl ID where both exist, variants in HGVS on a stated transcript
   (MANE Select where possible). Never truncate or remap one silently.
4. **The scale.** Note each transform: log, CPM, z-score, CLR. A log axis needs
   a stated treatment of zeros (a pseudocount, or "zeros not shown, n = k").
5. **The context.** Species, tissue, cell type, condition, time point, assay,
   and genome build for genomic panels, all in the caption.
6. **Measured versus derived.** Label observed values, model scores,
   predictions and transferred labels as what they are.

## Eleven principles

1. **Name it, then explain it below.** One short descriptive title: the gene,
   the population, or the comparison ("ISG15 in CD14+ monocytes"). A title may
   name the data reduction ("CD14+ monocyte pseudobulks (top 500 HVGs)"). No subtitle
   and no caption in the plot. The caption sits in the report under the figure,
   at most 60 words: what is shown, then how (n, test, adjustment, reduction,
   seed, thresholds).
2. **Show the unit of replication.** Each donor or sample is a visible point
   over any summary. Under 10 per group: points plus a median line, no box.
   Write n under each group label on a second line: `ctrl\n(n = 4)`.
3. **Make inference visible and honest.** A comparison shows its p-value
   bracket with the adjusted p (`stat_pwc` in both languages; paired data use
   the paired test and the subject column). The test and the adjustment come
   from the analysis, never a default, and the caption names both. No stars
   without a named test. Error bars or bands name what they are (SD, SE or 95%
   CI) and appear only when n supports them. Claim no more than the evidence:
   an association is never drawn or captioned as a cause, a score is never
   labelled a probability, and a fitted line does not extend past the data.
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
6. **Axes carry meaning, and every label reads at print size.** Every axis and
   legend title names the quantity and its unit, never a raw column name. Math
   is typeset: `expression(log[2]~"fold change")` or `r"$\log_2$ fold change"`.
   Bars start at 0. Crowded category labels rotate 90°. Embeddings have equal
   aspect, no frame and no ticks, with two short corner arrows ("UMAP 1",
   "UMAP 2"). PCA axes state the variance explained. Text is at least 6 pt at
   the final width. Text on a coloured fill takes `text_colour(fill)`; light
   series colours (yellow, sand) switch to black. Labels never overlap: repel
   with a seed, wrap or rotate; never shrink below 6 pt to fit.
7. **Order is information.** Natural orders stay (time, dose, ctrl before
   stim); unordered categories sort by value. A heatmap states its order basis
   in the caption: clustered (metric and linkage) or fixed by label.
8. **Mark the design, not decoration.** Rows, columns and colour follow the
   design as the methods describe it. Draw order is emphasis: reference lines
   first, context in grey, the focus last. Thresholds are dashed lines. Lines
   join paired samples only when the design is paired; never show paired data
   as two independent boxes. Heatmaps carry an annotation bar for each design
   variable (condition, cell type); cluster only for a biological reason the
   caption states. Proportions share one stated denominator ("% of cells per
   sample"). Label the top N items only when asked, N per direction.
9. **Show every point.** In results figures, distributions are jittered points
   over a summary, never a violin (QC review plots of per-cell metrics may use
   violins): n < 10 a median crossbar, n ≥ 10 a box with `outlier.shape = NA`
   under the points. Overlapping densities get alpha fills. Jitter takes a
   seed. Too many points to read: rasterise, then alpha, then
   `geom_pointdensity()`, hexbin or a 2D density. No pie, radial or dual-axis
   chart; many categories by group is a dot plot sorted by value, not grouped
   bars.
10. **Missing is not zero.** A gene that was filtered, undetected, below the
    detection limit or not measured gets its own mark or colour, labelled "not
    tested" or "not detected", never a 0 or the colour of "no change". On a
    log axis, non-detects sit at a sentinel under a labelled LOD line.
11. **One build, three files.** `ggpubr::theme_pubr(base_size = 8)` (Python:
    `theme_classic(base_size = 8)` in `theme.py`), sizes from `FONT_PT`; text
    geoms in pt (`size.unit = "pt"`); zoom with `coord_cartesian()`, never
    scale limits; facet strips left, outside, no box; size in mm (89 single
    column, 183 double); `cairo_pdf` plus a PNG for review plus the source-data
    CSV of the plotted frame, all through `save_panel()`. Never a JPEG, never
    3D.

Read `references/forms.md` for how these land on the 12 forms the user has
judged (box, slopegraph, forest, heatmap, PCA, composition, volcano, dot plot,
UMAP, multi-panel) with the matching template call. Check it before drawing
any of them.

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
- **Python.** No twin yet; see `references/python-libraries.md`.

## A form not in the forms reference

Run the stop-and-check first, then work the form out from the data, not from
the form's usual look:

1. **What is one point?** Donor, sample, cell, gene. Show that unit (2, 9).
2. **What varies?** Categories, a continuous value, a signed effect, a
   direction. Pick the colour job (4) and encode groups twice (5).
3. **Is there a comparison?** Show the test result and name it (3).
4. **Is there a design structure?** Pairing, batch, time: draw it (8).
5. **What is the order?** State it (7).
6. **Is anything missing or below detection?** Give it its own mark (10).
7. **Write the title, axes with units and the caption** (1, 6), and save the
   three files (11).

`references/forms.md` ends with worked examples (Kaplan–Meier, correlation
matrix, ridgeline, spatial map, GSEA running score). Read
`references/recipes.md` for exact ggplot2 calls (per-facet text, legend inside
the panel, 95% interval, dodging, log axes) and for the Describe, Analyze,
Interpret, Judge procedure when asked to review a figure.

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
  error bar.** Do not: points plus a median crossbar under 10, a box under the
  points from 10.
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
- **…reach for matplotlib or seaborn in Python.** Do not: use plotnine with
  plotnine-extra, so the figure matches its R twin.
- **…caption a UMAP distance or a cluster gap as a biological distance.** Do
  not: embedding axes have no units, and the caption says so.

Provenance of the rules is in `references/sources.md`; read it only when asked
where a rule came from.
