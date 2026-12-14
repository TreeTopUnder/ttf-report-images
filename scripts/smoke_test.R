#!/usr/bin/env Rscript
# Verify a layer: manifest JSON, packages.txt membership, library() of key
# packages, and (core only) Quarto HTML + PDF rendering.

parse_cli <- function(args) {
  out <- list(
    packages = "/opt/ttf/packages.txt",
    pre = "/opt/ttf/packages-pre.txt",
    image = Sys.getenv("TTF_IMAGE_NAME", unset = NA_character_),
    manifest = "/opt/ttf/manifest.json",
    quarto = NA
  )
  i <- 1L
  while (i <= length(args)) {
    key <- args[[i]]
    if (!startsWith(key, "--")) {
      stop("Unexpected argument: ", key, call. = FALSE)
    }
    if (key == "--quarto") {
      out$quarto <- TRUE
      i <- i + 1L
      next
    }
    if (key == "--no-quarto") {
      out$quarto <- FALSE
      i <- i + 1L
      next
    }
    if (i == length(args)) {
      stop("Missing value for ", key, call. = FALSE)
    }
    val <- args[[i + 1L]]
    if (key == "--packages") {
      out$packages <- val
    } else if (key == "--pre") {
      out$pre <- val
    } else if (key == "--image") {
      out$image <- val
    } else if (key == "--manifest") {
      out$manifest <- val
    } else {
      stop("Unknown flag: ", key, call. = FALSE)
    }
    i <- i + 2L
  }
  out
}

trim <- function(x) {
  sub("\\s+$", "", sub("^\\s+", "", x))
}

requested_names <- function(path, missing_ok = FALSE) {
  if (!file.exists(path)) {
    if (missing_ok) {
      return(character())
    }
    stop("Package list not found: ", path, call. = FALSE)
  }
  lines <- readLines(path, warn = FALSE, encoding = "UTF-8")
  names <- character()
  for (line in lines) {
    line <- sub("\\s+#.*$", "", line)
    line <- trim(line)
    if (!nzchar(line) || startsWith(line, "#")) {
      next
    }
    if (startsWith(line, "bioc::")) {
      names <- c(names, sub("^bioc::", "", line))
    } else if (startsWith(line, "github::")) {
      repo <- sub("^github::", "", line)
      names <- c(names, sub("@.*$", "", basename(repo)))
    } else {
      names <- c(names, line)
    }
  }
  unique(names)
}

read_manifest <- function(path) {
  if (!file.exists(path)) {
    stop("Missing manifest: ", path, call. = FALSE)
  }
  raw <- paste(readLines(path, warn = FALSE, encoding = "UTF-8"), collapse = "\n")
  if (!nzchar(trim(raw))) {
    stop("Manifest is empty: ", path, call. = FALSE)
  }
  if (requireNamespace("jsonlite", quietly = TRUE)) {
    parsed <- tryCatch(jsonlite::fromJSON(path, simplifyVector = TRUE), error = function(e) e)
    if (inherits(parsed, "error")) {
      stop("Invalid JSON in ", path, ": ", conditionMessage(parsed), call. = FALSE)
    }
  } else {
    # Minimal well-formedness check if jsonlite is not yet available.
    if (!grepl("^\\s*\\{", raw) || !grepl("\\}\\s*$", raw) || !grepl("\"packages\"\\s*:", raw)) {
      stop("Manifest does not look like JSON: ", path, call. = FALSE)
    }
    parsed <- list(image = NA_character_)
  }
  parsed
}

KEY_LOAD <- list(
  `r-report-core` = c(
    "tidyverse", "ggplot2", "tidyplots", "knitr", "rmarkdown", "quarto",
    "lme4", "glmnet", "gt", "ComplexHeatmap", "targets",
    "workflowr", "git2r"
  ),
  `r-report-microbiome` = c(
    "phyloseq", "vegan", "mia", "DESeq2", "ggtree", "tidygraph",
    "dar", "SpiecEasi", "MicroSSNet"
  ),
  `r-report-rnaseq` = c(
    "DESeq2", "tximport", "clusterProfiler", "fgsea", "EnhancedVolcano"
  ),
  `r-report-chipseq` = c(
    "GenomicRanges", "DiffBind", "ChIPseeker", "csaw", "rtracklayer"
  ),
  `r-report-gwas` = c(
    "bigsnpr", "GENESIS", "SNPRelate", "susieR", "vcfR"
  ),
  `r-report-ecoevo` = c(
    "ape", "vegan", "ggtree", "adegenet", "phytools", "Biostrings"
  )
)

load_quietly <- function(pkg) {
  suppressPackageStartupMessages(library(pkg, character.only = TRUE))
}

run_quarto_smoke <- function() {
  qmd <- "/opt/ttf/smoke.qmd"
  if (!file.exists(qmd)) {
    stop("Core smoke document missing: ", qmd, call. = FALSE)
  }
  quarto <- Sys.which("quarto")
  if (!nzchar(quarto)) {
    stop("quarto CLI is not on PATH", call. = FALSE)
  }
  outdir <- tempfile("ttf-smoke-")
  dir.create(outdir)
  for (fmt in c("html", "pdf")) {
    message("Quarto render: ", fmt)
    status <- system2(
      quarto,
      c("render", qmd, "--to", fmt, "--output-dir", outdir, "--execute"),
      stdout = TRUE,
      stderr = TRUE
    )
    exit_code <- attr(status, "status")
    ok <- is.null(exit_code) || identical(exit_code, 0L)
    if (!ok) {
      cat(paste(status, collapse = "\n"), "\n")
      stop("quarto render to ", fmt, " failed", call. = FALSE)
    }
    ext <- if (fmt == "html") "html" else "pdf"
    produced <- list.files(outdir, pattern = paste0("\\.", ext, "$"), full.names = TRUE)
    if (!length(produced) || !file.exists(produced[[1]])) {
      stop("quarto render to ", fmt, " did not produce a .", ext, " file", call. = FALSE)
    }
    info <- file.info(produced[[1]])
    if (is.na(info$size) || info$size < 100) {
      stop("quarto ", fmt, " output is empty: ", produced[[1]], call. = FALSE)
    }
    message("OK ", fmt, ": ", produced[[1]], " (", info$size, " bytes)")
  }
}

main <- function(args = commandArgs(trailingOnly = TRUE)) {
  cfg <- parse_cli(args)
  man <- read_manifest(cfg$manifest)
  if (is.na(cfg$image) || !nzchar(cfg$image)) {
    cfg$image <- if (!is.null(man$image) && !is.na(man$image)) man$image else "r-report"
  }
  message("Smoke test for ", cfg$image)

  have <- rownames(installed.packages())
  needed <- unique(c(
    requested_names(cfg$pre, missing_ok = TRUE),
    requested_names(cfg$packages)
  ))
  missing <- setdiff(needed, have)
  if (length(missing)) {
    stop("Requested package(s) not installed: ", paste(missing, collapse = ", "),
         call. = FALSE)
  }
  message("All ", length(needed), " requested package(s) are installed.")

  keys <- KEY_LOAD[[cfg$image]]
  if (is.null(keys)) {
    keys <- intersect(needed, have)[seq_len(min(5L, length(needed)))]
  }
  for (pkg in keys) {
    if (!pkg %in% have) {
      stop("Key package not installed: ", pkg, call. = FALSE)
    }
    message("library(", pkg, ")")
    load_quietly(pkg)
  }

  do_quarto <- if (isTRUE(cfg$quarto)) {
    TRUE
  } else if (isFALSE(cfg$quarto)) {
    FALSE
  } else {
    identical(cfg$image, "r-report-core")
  }
  if (do_quarto) {
    run_quarto_smoke()
  }

  message("Smoke test passed for ", cfg$image)
}

main()
