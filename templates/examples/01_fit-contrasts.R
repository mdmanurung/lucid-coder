#!/usr/bin/env Rscript
# Purpose: fit the planned disease-vs-healthy contrast per gene on donor-level expression.
# Run:     Rscript scripts/01_fit-contrasts.R results/2026-10-26_contrasts
# Inputs:
#   data/donor_expression.tsv  log2 expression, one row per donor x gene
#                              [gap: toy data built inline until the producer exists]
# Outputs (in <run_dir>):
#   contrasts.tsv              per gene: log2_fc (disease - healthy), p_value, q_value
#   top-gene_by-condition.*    donor points for the top gene (pdf, png, source csv)
#   session_info.txt           R and package versions
# Notes:   [Stochastic] none. Inference unit: donor.

# Setup ------------------------------------------------------------------------
options(warn = 1)
suppressPackageStartupMessages({
  library(dplyr)
  library(forcats)
  library(ggplot2)
  library(purrr)
  library(readr)
  library(tidyr)
})
# align copies palettes.R, theme.R and plots.R to the project root.
source(here::here("palettes.R"))
source(here::here("theme.R"))
source(here::here("plots.R"))

# Parameters -------------------------------------------------------------------
# Reference = healthy, so log2_fc reads as disease minus healthy.
CONDITION_LEVELS <- c("healthy", "disease")
# Multiple-testing family: every gene tested in this script, adjusted together.
P_ADJUST_METHOD <- "BH"
# Horizontal spread (in box widths) for donor points in the top-gene plot.
JITTER_WIDTH <- 0.15
# Seed fixing the horizontal jitter so reruns draw the same panel.
PLOT_SEED <- 1

# Parse arguments --------------------------------------------------------------
args <- commandArgs(trailingOnly = TRUE)
stopifnot("usage: Rscript scripts/01_fit-contrasts.R <run_dir>" = length(args) == 1)
run_dir <- args[[1]]
stopifnot("run_dir already exists; pick a new name" = !dir.exists(run_dir))
dir.create(run_dir, recursive = TRUE)

# Load inputs ------------------------------------------------------------------
# Toy data stands in for data/donor_expression.tsv; replace with the read call.
# Per gene: four healthy donors, then four disease donors.
expression <- expand_grid(gene = c("IFI27", "ACTB", "CD3E"), donor_id = sprintf("D%02d", 1:8)) |>
  relocate(donor_id) |>
  mutate(
    condition = fct(rep(rep(CONDITION_LEVELS, each = 4), times = 3), levels = CONDITION_LEVELS),
    log2_expr = c(
      c(5.1, 4.8, 5.4, 5.0, 8.2, 7.9, 8.5, 8.1), # IFI27
      c(10.1, 9.9, 10.2, 10.0, 10.0, 10.3, 9.8, 10.1), # ACTB
      c(6.2, 6.0, 6.4, 6.1, 5.3, 5.6, 5.1, 5.4) # CD3E
    )
  )

# Fit contrasts ----------------------------------------------------------------
de_results <- expression |>
  split(~gene) |>
  map(\(gene_expression) {
    fit <- lm(log2_expr ~ condition, data = gene_expression)
    disease_term <- coef(summary(fit))["conditiondisease", ]
    tibble(log2_fc = disease_term[["Estimate"]], p_value = disease_term[["Pr(>|t|)"]])
  }) |>
  list_rbind(names_to = "gene") |>
  mutate(q_value = p.adjust(p_value, method = P_ADJUST_METHOD)) |>
  arrange(q_value)

# Plot the top gene ------------------------------------------------------------
# Donor points, because the inference unit is the donor.
top_gene <- de_results$gene[[1]]
top_gene_expression <- filter(expression, gene == top_gene)
p_top_gene <- plot_box(
  top_gene_expression,
  "condition",
  "log2_expr",
  pal_condition,
  JITTER_WIDTH,
  PLOT_SEED,
  "log2 expression (a.u.)",
  title = top_gene
)

# Write outputs ----------------------------------------------------------------
write_tsv(de_results, file.path(run_dir, "contrasts.tsv"))
save_panel(p_top_gene, top_gene_expression, run_dir, "top-gene_by-condition", 89, 60)

# Session info -----------------------------------------------------------------
writeLines(capture.output(sessionInfo()), file.path(run_dir, "session_info.txt"))
