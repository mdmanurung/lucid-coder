"""Edge-input tests for variance_partition.py: text counts, one-level terms, gene ids.

Helpers come from test_variance_partition.py; run from skills/variance-partition
with pytest. One test calls R.
"""

import json

import anndata as ad
import numpy as np
import pandas as pd
from test_variance_partition import (
    ADATA_ARGS,
    COUNTS,
    META,
    is_error,
    needs_r,
    run_with,
    write_cells,
)


def test_text_in_counts_refused(tmp_path):
    counts = pd.read_csv(COUNTS, sep="\t", dtype=str)
    counts.iloc[0, 2] = "abc"
    path = tmp_path / "text.tsv"
    counts.to_csv(path, sep="\t", index=False)
    completed = run_with(tmp_path, counts=str(path))
    assert is_error(completed, f"counts in {path} must be non-negative integers")


def test_one_level_random_term_refused(tmp_path):
    meta = pd.read_csv(META, sep="\t").assign(condition="ctrl")
    meta.to_csv(tmp_path / "meta.tsv", sep="\t", index=False)
    completed = run_with(tmp_path, meta=str(tmp_path / "meta.tsv"))
    assert is_error(
        completed, "column 'condition' has one level (ctrl); a term needs at least 2"
    )


def test_missing_gene_id_in_counts_refused(tmp_path):
    counts = pd.read_csv(COUNTS, sep="\t")
    counts.loc[1, "gene_id"] = np.nan
    path = tmp_path / "ids.tsv"
    counts.to_csv(path, sep="\t", index=False)
    completed = run_with(tmp_path, counts=str(path))
    assert is_error(completed, "1 gene symbol(s) have no gene id: G001")


def test_missing_gene_id_in_adata_refused(tmp_path):
    path = write_cells(tmp_path / "cells.h5ad", {})
    adata = ad.read_h5ad(path)
    adata.var["gene_ids"] = adata.var["gene_ids"].astype(object)
    adata.var.iloc[1, adata.var.columns.get_loc("gene_ids")] = np.nan
    adata.write_h5ad(path)
    completed = run_with(tmp_path, args=ADATA_ARGS, adata=str(path))
    assert is_error(completed, "1 gene symbol(s) have no gene id: G001")


@needs_r
def test_one_term_formula_draws_every_figure(tmp_path):
    """One term: a 1 x 1 canonical correlation, no pair, every figure still drawn."""
    completed = run_with(tmp_path, formula="~ (1|donor)")
    assert completed.returncode == 0, completed.stderr
    out = tmp_path / "out"
    result = json.loads((out / "result.json").read_text())
    assert result["max_cancor"] is None
    assert result["chat_summary_lines"][3] == (
        "One term: no canonical correlation to check."
    )
    heat = pd.read_csv(out / "figures" / "cancor_heatmap.csv")
    assert heat["canonical correlation"].tolist() == [1.0]
    fractions = pd.read_csv(out / "tables" / "variance_fractions.tsv", sep="\t")
    assert np.allclose(fractions[["donor", "Residuals"]].sum(axis=1), 1)
    for name in ("variance_violin", "percent_bars", "cancor_heatmap"):
        assert (out / "figures" / f"{name}.png").stat().st_size > 0, name
