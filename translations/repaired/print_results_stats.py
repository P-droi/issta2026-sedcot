#!/usr/bin/env python3
from __future__ import annotations

import csv
import re
import sys
from collections import defaultdict
from pathlib import Path

RESULT_COLUMNS = ("sedcot", "vanilla", "hrjr", "unitrans")
REPAIR_CONFIGS = {
    "sedcot": ("full",),
    "hrjr": ("hrjr",),
    "unitrans": ("unitrans",),
}
PRINT_HEADERS = {
    "sedcot": "SEDCoT",
    "vanilla": "Vanilla LLM",
    "hrjr": "HRJR",
    "unitrans": "UniTrans",
}
LATEX_HEADERS = ("SEDCoT", "Vanilla LLM", "HRJR", "UniTrans")
MODEL_LABELS = {
    "gemma-3-27b-it": "Gemma-3",
    "gpt-4o-mini-2024-07-18": "GPT-4o-mini",
    "llama-3.3-70b-instruct": "Llama-3.3",
    "qwen-2.5-coder-32b-instruct": "Qwen-2.5-coder",
}
STAGE_ORDER = {"compiling": 0, "v1": 1, "v2": 2, "v3": 3}

Row = dict[str, object]
FileSets = dict[tuple[str, str], set[str]]
BaselineStats = tuple[dict[str, int], dict[str, set[str]]]


def to_int(value: str) -> int:
    return int(value.strip()) if value and value.strip() else 0


def load_rows(results_path: Path) -> list[Row]:
    with results_path.open(newline="", encoding="utf-8") as handle:
        rows = []
        for raw in csv.DictReader(handle):
            passed = to_int(raw["passed"])
            total = to_int(raw["total"])
            klee_passed = to_int(raw["klee_passed"])
            klee_total = to_int(raw["klee_total"])
            llm_passed = to_int(raw["llm_passed"])
            llm_total = to_int(raw["llm_total"])
            rows.append(
                {
                    "file": raw["file"],
                    "model": raw["model"],
                    "config": raw["config"],
                    "stage": raw["stage"],
                    "notes": raw.get("notes", "") or "",
                    "best": raw.get("best", "") == "True",
                    "passed": passed,
                    "total": total,
                    "klee_passed": klee_passed,
                    "klee_total": klee_total,
                    "llm_passed": llm_passed,
                    "llm_total": llm_total,
                    "all_klee_passed": klee_passed == klee_total,
                    "all_llm_passed": llm_passed == llm_total,
                }
            )
    return rows


def load_base_trans_eval(eval_path: Path) -> BaselineStats:
    compile_error_files: dict[str, set[str]] = defaultdict(set)
    failing_test_files: dict[str, set[str]] = defaultdict(set)

    with eval_path.open(newline="", encoding="utf-8") as handle:
        for raw in csv.DictReader(handle):
            if raw.get("base_trans_type") != "base":
                continue
            model = raw.get("model", "")
            stem = Path(raw.get("file", "")).stem
            if not model or not stem:
                continue

            has_compile_error_type = raw.get("error_type") == "compile_error"
            has_empty_failure_payload = not (
                raw.get("test_input") or raw.get("expected_output") or raw.get("actual_output")
            )
            if has_compile_error_type or has_empty_failure_payload:
                compile_error_files[model].add(stem)
            else:
                failing_test_files[model].add(stem)

    return (
        {model: len(files) for model, files in compile_error_files.items()},
        failing_test_files,
    )


def empty_base_trans_eval() -> BaselineStats:
    return {}, {}


def resolve_configs(rows: list[Row]) -> dict[str, str | None]:
    available = {str(row["config"]) for row in rows}
    configs = {
        column: next((config for config in candidates if config in available), None)
        for column, candidates in REPAIR_CONFIGS.items()
    }
    configs["vanilla"] = None
    return configs


def selected_configs(configs: dict[str, str | None]) -> set[str]:
    return {config for config in configs.values() if config}


def model_order(rows: list[Row], configs: dict[str, str | None]) -> list[str]:
    wanted = selected_configs(configs)
    return sorted({str(row["model"]) for row in rows if row["config"] in wanted})


def program_count(cobol_dir: Path) -> int:
    return len(list(cobol_dir.glob("p*.cob")))


def is_compile_failure(row: Row) -> bool:
    notes = str(row["notes"])
    return "compile-failed" in notes and "skip-compile-failed" not in notes


def is_compilable(row: Row) -> bool:
    return "compile-failed" not in str(row["notes"])


def final_row_sort_key(row: Row) -> tuple[int, int]:
    return (1 if row["best"] else 0, STAGE_ORDER.get(str(row["stage"]), -1))


def build_final_rows(rows: list[Row], configs: dict[str, str | None]) -> dict[tuple[str, str, str], Row]:
    wanted = selected_configs(configs)
    final_rows: dict[tuple[str, str, str], Row] = {}

    for row in rows:
        if row["config"] not in wanted:
            continue
        key = (str(row["file"]), str(row["model"]), str(row["config"]))
        current = final_rows.get(key)
        if current is None or final_row_sort_key(row) > final_row_sort_key(current):
            final_rows[key] = row

    return final_rows


def percent_cell(numerator: int, denominator: int) -> str:
    if denominator == 0:
        return "n/a (0/0)"
    return f"{(100.0 * numerator / denominator):.1f}% ({numerator}/{denominator})"


def unavailable_cell() -> str:
    return "N/A"


def format_row(values: list[str], widths: list[int]) -> str:
    return "  ".join(value.ljust(width) for value, width in zip(values, widths))


def model_label(model: str) -> str:
    return MODEL_LABELS.get(model, model)


def latex_label(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")
    return f"tab:{slug or 'stats'}"


def print_plain_table(title: str, values: dict[str, dict[str, str]], models: list[str]) -> None:
    print(title)
    header = ["model", *[PRINT_HEADERS[column] for column in RESULT_COLUMNS]]
    rows = [[model, *[values[model][column] for column in RESULT_COLUMNS]] for model in models]
    widths = [
        max(len(column), *(len(row[index]) for row in rows))
        for index, column in enumerate(header)
    ]

    print(format_row(header, widths))
    print(format_row(["-" * width for width in widths], widths))
    for row in rows:
        print(format_row(row, widths))
    print()


def print_markdown_table(title: str, values: dict[str, dict[str, str]], models: list[str]) -> None:
    print(f"Markdown: {title}")
    print("| " + " | ".join(["Model", *LATEX_HEADERS]) + " |")
    print("| " + " | ".join(["---"] * 5) + " |")
    for model in models:
        row = [model_label(model), *[values[model][column] for column in RESULT_COLUMNS]]
        print("| " + " | ".join(row) + " |")
    print()


def print_latex_table(title: str, values: dict[str, dict[str, str]], models: list[str]) -> None:
    print(r"\begin{table}[ht]")
    print(r"\centering")
    print(r"\small")
    print(r"\setlength\tabcolsep{8pt}")
    print(f"\\caption{{{title}}}")
    print(f"\\label{{{latex_label(title)}}}")
    print(r"\begin{tabular}{lllll}")
    print(r"\toprule")
    print(f"&  {LATEX_HEADERS[0]} & {LATEX_HEADERS[1]} & {LATEX_HEADERS[2]} & {LATEX_HEADERS[3]}  \\\\")
    print(r"\midrule")
    for model in models:
        row = " & ".join(values[model][column] for column in RESULT_COLUMNS)
        print(f"{model_label(model)} & {row} \\\\")
    print(r"\bottomrule")
    print(r"\end{tabular}")
    print(r"\end{table}")
    print()


def print_table_set(title: str, values: dict[str, dict[str, str]], models: list[str]) -> None:
    print_plain_table(title, values, models)
    print_markdown_table(title, values, models)
    print_latex_table(title, values, models)


def print_final_compile_failure_explanation(base_trans_eval_path: Path | None) -> None:
    print("Compilation failures")
    print("====================")
    print("Table: unique programs whose final selected pipeline output is still non-compiling.")
    print("For repaired configs, use the final selected row in results.csv.")
    print(
        "The Vanilla LLM column comes from base_trans_eval.csv (base); "
        "without a repair pipeline its final count equals its initial count."
    )
    if base_trans_eval_path is None:
        print("Vanilla LLM is shown as N/A because no base_trans_eval.csv was found.")
    print()


def print_initial_failure_explanation(base_trans_eval_path: Path | None) -> None:
    print("Initially compilable programs that fail generated tests")
    print("======================================================")
    print("For each model/config: count programs that fail either KLEE or LLM tests,")
    print("For Vanilla LLM, use base_trans_eval.csv (base) and count programs with at least one failing generated test.")
    print("For repaired configs, use results.csv.")
    if base_trans_eval_path is None:
        print("Vanilla LLM is shown as N/A because no base_trans_eval.csv was found.")
    print()


def print_repaired_failure_explanation(base_trans_eval_path: Path | None) -> None:
    print("Initially failing programs that are finally repaired")
    print("===============================================")
    print("For each model/config: count programs whose final output compiles and passes all KLEE and all LLM tests,")
    print("rebased to the initially failing generated-test count from the previous table.")
    print("For repaired configs, final outputs come from the final selected rows in results.csv.")
    print("For Vanilla LLM, this stays 0 because no repair stage was run.")
    if base_trans_eval_path is None:
        print("Vanilla LLM is shown as N/A because no base_trans_eval.csv was found.")
    print()


def count_final_compile_failures(
    rows: list[Row],
    configs: dict[str, str | None],
    models: list[str],
) -> dict[str, dict[str, int]]:
    counts = {model: {column: 0 for column in RESULT_COLUMNS} for model in models}
    final_rows = build_final_rows(rows, configs)

    for (_, model, config), row in final_rows.items():
        column = next((name for name, resolved in configs.items() if resolved == config), None)
        if column and is_compile_failure(row):
            counts[model][column] += 1

    return counts


def final_compile_failure_values(
    rows: list[Row],
    configs: dict[str, str | None],
    baseline_stats: BaselineStats,
    has_base_trans_eval: bool,
    models: list[str],
    total_programs: int,
) -> dict[str, dict[str, str]]:
    counts = count_final_compile_failures(rows, configs, models)
    baseline_compile_counts, _ = baseline_stats
    return {
        model: {
            column: (
                percent_cell(baseline_compile_counts.get(model, 0), total_programs)
                if column == "vanilla" and has_base_trans_eval
                else unavailable_cell()
                if column == "vanilla"
                else
                percent_cell(counts[model][column], total_programs)
                if configs[column]
                else unavailable_cell()
            )
            for column in RESULT_COLUMNS
        }
        for model in models
    }


def initial_failure_values(
    rows: list[Row],
    configs: dict[str, str | None],
    baseline_stats: BaselineStats,
    has_base_trans_eval: bool,
    models: list[str],
    total_programs: int,
) -> tuple[dict[str, dict[str, str]], FileSets]:
    failure_sets: FileSets = defaultdict(set)
    final_compile_failures = count_final_compile_failures(rows, configs, models)
    baseline_compile_counts, baseline_failure_files = baseline_stats

    for row in rows:
        column = next((name for name, resolved in configs.items() if resolved == row["config"]), None)
        if not column or row["stage"] != "compiling" or not is_compilable(row):
            continue
        if not row["all_klee_passed"] or not row["all_llm_passed"]:
            failure_sets[(str(row["model"]), column)].add(str(row["file"]))

    values = {
        model: {
            column: (
                percent_cell(
                    len(baseline_failure_files.get(model, set())),
                    total_programs - baseline_compile_counts.get(model, 0),
                )
                if column == "vanilla" and has_base_trans_eval
                else unavailable_cell()
                if column == "vanilla"
                else
                percent_cell(
                    len(failure_sets[(model, column)]),
                    total_programs - final_compile_failures[model][column],
                )
                if configs[column]
                else unavailable_cell()
            )
            for column in RESULT_COLUMNS
        }
        for model in models
    }
    return values, failure_sets


def repaired_failure_values(
    rows: list[Row],
    configs: dict[str, str | None],
    baseline_stats: BaselineStats,
    has_base_trans_eval: bool,
    models: list[str],
    initial_failure_sets: FileSets,
) -> dict[str, dict[str, str]]:
    repaired_sets: FileSets = defaultdict(set)

    for (file_name, model, config), row in build_final_rows(rows, configs).items():
        column = next((name for name, resolved in configs.items() if resolved == config), None)
        if not column or file_name not in initial_failure_sets[(model, column)]:
            continue
        if is_compilable(row) and row["all_klee_passed"] and row["all_llm_passed"]:
            repaired_sets[(model, column)].add(file_name)

    return {
        model: {
            column: (
                percent_cell(0, len(baseline_stats[1].get(model, set())))
                if column == "vanilla" and has_base_trans_eval
                else unavailable_cell()
                if column == "vanilla"
                else
                percent_cell(
                    len(repaired_sets[(model, column)]),
                    len(initial_failure_sets[(model, column)]),
                )
                if configs[column]
                else unavailable_cell()
            )
            for column in RESULT_COLUMNS
        }
        for model in models
    }


def default_results_path() -> Path:
    return Path(__file__).resolve().parent / "results.csv"


def default_base_trans_eval_path() -> Path:
    return Path(__file__).resolve().parents[1] / "llm_c" / "base_trans_eval.csv"


def default_cobol_dir() -> Path:
    return Path(__file__).resolve().parents[1] / "cobol"


def resolved_config_text(configs: dict[str, str | None], has_base_trans_eval: bool) -> str:
    parts = []
    for column in RESULT_COLUMNS:
        if column == "vanilla":
            value = "base_trans_eval.csv" if has_base_trans_eval else unavailable_cell()
        else:
            value = configs[column] or unavailable_cell()
        parts.append(f"{PRINT_HEADERS[column]}={value}")
    return ", ".join(parts)


def main() -> int:
    results_path = Path(sys.argv[1]) if len(sys.argv) > 1 else default_results_path()
    if not results_path.exists():
        print(f"results.csv not found: {results_path}", file=sys.stderr)
        return 1
    base_trans_eval_path = (
        Path(sys.argv[2]) if len(sys.argv) > 2 else default_base_trans_eval_path()
    )
    cobol_dir = Path(sys.argv[3]) if len(sys.argv) > 3 else default_cobol_dir()
    if not cobol_dir.exists():
        print(f"COBOL corpus dir not found: {cobol_dir}", file=sys.stderr)
        return 1

    rows = load_rows(results_path)
    has_base_trans_eval = base_trans_eval_path.exists()
    baseline_stats = load_base_trans_eval(base_trans_eval_path) if has_base_trans_eval else empty_base_trans_eval()
    configs = resolve_configs(rows)
    models = model_order(rows, configs)
    total_programs = program_count(cobol_dir)

    if not models:
        print(f"No supported result configs found in: {results_path}", file=sys.stderr)
        return 1

    print(f"Using results CSV: {results_path}")
    print(f"Using base trans eval CSV: {base_trans_eval_path if has_base_trans_eval else 'N/A'}")
    print(f"Using COBOL corpus dir: {cobol_dir}")
    print(f"Resolved configs: {resolved_config_text(configs, has_base_trans_eval)}")
    print(f"COBOL programs: {total_programs}")
    print()

    print_final_compile_failure_explanation(base_trans_eval_path if has_base_trans_eval else None)
    print_table_set(
        "Final pipeline compile failures",
        final_compile_failure_values(
            rows, configs, baseline_stats, has_base_trans_eval, models, total_programs
        ),
        models,
    )
    initial_values, initial_failure_sets = initial_failure_values(
        rows,
        configs,
        baseline_stats,
        has_base_trans_eval,
        models,
        total_programs,
    )
    print_initial_failure_explanation(base_trans_eval_path if has_base_trans_eval else None)
    print_table_set("Compiling stage", initial_values, models)
    print_repaired_failure_explanation(base_trans_eval_path if has_base_trans_eval else None)
    print_table_set(
        "Final selected output",
        repaired_failure_values(
            rows, configs, baseline_stats, has_base_trans_eval, models, initial_failure_sets
        ),
        models,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
