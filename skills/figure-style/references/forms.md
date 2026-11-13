# Forms the user has judged

How the principles in SKILL.md land on forms the user has already judged.
Templates live in `templates/plots.R` and `plots.py`.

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

## Worked examples for a form not in the table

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
