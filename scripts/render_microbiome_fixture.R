#!/usr/bin/env Rscript
# Render templates/microbiome/report.Rmd against a fixture directory.
# Overlay-installs tidyplots from the core PPM snapshot when the published
# domain image predates that package.

args <- commandArgs(trailingOnly = TRUE)
if (length(args) < 2L) {
  stop("usage: render_microbiome_fixture.R <input_dir> <out_dir>", call. = FALSE)
}
input_dir <- args[[1]]
out_dir <- args[[2]]

if (!requireNamespace("tidyplots", quietly = TRUE)) {
  repos <- "https://packagemanager.posit.co/cran/__linux__/noble/2025-04-16"
  install.packages("tidyplots", repos = repos)
}

dir.create(out_dir, recursive = TRUE, showWarnings = FALSE)
rmarkdown::render(
  "templates/microbiome/report.Rmd",
  output_dir = out_dir,
  output_file = "report.html",
  knit_root_dir = getwd(),
  params = list(
    input_dir = input_dir,
    results_dir = file.path(out_dir, "results"),
    project_title = "Synthetic microbiome smoke",
    client_name = "Fixture",
    contrast = "Treatment,Control",
    group_col = "group",
    tax_rank = "Genus",
    min_lib_size = 100,
    min_prevalence = 0.1,
    covariates = "age",
    run_network = TRUE,
    run_ml = TRUE,
    run_functional = TRUE,
    run_survival = TRUE,
    show_code = FALSE
  )
)
html <- file.path(out_dir, "report.html")
if (!file.exists(html)) {
  stop("report.html was not written to ", out_dir, call. = FALSE)
}
cat("OK ", html, "\n", sep = "")
