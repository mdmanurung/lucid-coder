# Purpose: variancePartition engine for variance_partition.py; never run by hand.
# Inputs:  counts.tsv (genes x samples, summed raw counts), meta.tsv (one row per
#          sample, formula columns)
# Outputs: <out_dir>/cancor.tsv always; <out_dir>/variance_fractions.tsv only when
#          every canonical correlation is at most max_cancor (the caller fails
#          otherwise). R and package versions on stdout.
# Run:     Rscript varpart.R counts.tsv meta.tsv "~ (1|donor) + (1|condition) + rin" \
#            0.9 0 TMM yes out_dir

suppressPackageStartupMessages({
  library(variancePartition)
  library(edgeR)
})

args <- commandArgs(trailingOnly = TRUE)
names(args) <- c(
  "counts",
  "meta",
  "formula",
  "max_cancor",
  "seed",
  "norm_method",
  "voom",
  "out"
)
# lme4 fits draw no random numbers; the seed is set for the record.
set.seed(as.integer(args[["seed"]]))

counts <- as.matrix(read.delim(
  args[["counts"]],
  row.names = 1,
  check.names = FALSE
))
meta <- read.delim(args[["meta"]], row.names = 1, check.names = FALSE)
stopifnot(
  "meta rows match counts columns" = identical(rownames(meta), colnames(counts))
)
form <- as.formula(args[["formula"]])
# A (1|x) term is categorical even when its values look numeric (donor 1, 2, 3).
random_terms <- vapply(reformulas::findbars(form), \(bar) deparse(bar[[3]]), "")
meta[random_terms] <- lapply(meta[random_terms], factor)

# canCorPairs reads the variables, not the random-effect syntax. It needs two
# terms; one term correlates only with itself.
vars <- all.vars(form)
cancor <- if (length(vars) < 2) {
  matrix(1, 1, 1, dimnames = list(vars, vars))
} else {
  canCorPairs(form, meta)
}
write.table(
  data.frame(term = rownames(cancor), cancor, check.names = FALSE),
  file.path(args[["out"]], "cancor.tsv"),
  sep = "\t",
  quote = FALSE,
  row.names = FALSE
)
cat(R.version.string, "\n", sep = "")
for (pkg in c("variancePartition", "limma", "edgeR", "lme4")) {
  cat(pkg, " ", as.character(packageVersion(pkg)), "\n", sep = "")
}
if (any(cancor[upper.tri(cancor)] > as.numeric(args[["max_cancor"]]))) {
  quit(status = 0)
}

# Genes and samples are already filtered by the caller. --norm-method picks the
# calcNormFactors method; --voom yes gives voom weights from the same formula
# (dreamlet processAssays does the same per cell type), no gives edgeR log2 CPM.
dge <- calcNormFactors(DGEList(counts), method = args[["norm_method"]])
vobj <- if (args[["voom"]] == "yes") {
  voomWithDreamWeights(dge, form, meta, BPPARAM = SerialParam())
} else {
  cpm(dge, log = TRUE)
}
vp <- fitExtractVarPartModel(vobj, form, meta, BPPARAM = SerialParam())
write.table(
  data.frame(gene = rownames(vp), as.data.frame(vp), check.names = FALSE),
  file.path(args[["out"]], "variance_fractions.tsv"),
  sep = "\t",
  quote = FALSE,
  row.names = FALSE
)
