# Engine scope

Read this when the user asks what each method does, how it differs from
SCTransform, or how to cite it in a methods section.

- `log1p`: scanpy `normalize_total` then `log1p`, the sc-embed baseline.
- `pearson`: `scanpy.experimental.pp.normalize_pearson_residuals`, the analytic
  Pearson residuals of Lause, Berens and Kobak (2021) with one fixed overdispersion
  `theta` for all genes. SCTransform v2 (Choudhary and Satija 2022) fits a
  regularised NB GLM per gene and is close to this model; this skill does **not**
  run SCTransform. The corpus "port" (`single_cell_aging/.../sctransform.py`,
  from sctoolkit) is an rpy2 wrapper around R `sctransform`, not a Python
  re-implementation, and also regresses out other covariates; neither is here.
- `dsb`: muon's `mu.prot.pp.dsb` (muon 0.2.0), the method of Mulè, Martins and
  Tsang (2022): log(x + 10), standardise each protein by the mean and SD of the
  empty droplets, then per cell take the background mean from a 2-component GMM,
  combine it with the isotype values into one technical component (first PC)
  and regress it out of every protein. The corpus (ALTRA TEA-seq) calls the
  same function.
- Out of scope: voom/log2 CPM on pseudobulk (E-an-03, in pseudobulk-de) and
  GTestimate (E-an-19, an R Good-Turing estimator with no Python port).
