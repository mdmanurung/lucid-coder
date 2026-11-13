# ggplot2 recipes and figure review

## Recipes

Exact ggplot2 calls for rules in SKILL.md (ggplot2 >= 3.5; R Graphics Cookbook
2e, checked against the current API):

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
