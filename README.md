# ttf-report-images

Layered R + Quarto container images published to GitHub Container Registry (`ghcr.io/treetopunder/`) for reproducible bioinformatics report rendering in CI.

- `r-report-core`: shared R, Bioconductor, Quarto, PDF/DOCX/HTML rendering, wrangling, stats, and visualization base.
- `r-report-microbiome`: 16S and shotgun metagenomics downstream analysis (`FROM r-report-core`).
- `r-report-rnaseq`: bulk RNA-Seq downstream analysis (`FROM r-report-core`).
- `r-report-chipseq`: ChIP-Seq / chromatin profiling downstream analysis (`FROM r-report-core`).
- `r-report-gwas`: GWAS and statistical genetics downstream analysis (`FROM r-report-core`).
- `r-report-ecoevo`: microbial ecology and evolution (`FROM r-report-core`).
