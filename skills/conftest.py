"""Warning policy for the skill CLI tests (BETTERCODE-PLAN item 20).

Each test runs its skill script as a subprocess that inherits os.environ, so
a pytest -W flag never reaches the script; PYTHONWARNINGS does. A FutureWarning
raised in skill code fails the test. Each ignore names one upstream warning by
its message and the exact module it is attributed to.
"""

import os

# (message prefix, module, why it is upstream). -W fields split on ":" and
# entries on ",", so a message here holds neither.
UPSTREAM = [
    (
        "The default of observed=False is deprecated",
        "liana.method._pipe_utils._pre",
        "liana 1.10.0 calls groupby on a categorical without observed= (ccc)",
    ),
    (
        "The method uns_keys is deprecated",
        "liana.method.sc._liana_pipe",
        "liana 1.10.0 calls AnnData.uns_keys(), deprecated in anndata 0.13 (ccc)",
    ),
    (
        "`__version__` is deprecated",
        "celltypist.classifier",
        "celltypist 1.7.1 reads scanpy.__version__ at import (sc-annotate)",
    ),
    (
        "The method obsm_keys is deprecated",
        "scvelo.tools.velocity_embedding",
        "scvelo 0.3.4 calls AnnData.obsm_keys(), deprecated in anndata 0.13 (velocity)",
    ),
]


def pytest_configure(config):
    # Later -W entries take precedence, so each ignore beats the error.
    ignores = [f"ignore:{msg}:FutureWarning:{mod}" for msg, mod, _ in UPSTREAM]
    os.environ["PYTHONWARNINGS"] = ",".join(["error::FutureWarning", *ignores])
