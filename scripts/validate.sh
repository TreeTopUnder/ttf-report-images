#!/usr/bin/env bash
# Lightweight repo validation: YAML, Dockerfiles, packages.txt, secrets, shell/R shape.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

fail=0

echo "==> packages.txt, Dockerfiles, secrets"
python3 "$root/scripts/validate.py" || fail=1

echo "==> report templates"
python3 "$root/scripts/validate_templates.py" || fail=1

echo "==> YAML parse (.github/workflows)"
if command -v ruby >/dev/null 2>&1; then
  while IFS= read -r -d '' f; do
    echo "    $f"
    ruby -ryaml -e "YAML.load_file(ARGV[0])" "$f" || fail=1
  done < <(find "$root/.github/workflows" -name '*.yml' -print0 2>/dev/null)
else
  echo "    skip (ruby not installed)"
fi

echo "==> actionlint"
if command -v actionlint >/dev/null 2>&1; then
  actionlint "$root/.github/workflows/build-images.yml" || fail=1
elif [[ -x "$root/actionlint" ]]; then
  "$root/actionlint" "$root/.github/workflows/build-images.yml" || fail=1
else
  echo "    skip (actionlint not installed)"
fi

echo "==> hadolint / Dockerfile presence"
if command -v hadolint >/dev/null 2>&1; then
  hadolint --config "$root/.hadolint.yaml" "$root"/images/*/Dockerfile || fail=1
elif command -v docker >/dev/null 2>&1; then
  docker run --rm -i -v "$root":/repo:ro hadolint/hadolint:2.12.0 \
    hadolint --config /repo/.hadolint.yaml /repo/images/core/Dockerfile \
      /repo/images/microbiome/Dockerfile /repo/images/rnaseq/Dockerfile \
      /repo/images/chipseq/Dockerfile /repo/images/gwas/Dockerfile \
      /repo/images/ecoevo/Dockerfile || fail=1
else
  echo "    hadolint not available; checking Dockerfile FROM lines"
  grep -q 'FROM rocker/r-ver:4.4.3' "$root/images/core/Dockerfile" || fail=1
fi

echo "==> shell syntax"
bash -n "$root/scripts/validate.sh" || fail=1

echo "==> R script shape"
if command -v Rscript >/dev/null 2>&1; then
  Rscript -e "parse('scripts/install_packages.R'); parse('scripts/smoke_test.R'); cat('R parse: OK\n')" || fail=1
else
  echo "    skip (Rscript not installed; parenthesis check is in validate.py)"
fi

if [[ "$fail" -ne 0 ]]; then
  echo "validation failed" >&2
  exit 1
fi
echo "validation passed"
