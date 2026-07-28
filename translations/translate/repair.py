#!/usr/bin/env python3
"""
Automated C repair pipeline for COBOL-transpiled programs using LLM-guided patching,
delta debugging reduction, cached parallel test execution, and per-configuration orchestration.

Overview
--------
Given a single C file and a model directory, this script:
1) Compiles the program and runs test suites (LLM-derived, KLEE-derived, golden).
2) Iteratively asks LLMs for fixes (compile errors, failing tests, formatting/logic issues).
3) Applies delta debugging (Picire) to reduce failing inputs to minimal counterexamples.
4) Executes tests in parallel with hard resource limits, caching results in SQLite (WAL).
5) Orchestrates multiple "configurations" (strategies) in parallel processes.
6) Persists intermediate/best sources per stage and emits a merged CSV of results.

Algorithmic Pillars
-------------------
- **Cached parallel runner**: A multiprocessing pool calls a sandboxed runner that enforces
  RLIMIT_* (AS/DATA/STACK) and per-run timeouts. Results are cached in SQLite keyed by
  (exe_hash, timeout, memory, stack, input) to avoid re-executing identical trials.
- **Compile/repair loop**: For each stage, try GCC; on failure prompt an LLM with the exact
  error log to minimally fix compilation. Limit number of fix attempts.
- **Stage pipeline**: Baseline 'compiling' ⇒ LLM repair iterations (v1, v2, v3) ⇒ optional
  'reduction' stage split into (A) formatting-guided fix and (B) logic-guided fix. Each stage
  updates "best so far" if it improves pass count; otherwise rolls back.
- **Delta debugging (Picire)**: For representative failing outputs, minimize the offending
  input bytes while preserving failure (Outcome.FAIL), yielding smaller, sharper counterexamples.
- **Heuristic prompts**: Different prompt templates for compile fixes, simple test fixes,
  format/logic targeted fixes, and two research-style strategies (UniTrans, HRJR).
- **Per-config orchestration**: Each config chooses active tests, whether/when to run LLM,
  and whether to use reduction; configs are executed in a ProcessPool and their CSVs merged.
"""

from __future__ import annotations
import csv, logging, os, shutil, subprocess, tempfile, textwrap, sys, re, string, io, multiprocessing as mp
from pathlib import Path
from typing import Dict, List, Tuple, Callable, Optional
import fcntl, time, random

import picire                               
from openai import OpenAI
from api_templates import chatgpt_translate, openrouter_translate
from repair_configs import CONFIGS
from concurrent.futures import ProcessPoolExecutor, as_completed
import sqlite3, hashlib, time

RunFn = Callable[[List[Tuple[bytes, str]]], Tuple[int, List[Tuple[bytes, str, str]]]]
def make_run_fn(executable_path: Path, runner_pool: RunnerPool) -> RunFn:
    """
    Factory that closes over `executable_path` and a shared RunnerPool.

    Returns
    -------
    RunFn
        Callable that executes `run_tests_parallel_cached_with_pool(runner_pool, executable_path, tests)`,
        yielding (num_passed, failing_list). Intended for dependency injection
        into reducers and stage logic.
    """
    def _run_with_pool_and_cache(tests: List[Tuple[bytes, str]]):
        return run_tests_parallel_cached_with_pool(runner_pool, executable_path, tests)
    return _run_with_pool_and_cache

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
"""
Configuration & Paths
---------------------
- COBOL_ROOT: Location of original COBOL sources used to contextualize repairs.
- LLM_TESTS_ROOT: Folder containing per-model LLM test CSVs and CodeNet `ct.csv`.
- KLEE_TESTS_ROOT: Root of KLEE outputs; each program has `readable_tests/tests.csv`.
- GOLDEN_TESTS_ROOT: Final consolidated golden tests per task (`<stem>.csv`).
- REPAIRED_ROOT: Output tree for repaired sources grouped by config/model/stage.
- RESULTS_CSV: Global merged results CSV (appended to across runs).

Execution Limits
----------------
- MAX_COMPILER_FIXES: Number of compile-fix attempts at 'compiling' stage.
- MAX_STAGE_COMPILE_FIXES: Extra compile-fix attempts inside reduction v3.
- COMPILE_TIMEOUT: Seconds allowed for GCC invocation.
- RUN_TIMEOUT: Per-test time budget when running the executable.
- POOL_SIZE: Multiprocessing pool size for test execution.
- MEM_LIMIT_MB / STACK_LIMIT_MB: RLIMIT caps applied to runner subprocesses.

Caching
-------
- CACHE_DB: SQLite path for test result cache (WAL mode).

Models
------
- MODELS: List of model identifiers. MODEL_MAP maps slug → full ID.
- ALWAYS_INCLUDE: Headers auto-inserted if missing in model patches.
- VALID_CHARS / PRINTABLE_BYTES: Helper sets for display/input classification.
"""

COBOL_ROOT        = Path("/code/cobol")
LLM_TESTS_ROOT    = Path("/code/llm_tests")
KLEE_TESTS_ROOT   = Path("/tests")
GOLDEN_TESTS_ROOT = Path("/golden_tests")
REPAIRED_ROOT     = Path("/repaired")
RESULTS_CSV       = REPAIRED_ROOT / "results.csv"

MAX_COMPILER_FIXES       = 2      # compile‑error fixes before giving up
MAX_STAGE_COMPILE_FIXES  = 2      # extra compile fixes inside v1/2/3
COMPILE_TIMEOUT          = 10     # seconds
RUN_TIMEOUT              = 60     # seconds per test case
POOL_SIZE                = int(os.getenv("POOL_SIZE", "2"))
MEM_LIMIT_MB             = int(os.getenv("MEM_LIMIT_MB", "512"))
STACK_LIMIT_MB           = 128

CACHE_DB = Path(os.getenv("TESTCACHE_DB", "/repaired/.cache/testcache.sqlite"))

MODELS = [
    'openai/gpt-4o-mini-2024-07-18',
    'meta-llama/llama-3.3-70b-instruct',
    'google/gemma-3-27b-it',
    'qwen/qwen-2.5-coder-32b-instruct',
]
MODEL_MAP = {m.split('/')[1].split(':')[0]: m for m in MODELS}

ALWAYS_INCLUDE = ["stdio.h", "string.h", "stdlib.h", "stdint.h"]

VALID_CHARS = string.digits + string.ascii_letters + string.punctuation + " "
PRINTABLE_BYTES = set(bytes(VALID_CHARS, "ascii"))

# ---------------------------------------------------------------------------
# Logger
# ---------------------------------------------------------------------------
def setup_logger() -> logging.Logger:
    Path("/logs").mkdir(exist_ok=True)
    log_path = Path("/logs/repair.log")

    logger = logging.getLogger("repair")
    logger.setLevel(logging.DEBUG)

    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(message)s")
    sh  = logging.StreamHandler(); sh.setLevel(logging.INFO);  sh.setFormatter(fmt)
    fh  = logging.FileHandler(log_path);                      fh.setFormatter(fmt)

    logger.addHandler(sh); logger.addHandler(fh)
    return logger

log = setup_logger()

def ensure_includes(code: str, includes: List[str] = ALWAYS_INCLUDE) -> str:
    """
    Ensure a minimal set of standard headers are present.

    Algorithm
    ---------
    1) Parse existing `#include <...>` directives to build a set of present headers.
    2) Compute `missing = includes - present`.
    3) If missing:
       - Insert new directives after the last existing `#include` line,
         or at the top if none exist.
    4) Return the augmented source as string.
    """
        
    present = {m.group(1) for m in re.finditer(r"#include\s+<(.*?)>", code)}
    missing = [h for h in includes if h not in present]
    if not missing:
        return code
    block = "\n" + "\n".join(f"#include <{h}>" for h in missing) + "\n"
    last = list(re.finditer(r"#include.*", code))
    if last:
        idx = last[-1].end()
        return code[:idx] + block + code[idx:]
    return block.lstrip("\n") + code

def normalise_expected(exp: str) -> str:
    """
    Normalize expected output strings.

    Algorithm
    ---------
    - Replace literal backslash-n sequences ("\\n") by real newlines.
    - Strip trailing newline characters to standardize comparison.
    """
    return exp.replace("\\n", "\n").rstrip("\n")

# ---------------------------------------------------------------------------
# GCC Compilation and Execution
# ---------------------------------------------------------------------------
def compile_c(src: Path, exe: Path) -> Tuple[bool, str]:
    """
    Compile a C source with GCC to an executable.

    Algorithm
    ---------
    - Invoke: `gcc -pipe -O1 <src> -o <exe> -lm` with COMPILE_TIMEOUT.
    - On timeout: kill process and report "<compile-timeout>".
    - Return `(ok, stderr_text)` where `ok` is `proc.returncode == 0`.

    Returns
    -------
    (bool, str)
        Success flag and raw stderr (untrimmed) for diagnostics.
    """
    cmd = ["gcc", "-pipe", "-O1", str(src), "-o", str(exe), '-lm']
    log.debug(f"[{src.stem}] GCC-cmd: {' '.join(cmd)}")
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        _, err = proc.communicate(timeout=COMPILE_TIMEOUT)
    except subprocess.TimeoutExpired:
        proc.kill(); proc.wait()
        return False, "<compile-timeout>"
    return proc.returncode == 0, err

def _init_cache_db_once(db_path: Path) -> None:
    """
    Initialize the SQLite cache database exactly once in the main process.

    Algorithm
    ---------
    - Create a file lock `<db>.init.lock` and take an exclusive flock.
    - Open SQLite (timeout=60, autocommit) and set:
        PRAGMA journal_mode=WAL
        PRAGMA synchronous=NORMAL
        PRAGMA wal_autocheckpoint=1000
        PRAGMA busy_timeout=60000
    - Create table `test_cache` if missing:
        PRIMARY KEY (exe_hash, run_to, mem_mb, stack_mb, input)
      to ensure idempotent upserts.
    - Release the flock.

    Rationale
    ---------
    WAL allows concurrent readers/writers across runner processes while keeping
    writer contention low. Busy timeouts and exponential backoff in connectors
    smooth out lock spikes.
    """
    db_path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = db_path.with_suffix(db_path.suffix + ".init.lock")
    fd = os.open(str(lock_path), os.O_CREAT | os.O_RDWR, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        needs_init = (not db_path.exists()) or (db_path.stat().st_size == 0)
        con = sqlite3.connect(str(db_path), timeout=60, isolation_level=None)
        try:
            con.execute("PRAGMA journal_mode=WAL")
            con.execute("PRAGMA synchronous=NORMAL")
            con.execute("""
                CREATE TABLE IF NOT EXISTS test_cache (
                    exe_hash   TEXT NOT NULL,
                    run_to     INTEGER NOT NULL,
                    mem_mb     INTEGER NOT NULL,
                    stack_mb   INTEGER NOT NULL,
                    input      BLOB NOT NULL,
                    rc         INTEGER,
                    stdout     BLOB,
                    stderr     BLOB,
                    ts         INTEGER NOT NULL,
                    PRIMARY KEY (exe_hash, run_to, mem_mb, stack_mb, input)
                )
            """)
            con.execute("PRAGMA wal_autocheckpoint=1000")
            con.execute("PRAGMA busy_timeout=60000")
        finally:
            con.close()
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)

class RunnerPool:
    """
    Thin wrapper around `multiprocessing.Pool` with explicit `close()` semantics.

    Attributes
    ----------
    pool : mp.Pool
        Process pool used for running tests concurrently.
    """
    def __init__(self, size: int):
        self.pool = mp.Pool(processes=size)
    def close(self):
        self.pool.close(); self.pool.join()

def _exe_sha256(p: Path) -> str:
    """
    Compute SHA-256 of an executable file by streaming 1MiB chunks.

    Purpose
    -------
    - Forms part of the cache key to invalidate entries when the binary changes.
    """
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

def _cache_connect(db_path: Path) -> sqlite3.Connection:
    """
    Connect to the cache DB with runtime PRAGMAs and retry/backoff on locks.

    Algorithm
    ---------
    - Attempt to connect with timeout=60 and autocommit.
    - Apply `PRAGMA synchronous=NORMAL`, `PRAGMA busy_timeout=60000`.
    - On 'database is locked' errors, sleep with exponential backoff
      (jittered), up to ~1.2s of app-level wait before deferring to SQLite timeout.
    """
    db_path.parent.mkdir(parents=True, exist_ok=True)
    backoff = 0.05
    for attempt in range(12):
        try:
            con = sqlite3.connect(str(db_path), timeout=60, isolation_level=None)
            con.execute("PRAGMA synchronous=NORMAL")
            con.execute("PRAGMA busy_timeout=60000") 
            return con
        except sqlite3.OperationalError as e:
            if "locked" in str(e).lower():
                time.sleep(backoff + random.random() * 0.05)
                backoff = min(backoff * 2, 0.5)
                continue
            raise
    return sqlite3.connect(str(db_path), timeout=60, isolation_level=None)


def _cache_get(con: sqlite3.Connection, exe_hash: str, run_to: int, mem_mb: int, stack_mb: int, inp: bytes):
    """
    Fetch a cached run (rc, stdout, stderr) for the exact (binary, limits, input).

    Key
    ---
    (exe_hash, run_to, mem_mb, stack_mb, input)
    """
    cur = con.execute(
        "SELECT rc, stdout, stderr FROM test_cache WHERE exe_hash=? AND run_to=? AND mem_mb=? AND stack_mb=? AND input=?",
        (exe_hash, run_to, mem_mb, stack_mb, inp)
    )
    return cur.fetchone()

def _cache_put(con: sqlite3.Connection, exe_hash: str, run_to: int, mem_mb: int, stack_mb: int, inp: bytes, rc: int, out: bytes, err: bytes):
    """
    Upsert a test result into the cache.

    Algorithm
    ---------
    - INSERT with current epoch `ts`.
    - ON CONFLICT (composite PK) UPDATE the (rc, stdout, stderr, ts) fields.
    """
    con.execute(
        "INSERT INTO test_cache (exe_hash, run_to, mem_mb, stack_mb, input, rc, stdout, stderr, ts) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(exe_hash, run_to, mem_mb, stack_mb, input) DO UPDATE SET rc=excluded.rc, stdout=excluded.stdout, stderr=excluded.stderr, ts=excluded.ts",
        (exe_hash, run_to, mem_mb, stack_mb, inp, rc, out, err, int(time.time()))
    )

def _run_single_cached(args):
    """
    Cached single-run worker for use in a multiprocessing pool.

    Parameters
    ----------
    args : Tuple
        (exe, input_bytes, run_timeout, mem_mb, stack_mb, exe_hash, db_path)

    Algorithm
    ---------
    1) Connect to SQLite via `_cache_connect`.
    2) Attempt `_cache_get`; if hit, return stored (stdout, stderr).
    3) If miss:
       - Launch `<exe>` with `stdin=input_bytes`, resource limits via `preexec_fn`.
       - On timeout: return (b"", b"<timeout>") and `rc=124`.
       - Upsert result via `_cache_put`.
    4) Return (stdout_bytes, stderr_bytes).
    """
    exe, inp, run_timeout, mem_mb, stack_mb, exe_hash, db_path = args
    con = _cache_connect(Path(db_path))
    row = _cache_get(con, exe_hash, run_timeout, mem_mb, stack_mb, inp)
    if row is not None:
        rc, out_b, err_b = row
        return (out_b or b""), (err_b or b"")
    import resource, subprocess
    def limit():
        lim = mem_mb << 20
        resource.setrlimit(resource.RLIMIT_AS, (lim, lim))
        resource.setrlimit(resource.RLIMIT_DATA, (lim, lim))
        resource.setrlimit(resource.RLIMIT_STACK, (stack_mb << 20, stack_mb << 20))
    p = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, preexec_fn=limit)
    try:
        out, err = p.communicate(input=inp, timeout=run_timeout)
        rc = p.returncode
    except subprocess.TimeoutExpired:
        p.kill(); p.wait()
        out, err, rc = b"", b"<timeout>", 124
    try:
        _cache_put(con, exe_hash, run_timeout, mem_mb, stack_mb, inp, rc, out, err)
    except Exception as e:
        log.debug(f"[cache] put failed: {e!r}")
    return out, err

def run_tests_parallel_cached_with_pool(pool: RunnerPool, exe: Path, tests: List[Tuple[bytes, str]]) -> Tuple[int, List[Tuple[bytes, str, str]]]:
    """
    Execute tests concurrently with caching and classify failures.

    Algorithm
    ---------
    - Compute `exe_hash`.
    - Query local cache for each test; collect hits immediately.
    - For cache misses, map the remaining tasks over `pool.pool.map(_run_single_cached, ...)`.
    - For each (input, expected):
        * Choose `actual = stderr if non-empty else stdout`.
        * Decode UTF-8 (replace errors), rstrip trailing newline.
        * Compare against `normalise_expected(expected)`.
        * Accumulate `(input, expected, actual)` for mismatches.
    - Return `(num_passed, failing_list)`.

    Returns
    -------
    int
        Number of passed tests.
    list
        Tuples of (input_bytes, expected_str, actual_str) for failures.
    """

    exe_hash = _exe_sha256(exe)
    con = _cache_connect(CACHE_DB)

    pending_idx_args = []
    results = [None] * len(tests)
    for idx, (inp, _exp) in enumerate(tests):
        row = _cache_get(con, exe_hash, RUN_TIMEOUT, MEM_LIMIT_MB, STACK_LIMIT_MB, inp)
        if row is not None:
            rc, out_b, err_b = row
            results[idx] = ((out_b or b""), (err_b or b""))
        else:
            pending_idx_args.append((
                idx,
                (str(exe), inp, RUN_TIMEOUT, MEM_LIMIT_MB, STACK_LIMIT_MB, exe_hash, str(CACHE_DB))
            ))

    if pending_idx_args:
        outs = pool.pool.map(_run_single_cached, [arg for _, arg in pending_idx_args])
        for (idx, _), (out_b, err_b) in zip(pending_idx_args, outs):
            results[idx] = (out_b, err_b)

    failing = []
    for (inp, exp_raw), (out_b, err_b) in zip(tests, results):
        exp = normalise_expected(exp_raw)
        actual_bytes = err_b if err_b else out_b
        if isinstance(actual_bytes, str):
            actual_bytes = actual_bytes.encode("utf-8", "replace")
        act = actual_bytes.decode("utf-8", "replace").rstrip("\n")
        if act != exp:
            failing.append((inp, exp, act))
    return len(tests) - len(failing), failing

# ---------------------------------------------------------------------------
# Failure classification
# ---------------------------------------------------------------------------
def detect_format_errors(failing: List[Tuple[bytes, str, str]]) -> Dict[str, str]:
    """
    Heuristically infer output formatting mistakes from failures.

    Flags
    -----
    - extra_spaces: "ok" | "add" | "rm"
    - leading_zeros: "ok" | "add" | "rm"
    - decimal: "ok" | "to_int" | "to_float"

    Algorithm
    ---------
    - Compare strings with/without spaces to infer surplus/absent spacing.
    - Compare with lstrip('0') on numeric-only strings to spot zero-padding issues.
    - Inspect type-like relations to hint int↔float mismatches (best-effort).
    """

    flags = {"extra_spaces": "ok", "leading_zeros": "ok", "decimal": "ok"}
    for _inp, exp, act in failing:
        if exp == act.replace(" ", ""): # Remove extra spaces
            flags["extra_spaces"] = "rm"
        if act == exp.replace(" ", ""): # Add extra spaces
            flags["extra_spaces"] = "add"
        if (exp.isdigit() and act.lstrip("0").isdigit() and exp == act.lstrip("0")) or (len(act) > len(exp) and act == len(act) * '0' and exp == len(exp) * '0'): # Remove leading zeros, also if only zeros found
            flags["leading_zeros"] = "rm"
        if (act.isdigit() and exp.lstrip("0").isdigit() and act == exp.lstrip("0")) or (len(act) < len(exp) and act == len(act) * '0' and exp == len(exp) * '0'): # Add leading zeros, also if only zeros found
            flags["leading_zeros"] = "add"
        if isinstance(act, float) and isinstance (exp, int) and act == float(exp): # Change output to int
            flags["decimal"] = "to_int"
        if isinstance(exp, float) and isinstance (act, int) and exp == float(int): # Change output to float
            flags["decimal"] = "to_float"

    log.debug(f'flags: {flags}')
    return flags


def detect_logic_errors(failing: List[Tuple[bytes, str, str]]) -> Dict[str, bool]:
    """
    Spot likely logic bugs based on input characteristics.

    Flags
    -----
    - blank_compare: True if some inputs are empty/1-byte and cause failure.
    - unsafe_input : True if inputs contain non-printable bytes, suggesting
      unsafe IO/width handling in C code.
    """
    flags = {"blank_compare": False, "unsafe_input": False}
    for inp, _exp, _act in failing:
        if len(inp) <= 1:
            flags["blank_compare"] = True
        if any(b not in PRINTABLE_BYTES for b in inp):
            flags["unsafe_input"] = True
    return flags

# ---------------------------------------------------------------------------
# Test‑case loaders – LLM, KLEE, combined and golden
# ---------------------------------------------------------------------------

def load_codenet_test(stem: str):
    """
    Load CodeNet-style sample IO: rows where `task == stem` from `ct.csv`.

    Returns
    -------
    List[(stdin_bytes, expected_output)]
    """

    csv_path = csv_path = LLM_TESTS_ROOT / "ct.csv"
    out: List[Tuple[bytes, str]] = []

    with csv_path.open(newline="", encoding="utf-8") as f:
        rdr = csv.DictReader(f)
        for r in rdr:
            if r.get("task") == stem:
                out.append((r.get("input", "").encode("utf-8"), r.get("output", "")))

    return out

def load_llm_tests(stem: str, model: str, codenet_only: bool = False) -> List[Tuple[bytes, str]]:
    """
    Load per-model LLM tests from `<model>.csv`, fallback to CodeNet if none.

    Algorithm
    ---------
    - Optionally skip LLM CSV when `codenet_only=True`.
    - Clean NULs per line for robust CSV parsing.
    - Collect rows where `program == stem`.
    - If empty, call `load_codenet_test` and emit a warning.
    """

    csv_path = LLM_TESTS_ROOT / (model + ".csv")
    csv.field_size_limit(sys.maxsize)

    def clean_iter(f):
        for line in f:
            yield line.replace("\x00", "")

    if not csv_path.exists():
        raise FileNotFoundError(csv_path)
    
    out: List[Tuple[bytes, str]] = []

    if not codenet_only:
        with csv_path.open(newline="", encoding="utf-8") as f:
            clean_file = clean_iter(f)
            rdr = csv.DictReader(clean_file)
            for r in rdr:
                if r.get("program") == stem:
                    out.append((r.get("input", "").encode("utf-8"), r.get("expected_output", "")))

    if len(out) > 0:
        return out
    
    out = load_codenet_test(stem=stem)

    log.warning(f"{len(out)} tests loaded from CodeNet dataset")
    return out


def load_klee_tests(stem: str) -> List[Tuple[bytes, str]]:
    """
    Load KLEE-generated tests from `<stem>/readable_tests/tests.csv`.

    Parsing
    -------
    - `input_hex` → bytes.fromhex(...)
    - `output`    → expected string with trailing `\\n` stripped.
    """
    csv_path = KLEE_TESTS_ROOT / stem / "readable_tests" / "tests.csv"
    if not csv_path.exists():
        return []
    out: List[Tuple[bytes, str]] = []
    with csv_path.open(newline="", encoding="utf-8") as f:
        rdr = csv.DictReader(f)
        for r in rdr:
            inp = bytes.fromhex(r["input_hex"])
            exp = r["output"].rstrip("\n")
            out.append((inp, exp))
    return out


def load_golden_tests(stem: str) -> List[Tuple[bytes, str]]:
    """
    Load consolidated golden tests from `<stem>.csv` under GOLDEN_TESTS_ROOT.

    Robustness
    ----------
    - Cleans embedded NULs for CSV reader.
    - Falls back to `input_readable` when `input_hex` is not valid hex.
    """

    csv_path = GOLDEN_TESTS_ROOT / f"{stem}.csv"

    def clean_iter(f):
        for line in f:
            yield line.replace("\x00", "")

    if not csv_path.exists():
        return []
    tests = []
    with open(csv_path, newline='', encoding='utf-8', errors='replace') as f:
        reader = csv.DictReader(clean_iter(f))
        for row in reader:
            if "input_hex" not in row or "expected_output" not in row:
                continue
            try:
                inp = bytes.fromhex(row["input_hex"])
            except ValueError:
                inp = row.get("input_readable", "").encode("utf-8", "replace")
            tests.append((inp, row["expected_output"].rstrip("\n")))
    return tests

# ---------------------------------------------------------------------------
# Picire‑based reducer
# ---------------------------------------------------------------------------

def reduce_failing(exe: Path, raw_fail: List[Tuple[bytes, str, str]], run_fn: Optional[RunFn] = None) -> List[Tuple[bytes, str]]:
    """
    Minimize failing inputs using delta debugging (Picire) to get sharp cases.

    Algorithm
    ---------
    1) Group failing cases by identical `actual` output; pick one representative
       index per group to avoid redundant minimizations.
    2) For each representative input:
       - Build a runner `InpRunner(bytes, expected)` that maps an index subset
         to a sub-byte-string and returns Outcome.FAIL if the failure persists.
       - Use `picire.DD` to compute a minimal index set preserving failure.
       - Emit `(minimized_bytes, expected)` for each group.
    3) Return list of reduced testcases.

    Notes
    -----
    - If minimization throws (e.g., flaky behavior), log and keep original input.
    """

    log.debug('Picire called')
    groups: Dict[str, List[int]] = {}
    for idx, (inp, _exp, act) in enumerate(raw_fail):
        log.debug(f"idx: {idx}, inp: {inp}, exp: {_exp}, act: {act}")
        groups.setdefault(act, []).append(idx)

    repr_indices = [idxs[0] for idxs in groups.values()]

    reduced: List[Tuple[bytes, str]] = []

    def _exec_once(test_items: List[Tuple[bytes, str]]):
        return run_fn(test_items)
    
    for idx in repr_indices:
        inp, exp, _ = raw_fail[idx]
        log.debug(f"Reducer: Byte Minimization for Index {idx}, exp={exp}")

        class InpRunner:
            def __init__(self, data_bytes: bytes, expected: str):
                self.data = data_bytes
                self.expected = expected

            def __call__(self, cfg: List[int], _env) -> picire.Outcome:
                sub = bytes(self.data[i] for i in cfg)
                passed, failing_list = _exec_once([(sub, self.expected)])
                return picire.Outcome.FAIL if failing_list else picire.Outcome.PASS

        dd = picire.DD(
            InpRunner(inp, exp),
            # default is ZellerSplit #split=picire.config_splitters.BalancedSplit()
        )

        all_positions = list(range(len(inp)))
        minimized_positions = all_positions

        try:
            minimized_positions = dd(all_positions)
        except Exception as e:
            log.error(f"Delta Debugging failed (probably indeterministic test case): {e!r}")

        minimized = bytes(inp[i] for i in minimized_positions)
        reduced.append((minimized, exp))
        log.debug(f"Reducer: Result inp={inp} -> {minimized!r}")

    log.debug(f"Reducer: Reduced tests: {reduced}")
    return reduced

# ---------------------------------------------------------------------------
# Prompt helpers (compiler & test‑fix)
# ---------------------------------------------------------------------------

def unitrans_repair_prompt(code: str, failing: List[Tuple[str, str, str]], errors: str):
    """
    Build a UniTrans-style prompt.

    Strategy
    --------
    - If compile errors are present (`errors`), include only (Input/Expected).
    - Otherwise include a single failing test with (Input/Expected/Actual),
      because UniTrans keeps context short.
    - Ask for a *fixed C code* only.

    Returns
    -------
    str
        Prompt text.
    """

    if not errors:
        failing_txt = "\n".join(
            f"Input:\n{inp}\nExpected:\n{exp}\nActual:\n{act}\n--" for inp, exp, act in failing[:1] # UniTrans only uses one test case bc of context length!
        )
    else:
        failing_txt = "\n".join(
            f"Input:\n{inp}\nExpected:\n{exp}\n--" for inp, exp in failing[:1] # UniTrans only uses one test case bc of context length!
        )
    p = textwrap.dedent(f"""
        Given buggy C code:

        C
        ```c
        {code}
        ```

        Given Test Case  (inputs as Python byte strings):
        {failing_txt}

        {"" if not errors else "Error message: " + errors.strip()}

        {"Fix the buggy C code so that it passes the given test case." if not errors else "Fix the buggy C code according to the given error message"}

        Return only C code.
    """)

    log.debug(f"UniTrans test fix prompt: {p}")
    return p

def hrjr_repair_prompt(code: str, failing: List[Tuple[str, str, str]], test_cases: List[Tuple[str, str]], errors: str):
    """
    Build an HRJR-style prompt combining guidelines and sample test cases.

    Strategy
    --------
    - Provide a block of sample IO.
    - Provide either failing cases (without errors) or compile error text.
    - Request refined C code (no hardcoding), return C only.
    """

    failing_txt = ""

    if not errors:
        failing_txt = "\n".join(
            f"Input:\n{inp}\nExpected:\n{exp}\nActual:\n{act}\n--" for inp, exp, act in failing # Only uses the codenet test case
        )

    test_case = "\n".join(f"Input:\n{i}\nExpected Output:\n{o}\n--" for i, o in test_cases)
    p = textwrap.dedent(f"""
        Refine and rewrite the following C Code based on the
        following guidelines and satisfy the following sample
        test cases without hardcoding inputs.

        SAMPLE TEST CASES (inputs as Python byte strings):
        {test_case}    

        GUIDELINES / FAILING TEST CASES (inputs as Python byte strings):
        {failing_txt if not errors else errors.strip()}

        C CODE
        ```c
        {code}
        ```

        Return only C code.
    """)

    log.debug(f"HRJR test fix prompt: {p}")
    return p

def hrjr_readability_prompt(code: str, test_cases: List[Tuple[str, str, str]]):
    """
    Build a prompt to elicit readability improvements before fixing logic.

    Strategy
    --------
    - Ask for suggestions across readability dimensions,
      then request the fixed C code, constrained by sample tests.
    """

    test_case = "\n".join(f"Input:\n{i}\nExpected Output:\n{o}\n--" for i, o in test_cases)
    p = textwrap.dedent(f"""
        Can you give suggestions to
        improve readability of the following C code based on
        abstraction, modularization, unnecessary code, logical
        segmentation, complexity, comments, naming convention,
        testability and alignment of the following code. Give
        suggestions for each feature separately first. Do not
        fix the code , just provide suggestions.

        C CODE
        ```c
        {code}
        ```

        SAMPLE TEST CASES (inputs as Python byte strings):
        {test_case} 

        GUIDELINES:
        - Choose intuitively understandable variable names

        Now fix the code based on the above guidelines.

        Return only C code.
    """)

    log.debug(f"HRJR readability fix prompt: {p}")
    return p

def prompt_compile_fix(code: str, errors: str) -> str:
    """
    Prompt to fix *only* compiler errors while preserving logic.

    Contents
    --------
    - Embed source under ```c``` fence.
    - Embed GCC stderr under code block.
    - Instruct to return pure C code only.
    """

    return textwrap.dedent(f"""
        The following C program fails to compile with GCC. Fix **only** the
        compiler errors while preserving the logic. Return pure C code only.

        ```c
        {code}
        ```

        GCC says:
        ```
        {errors.strip()}
        ```
    """)

def prompt_test_fix_simple(code: str, cobol: str, failing: List[Tuple[bytes, str, str]]) -> str:
    """
    Simple test-fix prompt that provides source, COBOL reference, and fail list.

    Strategy
    --------
    - Ask for exact behavioral match and mention COBOL quirks (whitespace/zeros).
    - Provide failing (Input/Expected/Actual) tuples.
    - Return C code only.
    """

    failing_txt = "\n".join(
        f"Input:\n{inp}\nExpected:\n{exp}\nActual:\n{act}\n--" for inp, exp, act in failing
    )
    p = textwrap.dedent(f"""
        Act as a C programming expert and as a COBOL migration expert.            

        Below you find a C program that is a translation of the COBOL program I also attached. The translation compiles, but 
        does not pass the test cases derived from the COBOL program. Please analyze line by line for the C program why it does not pass the
        test cases and fix the C program.
                             
        Give me a fixed C translation of the COBOL code that passes all the test cases and matches the output exactly.

        Please also consider different input handlings of the COBOL program and additional zeros or whitespaces introduced by the COBOL program.

        C
        ```c
        {code}
        ```

        COBOL
        ```cobol
        {cobol}
        ```

        Failing Cases
        {failing_txt}

        Return only C code.
    """)

    log.debug(f"Simple test fix prompt: {p}")
    return p

def prompt_test_fix(code: str, cobol: str, failing: List[Tuple[bytes, str, str]],
                    fmt_flags: Dict[str, bool], logic_flags: Dict[str, bool]) -> str:
    """
    Targeted test-fix prompt with dynamic guidance derived from failure heuristics.

    Algorithm
    ---------
    - Deduplicate failing inputs by a printable projection to keep context small.
    - Construct two guidance blocks:
        A) Formatting adjustments (spaces/zeros/int-float) if required.
        B) Logic adjustments (blank input behavior, safe/bounded IO).
    - Embed current C and failing cases (as Python byte strings).
    - Ask to `#include` all used headers and return C only.
    """
    prettyfiy = False
    seen, simp = set(), []
    for inp, exp, act in failing:
        pretty = ''.join(c if c in VALID_CHARS else '.' for c in inp.decode('ascii', 'replace'))
        if pretty not in seen:
            seen.add(pretty); simp.append((pretty if prettyfiy else inp, exp, act)) # change inp to pretty if desired
    failing_txt = "\n".join(f"Input:\n{i}\nExpected:\n{e}\nActual:\n{a}\n--" for i, e, a in simp)

    stage_a, stage_b = [], []
    if fmt_flags.get('extra_spaces'):
        if fmt_flags["extra_spaces"] != "ok":
            stage_a.append(f"* {'Remove surplus spaces from the produced output' if fmt_flags.get('extra_spaces') == 'rm' else 'Add surplus spaces to the produced output as specified in the attached test case'}, while preserving logic.")
    if fmt_flags.get('leading_zeros'):
        if fmt_flags["leading_zeros"] != "ok":
            stage_a.append(f"* {'Strip leading zeros from numeric outputs' if fmt_flags.get('leading_zeros') == 'rm' else 'Add leading zeros to numeric outputs as specified in the attached test case'}, keeping numerical correctness.")
    if fmt_flags.get('decimal'):
        if fmt_flags["decimal"] != "ok":
            stage_a.append(f"* The output needs to be {'an integer' if fmt_flags.get('decimal') == 'to_int' else 'a floating point number'}.")
    if logic_flags.get("blank_compare"):
        stage_b.append("* Initialise every user‑modifiable string to a default and make sure that the code continues as if there was an input – this mimics COBOL behaviour.")
    if logic_flags.get("unsafe_input"):
        stage_b.append("* Replace unsafe reads with width‑bounded, safe functions (e.g. fgets, scanf with length) so inputs like 0x03 or spaces are handled gracefully.")

    dyn = "".join([
        "\n".join(["Please include the following changes regarding formatting: ", *stage_a]) if stage_a else "",
        "\n\n" if stage_a and stage_b else "",
        "\n".join(["Please include the following changes regarding logic: ", *stage_b]) if stage_b else ""
    ]) or "(No special constraints – just make the tests pass.)"

    prompt = textwrap.dedent(f"""
        Act as a C programming expert.
                           
        Below you find a C program that is a translation of a COBOL program. The code compiles, but 
        does not pass the test cases below. Please analyze line by line for the C program why it does not pass the
        test cases and fix the C program.

        Always `#include` every standard header you use.
                             
        {dyn}                     

        ```c
        {code}
        ```

        {'' if prettyfiy else 'Below are failing test cases, inputs as Python byte strings.'}
        {failing_txt}
        
        Return only C code.
    """)

    log.debug(f"Test fix prompt: {prompt}")

    return prompt

# ---------------------------------------------------------------------------
# LLM helper
# ---------------------------------------------------------------------------
def init_client(is_chatgpt: bool):
    """
    Initialize OpenAI-compatible SDK client.

    Behavior
    --------
    - `is_chatgpt=True` → use `OPENAI_API_KEY`.
    - otherwise         → use `OPENROUTER_API_KEY` and base_url to OpenRouter.

    Raises
    ------
    RuntimeError if the needed key is missing.
    """
    key = "OPENAI_API_KEY" if is_chatgpt else "OPENROUTER_API_KEY"
    api_key = os.getenv(key)
    if not api_key:
        raise RuntimeError(f"Missing {key}")
    if is_chatgpt:
        return OpenAI(api_key=api_key)
    return OpenAI(api_key=api_key, base_url="https://openrouter.ai/api/v1")

def ask_llm(prompt: str, model_path: str, file_path: Path) -> str:
    """
    Dispatch an LLM request to either OpenRouter or ChatGPT variant.

    Algorithm
    ---------
    - If 'gpt' not in `model_path`, map slug → full model via MODEL_MAP and
      call `openrouter_translate(...)`.
    - Else create ChatGPT client via `init_client(True)` and call
      `chatgpt_translate(...)`.
    - Log model, program stem, and prompt size for traceability.

    Returns
    -------
    str
        Extracted C code (fences stripped, includes may be added later).
    """

    if model_path.find('gpt') == -1:
        full_model = MODEL_MAP[model_path]
        log.info(f"[{file_path.stem}] LLM-OpenRouter → {full_model} (chars={len(prompt)})")
        return openrouter_translate(prompt, file_path, full_model, log)
    else:
        chatgpt_client = init_client(True)
        log.info(f"[{file_path.stem}] LLM-ChatGPT → {model_path} (chars={len(prompt)})")
    return chatgpt_translate(chatgpt_client, prompt, file_path, model_path, log)

# ---------------------------------------------------------------------------
# CSV helper
# ---------------------------------------------------------------------------

def open_results_writer() -> Tuple[csv.writer, "io.TextIOWrapper"]:
    """
    Open (append) the global results CSV and write header if file is new.

    Returns
    -------
    (writer, handle)
        CSV writer and the underlying text file handle (caller flushes/closes).
    """
    RESULTS_CSV.parent.mkdir(parents=True, exist_ok=True)
    file_is_new: bool = not RESULTS_CSV.exists()

    csv_file_handle = RESULTS_CSV.open("a", newline="")
    csv_writer = csv.writer(csv_file_handle)

    if file_is_new:
        csv_writer.writerow([
            "file", "model", "config", "stage", "passed", "total",
            "klee_passed", "klee_total", "llm_passed", "llm_total", "notes", "golden_passed", "golden_total", "best"
        ])
        csv_file_handle.flush()

    return csv_writer, csv_file_handle


def csv_write_flush(w: csv.writer, fh, row: List[str]):
    """
    Write a row and immediately flush to ensure durability across crashes.
    """
    w.writerow(row)
    fh.flush()

def _open_results_writer_for_path(csv_path: Path) -> Tuple[csv.writer, "io.TextIOWrapper"]:
    """
    Like `open_results_writer`, but for an arbitrary path (used per-config).

    Behavior
    --------
    - Creates parent dirs.
    - Appends, writing header if the file did not exist previously.
    """
        
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    file_is_new = not csv_path.exists()
    fh = csv_path.open("a", newline="", encoding="utf-8")
    w = csv.writer(fh)
    if file_is_new:
        w.writerow([
            "file", "model", "config", "stage", "passed", "total",
            "klee_passed", "klee_total", "llm_passed", "llm_total",
            "notes", "golden_passed", "golden_total", "best"
        ])
        fh.flush()
    return w, fh

# ---------------------------------------------------------------------------
# Core per‑file processing
# ---------------------------------------------------------------------------
def process_c_file(c_path: Path,
                   model_dir: Path,
                   csv_writer: csv.writer,
                   csv_file_handle,
                   configuration_name: str,
                   configuration: dict) -> None:
    
    """
    Process one C source end-to-end under a single model directory and config.

    High-Level Algorithm
    --------------------
    1) **Setup**
       - Derive `program_stem`, load corresponding COBOL source.
       - Create temp workdir; copy source to a temp C file.
       - Build runner pool and `run_fn` (cached parallel execution).
       - Load test suites: LLM tests (per model), KLEE tests, and golden tests.
       - Initialize result containers and 'best so far'.

    2) **Stage 'compiling'**
       - Try to compile; on failure, prompt LLM with GCC stderr up to
         MAX_COMPILER_FIXES. If still failing, mark stage as `compile-failed`.
       - If success, run combined suite and record metrics; set initial "best".

    3) **LLM/Strategy Phases**
       Depending on `configuration`:
       - **LLM stages (v1, v2, v3):**
         * Select active tests (configurable: llm/klee/both).
         * If all active pass, skip stage.
         * Otherwise, prompt a *simple* test-fix over the last good code and
           failing cases; write patch and try to compile.
         * If compile fails, roll back to last good code and copy prior metrics.
         * If compile succeeds, run metrics; update result row and possibly
           update "best so far". If worse, roll back immediately.
       - **Reduction stage (v3):**
         * Run active tests; if passing, skip.
         * **A) Formatting fix**: infer format flags via `detect_format_errors`
           and prompt targeted fix. Attempt compile (with limited retry loop).
           Record metrics; keep improved version only.
         * **B) Logic reduction**: If still failing, reduce failures via
           `reduce_failing` (Picire) and infer `detect_logic_errors`, then
           prompt targeted logic fix. Attempt compile with retry. Record metrics.
         * Choose the better of A/B as final v3 row (and update best if ≥).

       - **UniTrans/HRJR modes**:
         * Specialized mini-pipelines (`run_unitrans`, `run_hrjr`) that combine
           compile/test checks and tailored prompts across three iterations,
           with early exit when all active tests pass.

    4) **Persist & CSV**
       - After each stage, call `save_stage` to snapshot current source under
         `/repaired/<config>/<model>/<stage>/<file.c>`.
       - Finally, emit rows for stages [compiling, v1, v2, v3] with
         pass/fail metrics per suite (klee/llm/golden), annotation, and
         boolean `best`.

    Key Dataflow
    ------------
    - `last_compiling_success_code`: the rollback anchor; only updated when a
      stage strictly improves the total pass count.
    - `best_passed_total/best_stage_name`: track globally best stage.

    Failure Isolation
    -----------------
    - Every LLM-produced source is compiled and executed in a temp directory.
    - On regressions, the system reverts to the last good snapshot before
      proceeding to next stages.

    Side Effects
    ------------
    - Writes multiple snapshots to the REPAIRED_ROOT tree.
    - Appends results to CSV via the provided writer+handle.
    """

    # -------------------------------------------------------- #
    # 1) Preparation and Paths
    # -------------------------------------------------------- #
    program_stem: str = c_path.stem
    llm_model_name: str = model_dir.name

    log.info(f"[{program_stem}] === Start – Configuration='{configuration_name}' "
             f"Model='{llm_model_name}' ===")

    cobol_source_code: str = (COBOL_ROOT / f"{program_stem}.cob").read_text(encoding="utf-8")

    temporary_directory: Path = Path(tempfile.mkdtemp(prefix=f"merge_{program_stem}_"))
    temporary_c_path:    Path = temporary_directory / c_path.name
    shutil.copy(c_path, temporary_c_path)

    executable_path: Path = temporary_directory / f"{program_stem}_bin"

    runner_pool = RunnerPool(POOL_SIZE)
    run_fn: RunFn = make_run_fn(executable_path, runner_pool)

    # -------------------------------------------------------- #
    # 2) Load Test Cases                                       
    # -------------------------------------------------------- #
    llm_tests_list   = load_llm_tests(program_stem, llm_model_name)
    klee_tests_list  = load_klee_tests(program_stem)
    combined_total_suite = llm_tests_list + klee_tests_list
    total_test_count = len(combined_total_suite)

    golden_tests_list = load_golden_tests(program_stem)

    log.debug(f"[{program_stem}] Test Case Statistics: "
              f"LLM={len(llm_tests_list)}, KLEE={len(klee_tests_list)}, "
              f"Total={total_test_count}")

    # -------------------------------------------------------- #
    # 3) Results Container
    # -------------------------------------------------------- #
    # Mapping: stage_name -> (passed_total, note, passed_klee, passed_llm, passed_golden)
    results_dict: Dict[str, Tuple[int, str, int, int, int]] = {}

    best_stage_name:   str = "compiling"
    best_passed_total: int = -1
    last_compiling_success_code: str = temporary_c_path.read_text()

    # -------------------------------------------------------- #
    # 4) Helpers
    # -------------------------------------------------------- #
    def select_tests_for_stage(stage_key: str) -> List[Tuple[bytes, str]]:
        """
        Select the active test set for a given stage based on the configuration.

        Parameters
        ----------
        stage_key : str
            Logical stage identifier used to look up the selector in the
            current `configuration`. Typically "llm" or "reduction".
            Fallback order in config is:
                configuration["stage_tests"][stage_key]
            else configuration["test_selection"] (defaults to "both").

        Returns
        -------
        List[Tuple[bytes, str]]
            Ordered list of (stdin_bytes, expected_output_str) pairs.

        Algorithm
        ---------
        1) Read the selector for `stage_key`:
        - "klee" → use `klee_tests_list`
        - "llm"  → use `llm_tests_list`
        - "both" (default) → concatenate `llm_tests_list + klee_tests_list`
        2) Emit debug logs stating selector and resulting test count.
        3) Return the materialized test list (no copies of byte buffers are made).

        Notes
        -----
        - This function does *not* filter or deduplicate; it assumes prior loaders
        produced the desired order/content.
        - Selection affects the scope of LLM-driven fixes and reduction passes.
        """

        selector: str = configuration.get("stage_tests", {}) \
                                  .get(stage_key,
                                       configuration.get("test_selection", "both"))

        if selector == "klee":
            active_tests = klee_tests_list
        elif selector == "llm":
            active_tests = llm_tests_list
        else:  # 'both'
            active_tests = llm_tests_list + klee_tests_list

        log.debug(f"[{program_stem}] Test Selection Stage='{stage_key}': "
                  f"{selector} → {len(active_tests)} Cases")
        log.debug(f"Active Tests: {active_tests}")
        return active_tests

    def collect_metrics() -> Tuple[int, int, int, int]:
        """
        Execute the current executable against all suites and collect pass counts.

        Returns
        -------
        Tuple[int, int, int, int]
            (passed_total, passed_klee, passed_llm, passed_golden)

        Algorithm
        ---------
        - Run `run_fn` on the *combined* test suite (LLM + KLEE) to get `passed_total`.
        - Run `run_fn` on each subset individually when non-empty:
            * `klee_tests_list` → `passed_klee`, else 0
            * `llm_tests_list`  → `passed_llm`,  else 0
        - If available, run `run_fn` on `golden_tests_list` → `passed_golden`, else 0.
        - Each `run_fn` call engages the cached, resource-limited parallel runner.

        Side Effects
        ------------
        - None, beyond runner cache updates in SQLite.
        """
        passed_total, _ = run_fn(combined_total_suite)
        passed_klee  = run_fn( klee_tests_list)[0] if klee_tests_list else 0
        passed_llm   = run_fn(llm_tests_list)[0]  if llm_tests_list  else 0
        passed_golden = run_fn( golden_tests_list)[0] if golden_tests_list else 0

        return passed_total, passed_klee, passed_llm, passed_golden

    def compile_current_source() -> Tuple[bool, str]:
        """
        Compile the temporary C source to the stage's executable path.

        Returns
        -------
        (bool, str)
            - Success flag: True if GCC returned 0.
            - `stderr_output`: full GCC stderr text (used for LLM compile prompts).

        Algorithm
        ---------
        1) If an old executable exists at `executable_path`, delete it to avoid
        stale runs after failed builds.
        2) Call `compile_c(temporary_c_path, executable_path)` (timeout-bound).
        3) Log concise success/failure; return (ok, stderr_text).

        Failure Modes
        -------------
        - If GCC times out, `(False, "<compile-timeout>")` is returned.
        """
        if executable_path.exists():
            executable_path.unlink()
        success, stderr_output = compile_c(temporary_c_path, executable_path)
        if success:
            log.debug(f"[{program_stem}] GCC OK")
        else:
            log.debug(f"[{program_stem}] GCC ERROR:\n{stderr_output}")
        return success, stderr_output
    
    def recompile_reduction_stage() -> bool:
        """
        Retry-limited compile-fix loop used during the reduction stage.

        Returns
        -------
        bool
            True if the *entire* retry budget was exhausted without a successful
            compile (i.e., compilation failed completely); otherwise False.

        Algorithm
        ---------
        For up to `MAX_STAGE_COMPILE_FIXES` attempts:
        1) Try `compile_current_source()`. If it succeeds → break, return False.
        2) If it fails and budget remains:
            - Build a `prompt_compile_fix` with the current source and GCC errors.
            - Ask the LLM (`ask_llm`) for a *minimal* compile fix (C only).
            - Write the patch through `ensure_includes` into `temporary_c_path`.
        If all attempts fail, return True (caller must roll back to last good code).

        Rationale
        ---------
        - Reduction can introduce small edits that invalidate compilation; this
        local loop attempts to auto-heal without perturbing earlier stages.
        """
        compile_failed_completely = False
        for retries in range(MAX_STAGE_COMPILE_FIXES + 1):
            compile_ok, gcc_errors = compile_current_source()
            if compile_ok:
                break

            if retries == MAX_STAGE_COMPILE_FIXES:
                compile_failed_completely = True
                break

            retry_patch = ask_llm(
                prompt_compile_fix(temporary_c_path.read_text(), gcc_errors),
                llm_model_name,
                c_path
            )
            temporary_c_path.write_text(ensure_includes(retry_patch), encoding="utf-8")

        return compile_failed_completely

    # -------------------------------------------------------- #
    # 5) Stage: Compiling                                      
    # -------------------------------------------------------- #
    def stage_compiling() -> bool:
        """
        Stage 'compiling': establish a compiling baseline and initial metrics.

        Returns
        -------
        bool
            True if a compiling baseline was established (possibly with LLM
            compile fixes); False if compilation could not be achieved.

        Algorithm
        ---------
        1) Try to compile the current source.
        2) On failure, prompt the LLM with `prompt_compile_fix` and apply patches,
        for up to `MAX_COMPILER_FIXES` attempts.
        3) If still failing:
            - Record "compiling" result as `(0, 'compile-failed', 0, 0, 0)` and
            abort stage with False.
        Else:
            - Run `collect_metrics()` and store the row in `results_dict['compiling']`.
            - Set global anchors:
                * `best_passed_total = passed_total`
                * `last_compiling_success_code = temporary_c_path.read_text()`
            - Log summary and return True.

        Invariants
        ----------
        - `last_compiling_success_code` becomes the rollback baseline for later
        LLM stages. It is only overwritten by strictly better stages.
        """
        nonlocal best_passed_total, last_compiling_success_code
        log.info(f"[{program_stem}] Stage 'compiling' begins")

        for attempt_index in range(MAX_COMPILER_FIXES + 1):
            compiled_ok, gcc_errors = compile_current_source()
            if compiled_ok:
                break

            if attempt_index == MAX_COMPILER_FIXES:
                log.error(f"[{program_stem}] GCC Fix Retries Exhausted – "
                          f"Stage 'compiling' failed")
                results_dict["compiling"] = (0, "compile-failed", 0, 0, 0)
                return False

            llm_patch = ask_llm(
                prompt_compile_fix(temporary_c_path.read_text(), gcc_errors),
                llm_model_name,
                c_path
            )
            temporary_c_path.write_text(ensure_includes(llm_patch), encoding="utf-8")
            log.debug(f"[{program_stem}] LLM Patch (Compile Fix) applied")

        passed_total, passed_klee, passed_llm, passed_golden = collect_metrics()
        results_dict["compiling"] = (passed_total, "", passed_klee, passed_llm, passed_golden)

        best_passed_total           = passed_total
        last_compiling_success_code = temporary_c_path.read_text()

        log.info(f"[{program_stem}] compiling: {passed_total}/{total_test_count} tests passed")
        return True

    # -------------------------------------------------------- #
    # 6) Stage: LLM (v1 & v2)                                  
    # -------------------------------------------------------- #
    def run_unitrans():
        """
        Execute the three-iteration UniTrans strategy (v1..v3).

        Behavior
        --------
        - Operates with a compact failing context (at most one failing test in
        prompts) to keep the LLM input within short contexts, per UniTrans style.
        - If the currently selected tests for the stage all pass, short-circuit
        v1..v3 by copying the baseline results and annotating 'skip-all-active-passed'.

        Algorithm
        ---------
        1) Establish 'compiling' metrics if possible (or mark compile-failed).
        2) For iteration in {1,2,3}:
            a) If the program compiles:
                - Run selected tests; build a `unitrans_repair_prompt` with
                    *failing_selected* (one item).
                Else:
                - Build a compile-fix flavored prompt with `gcc_errors`.
                - Ask LLM and write patch via `ensure_includes`.
                - Attempt compilation; if it fails, mark the stage as 'compile-failed'.
                - If it compiles:
                    * Run full `collect_metrics()`.
                    * Compare with previous stage total; annotate Δ±d.
                    * If selected tests all pass, pre-fill remaining v-stages with
                    'skip-all-active-passed' and exit early.

        Outputs
        -------
        - Fills `results_dict['compiling'|'v1'|'v2'|'v3']` with metrics and notes.
        - Leaves `best_stage_name` set to 'v3' for bookkeeping symmetry.
        """
        nonlocal program_stem, best_stage_name
        log.info(f"[{program_stem}] UniTrans starts")

        best_stage_name = "v3"

        active_tests_for_stage = select_tests_for_stage("llm")

        compiled_ok, gcc_errors = compile_current_source()
        if not compiled_ok:
            results_dict["compiling"] = (0, "compile-failed", 0, 0, 0)
        else:
            passed_selected, failing_selected = run_fn( active_tests_for_stage)
            passed_total, passed_klee, passed_llm, passed_golden = collect_metrics()
            results_dict["compiling"] = (passed_total, "", passed_klee, passed_llm, passed_golden)

            if passed_selected == len(active_tests_for_stage):
                note = "skip-all-active-passed"
                for st in ("v1", "v2", "v3"):
                    results_dict[st] = (passed_total, note, passed_klee, passed_llm, passed_golden)
                log.info(f"[{program_stem}] UniTrans: alle active tests passing – "
                        f"{passed_total}/{total_test_count}")
                return

        for iteration in range(1, 4):
            stage_name = f"v{iteration}"
            log.info(f"[{program_stem}] Stage '{stage_name}' (UniTrans) starts")

            compiled_ok, gcc_errors = compile_current_source()

            if compiled_ok:
                passed_selected, failing_selected = run_fn( active_tests_for_stage)
                log.debug(f"[{program_stem}] '{stage_name}': "
                        f"{passed_selected}/{len(active_tests_for_stage)} selected tests OK")
                prompt = unitrans_repair_prompt(
                    temporary_c_path.read_text(encoding="utf-8"),
                    failing_selected,
                    None
                )
            else:
                prompt = unitrans_repair_prompt(
                    temporary_c_path.read_text(encoding="utf-8"),
                    active_tests_for_stage,
                    gcc_errors
                )

            llm_patch = ask_llm(prompt, llm_model_name, c_path)
            temporary_c_path.write_text(ensure_includes(llm_patch), encoding="utf-8")

            patched_ok, _ = compile_current_source()
            if not patched_ok:
                results_dict[stage_name] = (0, "compile-failed", 0, 0, 0)
            else:
                passed_total, passed_klee, passed_llm, passed_golden = collect_metrics()

                prev_key = "compiling" if iteration == 1 else f"v{iteration-1}"
                prev_total = results_dict.get(prev_key, (0, "", 0, 0, 0))[0]
                delta = passed_total - prev_total
                note = f"Δ{delta:+d}"
                results_dict[stage_name] = (passed_total, note, passed_klee, passed_llm, passed_golden)

                if active_tests_for_stage:
                    sel_passed, _ = run_fn( active_tests_for_stage)
                    if sel_passed == len(active_tests_for_stage):
                        for leftover in range(iteration + 1, 4):
                            results_dict[f"v{leftover}"] = (passed_total, "skip-all-active-passed",
                                                            passed_klee, passed_llm, passed_golden)
                        log.info(f"[{program_stem}] UniTrans: all active tests passing – "
                                f"{passed_total}/{total_test_count}")
                        return

            log.info(f"[{program_stem}] '{stage_name}': "
                    f"{results_dict[stage_name][0]}/{total_test_count} ({results_dict[stage_name][1]})")

        log.info(f"[{program_stem}] UniTrans finished – v3={results_dict['v3'][0]}/{total_test_count}")

    def run_hrjr():
        """
        Execute the three-iteration HRJR strategy (v1..v3): repair → readability → repair.

        Differences vs. UniTrans
        ------------------------
        - Uses CodeNet sample test cases as guidance.
        - Iteration pattern:
            v1: repair against selected samples
            v2: readability-focused prompt (then code emission)
            v3: repair again against selected samples

        Algorithm
        ---------
        1) As in UniTrans, establish 'compiling' metrics (or compile-failed).
        2) For iteration in {1,2,3}:
            - If iteration != 2:
                * If compiles, run selected tests and prompt with
                `hrjr_repair_prompt` using failing list + sample tests.
                * Otherwise, include GCC errors in the prompt.
            Else (iteration == 2):
                * Use `hrjr_readability_prompt` to improve structure first.
            - Ask LLM → write patch with `ensure_includes`.
            - Try to compile; on success, collect metrics and annotate Δ.
            - If selected tests all pass, short-circuit remaining stages.

        Outputs
        -------
        - Populates `results_dict['v1'|'v2'|'v3']` and logs progress.
        """
        nonlocal program_stem, best_stage_name
        log.info(f"[{program_stem}] HRJR starts")

        best_stage_name = "v3"

        active_tests_for_stage = load_codenet_test(program_stem)

        compiled_ok, gcc_errors = compile_current_source()
        if not compiled_ok:
            results_dict["compiling"] = (0, "compile-failed", 0, 0, 0)
        else:
            passed_selected, failing_selected = run_fn( active_tests_for_stage)
            passed_total, passed_klee, passed_llm, passed_golden = collect_metrics()
            results_dict["compiling"] = (passed_total, "", passed_klee, passed_llm, passed_golden)

            if passed_selected == len(active_tests_for_stage):
                note = "skip-all-active-passed"
                for st in ("v1", "v2", "v3"):
                    results_dict[st] = (passed_total, note, passed_klee, passed_llm, passed_golden)
                log.info(f"[{program_stem}] HRJR: all active tests passing – "
                        f"{passed_total}/{total_test_count}")
                return

        for iteration in range(1, 4):
            stage_name = f"v{iteration}"
            log.info(f"[{program_stem}] Stage '{stage_name}' (HRJR) starts")

            prompt = ""

            if iteration != 2:
                log.info(f"[{program_stem}] Stage HRJR repair {iteration % 2} starts")
                compiled_ok, gcc_errors = compile_current_source()

                if compiled_ok:
                    sel_passed, sel_failing = run_fn( active_tests_for_stage)
                    log.debug(f"[{program_stem}] '{stage_name}': "
                            f"{sel_passed}/{len(active_tests_for_stage)} selected tests OK")
                    prompt = hrjr_repair_prompt(
                        temporary_c_path.read_text(encoding="utf-8"),
                        sel_failing,
                        active_tests_for_stage,
                        None
                    )
                else:
                    prompt = hrjr_repair_prompt(
                        temporary_c_path.read_text(encoding="utf-8"),
                        None,
                        active_tests_for_stage,
                        gcc_errors
                    )
            else:
                prompt = hrjr_readability_prompt(
                    temporary_c_path.read_text(encoding="utf-8"),
                    active_tests_for_stage
                )

            llm_patch = ask_llm(prompt, llm_model_name, c_path)
            temporary_c_path.write_text(ensure_includes(llm_patch), encoding="utf-8")

            patched_ok, _ = compile_current_source()
            if not patched_ok:
                results_dict[stage_name] = (0, "compile-failed", 0, 0, 0)
            else:
                passed_total, passed_klee, passed_llm, passed_golden = collect_metrics()

                prev_key = "compiling" if iteration == 1 else f"v{iteration-1}"
                prev_total = results_dict.get(prev_key, (0, "", 0, 0, 0))[0]
                delta = passed_total - prev_total
                note = f"Δ{delta:+d}"
                results_dict[stage_name] = (passed_total, note, passed_klee, passed_llm, passed_golden)

                if active_tests_for_stage:
                    sel_passed, _ = run_fn( active_tests_for_stage)
                    if sel_passed == len(active_tests_for_stage):
                        for leftover in range(iteration + 1, 4):
                            results_dict[f"v{leftover}"] = (passed_total, "skip-all-active-passed",
                                                            passed_klee, passed_llm, passed_golden)
                        log.info(f"[{program_stem}] HRJR: all active tests passing – "
                                f"{passed_total}/{total_test_count}")
                        return

            log.info(f"[{program_stem}] '{stage_name}': "
                    f"{results_dict[stage_name][0]}/{total_test_count} ({results_dict[stage_name][1]})")

        log.info(f"[{program_stem}] HRJR finished – v3={results_dict['v3'][0]}/{total_test_count}")

    def stage_llm(stage_name: str) -> None:
        """
        Generic LLM stage (v1/v2/v3): test-fix over the *last good compiling* source.

        Parameters
        ----------
        stage_name : str
            "v1", "v2", or "v3".

        Algorithm
        ---------
        1) Map `stage_name` to its predecessor ("compiling"→"v1"→"v2"→"v3") for Δ.
        2) Select active tests for the stage (via `select_tests_for_stage("llm")`).
        - If none, copy 'compiling' row and mark "no-tests".
        3) Run the active tests:
        - If all pass, collect full metrics and mark "skip-all-llm".
        - Else:
            a) Build `prompt_test_fix_simple` using:
                    * `last_compiling_success_code` as baseline source,
                    * `cobol_source_code` as spec,
                    * failing tuples as evidence.
            b) Ask LLM and write patch via `ensure_includes`.
            c) Try to compile:
                    - On failure: roll back to `last_compiling_success_code`,
                    restore the previous executable, and copy previous metrics
                    with note "compile-failed".
                    - On success: run `collect_metrics()`, compute Δ against the
                    predecessor; update results for this stage.
                    - If Δ>0: update `best_passed_total`, `best_stage_name`, and
                    refresh `last_compiling_success_code` to the patched code.
                    - If Δ≤0: roll back source and executable to the last good state.

        Invariants
        ----------
        - The code snapshot used for later stages is *always* the best-so-far
        compiling version unless a stage strictly improves it.
        """
        nonlocal best_passed_total, best_stage_name, last_compiling_success_code

        # Mapping between stage and earlier stage
        stages = ("compiling", "v1", "v2", "v3")
        prev_map = {curr: prev for prev, curr in zip(stages, stages[1:])}

        log.info(f"[{program_stem}] Stage '{stage_name}' starts")

        # Collect active tests for stage
        active_tests_for_stage = select_tests_for_stage("llm")

        # If no active tests present, skip stage and copy results from compiling stage
        if not active_tests_for_stage:
            base_row = results_dict["compiling"]
            results_dict[stage_name] = (base_row[0], "no-tests",
                                        base_row[2], base_row[3], base_row[4])
            log.info(f"[{program_stem}] '{stage_name}' skipped- no tests")
            return

        # Check which tests are failing
        passed_selected, failing_selected = run_fn( active_tests_for_stage)

        if configuration_name == "always_red":
            passed_selected, failing_selected = run_fn(reduce_failing(executable_path, failing_selected, run_fn=run_fn))
            
        log.debug(f"[{program_stem}] '{stage_name}': " f"{passed_selected}/{len(active_tests_for_stage)} selected tests OK")

        # If all tests pass, skip stage
        if passed_selected == len(active_tests_for_stage):
            total, pk, pl, pg = collect_metrics()
            results_dict[stage_name] = (total, "skip-all-llm", pk, pl, pg)
            log.info(f"[{program_stem}] '{stage_name}' skipped – "
                     f"all stage tests passing")
            return

        # Ask LLM to fix last compiling code
        llm_prompt = prompt_test_fix_simple(
            last_compiling_success_code,
            cobol_source_code,
            failing_selected
        )
        llm_patch = ask_llm(llm_prompt, llm_model_name, c_path)
        temporary_c_path.write_text(ensure_includes(llm_patch), encoding="utf-8") # LLM fix is saved

        if not compile_current_source()[0]: # LLM fix is compiled
            log.error(f"[{program_stem}] '{stage_name}' could not be compiled – "
                      "Rollback to last runnable version")
            temporary_c_path.write_text(last_compiling_success_code, encoding="utf-8") # Roll back to the last successful source in tmp_c
            compile_current_source() # Recreate old executable

            base_row = results_dict[prev_map.get(stage_name)]
            results_dict[stage_name] = (base_row[0], "compile-failed",
                                        base_row[2], base_row[3], base_row[4])
            return

        passed_total, passed_klee, passed_llm, passed_golden = collect_metrics() # Collect metrics of the LAST src/tmp_c 
        previous_total = results_dict[prev_map.get(stage_name)][0]
        delta = passed_total - previous_total
        note  = f"Δ+{delta}" if delta else "Δ0"

        results_dict[stage_name] = (passed_total, note, passed_klee, passed_llm, passed_golden)

        if passed_total > best_passed_total: # Only overwrite best stuff incl. last good src (from tmp_c) if fix makes it better than before
            best_passed_total      = passed_total
            best_stage_name        = stage_name
            last_compiling_success_code = temporary_c_path.read_text()
        else: # If worse, reset tmp_c to last good and recreate old exe: If f.ex. v1 is worse than compiling, v2 will take compiling stage src as baseline
            temporary_c_path.write_text(last_compiling_success_code, encoding="utf-8")
            compile_current_source()

        log.info(f"[{program_stem}] '{stage_name}': "
                 f"{passed_total}/{total_test_count} (Δ={delta})")

    # -------------------------------------------------------- #
    # 7) Stage: Reduction (v3)                                 
    # -------------------------------------------------------- #
    def stage_reduction(stage_name: str) -> None:
        """
        Reduction stage (v3): two-phase targeted repair after heuristic analysis.

        Parameters
        ----------
        stage_name : str
            Typically "v3" when reduction replaces a generic LLM v3 step.

        Algorithm
        ---------
        0) Determine predecessor for Δ-comparison and select active tests
        via `select_tests_for_stage("reduction")`. If none → copy predecessor.

        A) Formatting pass ("v.a")
        1) Run active tests to obtain `failing_fmt`.
        2) If none failing → copy predecessor, mark "all-passing", return.
        3) Derive `format_flags = detect_format_errors(failing_fmt)`.
        4) If any flag != "ok":
            - Build `prompt_test_fix` with formatting guidance (no logic flags).
            - Ask LLM, write patch (ensure includes).
            - Attempt compile with `recompile_reduction_stage()`:
                    * On complete failure: roll back to `last_compiling_success_code`.
        5) Collect metrics and store as `results_dict["v.a"]`
            (note: "fmt" or "skip-fmt").
        6) If improved vs. best: update `last_compiling_success_code` and best;
            else roll back to last good and recompile it.

        B) Logic pass ("v.b")
        1) Re-run active tests; if still failing:
            - Reduce failing set via `reduce_failing` (Picire).
            - Derive `logic_flags = detect_logic_errors(reduced_tests)`.
            - Build `prompt_test_fix` with logic guidance (no format flags).
            - Ask LLM, apply patch, and attempt compile with
                `recompile_reduction_stage()`; roll back on complete failure.
        2) Collect metrics and store as `results_dict["v.b"]` (note: "logic").

        Finalize
        --------
        - Choose the better of "v.a" and "v.b" as the official `stage_name` row.
        - If the chosen row ≥ current best, update `best_passed_total` and
        `best_stage_name`. Source is *not* force-updated unless explicitly better,
        to preserve the best-known compiling snapshot.
        """
        nonlocal best_passed_total, best_stage_name, last_compiling_success_code

        # Mapping between stage and earlier stage
        stages = ("compiling", "v1", "v2", "v3")
        prev_map = {curr: prev for prev, curr in zip(stages, stages[1:])}

        log.info(f"[{program_stem}] Reduction starts")

        active_tests_for_stage = select_tests_for_stage("reduction")
        if not active_tests_for_stage:
            base_row = results_dict[prev_map.get(stage_name)]
            results_dict[stage_name] = (base_row[0], "no-tests", base_row[2], base_row[3], base_row[4])
            log.info(f"[{program_stem}] {stage_name} skipped- no tests")
            return

        # -------- A) Format-Fix --------------------------------
        passed_fmt, failing_fmt = run_fn( active_tests_for_stage) # Gets best exec from LLM or compiling stage

        if passed_fmt == len(active_tests_for_stage):
            base_row = results_dict[prev_map.get(stage_name)]
            results_dict[stage_name] = (base_row[0], "all-passing", base_row[2], base_row[3], base_row[4])
            log.info(f"[{program_stem}] {stage_name} skipped – all passing")
            return

        format_flags = detect_format_errors(failing_fmt)
        format_fix_needed = any(format_flags[key] != "ok" for key in format_flags)

        if format_fix_needed:
            prompt_format = prompt_test_fix(
                last_compiling_success_code, # best last good src from stage before
                cobol_source_code,
                failing_fmt,
                format_flags,
                {}
            )
            patched_code = ask_llm(prompt_format, llm_model_name, c_path)
            temporary_c_path.write_text(ensure_includes(patched_code), encoding="utf-8") # exe was recreated from best stage before or is kept after last LLM patch

            compile_failed_completelyA = recompile_reduction_stage()

            if compile_failed_completelyA:
                temporary_c_path.write_text(last_compiling_success_code, encoding="utf-8")
                compile_current_source()

        passedA_total, passedA_klee, passedA_llm, passedA_golden = collect_metrics() # if better than best, update last good, so v.b can use it
        results_dict["v.a"] = (passedA_total,
                               "fmt" if format_fix_needed else "skip-fmt",
                               passedA_klee,
                               passedA_llm,
                               passedA_golden)
        
        if passedA_total > best_passed_total:
            last_compiling_success_code = temporary_c_path.read_text() # Is already present in tmp_c and compiled before
            best_passed_total = passedA_total
        else:
            temporary_c_path.write_text(last_compiling_success_code, encoding="utf-8") # keep last good src and recreate "old" executable from it
            compile_current_source()
        
        passed_selected, failing_selected = run_fn( active_tests_for_stage)

        # -------- B) Logic Reduction ---------------------------
        if passed_selected < len(active_tests_for_stage):
            _, reduced_tests = run_fn( reduce_failing(executable_path, failing_selected, run_fn=run_fn))
            logic_flags   = detect_logic_errors(reduced_tests)

            prompt_logic = prompt_test_fix(
                last_compiling_success_code,
                cobol_source_code,
                reduced_tests,
                {},
                logic_flags
            )
            logic_patch = ask_llm(prompt_logic, llm_model_name, c_path)
            temporary_c_path.write_text(ensure_includes(logic_patch), encoding="utf-8")

            compile_failed_completelyB = recompile_reduction_stage()

            if compile_failed_completelyB:
                temporary_c_path.write_text(last_compiling_success_code, encoding="utf-8")
                compile_current_source()

        passedB_total, passedB_klee, passedB_llm, passedB_golden = collect_metrics() # Either the fix of v.a or if skipped it is from LLM/compiling stages
        results_dict["v.b"] = (passedB_total, "logic", passedB_klee, passedB_llm, passedB_golden)

        if passedB_total > best_passed_total:
            last_compiling_success_code = temporary_c_path.read_text() # Is already present in tmp_c and compiled before
            best_passed_total = passedB_total
        else:
            temporary_c_path.write_text(last_compiling_success_code, encoding="utf-8") # keep last good src and recreate "old" executable from it
            compile_current_source()

        # -------- Final choice A vs. B -----------------------
        final_row = results_dict["v.b"] if passedB_total > passedA_total else results_dict["v.a"]
        results_dict[stage_name] = final_row

        if final_row[0] >= best_passed_total:
            best_passed_total = final_row[0]
            best_stage_name   = stage_name
            # last_compiling_success_code = temporary_c_path.read_text() # ignored

        log.info(f"[{program_stem}] 'v3' finished: "
                 f"{final_row[0]}/{total_test_count} (best={best_passed_total})")

    # -------------------------------------------------------- #
    # 8) Orchestration according to configuration              
    # -------------------------------------------------------- #
    if configuration_name in ["hrjr", "unitrans"]:
        if configuration_name == "unitrans":
            run_unitrans()
            save_stage(temporary_c_path, configuration_name, llm_model_name, "v3")
        if configuration_name == "hrjr":
            run_hrjr()
            save_stage(temporary_c_path, configuration_name, llm_model_name, "v3")
    else:
        compile_success = stage_compiling()
        save_stage(temporary_c_path, configuration_name, llm_model_name, "compiling")
        if not compile_success:
            for st in ("v1", "v2", "v3"):
                results_dict[st] = (0, "skip-compile-failed", 0, 0, 0)
                save_stage(temporary_c_path, configuration_name, llm_model_name, st)

        elif results_dict["compiling"][0] == total_test_count:
            save_stage(temporary_c_path, configuration_name, llm_model_name, "compiling")
            for st in ("v1", "v2", "v3"):
                base = results_dict["compiling"]
                results_dict[st] = (base[0], "skip-all-passed", base[2], base[3], base[4])
                save_stage(temporary_c_path, configuration_name, llm_model_name, st)

        else:
            if configuration.get("run_llm", True):
                stage_llm("v1")
                save_stage(temporary_c_path, configuration_name, llm_model_name, "v1")
                stage_llm("v2")
                save_stage(temporary_c_path, configuration_name, llm_model_name, "v2")
                if configuration_name == "llm_only" or configuration_name == "baseline":
                    stage_llm("v3")
                    save_stage(temporary_c_path, configuration_name, llm_model_name, "v3")
                else:
                    stage_reduction("v3")
                    save_stage(temporary_c_path, configuration_name, llm_model_name, "v3")
            else:
                for st in ("v1", "v2", "v3"):
                    stage_reduction(st)
                    save_stage(temporary_c_path, configuration_name, llm_model_name, st)

    # -------------------------------------------------------- #
    # 10) Write CSV
    # -------------------------------------------------------- #
    for stage_key in ("compiling", "v1", "v2", "v3"):
        passed_total, note, passed_klee, passed_llm, passed_golden = results_dict.get(stage_key, (0, "", 0, 0, 0))
        csv_write_flush(
            csv_writer,
            csv_file_handle,
            [
                program_stem, llm_model_name, configuration_name, stage_key,
                passed_total, total_test_count,
                passed_klee, len(klee_tests_list),
                passed_llm, len(llm_tests_list),
                note, passed_golden, len(golden_tests_list), stage_key == best_stage_name
            ]
        )
        log.debug(f"[csv] Row written – Stage='{stage_key}', "
                  f"passed={passed_total}/{total_test_count}, note='{note}'")
        
    runner_pool.close()


# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------

def save_stage(current_source: Path,
               configuration_name: str,
               model_name: str,
               stage_name: str) -> None:
    
    """
    Snapshot the current C file under:
        /repaired/<configuration>/<model>/<stage>/<file.c>

    Purpose
    -------
    - Preserve per-stage artifacts for later inspection and offline evaluation.
    """

    target_directory: Path = REPAIRED_ROOT / configuration_name / model_name / stage_name
    target_directory.mkdir(parents=True, exist_ok=True)

    shutil.copy(current_source, target_directory / current_source.name)
    log.debug(f"[io] Saved: {current_source.name} → "
              f"{target_directory.relative_to(REPAIRED_ROOT)}")

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def _run_one_config_parallel(c_path: Path,
                             model_dir: Path,
                             configuration_name: str,
                             configuration: dict,
                             tmp_dir: Path) -> Path:
    
    """
    Execute exactly one configuration in an isolated subprocess.

    Algorithm
    ---------
    - Create a per-config CSV inside `tmp_dir`.
    - Call `process_c_file(...)` to fill it.
    - Close the file and return the path to be merged by the parent.
    """

    local_csv = Path(tmp_dir) / f"results_{configuration_name}.csv"
    w, fh = _open_results_writer_for_path(local_csv)
    try:
        process_c_file(
            c_path=c_path,
            model_dir=model_dir,
            csv_writer=w,
            csv_file_handle=fh,
            configuration_name=configuration_name,
            configuration=configuration
        )
    finally:
        try:
            fh.close()
        except Exception:
            pass
    return local_csv


def main() -> None:
    """
    Entry point: run the repair pipeline across all CONFIGS in parallel.

    Steps
    -----
    1) Parse `<c_file>` and `<model_dir>` from argv; validate paths.
    2) Initialize the shared SQLite cache (`_init_cache_db_once`).
    3) Spawn a `ProcessPoolExecutor` where each future runs a single CONFIG
       (`_run_one_config_parallel`), producing one CSV per config.
    4) Open the final global `RESULTS_CSV` (append+header) and merge all
       per-config CSVs (skip their headers).
    5) Close the final CSV and log completion.

    Concurrency Model
    -----------------
    - "Outer" parallelism across configurations (processes).
    - "Inner" parallelism per config for test execution via `RunnerPool`.
    - SQLite cache uses WAL and backoff to keep contention low.
    """

    if len(sys.argv) != 3:
        print("Usage: python3 repair.py <c_file> <model_dir>", file=sys.stderr)
        sys.exit(1)

    # -------------------------------------------------------- #
    # Check paths
    # -------------------------------------------------------- #
    c_path = Path(sys.argv[1])
    model_dir = Path(sys.argv[2])

    if not c_path.exists():
        print(f"Invalid c_path: {c_path}", file=sys.stderr)
        sys.exit(1)

    if not model_dir.is_dir():
        print(f"Invalid model_dir: {model_dir}", file=sys.stderr)
        sys.exit(1)

    # -------------------------------------------------------- #
    # Run configs in parallel
    # -------------------------------------------------------- #
    tmp_dir = Path(tempfile.mkdtemp(prefix="cfg_csv_"))

    try:
        _init_cache_db_once(CACHE_DB)
        log.info("[main] Cache-DB initialized (WAL+Schema)")
    except Exception as e:
        log.exception(f"[main] Cache-DB-Init failed: {e!r}")

    futures = []
    with ProcessPoolExecutor(max_workers=os.cpu_count() or 4) as ex:
        for configuration_name, configuration in CONFIGS.items():
            log.info(f"[main] Starting Config parallel: {configuration_name}")
            futures.append(
                ex.submit(_run_one_config_parallel,
                          c_path, model_dir, configuration_name, configuration, tmp_dir)
            )

        per_config_csvs: List[Path] = []
        for f in as_completed(futures):
            try:
                per_config_csvs.append(f.result())
            except Exception as exc:
                log.exception(f"Config failed: {exc!r}")

    final_writer, final_fh = open_results_writer()
    wrote_header = final_fh.tell() > 0 

    for csv_path in sorted(per_config_csvs):
        try:
            with csv_path.open("r", encoding="utf-8", newline="") as fh:
                rdr = csv.reader(fh)
                rows = list(rdr)
                if not rows:
                    continue
                header, data_rows = rows[0], rows[1:]
                for r in data_rows:
                    final_writer.writerow(r)
                final_fh.flush()
        except Exception as exc:
            log.exception(f"CSV-Merge-Error at {csv_path}: {exc!r}")

    final_fh.close()
    log.info("[main] Finished – finale CSV closed")


if __name__ == "__main__":
    main()
