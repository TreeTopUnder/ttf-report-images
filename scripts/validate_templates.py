#!/usr/bin/env python3
"""Validate report templates, catalog.json, chunk contracts, and package allow-lists."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG_PATH = ROOT / "templates" / "catalog.json"

LAYERS = ("core", "microbiome", "rnaseq", "chipseq", "gwas", "ecoevo")
DOMAINS = ("microbiome", "rnaseq", "chipseq", "gwas", "ecoevo")

BASE_R = {
    "base",
    "compiler",
    "datasets",
    "grDevices",
    "graphics",
    "grid",
    "methods",
    "parallel",
    "splines",
    "stats",
    "stats4",
    "tcltk",
    "tools",
    "utils",
}
# Recommended packages shipped with rocker/r-ver (R 4.4).
RECOMMENDED_R = {
    "KernSmooth",
    "MASS",
    "Matrix",
    "boot",
    "class",
    "cluster",
    "codetools",
    "foreign",
    "lattice",
    "mgcv",
    "nlme",
    "nnet",
    "rpart",
    "spatial",
    "survival",
}

PKG_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9.]*[A-Za-z0-9]$|^[A-Za-z]$")
CHUNK_OPEN = re.compile(r"^```\{r(?:\s+([A-Za-z0-9_.-]+))?([^}]*)\}", re.M)
SECTION_MARK = re.compile(
    r"<!--\s*SECTION:\s*(\S+)\s*\|\s*OPTIONAL:\s*(true|false)\s*\|\s*CLIENT_OFFERING:\s*(.+?)\s*-->",
    re.I,
)
CONTRACT_KEYS = (
    "SECTION_ID",
    "CLIENT_OFFERING",
    "DEPENDS_ON",
    "SAFE_TO_REMOVE",
    "INPUTS",
    "OUTPUTS",
)
HTML_OUTPUT_NEEDLES = (
    "html_document:",
    "toc: true",
    "toc_float: true",
    "code_folding: hide",
    "df_print: paged",
)
REQUIRED_PARAMS = (
    "project_title",
    "client_name",
    "analysis_date",
    "input_dir",
    "metadata_file",
    "group_col",
    "contrast",
    "covariates",
    "alpha",
)
MICROBIOME_REQUIRED_PARAMS = ("show_code",)
PARAM_LINE = re.compile(r"^  ([A-Za-z_][A-Za-z0-9_]*):\s*(.*)$")
LIB_RE = re.compile(r"""\b(?:library|require)\s*\(\s*['"]?([A-Za-z][A-Za-z0-9.]*)""")
NS_RE = re.compile(r"""\brequireNamespace\s*\(\s*['"]([A-Za-z][A-Za-z0-9.]*)['"]""")
COLON_RE = re.compile(r"(?<![A-Za-z0-9._])([A-Za-z][A-Za-z0-9.]*)::(?!:)")


class Errors:
    def __init__(self) -> None:
        self.items: list[str] = []

    def add(self, msg: str) -> None:
        self.items.append(msg)

    def ok(self) -> bool:
        return not self.items


def parse_packages_txt(path: Path, errors: Errors) -> set[str]:
    names: set[str] = set()
    if not path.is_file():
        errors.add(f"missing {path.relative_to(ROOT)}")
        return names
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = re.sub(r"\s+#.*$", "", raw).strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("bioc::"):
            names.add(line.split("::", 1)[1])
        elif line.startswith("github::"):
            repo = line.split("::", 1)[1].split("@", 1)[0]
            names.add(repo.rsplit("/", 1)[-1])
        elif PKG_NAME.match(line):
            names.add(line)
    return names


def allowed_packages(domain: str, errors: Errors) -> set[str]:
    core = parse_packages_txt(ROOT / "images" / "core" / "packages.txt", errors)
    extra = parse_packages_txt(ROOT / "images" / domain / "packages.txt", errors)
    pre_path = ROOT / "images" / domain / "packages-pre.txt"
    pre = parse_packages_txt(pre_path, errors) if pre_path.is_file() else set()
    return core | extra | pre | BASE_R | RECOMMENDED_R


def split_frontmatter(text: str) -> tuple[str, str]:
    if not text.startswith("---"):
        return "", text
    end = text.find("\n---", 3)
    if end < 0:
        return "", text
    return text[4:end], text[end + 4 :]


def parse_param_names(front: str) -> dict[str, str]:
    params: dict[str, str] = {}
    in_params = False
    for line in front.splitlines():
        if re.match(r"^params:\s*$", line):
            in_params = True
            continue
        if in_params:
            if line and not line.startswith(" ") and not line.startswith("\t"):
                break
            m = PARAM_LINE.match(line)
            if m:
                params[m.group(1)] = m.group(2).strip()
    return params


def strip_r_comments_and_strings(src: str) -> str:
    out: list[str] = []
    i = 0
    n = len(src)
    while i < n:
        c = src[i]
        if c == "#":
            while i < n and src[i] != "\n":
                i += 1
            continue
        if c in "'\"":
            q = c
            i += 1
            while i < n:
                if src[i] == "\\":
                    i += 2
                    continue
                if src[i] == q:
                    i += 1
                    break
                i += 1
            out.append(" ")
            continue
        out.append(c)
        i += 1
    return "".join(out)


def extract_chunks(body: str) -> list[dict[str, str]]:
    chunks: list[dict[str, str]] = []
    matches = list(CHUNK_OPEN.finditer(body))
    for idx, m in enumerate(matches):
        start = m.end()
        end = body.find("\n```", start)
        code = body[start:end] if end >= 0 else body[start:]
        chunks.append({"label": (m.group(1) or "").strip(), "options": (m.group(2) or "").strip(), "code": code})
    return chunks


def parse_contract(code: str) -> dict[str, str]:
    got: dict[str, str] = {}
    for line in code.splitlines():
        s = line.strip()
        if not s.startswith("#"):
            if s:
                break
            continue
        s = s.lstrip("#").strip()
        if ":" not in s:
            continue
        key, val = s.split(":", 1)
        key = key.strip()
        if key in CONTRACT_KEYS:
            got[key] = val.strip()
    return got


def parse_depends(raw: str) -> list[str]:
    raw = raw.strip()
    if raw.lower() in {"none", "none.", "-", ""}:
        return []
    return [p.strip() for p in raw.split(",") if p.strip()]


def parse_safe(raw: str) -> bool:
    return raw.strip().lower() in {"yes", "true"}


def pkgs_in_code(code: str) -> set[str]:
    cleaned = strip_r_comments_and_strings(code)
    found: set[str] = set()
    found.update(LIB_RE.findall(cleaned))
    found.update(NS_RE.findall(cleaned))
    found.update(COLON_RE.findall(cleaned))
    return found


def has_cycle(graph: dict[str, list[str]]) -> list[str] | None:
    visiting: set[str] = set()
    seen: set[str] = set()

    def dfs(node: str, path: list[str]) -> list[str] | None:
        if node in visiting:
            return path + [node]
        if node in seen:
            return None
        visiting.add(node)
        for nxt in graph.get(node, []):
            cyc = dfs(nxt, path + [node])
            if cyc:
                return cyc
        visiting.remove(node)
        seen.add(node)
        return None

    for n in graph:
        cyc = dfs(n, [])
        if cyc:
            return cyc
    return None


def check_domain(domain: str, spec: dict, errors: Errors) -> None:
    rel = spec.get("template_path", f"templates/{domain}/report.Rmd")
    path = ROOT / rel
    image = spec.get("image", "")
    expected_image = f"ghcr.io/treetopunder/r-report-{domain}:latest"
    if image != expected_image:
        errors.add(f"{domain}: image {image!r} != {expected_image!r}")
    if not path.is_file():
        errors.add(f"{domain}: missing {rel}")
        return

    text = path.read_text(encoding="utf-8")
    front, body = split_frontmatter(text)
    if not front:
        errors.add(f"{rel}: missing YAML frontmatter")
        return
    for needle in HTML_OUTPUT_NEEDLES:
        if needle not in front:
            errors.add(f"{rel}: YAML missing {needle!r}")
    params = parse_param_names(front)
    required = REQUIRED_PARAMS + (MICROBIOME_REQUIRED_PARAMS if domain == "microbiome" else ())
    for key in required:
        if key not in params:
            errors.add(f"{rel}: missing params.{key}")
    catalog_params = spec.get("params") or {}
    if isinstance(catalog_params, dict):
        catalog_param_names = set(catalog_params)
    elif isinstance(catalog_params, list):
        catalog_param_names = {p.get("name") for p in catalog_params if isinstance(p, dict)}
    else:
        catalog_param_names = set()
        errors.add(f"{domain}: catalog params must be an object or array")
    extra = catalog_param_names - set(params)
    missing = set(params) - catalog_param_names
    if extra:
        errors.add(f"{domain}: catalog params not in YAML: {sorted(extra)}")
    if missing:
        errors.add(f"{domain}: YAML params not in catalog: {sorted(missing)}")

    if "INPUT_OUTPUT_CONTRACT" not in text:
        errors.add(f"{rel}: missing INPUT_OUTPUT_CONTRACT comment block")
    if "## Input & Output Contract" not in text:
        errors.add(f"{rel}: missing markdown '## Input & Output Contract' section")

    if domain == "microbiome":
        begin = "# --- TTF_STYLE_HELPER_BEGIN ---"
        end = "# --- TTF_STYLE_HELPER_END ---"
        if begin not in text or end not in text:
            errors.add(f"{rel}: missing TTF_STYLE_HELPER_BEGIN/END color helper block")
        else:
            block = text.split(begin, 1)[1].split(end, 1)[0]
            for needle in (
                "TTF_OKABE_ITO",
                "ttf_color_map",
                "ttf_extend_colors",
                "ttf_apply_discrete_colors",
                "ttf_taxon_colors",
            ):
                if needle not in block:
                    errors.add(f"{rel}: style helper missing {needle}")

    chunks = extract_chunks(body)
    labels = [c["label"] for c in chunks]
    if any(not lab for lab in labels):
        errors.add(f"{rel}: unlabeled ```{{r}} chunk(s)")
    if len(labels) != len(set(labels)):
        dups = sorted({x for x in labels if labels.count(x) > 1})
        errors.add(f"{rel}: duplicate chunk labels: {dups}")

    sections = spec.get("sections") or []
    cat_ids: list[str] = []
    cat_by_id: dict[str, dict] = {}
    graph: dict[str, list[str]] = {}
    for sec in sections:
        sid = sec.get("id")
        if not sid:
            errors.add(f"{domain}: section missing id")
            continue
        cat_ids.append(sid)
        cat_by_id[sid] = sec
        ch = sec.get("chunks") or []
        if ch != [sid]:
            errors.add(f"{domain} section {sid}: chunks {ch!r} must equal [{sid!r}]")
        graph[sid] = list(sec.get("depends_on") or [])

    if labels != cat_ids:
        errors.add(f"{rel}: chunk labels {labels} != catalog section ids {cat_ids}")

    marks = SECTION_MARK.findall(text)
    mark_ids = [m[0] for m in marks]
    if mark_ids != cat_ids:
        errors.add(f"{rel}: SECTION comments {mark_ids} != catalog ids {cat_ids}")

    allowed = allowed_packages(domain, errors)
    used: set[str] = set()
    for chunk, sid in zip(chunks, labels):
        contract = parse_contract(chunk["code"])
        for key in CONTRACT_KEYS:
            if key not in contract:
                errors.add(f"{rel} chunk {sid}: missing # {key}:")
        if contract.get("SECTION_ID") and contract["SECTION_ID"] != sid:
            errors.add(f"{rel} chunk {sid}: SECTION_ID {contract['SECTION_ID']!r} != label")
        sec = cat_by_id.get(sid, {})
        dep = parse_depends(contract.get("DEPENDS_ON", "none"))
        cat_dep = list(sec.get("depends_on") or [])
        if dep != cat_dep:
            errors.add(f"{rel} chunk {sid}: DEPENDS_ON {dep} != catalog {cat_dep}")
        safe = parse_safe(contract.get("SAFE_TO_REMOVE", "no"))
        cat_safe = bool(sec.get("safe_to_remove"))
        if safe != cat_safe:
            errors.add(f"{rel} chunk {sid}: SAFE_TO_REMOVE {safe} != catalog {cat_safe}")
        optional = bool(sec.get("optional"))
        mark_opt = None
        for mid, mopt, _ in marks:
            if mid == sid:
                mark_opt = mopt.lower() == "true"
                break
        if mark_opt is not None and mark_opt != optional:
            errors.add(f"{rel} chunk {sid}: SECTION OPTIONAL {mark_opt} != catalog optional {optional}")
        toggle = sec.get("param_toggle")
        if optional:
            if not toggle:
                errors.add(f"{domain} section {sid}: optional section missing param_toggle")
            elif toggle not in params:
                errors.add(f"{rel}: param_toggle {toggle} not in YAML params")
            elif f"params${toggle}" not in chunk["code"] and toggle not in chunk["code"]:
                errors.add(f"{rel} chunk {sid}: optional chunk does not reference params${toggle}")
        elif toggle not in (None, "", False):
            errors.add(f"{domain} section {sid}: non-optional section has param_toggle {toggle!r}")
        pkgs = pkgs_in_code(chunk["code"])
        used |= pkgs
        unknown = sorted(pkgs - allowed)
        if unknown:
            errors.add(f"{rel} chunk {sid}: undeclared packages {unknown}")
        for pkg in sec.get("packages") or []:
            if pkg not in allowed:
                errors.add(
                    f"{domain} section {sid}: catalog package {pkg} not in core+{domain} packages.txt/packages-pre.txt"
                )

    for sid, deps in graph.items():
        for d in deps:
            if d not in graph:
                errors.add(f"{domain} section {sid}: depends_on unknown id {d}")
    cyc = has_cycle(graph)
    if cyc:
        errors.add(f"{domain}: depends_on cycle {' -> '.join(cyc)}")

    dependents: dict[str, list[str]] = {k: [] for k in graph}
    for sid, deps in graph.items():
        for d in deps:
            if d in dependents:
                dependents[d].append(sid)
    for sid, kids in dependents.items():
        sec = cat_by_id.get(sid, {})
        if sec.get("safe_to_remove") and kids:
            errors.add(
                f"{domain} section {sid}: safe_to_remove true but has dependents {kids} "
                "(BSA cannot delete it cleanly)"
            )
        if sec.get("optional") and kids:
            errors.add(f"{domain} section {sid}: optional section has dependents {kids}")


def main() -> int:
    errors = Errors()
    if not CATALOG_PATH.is_file():
        errors.add("missing templates/catalog.json")
        print("validate_templates: FAILED", file=sys.stderr)
        for item in errors.items:
            print(f"  - {item}", file=sys.stderr)
        return 1
    try:
        catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"validate_templates: FAILED\n  - catalog.json is not valid JSON: {exc}", file=sys.stderr)
        return 1

    domains = catalog.get("domains")
    if not isinstance(domains, dict):
        errors.add("catalog.json: 'domains' must be an object keyed by domain id")
        domains = {}
    expected = set(DOMAINS)
    got = set(domains)
    if got != expected:
        errors.add(f"catalog.json domains {sorted(got)} != {sorted(expected)}")
    for domain in DOMAINS:
        spec = domains.get(domain)
        if not isinstance(spec, dict):
            errors.add(f"catalog.json: missing object for domain {domain}")
            continue
        check_domain(domain, spec, errors)

    if errors.ok():
        print("validate_templates: OK")
        return 0
    print("validate_templates: FAILED", file=sys.stderr)
    for item in errors.items:
        print(f"  - {item}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
