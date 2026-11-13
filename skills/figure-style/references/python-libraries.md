# Python figure libraries

Python figures use plotnine with plotnine-extra (`from plotnine_extra import *`
also gives all of plotnine). They read like their ggplot2 twin, layer for
layer. plotnine-extra supplies:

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

Do not use matplotlib, seaborn or statannotations for a new figure.
There is no Python twin of `compose_figure()` yet: lay out with `|`, `/` and
`plot_layout()`, at the same page widths and `FONT_PT`.
