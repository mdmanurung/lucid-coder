"""Input edge cases for scripts/enrichment.py: a rank column that cannot rank genes.

fgsea on a constant or all-zero statistic still reports significant sets (issue 59),
so the script refuses it before R runs; these tests need no Rscript.
"""

import sys

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest
from test_enrichment import DE, EXAMPLES, FGSEA, SCRIPT, is_error, run_with


@pytest.mark.parametrize(
    ("value", "n_distinct"), [("1.0", 1), ("0", 1), ("NA", 0)], ids=str
)
def test_constant_rank_column_refused(tmp_path, value, n_distinct):
    table = pd.read_csv(EXAMPLES / "demo_T.tsv", sep="\t", dtype=str)
    table["stat"] = value
    path = tmp_path / "T.tsv"
    table.to_csv(path, sep="\t", index=False)
    completed = run_with(tmp_path, FGSEA, de=[f"T={path}", DE[1]])
    assert is_error(
        completed,
        f"column 'stat' in contrast 'T' has {n_distinct} distinct value(s) after NA "
        "rows are dropped; fgsea needs at least 2 to rank genes",
    )


def test_dotplot_takes_padj_of_zero(tmp_path):
    """padj 0 (fgsea's floor can round to it) is drawn at -log10 1e-300, not Inf."""
    sys.path.insert(0, str(SCRIPT.parent))
    import enrichment

    table = pd.DataFrame(
        {
            "contrast": ["T", "T", "Mono", "Mono"],
            "set": ["A", "B", "A", "B"],
            "nes": [3.0, -0.5, 0.2, np.nan],
            "padj": [0.0, 0.8, 0.9, np.nan],
            "significant": [True, False, False, False],
        }
    )
    p = {"padj_max_sets": 0.05, "limit": 2.5}
    plt.switch_backend("Agg")
    captions = enrichment.draw_figures(
        tmp_path, table, p, ["T", "Mono"], "nes", "NES", None, None
    )
    assert set(captions) == {"dotplot", "heatmap"}
    drawn = pd.read_csv(tmp_path / "dotplot.csv")
    top = drawn.loc[(drawn["set"] == "A") & (drawn["contrast"] == "T")]
    assert top["neg_log10_padj"].tolist() == [300.0]
    assert np.isfinite(drawn["neg_log10_padj"].dropna()).all()
