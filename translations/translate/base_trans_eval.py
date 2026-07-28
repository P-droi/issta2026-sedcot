#!/usr/bin/env python3

"""
Evaluate baseline C translations against generated test suites.

This script compiles one baseline C file, runs its available LLM-generated and
symbolic tests, and appends failing cases to ``/code/llm_c/base_trans_eval.csv``.
It is intended to be invoked repeatedly for different files.
"""

from __future__ import annotations

import csv
import logging
import multiprocessing as mp
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import List, Tuple


CODE_ROOT = Path(os.getenv("CODE_ROOT", "/code"))
LLM_TESTS_ROOT = CODE_ROOT / "llm_tests"
KLEE_TESTS_ROOT = Path(os.getenv("KLEE_TESTS_ROOT", "/tests"))
RESULTS_CSV = CODE_ROOT / "llm_c" / "base_trans_eval.csv"
LOG_FILE = Path(os.getenv("LOG_FILE", "/logs/base_trans_eval.log"))

COMPILE_TIMEOUT = int(os.getenv("COMPILE_TIMEOUT", "10"))
RUN_TIMEOUT = int(os.getenv("RUN_TIMEOUT", "60"))
POOL_SIZE = int(os.getenv("POOL_SIZE", "2"))
MEM_LIMIT_MB = int(os.getenv("MEM_LIMIT_MB", "512"))
STACK_LIMIT_MB = 128


def setup_logger() -> logging.Logger:
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("base_trans_eval")
    logger.setLevel(logging.DEBUG)
    logger.handlers.clear()

    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(message)s")

    stream = logging.StreamHandler()
    stream.setLevel(logging.INFO)
    stream.setFormatter(fmt)

    file_handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(fmt)

    logger.addHandler(stream)
    logger.addHandler(file_handler)
    return logger


log = setup_logger()


def bump_csv_field_limit() -> None:
    limit = sys.maxsize
    while True:
        try:
            csv.field_size_limit(limit)
            return
        except OverflowError:
            limit //= 10


def normalise_expected(expected: str) -> str:
    """Convert literal ``\\n`` sequences to newlines and trim trailing ones."""

    return expected.replace("\\n", "\n").rstrip("\n")


def compile_c(src: Path, exe: Path) -> Tuple[bool, str]:
    """Compile a C source file into an executable using GCC."""

    cmd = ["gcc", "-pipe", "-O1", str(src), "-o", str(exe), "-lm"]
    log.debug("[%s] GCC command: %s", src.stem, " ".join(cmd))
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        _, err = proc.communicate(timeout=COMPILE_TIMEOUT)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
        return False, "<compile-timeout>"
    return proc.returncode == 0, err.strip()


def copy_neighbor_headers(src: Path, dst_dir: Path) -> None:
    """Copy task-matching headers next to a C source into the temp directory."""

    for header in sorted(src.parent.glob(f"{src.stem}*.h")):
        if header.is_file():
            shutil.copy2(header, dst_dir / header.name)


def _run_single(args):
    """Worker entrypoint for one test execution with memory limits."""

    exe, inp, run_timeout, mem_mb, stack_mb = args

    import resource

    def limit():
        lim = mem_mb << 20
        resource.setrlimit(resource.RLIMIT_AS, (lim, lim))
        resource.setrlimit(resource.RLIMIT_DATA, (lim, lim))
        resource.setrlimit(resource.RLIMIT_STACK, (stack_mb << 20, stack_mb << 20))

    proc = subprocess.Popen(
        [exe],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        preexec_fn=limit,
    )
    try:
        out, err = proc.communicate(input=inp, timeout=run_timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
        return b"", b"<timeout>"
    return out, err


def run_tests_parallel(exe: Path, tests: List[Tuple[bytes, str]]) -> Tuple[int, List[Tuple[bytes, str, str]]]:
    """Run test cases in parallel and return failure details."""

    with mp.Pool(processes=POOL_SIZE) as pool:
        results = pool.map(
            _run_single,
            [(str(exe), inp, RUN_TIMEOUT, MEM_LIMIT_MB, STACK_LIMIT_MB) for inp, _ in tests],
        )

    failing: List[Tuple[bytes, str, str]] = []
    for (inp, exp_raw), (out_b, err_b) in zip(tests, results):
        expected = normalise_expected(exp_raw)
        actual_bytes = err_b if err_b else out_b
        actual = actual_bytes.decode("utf-8", "replace").rstrip("\n")
        if actual != expected:
            failing.append((inp, expected, actual))
    return len(tests) - len(failing), failing


def load_codenet_tests(stem: str) -> List[Tuple[bytes, str]]:
    """Load fallback CodeNet tests for a task from ``ct.csv``."""

    csv_path = LLM_TESTS_ROOT / "ct.csv"
    if not csv_path.exists():
        return []

    tests: List[Tuple[bytes, str]] = []
    with csv_path.open(newline="", encoding="utf-8", errors="replace") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            if row.get("task") == stem:
                tests.append((row.get("input", "").encode("utf-8"), row.get("output", "")))
    return tests


def load_llm_tests(stem: str, model: str) -> List[Tuple[bytes, str]]:
    """Load LLM-generated tests for a task, falling back to CodeNet inputs."""

    csv_path = LLM_TESTS_ROOT / f"{model}.csv"
    if not csv_path.exists():
        raise FileNotFoundError(csv_path)

    def clean_iter(handle):
        for line in handle:
            yield line.replace("\x00", "")

    tests: List[Tuple[bytes, str]] = []
    with csv_path.open(newline="", encoding="utf-8", errors="replace") as handle:
        reader = csv.DictReader(clean_iter(handle))
        for row in reader:
            if row.get("program") == stem:
                tests.append((row.get("input", "").encode("utf-8"), row.get("expected_output", "")))

    if tests:
        return tests

    fallback = load_codenet_tests(stem)
    log.warning("[%s] Loaded %d fallback CodeNet tests", stem, len(fallback))
    return fallback


def load_klee_tests(stem: str) -> List[Tuple[bytes, str]]:
    """Load symbolic tests for a task from ``/tests/<stem>/readable_tests/tests.csv``."""

    csv_path = KLEE_TESTS_ROOT / stem / "readable_tests" / "tests.csv"
    if not csv_path.exists():
        return []

    tests: List[Tuple[bytes, str]] = []
    with csv_path.open(newline="", encoding="utf-8", errors="replace") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            tests.append((bytes.fromhex(row["input_hex"]), row["output"].rstrip("\n")))
    return tests


def process_c_file(c_path: Path, model_dir: Path) -> None:
    """Compile one baseline C file, run tests, and append failure rows."""

    program_stem = c_path.stem
    model_name = model_dir.name
    base_trans_type = c_path.parent.parent.name

    log.info("[%s] Start - model=%s", program_stem, model_name)

    llm_tests = load_llm_tests(program_stem, model_name)
    klee_tests = load_klee_tests(program_stem)
    tests = llm_tests + klee_tests

    if not tests:
        log.warning("[%s] No test cases found; compiling anyway", program_stem)

    RESULTS_CSV.parent.mkdir(parents=True, exist_ok=True)
    write_header = not RESULTS_CSV.exists() or RESULTS_CSV.stat().st_size == 0

    with tempfile.TemporaryDirectory(prefix=f"base_eval_{program_stem}_") as tmp:
        tmp_dir = Path(tmp)
        temp_c = tmp_dir / c_path.name
        shutil.copy2(c_path, temp_c)
        copy_neighbor_headers(c_path, tmp_dir)
        exe = tmp_dir / f"{program_stem}_bin"

        ok, stderr = compile_c(temp_c, exe)

        with RESULTS_CSV.open("a" if RESULTS_CSV.exists() else "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            if write_header:
                writer.writerow(
                    [
                        "base_trans_type",
                        "file",
                        "model",
                        "test_input",
                        "expected_output",
                        "actual_output",
                    ]
                )

            if not ok:
                log.warning("[%s] Compile failed: %s", program_stem, stderr)
                writer.writerow([base_trans_type, c_path.name, model_name, "", "", ""])
                return

            _, failing = run_tests_parallel(exe, tests)
            for inp, expected, actual in failing:
                writer.writerow(
                    [
                        base_trans_type,
                        c_path.name,
                        model_name,
                        inp,
                        expected[:20],
                        actual[:20],
                    ]
                )


def main() -> None:
    """Validate arguments and process a single baseline C file."""

    bump_csv_field_limit()

    if len(sys.argv) != 3:
        print("Usage: base_trans_eval.py <c_file> <model_dir>", file=sys.stderr)
        sys.exit(1)

    c_path = Path(sys.argv[1])
    model_dir = Path(sys.argv[2])

    if not c_path.exists():
        print(f"Invalid c_path: {c_path}", file=sys.stderr)
        sys.exit(1)

    if not model_dir.is_dir():
        print(f"Invalid model_dir: {model_dir}", file=sys.stderr)
        sys.exit(1)

    try:
        process_c_file(c_path, model_dir)
    except Exception as exc:
        log.exception("Processing failed for %s: %s", c_path, exc)
        raise

    log.info("Finished processing %s", c_path.name)


if __name__ == "__main__":
    main()
