"""Edge-input and handoff tests for milo_da.py.

Helpers come from test_milo_da.py; run from skills/milo-da with pytest.
"""

import os
import subprocess
import sys

import anndata as ad
import mudata as md
import pandas as pd
from test_milo_da import (  # noqa: F401
    ARGS,
    DEMO,
    SCRIPT,
    demo_out,
    edited_demo,
    is_error,
    run_with,
)


def test_no_cells_refused(tmp_path):
    ad.read_h5ad(DEMO)[:0].copy().write_h5ad(tmp_path / "empty.h5ad")
    completed = run_with(tmp_path, adata=str(tmp_path / "empty.h5ad"))
    assert is_error(completed, "--adata has no cells")


def test_one_level_design_term_refused(tmp_path):
    def one_level(adata):
        adata.obs["condition"] = "A"

    completed = run_with(tmp_path, adata=edited_demo(tmp_path, one_level))
    assert is_error(
        completed,
        "design column 'condition' has one level (A); a design term needs at least 2",
    )
    assert not (tmp_path / "out").exists()


def test_edger_without_rpy2_refused(tmp_path):
    """An rpy2 that fails to import stops --solver edger and leaves no outdir."""
    (tmp_path / "rpy2").mkdir()
    (tmp_path / "rpy2" / "__init__.py").write_text("raise ImportError('no R')\n")
    argv = [x for k, v in {**ARGS, "--solver": "edger"}.items() for x in (k, v)]
    completed = subprocess.run(
        [sys.executable, str(SCRIPT), *argv, "--outdir", str(tmp_path / "out")],
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "PYTHONPATH": str(tmp_path), "PYTHONDONTWRITEBYTECODE": "1"},
    )
    assert is_error(
        completed, "--solver edger needs R, rpy2 and edgeR; rpy2 is not installed"
    )
    assert not (tmp_path / "out").exists()


def test_saved_h5mu_reloads_with_the_table(demo_out):  # noqa: F811
    """data/milo.h5mu reloads and holds the nhood statistics of tables/nhoods.tsv."""
    var = md.read_h5mu(demo_out / "data" / "milo.h5mu")["milo"].var
    assert var.shape[0] == 75
    nhoods = pd.read_csv(demo_out / "tables" / "nhoods.tsv", sep="\t")
    saved = var.set_axis(var.index.astype(int)).loc[nhoods["nhood"]]
    for col in ("logFC", "PValue", "SpatialFDR"):
        pd.testing.assert_series_equal(
            saved[col].reset_index(drop=True), nhoods[col], check_names=False
        )
    assert (saved["Nhood_size"].to_numpy() == nhoods["size"].to_numpy()).all()
