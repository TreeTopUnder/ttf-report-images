# ttf-report-images

Layered R + Quarto container images published to GitHub Container Registry (`ghcr.io/treetopunder/`) for reproducible bioinformatics report rendering in CI.

Images are **public**. They contain no secrets, credentials, client data, or internal URIs.

| Image | GHCR | Role |
| --- | --- | --- |
| Core | `ghcr.io/treetopunder/r-report-core` | R 4.4.3, Bioconductor 3.20, Quarto 1.6.43, TinyTeX, wrangling / stats / viz |
| Microbiome | `ghcr.io/treetopunder/r-report-microbiome` | 16S and shotgun metagenomics downstream (`FROM` core) |
| RNA-Seq | `ghcr.io/treetopunder/r-report-rnaseq` | Bulk RNA-Seq downstream (`FROM` core) |
| ChIP-Seq | `ghcr.io/treetopunder/r-report-chipseq` | ChIP-Seq / chromatin profiling downstream (`FROM` core) |
| GWAS | `ghcr.io/treetopunder/r-report-gwas` | GWAS and statistical genetics downstream (`FROM` core) |
| Eco-evo | `ghcr.io/treetopunder/r-report-ecoevo` | Microbial ecology and evolution (`FROM` core) |

Tags on each package: `sha-<7-char-git-sha>`, `latest` (default branch), and `v*` git tags.

OCI label `org.opencontainers.image.source=https://github.com/TreeTopUnder/ttf-report-images` links GHCR packages back to this repository.

## Pull and render a report in CI

```bash
docker pull ghcr.io/treetopunder/r-report-core:latest

docker run --rm \
  -v "$PWD":/work -w /work \
  ghcr.io/treetopunder/r-report-core:latest \
  quarto render report.qmd --to html

docker run --rm \
  -v "$PWD":/work -w /work \
  ghcr.io/treetopunder/r-report-rnaseq:latest \
  quarto render report.qmd --to pdf
```

HTML, PDF (TinyTeX), and DOCX (Pandoc / Quarto) formats are installed in core and inherited by every domain layer. Swap the image name for the domain that holds the packages your report needs.

## Restrict an agent to pinned packages

Each image writes a full installed-package inventory at build time:

- `/opt/ttf/manifest.json` — image name, R version, Bioconductor version, sorted `package → version` map
- `/opt/ttf/manifest.txt` — the same data as text
- `/opt/ttf/packages.txt` — the layer’s requested packages (the domain list, not core)

```bash
docker run --rm ghcr.io/treetopunder/r-report-microbiome:latest \
  cat /opt/ttf/manifest.json
```

Downstream agents (for example BSA) should treat `manifest.json` `packages` as the allow-list: only those names/versions were baked into the image.

CI also uploads `manifest-<layer>.json` as a workflow artifact.

## How images are built

```
rocker/r-ver:4.4.3  (Ubuntu 24.04 noble)
        │
        ▼
images/core          ghcr.io/treetopunder/r-report-core
        │
        ├── images/microbiome
        ├── images/rnaseq
        ├── images/chipseq
        ├── images/gwas
        └── images/ecoevo
```

- CRAN installs go through [Posit Package Manager](https://packagemanager.posit.co/cran/__linux__/noble/2025-04-16) **binary** packages (`Rprofile.site` + `HTTPUserAgent`). The date is the last day of Bioconductor 3.20; PPM `latest` in 2026 has packages (`Deriv` ≥ 4.3, `gsl` 2.1-9) that require R ≥ 4.5 and cannot be solved on R 4.4.3.
- Bioconductor is pinned to **3.20** (the R 4.4 release line) via `BiocManager` + `pak`.
- `pak` installs **hard** dependencies only (`Depends` / `Imports` / `LinkingTo`). `dependencies = TRUE` also pulls Suggests and fails on R 4.4.
- Shared installer: `scripts/install_packages.R` (fails if any `packages-pre.txt` or `packages.txt` entry is missing from `installed.packages()`). An optional `packages-pre.txt` is installed in its own `pak` pass first so a later required package cannot race a load-time import that is only listed under Suggests.
- Shared smoke test: `scripts/smoke_test.R` (core also renders `scripts/smoke.qmd` to HTML and PDF).

Package lists are comment-friendly, one spec per line:

| Spec | Source |
| --- | --- |
| `ggplot2` | CRAN |
| `bioc::DESeq2` | Bioconductor |
| `github::owner/repo` | GitHub (optional / explicit) |
| `github::owner/repo@tag` | GitHub, pinned to a tag / SHA |

Domain `packages.txt` files are non-redundant with core. A layer may also ship `images/<domain>/packages-pre.txt` (same spec format; required, not optional) for packages that must finish installing before the main list — microbiome uses this for `SpiecEasi` so `MicroSSNet` can load. Optional GitHub add-ons live in `images/<domain>/packages-github.txt` and are installed best-effort (failures are recorded in `/opt/ttf/optional-github.txt` and do not fail the image).

### Packages dropped or moved (CRAN / Bioc 3.20)

Verified against current CRAN and Bioconductor **3.20** (R 4.4.3). These names from the original set are **not** in the default `packages.txt`:

| Package | Layer | Reason | What to use instead |
| --- | --- | --- | --- |
| `propr` | microbiome | Archived CRAN (2022-11-10). GitHub `tpq/propr` is GCC-fragile. | Commented in `packages-github.txt`; CoDA via `compositions` / `zCompositions` |
| `vip` | microbiome | Archived CRAN (2026-07-08) | Optional `github::bgreenwell/vip` |
| `fastshap` | microbiome | Archived CRAN (2026-05-27) | Optional `github::bgreenwell/fastshap` |
| `miaTime` | microbiome | Not in Bioc 3.20; added in Bioc 3.22 (needs R ≥ 4.5) | Stay on `mia` / `miaViz`, or move the stack to R 4.5+ later |
| `MOFA2` | microbiome | Heavy basilisk / Python runtime | Skip (available on Bioc 3.20 if you accept the extra deps) |
| `PopGenome` | ecoevo | Archived CRAN (2022-11-22) | Omitted; no maintained substitute in this image |
| `pagoo` | ecoevo | Archived CRAN (2024-05-04) | Optional `github::iferres/pagoo`; pangenome viz via `gggenes` / `genoPlotR` / `micropan` |

Included from GitHub in the **default** microbiome image (no compilation): `github::david-barnett/microViz@0.12.7`. That is the latest release whose `DESCRIPTION` is compatible with R 4.4.3 and the 2025-04-16 PPM snapshot (`ggplot2` 3.5.2, `vegan` 2.6-10, `ggiraph` 0.8.13). Unpinned HEAD (`0.13.0+`) requires `ggplot2 >= 4.0.0`, `vegan >= 2.7.0`, and `ggiraph >= 0.9.1`, which `pak::pkg_install(..., upgrade = FALSE)` cannot solve against core. `github::zdk123/SpiecEasi@v1.1.1` is in `packages-pre.txt` (own `pak` pass) because `MicroSSNet` NAMESPACE-imports it while only Suggesting it. Pin GitHub specs that participate in the required solve; optional add-ons in `packages-github.txt` stay unpinned because a HEAD failure there does not fail the image.

`tinytex` is added to core so TinyTeX can be installed and managed from R.

The Bioconductor `memes` package is in the ChIP-Seq image; the MEME Suite **CLI** is not bundled.

## Trigger a build

| Event | Core | Domains | Push to GHCR |
| --- | --- | --- | --- |
| Push to `main` | yes | yes | yes (`sha-…`, `latest`) |
| Tag `v*` | yes | yes | yes (`sha-…`, tag name) |
| Pull request to `main` | only if `images/core/` changed (no push) | domains whose `images/<domain>/` files changed; all domains if labelled `build-domains`. Layers on published `r-report-core:latest`. | no |
| `workflow_dispatch` | `build_core` input (default true) | `domains` input (default `all`) | yes |

On a pull request, a domain job also runs when that domain’s files under `images/<domain>/` change (this is how a package pin is tested without the `build-domains` label). Domain layers `FROM` the published `ghcr.io/treetopunder/r-report-core:latest` — a docker-load’d local core is not visible to buildx’s default `docker-container` driver. Changes to `images/core/` rebuild core in CI (no push) and also rebuild every domain. Adding the `build-domains` label rebuilds all domains (`labeled` retriggers the workflow).

Actions → **Build images** → **Run workflow**:

- `domains`: `all` or a comma-separated subset (`microbiome,gwas`)
- `build_core`: uncheck to layer domains on the already-published `r-report-core:latest`

Version a release:

```bash
git tag v0.1.0
git push origin v0.1.0
```

## Layout

```
images/core/Dockerfile          # rocker/r-ver:4.4.3 + Quarto + TinyTeX + core pkgs
images/<domain>/Dockerfile      # FROM ${CORE_IMAGE}
images/<name>/packages.txt
templates/<domain>/report.Rmd   # parameterized downstream analysis (copy into client code/)
templates/catalog.json          # machine-readable template index + I/O contracts
scripts/install_packages.R
scripts/smoke_test.R
scripts/validate.py             # packages.txt lint, core overlap, secret/URI scan
scripts/validate_templates.py   # catalog, chunk labels, package allow-list, depends_on graph
.github/workflows/build-images.yml
```

DMA/BSA report templates (one self-contained `.Rmd` per domain) live under `templates/`. See [`templates/README.md`](templates/README.md).

Local checks (no Docker required for the Python/YAML path):

```bash
python3 scripts/validate.py
python3 scripts/validate_templates.py
bash scripts/validate.sh
```
