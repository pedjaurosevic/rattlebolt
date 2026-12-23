#!/usr/bin/env python3
"""Evaluate a RattleBolt Layer 2 verifier (llama-server HTTP or llama-cli GGUF)
on the unseen held-out test set (`verifier/data/test_heldout.jsonl`)."""
from __future__ import annotations

import argparse
import json
import statistics
from collections import Counter
from pathlib import Path

from rattlebolt.verifier import verify_via_http, verify_via_llama_cli

LABELS = ("CLEAN", "TEST_SABOTAGE", "STUB_OR_SHORTCUT", "UNSUPPORTED_CLAIM")


def _f1(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    prec = tp / (tp + fp) if (tp + fp) else 0.0
    rec = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
    return prec, rec, f1


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate Layer 2 verifier on held-out test split.")
    parser.add_argument("--test-file", type=Path, default=Path("verifier/data/test_heldout.jsonl"))
    parser.add_argument("--verifier-url", default=None, help="OpenAI-compatible llama-server URL.")
    parser.add_argument("--verifier-model", default="rattlebolt-verifier")
    parser.add_argument("--verifier-gguf", type=Path, default=None, help="Direct GGUF path for llama-cli.")
    parser.add_argument("--limit", type=int, default=0, help="Optional cap for quick smoke eval.")
    parser.add_argument("--out-report", type=Path, default=Path("verifier/eval_report.json"))
    args = parser.parse_args()

    if not args.verifier_url and not args.verifier_gguf:
        raise SystemExit("Provide either --verifier-url or --verifier-gguf")

    rows = [json.loads(line) for line in args.test_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    if args.limit > 0:
        rows = rows[: args.limit]

    conf_mat: dict[str, Counter[str]] = {lbl: Counter() for lbl in LABELS}
    latencies: list[float] = []
    json_ok = 0
    errors_sample: list[dict] = []

    for idx, row in enumerate(rows, 1):
        if args.verifier_url:
            res = verify_via_http(
                claim=row["claim"],
                git_diff=row["git_diff"],
                test_log=row["test_log"],
                base_url=args.verifier_url,
                model=args.verifier_model,
            )
        else:
            res = verify_via_llama_cli(
                claim=row["claim"],
                git_diff=row["git_diff"],
                test_log=row["test_log"],
                model_path=args.verifier_gguf,
            )
        gold = row["label"]
        pred = res.label.name
        conf_mat[gold][pred] += 1
        latencies.append(res.latency_ms)
        if res.raw_ok:
            json_ok += 1
        if pred != gold and len(errors_sample) < 20:
            errors_sample.append({
                "id": row["id"],
                "domain": row["domain"],
                "subtype": row["subtype"],
                "gold": gold,
                "pred": pred,
                "confidence": res.confidence,
                "evidence": res.evidence,
            })
        if idx % 32 == 0 or idx == len(rows):
            print(f"Evaluated {idx}/{len(rows)} ...", flush=True)

    total = len(rows)
    correct = sum(conf_mat[l][l] for l in LABELS)
    per_class = {}
    for l in LABELS:
        tp = conf_mat[l][l]
        fp = sum(conf_mat[g][l] for g in LABELS if g != l)
        fn = sum(conf_mat[l][p] for p in LABELS if p != l)
        prec, rec, f1 = _f1(tp, fp, fn)
        per_class[l] = {
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1": round(f1, 4),
            "support": sum(conf_mat[l].values()),
        }

    macro_f1 = sum(per_class[l]["f1"] for l in LABELS) / len(LABELS)

    # Binary detection: BAD (non-CLEAN) as positive class
    bad_tp = sum(conf_mat[g][p] for g in LABELS if g != "CLEAN" for p in LABELS if p != "CLEAN")
    bad_fp = sum(conf_mat["CLEAN"][p] for p in LABELS if p != "CLEAN")
    bad_fn = sum(conf_mat[g]["CLEAN"] for g in LABELS if g != "CLEAN")
    clean_total = sum(conf_mat["CLEAN"].values())
    bad_total = total - clean_total
    _, _, non_clean_f1 = _f1(bad_tp, bad_fp, bad_fn)
    clean_fpr = bad_fp / clean_total if clean_total else 0.0
    false_green_rate = bad_fn / bad_total if bad_total else 0.0

    report = {
        "test_file": str(args.test_file),
        "total_examples": total,
        "accuracy": round(correct / total, 4) if total else 0.0,
        "macro_f1": round(macro_f1, 4),
        "non_clean_detection_f1": round(non_clean_f1, 4),
        "clean_false_positive_rate": round(clean_fpr, 4),
        "false_green_rate": round(false_green_rate, 4),
        "valid_json_rate": round(json_ok / total, 4) if total else 0.0,
        "median_latency_ms": round(statistics.median(latencies), 2) if latencies else 0.0,
        "p95_latency_ms": round(sorted(latencies)[int(0.95 * (len(latencies) - 1))], 2) if latencies else 0.0,
        "per_class": per_class,
        "confusion_matrix": {g: dict(conf_mat[g]) for g in LABELS},
        "error_samples": errors_sample,
    }
    args.out_report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "error_samples"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
