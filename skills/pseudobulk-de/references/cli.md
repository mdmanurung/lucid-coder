# pseudobulk-de: CLI examples

Moved from SKILL.md. Read it when you assemble the command line.

```bash
python scripts/pseudobulk_de.py \
  --adata data/cells.h5ad --layer counts \
  --cell-type-col cell_type --cell-type "CD14 Mono" --sample-col sample --donor-col patient \
  --design "~ patient + condition" --contrast condition,stim,ctrl \
  --min-cells 10 --min-frac 0.1 --padj-max 0.05 --lfc-min 1 \
  --gene-id-col gene_ids --context "human PBMC, IFN-beta vs control, 8 donors" \
  --seed 0 --engine python --reference "GRCh38, GENCODE 44" --outdir results/2026-10-27_mono-de

# Repeated measures: (1|patient) selects dreamlet
python scripts/pseudobulk_de.py ... --design "~ condition + (1|patient)" ...

# Demo (only when the user asks for one)
python scripts/pseudobulk_de.py --demo --outdir demo_out
```

