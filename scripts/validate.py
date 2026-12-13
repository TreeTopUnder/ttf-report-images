#!/usr/bin/env python3
"""Validate packages.txt formatting, core/domain overlap, Dockerfiles, and scan for secrets."""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAYERS = ("core", "microbiome", "rnaseq", "chipseq", "gwas", "ecoevo")
IMAGE_NAMES = {
    "core": "r-report-core",
    "microbiome": "r-report-microbiome",
    "rnaseq": "r-report-rnaseq",
    "chipseq": "r-report-chipseq",
    "gwas": "r-report-gwas",
    "ecoevo": "r-report-ecoevo",
}

PKG_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9.]*[A-Za-z0-9]$|^[A-Za-z]$")
GITHUB_SPEC = re.compile(r"^github::[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(@[A-Za-z0-9_./-]+)?$")
BIOC_SPEC = re.compile(r"^bioc::[A-Za-z][A-Za-z0-9.]*[A-Za-z0-9]$")

# Public URIs that are expected in this repo.
ALLOWED_URI_SNIPPETS = (
    "github.com/TreeTopUnder/ttf-report-images",
    "github.com/quarto-dev/quarto-cli",
    "github.com/david-barnett/microViz",
    "github.com/bgreenwell/",
    "github.com/iferres/pagoo",
    "github.com/tpq/propr",
    "ghcr.io/treetopunder/",
    "packagemanager.posit.co",
    "p3m.dev",
    "r-lib.github.io",
    "bioconductor.org",
    "cran.r-project.org",
    "r-universe.dev",
    "rocker/r-ver",
)

SECRET_PATTERNS = [
    re.compile(p, re.I)
    for p in (
        r"AKIA[0-9A-Z]{16}",
        r"-----BEGIN (?:RSA |OPENSSH |PGP )?PRIVATE KEY-----",
        r"(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}",
        r"xox[baprs]-[A-Za-z0-9-]{10,}",
        r"(?:api[_-]?key|secret[_-]?key|password|passwd|token)\s*[:=]\s*['\"][^'\"]{8,}['\"]",
        r"mongodb(?:\+srv)?://[^/\s]+:[^/\s]+@",
        r"postgres(?:ql)?://[^/\s]+:[^/\s]+@",
    )
]

INTERNAL_URI = re.compile(
    r"https?://(?:[a-z0-9-]+\.)+(?:internal|intranet|corp|local)(?:[:/\s]|$)",
    re.I,
)
RFC1918 = re.compile(
    r"https?://(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[0-1])\.\d{1,3}\.\d{1,3})"
)

SKIP_SCAN_PARTS = {".git", ".Rproj.user", "__pycache__"}


class Errors:
    def __init__(self) -> None:
        self.items: list[str] = []

    def add(self, msg: str) -> None:
        self.items.append(msg)

    def ok(self) -> bool:
        return not self.items


def parse_packages(path: Path, errors: Errors) -> list[dict[str, str]]:
    recs: list[dict[str, str]] = []
    if not path.is_file():
        errors.add(f"missing {path.relative_to(ROOT)}")
        return recs
    for lineno, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = re.sub(r"\s+#.*$", "", raw).strip()
        if not line or line.startswith("#"):
            continue
        loc = f"{path.relative_to(ROOT)}:{lineno}"
        if any(c.isspace() for c in line):
            errors.add(f"{loc}: package spec must be a single token: {raw!r}")
            continue
        if line.startswith("bioc::"):
            if not BIOC_SPEC.match(line):
                errors.add(f"{loc}: invalid bioc spec: {line}")
                continue
            name = line.split("::", 1)[1]
            source = "bioc"
        elif line.startswith("github::"):
            if not GITHUB_SPEC.match(line):
                errors.add(f"{loc}: invalid github spec: {line}")
                continue
            name = line.split("::", 1)[1].split("@", 1)[0].rsplit("/", 1)[-1]
            source = "github"
        elif "::" in line:
            errors.add(f"{loc}: unknown prefix (use bioc:: or github::): {line}")
            continue
        else:
            if not PKG_NAME.match(line):
                errors.add(f"{loc}: invalid package name: {line}")
                continue
            name = line
            source = "cran"
        recs.append({"name": name, "spec": line, "source": source, "loc": loc})
    names = [r["name"] for r in recs]
    dups = sorted({n for n in names if names.count(n) > 1})
    if dups:
        errors.add(f"{path.relative_to(ROOT)}: duplicate package names: {', '.join(dups)}")
    return recs


def check_layers(errors: Errors) -> None:
    core_path = ROOT / "images" / "core" / "packages.txt"
    core = parse_packages(core_path, errors)
    core_names = {r["name"] for r in core}
    if not core_names:
        errors.add("core packages.txt is empty")

    for layer in LAYERS:
        pkg_path = ROOT / "images" / layer / "packages.txt"
        recs = core if layer == "core" else parse_packages(pkg_path, errors)
        gh_path = ROOT / "images" / layer / "packages-github.txt"
        parse_packages(gh_path, errors)
        pre_path = ROOT / "images" / layer / "packages-pre.txt"
        pre_recs: list[dict[str, str]] = []
        if pre_path.is_file():
            pre_recs = parse_packages(pre_path, errors)
        df = ROOT / "images" / layer / "Dockerfile"
        if not df.is_file():
            errors.add(f"missing {df.relative_to(ROOT)}")
            continue
        text = df.read_text(encoding="utf-8")
        rec_names = {r["name"] for r in recs}
        pre_names = {r["name"] for r in pre_recs}
        if pre_recs:
            overlap_pre = sorted(pre_names & rec_names)
            if overlap_pre:
                errors.add(
                    f"{pre_path.relative_to(ROOT)}: duplicates packages.txt: {', '.join(overlap_pre)}"
                )
            if "packages-pre.txt" not in text:
                errors.add(
                    f"{df.relative_to(ROOT)}: packages-pre.txt exists but Dockerfile does not COPY it"
                )
        if layer == "core":
            if "FROM rocker/r-ver:4.4.3" not in text:
                errors.add(f"{df.relative_to(ROOT)}: expected FROM rocker/r-ver:4.4.3")
        else:
            if "ARG CORE_IMAGE=" not in text or "FROM ${CORE_IMAGE}" not in text:
                errors.add(f"{df.relative_to(ROOT)}: expected FROM ${{CORE_IMAGE}}")
            overlap = sorted(rec_names & core_names)
            if overlap:
                errors.add(
                    f"{pkg_path.relative_to(ROOT)}: duplicates core packages: {', '.join(overlap)}"
                )
            overlap_pre_core = sorted(pre_names & core_names)
            if overlap_pre_core:
                errors.add(
                    f"{pre_path.relative_to(ROOT)}: duplicates core packages: {', '.join(overlap_pre_core)}"
                )
        if "org.opencontainers.image.source=\"https://github.com/TreeTopUnder/ttf-report-images\"" not in text:
            errors.add(f"{df.relative_to(ROOT)}: missing OCI source label")
        expected = IMAGE_NAMES[layer]
        if f"TTF_IMAGE_NAME={expected}" not in text and f"TTF_IMAGE_NAME={expected}" not in text.replace(
            '"', ""
        ):
            if f"r-report-{layer}" not in text and layer != "core":
                errors.add(f"{df.relative_to(ROOT)}: expected image name {expected}")
        if "CMD" not in text:
            errors.add(f"{df.relative_to(ROOT)}: missing CMD")


def scan_secrets(errors: Errors) -> None:
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_SCAN_PARTS for part in path.parts):
            continue
        if path.suffix in {".png", ".jpg", ".jpeg", ".gz", ".zip", ".deb"}:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        rel = path.relative_to(ROOT)
        for pat in SECRET_PATTERNS:
            if pat.search(text):
                errors.add(f"{rel}: matches secret pattern {pat.pattern}")
        for m in INTERNAL_URI.finditer(text):
            snippet = m.group(0).strip()
            if "localhost" in snippet.lower():
                continue
            errors.add(f"{rel}: possible internal URI {snippet!r}")
        for m in RFC1918.finditer(text):
            errors.add(f"{rel}: RFC1918 URI {m.group(0)!r}")


def check_r_scripts(errors: Errors) -> None:
    for rel in ("scripts/install_packages.R", "scripts/smoke_test.R"):
        path = ROOT / rel
        if not path.is_file():
            errors.add(f"missing {rel}")
            continue
        text = path.read_text(encoding="utf-8")
        if text.count("(") != text.count(")"):
            errors.add(f"{rel}: unbalanced parentheses")
        if text.count("{") != text.count("}"):
            errors.add(f"{rel}: unbalanced braces")
        if "main()" not in text:
            errors.add(f"{rel}: missing main() call")


def check_workflow(errors: Errors) -> None:
    wf = ROOT / ".github/workflows/build-images.yml"
    if not wf.is_file():
        errors.add("missing .github/workflows/build-images.yml")
        return
    text = wf.read_text(encoding="utf-8")
    for needle in (
        "packages: write",
        "contents: read",
        "r-report-core",
        "ghcr.io",
        "treetopunder",
        "workflow_dispatch",
        "rm -rf /usr/share/dotnet /opt/ghc /usr/local/lib/android /usr/local/share/boost",
        "docker system prune -af",
        "org.opencontainers.image.source",
        "OCI_SOURCE",
        "fail-fast: false",
    ):
        if needle not in text:
            errors.add(f"workflow missing required snippet: {needle}")


def main() -> int:
    errors = Errors()
    check_layers(errors)
    check_r_scripts(errors)
    check_workflow(errors)
    scan_secrets(errors)
    if errors.ok():
        print("validate: OK")
        return 0
    print("validate: FAILED", file=sys.stderr)
    for item in errors.items:
        print(f"  - {item}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
