"""Shared pipeline-skill contract; see docs/pipeline-skills.md.

Every skills/<name>/scripts/<name>.py vendors this file next to plots.py and uses it
so all pipeline skills fail, write and record the same way (ClawBio F-05..F-09,
F-16..F-20, F-33). The analysis itself stays in the skill script.
"""

import argparse
import hashlib
import json
import os
import random
import shlex
import subprocess
import sys
import tempfile
import traceback
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import numpy as np


class SkillError(ValueError):
    """Bad input or a refused run: printed as `ERROR: <message>`, exit 2."""


def fail(errors, key, **fields):
    raise SkillError(errors[key].format(**fields))


def check_rules(errors, rules):
    """Stop on the first (flag, value, ok, rule) whose `ok` is False, in list order,
    with the skill's `bad_value` message."""
    for arg, value, ok, rule in rules:
        if not ok:
            fail(errors, "bad_value", arg=arg, rule=rule, value=value)


def flag(key):
    return f"--{key.replace('_', '-')}"


def printable(text):
    """One line of printable text: a newline or control character in a data string
    (a gene name, a group label) becomes a space, so it cannot start a new line."""
    return "".join(c if c.isprintable() else " " for c in str(text))


# How NaN and pd.NA read after astype(str). "None" is left out: it names a real
# control arm, so only check_gene_ids reads it as missing.
MISSING_TEXT = {"", "nan", "<na>"}


def missing_labels(values):
    """True where a label is missing: NaN, None, pd.NA, blank, or their text form."""
    return values.isna() | values.astype(str).str.strip().str.lower().isin(MISSING_TEXT)


def is_file(text):
    """True if text names an existing file; text too long for a path is not one."""
    try:
        return Path(text).is_file()
    except OSError:
        return False


def group_categories(groups):
    """Group labels as a categorical; an existing categorical is used as is.

    A categorical keeps its order and categories: a text "nan" or blank category
    (anndata stores string obs columns as categoricals) is a group of its own,
    and only a NaN code is in no group. Other labels become text in sorted order
    (numbers sort as text), and a missing label (missing_labels) stays missing:
    that cell is in no group.
    """
    import pandas as pd

    if isinstance(groups.dtype, pd.CategoricalDtype):
        return groups
    labels = groups.astype(str).mask(missing_labels(groups))
    return pd.Categorical(labels, categories=sorted(set(labels.dropna())))


def parse_required(parser, required, demo, argv, optional=(), demo_extra=("outdir",)):
    """Parse argv; every analysis arg is required unless --demo pins them all.

    `required` lists dest names with no default (each one is a grill question).
    `demo` maps every required arg (and any optional) to its demo-only value.
    Beside --demo only the `demo_extra` args may be given.
    """
    parser.add_argument("--outdir")
    parser.add_argument("--demo", action="store_true")

    # A bad flag or value is an input error: `ERROR:` and exit 2, no usage block.
    def refuse(message):
        raise SkillError(message)

    parser.error = refuse
    args = vars(parser.parse_args(argv))
    if args.pop("demo"):
        given = [k for k in [*required, *optional] if args[k] is not None]
        conflicts = [k for k in given if k not in demo_extra]
        if conflicts:
            raise SkillError(
                "--demo fixes the analysis arguments; drop: "
                + " ".join(flag(k) for k in conflicts)
            )
        return {**demo, **{k: v for k, v in args.items() if v is not None}}
    missing = [k for k in [*required, "outdir"] if args[k] is None]
    if missing:
        raise SkillError(
            "missing required arguments: "
            + " ".join(flag(k) for k in missing)
            + "; ask the user, or use --demo"
        )
    return args


def seed_everything(seed):
    random.seed(seed)
    np.random.seed(seed)


def make_outdir(path):
    """Create <outdir>/{tables,figures}; refuse an existing outdir."""
    outdir = Path(path)
    if outdir.exists():
        raise SkillError(f"outdir already exists: {outdir}; pick a new one")
    for sub in ("tables", "figures"):
        (outdir / sub).mkdir(parents=True)
    return outdir


def sha256(path):
    with open(path, "rb") as handle:  # streamed: inputs can be larger than memory
        return hashlib.file_digest(handle, "sha256").hexdigest()


def package_versions(packages):
    lines = [f"python {sys.version.split()[0]}"]
    for pkg in packages:
        try:
            lines.append(f"{pkg} {version(pkg)}")
        except PackageNotFoundError:
            lines.append(f"{pkg} not installed")
    return lines


def provenance(script):
    """environment.txt lines naming the plugin release, commit, lock file and cpus."""
    root = Path(script).resolve().parents[3]
    prov_file = root / "hooks" / "provenance.json"
    prov = json.loads(prov_file.read_text()) if prov_file.is_file() else {}
    try:
        git = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            check=False,
        )
        commit = (
            git.stdout.strip()
            if git.returncode == 0
            else prov.get("git_commit", "not a repo")
        )
    except FileNotFoundError:
        commit = prov.get("git_commit", "not installed")
    # sched_getaffinity counts the cpus this process may use; macOS lacks it.
    cpus = (
        len(os.sched_getaffinity(0))
        if hasattr(os, "sched_getaffinity")
        else os.cpu_count()
    )
    release = None
    for manifest in (root / ".claude-plugin" / "plugin.json", root / "plugin.json"):
        if manifest.is_file():
            release = json.loads(manifest.read_text())["version"]
            break
    if release is None:
        release = prov.get("version")
    lock = root / "pixi.lock"
    if lock.is_file():
        lock_line = f"pixi.lock sha256 {sha256(lock)}"
    elif prov.get("pixi_lock_sha256"):
        lock_line = f"pixi.lock sha256 {prov['pixi_lock_sha256']}"
    else:
        lock_line = "pixi.lock not found"
    return [
        f"git {commit}",
        f"lucid-coder {release or 'unknown'}",
        lock_line,
        f"cpus {cpus}",
    ]


FILE_KEYS = frozenset(
    {
        "adata",
        "counts",
        "de",
        "de_table",
        "empty_droplets",
        "gene_sets",
        "input",
        "markers",
        "meta",
        "metadata",
        "model",
        "network",
        "query",
        "reference_adata",
        "resource",
        "view",
    }
)


def write_reproducibility(
    outdir, script, params, keys, argv, packages, extra=(), *, input_keys=None
):
    """Write commands.sh (resolved argv), environment.txt, inputs.sha256 and
    checksums.sha256.

    inputs.sha256 holds every input file named by a flag in `keys`, either the
    whole value or the path after `name=`, as given; `sha256sum -c` checks it
    from the directory the run started in.
    """
    repro = Path(outdir) / "reproducibility"
    repro.mkdir()
    resolved = [sys.executable, str(Path(script).resolve())]
    for key in [*keys, "outdir"]:
        value = params.get(key)
        if value is None:
            continue
        # A repeatable flag (argparse action="append") holds a list: one flag per item.
        for item in value if isinstance(value, (list, tuple)) else [value]:
            resolved += [flag(key), str(item)]
    (repro / "commands.sh").write_text(
        "#!/usr/bin/env bash\n"
        f"# argv as run: {shlex.join(argv)}\n"
        f"{shlex.join(resolved)}\n"
    )
    env = package_versions(packages) + list(extra) + provenance(script)
    (repro / "environment.txt").write_text("\n".join(env) + "\n")
    inputs = []
    checked_keys = (
        [k for k in keys if k in FILE_KEYS] if input_keys is None else list(input_keys)
    )
    for key in checked_keys:
        value = params.get(key)
        if value is None:
            continue
        for item in value if isinstance(value, (list, tuple)) else [value]:
            # Free text (--context) may be too long for a file name: not a file.
            paths = [str(item)] + str(item).split("=", 1)[1:]
            files = [Path(x) for x in paths if is_file(x)]
            if files:
                inputs.append(f"{sha256(files[0])}  {files[0]}")
    (repro / "inputs.sha256").write_text("".join(f"{line}\n" for line in inputs))
    outdir = Path(outdir)
    hashed = sorted(outdir.glob("tables/*")) + sorted(outdir.glob("figures/*.pdf"))
    lines = [f"{sha256(p)}  {p.relative_to(outdir)}" for p in hashed if p.is_file()]
    (repro / "checksums.sha256").write_text("\n".join(lines) + "\n")


def write_report(outdir, title, params, keys, summary, captions):
    """report.md: parameter table, summary bullets, one caption per figure.

    Captions follow house-style fig.text: open with what is shown, <= 60 words.
    `params["context"]` (the required --context) opens the report.
    """
    rows = "\n".join(
        f"| `{flag(k)}` | `{val}` |"
        for k in keys
        for val in [
            printable(str(params.get(k))).replace("\\|", "|").replace("|", "\\|")
        ]
    )
    figures = "\n\n".join(
        f"![{name}](figures/{name}.png)\n\n{caption}"
        for name, caption in captions.items()
    )
    bullets = "\n".join(f"- {printable(line)}" for line in summary)
    (Path(outdir) / "report.md").write_text(
        f"# {printable(str(title))}\n\nContext: {printable(str(params['context']))}\n\n"
        f"| parameter | value |\n|---|---|\n{rows}\n\n{bullets}\n\n"
        f"## Figures\n\n{figures}\n"
    )


def check_unique(names, what):
    """Stop on duplicated identifiers (gene names, sample ids) before any join."""
    seen = {}
    for name in names:
        seen[name] = seen.get(name, 0) + 1
    dupes = sorted(k for k, n in seen.items() if n > 1)
    if dupes:
        raise SkillError(
            f"duplicate {what}: {', '.join(map(str, dupes[:5]))}"
            + (f" and {len(dupes) - 5} more" if len(dupes) > 5 else "")
            + "; make them unique before running"
        )


def check_finite(values, where, allow_nan=False):
    """Stop on NaN, Inf or -Inf in a numeric input, before it changes a result.

    `values` is a dense array, a scipy sparse matrix (its stored `.data` is
    checked), or a pandas Series or DataFrame (non-numeric columns are skipped).
    `where` names the entry in the message: "X", "layer 'spliced'" or "column
    'value'". Inf and -Inf are always refused. NaN is refused unless
    `allow_nan=True`: pass it only where the skill already treats NaN as missing
    and drops, imputes or reports it.
    """
    import pandas as pd

    if hasattr(values, "tocsr") or hasattr(values, "tocoo"):
        values = values.data
    if isinstance(values, pd.DataFrame):
        values = values.select_dtypes(include="number")
    if isinstance(values, (pd.Series, pd.DataFrame)):
        # Nullable dtypes (Float64) and pd.NA become float NaN.
        if isinstance(values, pd.Series) and not pd.api.types.is_numeric_dtype(values):
            return
        values = values.to_numpy(dtype=float, na_value=np.nan)
    arr = np.asarray(values)
    if arr.dtype.kind not in "fc":
        return
    bad = np.isinf(arr) if allow_nan else ~np.isfinite(arr)
    n_bad = int(bad.sum())
    if n_bad:
        kind = (
            "infinite (Inf or -Inf)" if allow_nan else "non-finite (NaN, Inf or -Inf)"
        )
        raise SkillError(
            f"{where} has {n_bad} {kind} value(s); remove or fix them before running"
        )


def check_labels(frame, columns):
    """Stop on a missing label in a column that names donors, samples or groups.

    `frame` is a DataFrame holding only the rows that enter the analysis; call this
    before any astype(str) where it can; the text forms "nan", "None" and "<NA>"
    also count as missing (missing_labels). None entries in `columns` are skipped.
    """
    for col in dict.fromkeys(c for c in columns if c is not None):
        n_missing = int(missing_labels(frame[col]).sum())
        if n_missing:
            raise SkillError(
                f"column {col!r} has {n_missing} missing label(s); fill or remove "
                "those rows before running"
            )


def _drop_unused_categories(frame, columns):
    import pandas as pd

    out = frame[list(columns)].copy()
    for col in out.columns:
        if isinstance(out[col].dtype, pd.CategoricalDtype):
            out[col] = out[col].cat.remove_unused_categories()
    return out


def check_levels(errors, frame, columns):
    """Stop on the first text column with one level, with the skill's `one_level`
    message: such a term has no contrast. Numeric columns are not checked."""
    import pandas as pd

    checked = _drop_unused_categories(frame, columns)
    for col in columns:
        levels = checked[col].unique()
        if not pd.api.types.is_numeric_dtype(checked[col]) and len(levels) < 2:
            fail(errors, "one_level", col=col, level=levels[0])


def check_design_rank(meta, terms):
    """Stop when fixed-effect terms are aliased (batch confounded with condition).

    `meta` is a per-sample DataFrame; `terms` are its fixed-effect columns. Categorical
    columns become treatment-coded dummies, numeric ones stay as they are.
    """
    import pandas as pd

    design = pd.get_dummies(
        _drop_unused_categories(meta, terms), drop_first=True, dtype=float
    )
    design.insert(0, "intercept", 1.0)
    rank = np.linalg.matrix_rank(design.to_numpy())
    if rank < design.shape[1]:
        raise SkillError(
            f"design is rank-deficient ({rank} < {design.shape[1]} columns): terms "
            f"{', '.join(terms)} are aliased, so no effect is identifiable; "
            "drop or merge the confounded term"
        )


def check_replication(
    obs, sample_col, donor_col, design_terms, factor=None, levels=None
):
    """Stop on pseudoreplication: a donor with several samples but no donor term.

    Also stops under 2 donors in total, or under 2 donors in a compared level of
    `factor` (the contrast column): 2 is the least that gives a between-donor
    variance. `levels` names the compared levels; rows of other levels do not count
    toward either floor. Without `levels`, every level of `factor` is compared.
    Returns (n_donors, n_samples) for the report; `donor_col=None` skips the check.
    """
    n_samples = obs[sample_col].nunique()
    if donor_col is None:
        return None, n_samples
    compared = obs
    if factor is not None and levels is not None:
        compared = obs[obs[factor].astype(str).isin([str(lv) for lv in levels])]
    n_total = compared[donor_col].nunique()
    if n_total < 2:
        raise SkillError(
            f"only {n_total} donor in {donor_col!r}; a donor-level result needs at "
            "least 2 donors, so cells or samples of one donor cannot be tested"
        )
    if factor is not None:
        per_level = compared.groupby(factor, observed=True)[donor_col].nunique()
        thin = per_level[per_level < 2]
        if len(thin):
            levels = ", ".join(f"{lv} ({n})" for lv, n in thin.items())
            raise SkillError(
                f"under 2 donors in {factor!r} level(s) {levels}; each contrast "
                "level needs at least 2 donors"
            )
    per_donor = obs.groupby(donor_col, observed=True)[sample_col].nunique()
    repeated = per_donor[per_donor > 1]
    if len(repeated) and donor_col not in design_terms:
        raise SkillError(
            f"{len(repeated)} donor(s) in {donor_col!r} have more than one sample, but "
            f"the design has no {donor_col!r} term; samples are not independent, "
            f"so add {donor_col} to the design (fixed or (1|{donor_col}))"
        )
    return int(per_donor.size), int(n_samples)


def write_result(outdir, result, summary, artifacts, *, context, reference=None):
    """result.json with the ClawBio handoff fields (F-33).

    `context` is the user-stated species, tissue or cell type, condition and dataset
    (the required --context); it opens chat_summary_lines so no summary leaves without
    it. `reference` is the user-stated genome build and annotation release (e.g.
    "GRCh38, GENCODE 44"); a gene-level skill requires it and never guesses it.
    """
    out = {
        **result,
        "context": context,
        # Data strings reach the agent here: one printable line each (issue 52).
        "chat_summary_lines": [
            printable(f"Context: {context}"),
            *map(printable, summary),
        ],
        "preferred_artifacts": artifacts,
    }
    if reference is not None:
        out["reference"] = reference
    (Path(outdir) / "result.json").write_text(
        json.dumps(out, indent=2, default=str) + "\n"
    )


# Why a feature has no result (biology-core: non-detection is not absence).
STATUSES = ("tested", "not_tested", "not_detected", "below_detection", "not_measured")


def with_status(tested, universe, id_col, reasons):
    """Per-feature table with one row per input feature and a `status` column.

    `tested` holds the features that got a result; `universe` lists every input
    feature id; `reasons` maps each untested id to a STATUSES value. Untested rows
    keep NA statistics, never 0. Raises ValueError, not SkillError: a gap here is a
    bug in the skill script, not bad user input.
    """
    import pandas as pd

    missing = set(universe) - set(tested[id_col]) - set(reasons)
    if missing:
        raise ValueError(
            f"no status for {len(missing)} untested ids, e.g. {min(missing)}"
        )
    bad = set(reasons.values()) - set(STATUSES)
    if bad:
        raise ValueError(f"unknown status {sorted(bad)}; use one of {STATUSES}")
    untested = pd.DataFrame({id_col: list(reasons), "status": list(reasons.values())})
    untested = untested[~untested[id_col].isin(tested[id_col])]
    tested = tested.assign(status="tested")
    # An empty frame in concat raises a pandas FutureWarning on dtypes.
    if untested.empty:
        return tested.reset_index(drop=True)
    return pd.concat([tested, untested], ignore_index=True)


def check_gene_ids(ids, symbols):
    """Stop on a missing id (NaN, blank, "nan") or an ambiguous id map: duplicated
    gene ids or a symbol with several ids.

    `ids` are Ensembl gene ids (versioned where the source has versions) and
    `symbols` the matching gene symbols, both as the source gives them. `ids=None`
    (the user passed `--gene-id-col none`: the source has no ids) keeps symbols only
    and maps each to None, so `gene_id` is written as NA, never guessed. Returns
    {symbol: id} for output tables that carry `gene_id` beside `gene_symbol`.
    """
    if ids is None:
        check_unique(symbols, "gene symbols")
        return dict.fromkeys(symbols)
    import pandas as pd

    values = pd.Series(ids, dtype=object)
    as_text = values.astype(str).str.strip().str.lower()
    no_id = missing_labels(values) | as_text.eq("none")
    missing = list(pd.Series(symbols)[no_id.to_numpy()])
    if missing:
        raise SkillError(
            f"{len(missing)} gene symbol(s) have no gene id: "
            + ", ".join(map(str, missing[:5]))
            + (f" and {len(missing) - 5} more" if len(missing) > 5 else "")
            + "; fill the ids, or pass --gene-id-col none if the source has none"
        )
    check_unique(ids, "gene ids")
    by_symbol = {}
    for gid, sym in zip(ids, symbols, strict=True):
        by_symbol.setdefault(sym, []).append(gid)
    ambiguous = sorted(s for s, g in by_symbol.items() if len(g) > 1)
    if ambiguous:
        raise SkillError(
            f"{len(ambiguous)} gene symbol(s) map to several gene ids: "
            + "; ".join(f"{s} -> {', '.join(by_symbol[s])}" for s in ambiguous[:3])
            + "; choose one id per symbol, or drop them, before running"
        )
    return {s: g[0] for s, g in by_symbol.items()}


def id_type(ids):
    """Namespace of a set of gene ids: ensembl_versioned, ensembl, symbol or mixed."""
    ids = [str(i) for i in ids]
    ens = [i for i in ids if i.startswith(("ENSG", "ENSMUSG"))]
    if not ens:
        return "symbol"
    if len(ens) < len(ids):
        return "mixed"
    return "ensembl_versioned" if all("." in i for i in ens) else "ensembl"


def check_compatible(inputs, what):
    """Stop when inputs to be combined cannot be matched; return n shared ids.

    `inputs` maps an input name to the ids the inputs are joined on: gene ids for DE
    tables (`what="gene ids"`, also checked for one id namespace), sample ids for
    MOFA views (`what="sample ids"`; views share samples, not features).
    """
    if what == "gene ids":
        types = {name: id_type(ids) for name, ids in inputs.items()}
        if len(set(types.values())) > 1 or "mixed" in types.values():
            raise SkillError(
                "inputs use different gene id types ("
                + ", ".join(f"{n}: {t}" for n, t in types.items())
                + "); map them to one namespace and one reference before combining"
            )
    shared = set.intersection(*(set(map(str, ids)) for ids in inputs.values()))
    if not shared:
        raise SkillError(
            f"inputs share no {what}; check they come from one study and reference"
        )
    return len(shared)


def run(name, analyse, argv=None):
    """CLI wrapper: fixed PDF dates, `ERROR:` + exit 2 on any failure.

    A SkillError prints its message. Any other exception is a bug or an input the
    skill does not guard yet: one `ERROR: unexpected <type>` line names a log file
    that holds the traceback.
    """
    argv = sys.argv[1:] if argv is None else argv
    # Fixed PDF CreationDate so checksums match across reruns.
    os.environ.setdefault("SOURCE_DATE_EPOCH", "0")
    try:
        outdir = analyse(argv, [sys.argv[0], *argv])
    except SkillError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        handle, log = tempfile.mkstemp(prefix=f"{name}-", suffix=".log")
        with os.fdopen(handle, "w") as out:
            out.write(traceback.format_exc())
        message = " ".join(str(exc).split())
        print(
            f"ERROR: unexpected {type(exc).__name__}: {printable(message)}; "
            f"traceback in {log}",
            file=sys.stderr,
        )
        return 2
    print(f"{name} wrote {Path(outdir) / 'report.md'}")
    return 0


if __name__ == "__main__":
    errors = {"bad": "bad value {value}"}
    try:
        fail(errors, "bad", value=3)
    except SkillError as exc:
        assert str(exc) == "bad value 3"
    errors = {"bad_value": "{arg} must be {rule}, got {value}"}
    rules = [("--a", 1, True, "> 0"), ("--b", -1, False, "> 0"), ("--c", 0, False, "")]
    try:
        check_rules(errors, rules)
    except SkillError as exc:
        assert str(exc) == "--b must be > 0, got -1"
    else:
        raise SystemExit("check_rules accepted a broken rule")
    parser = argparse.ArgumentParser()
    parser.add_argument("--alpha", type=float)
    try:
        parse_required(parser, ["alpha"], {"alpha": 0.1}, [])
    except SkillError as exc:
        assert "missing required arguments: --alpha --outdir" in str(exc)
    parser = argparse.ArgumentParser()
    parser.add_argument("--alpha", type=float)
    assert parse_required(parser, ["alpha"], {"alpha": 0.1}, ["--demo"])["alpha"] == 0.1
    with tempfile.TemporaryDirectory() as tmp:
        out = make_outdir(Path(tmp) / "run")
        (out / "tables" / "t.tsv").write_text("a\n")
        write_reproducibility(out, __file__, {"alpha": 1}, ["alpha"], ["x"], ["numpy"])
        assert "--alpha 1" in (out / "reproducibility" / "commands.sh").read_text()
        assert "tables/t.tsv" in (out / "reproducibility/checksums.sha256").read_text()
        try:
            make_outdir(out)
        except SkillError:
            pass
        else:
            raise SystemExit("make_outdir accepted an existing outdir")
    import pandas as pd

    try:
        check_unique(["A", "B", "A"], "gene names")
    except SkillError as exc:
        assert "duplicate gene names: A" in str(exc)
    else:
        raise SystemExit("check_unique accepted a duplicate")
    from scipy import sparse

    for bad, allow in ((np.nan, False), (np.inf, False), (-np.inf, True)):
        for box in (
            np.array([[1.0, bad]]),
            sparse.csr_matrix([[1.0, bad]]),
            pd.Series([1.0, bad]),
            pd.DataFrame({"v": [1.0, bad], "s": ["a", "b"]}),
        ):
            try:
                check_finite(box, "X", allow_nan=allow)
            except SkillError as exc:
                assert str(exc).startswith("X has 1 ")
            else:
                raise SystemExit("check_finite accepted a non-finite value")
    check_finite(np.array([1.0, np.nan]), "X", allow_nan=True)
    check_finite(pd.Series([1, 2]), "X")
    meta = pd.DataFrame({"cond": ["a", "a", "b", "b"], "batch": ["x", "x", "y", "y"]})
    try:
        check_design_rank(meta, ["cond", "batch"])
    except SkillError as exc:
        assert "rank-deficient" in str(exc)
    else:
        raise SystemExit("check_design_rank accepted aliased terms")
    check_design_rank(meta.assign(batch=["x", "y", "x", "y"]), ["cond", "batch"])
    obs = pd.DataFrame({"sample": ["s1", "s2", "s3"], "donor": ["d1", "d1", "d2"]})
    try:
        check_replication(obs, "sample", "donor", ["cond"])
    except SkillError as exc:
        assert "more than one sample" in str(exc)
    else:
        raise SystemExit("check_replication accepted pseudoreplication")
    assert check_replication(obs, "sample", "donor", ["cond", "donor"]) == (2, 3)
    with tempfile.TemporaryDirectory() as tmp:
        out = make_outdir(Path(tmp) / "run")
        write_reproducibility(out, __file__, {"de": ["a=1", "b=2"]}, ["de"], [], [])
        assert "--de a=1 --de b=2" in (out / "reproducibility/commands.sh").read_text()
    with tempfile.TemporaryDirectory() as tmp:
        out = make_outdir(Path(tmp) / "run")
        # Free text longer than a file name (255 bytes) is not read as a path.
        write_reproducibility(out, __file__, {"ctx": "w " * 200}, ["ctx"], [], [])
    tested = pd.DataFrame({"gene": ["A"], "p": [0.1]})
    table = with_status(tested, ["A", "B"], "gene", {"B": "not_tested"})
    assert table["status"].tolist() == ["tested", "not_tested"]
    assert table["p"].isna().tolist() == [False, True]
    try:
        with_status(tested, ["A", "B"], "gene", {})
    except ValueError as exc:
        assert "no status" in str(exc)
    else:
        raise SystemExit("with_status accepted an untested id without status")
    assert check_gene_ids(["ENSG1.1", "ENSG2.3"], ["A", "B"]) == {
        "A": "ENSG1.1",
        "B": "ENSG2.3",
    }
    try:
        check_gene_ids(["ENSG1.1", "ENSG2.3"], ["A", "A"])
    except SkillError as exc:
        assert "A -> ENSG1.1, ENSG2.3" in str(exc)
    else:
        raise SystemExit("check_gene_ids accepted an ambiguous symbol")
    assert check_gene_ids(None, ["A", "B"]) == {"A": None, "B": None}
    try:
        check_gene_ids(["ENSG1", "nan"], ["A", "B"])
    except SkillError as exc:
        assert "have no gene id: B" in str(exc)
    else:
        raise SystemExit("check_gene_ids accepted a missing id")
    assert missing_labels(pd.Series(["a", "nan", None, " "])).tolist() == [
        False,
        True,
        True,
        True,
    ]
    groups = group_categories(pd.Series(["b", "nan", 10, None, "a"], dtype=object))
    assert list(groups.categories) == ["10", "a", "b"]
    assert list(groups.codes) == [2, -1, 0, -1, 1]
    try:
        check_levels({"one_level": "{col} has {level}"}, meta.iloc[:2], ["cond"])
    except SkillError as exc:
        assert str(exc) == "cond has a"
    else:
        raise SystemExit("check_levels accepted a one-level term")
    assert printable("a\nb\tc") == "a b c"
    assert check_compatible({"a": ["X", "Y"], "b": ["Y", "Z"]}, "gene ids") == 1
    assert check_compatible({"rna": ["s1", "s2"], "atac": ["s2"]}, "sample ids") == 1
    try:
        check_compatible({"a": ["ENSG1"], "b": ["TP53"]}, "gene ids")
    except SkillError as exc:
        assert "different gene id types" in str(exc)
    else:
        raise SystemExit("check_compatible accepted mixed id types")
    with tempfile.TemporaryDirectory() as tmp:
        write_result(tmp, {}, ["x"], [], context="human PBMC, IFN-b, Kang 2018")
        res = json.loads((Path(tmp) / "result.json").read_text())
        assert res["chat_summary_lines"][0] == "Context: human PBMC, IFN-b, Kang 2018"
    # (a) Unused 3rd category on pd.Categorical does not make check_design_rank fail,
    # while confounded columns still raise SkillError.
    cat_meta = pd.DataFrame(
        {
            "cond": pd.Categorical(
                ["a", "a", "b", "b"], categories=["a", "b", "unused"]
            ),
            "batch": ["x", "y", "x", "y"],
        }
    )
    check_design_rank(cat_meta, ["cond", "batch"])
    try:
        check_design_rank(
            cat_meta.assign(batch=["x", "x", "y", "y"]), ["cond", "batch"]
        )
    except SkillError as exc:
        assert "rank-deficient" in str(exc)
    else:
        raise SystemExit("check_design_rank accepted confounded categorical terms")
    # (b) write_report escapes (1|donor) without double-escaping (1\|donor).
    with tempfile.TemporaryDirectory() as tmp:
        out = make_outdir(Path(tmp) / "run")
        write_report(
            out,
            "Test\nTitle",
            {"context": "ctx\nline", "formula": "(1|donor)", "escaped": r"(1\|donor)"},
            ["formula", "escaped"],
            ["summary"],
            {},
        )
        report = (out / "report.md").read_text()
        assert r"`(1\|donor)`" in report
        assert r"\\|" not in report
        assert "# Test Title\n\nContext: ctx line\n" in report
    # (c) write_reproducibility ignores CWD ./r for non-file keys and None, while
    # hashing real files under FILE_KEYS or explicit input_keys.
    with tempfile.TemporaryDirectory() as tmp:
        old_cwd = Path.cwd()
        try:
            os.chdir(tmp)
            Path("r").write_text("not an input\n")
            Path("real.h5ad").write_text("h5ad\n")
            Path("ctx.txt").write_text("ctx\n")
            out = make_outdir(Path(tmp) / "run")
            write_reproducibility(
                out,
                __file__,
                {"engine": "r", "adata": None},
                ["engine", "adata"],
                [],
                [],
            )
            assert (out / "reproducibility" / "inputs.sha256").read_text() == ""
            out2 = make_outdir(Path(tmp) / "run2")
            write_reproducibility(
                out2,
                __file__,
                {"engine": "r", "adata": "real.h5ad"},
                ["engine", "adata"],
                [],
                [],
            )
            hashed = (out2 / "reproducibility" / "inputs.sha256").read_text()
            assert "real.h5ad" in hashed and "  r\n" not in hashed
            out3 = make_outdir(Path(tmp) / "run3")
            write_reproducibility(
                out3,
                __file__,
                {"ctx": "ctx.txt"},
                ["ctx"],
                [],
                [],
                input_keys=["ctx"],
            )
            assert "ctx.txt" in (out3 / "reproducibility" / "inputs.sha256").read_text()
        finally:
            os.chdir(old_cwd)
