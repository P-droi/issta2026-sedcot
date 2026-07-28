#!/usr/bin/env python3

"""
Evaluate repaired C solutions against golden test suites.

This script discovers repaired C files produced by multiple configurations
and models, compiles each candidate, executes the corresponding golden test
suite in parallel under CPU time and memory limits, and writes an ablation
summary CSV with compile status, pass/fail counts, total execution time,
peak memory usage, and a CodeBLEU similarity score.

High-level flow
---------------
1) Discover candidate sources in REPAIRED_ROOT, honoring version priority.
2) For each task (file stem):
   a) Load its golden tests from GOLD_DIR/<task>.csv.
   b) Compile the candidate with GCC.
   c) Compute CodeBLEU against a reference target (if present).
   d) Run all tests in parallel worker processes with resource limits.
   e) Record results to OUT_CSV.
3) Log progress and issues to LOG_FILE.

Concurrency & limits
--------------------
- Test execution uses a multiprocessing pool (POOL_SIZE).
- Each test has a per-run timeout (RUN_TIMEOUT) and memory/stack caps.
- A whole-suite wall-clock timeout (SUITE_TIMEOUT) aborts long tasks.

Notes
-----
- Peak memory is taken from ru_maxrss; on Linux it is in kilobytes,
  on macOS it is in bytes. The CSV column is named "peak_mem_kb"
  to reflect the common Linux behavior.
"""

from __future__ import annotations
import csv, logging, os, re, shutil, subprocess, sys, tempfile, time, signal
from pathlib import Path
from typing import List, Tuple, Optional
import multiprocessing as mp
from codebleu import calc_codebleu

# ---------------------------------------------------------------------- Configuration
# Root directory that contains source trees for evaluation. Can be overridden
# via environment variable CODE_ROOT.
CODE_ROOT     = Path(os.getenv("CODE_ROOT", "/code"))

# Directory containing repaired candidate C files, organized as:
#   REPAIRED_ROOT/<configuration>/<model>/<version>/*.c
REPAIRED_ROOT = CODE_ROOT / "repaired"

# Optional directory for refactored outputs:
#   REFAC_ROOT/<model>/*.c
REFAC_ROOT    = CODE_ROOT / "ref_c"
REFAC_CONFIG  = os.getenv("REFAC_CONFIG", "refac").strip() or "refac"
INCLUDE_REFAC = os.getenv("INCLUDE_REFAC", "1").strip().lower() not in {"0", "false", "no"}

# Optional directory for rule-based outputs:
#   RULEBASED_ROOT/<translator>/*.{c,s}
#
# TinyCOBOL emits GNU assembler files for many programs rather than C files.
# The normal repaired/refactored paths still use C, so the rule-based path is
# kept as an optional extra candidate source tree with its own configuration
# label. It is enabled by default because the README replication path writes
# TinyCOBOL artifacts into /code/rulebased/tinycobol.
RULEBASED_ROOT   = CODE_ROOT / "rulebased"
RULEBASED_CONFIG = os.getenv("RULEBASED_CONFIG", "rulebased").strip() or "rulebased"
INCLUDE_RULEBASED = os.getenv("INCLUDE_RULEBASED", "1").strip().lower() not in {"0", "false", "no"}

# Directory with per-task golden CSVs generated elsewhere:
#   GOLD_DIR/<task>.csv with columns including input_hex and expected_output.
GOLD_DIR      = Path("/golden_tests")

# Output CSV collecting ablation metrics across all candidates.
OUT_CSV       = Path("./ablation/ablation.csv")

# Central log file path for this evaluator run.
LOG_FILE      = Path("/logs/repaired_eval.log")

# Version Priority: when multiple versions of the same task exist for a model,
# take the first occurrence in this order.
SUB_ORDER     = ("v3", "v2", "v1", "compiling")

# Test Settings and resource limits.
POOL_SIZE      = int(os.getenv("POOL_SIZE", "2"))   # Process pool size for test runs
RUN_TIMEOUT    = int(os.getenv("RUN_TIMEOUT", "2")) # Per-testcase timeout (seconds)
MEM_LIMIT_MB   = int(os.getenv("MEM_LIMIT_MB", "512"))  # Address space & data segment limit
STACK_LIMIT_MB = 128                                  # Stack size limit per process
SUITE_TIMEOUT   = 60  # Wall-clock seconds allowed for the complete test suite per task

class SuiteTimeout(Exception):
    """Raised when a test suite exceeds the global wall-clock timeout."""

def _timeout_handler(signum, frame):
    """Signal handler that raises SuiteTimeout to abort long-running suites."""
    raise SuiteTimeout()

# ---------------------------------------------------------------------- Logging
logging.basicConfig(level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.StreamHandler(sys.stdout),
              logging.FileHandler(LOG_FILE)])
log = logging.getLogger("eval")

# ---------------------------------------------------------------------- Compiling
COMPILE_TIMEOUT = 10 # Seconds allowed for gcc to finish

def _asm_symbol_is_valid(symbol: str) -> bool:
    """Return whether a symbol can be used directly by GNU as."""
    return bool(re.fullmatch(r"[A-Za-z_.$][A-Za-z0-9_.$]*", symbol))


def _asm_safe_symbol(symbol: str) -> str:
    """Map TinyCOBOL-generated symbols to GNU as-compatible names."""
    safe = re.sub(r"[^A-Za-z0-9_.$]", "_", symbol)
    if not safe or not re.match(r"[A-Za-z_.$]", safe[0]):
        safe = f"tcob_{safe}"
    return safe


def prepare_asm_source(src: Path, tmp_dir: Path) -> Path:
    """Copy TinyCOBOL assembly and sanitize GNU as-incompatible output.

    TinyCOBOL 0.66 emits 32-bit AT&T assembly. Some files are almost valid
    for the modern GNU assembler in the Docker image, but contain a few
    mechanical syntax issues:

    - Program IDs can become symbols such as ``175A``. Those are legal COBOL
      names in the source data, but GNU as requires symbols to start with a
      letter, underscore, dot, or dollar sign.
    - TinyCOBOL can emit working-storage labels with a minus sign, for example
      ``w_base0_-21889356``. GNU as parses that as ``w_base0_ - 21889356``
      instead of as one label, so both the label definition and all references
      must be renamed consistently.
    - A source-location comment can appear in the middle of an instruction,
      as in ``movl $ww_base0+49 #sec:0, %eax``. Because ``#`` starts a
      comment, the assembler sees only one operand. Moving the comment to the
      end restores the original two-operand instruction.

    The original TinyCOBOL output is never edited. We write a prepared copy
    into the per-candidate temporary directory and compile that copy. This is
    intentionally limited to syntax-preserving fixes; missing labels, missing
    data sections, and missing ``main`` functions are left as real compile
    failures because guessing those would change program semantics.
    """

    text = src.read_text(encoding="utf-8", errors="replace")
    rename_map: dict[str, str] = {}

    # Restore the second operand when TinyCOBOL places a #sec source-location
    # marker before the comma. The replacement preserves the marker as an
    # end-of-line assembler comment.
    text = re.sub(
        r"(?m)^(\s*\w+\s+\$?[^#\n]+?)\s+#(sec:\d+),\s*(%[A-Za-z0-9]+)\s*$",
        r"\1, \3 #\2",
        text,
    )

    # Rename invalid exported program symbols such as ".globl 175A". The same
    # map is applied to every later reference so calls/jumps still target the
    # renamed function.
    for match in re.finditer(r"(?m)^\s*\.globl\s+(\S+)\s*$", text):
        symbol = match.group(1)
        if symbol != "main" and not _asm_symbol_is_valid(symbol):
            rename_map[symbol] = _asm_safe_symbol(symbol)

    # Rename invalid local/data labels, especially TinyCOBOL working-storage
    # symbols containing '-' in the label body.
    for match in re.finditer(r"(?m)^\s*([A-Za-z_.$][A-Za-z0-9_.$-]*):", text):
        symbol = match.group(1)
        if not _asm_symbol_is_valid(symbol):
            rename_map[symbol] = _asm_safe_symbol(symbol)

    for old, new in rename_map.items():
        # '$' can prefix immediate operands in AT&T syntax. It is deliberately
        # not included in this boundary check so references like
        # "$w_base0_-21889356" are renamed along with bare label definitions.
        text = re.sub(
            rf"(?<![A-Za-z0-9_.]){re.escape(old)}(?![A-Za-z0-9_.])",
            new,
            text,
        )

    prepared = tmp_dir / src.name
    prepared.write_text(text, encoding="utf-8")
    return prepared


def compile_c(src: Path, exe: Path) -> Tuple[bool, str]:
    """Compile a C source file into an executable using GCC.

    Invokes: ``gcc -pipe -O1 <src> -o <exe> -lm`` with a compile timeout.

    Parameters
    ----------
    src : Path
        Path to the C source file to compile.
    exe : Path
        Output path for the compiled executable.

    Returns
    -------
    Tuple[bool, str]
        (ok, stderr_text). ``ok`` is True on success.
        ``stderr_text`` contains compiler diagnostics (trimmed),
        or ``"<compile-timeout>"`` on timeout.
    """
    if src.suffix == ".s":
        # TinyCOBOL assembly is 32-bit and uses absolute relocations. It should
        # be evaluated through the docker-compose run_tests_386 service
        # (platform: linux/386). The normal 64-bit service cannot assemble the
        # emitted pushl/movl-heavy i386 output. -no-pie keeps GCC from trying
        # to link the assembly as position-independent code, and the TinyCOBOL
        # runtime libraries provide support functions such as tcob_move and
        # tcob_display.
        src = prepare_asm_source(src, exe.parent)
        cmd = [
            "gcc",
            "-no-pie",
            "-pipe",
            "-O1",
            str(src),
            "-o",
            str(exe),
            "-L/usr/local/db4.8/lib",
            "-L/usr/local/lib",
            "-lhtcobol",
            "-ldb-4",
            "-lvbisam",
            "-lncurses",
            "-lm",
        ]
    else:
        cmd = ["gcc", "-pipe", "-O1", str(src), "-o", str(exe), "-lm"]
    log.debug(f"[{src.stem}] GCC-cmd: {' '.join(cmd)}")
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        _, err = proc.communicate(timeout=COMPILE_TIMEOUT)
    except subprocess.TimeoutExpired:
        proc.kill(); proc.wait()
        return False, "<compile-timeout>"
    return proc.returncode == 0, err.strip()

# ---------------------------------------------------------------------- Parallel Test Framework Measuring Time and RAM

def _run_single(args):
    """Worker entrypoint: run a single executable once with resource limits.

    Parameters
    ----------
    args : Tuple[str, bytes, int, int, int]
        (exe_path, stdin_bytes, run_timeout_s, mem_limit_mb, stack_limit_mb).

    Returns
    -------
    Tuple[bytes, bytes, float, int]
        (stdout, stderr, duration_seconds, peak_rss).
        On timeout, returns (b"", b"<timeout>", duration, peak_rss).

    Notes
    -----
    - Memory limits are applied via RLIMIT_AS and RLIMIT_DATA.
    - Stack limit is applied via RLIMIT_STACK.
    - ``ru_maxrss`` units are platform-dependent (KB on Linux).
    """
    exe, inp, run_timeout, mem_mb, stack_mb = args
    import time, resource, subprocess
    def limit():
        lim = mem_mb << 20
        resource.setrlimit(resource.RLIMIT_AS, (lim, lim))
        resource.setrlimit(resource.RLIMIT_DATA, (lim, lim))
        resource.setrlimit(resource.RLIMIT_STACK, (stack_mb << 20, stack_mb << 20))
    start = time.time()
    p = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, preexec_fn=limit)
    try:
        out, err = p.communicate(input=inp, timeout=run_timeout)
    except subprocess.TimeoutExpired:
        p.kill(); p.wait();
        duration = time.time() - start
        usage = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return b"", b"<timeout>", duration, usage
    duration = time.time() - start
    usage = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return out, err, duration, usage


def run_tests_parallel(exe: Path, tests: List[Tuple[bytes, str]]) -> Tuple[int, int, float, int, List[Tuple[bytes, str, str]]]:
    """Execute a batch of golden tests in parallel worker processes.

    Parameters
    ----------
    exe : Path
        Path to the compiled executable under test.
    tests : List[Tuple[bytes, str]]
        Sequence of (input_bytes, expected_output_str).

    Returns
    -------
    Tuple[int, int, float, int, List[Tuple[bytes, str, str]]]
        (successes, total, total_time_seconds, peak_mem, failings)
        where ``failings`` is a list of (input_bytes, expected, actual).

    Notes
    -----
    - Expected strings may contain literal ``"\\n"`` sequences which are
      converted to real newlines before comparison.
    - Actual output prefers ``stderr`` if non-empty, else ``stdout``.
    """
    total = len(tests)
    args = [(str(exe), inp, RUN_TIMEOUT, MEM_LIMIT_MB, STACK_LIMIT_MB)
            for inp, _ in tests]
    with mp.Pool(processes=POOL_SIZE) as pool:
        results = pool.map(_run_single, args)

    failings = []
    runtimes = []
    mems = []
    for (inp, exp_raw), (out_b, err_b, rt, mem) in zip(tests, results):
        runtimes.append(rt)
        mems.append(mem)
        exp = exp_raw.replace("\\n", "\n").rstrip("\n")
        actual = (err_b if err_b else out_b).decode("utf-8", "replace").rstrip("\n")
        if actual != exp:
            failings.append((inp, exp, actual))
    successes = total - len(failings)
    total_time = sum(runtimes)
    peak_mem = max(mems) if mems else 0
    return successes, total, total_time, peak_mem, failings

# ---------------------------------------------------------------------- Load Tests

def load_tests(task: str) -> List[Tuple[bytes, str]]:
    """Load golden test cases for a task from CSV.

    Expects a CSV at ``GOLD_DIR/<task>.csv`` with columns including:
    - ``input_hex`` (hex-encoded bytes)
    - ``expected_output`` (reference output string)
    Optionally ``input_readable`` is used as a fallback when hex decoding fails.

    Parameters
    ----------
    task : str
        Task identifier (file stem).

    Returns
    -------
    List[Tuple[bytes, str]]
        List of (input_bytes, expected_output_str). Empty if CSV is missing.
    """
        
    csv_path = GOLD_DIR / f"{task}.csv"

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

# ---------------------------------------------------------------------- CodeBLEU

def codebleu_score(src: Path) -> float:
    """Compute CodeBLEU similarity for a candidate source against a target.

    Compares the repaired source against a reference file located at:
    ``CODE_ROOT/target_c/<src.name>``. Returns 0.0 if the target is absent
    or if CodeBLEU computation fails.

    Parameters
    ----------
    src : Path
        Path to the candidate C source file.

    Returns
    -------
    float
        CodeBLEU score in [0, 1].
    """

    tgt = CODE_ROOT / "target_c" / src.name
    if not tgt.exists():
        return 0.0
    try:
        return calc_codebleu([tgt.read_text()], [src.read_text()], lang="c").get("codebleu", 0.0)
    except Exception as e:
        log.warning("CodeBLEU Error at %s: %s", src.name, e)
        return 0.0

# ---------------------------------------------------------------------- Collect Candidates

def gather_repaired() -> List[Tuple[str, str, Path]]:
    """Discover repaired candidate sources with version prioritization.

    Directory layout:
        REPAIRED_ROOT/<configuration>/<model>/<version>/*.c

    For each (configuration, model), pick at most one versioned file per task
    (file stem), honoring SUB_ORDER (first match wins).

    Returns
    -------
    List[Tuple[str, str, Path]]
        Sequence of (configuration, model, source_path) triplets.
    """

    results: List[Tuple[str,str,Path]] = []
    if not REPAIRED_ROOT.exists():
        log.error("Repaired folder %s does not exist!", REPAIRED_ROOT)
        return results

    for config_dir in sorted(REPAIRED_ROOT.iterdir()):
        if not config_dir.is_dir():
            continue
        config = config_dir.name
        for model_dir in sorted(config_dir.iterdir()):
            if not model_dir.is_dir():
                continue
            model = model_dir.name
            log.info(model)
            # Map stem -> file path
            stem_map: dict[str, Path] = {}
            for ver in SUB_ORDER:
                ver_dir = model_dir / ver
                if not ver_dir.is_dir():
                    continue
                for cfile in ver_dir.glob("*.c"):
                    if cfile.stem not in stem_map:
                        stem_map[cfile.stem] = cfile
            for stem, path in sorted(stem_map.items()):
                results.append((config, model, path))
    return results


def gather_refac() -> List[Tuple[str, str, Path]]:
    """Discover refactored candidate sources.

    Directory layout:
        REFAC_ROOT/<model>/*.c
    """
    results: List[Tuple[str, str, Path]] = []
    if not REFAC_ROOT.exists():
        return results

    for model_dir in sorted(REFAC_ROOT.iterdir()):
        if not model_dir.is_dir():
            continue
        model = model_dir.name

        stem_map: dict[str, Path] = {}
        for cfile in model_dir.glob("*.c"):
            stem_map[cfile.stem] = cfile

        for stem, path in sorted(stem_map.items()):
            results.append((REFAC_CONFIG, model, path))
    return results


def gather_rulebased() -> List[Tuple[str, str, Path]]:
    """Discover rule-based translation artifacts.

    Directory layout:
        RULEBASED_ROOT/<translator>/*.{c,s}
    """
    results: List[Tuple[str, str, Path]] = []
    if not RULEBASED_ROOT.exists():
        return results

    for translator_dir in sorted(RULEBASED_ROOT.iterdir()):
        if not translator_dir.is_dir():
            continue
        translator = translator_dir.name

        for source in sorted(translator_dir.glob("*")):
            if source.is_file() and source.suffix in {".c", ".s"}:
                results.append((RULEBASED_CONFIG, translator, source))

    return results

# ---------------------------------------------------------------------- Main

def main():
    """Entry point: evaluate all discovered candidates and write summary CSV.

    Writes a header row to OUT_CSV with the following columns:
    configuration, model, task, compile_ok, compile_err,
    total_tests, passed, failed, total_exec_s, peak_mem_kb, codebleu

    Behavior
    --------
    - Registers a SIGALRM handler to enforce SUITE_TIMEOUT per task.
    - Skips tasks without golden tests.
    - On compile failure, marks all tests as failed.
    - On suite timeout, writes a timeout row with all tests counted as failed.
    """
    
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUT_CSV.open("w", newline='') as csv_f:
        wr = csv.writer(csv_f)
        wr.writerow([
            "configuration", "model", "task",
            "compile_ok", "compile_err",
            "total_tests", "passed", "failed",
            "total_exec_s", "peak_mem_kb", "codebleu"
        ])

        signal.signal(signal.SIGALRM, _timeout_handler)

        candidates = gather_repaired()
        if INCLUDE_REFAC:
            candidates += gather_refac()
        if INCLUDE_RULEBASED:
            candidates += gather_rulebased()

        for idx, (config, model, src) in enumerate(candidates, 1):
            task = src.stem
            log.info("[%d] %s / %s / %s", idx, config, model, task)
            tests = load_tests(task)
            if not tests:
                log.warning("No tests for %s:%s", config, task)
                wr.writerow([
                    config, model, task,
                    False, "no_test_data",
                    0, 0, 0,
                    0.0, 0, 0.0
                ])
                continue

            with tempfile.TemporaryDirectory() as tmp:
                exe = Path(tmp) / task
                ok, err = compile_c(src, exe)
                if not ok:
                    wr.writerow([
                        config, model, task,
                        False, err,
                        len(tests), 0, len(tests),
                        0.0, 0, 0.0
                    ])
                    continue

                cb = codebleu_score(src)

                try:
                    signal.alarm(SUITE_TIMEOUT)
                    passed, total, total_time, peak_mem, _ = run_tests_parallel(
                        exe, tests
                    )
                    signal.alarm(0)
                except SuiteTimeout:
                    signal.alarm(0)
                    log.error("Testsuite Timeout for %s", task)
                    # Timeout: Mark all tests as failed
                    wr.writerow([
                        config, model, task,
                        True, "",
                        len(tests), 0, len(tests),
                        SUITE_TIMEOUT, 0, f"{cb:.3f}"
                    ])
                    continue

                failed = total - passed
                wr.writerow([
                    config, model, task,
                    True, "",
                    total, passed, failed,
                    f"{total_time:.3f}", peak_mem,
                    f"{cb:.3f}"
                ])

                                                                 
    log.info("Done - Summary in %s", OUT_CSV)

if __name__ == "__main__":
    main()
