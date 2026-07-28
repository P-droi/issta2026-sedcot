#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
coverage_report.py

Measures line and branch coverage of COBOL programs (via GnuCOBOL -> GCC/gcov)
based on existing test CSV files (one CSV per model, columns:
program,testcase,input,expected_output).

Requirements:
- cobc (GnuCOBOL)
- gcc/gcov in PATH
"""

import os
import sys
import csv
import re
import shutil
import subprocess
import logging
import io
from pathlib import Path
from dataclasses import dataclass
from typing import Dict, List, Optional

# =========================
# Configuration
# =========================
MODELS = [
    "openai/gpt-4o-mini-2024-07-18",
    "meta-llama/llama-3.3-70b-instruct:free",
    "google/gemma-3-27b-it:free",
    "qwen/qwen-2.5-coder-32b-instruct:free",
]

COBOL_SRC_DIR = Path("/code/cobol")          # Folder with *.cob / *.cbl
OUTPUT_DIR    = Path("/code/llm_tests")      # Folder where one test-CSV per model resides
BIN_DIR       = OUTPUT_DIR / "bin"           # Build & runtime folder for .exe, .gcno/.gcda, .c
TIMEOUT_SEC   = 10                           # Timeout for program execution

TEST_CSV_FIELDS = ["program", "testcase", "input", "expected_output"]

LOG_DIR = Path("/logs")
LOG_FILE = LOG_DIR / "coverage_report.log"

# =========================
# Logging
# =========================
def setup_logger() -> logging.Logger:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("coverage")
    logger.setLevel(logging.DEBUG)
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(message)s")

    sh = logging.StreamHandler()
    sh.setLevel(logging.INFO)
    sh.setFormatter(fmt)
    logger.addHandler(sh)

    fh = logging.FileHandler(LOG_FILE, encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(fmt)
    logger.addHandler(fh)
    return logger

log = setup_logger()

# =========================
# Utilities
# =========================
def model_to_csv_path(model: str) -> Path:
    """Map a model name to its corresponding CSV file inside OUTPUT_DIR."""
    short = model.split('/')[1].split(':')[0] if '/' in model else model.split(':')[0]
    return OUTPUT_DIR / f"{short}.csv"

def ensure_tools() -> None:
    """Check if required tools are available in PATH."""
    for tool in ("cobc", "gcov"):
        if not shutil.which(tool):
            log.error(f"Required tool not found: {tool} (please install and add to PATH).")
            sys.exit(1)

def run(cmd: List[str], **kwargs) -> subprocess.CompletedProcess:
    log.debug("RUN: " + " ".join(cmd))
    return subprocess.run(cmd, **kwargs)

def compile_with_coverage(src: Path, exe: Path) -> None:
    """
    Compile COBOL with GCC coverage instrumentation.
    - uses COB_CFLAGS/COB_LDFLAGS, --save-temps
    - cwd is set to BIN_DIR so that .c/.gcno files end up there
    """
    env = os.environ.copy()
    cflags = "-fprofile-arcs -ftest-coverage -O0 -g"
    ldflags = "-fprofile-arcs -ftest-coverage"
    env["COB_CFLAGS"]  = (env.get("COB_CFLAGS", "")  + " " + cflags).strip()
    env["COB_LDFLAGS"] = (env.get("COB_LDFLAGS", "") + " " + ldflags).strip()

    exe.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["cobc", "--save-temps", "-x", str(src), "-o", str(exe)]
    run(cmd, check=True, env=env, cwd=exe.parent)

def clear_gcov_artifacts(exe_dir: Path, stem: str) -> None:
    """Remove old .gcda/.gcno/.gcov files for a clean measurement."""
    for pattern in (f"{stem}*.gcda", f"{stem}*.gcno", f"{stem}*.gcov"):
        for p in exe_dir.glob(pattern):
            try:
                p.unlink()
            except Exception:
                pass

def find_generated_c_file(exe_dir: Path, stem: str) -> Optional[Path]:
    """Locate the generated C file (<stem>.c), fallback: most recent *.c in exe_dir."""
    cand = exe_dir / f"{stem}.c"
    if cand.exists():
        return cand
    cands = sorted(exe_dir.glob("*.c"), key=lambda p: p.stat().st_mtime, reverse=True)
    return cands[0] if cands else None

def parse_gcov_line_coverage(text: str) -> Optional[float]:
    """Parse 'Lines executed: XX.XX%' → 0..1."""
    m = re.search(r"Lines executed:\s*([\d.]+)%", text)
    if not m:
        return None
    try:
        return float(m.group(1)) / 100.0
    except ValueError:
        return None

def parse_gcov_branch_coverage_taken(text: str) -> Optional[float]:
    """
    Parse 'Taken at least once: XX.XX%' → 0..1.
    This metric shows the percentage of branches taken at least once.
    """
    m = re.search(r"Taken at least once:\s*([\d.]+)%", text)
    if not m:
        return None
    try:
        return float(m.group(1)) / 100.0
    except ValueError:
        return None

def run_gcov(c_file: Path, obj_dir: Path):
    """
    Run gcov on a given C file, return (line_cov, branch_taken_cov).
    - '-b' for branch info
    - '-o obj_dir' points gcov to directory with .gcno/.gcda
    """
    cmd = ["gcov", "-b", "-o", str(obj_dir), str(c_file)]
    try:
        cp = run(cmd, capture_output=True, text=True, check=True, cwd=obj_dir)
        out = (cp.stdout or "") + (cp.stderr or "")
        line_cov         = parse_gcov_line_coverage(out)
        branch_taken_cov = parse_gcov_branch_coverage_taken(out)
        if line_cov is None and branch_taken_cov is None:
            log.warning(f"No coverage values found in gcov output ({c_file.name}).")
            log.debug("gcov output:\n" + out)
        return line_cov, branch_taken_cov
    except subprocess.CalledProcessError as e:
        out = (e.stdout or "") + (e.stderr or "")
        log.error(f"gcov failed for {c_file.name}: {e}")
        log.debug("gcov output:\n" + out)
        return None, None

def run_program(exe: Path, input_str: str, timeout: int) -> subprocess.CompletedProcess:
    """Run program with stdin=input_str. cwd=exe.parent so that .gcda files are generated there."""
    return run(
        [str(exe)],
        input=input_str,
        text=True,
        capture_output=True,
        timeout=timeout,
        cwd=exe.parent
    )

@dataclass
class ProgramCoverage:
    program: str
    line_cov: Optional[float]
    branch_cov: Optional[float]

# =========================
# Main logic
# =========================

def bump_csv_field_limit():
    """
    Raise csv.field_size_limit robustly to the maximum allowed by the platform.
    On some systems sys.maxsize causes OverflowError — reduce iteratively.
    """
    max_int = sys.maxsize
    while True:
        try:
            csv.field_size_limit(max_int)
            break
        except OverflowError:
            max_int = int(max_int / 10)

# Call once at startup
bump_csv_field_limit()

def load_tests_for_model(model: str) -> Dict[str, List[str]]:
    """
    Load tests from the model's CSV, robust against NUL bytes and long fields.
    Returns: { program -> [input1, input2, ...] }
    """
    csv_path = model_to_csv_path(model)
    if not csv_path.exists():
        log.warning(f"Test CSV missing for model: {csv_path}")
        return {}

    try:
        with csv_path.open("rb") as fb:
            raw = fb.read()
    except Exception as e:
        log.error(f"Could not read CSV: {csv_path} ({e})")
        return {}

    raw = raw.replace(b"\x00", b"")
    if raw.startswith(b"\xef\xbb\xbf"):  # UTF-8 BOM
        raw = raw[3:]

    text = raw.decode("utf-8", errors="replace")

    bump_csv_field_limit()

    f = io.StringIO(text, newline="")
    reader = csv.DictReader(f)

    missing = [c for c in TEST_CSV_FIELDS if c not in (reader.fieldnames or [])]
    if missing:
        log.error(f"CSV {csv_path} does not contain expected columns {TEST_CSV_FIELDS}. Missing: {missing}")
        return {}

    tests: Dict[str, List[str]] = {}
    for row in reader:
        prog = str(row["program"]).strip()
        inp  = (row.get("input") or "").rstrip("\n")
        if prog:
            tests.setdefault(prog, []).append(inp)
    return tests

def measure_program_coverage(src: Path, exe: Path, inputs: List[str]):
    """
    Compile src with coverage, run all inputs, then measure line & branch coverage with gcov.
    """
    stem = src.stem
    try:
        clear_gcov_artifacts(exe.parent, stem)
        compile_with_coverage(src, exe)
    except subprocess.CalledProcessError as e:
        log.error(f"Compilation failed for {src.name}: {e}")
        return None, None

    for i, inp in enumerate(inputs, start=1):
        try:
            cp = run_program(exe, inp, TIMEOUT_SEC)
            if cp.returncode != 0:
                log.debug(f"[{stem}] Test {i}: Exit {cp.returncode}")
        except subprocess.TimeoutExpired:
            log.warning(f"[{stem}] Timeout after {TIMEOUT_SEC}s at test {i}")
        except Exception as e:
            log.warning(f"[{stem}] Error while executing test {i}: {e}")

    c_file = find_generated_c_file(exe.parent, stem)
    if not c_file:
        log.warning(f"No C file found for {stem} (was --save-temps used?).")
        return None, None

    line_cov, branch_cov = run_gcov(c_file, exe.parent)
    return line_cov, branch_cov

def main() -> None:
    ensure_tools()

    if not COBOL_SRC_DIR.is_dir():
        log.error(f"COBOL source folder does not exist: {COBOL_SRC_DIR}")
        sys.exit(1)

    BIN_DIR.mkdir(parents=True, exist_ok=True)

    cobol_files = {p.stem: p for ext in ("*.cob", "*.cbl") for p in COBOL_SRC_DIR.glob(ext)}
    if not cobol_files:
        log.error("No COBOL source files found.")
        sys.exit(1)

    coverage_per_model: Dict[str, List[ProgramCoverage]] = {}

    for model in MODELS:
        log.info(f"\n===== Model: {model} =====")
        tests = load_tests_for_model(model)
        if not tests:
            log.warning(f"No tests found for model '{model}', skipping.")
            continue

        results: List[ProgramCoverage] = []

        for program, inputs in tests.items():
            src = cobol_files.get(program)
            if not src:
                log.warning(f"Source for program '{program}' not found — skipping.")
                continue

            exe = BIN_DIR / program
            if os.name == "nt":
                exe = exe.with_suffix(".exe")

            log.info(f"[{model}] Measuring coverage for {program} (tests: {len(inputs)})")
            line_cov, branch_cov = measure_program_coverage(src, exe, inputs)
            if line_cov is not None or branch_cov is not None:
                log.info(f"[{model}] {program}: Line={('—' if line_cov is None else f'{line_cov:.2%}')}, "
                         f"Branch={('—' if branch_cov is None else f'{branch_cov:.2%}')}")
            else:
                log.info(f"[{model}] {program}: Coverage = —")
            results.append(ProgramCoverage(program, line_cov, branch_cov))

        coverage_per_model[model] = results

    print("\n===== Average Coverage per Model =====")
    for model, entries in coverage_per_model.items():
        line_vals   = [e.line_cov   for e in entries if e.line_cov   is not None]
        branch_vals = [e.branch_cov for e in entries if e.branch_cov is not None]
        n_line   = len(line_vals)
        n_branch = len(branch_vals)
        line_avg   = (sum(line_vals) / n_line) if n_line else None
        branch_avg = (sum(branch_vals) / n_branch) if n_branch else None
        print(f"{model:40s}  Line={('—' if line_avg is None else f'{line_avg:.2%}'):>8}  "
              f"Branch={('—' if branch_avg is None else f'{branch_avg:.2%}'):>8}  "
              f"(programs: line={n_line}, branch={n_branch})")

    print("\n===== Details (per program) =====")
    for model, entries in coverage_per_model.items():
        print(f"\n# {model}")
        if not entries:
            print("  (no entries)")
            continue
        for e in entries:
            line_txt   = "—" if e.line_cov   is None else f"{e.line_cov:.2%}"
            branch_txt = "—" if e.branch_cov is None else f"{e.branch_cov:.2%}"
            print(f"  {e.program:20s}  Line={line_txt:>8}  Branch={branch_txt:>8}")

if __name__ == "__main__":
    main()
