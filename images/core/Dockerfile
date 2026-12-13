# syntax=docker/dockerfile:1
# r-report-core: shared R 4.4.3 + Bioconductor 3.20 + Quarto + TinyTeX
FROM rocker/r-ver:4.4.3

LABEL org.opencontainers.image.source="https://github.com/TreeTopUnder/ttf-report-images" \
      org.opencontainers.image.url="https://github.com/TreeTopUnder/ttf-report-images" \
      org.opencontainers.image.title="r-report-core" \
      org.opencontainers.image.description="Shared R 4.4.3, Bioconductor 3.20, Quarto, and TinyTeX base for TreeTopUnder report images" \
      org.opencontainers.image.licenses="MIT" \
      org.opencontainers.image.vendor="TreeTopUnder"

ARG QUARTO_VERSION=1.6.43
# sha256 of quarto-1.6.43-linux-amd64.deb
ARG QUARTO_SHA256=cd3a19005604e9c75130d77c885634aa12178dcf043a66cdc91cc0d045b2dd3c
ARG BIOC_VERSION=3.20
# Last day of Bioconductor 3.20; see Rprofile.site for why this is not "latest".
ARG CRAN_SNAPSHOT=2025-04-16

ENV DEBIAN_FRONTEND=noninteractive \
    TZ=Etc/UTC \
    TTF_IMAGE_NAME=r-report-core \
    R_BIOC_VERSION=${BIOC_VERSION} \
    CRAN_SNAPSHOT=${CRAN_SNAPSHOT} \
    PKG_SYSREQS=true \
    TINYTEX_DIR=/opt/TinyTeX \
    PATH="/opt/TinyTeX/bin/current:/opt/TinyTeX/bin/x86_64-linux:/opt/TinyTeX/bin/aarch64-linux:${PATH}"

SHELL ["/bin/bash", "-o", "pipefail", "-c"]

# System libraries needed for CRAN/Bioc binary + source builds (curl, xml, fonts,
# spatial, hdf5, cairo, git2r/libgit2, etc.). pandoc is also provided by Quarto;
# the distro package covers rmarkdown::render outside Quarto.
# git2r SystemRequirements: libgit2 (>= 1.0) plus libssh2 and openssl headers
# and libraries. Keep the runtime .so packages alongside the -dev headers.
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      ca-certificates \
      curl \
      wget \
      git \
      cmake \
      make \
      pkg-config \
      xz-utils \
      tar \
      pandoc \
      poppler-utils \
      python3-minimal \
      qpdf \
      ghostscript \
      gnupg \
      libcurl4-openssl-dev \
      libssl-dev \
      libxml2-dev \
      libfontconfig1-dev \
      libharfbuzz-dev \
      libfribidi-dev \
      libfreetype6-dev \
      libpng-dev \
      libtiff-dev \
      libjpeg-dev \
      libcairo2-dev \
      libglpk-dev \
      libgsl-dev \
      libhdf5-dev \
      libgmp-dev \
      libmpfr-dev \
      libudunits2-dev \
      libgdal-dev \
      libgeos-dev \
      libproj-dev \
      libgit2-dev \
      libgit2-1.7 \
      libssh2-1-dev \
      libssh2-1 \
      libhttp-parser-dev \
      libhttp-parser2.9 \
      libicu-dev \
      libsodium-dev \
      libv8-dev \
      libnode-dev \
      libsqlite3-dev \
      zlib1g-dev \
      libbz2-dev \
      liblzma-dev \
      libpcre2-dev \
      libfftw3-dev \
      libopenblas-dev \
      libxt-dev \
      libx11-dev \
      libxext-dev \
      libxrender1 \
 && rm -rf /var/lib/apt/lists/*

# Quarto CLI (pinned 1.6.x).
RUN curl -fsSL -o /tmp/quarto.deb \
      "https://github.com/quarto-dev/quarto-cli/releases/download/v${QUARTO_VERSION}/quarto-${QUARTO_VERSION}-linux-amd64.deb" \
 && echo "${QUARTO_SHA256}  /tmp/quarto.deb" | sha256sum -c - \
 && apt-get update \
 && apt-get install -y --no-install-recommends /tmp/quarto.deb \
 && rm -f /tmp/quarto.deb \
 && rm -rf /var/lib/apt/lists/* \
 && quarto --version

# PPM binary CRAN on Ubuntu 24.04 (noble), frozen to CRAN_SNAPSHOT, + pak + Bioc 3.20.
COPY images/core/Rprofile.site /tmp/ttf-Rprofile.site
RUN cat /tmp/ttf-Rprofile.site >> /usr/local/lib/R/etc/Rprofile.site \
 && rm /tmp/ttf-Rprofile.site \
 && Rscript -e "install.packages('pak', repos = sprintf('https://r-lib.github.io/p/pak/stable/%s/%s/%s', .Platform[['pkgType']], R.Version()[['os']], R.Version()[['arch']]))" \
 && Rscript -e "pak::pkg_install(c('BiocManager', 'tinytex'), ask = FALSE)" \
 && Rscript -e "BiocManager::install(version = Sys.getenv('R_BIOC_VERSION', '3.20'), ask = FALSE, force = TRUE, update = FALSE)"

# TinyTeX into /opt/TinyTeX so HTML/PDF rendering works as root in CI.
RUN Rscript -e "tinytex::install_tinytex(dir = '/opt/TinyTeX', force = TRUE, bundle = 'TinyTeX')" \
 && { chmod -R a+rX /opt/TinyTeX /root/bin 2>/dev/null || true; } \
 && TLMGR="$(find /opt/TinyTeX /root/bin -name tlmgr \( -type f -o -type l \) -print -quit 2>/dev/null || true)" \
 && test -n "${TLMGR}" \
 && mkdir -p /opt/TinyTeX/bin \
 && ln -sfn "$(dirname "${TLMGR}")" /opt/TinyTeX/bin/current \
 && "${TLMGR}" --version \
 && (quarto check || true)

WORKDIR /opt/ttf

COPY scripts/install_packages.R scripts/smoke_test.R scripts/smoke.qmd /opt/ttf/
COPY images/core/packages.txt /opt/ttf/packages.txt
COPY images/core/packages-github.txt /opt/ttf/packages-github.txt

RUN chmod 0755 /opt/ttf/install_packages.R /opt/ttf/smoke_test.R \
 && Rscript /opt/ttf/install_packages.R \
      --packages /opt/ttf/packages.txt \
      --optional /opt/ttf/packages-github.txt \
      --image r-report-core \
 && Rscript /opt/ttf/smoke_test.R \
      --packages /opt/ttf/packages.txt \
      --image r-report-core \
      --quarto

CMD ["R"]
