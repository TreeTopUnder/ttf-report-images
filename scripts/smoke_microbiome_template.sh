#!/usr/bin/env bash
# Render the microbiome report template on the synthetic fixtures.
# Uses ghcr.io/treetopunder/r-report-microbiome:latest when Docker is available.
# If that image predates tidyplots, the R helper overlay-installs it from the
# same PPM snapshot as images/core.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

python3 tests/fixtures/microbiome/generate_fixture.py

IMAGE="${MICROBIOME_SMOKE_IMAGE:-ghcr.io/treetopunder/r-report-microbiome:latest}"

have_docker() {
  command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1
}

run_one() {
  local rel_input="$1"
  local rel_out="$2"
  local host_out="${ROOT}/${rel_out}"
  rm -rf "${host_out}"
  mkdir -p "${host_out}"
  docker run --rm \
    -v "${ROOT}:/work" \
    -w /work \
    "${IMAGE}" \
    Rscript scripts/render_microbiome_fixture.R "/work/${rel_input}" "/work/${rel_out}"
}

if ! have_docker; then
  if [[ -n "${GITHUB_ACTIONS:-}" ]]; then
    echo "docker is required for the microbiome template smoke in CI" >&2
    exit 1
  fi
  echo "docker not available; skipping microbiome render smoke" >&2
  exit 0
fi

echo "Pulling ${IMAGE}"
if ! docker pull "${IMAGE}"; then
  if [[ -n "${GITHUB_ACTIONS:-}" ]]; then
    echo "could not pull ${IMAGE}" >&2
    exit 1
  fi
  echo "could not pull ${IMAGE}; skipping microbiome render smoke" >&2
  exit 0
fi

run_one "tests/fixtures/microbiome/counts" "tmp/microbiome-smoke-counts"
run_one "tests/fixtures/microbiome/relab" "tmp/microbiome-smoke-relab"
echo "microbiome template render smoke: OK"
