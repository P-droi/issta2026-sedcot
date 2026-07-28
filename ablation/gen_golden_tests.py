#!/usr/bin/env python3

"""
Golden test generator for COBOL programs.

This script reads a catalog of tasks from a CSV file (one task per COBOL source),
compiles each COBOL program, synthesizes large families of randomized but
type-preserving/mixing input variants, executes the compiled binary with those
inputs, and writes a per-program CSV "golden" file containing inputs (hex and
readable) and expected outputs.

High-level flow:
1) Load distinct tasks from CSV (task id, example input, example output).
2) For each task:
   a) Compile "<COBOL_SRC_DIR>/<task>.cob" to a temporary executable.
   b) Generate N input variants via several stochastic transforms.
   c) Run the executable once per variant (in parallel with a timeout).
   d) Persist results to "<OUT_ROOT>/<task>.csv".
3) Log progress and errors to "<LOG_ROOT>/golden_tests.log".

Parallelism:
- Execution is parallelized with ProcessPoolExecutor for isolation and speed.
- The maximum worker count is configurable via POOL env var.
"""


from __future__ import annotations

import csv
import logging
import os
import random
import re
import string
import subprocess
import tempfile
from pathlib import Path
from typing import List, Tuple, Dict

from concurrent.futures import ProcessPoolExecutor, as_completed
import multiprocessing as mp

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
# Base paths and tunables for IO and parallelism. Adjust to your environment.
CSV_PATH        = Path("/codenet_tests/ct.csv")   # Source CSV with columns: task,input,output
COBOL_SRC_DIR   = Path("/cobol")                  # Directory with "<task>.cob" sources
OUT_ROOT        = Path("/golden_tests")           # Output directory for per-task CSVs
LOG_ROOT        = Path("/logs")                   # Log file directory
TIMEOUT_SEC     = 10                              # Per-testcase runtime limit (seconds)
TESTS_PER_STEP  = 100                             # Variants per transform step; 5 × 100 = 500 total
# Worker pool size: default to half of available CPUs (≥2) unless POOL is set.
MAX_WORKERS     = int(os.getenv("POOL", str(max(2, mp.cpu_count() // 2))))

# Ensure deterministic pseudo-randomness across runs unless seed is overridden elsewhere.
random.seed(42)

# ---------------------------------------------------------------------------
# Logger
# ---------------------------------------------------------------------------
OUT_ROOT.mkdir(parents=True, exist_ok=True)
LOG_ROOT.mkdir(parents=True, exist_ok=True)
log_path = LOG_ROOT / "golden_tests.log"
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-7s %(message)s",
    handlers=[logging.StreamHandler(), logging.FileHandler(log_path, mode="a")],
)
log = logging.getLogger("golden")

# ---------------------------------------------------------------------------
# Lookup Maps for Faster Shuffles
# ---------------------------------------------------------------------------
SYM_WITHOUT_DOT = string.punctuation.replace(".", "")
CLS_DIGITS  = list(string.digits.encode())          # digits 0-9 (bytes)
CLS_LETTERS = list(string.ascii_letters.encode())   # ASCII letters (bytes)
CLS_SYMBOLS = list(SYM_WITHOUT_DOT.encode())        # punctuation except dot
CLS_ALL     = list(range(256))                      # any byte

# Byte-wise "is*"-tables (0/1) to avoid Python method calls in inner loops.
ISSPACE = bytes.maketrans(bytes(range(256)), bytes([1 if chr(b).isspace() else 0 for b in range(256)]))
ISDIG   = bytes.maketrans(bytes(range(256)), bytes([1 if chr(b).isdigit() else 0 for b in range(256)]))
ISALPHA = bytes.maketrans(bytes(range(256)), bytes([1 if chr(b).isalpha() else 0 for b in range(256)]))

# Regex to collapse/alter whitespace in some transforms.
_ws_re = re.compile(rb"\s+")

# ---------------------------------------------------------------------------
# Transformation Functions
# ---------------------------------------------------------------------------

def shuffle_keep_types(data: bytes) -> bytes:
    """Shuffle non-whitespace bytes while preserving coarse byte classes.

    For every non-whitespace byte:
    - If it's a digit, replace with a random digit.
    - If it's a letter, replace with a random ASCII letter.
    - Otherwise, replace with a random symbol (punctuation excl. '.').

    After replacement, perform a stable "rotation-shuffle" among the positions
    of all non-whitespace bytes to decorrelate from the original sequence.

    Parameters
    ----------
    data : bytes
        Original input payload.

    Returns
    -------
    bytes
        Transformed payload with preserved byte classes and randomized order.

    Notes
    -----
    Whitespace characters (as per str.isspace) are left unchanged.
    """
    arr = bytearray(data)
    non_ws_idx = [i for i, b in enumerate(arr) if not ISSPACE[b]]
    for i in non_ws_idx:
        b = arr[i]
        if ISDIG[b]:
            arr[i] = random.choice(CLS_DIGITS)
        elif ISALPHA[b]:
            arr[i] = random.choice(CLS_LETTERS)
        else:
            arr[i] = random.choice(CLS_SYMBOLS)
    random.shuffle(non_ws_idx)
    shuffled = bytearray(arr)
    for src_i, dst_i in zip(non_ws_idx, non_ws_idx[1:] + non_ws_idx[:1]):
        shuffled[src_i] = arr[dst_i]
    return bytes(shuffled)


def shuffle_mixed_types(data: bytes) -> bytes:
    """Replace every non-whitespace byte with an arbitrary random byte (0..255).

    Parameters
    ----------
    data : bytes
        Original input payload.

    Returns
    -------
    bytes
        Transformed payload where whitespace is preserved and all other bytes
        are replaced with uniform random bytes.
    """
    return bytes(random.choice(CLS_ALL) if not ISSPACE[b] else b for b in data)


def shuffle_whitespace(data: bytes) -> bytes:
    """Aggressively alter whitespace layout while randomizing non-whitespace bytes.

    Strategy:
    1) Start from ``shuffle_mixed_types`` to randomize non-whitespace.
    2) Randomly drop some whitespace runs entirely (~30% chance per run).
    3) After each non-whitespace byte, probabilistically insert extra whitespace
       (space/tab/newline) with ~15% probability.

    Parameters
    ----------
    data : bytes
        Original input payload.

    Returns
    -------
    bytes
        Transformed payload with perturbed spacing and randomized non-whitespace.
    """
    base = shuffle_mixed_types(data)
    base = _ws_re.sub(lambda m: b"" if random.random() < 0.3 else m.group(0), base)
    out = bytearray()
    for b in base:
        out.append(b)
        if not ISSPACE[b] and random.random() < 0.15:
            out.append(random.choice(b" \t\n"))
    return bytes(out)


def varlen_np_keep(data: bytes) -> bytes:
    """Produce a variable-length prefix with class-preserving noise and NP bytes.

    Steps:
    - Choose a random target length in [0, len(data)] and take a prefix of
      ``shuffle_keep_types(data)`` of that length.
    - With 20% probability per byte, replace it by a non-printing control byte
      (0..31 or 127), otherwise keep as is.

    Parameters
    ----------
    data : bytes
        Original input payload.

    Returns
    -------
    bytes
        Variable-length noisy prefix.
    """
    tgt = random.randint(0, len(data))
    base = shuffle_keep_types(data)[:tgt]
    return bytes(random.choice(list(range(0, 32)) + [127]) if random.random() < 0.2 else b for b in base)


def varlen_np_mixed(data: bytes) -> bytes:
    """Produce a variable-length prefix with fully mixed types and NP noise.

    Steps:
    - Choose a random target length in [0, len(data)] and take a prefix of
      ``shuffle_mixed_types(data)`` of that length.
    - With 30% probability per byte, replace it by an arbitrary random byte.

    Parameters
    ----------
    data : bytes
        Original input payload.

    Returns
    -------
    bytes
        Variable-length noisy prefix with highly randomized content.
    """
    tgt = random.randint(0, len(data))
    base = shuffle_mixed_types(data)[:tgt]
    return bytes(random.choice(CLS_ALL) if random.random() < 0.3 else b for b in base)

TRANSFORMS = [shuffle_keep_types, shuffle_mixed_types, shuffle_whitespace, varlen_np_keep, varlen_np_mixed]

# ---------------------------------------------------------------------------
# COBOL Utility
# ---------------------------------------------------------------------------

def compile_cobol(src: Path, exe: Path) -> bool:
    """Compile a COBOL source file into an executable using ``cobc -x``.

    Parameters
    ----------
    src : Path
        Path to the ``.cob`` source file.
    exe : Path
        Target path for the compiled executable.

    Returns
    -------
    bool
        True if compilation succeeded, False otherwise (errors are logged).

    Side Effects
    ------------
    Writes compiler diagnostics to the logger on failure.
    """
    proc = subprocess.run(["cobc", "-x", str(src), "-o", str(exe)], capture_output=True, text=True)
    if proc.returncode:
        log.error(f"Compile Error {src.name}:\n{proc.stderr}")
        return False
    return True


def run_one(args):
    """Execute a compiled program once with given stdin payload.

    Parameters
    ----------
    args : Tuple[str, bytes]
        ``(exe_path, stdin_bytes)`` where ``exe_path`` is a filesystem path
        to the executable and ``stdin_bytes`` is fed to its standard input.

    Returns
    -------
    Optional[str]
        Decoded program output (stdout if present, else stderr), with trailing
        newline stripped. Returns ``None`` if the process exceeded TIMEOUT_SEC.

    Notes
    -----
    - Output is decoded as UTF-8 with ``errors='replace'``.
    - A ``None`` return is used as a sentinel to abort the whole batch.
    """

    exe, stdin_bytes = args
    try:
        proc = subprocess.run([exe], input=stdin_bytes, capture_output=True, timeout=TIMEOUT_SEC)
        out = proc.stdout or proc.stderr
        return out.decode("utf-8", errors="replace").rstrip("\n")
    except subprocess.TimeoutExpired:
        return None  # signal timeout

# ---------------------------------------------------------------------------
# Testcase Generation
# ---------------------------------------------------------------------------

def variants_for(original: bytes) -> List[bytes]:
    """Generate a fixed-size suite of input variants from a seed payload.

    The first transform (index 0) includes the unmodified ``original`` once,
    then fills up to ``TESTS_PER_STEP`` with outputs of that transform.
    Subsequent transforms contribute exactly ``TESTS_PER_STEP`` items each.
    With five transforms and the above rule, this yields 500 total variants.

    Parameters
    ----------
    original : bytes
        Seed payload from the CSV.

    Returns
    -------
    List[bytes]
        Concatenated list of per-transform variants in step order.
    """
    variants: List[bytes] = []
    for idx, tf in enumerate(TRANSFORMS):
        need = TESTS_PER_STEP if idx else TESTS_PER_STEP - 1
        stage_list = [original] if not idx else []
        while len(stage_list) < need + (1 if idx == 0 else 0):
            stage_list.append(tf(original))
        variants.extend(stage_list)
    return variants  # 500, added stepwise

# ---------------------------------------------------------------------------
# Task‑Processing
# ---------------------------------------------------------------------------

def to_readable(b: bytes) -> str:
    """Render bytes as a human-readable ASCII preview.

    Non-printable bytes (outside ASCII 32..126) are shown as '.'.

    Parameters
    ----------
    b : bytes
        Arbitrary byte string.

    Returns
    -------
    str
        Readable preview string.
    """
    return ''.join(chr(x) if 32 <= x < 127 else '.' for x in b)

def process_task(
    task: str,
    base_inp: str,
    base_out: str
) -> None:
    """Compile and execute a single COBOL task across generated variants.

    Steps
    -----
    1) Resolve and check the COBOL source for the given task.
    2) Generate ``variants_for`` the CSV's base input.
    3) Compile the source to a temporary executable.
    4) Run each variant in a process pool using ``run_one``.
       - If any run times out, abort remaining futures and return early.
    5) Write a CSV with inputs (hex + readable) and the expected output.

    Parameters
    ----------
    task : str
        Task identifier; also the basename of the ``.cob`` source.
    base_inp : str
        Example input from the catalog CSV (seed for variant generation).
    base_out : str
        Example output from the catalog CSV (not used in execution, kept for parity).

    Returns
    -------
    None

    Side Effects
    ------------
    - Emits logs for progress, missing sources, compilation errors, and timeouts.
    - Writes "<OUT_ROOT>/<task>.csv" with the golden cases on success.
    """

    src = COBOL_SRC_DIR / f"{task}.cob"
    if not src.exists():
        log.warning(f"Missing source {src}")
        return

    base_inp_b = base_inp.encode()
    cases = variants_for(base_inp_b)

    with tempfile.TemporaryDirectory(prefix=f"gold_{task}_") as tmpdir:
        exe = Path(tmpdir) / task
        if not compile_cobol(src, exe):
            return

        rows = []
        with ProcessPoolExecutor(max_workers=MAX_WORKERS) as pool:
            futures = {
                pool.submit(run_one, (str(exe), inp)): (idx, inp)
                for idx, inp in enumerate(cases, 1)
            }
            for fut in as_completed(futures):
                idx, inp = futures[fut]
                out = fut.result()
                if out is None:
                    log.error(f"{task}: timeout in testcase {idx}, abort.")
                    pool.shutdown(wait=False, cancel_futures=True)
                    return
                rows.append({
                    "program": task,
                    "testcase": idx,
                    "input_hex": inp.hex(),
                    "input_readable": to_readable(inp),
                    "expected_output": out,
                })

        rows.sort(key=lambda r: r["testcase"])
        csv_path = OUT_ROOT / f"{task}.csv"
        with csv_path.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(
                f,
                fieldnames=[
                    "program",
                    "testcase",
                    "input_hex",
                    "input_readable",
                    "expected_output"
                ],
                quoting=csv.QUOTE_MINIMAL,
                quotechar='"',
                escapechar='\\'
            )
            w.writeheader()
            w.writerows(rows)

        log.info(f"{task}: wrote {len(rows)} tests → {csv_path}")

# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main():
    """Entry point: load tasks, then process each to produce golden CSVs.

    Reads ``CSV_PATH`` which must provide at least the columns:
    - ``task``: identifier used to locate ``<COBOL_SRC_DIR>/<task>.cob``
    - ``input``: seed input string for variant generation
    - ``output``: example output (kept for reference)

    Logs the number of distinct tasks discovered and processes them in order.

    Returns
    -------
    None
    """
    task_map: Dict[str, Tuple[str, str]] = {}
    with CSV_PATH.open("r", newline="", encoding="utf-8") as csvfile:
        reader = csv.DictReader(csvfile)
        for row in reader:
            task = row["task"]
            inp  = row["input"]
            outp = row["output"]
    
            task_map.setdefault(task, (inp, outp))

    log.info(f"Loaded {len(task_map)} distinct tasks from {CSV_PATH}")

    for task, (inp, outp) in task_map.items():
        log.info(f"--- Processing task {task} ---")
        process_task(task, inp, outp)


if __name__ == "__main__":
    mp.set_start_method("fork", force=True)  # Faster with Linux
    main()
