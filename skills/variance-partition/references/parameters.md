# variance-partition: parameters and example commands

Moved from SKILL.md. Read it before you ask the user for arguments or build the command.

## Parameters (all required; Recommended is the package default)

Ask these through the analysis contract: `${CLAUDE_PLUGIN_ROOT}/skills/lucid-coder/references/contracts.md`.

Each row is a grill question. Recommend the package default (package, version,
value) from the Package default column; list an alternative only with named
evidence or a yardstick (contracts.md, package-defaults-first). The user answers;
never fill one in.

| Argument | Meaning | Grill question | Package default | Demo-only value |
|---|---|---|---|---|
| `--counts` | summed counts TSV | Which pseudobulk counts table? | none: ask | `examples/demo_counts.tsv` |
| `--meta` | sample metadata TSV | Which sample table holds the covariates? | none: ask | `examples/demo_meta.tsv` |
| `--adata` | cell-level h5ad (instead of the two above) | Which h5ad holds the cells, already subset to one cell type? | none: ask | absent |
| `--layer` (optional, `--adata` only) | raw-count layer | Which layer holds the raw counts? Absent means `X`. | none: ask | absent |
| `--gene-id-col` (`--adata` only) | var column of Ensembl ids, or `none` | Which var column holds the Ensembl gene ids (or `none` if the source has none)? | none: ask | absent |
| `--sample-col` (`--adata` only) | obs column of samples | Which obs column names the sample? | none: ask | absent |
| `--donor-col` (`--adata` only) | obs column of donors | Which obs column names the donor? Several samples per donor need a donor term in `--formula`. | none: ask | absent |
| `--min-cells` (`--adata` only) | sample floor | How many cells must a sample have to be kept? | none: ask | absent |
| `--formula` | model | Which covariates enter, and which are categorical (`(1|x)`) or continuous (`x`)? | none: ask | `~ (1|donor) + (1|condition) + rin` |
| `--min-frac` | gene filter | In what fraction of cells (`--adata`) or samples (`--counts`) must a gene be detected? | none: ask | `0.1` |
| `--n-top` | genes per term in the percent bars | How many top genes per term go in the percent bars? | none: ask | `5` |
| `--max-cancor` | collinearity ceiling | Above which canonical correlation between two terms should the run stop? | none: ask | `0.9` |
| `--reference` | genome build and annotation | Which genome build and annotation release are the genes from (e.g. `GRCh38, GENCODE 44`)? | none: ask | `synthetic demo genes, no genome build` |
| `--context` | biological context, printed first in the report and summary | Species, tissue or cell type, condition and dataset? | none: ask | `synthetic demo: 12 donors, ctrl vs stim pseudobulk, no real tissue` |
| `--seed` | seed | Which seed? (Recorded; the lme4 fits draw no random numbers.) | none: ask | `0` |
| `--outdir` | new output directory | Which new directory gets the outputs? It must not exist. | none: ask | `variance_partition_demo` |

The last column is **demo-only, not defaults**. `--demo` alone pins all of them.
With `--demo`, only `--outdir` may also be given; any other argument is an error.

```bash
python scripts/variance_partition.py \
  --counts results/2026-10-27_mono-de/tables/pseudobulk_counts.tsv \
  --meta results/2026-10-27_mono-de/tables/sample_meta.tsv \
  --formula "~ (1|donor) + (1|condition) + (1|sex) + age" \
  --min-frac 0.1 --n-top 5 --max-cancor 0.9 --reference "GRCh38, GENCODE 44" \
  --context "human PBMC CD14 monocytes, IFN-beta vs control, 8 donors" \
  --seed 0 --outdir results/2026-10-27_mono-varpart

# From cells
python scripts/variance_partition.py --adata data/mono.h5ad --layer counts \
  --gene-id-col gene_ids --sample-col sample --donor-col donor --min-cells 10 \
  --context "human PBMC CD14 monocytes, IFN-beta vs control, 8 donors" \
  --formula "~ (1|donor) + (1|condition)" --min-frac 0.1 --n-top 5 \
  --max-cancor 0.9 --reference "GRCh38, GENCODE 44" --seed 0 --outdir results/mono-vp

# Demo (only when the user asks for one)
python scripts/variance_partition.py --demo --outdir demo_out
```

