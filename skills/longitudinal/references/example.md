# longitudinal: example command

```bash
python scripts/longitudinal.py \
  --context "human PBMC, CD4 T cell frequencies, pre vs post vaccination, cohort X" \
  --input results/2026-10-27_freqs/clr_long.tsv \
  --formula "value ~ time + age + sex + (1|subject)" \
  --time-type factor --reference-time pre --term timepost \
  --value-unit CLR --time-unit visit \
  --adjust bh --padj-max 0.05 --n-plot 6 --seed 0 \
  --outdir results/2026-10-27_clr-lmer
```
