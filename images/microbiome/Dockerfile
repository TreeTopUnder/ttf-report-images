# syntax=docker/dockerfile:1
ARG CORE_IMAGE=ghcr.io/treetopunder/r-report-core:latest
# hadolint ignore=DL3006
FROM ${CORE_IMAGE}

LABEL org.opencontainers.image.source="https://github.com/TreeTopUnder/ttf-report-images" \
      org.opencontainers.image.url="https://github.com/TreeTopUnder/ttf-report-images" \
      org.opencontainers.image.title="r-report-microbiome" \
      org.opencontainers.image.description="Microbiome (16S / shotgun) downstream analysis layer on r-report-core" \
      org.opencontainers.image.licenses="MIT" \
      org.opencontainers.image.vendor="TreeTopUnder"

ENV TTF_IMAGE_NAME=r-report-microbiome

SHELL ["/bin/bash", "-o", "pipefail", "-c"]

COPY scripts/install_packages.R scripts/smoke_test.R /opt/ttf/
COPY images/microbiome/packages.txt /opt/ttf/packages.txt
COPY images/microbiome/packages-pre.txt /opt/ttf/packages-pre.txt
COPY images/microbiome/packages-github.txt /opt/ttf/packages-github.txt

RUN chmod 0755 /opt/ttf/install_packages.R /opt/ttf/smoke_test.R \
 && Rscript /opt/ttf/install_packages.R \
      --pre /opt/ttf/packages-pre.txt \
      --packages /opt/ttf/packages.txt \
      --optional /opt/ttf/packages-github.txt \
      --image r-report-microbiome \
 && Rscript /opt/ttf/smoke_test.R \
      --pre /opt/ttf/packages-pre.txt \
      --packages /opt/ttf/packages.txt \
      --image r-report-microbiome

CMD ["R"]
