# Downstream report templates

Parameterized, self-contained `.Rmd` files for DMA to copy into client `code/` and for BSA to prune, toggle, and render inside the domain GHCR images.

Images are public: `ghcr.io/treetopunder/r-report-<domain>:latest` (`microbiome`, `rnaseq`, `chipseq`, `gwas`, `ecoevo`). Do not put secrets, client data, or internal URIs in these files.

Machine-readable index: [`catalog.json`](catalog.json).

## DMA — copy into `code/` and render in CI

1. Pick the domain from `catalog.json` (`image` + `template_path`).
2. Copy **one** file into the client repo:

   ```bash
   cp templates/microbiome/report.Rmd  "$CLIENT_REPO/code/report.Rmd"
   ```

   No helper `.R` files are required.

3. Point `params$input_dir` at the client data directory (see the template’s **Input & Output Contract** for file names and sample-ID rules). Typical upstream pipelines are listed there (`nf-core/ampliseq`, `nf-core/rnaseq`, `nf-core/chipseq`, PLINK/regenie, IQ-TREE/Panaroo, …).

4. Render in CI with the matching image (bind the repo at `/work`):

   ```bash
   docker pull ghcr.io/treetopunder/r-report-microbiome:latest

   docker run --rm \
     -v "$PWD":/work -w /work \
     ghcr.io/treetopunder/r-report-microbiome:latest \
     Rscript -e 'rmarkdown::render("code/report.Rmd", output_dir = "results", output_file = "report.html")'
   ```

   Quarto can also render `.Rmd`. HTML options are `toc`, `toc_float`, `code_folding: hide`, `df_print: paged`.

5. Expected artifacts (created relative to the working directory):

   | Artifact | Path |
   | --- | --- |
   | Report | `results/report.html` (or next to the `.Rmd` if `output_dir` is omitted) |
   | Tables | `results/tables/*.tsv` |
   | Figures | `results/figures/*.png` and `*.pdf` |
   | Objects | `results/rds/*.rds` |

Templates **knit without client data**: missing `input_dir` prints a skip note instead of erroring. Populate paths before a client delivery render.

## BSA — customize to the sold scope

**Superset, prune-don’t-invent.** Every standard offering for the domain is already a labeled chunk. Delete or toggle off what the client did not buy; do not add packages outside `images/core/packages.txt` + `images/<domain>/packages.txt` + optional `images/<domain>/packages-pre.txt`. Optional GitHub specs in `packages-github.txt` are not required.

1. **Params (YAML header)** — set `project_title`, `client_name`, `analysis_date`, `input_dir`, `metadata_file`, `group_col`, `contrast` (`case,control`), `covariates`, `alpha`, plus domain fields (`organism`, `tax_rank`, `genome`, …). Boolean `params$run_*` flags turn optional sections off without deleting them. The microbiome template also has `show_code` (default `FALSE`): knitr chunks are hidden unless it is `TRUE`.

2. **Section markers** — HTML comments of the form

   `<!-- SECTION: <id> | OPTIONAL: true/false | CLIENT_OFFERING: <label> -->`

   match `catalog.json` `sections[].id`. Drop an entire section (heading + chunk) when it is out of scope.

3. **Chunk contract header** (first lines of every chunk):

   ```
   # SECTION_ID: ...
   # CLIENT_OFFERING: ...
   # DEPENDS_ON: none | 00_setup_params, 01_ingest_qc
   # SAFE_TO_REMOVE: yes | no
   # INPUTS: ...
   # OUTPUTS: ...
   ```

   - `SAFE_TO_REMOVE: no` only for setup, ingest, and the methods/session footer.
   - Optional chunks have **no dependents**. Deleting a `SAFE_TO_REMOVE: yes` chunk cannot break another chunk’s `DEPENDS_ON` graph.
   - In-memory objects from ingest (`ps`, `dds`, `gwas`, `tree`, …) are the shared inputs. Later chunks do not depend on each other.

4. **`# TODO(BSA):` hooks** — project-specific columns, contrasts, OrgDb/TxDb, LD matrices, secondary sumstats, BAM/BigWig paths.

5. Reproducibility: the last chunk prints `sessionInfo()` and reads `/opt/ttf/manifest.json` when rendering inside a TTF image.

## Catalog + CI

`catalog.json` maps each domain to `image`, `template_path`, a `params` schema, and `sections[]` with `id`, `title`, `client_offering`, `optional`, `param_toggle`, `chunks`, `packages`, `depends_on`, `safe_to_remove`, `inputs`, `outputs`.

```bash
python3 scripts/validate_templates.py
```

That check is part of the `validate` job in `.github/workflows/build-images.yml`. It does not rebuild images.
