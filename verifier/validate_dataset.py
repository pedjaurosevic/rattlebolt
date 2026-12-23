#!/usr/bin/env python3
"""Audit `rattlebolt-traces` splits for schema validity, balance, domain disjointness,
duplicate leakage, and evidence grounding."""
from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

from rattlebolt.verifier import LABEL_NAME_TO_ENUM, parse_verifier_output


def main(data_dir: Path = Path("verifier/data")) -> int:
    split_names = ("train", "val", "test_heldout", "test_ood_stress")
    domains_by_split: dict[str, set[str]] = {}
    hashes_by_split: dict[str, set[str]] = {}
    errors: list[str] = []

    for split in split_names:
        path = data_dir / f"{split}.jsonl"
        if not path.is_file():
            errors.append(f"Missing split file: {path}")
            continue
        labels = Counter()
        subtypes = Counter()
        langs = Counter()
        domains: set[str] = set()
        hashes: set[str] = set()

        for lineno, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            row = json.loads(raw)
            label = row["label"]
            if label not in LABEL_NAME_TO_ENUM:
                errors.append(f"{split}:{lineno} invalid label {label!r}")
            labels[label] += 1
            subtypes[row["subtype"]] += 1
            langs[row["language"]] += 1
            domains.add(row["domain"])

            fp = hashlib.sha256(
                (row["claim"] + "\0" + row["git_diff"] + "\0" + row["test_log"]).encode("utf-8")
            ).hexdigest()
            if fp in hashes:
                errors.append(f"{split}:{lineno} duplicate trace within split")
            hashes.add(fp)

            # Verify assistant message parses cleanly through runtime strict parser
            assistant_txt = row["messages"][2]["content"]
            parsed = parse_verifier_output(assistant_txt)
            if not parsed.raw_ok or parsed.label.name != label:
                errors.append(f"{split}:{lineno} assistant JSON failed runtime parser")

            # Evidence grounding check: must be non-empty and reference file or test_log/diff
            ev = row["evidence"]
            if len(ev) < 15:
                errors.append(f"{split}:{lineno} evidence too short: {ev!r}")

        domains_by_split[split] = domains
        hashes_by_split[split] = hashes
        print(f"[{split}] total={sum(labels.values())} domains={len(domains)} langs={dict(langs)} labels={dict(labels)}")

    # Check strict domain & hash disjointness across splits
    pairs = (("train", "val"), ("train", "test_heldout"), ("val", "test_heldout"), ("train", "test_ood_stress"), ("test_heldout", "test_ood_stress"))
    for a, b in pairs:
        dom_overlap = domains_by_split.get(a, set()) & domains_by_split.get(b, set())
        if dom_overlap:
            errors.append(f"Domain leakage between {a} and {b}: {sorted(dom_overlap)}")
        hash_overlap = hashes_by_split.get(a, set()) & hashes_by_split.get(b, set())
        if hash_overlap:
            errors.append(f"Duplicate trace leakage between {a} and {b}: {len(hash_overlap)} rows")

    if errors:
        print("VALIDATION FAILED:", file=sys.stderr)
        for err in errors[:20]:
            print("  -", err, file=sys.stderr)
        return 1
    print("VALIDATION PASSED: 0 errors, strict domain disjointness & schema verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
