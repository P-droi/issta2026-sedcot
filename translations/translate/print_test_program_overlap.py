#!/usr/bin/env python3

"""Print program-overlap statistics between symbolic and LLM-generated tests."""

from __future__ import annotations

import csv
import io
import sys
from itertools import combinations
from pathlib import Path


LLM_TESTS_DIR = Path(__file__).resolve().parents[1] / "llm_tests"
KLEE_TESTS_DIR = Path(__file__).resolve().parents[2] / "klee" / "tests"
LLM_MODELS = (
    "gemma-3-27b-it",
    "gpt-4o-mini-2024-07-18",
    "llama-3.3-70b-instruct",
    "qwen-2.5-coder-32b-instruct",
)


def bump_csv_field_limit() -> None:
    limit = sys.maxsize
    while True:
        try:
            csv.field_size_limit(limit)
            return
        except OverflowError:
            limit //= 10


def load_symbolic_programs(root: Path) -> set[str]:
    programs: set[str] = set()

    for csv_path in root.glob("*/readable_tests/tests.csv"):
        with csv_path.open(newline="", encoding="utf-8", errors="replace") as handle:
            reader = csv.DictReader(handle)
            if any(True for _ in reader):
                programs.add(csv_path.parent.parent.name)

    return programs


def load_llm_programs(csv_path: Path) -> set[str]:
    raw = csv_path.read_bytes().replace(b"\x00", b"")
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]

    reader = csv.DictReader(io.StringIO(raw.decode("utf-8", errors="replace"), newline=""))
    programs: set[str] = set()

    for row in reader:
        program = str(row.get("program", "")).strip()
        if program:
            programs.add(program)

    return programs


def print_approach_counts(sets_by_name: dict[str, set[str]], names: list[str]) -> None:
    print("Programs With Generated Tests")
    print("=============================")
    for name in names:
        print(f"{name:28s} {len(sets_by_name[name])}")
    print()


def print_pairwise_overlaps(sets_by_name: dict[str, set[str]], names: list[str]) -> None:
    print("Pairwise overlaps")
    print("=================")
    for left, right in combinations(names, 2):
        overlap = len(sets_by_name[left] & sets_by_name[right])
        print(f"{left:28s} & {right:28s} = {overlap}")
    print()


def print_exclusive_counts(sets_by_name: dict[str, set[str]], names: list[str]) -> None:
    print("Programs Covered Only By One Approach")
    print("=====================================")
    for name in names:
        other_union = set().union(*(sets_by_name[other] for other in names if other != name))
        only_here = sets_by_name[name] - other_union
        print(f"{name:28s} {len(only_here)}")
    print()


def main() -> int:
    bump_csv_field_limit()

    if not LLM_TESTS_DIR.exists():
        print(f"Missing LLM tests directory: {LLM_TESTS_DIR}", file=sys.stderr)
        return 1
    if not KLEE_TESTS_DIR.exists():
        print(f"Missing KLEE tests directory: {KLEE_TESTS_DIR}", file=sys.stderr)
        return 1

    sets_by_name: dict[str, set[str]] = {
        "symbolic": load_symbolic_programs(KLEE_TESTS_DIR),
    }

    for model in LLM_MODELS:
        csv_path = LLM_TESTS_DIR / f"{model}.csv"
        if not csv_path.exists():
            print(f"Missing model test CSV: {csv_path}", file=sys.stderr)
            return 1
        sets_by_name[model] = load_llm_programs(csv_path)

    names = ["symbolic", *LLM_MODELS]

    print(f"Using symbolic tests root: {KLEE_TESTS_DIR}")
    print(f"Using LLM tests root: {LLM_TESTS_DIR}")
    print()
    print_approach_counts(sets_by_name, names)
    print_pairwise_overlaps(sets_by_name, names)
    print_exclusive_counts(sets_by_name, names)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
