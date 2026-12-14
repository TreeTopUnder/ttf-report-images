#!/usr/bin/env python3
"""Synthetic 16S-like tables for the microbiome report template (no client data)."""
from __future__ import annotations

import csv
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent
N_TAXA = 40
N_BIO = 24
N_NEG = 2
SEED = 1


def lcg(n: int) -> list[float]:
    x = SEED
    out = []
    for _ in range(n):
        x = (1103515245 * x + 12345) % (2**31)
        out.append(x / 2**31)
    return out


def poisson(lam: float, u: float) -> int:
    # Knuth for small lambda, else rounded normal-ish
    if lam <= 30:
        L = math.exp(-lam)
        k = 0
        p = 1.0
        # use a stream of uniforms from u by hashing
        x = int(u * 2**31) or 1
        while p > L:
            k += 1
            x = (1103515245 * x + 12345) % (2**31)
            p *= x / 2**31
        return max(0, k - 1)
    z = math.sqrt(-2 * math.log(max(u, 1e-12))) * math.cos(2 * math.pi * ((u * 97) % 1))
    return max(0, int(round(lam + math.sqrt(lam) * z)))


def taxon_ids() -> list[str]:
    return [f"ASV_{i:03d}" for i in range(1, N_TAXA + 1)]


def sample_ids() -> tuple[list[str], list[str]]:
    bio = [f"S{i:02d}" for i in range(1, N_BIO + 1)]
    neg = [f"NEG_{i}" for i in range(1, N_NEG + 1)]
    return bio, neg


def taxonomy_rows(tids: list[str]) -> list[dict[str, str]]:
    genera = [
        "Bacteroides", "Faecalibacterium", "Prevotella", "Akkermansia", "Roseburia",
        "Blautia", "Bifidobacterium", "Lactobacillus", "Escherichia", "Streptococcus",
        "Clostridium", "Ruminococcus", "Alistipes", "Parabacteroides", "Coprococcus",
        "Dorea", "Oscillospira", "Veillonella", "Fusobacterium", "Enterococcus",
    ]
    rows = []
    for i, tid in enumerate(tids):
        g = genera[i % len(genera)]
        rows.append({
            "taxon_id": tid,
            "Kingdom": "Bacteria",
            "Phylum": "Bacteroidota" if i % 3 == 0 else "Bacillota",
            "Class": "Bacteroidia" if i % 3 == 0 else "Clostridia",
            "Order": "Bacteroidales" if i % 3 == 0 else "Eubacteriales",
            "Family": f"{g}aceae",
            "Genus": g,
            "Species": f"{g} sp{i%5}",
        })
    return rows


def metadata_rows(bio: list[str], neg: list[str]) -> list[dict[str, str]]:
    groups = ["Treatment"] * 10 + ["Control"] * 10 + ["Other"] * 4
    rows = []
    for i, sid in enumerate(bio):
        subj = f"P{(i // 2) + 1:02d}"
        t = "0" if i % 2 == 0 else "1"
        batch = "B1" if i < 12 else "B2"
        rows.append({
            "sample_id": sid,
            "group": groups[i],
            "subject": subj,
            "batch": batch,
            "visit": t,
            "time": str(20 + (i * 7) % 80),
            "event": "1" if i % 3 == 0 else "0",
            "age": str(30 + (i * 3) % 40),
            "is_neg": "no",
            "dna_conc": str(8.0 + (i % 5)),
        })
    for j, sid in enumerate(neg):
        rows.append({
            "sample_id": sid,
            "group": "Control",
            "subject": f"NEG{j+1}",
            "batch": "B1",
            "visit": "0",
            "time": "10",
            "event": "0",
            "age": "40",
            "is_neg": "yes",
            "dna_conc": "0.2",
        })
    return rows


def counts_matrix(tids: list[str], bio: list[str], neg: list[str], rel: bool) -> list[dict[str, str]]:
    n_s = len(bio) + len(neg)
    rnd = lcg(N_TAXA * n_s + 10)
    k = 0
    mat = []
    for ti, tid in enumerate(tids):
        row = {"taxon_id": tid}
        base = 20 + (ti * 7) % 80
        for si, sid in enumerate(bio):
            lam = base
            if ti < 5 and si < 10:  # Treatment enrichment
                lam *= 3
            if ti >= 5 and ti < 8 and 10 <= si < 20:  # Control enrichment
                lam *= 2.5
            row[sid] = str(poisson(lam, rnd[k]))
            k += 1
        for si, sid in enumerate(neg):
            row[sid] = str(poisson(2, rnd[k]))
            k += 1
        mat.append(row)
    if not rel:
        return mat
    samples = bio + neg
    totals = {s: 0.0 for s in samples}
    for row in mat:
        for s in samples:
            totals[s] += float(row[s])
    out = []
    for row in mat:
        r2 = {"taxon_id": row["taxon_id"]}
        for s in samples:
            r2[s] = f"{(float(row[s]) / totals[s]):.8f}" if totals[s] else "0"
        out.append(r2)
    return out


def write_csv(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def balanced_newick(tips: list[str]) -> str:
    def rec(xs: list[str]) -> str:
        if len(xs) == 1:
            return xs[0]
        mid = len(xs) // 2
        return f"({rec(xs[:mid])}:0.1,{rec(xs[mid:])}:0.1)"
    return rec(tips) + ";"


def picrust_rows(bio: list[str], neg: list[str]) -> list[dict[str, str]]:
    samples = bio + neg
    rnd = lcg(20 * len(samples))
    k = 0
    rows = []
    for i in range(1, 16):
        row = {"function": f"K{i:05d}"}
        for s in samples:
            row[s] = str(int(50 + 400 * rnd[k]))
            k += 1
        rows.append(row)
    return rows


def main() -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    (ROOT / "counts").mkdir(exist_ok=True)
    (ROOT / "relab").mkdir(exist_ok=True)
    tids = taxon_ids()
    bio, neg = sample_ids()
    tax = taxonomy_rows(tids)
    meta = metadata_rows(bio, neg)
    counts = counts_matrix(tids, bio, neg, rel=False)
    rel = counts_matrix(tids, bio, neg, rel=True)
    tax_fields = list(tax[0].keys())
    meta_fields = list(meta[0].keys())
    count_fields = ["taxon_id"] + bio + neg
    write_csv(ROOT / "counts" / "taxonomy.csv", tax, tax_fields)
    write_csv(ROOT / "counts" / "metadata.csv", meta, meta_fields)
    write_csv(ROOT / "counts" / "counts.csv", counts, count_fields)
    write_csv(ROOT / "relab" / "taxonomy.csv", tax, tax_fields)
    write_csv(ROOT / "relab" / "metadata.csv", meta, meta_fields)
    write_csv(ROOT / "relab" / "counts.csv", rel, count_fields)
    (ROOT / "counts" / "tree.nwk").write_text(balanced_newick(tids) + "\n")
    (ROOT / "relab" / "tree.nwk").write_text(balanced_newick(tids) + "\n")
    ko_fields = ["function"] + bio + neg
    ko_rows = picrust_rows(bio, neg)
    for sub in ("counts", "relab"):
        with (ROOT / sub / "pred_metagenome_unstrat.tsv").open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=ko_fields, delimiter="\t")
            w.writeheader()
            w.writerows(ko_rows)
    print("wrote fixtures under", ROOT)


if __name__ == "__main__":
    main()
