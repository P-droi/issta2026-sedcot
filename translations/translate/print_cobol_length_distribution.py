#!/usr/bin/env python3

"""Print a line-count distribution for COBOL snippets."""

from __future__ import annotations

import argparse
import math
from collections import Counter
from pathlib import Path
from statistics import mean, median


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Print a code-length distribution for COBOL snippets."
    )
    parser.add_argument(
        "root",
        nargs="?",
        default=str(Path(__file__).resolve().parents[1] / "cobol"),
        help="Directory containing COBOL snippets (default: translations/cobol).",
    )
    parser.add_argument(
        "--bucket-size",
        type=int,
        default=10,
        help="Histogram bucket size in LOC (default: 10).",
    )
    return parser.parse_args()


def is_full_line_comment(line: str) -> bool:
    stripped = line.lstrip()
    if not stripped:
        return False
    if stripped.startswith("*>"):
        return True
    if len(line) >= 7 and line[6] in ("*", "/"):
        return True
    return False


def strip_inline_comment(line: str) -> str:
    marker = line.find("*>")
    if marker == -1:
        return line
    return line[:marker]


def count_code_lines(path: Path) -> int:
    count = 0
    text = path.read_text(encoding="utf-8", errors="replace")
    for raw_line in text.splitlines():
        if is_full_line_comment(raw_line):
            continue
        code = strip_inline_comment(raw_line).strip()
        if code:
            count += 1
    return count


def percentile(sorted_values: list[int], p: float) -> float:
    if not sorted_values:
        return math.nan
    if len(sorted_values) == 1:
        return float(sorted_values[0])
    rank = (len(sorted_values) - 1) * p
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return float(sorted_values[low])
    weight = rank - low
    return sorted_values[low] * (1 - weight) + sorted_values[high] * weight


def print_summary(lengths: list[int]) -> None:
    sorted_lengths = sorted(lengths)
    print("Summary")
    print("metric               value")
    print(f"files                {len(sorted_lengths)}")
    print(f"min_loc              {sorted_lengths[0]}")
    print(f"p25_loc              {percentile(sorted_lengths, 0.25):.1f}")
    print(f"median_loc           {median(sorted_lengths):.1f}")
    print(f"mean_loc             {mean(sorted_lengths):.2f}")
    print(f"p75_loc              {percentile(sorted_lengths, 0.75):.1f}")
    print(f"max_loc              {sorted_lengths[-1]}")


def print_histogram(lengths: list[int], bucket_size: int) -> None:
    buckets = Counter()
    for loc in lengths:
        start = (loc // bucket_size) * bucket_size
        end = start + bucket_size - 1
        buckets[(start, end)] += 1

    print("\nDistribution")
    print("loc_range            files")
    for start, end in sorted(buckets):
        print(f"{start:4d}-{end:<4d}            {buckets[(start, end)]}")


def print_top_files(file_lengths: list[tuple[Path, int]], limit: int = 10) -> None:
    print("\nLongest Files")
    print("loc    file")
    for path, loc in sorted(file_lengths, key=lambda item: (-item[1], item[0].name))[:limit]:
        print(f"{loc:4d}   {path.name}")


def main() -> None:
    args = parse_args()
    root = Path(args.root).resolve()
    if args.bucket_size <= 0:
        raise SystemExit("--bucket-size must be > 0")
    if not root.is_dir():
        raise SystemExit(f"Directory not found: {root}")

    cobol_files = {
        path.resolve()
        for pattern in ("*.cob", "*.cbl", "*.COB", "*.CBL")
        for path in root.glob(pattern)
    }

    file_lengths: list[tuple[Path, int]] = []
    for path in sorted(cobol_files):
        file_lengths.append((path, count_code_lines(path)))

    if not file_lengths:
        raise SystemExit(f"No COBOL files found in {root}")

    lengths = [loc for _, loc in file_lengths]

    print(f"Directory: {root}")
    print("Counting rule: non-empty lines after removing full-line comments and inline '*>' comments.")
    print_summary(lengths)
    print_histogram(lengths, args.bucket_size)
    print_top_files(file_lengths)


if __name__ == "__main__":
    main()
