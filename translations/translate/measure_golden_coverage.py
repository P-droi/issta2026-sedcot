#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
measure_golden_coverage.py

Measures line and branch coverage of COBOL programs (via GnuCOBOL -> GCC/gcov)
based on the golden test suite in ablation/golden_tests/*.csv.

Input format per CSV:
program,testcase,input_hex,input_readable,expected_output

The script mirrors the flow of measure_coverage.py, but there is no model axis:
coverage is computed once per program over all golden-test inputs for that program.
"""

from __future__ import annotations

import csv
import io
import logging
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional


def first_existing_path(*candidates: Path) -> Path:
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return candidates[0]


SCRIPT_PATH = Path(__file__).resolve()
SCRIPT_DIR = SCRIPT_PATH.parent


def safe_ancestor(path: Path, levels: int) -> Path:
    current = path
    for _ in range(levels):
        parent = current.parent
        if parent == current:
            return current
        current = parent
    return current


REPO_FALLBACK_ROOT = safe_ancestor(SCRIPT_DIR, 2)

DEFAULT_COBOL_SRC_DIR = first_existing_path(
    Path("/code/cobol"),
    SCRIPT_DIR.parent / "cobol",
)
DEFAULT_GOLDEN_TESTS_DIR = first_existing_path(
    Path("/golden_tests"),
    REPO_FALLBACK_ROOT / "ablation" / "golden_tests",
)
DEFAULT_LOG_DIR = first_existing_path(
    Path("/logs"),
    REPO_FALLBACK_ROOT / "logs",
)

COBOL_SRC_DIR = Path(os.getenv("COBOL_SRC_DIR", str(DEFAULT_COBOL_SRC_DIR)))
GOLDEN_TESTS_DIR = Path(os.getenv("GOLDEN_TESTS_DIR", str(DEFAULT_GOLDEN_TESTS_DIR)))
BIN_DIR = Path(os.getenv("GOLDEN_COVERAGE_BIN_DIR", str(GOLDEN_TESTS_DIR / "bin")))
TIMEOUT_SEC = int(os.getenv("GOLDEN_COVERAGE_TIMEOUT_SEC", "10"))

TEST_CSV_FIELDS = ["program", "testcase", "input_hex", "input_readable", "expected_output"]

LOG_DIR = Path(os.getenv("GOLDEN_COVERAGE_LOG_DIR", str(DEFAULT_LOG_DIR)))
LOG_FILE = LOG_DIR / "golden_coverage.log"


def setup_logger() -> logging.Logger:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("golden_coverage")
    logger.setLevel(logging.DEBUG)
    logger.handlers.clear()

    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(message)s")

    stream = logging.StreamHandler()
    stream.setLevel(logging.INFO)
    stream.setFormatter(fmt)
    logger.addHandler(stream)

    file_handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(fmt)
    logger.addHandler(file_handler)
    return logger


log = setup_logger()


def ensure_tools() -> None:
    for tool in ("cobc", "gcov"):
        if not shutil.which(tool):
            log.error("Required tool not found: %s", tool)
            sys.exit(1)


def run(cmd: List[str], **kwargs) -> subprocess.CompletedProcess:
    log.debug("RUN: %s", " ".join(cmd))
    return subprocess.run(cmd, **kwargs)


def compile_with_coverage(src: Path, exe: Path) -> None:
    env = os.environ.copy()
    cflags = "-fprofile-arcs -ftest-coverage -O0 -g"
    ldflags = "-fprofile-arcs -ftest-coverage"
    env["COB_CFLAGS"] = (env.get("COB_CFLAGS", "") + " " + cflags).strip()
    env["COB_LDFLAGS"] = (env.get("COB_LDFLAGS", "") + " " + ldflags).strip()

    exe.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["cobc", "--save-temps", "-x", str(src), "-o", str(exe)]
    run(cmd, check=True, env=env, cwd=exe.parent)


def clear_gcov_artifacts(exe_dir: Path, stem: str) -> None:
    for pattern in (f"{stem}*.gcda", f"{stem}*.gcno", f"{stem}*.gcov"):
        for path in exe_dir.glob(pattern):
            try:
                path.unlink()
            except Exception:
                pass


def find_generated_c_file(exe_dir: Path, stem: str) -> Optional[Path]:
    candidate = exe_dir / f"{stem}.c"
    if candidate.exists():
        return candidate
    candidates = sorted(exe_dir.glob("*.c"), key=lambda path: path.stat().st_mtime, reverse=True)
    return candidates[0] if candidates else None


def parse_gcov_line_coverage(text: str) -> Optional[float]:
    match = re.search(r"Lines executed:\s*([\d.]+)%", text)
    if not match:
        return None
    try:
        return float(match.group(1)) / 100.0
    except ValueError:
        return None


def parse_gcov_branch_coverage_taken(text: str) -> Optional[float]:
    match = re.search(r"Taken at least once:\s*([\d.]+)%", text)
    if not match:
        return None
    try:
        return float(match.group(1)) / 100.0
    except ValueError:
        return None


def run_gcov(c_file: Path, obj_dir: Path) -> tuple[Optional[float], Optional[float]]:
    cmd = ["gcov", "-b", "-o", str(obj_dir), str(c_file)]
    try:
        completed = run(cmd, capture_output=True, text=True, check=True, cwd=obj_dir)
        output = (completed.stdout or "") + (completed.stderr or "")
        line_cov = parse_gcov_line_coverage(output)
        branch_cov = parse_gcov_branch_coverage_taken(output)
        if line_cov is None and branch_cov is None:
            log.warning("No coverage values found in gcov output (%s).", c_file.name)
            log.debug("gcov output:\n%s", output)
        return line_cov, branch_cov
    except subprocess.CalledProcessError as exc:
        output = (exc.stdout or "") + (exc.stderr or "")
        log.error("gcov failed for %s: %s", c_file.name, exc)
        log.debug("gcov output:\n%s", output)
        return None, None


def run_program(exe: Path, input_bytes: bytes, timeout: int) -> subprocess.CompletedProcess:
    return run(
        [str(exe)],
        input=input_bytes,
        capture_output=True,
        timeout=timeout,
        cwd=exe.parent,
    )


@dataclass
class ProgramCoverage:
    program: str
    num_tests: int
    line_cov: Optional[float]
    branch_cov: Optional[float]


def bump_csv_field_limit() -> None:
    max_int = sys.maxsize
    while True:
        try:
            csv.field_size_limit(max_int)
            break
        except OverflowError:
            max_int = int(max_int / 10)


def decode_hex_input(row: dict[str, str]) -> bytes:
    input_hex = (row.get("input_hex") or "").strip()
    if input_hex:
        try:
            return bytes.fromhex(input_hex)
        except ValueError:
            pass

    readable = row.get("input_readable") or ""
    return readable.encode("utf-8", "replace")


def load_golden_tests() -> Dict[str, List[bytes]]:
    tests: Dict[str, List[bytes]] = {}

    if not GOLDEN_TESTS_DIR.is_dir():
        log.error("Golden tests folder does not exist: %s", GOLDEN_TESTS_DIR)
        sys.exit(1)

    for csv_path in sorted(GOLDEN_TESTS_DIR.glob("*.csv")):
        try:
            raw = csv_path.read_bytes()
        except Exception as exc:
            log.error("Could not read CSV: %s (%s)", csv_path, exc)
            continue

        raw = raw.replace(b"\x00", b"")
        if raw.startswith(b"\xef\xbb\xbf"):
            raw = raw[3:]

        text = raw.decode("utf-8", errors="replace")
        reader = csv.reader(io.StringIO(text, newline=""))
        header = next(reader, None)

        missing = [field for field in TEST_CSV_FIELDS if field not in (header or [])]
        if missing:
            log.error("CSV %s is missing expected columns: %s", csv_path, missing)
            continue

        program = csv_path.stem
        for row_num, row in enumerate(reader, start=2):
            # Some expected_output values contain embedded newlines or binary
            # data. The file name is the authoritative program id, so we only
            # extract the input columns and skip broken row fragments.
            if not row or len(row) < 3:
                continue
            tests.setdefault(program, []).append(
                decode_hex_input(
                    {
                        "input_hex": row[2] if len(row) > 2 else "",
                        "input_readable": row[3] if len(row) > 3 else "",
                    }
                )
            )

    return tests


def measure_program_coverage(src: Path, exe: Path, inputs: List[bytes]) -> tuple[Optional[float], Optional[float]]:
    stem = src.stem
    try:
        clear_gcov_artifacts(exe.parent, stem)
        compile_with_coverage(src, exe)
    except subprocess.CalledProcessError as exc:
        log.error("Compilation failed for %s: %s", src.name, exc)
        return None, None

    for index, input_bytes in enumerate(inputs, start=1):
        try:
            completed = run_program(exe, input_bytes, TIMEOUT_SEC)
            if completed.returncode != 0:
                log.debug("[%s] Test %d: Exit %d", stem, index, completed.returncode)
        except subprocess.TimeoutExpired:
            log.warning("[%s] Timeout after %ss at test %d", stem, TIMEOUT_SEC, index)
        except Exception as exc:
            log.warning("[%s] Error while executing test %d: %s", stem, index, exc)

    c_file = find_generated_c_file(exe.parent, stem)
    if not c_file:
        log.warning("No generated C file found for %s.", stem)
        return None, None

    return run_gcov(c_file, exe.parent)


def main() -> None:
    bump_csv_field_limit()
    ensure_tools()

    if not COBOL_SRC_DIR.is_dir():
        log.error("COBOL source folder does not exist: %s", COBOL_SRC_DIR)
        sys.exit(1)

    BIN_DIR.mkdir(parents=True, exist_ok=True)

    cobol_files = {
        path.stem: path
        for pattern in ("*.cob", "*.cbl")
        for path in COBOL_SRC_DIR.glob(pattern)
    }
    if not cobol_files:
        log.error("No COBOL source files found in %s.", COBOL_SRC_DIR)
        sys.exit(1)

    tests_by_program = load_golden_tests()
    if not tests_by_program:
        log.error("No golden tests found in %s.", GOLDEN_TESTS_DIR)
        sys.exit(1)

    results: List[ProgramCoverage] = []

    print(f"Using COBOL sources: {COBOL_SRC_DIR}")
    print(f"Using golden tests:  {GOLDEN_TESTS_DIR}")
    print(f"Using build dir:     {BIN_DIR}")

    for program, inputs in sorted(tests_by_program.items()):
        src = cobol_files.get(program)
        if not src:
            log.warning("Source for program '%s' not found — skipping.", program)
            continue

        exe = BIN_DIR / program
        if os.name == "nt":
            exe = exe.with_suffix(".exe")

        log.info("Measuring coverage for %s (golden tests: %d)", program, len(inputs))
        line_cov, branch_cov = measure_program_coverage(src, exe, inputs)
        if line_cov is not None or branch_cov is not None:
            log.info(
                "%s: Line=%s, Branch=%s",
                program,
                "—" if line_cov is None else f"{line_cov:.2%}",
                "—" if branch_cov is None else f"{branch_cov:.2%}",
            )
        else:
            log.info("%s: Coverage = —", program)
        results.append(ProgramCoverage(program, len(inputs), line_cov, branch_cov))

    line_vals = [entry.line_cov for entry in results if entry.line_cov is not None]
    branch_vals = [entry.branch_cov for entry in results if entry.branch_cov is not None]
    line_avg = (sum(line_vals) / len(line_vals)) if line_vals else None
    branch_avg = (sum(branch_vals) / len(branch_vals)) if branch_vals else None

    print("\n===== Average Golden-Test Coverage =====")
    print(
        f"Line={('—' if line_avg is None else f'{line_avg:.2%}'):>8}  "
        f"Branch={('—' if branch_avg is None else f'{branch_avg:.2%}'):>8}  "
        f"(programs: line={len(line_vals)}, branch={len(branch_vals)})"
    )

    print("\n===== Details (per program) =====")
    for entry in results:
        line_txt = "—" if entry.line_cov is None else f"{entry.line_cov:.2%}"
        branch_txt = "—" if entry.branch_cov is None else f"{entry.branch_cov:.2%}"
        print(
            f"{entry.program:20s}  tests={entry.num_tests:4d}  "
            f"Line={line_txt:>8}  Branch={branch_txt:>8}"
        )


if __name__ == "__main__":
    main()
