#!/usr/bin/env python3
"""Print average llm_eval score per model from ablation_llm_eval.csv."""
from __future__ import annotations

import csv
import os
import sys
from collections import defaultdict
from pathlib import Path

CSV_PATH = Path(os.getenv("LLM_EVAL_CSV", "./ablation/ablation_llm_eval.csv"))


def main() -> None:
    if not CSV_PATH.exists():
        print(f"Missing file: {CSV_PATH}", file=sys.stderr)
        sys.exit(1)

    totals = defaultdict(float)
    counts = defaultdict(int)

    with CSV_PATH.open(newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            model = row.get("model", "").strip()
            score_raw = (row.get("llm_eval") or "").strip()
            if not model or not score_raw:
                continue
            try:
                score = float(score_raw)
            except ValueError:
                continue
            totals[model] += score
            counts[model] += 1

    if not totals:
        print("No llm_eval scores found.")
        return

    for model in sorted(totals.keys()):
        avg = totals[model] / counts[model]
        print(f"{model}\t{avg:.3f}\t(n={counts[model]})")


if __name__ == "__main__":
    main()
