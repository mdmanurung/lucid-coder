# pseudobulk-de: tutorial evidence

Moved from SKILL.md. Corpus counts behind the parameter questions and gotchas.

- `--design`: the liana Kang tutorial omits the patient term for paired data. It fits `condition` alone on 8 patients measured before and after stimulation (2 kai notebooks, `saezlab/liana-py` and its copy).
- `--min-cells`: 10 in 14 of 16 kai `get_pseudobulk` calls that set it. kai also drops samples under `min_counts=1000` summed counts in 13 of 16 calls.
- Pre-filtering: 14 of 16 kai DESeq2 notebooks stack two filters, and one stacks three. Decoupler's tutorials use `filter_by_expr`.
- `%%capture` and `quiet=True`: the liana Kang tutorial does both.
- Normalised counts: 1 of 30 kai `get_pseudobulk` notebooks sums a layer named `normalised_counts`.
- Hand recount: in one acumen run the agent counted detection over pseudobulk samples instead of cells and answered 11/9299; the expected answer was 11/456.
