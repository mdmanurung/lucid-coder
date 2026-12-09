"""Input edge cases for scripts/sc_de.py: NA text in lm mode, a third contrast level,
missing gene ids, the downsampling step, unlabelled cells, plot inputs and a clean
tree.

Run from the repository root with pytest; helpers come from test_sc_de.py.
"""

import json
import sys

import anndata as ad
import numpy as np
import pandas as pd
import pytest
from test_sc_de import (
    H5AD,
    LM,
    MAST,
    NPX,
    SCRIPT,
    SKILL_DIR,
    is_error,
    needs_r,
    run_with,
)
from test_sc_de import run as run_cli

sys.path.insert(0, str(SCRIPT.parent))
import sc_de  # noqa: E402


def npx_with(tmp_path, name, edit):
    npx = pd.read_csv(NPX, sep="\t", dtype=str, keep_default_na=False)
    path = tmp_path / f"{name}.tsv"
    edit(npx).to_csv(path, sep="\t", index=False)
    return str(path)


def result_of(outdir):
    return json.loads((outdir / "result.json").read_text())


def s01(npx):
    return npx["sample"] == "S01"


@pytest.fixture(scope="module")
def without_s01(tmp_path_factory):
    """The lm demo with sample S01 removed: the fit an NA row must give."""
    tmp = tmp_path_factory.mktemp("no_s01")
    path = npx_with(tmp, "no_s01", lambda x: x[~s01(x)])
    completed = run_with(tmp, LM, input=path)
    assert completed.returncode == 0, completed.stderr
    return tmp / "out"


# Issue 69: R's read.delim reads "NA" as missing, so Python must drop and count it.
@needs_r
@pytest.mark.parametrize(
    ("col", "text", "level"),
    [
        ("age", "NA", "healthy"),
        ("sex", "NA", "healthy"),
        ("status", "NA", "missing"),
        ("sex", "nan", "healthy"),
    ],
)
def test_lm_na_text_is_dropped_and_counted(tmp_path, without_s01, col, text, level):
    npx = pd.read_csv(NPX, sep="\t", dtype=str)
    assert set(npx.loc[s01(npx), "status"]) == {"healthy"}
    path = npx_with(
        tmp_path, "na", lambda x: x.assign(**{col: x[col].mask(s01(x), text)})
    )
    completed = run_with(tmp_path, LM, input=path)
    assert completed.returncode == 0, completed.stderr
    result = result_of(tmp_path / "out")
    assert result["dropped_by_level"] == {level: 50}
    assert result["n_samples"] == 39
    table = "tables/de_results.tsv"
    assert (tmp_path / "out" / table).read_bytes() == (without_s01 / table).read_bytes()


@needs_r
def test_lm_nan_value_is_one_dropped_row(tmp_path):
    path = npx_with(
        tmp_path, "nan", lambda x: x.assign(value=x["value"].mask(x.index == 0, "NaN"))
    )
    completed = run_with(tmp_path, LM, input=path)
    assert completed.returncode == 0, completed.stderr
    level = pd.read_csv(NPX, sep="\t")["status"].iloc[0]
    assert result_of(tmp_path / "out")["dropped_by_level"] == {level: 1}


# Issue 66: a third level of the contrast column is fitted but not plotted.
@needs_r
def test_lm_third_level_plots_the_two_compared_levels(tmp_path):
    path = npx_with(
        tmp_path, "other", lambda x: x.assign(status=x["status"].mask(s01(x), "other"))
    )
    completed = run_with(tmp_path, LM, input=path)
    assert completed.returncode == 0, completed.stderr
    shown = pd.read_csv(tmp_path / "out" / "figures" / "top_feature.csv")
    assert set(shown["status"]) == {"disease", "healthy"}


@needs_r
def test_mast_third_level_plots_the_two_compared_levels(tmp_path):
    adata = ad.read_h5ad(H5AD)
    t_obs = adata.obs[adata.obs["cell_type"] == "T"]
    first = t_obs.groupby("donor", observed=True).head(5).index
    adata.obs["condition"] = adata.obs["condition"].astype(str)
    adata.obs.loc[first, "condition"] = "other"
    adata.write_h5ad(tmp_path / "third.h5ad")
    completed = run_with(tmp_path, MAST, adata=str(tmp_path / "third.h5ad"))
    assert completed.returncode == 0, completed.stderr
    shown = pd.read_csv(tmp_path / "out" / "figures" / "top_feature.csv")
    assert set(shown["condition"]) == {"ctrl", "stim"}


def test_lm_single_level_factor_refused(tmp_path):
    path = npx_with(tmp_path, "one_sex", lambda x: x.assign(sex="M"))
    completed = run_with(tmp_path, LM, input=path)
    assert is_error(
        completed, "column 'sex' takes one value in the rows that enter the fit"
    )


def test_missing_gene_id_refused(tmp_path):
    adata = ad.read_h5ad(H5AD)
    ids = adata.var["gene_ids"].astype(object)
    ids.iloc[1] = np.nan
    adata.var["gene_ids"] = ids
    adata.write_h5ad(tmp_path / "no_id.h5ad")
    completed = run_with(tmp_path, MAST, adata=str(tmp_path / "no_id.h5ad"))
    assert is_error(completed, "1 gene symbol(s) have no gene id: G001")


def test_downsampling_keeps_cells_and_values():
    """BC3: kept cells, their labels and their values match the source h5ad."""
    p = {**sc_de.DEMO["mast"], "outdir": None}
    columns, _, term = sc_de.check_values(p)
    expr, obs, _, _, _, _ = sc_de.read_cells(p, columns, term)
    source = ad.read_h5ad(H5AD)
    t_obs = source.obs[source.obs["cell_type"] == "T"].astype(str)
    available = t_obs.groupby(["donor", "condition"]).size()
    kept = obs.groupby(["donor", "condition"]).size()
    assert len(kept) == 12
    # Each donor and level keeps min(--n-cells-per-donor, cells available).
    assert kept.to_dict() == available.clip(upper=50).to_dict()
    assert obs.index.isin(t_obs.index).all() and obs.index.is_unique
    for col in ["donor", "condition"]:
        wrong = obs.index[obs[col] != t_obs.loc[obs.index, col]]
        assert wrong.empty, f"{col} differs from the source for cells {list(wrong[:3])}"
    # Genes detected in >= --min-frac of the kept cells; log2 = ln / ln 2.
    x = source[obs.index].to_df().astype(np.float64)
    genes = x.columns[(x > 0).mean() >= p["min_frac"]]
    assert list(expr.index) == list(genes)
    # 1e-12 relative: one float64 division, done in a different order.
    np.testing.assert_allclose(
        expr.T.to_numpy(), x[genes].to_numpy() / np.log(2), rtol=1e-12
    )


def test_volcano_inputs_with_zero_and_missing_padj(tmp_path):
    """BC45: padj 0 is drawn at the panel edge; NaN padj rows are left out."""
    p = {**sc_de.DEMO["lm"], "outdir": None}
    table = pd.DataFrame(
        {
            "feature": ["P01", "P02", "P03"],
            "estimate": [2.0, -1.0, 0.1],
            "padj": [0.0, 0.01, np.nan],
        }
    )
    npx = pd.read_csv(NPX, sep="\t", dtype=str)

    def rows_for(feature):
        return npx[npx["feature"] == feature].assign(
            **{feature: lambda d: d["value"].astype(float)}
        )

    captions = sc_de.draw_figures(
        tmp_path, table, rows_for, p, ["status", "disease", "healthy"], "estimate"
    )
    assert set(captions) == {"volcano", "top_feature"}
    volcano = pd.read_csv(tmp_path / "volcano.csv")
    assert volcano["feature"].tolist() == ["P01", "P02"]
    assert "Volcano plot of 2 features" in captions["volcano"]


@needs_r
def test_run_leaves_the_skill_tree_clean(tmp_path):
    before = sorted(p for p in SKILL_DIR.rglob("*") if "__pycache__" not in p.parts)
    completed = run_cli("--demo", "--mode", "lm", "--outdir", str(tmp_path / "out"))
    assert completed.returncode == 0, completed.stderr
    after = sorted(p for p in SKILL_DIR.rglob("*") if "__pycache__" not in p.parts)
    assert after == before


def unlabelled_h5ad(tmp_path):
    """The mast demo with 5 non-T cells unlabelled (3 NaN, 2 text "nan")."""
    adata = ad.read_h5ad(H5AD)
    other = adata.obs_names[adata.obs["cell_type"] != "T"][:5]
    assert len(other) == 5
    labels = adata.obs["cell_type"].astype(object)
    labels[other[:3]] = np.nan
    labels[other[3:]] = "nan"
    adata.obs["cell_type"] = labels
    adata.write_h5ad(tmp_path / "unlabelled.h5ad")
    return str(tmp_path / "unlabelled.h5ad")


@needs_r
def test_mast_counts_cells_with_no_cell_type(tmp_path):
    """Unlabelled cells are in no cell type: counted, reported, numbers unchanged."""
    (tmp_path / "demo").mkdir()
    completed = run_with(tmp_path / "demo", MAST)
    assert completed.returncode == 0, completed.stderr
    demo = tmp_path / "demo" / "out"
    assert result_of(demo)["n_unlabelled"] == 0
    assert "no cell_type label" not in (demo / "report.md").read_text()
    completed = run_with(tmp_path, MAST, adata=unlabelled_h5ad(tmp_path))
    assert completed.returncode == 0, completed.stderr
    out = tmp_path / "out"
    assert result_of(out)["n_unlabelled"] == 5
    report = (out / "report.md").read_text()
    assert report.count("5 cells have no cell_type label") == 1
    table = "tables/de_results.tsv"
    assert (out / table).read_bytes() == (demo / table).read_bytes()
