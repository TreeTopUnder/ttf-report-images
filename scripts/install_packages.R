#!/usr/bin/env Rscript
# Install R packages from a layer packages.txt (and optional GitHub list).
# An optional packages-pre.txt is installed in its own pak pass first so a
# later required package cannot race a load-time import that is only listed
# under Suggests (MicroSSNet -> SpiecEasi).
# Fails fast if any requested (non-optional) package is missing afterwards.
# Writes /opt/ttf/manifest.json and /opt/ttf/manifest.txt.

parse_cli <- function(args) {
  out <- list(
    packages = "/opt/ttf/packages.txt",
    pre = "/opt/ttf/packages-pre.txt",
    optional = "/opt/ttf/packages-github.txt",
    image = Sys.getenv("TTF_IMAGE_NAME", unset = "r-report"),
    manifest_dir = "/opt/ttf"
  )
  i <- 1L
  while (i <= length(args)) {
    key <- args[[i]]
    if (!startsWith(key, "--")) {
      stop("Unexpected argument: ", key, call. = FALSE)
    }
    if (i == length(args)) {
      stop("Missing value for ", key, call. = FALSE)
    }
    val <- args[[i + 1L]]
    if (key == "--packages") {
      out$packages <- val
    } else if (key == "--pre") {
      out$pre <- val
    } else if (key == "--optional") {
      out$optional <- val
    } else if (key == "--image") {
      out$image <- val
    } else if (key == "--manifest-dir") {
      out$manifest_dir <- val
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

strip_inline_comment <- function(line) {
  # Keep URLs; only treat " #" as a comment start.
  sub("\\s+#.*$", "", line)
}

parse_package_line <- function(line, path, lineno) {
  raw <- line
  line <- strip_inline_comment(line)
  line <- trim(line)
  if (!nzchar(line) || startsWith(line, "#")) {
    return(NULL)
  }
  if (grepl("\\s", line)) {
    stop(sprintf("%s:%d: package spec must be a single token, got: %s", path, lineno, raw),
         call. = FALSE)
  }
  if (startsWith(line, "bioc::")) {
    name <- sub("^bioc::", "", line)
    if (!nzchar(name) || grepl("::", name)) {
      stop(sprintf("%s:%d: invalid bioc spec: %s", path, lineno, raw), call. = FALSE)
    }
    list(spec = line, name = name, source = "bioc", optional = FALSE)
  } else if (startsWith(line, "github::")) {
    repo <- sub("^github::", "", line)
    if (!grepl("^[[:alnum:]_.-]+/[[:alnum:]_.-]+(@[[:alnum:]_./-]+)?$", repo)) {
      stop(sprintf("%s:%d: invalid github spec (expected github::owner/repo): %s",
                   path, lineno, raw), call. = FALSE)
    }
    pkg <- sub("@.*$", "", basename(repo))
    list(spec = line, name = pkg, source = "github", optional = FALSE)
  } else if (grepl("::", line)) {
    stop(sprintf("%s:%d: unknown prefix (use bioc:: or github::): %s", path, lineno, raw),
         call. = FALSE)
  } else if (!grepl("^[A-Za-z][A-Za-z0-9.]*[A-Za-z0-9]$|^[A-Za-z]$", line)) {
    stop(sprintf("%s:%d: invalid package name: %s", path, lineno, raw), call. = FALSE)
  } else {
    list(spec = line, name = line, source = "cran", optional = FALSE)
  }
}

read_package_file <- function(path, optional = FALSE) {
  if (!file.exists(path)) {
    if (optional) {
      return(list())
    }
    stop("Package list not found: ", path, call. = FALSE)
  }
  lines <- readLines(path, warn = FALSE, encoding = "UTF-8")
  pkgs <- list()
  for (i in seq_along(lines)) {
    rec <- parse_package_line(lines[[i]], path, i)
    if (is.null(rec)) {
      next
    }
    rec$optional <- optional
    pkgs[[length(pkgs) + 1L]] <- rec
  }
  names_seen <- vapply(pkgs, `[[`, character(1), "name")
  dups <- names_seen[duplicated(names_seen)]
  if (length(dups)) {
    stop("Duplicate package names in ", path, ": ", paste(unique(dups), collapse = ", "),
         call. = FALSE)
  }
  pkgs
}

json_escape <- function(x) {
  x <- gsub("\\", "\\\\", x, fixed = TRUE)
  x <- gsub("\"", "\\\"", x, fixed = TRUE)
  x <- gsub("\n", "\\n", x, fixed = TRUE)
  x <- gsub("\r", "\\r", x, fixed = TRUE)
  x <- gsub("\t", "\\t", x, fixed = TRUE)
  x
}

write_manifest <- function(dir, image, extra_notes = character()) {
  dir.create(dir, recursive = TRUE, showWarnings = FALSE)
  ip <- as.data.frame(installed.packages()[, c("Package", "Version"), drop = FALSE],
                      stringsAsFactors = FALSE)
  ip <- ip[order(ip$Package), , drop = FALSE]
  rownames(ip) <- NULL

  r_ver <- paste(R.version$major, R.version$minor, sep = ".")
  bioc_ver <- tryCatch(as.character(BiocManager::version()), error = function(e) "unknown")

  pkg_json <- sprintf('    "%s": "%s"', json_escape(ip$Package), json_escape(ip$Version))
  json <- paste0(
    "{\n",
    '  "image": "', json_escape(image), '",\n',
    '  "r_version": "', json_escape(r_ver), '",\n',
    '  "bioconductor_version": "', json_escape(bioc_ver), '",\n',
    '  "packages": {\n',
    paste(pkg_json, collapse = ",\n"),
    "\n  }\n}\n"
  )
  json_path <- file.path(dir, "manifest.json")
  writeLines(json, json_path, useBytes = TRUE)

  txt <- c(
    paste0("image: ", image),
    paste0("r_version: ", r_ver),
    paste0("bioconductor_version: ", bioc_ver),
    extra_notes,
    "",
    sprintf("%s\t%s", ip$Package, ip$Version)
  )
  writeLines(txt, file.path(dir, "manifest.txt"), useBytes = TRUE)

  message("Wrote ", json_path, " (", nrow(ip), " packages, R ", r_ver, ", Bioc ", bioc_ver, ")")
}

configure_repos <- function() {
  ncpus <- suppressWarnings(parallel::detectCores())
  if (is.na(ncpus) || ncpus < 1) {
    ncpus <- 1L
  }
  options(Ncpus = ncpus)
  Sys.setenv(MAKEFLAGS = paste0("-j", ncpus))
  # Pin Bioconductor 3.20 for R 4.4.x even if the host R is newer.
  if (getRversion() >= "4.4.0" && getRversion() < "4.5.0") {
    Sys.setenv(R_BIOC_VERSION = "3.20")
  }
  if (requireNamespace("BiocManager", quietly = TRUE)) {
    ver <- tryCatch(as.character(BiocManager::version()), error = function(e) NA_character_)
    if (!is.na(ver) && ver != "3.20" && getRversion() < "4.5.0") {
      message("Installing Bioconductor 3.20 package manager metadata...")
      BiocManager::install(version = "3.20", ask = FALSE, force = TRUE, update = FALSE)
    }
  }
}

install_specs <- function(recs, label) {
  if (!length(recs)) {
    message("No ", label, " packages to install.")
    return(invisible(NULL))
  }
  specs <- vapply(recs, `[[`, character(1), "spec")
  names <- vapply(recs, `[[`, character(1), "name")
  message("Installing ", length(specs), " ", label, " package(s): ",
          paste(names, collapse = ", "))
  # NA = Depends/Imports/LinkingTo only. TRUE also pulls Suggests and
  # cannot be solved on R 4.4 (e.g. current CRAN gsl/Deriv need R >= 4.5).
  pak::pkg_install(specs, ask = FALSE, upgrade = FALSE, dependencies = NA)
  invisible(NULL)
}

assert_installed <- function(recs) {
  if (!length(recs)) {
    return(invisible(NULL))
  }
  have <- rownames(installed.packages())
  names <- vapply(recs, `[[`, character(1), "name")
  missing <- setdiff(names, have)
  if (length(missing)) {
    stop("Requested package(s) missing after install: ",
         paste(missing, collapse = ", "),
         call. = FALSE)
  }
  message("All ", length(names), " requested package(s) are installed.")
}

install_optional <- function(recs, report_path) {
  if (!length(recs)) {
    return(character())
  }
  have_before <- rownames(installed.packages())
  lines <- character()
  for (rec in recs) {
    message("Optional install: ", rec$spec)
    ok <- TRUE
    err <- NULL
    tryCatch(
      pak::pkg_install(rec$spec, ask = FALSE, upgrade = FALSE, dependencies = NA),
      error = function(e) {
        ok <<- FALSE
        err <<- conditionMessage(e)
      }
    )
    have_after <- rownames(installed.packages())
    installed_now <- rec$name %in% have_after
    if (ok && installed_now) {
      lines <- c(lines, paste0("OK\t", rec$spec, "\t", rec$name))
    } else {
      msg <- if (is.null(err)) "not present after install" else err
      warning("Optional package failed (", rec$spec, "): ", msg, call. = FALSE)
      lines <- c(lines, paste0("FAIL\t", rec$spec, "\t", rec$name, "\t", gsub("\n", " ", msg)))
    }
    invisible(have_before)
  }
  writeLines(lines, report_path, useBytes = TRUE)
  lines
}

main <- function(args = commandArgs(trailingOnly = TRUE)) {
  cfg <- parse_cli(args)
  configure_repos()
  if (!requireNamespace("pak", quietly = TRUE)) {
    stop("pak must be installed before running install_packages.R", call. = FALSE)
  }

  pre <- read_package_file(cfg$pre, optional = TRUE)
  required <- read_package_file(cfg$packages, optional = FALSE)
  optional <- read_package_file(cfg$optional, optional = TRUE)

  rec_names <- function(recs) {
    if (!length(recs)) {
      return(character())
    }
    vapply(recs, `[[`, character(1), "name")
  }
  overlap <- intersect(rec_names(pre), rec_names(required))
  if (length(overlap)) {
    stop("Package names duplicated between --pre and --packages: ",
         paste(overlap, collapse = ", "), call. = FALSE)
  }

  install_specs(pre, "pre-required")
  assert_installed(pre)
  install_specs(required, "required")
  assert_installed(required)

  opt_report <- file.path(cfg$manifest_dir, "optional-github.txt")
  opt_lines <- install_optional(optional, opt_report)
  notes <- character()
  if (length(opt_lines)) {
    notes <- c("", "optional_github:", opt_lines)
  }

  write_manifest(cfg$manifest_dir, cfg$image, extra_notes = notes)
  invisible(NULL)
}

main()
