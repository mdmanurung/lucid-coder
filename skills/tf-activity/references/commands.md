# Example commands

Read this when building the command line.

```bash
python scripts/tf_activity.py --input cells \
  --adata results/2026-10-27_embed/data/embedded.h5ad --groupby leiden \
  --network ref/collectri_human.tsv --method ulm --tmin 5 \
  --rank-method t-test_overestim_var --n-top 5 --limit 3 \
  --reference "GRCh38, GENCODE 44" --seed 0 \
  --context "human PBMC, IFN-beta vs control, Kang 2018" \
  --outdir results/2026-10-27_tf_cells

python scripts/tf_activity.py --input contrast \
  --de-table results/2026-10-27_pbde/tables/de_results.tsv --stat-col stat \
  --contrast disease_vs_healthy --network ref/progeny_human_top500.tsv \
  --method mlm --tmin 5 --n-top 10 --reference "GRCh38, GENCODE 44" --seed 0 \
  --context "human PBMC, IFN-beta vs control, Kang 2018" \
  --outdir results/2026-10-27_tf_de

# Demo (only when the user asks for one)
python scripts/tf_activity.py --demo --outdir demo_out
python scripts/tf_activity.py --demo --input contrast --outdir demo_contrast
```
