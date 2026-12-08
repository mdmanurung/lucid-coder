"""Edge-input tests for signature_scoring.py: X_umap, long set names, handoffs, docs.

Helpers come from test_signature_scoring.py; run from skills/signature-scoring.
"""

import importlib.util

import anndata as ad
import numpy as np
import pandas as pd
import pytest
from test_signature_scoring import (
    DEMO_SETS,
    SCRIPT,
    SKILL_DIR,
    edited_demo,
    gene_sets,
    is_error,
    run,
    run_with,
)

# 40 characters, the length of a long MSigDB hallmark name plus a suffix.
LONG_NAME = "HALLMARK_INTERFERON_ALPHA_RESPONSE_UP_V2"


@pytest.mark.parametrize("bad", [np.nan, np.inf, -np.inf], ids=["nan", "inf", "-inf"])
def test_non_finite_umap_refused(tmp_path, bad):
    """A non-finite X_umap row stops the run instead of reaching the figure CSVs."""

    def corrupt(adata):
        adata.obsm["X_umap"][0, 0] = bad

    completed = run_with(tmp_path, adata=edited_demo(tmp_path, corrupt))
    assert is_error(completed, "obsm['X_umap'] has 1 non-finite")


def test_long_set_name_fits_the_figures(tmp_path):
    """A 40-character set name is wrapped, so no axis or colour-bar title clips."""
    assert len(LONG_NAME) == 40
    text = DEMO_SETS.read_text().replace("sig_up", LONG_NAME)
    completed = run_with(tmp_path, gene_sets=gene_sets(tmp_path, text))
    assert completed.returncode == 0, completed.stderr
    assert "WARNING: figure" not in completed.stderr
    figures = tmp_path / "out" / "figures"
    assert (figures / f"score_by_group_{LONG_NAME}.png").stat().st_size > 0
    assert (figures / f"score_umap_{LONG_NAME}.png").stat().st_size > 0


def test_saved_outputs_reload_with_the_scores(tmp_path):
    """scored.h5ad and sample_scores.tsv, the next skills' inputs, hold the values.

    The sample means are recomputed here from cell_scores.tsv.
    """
    completed = run("--demo", "--outdir", str(tmp_path / "out"))
    assert completed.returncode == 0, completed.stderr
    out = tmp_path / "out"
    cells = pd.read_csv(out / "tables" / "cell_scores.tsv", sep="\t", index_col="cell")
    scored = ad.read_h5ad(out / "data" / "scored.h5ad")
    assert scored.n_obs == len(cells) == 400
    for name in ("sig_null", "sig_up"):
        stored = scored.obs[f"score_genes_{name}"].loc[cells.index]
        np.testing.assert_allclose(stored, cells[name], rtol=1e-6)
    means = pd.read_csv(out / "tables" / "sample_scores.tsv", sep="\t")
    want = (
        cells.melt(id_vars=["sample", "group"], value_vars=["sig_null", "sig_up"])
        .groupby(["variable", "sample"])["value"]
        .mean()
    )
    got = means.set_index(["feature", "subject"])["value"]
    assert len(got) == len(want) == 16
    np.testing.assert_allclose(got.loc[want.index], want, rtol=1e-6)


def test_skill_md_examples_give_every_required_flag(monkeypatch):
    """Each SKILL.md example names every required flag and its engine's flag."""
    monkeypatch.syspath_prepend(str(SCRIPT.parent))
    spec = importlib.util.spec_from_file_location("signature_scoring", SCRIPT)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    text = (SKILL_DIR / "SKILL.md").read_text()
    block = text.split("```bash")[1].split("```")[0]
    examples = [e for e in block.split("\n\n") if "--method " in e]
    assert len(examples) == 2
    for example in examples:
        method = "aucell" if "--method aucell" in example else "score_genes"
        for key in [*script.REQUIRED, *script.ENGINE_ARGS[method]]:
            assert f"--{key.replace('_', '-')} " in example, (method, key)
