"""Input edge cases for scripts/pseudobulk_de.py: conservation of the per-sample sums,
missing gene ids, unlabelled cells, plot inputs and a clean tree.

Run from the repository root with pytest; helpers come from test_pseudobulk_de.py.
"""

import json
import sys

import anndata as ad
import numpy as np
import pandas as pd
from scipy import sparse
from test_pseudobulk_de import (  # noqa: F401 - fixture
    DEMO,
    SCRIPT,
    SKILL_DIR,
    demo_out,
    is_error,
    run,
    run_with,
)

sys.path.insert(0, str(SCRIPT.parent))
import pseudobulk_de  # noqa: E402

P = {**pseudobulk_de.DEMO}


def demo_pseudobulk():
    terms, (factor, num, den) = pseudobulk_de.check_values(P)
    return pseudobulk_de.build_pseudobulk(P, terms, factor, [num, den])


def expected_sums():
    """Per-sample sums recomputed from the demo h5ad: kept samples, kept genes."""
    adata = ad.read_h5ad(DEMO)
    t_cells = adata[adata.obs["cell_type"] == "T"]
    samples = t_cells.obs["sample"].astype(str).to_numpy()
    n_cells = pd.Series(samples).value_counts()
    kept = sorted(n_cells.index[n_cells >= P["min_cells"]])
    x = pd.DataFrame(t_cells.X.toarray().astype(np.int64), columns=t_cells.var_names)
    in_kept = np.isin(samples, kept)
    genes = x.columns[(x[in_kept] > 0).mean() >= P["min_frac"]]
    sums = x[genes].groupby(samples).sum().T[kept]
    return sums, n_cells[kept], t_cells.obs.astype(str)


def test_sums_conserve_counts_and_cells():
    """BC3: summed counts and n_cells equal the cells of the kept samples."""
    counts, meta, _, _ = demo_pseudobulk()
    sums, n_cells, _ = expected_sums()
    assert len(sums.columns) == 12 and len(sums) == 250
    pd.testing.assert_frame_equal(counts, sums, check_names=False)
    assert meta["n_cells"].to_dict() == n_cells.to_dict()
    assert int(counts.to_numpy().sum()) == int(sums.to_numpy().sum())


def test_each_sample_keeps_its_donor_and_condition():
    """BC3: per-sample covariates equal the source; a mismatch names the sample."""
    _, meta, _, _ = demo_pseudobulk()
    _, _, obs = expected_sums()
    source = obs.groupby("sample")[["patient", "condition"]].first()
    assert len(meta) == 12
    for sample, row in meta.iterrows():
        for col in ["patient", "condition"]:
            assert row[col] == source.loc[sample, col], f"{sample}: {col}"


def test_saved_counts_reload_to_the_recompute(demo_out):  # noqa: F811
    """BC45: the table variance-partition reads holds the recomputed sums."""
    sums, _, _ = expected_sums()
    saved = pd.read_csv(demo_out / "tables" / "pseudobulk_counts.tsv", sep="\t")
    assert saved["gene_id"].str.startswith("ENSG9").all()
    saved = saved.drop(columns="gene_id").set_index("gene_symbol")
    pd.testing.assert_frame_equal(saved, sums, check_names=False)
    meta = pd.read_csv(demo_out / "tables" / "sample_meta.tsv", sep="\t", index_col=0)
    assert list(meta.index) == list(sums.columns)


def test_missing_gene_id_refused(tmp_path):
    adata = ad.read_h5ad(DEMO)
    ids = adata.var["gene_ids"].astype(object)
    ids.iloc[1] = np.nan
    adata.var["gene_ids"] = ids
    adata.write_h5ad(tmp_path / "no_id.h5ad")
    completed = run_with(tmp_path, adata=str(tmp_path / "no_id.h5ad"))
    assert is_error(completed, "1 gene symbol(s) have no gene id: G001")


def test_volcano_floors_zero_padj_and_skips_missing(tmp_path):
    """BC45: padj 0 is floored at 1e-300 for -log10; NaN padj rows are not drawn."""
    counts, meta, _, _ = demo_pseudobulk()
    de = pd.DataFrame(
        {
            "gene": counts.index,
            "base_mean": 10.0,
            "log2_fc": 1.0,
            "pvalue": 0.5,
            "padj": 0.5,
            "significant": False,
        }
    )
    de.loc[0, "padj"] = 0.0
    de.loc[1, "padj"] = np.nan
    pseudobulk_de.draw_figures(
        tmp_path, counts, meta, de, P, "condition", "stim", "ctrl"
    )
    volcano = pd.read_csv(tmp_path / "volcano.csv")
    assert len(volcano) == len(de) - 1
    assert volcano["padj"].min() == 1e-300


def test_run_leaves_the_skill_tree_clean(tmp_path):
    before = sorted(p for p in SKILL_DIR.rglob("*") if "__pycache__" not in p.parts)
    completed = run("--demo", "--outdir", str(tmp_path / "out"))
    assert completed.returncode == 0, completed.stderr
    after = sorted(p for p in SKILL_DIR.rglob("*") if "__pycache__" not in p.parts)
    assert after == before


def test_gene_at_min_frac_is_kept(tmp_path):
    """A gene detected in exactly --min-frac of the kept cells is tested."""
    adata = ad.read_h5ad(DEMO)
    obs = adata.obs.astype(str)
    in_type = obs["cell_type"] == "T"
    n_cells = obs.loc[in_type, "sample"].value_counts()
    in_kept = in_type & obs["sample"].isin(n_cells.index[n_cells >= P["min_cells"]])
    # Cut kept cells evenly across samples to a power of 2; each detected
    # fraction k / n is then exact in floating point.
    n = 2 ** int(np.log2(in_kept.sum()))
    kept_obs = obs[in_kept]
    rank = kept_obs.groupby("sample").cumcount().sort_values(kind="stable")
    cut = rank.index[n:]
    assert (kept_obs.drop(cut)["sample"].value_counts() >= P["min_cells"]).all()
    adata = adata[~adata.obs_names.isin(cut)].copy()
    kept_cells = np.flatnonzero(in_kept[adata.obs_names].to_numpy())
    assert len(kept_cells) == n
    # The first two genes are detected in n / 8 and n / 8 - 1 kept cells only.
    x = adata.X.toarray()
    x[:, :2] = 0
    x[kept_cells[: n // 8], 0] = 1
    x[kept_cells[: n // 8 - 1], 1] = 1
    adata.X = sparse.csr_matrix(x)
    adata.write_h5ad(tmp_path / "edge.h5ad")
    p = {**P, "adata": str(tmp_path / "edge.h5ad"), "min_frac": 0.125}
    terms, (factor, num, den) = pseudobulk_de.check_values(p)
    counts, *_ = pseudobulk_de.build_pseudobulk(p, terms, factor, [num, den])
    first, second = adata.var_names[:2]
    assert first in counts.index and second not in counts.index


def test_cells_with_no_cell_type_are_counted(tmp_path, demo_out):  # noqa: F811
    """Unlabelled cells are in no cell type: counted, reported, numbers unchanged."""
    adata = ad.read_h5ad(DEMO)
    other = adata.obs_names[adata.obs["cell_type"] != "T"][:5]
    assert len(other) == 5
    labels = adata.obs["cell_type"].astype(object)
    labels[other[:3]] = np.nan
    labels[other[3:]] = "nan"
    adata.obs["cell_type"] = labels
    adata.write_h5ad(tmp_path / "unlabelled.h5ad")
    done = run_with(tmp_path, adata=str(tmp_path / "unlabelled.h5ad"))
    assert done.returncode == 0, done.stderr
    out = tmp_path / "out"
    assert json.loads((demo_out / "result.json").read_text())["n_unlabelled"] == 0
    assert "no cell_type label" not in (demo_out / "report.md").read_text()
    assert json.loads((out / "result.json").read_text())["n_unlabelled"] == 5
    report = (out / "report.md").read_text()
    assert report.count("5 cells have no cell_type label") == 1
    table = "tables/de_results.tsv"
    assert (out / table).read_bytes() == (demo_out / table).read_bytes()
