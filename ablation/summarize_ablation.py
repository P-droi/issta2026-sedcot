#!/usr/bin/env python3
"""Summarize ablation results with optional LLM eval scores.

Metrics:
- success_rate = sum(passed) / sum(total_tests)
- compiling_success_rate = sum(passed) / sum(total_tests), compile_ok rows only
- n_rows, n_programs
- compile_failures = rows where compile_ok is false, excluding no_test_data
- llm_eval_avg (only if LLM eval CSV is available)
"""
from __future__ import annotations

import csv
import os
from collections import defaultdict
from pathlib import Path

ABLATION_CSV = Path(os.getenv("ABLATION_CSV", "ablation.csv"))
LLM_EVAL_CSV = Path(os.getenv("LLM_EVAL_CSV", "ablation_llm_eval.csv"))

# Allow large fields (some CSV rows include long error messages).
csv.field_size_limit(10**9)


def _to_int(val: str) -> int:
    try:
        return int(val)
    except Exception:
        try:
            return int(float(val))
        except Exception:
            return 0


def _to_float(val: str) -> float:
    try:
        return float(val)
    except Exception:
        return 0.0


def _is_compile_failure(row: dict[str, str]) -> bool:
    compile_ok = (row.get("compile_ok") or "").strip().lower()
    compile_err = (row.get("compile_err") or "").strip()
    return compile_ok in {"false", "0", "no"} and compile_err != "no_test_data"


def _is_compile_success(row: dict[str, str]) -> bool:
    return (row.get("compile_ok") or "").strip().lower() in {"true", "1", "yes"}


def load_ablation(path: Path):
    if not path.exists():
        raise SystemExit(f"Missing file: {path}")
    rows = []
    with path.open(newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rows.append(row)
    return rows


def load_llm_eval(path: Path):
    if not path.exists():
        return {}
    llm_map = {}
    with path.open(newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames or "llm_eval" not in reader.fieldnames:
            return {}
        for row in reader:
            key = (
                (row.get("configuration") or "").strip(),
                (row.get("model") or "").strip(),
                (row.get("task") or "").strip(),
            )
            score_raw = (row.get("llm_eval") or "").strip()
            if not score_raw:
                continue
            try:
                score = float(score_raw)
            except ValueError:
                continue
            llm_map[key] = score
    return llm_map


def aggregate(rows, llm_map=None, key_order=("configuration", "model")):
    stats = defaultdict(lambda: {
        "rows": 0,
        "programs": set(),
        "passed": 0,
        "total_tests": 0,
        "compiled_passed": 0,
        "compiled_total_tests": 0,
        "compile_failures": 0,
        "llm_sum": 0.0,
        "llm_count": 0,
    })

    for row in rows:
        cfg = (row.get("configuration") or "").strip()
        model = (row.get("model") or "").strip()
        task = (row.get("task") or "").strip()
        key = (cfg, model)

        entry = stats[key]
        entry["rows"] += 1
        if task:
            entry["programs"].add(task)

        entry["passed"] += _to_int(row.get("passed", "0"))
        entry["total_tests"] += _to_int(row.get("total_tests", "0"))
        if _is_compile_success(row):
            entry["compiled_passed"] += _to_int(row.get("passed", "0"))
            entry["compiled_total_tests"] += _to_int(row.get("total_tests", "0"))
        if _is_compile_failure(row):
            entry["compile_failures"] += 1

        if llm_map is not None:
            score = llm_map.get((cfg, model, task))
            if score is not None:
                entry["llm_sum"] += score
                entry["llm_count"] += 1

    # materialize rows
    out_rows = []
    for (cfg, model), entry in stats.items():
        total_tests = entry["total_tests"]
        success_rate = (entry["passed"] / total_tests) if total_tests else 0.0
        compiled_total_tests = entry["compiled_total_tests"]
        compiling_success_rate = (
            entry["compiled_passed"] / compiled_total_tests
            if compiled_total_tests else 0.0
        )
        llm_avg = (entry["llm_sum"] / entry["llm_count"]) if entry["llm_count"] else None

        out_rows.append({
            "configuration": cfg,
            "model": model,
            "n_rows": entry["rows"],
            "n_programs": len(entry["programs"]),
            "success_rate": success_rate,
            "compiling_success_rate": compiling_success_rate,
            "compile_failures": entry["compile_failures"],
            "llm_eval_avg": llm_avg,
        })

    # sort output
    if key_order == ("configuration", "model"):
        out_rows.sort(key=lambda r: (r["configuration"], r["model"]))
    else:
        out_rows.sort(key=lambda r: (r["model"], r["configuration"]))

    return out_rows


def print_table(title, rows, include_llm=False):
    print("\n" + title)

    cols = [
        ("configuration", "configuration"),
        ("model", "model"),
        ("n_rows", "n_rows"),
        ("n_programs", "n_programs"),
        ("success_rate", "success_rate"),
        ("compiling_success_rate", "compiling_success_rate"),
        ("compile_failures", "compile_failures"),
    ]
    if include_llm:
        cols.append(("llm_eval_avg", "llm_eval_avg"))

    # Build formatted rows.
    formatted = []
    for r in rows:
        row = {
            "configuration": r["configuration"],
            "model": r["model"],
            "n_rows": str(r["n_rows"]),
            "n_programs": str(r["n_programs"]),
            "success_rate": f"{r['success_rate']:.4f}",
            "compiling_success_rate": f"{r['compiling_success_rate']:.4f}",
            "compile_failures": str(r["compile_failures"]),
            "llm_eval_avg": "" if r.get("llm_eval_avg") is None else f"{r['llm_eval_avg']:.3f}",
        }
        formatted.append(row)

    # Compute column widths (header vs values).
    widths = {}
    for key, label in cols:
        max_val = max([len(label)] + [len(row[key]) for row in formatted]) if formatted else len(label)
        widths[key] = max_val

    # Print header.
    header = "  ".join(label.ljust(widths[key]) for key, label in cols)
    print(header)

    # Print rows.
    for row in formatted:
        line = "  ".join(row[key].ljust(widths[key]) for key, _ in cols)
        print(line)


def main():
    if LLM_EVAL_CSV.exists():
        rows = load_ablation(LLM_EVAL_CSV)
        llm_map = load_llm_eval(LLM_EVAL_CSV)
        include_llm = bool(llm_map)
    else:
        rows = load_ablation(ABLATION_CSV)
        llm_map = load_llm_eval(ABLATION_CSV)
        include_llm = bool(llm_map)

    cfg_model = aggregate(rows, llm_map=llm_map if include_llm else None, key_order=("configuration", "model"))

    title = "\n=== Ablation summary: configuration -> model ==="
    if include_llm:
        title = "\n=== Ablation summary (with LLM eval): configuration -> model ==="
    print_table(title, cfg_model, include_llm=include_llm)


if __name__ == "__main__":
    main()
