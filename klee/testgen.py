#!/usr/bin/env python3
"""
KLEE-based test generation and coverage extraction pipeline for transpiled C.

This script automates the following workflow for each C snippet found in
``SNIPPETS_DIR``:

1) **Test generation with KLEE**
   - Compile snippet to LLVM bitcode, link with required libraries,
     and run KLEE with configuration geared towards coverage-driven search.
   - Export all generated ``.ktest`` inputs to a human-readable format and
     a CSV (hex-encoded input + observed output via replay).

2) **Coverage measurement with gcov**
   - Build a gcov-instrumented binary for the snippet.
   - Replay the generated ``.ktest`` inputs against that binary.
   - Run ``gcov -b`` to produce branch/line/call coverage data.
   - Coverage summaries are later aggregated by other scripts.

Outputs, logs, and intermediate artifacts are written under ``OUTPUT_BASE``.

Notes
-----
- External tools required on PATH: clang/llvm-link (13–15), klee, klee-replay,
  ktest-tool, gcc, gcov.
- Timeouts are enforced for KLEE, replay, and coverage steps to keep the
  pipeline bounded.
"""

import os
import subprocess
import shutil
import re
import logging
import csv
import pathlib
import tempfile
import stat

# ---------------------------------------------------------------------------
# Constants / Paths
# ---------------------------------------------------------------------------
SNIPPETS_DIR = "/transp_c"              # Directory with input C snippets (*.c)
OUTPUT_BASE = "/tests"                  # Root for per-snippet outputs
LOG_FILE = os.path.join(OUTPUT_BASE, "testgen.log")  # Detailed pipeline log

# ---------------------------------------------------------------------------
# Tunables
# ---------------------------------------------------------------------------
# Upper bound on KLEE instruction count across all states.
MAX_KLEE_INSTR     = 80_000_000
# Per-state timeout for KLEE (seconds).
KLEE_STATE_TIMEOUT = 120
# Timeout for coverage tools (replay + gcov), in seconds.
COV_TIMEOUT        = 300
# Global timeout for each KLEE invocation (seconds).
KLEE_TIMEOUT       = 1200
# ---------------------------------------------------------------------------


def setup_logging():
    os.makedirs(OUTPUT_BASE, exist_ok=True)
    logger = logging.getLogger('testgen')
    logger.setLevel(logging.DEBUG)
    fmt = logging.Formatter('%(asctime)s %(levelname)s: %(message)s')
    
    ch = logging.StreamHandler()
    ch.setLevel(logging.INFO)
    ch.setFormatter(fmt)
    logger.addHandler(ch)
    
    fh = logging.FileHandler(LOG_FILE)
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(fmt)
    logger.addHandler(fh)
    return logger

logger = setup_logging()


def run_command(cmd, cwd=None, timeout=None):
    """Run a subprocess command with logging and error/timeout handling.

    Parameters
    ----------
    cmd : List[str]
        Command and arguments to execute.
    cwd : Optional[str]
        Working directory for the subprocess. Defaults to current directory.
    timeout : Optional[int | float]
        Wall-clock timeout in seconds.

    Returns
    -------
    str
        Captured stdout as text.

    Raises
    ------
    subprocess.TimeoutExpired
        If the process exceeds the given timeout.
    RuntimeError
        If the command exits with a non-zero return code.
    """
     
    logger.debug(f"Running: {' '.join(cmd)} (cwd={cwd or os.getcwd()})")
    try:
        proc = subprocess.run(
            cmd, cwd=cwd,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, timeout=timeout
        )
    except subprocess.TimeoutExpired:
        logger.error(f"Timeout ({timeout}s) at: {' '.join(cmd)}")
        raise
    if proc.stdout.strip():
        logger.debug(f"stdout:\n{proc.stdout}")
    if proc.stderr.strip():
        logger.debug(f"stderr:\n{proc.stderr}")
    if proc.returncode != 0:
        logger.error(f"Command failed ({proc.returncode}): {' '.join(cmd)}")
        logger.error(f"stderr while linking:\n{proc.stderr.strip()}")
        raise RuntimeError(f"Command failed: {' '.join(cmd)}")
    return proc.stdout


def find_entry_function(c_code: str) -> str:
    """Heuristically detect a COBOL entry wrapper call in translated C code.

    Looks for a call pattern like: ``cob_stop_run(<entry>(...))`` and returns
    the detected function name. If not found, returns ``None``.

    Parameters
    ----------
    c_code : str
        Full C source text.

    Returns
    -------
    str
        Detected entry function name, or ``None`` if not present.
    """
    m = re.search(r'cob_stop_run\s*\(\s*([A-Za-z_][A-Za-z0-9_]*)\s*\(', c_code)
    if m:
        entry = m.group(1)
        logger.info(f"Found entry function: {entry}")
        return entry
    logger.info("No entry function found")
    return None

def link_bitcode(orig_bc: str, combined_bc: str):
    """Link original LLVM bitcode with required runtime libraries.

    Tries llvm-link versions 13..15 in order. Overwrites ``combined_bc`` if it
    exists (fixing permissions if necessary).

    Parameters
    ----------
    orig_bc : str
        Path to the snippet's primary bitcode file.
    combined_bc : str
        Output path for the linked bitcode.
    """
    if os.path.exists(combined_bc):
        try:
            os.remove(combined_bc)
        except PermissionError:
            os.chmod(combined_bc, 0o644)
            os.remove(combined_bc)

    for linkcmd in ('llvm-link-13', 'llvm-link-14', 'llvm-link-15'):
        if shutil.which(linkcmd):
            logger.info(f"Linking with {linkcmd}")
            run_command([linkcmd, orig_bc,
                         '/opt/llvm-libs/libcob.bca',
                         '-o', combined_bc])
            return
    raise RuntimeError("llvm-link not found")

def build_replay_binary(c_file: str, out_bin: str) -> str:
    """Build a minimal replay binary for running generated testcases.

    Copies the snippet and its adjacent headers into a temp workdir, compiles
    the snippet to an object, links it with a small SIGINT-stub and COBOL/GMP
    runtimes, then outputs an executable at ``out_bin``.

    Parameters
    ----------
    c_file : str
        Path to the snippet source file.
    out_bin : str
        Desired path for the replay executable.

    Returns
    -------
    str
        The ``out_bin`` path (for convenience).
    """
    workdir = os.path.dirname(out_bin)
    os.makedirs(workdir, exist_ok=True)

    base     = os.path.splitext(os.path.basename(c_file))[0]
    src_name = os.path.basename(c_file)

    orig_dir = os.path.dirname(c_file)
    for fn in os.listdir(orig_dir):
        if fn == src_name or (
            fn.startswith(base) and fn.endswith(('.h', '.c.h', '.c.l.h'))
        ):
            shutil.copy2(os.path.join(orig_dir, fn), workdir)

    stub_o = ensure_stub_object(workdir)

    run_command(['clang', '-g', '-O0', '-funsigned-char',
                 '-I.',                     
                 '-c', src_name, '-o', f'{base}.o'],
                cwd=workdir)

    run_command(['clang', '-g', '-O0',
                 f'{base}.o', stub_o,
                 '-lcob', '-lgmp', '-lgmpxx',
                 '-o', os.path.basename(out_bin)],
                cwd=workdir)

    return out_bin

def dump_ktest_files(ktest_source, program_exec, csv_path):
    """Dump KLEE .ktest inputs to readable text and collect replay outputs.

    For each ``.ktest``:
    - Use ``ktest-tool`` to produce a human-readable dump (saved in
      ``readable_tests``).
    - Replay it via ``klee-replay`` against ``program_exec`` and capture the
      program output (stderr lines starting with ``KLEE:`` are omitted).
    - Write a CSV row with (ktest_file, program, input_hex, output).

    Parameters
    ----------
    ktest_source : str | List[str]
        Either a directory containing ``.ktest`` files or an explicit list of
        ``.ktest`` paths.
    program_exec : str
        Path to the executable to replay tests against.
    csv_path : str
        Output CSV path for aggregated testcases.

    Raises
    ------
    ValueError
        If ``ktest_source`` is neither a directory nor a non-empty list.
    """
    if isinstance(ktest_source, str) and os.path.isdir(ktest_source):
        ktest_files = [os.path.join(ktest_source, f)
                       for f in os.listdir(ktest_source)
                       if f.endswith('.ktest')]
        base_dir = os.path.dirname(ktest_source)         
    elif isinstance(ktest_source, list) and ktest_source:
        ktest_files = ktest_source
        base_dir = os.path.dirname(os.path.abspath(ktest_files[0]))
        base_dir = os.path.dirname(base_dir)              
    else:
        raise ValueError(f"Invalid source for ktest files: {ktest_source}")

    readable_dir = os.path.join(base_dir, "readable_tests")
    os.makedirs(readable_dir, exist_ok=True)

    os.makedirs(os.path.dirname(csv_path) or '.', exist_ok=True)
    rows = []

    for ktest_file in ktest_files:
        base_name = os.path.basename(os.path.splitext(ktest_file)[0])

        dump_txt = run_command(['ktest-tool', ktest_file])
        (pathlib.Path(readable_dir) /
         f'{base_name}.txt').write_text(dump_txt, encoding='utf-8')

        m = re.search(r"object 0:\s*hex\s*:\s*0x([0-9A-Fa-f]+)", dump_txt)
        text_content = m.group(1)

        raw_out = run_command(['klee-replay', program_exec, ktest_file], timeout=COV_TIMEOUT)
        
        output_text = '\n'.join(
            ln for ln in raw_out.splitlines() if not ln.startswith('KLEE:')
        )

        rows.append({
            'ktest_file': os.path.basename(ktest_file),
            'program'   : os.path.basename(program_exec),
            'input_hex' : text_content,
            'output'    : output_text.replace('\n', '\\n')
        })

    with open(csv_path, 'w', newline='', encoding='utf-8') as csvfile:
        writer = csv.DictWriter(csvfile,
                                fieldnames=['ktest_file', 'program',
                                            'input_hex', 'output'])
        writer.writeheader()
        writer.writerows(rows)

    print(f"CSV with {len(rows)} test cases written: {csv_path}")


def ensure_stub_object(workdir: str) -> str:
    """Ensure a small object file is present that neutralizes SIGINT raises.

    Creates (if missing) ``ignore_sigint.c`` and compiles it into
    ``ignore_sigint.o`` in the given workdir. The function overrides ``raise``
    to avoid deliveries of SIGINT interfering with replay.

    Parameters
    ----------
    workdir : str
        Directory where the stub sources/objects should live.

    Returns
    -------
    str
        Path to the compiled object file.
    """
    stub_c = os.path.join(workdir, 'ignore_sigint.c')
    stub_o = os.path.join(workdir, 'ignore_sigint.o')
    if not os.path.exists(stub_o):
        with open(stub_c, 'w') as fh:
            fh.write('#include <signal.h>\nint raise(int sig){if(sig==SIGINT) return 0;return 0;}')
        run_command(['gcc', '-c', '-O0', '-fno-pie', stub_c, '-o', stub_o])
    return stub_o

def build_gcov_binary(c_file: str, out_bin: str):
    """Build a gcov-instrumented binary for coverage replay.

    Copies the snippet and adjacent headers to a working directory, compiles
    with ``--coverage`` flags, and links against COBOL/GMP libraries.

    Parameters
    ----------
    c_file : str
        Path to the snippet source file.
    out_bin : str
        Output path for the gcov-instrumented executable (basename used).
    """
    workdir = os.path.dirname(out_bin)
    os.makedirs(workdir, exist_ok=True)

    base     = os.path.splitext(os.path.basename(c_file))[0]   # p02547
    src_name = os.path.basename(c_file)                        # p02547.c

    for fn in os.listdir(os.path.dirname(c_file)):
        if fn == src_name or (fn.startswith(base) and
                              fn.endswith(('.h', '.c.h', '.c.l.h'))):
            shutil.copy2(os.path.join(os.path.dirname(c_file), fn), workdir)

    stub_o = ensure_stub_object(workdir)

    run_command([
        'gcc', '-g', '-O0', '--coverage', '-fno-pie',
        '-I.', '-c', src_name,              # <-- -c!
        '-o', base + '.o'
    ], cwd=workdir)

    run_command([
        'gcc', '--coverage', '-fno-pie', '-no-pie',
        base + '.o', stub_o,
        '-lcob', '-lgmp',
        '-o', os.path.basename(out_bin)
    ], cwd=workdir, timeout=COV_TIMEOUT)

def replay_tests(gcov_bin: str, klee_out: str, workdir: str, src_name: str):
    """Replay all .ktest inputs against a gcov-instrumented binary and run gcov.

    Steps
    -----
    1) Remove any stale ``.gcda`` files.
    2) Replay inputs with ``klee-replay``.
    3) Invoke ``gcov -b`` to produce coverage summaries.

    Parameters
    ----------
    gcov_bin : str
        Path to the gcov-instrumented executable.
    klee_out : str
        Directory containing KLEE output (e.g., ``klee-out-0``) with ``.ktest``.
    workdir : str
        Working directory where coverage artifacts should be produced.
    src_name : str
        Source filename (for ``gcov`` invocation).
    """
    for f in os.listdir(workdir):
        if f.endswith('.gcda'):
            os.remove(os.path.join(workdir, f))

    ktests = [os.path.join(klee_out, f)
              for f in os.listdir(klee_out) if f.endswith('.ktest')]
    run_command(['klee-replay', gcov_bin] + ktests,
                cwd=workdir, timeout=COV_TIMEOUT)
    result = run_command(['gcov', '-b', src_name],
                         cwd=workdir, timeout=COV_TIMEOUT)
    logger.debug(result)

def coverage_for_snippet(c_file: str, snippet_out: str):
    """Build coverage binary and collect coverage after test replay.

    Parameters
    ----------
    c_file : str
        Path to the snippet source.
    snippet_out : str
        Directory used for per-snippet artifacts (klee-out, gcov files, etc.).
    """
    base      = os.path.splitext(os.path.basename(c_file))[0]
    src_name  = os.path.basename(c_file)
    klee_out  = os.path.join(snippet_out, 'klee-out-0')
    gcov_bin  = os.path.join(snippet_out, base + '_gcov')

    build_gcov_binary(c_file, gcov_bin)                     
    replay_tests(gcov_bin, klee_out, snippet_out, src_name)

def generate_tests_only(c_file: str, snippet_out: str):
    """Run KLEE to generate testcases and export them to CSV/readable text.

    Produces:
    - Linked LLVM bitcode (``*_combined.bc``).
    - KLEE outputs under ``klee-out-0``.
    - Replay binary (``*_replay``) to execute inputs.
    - CSV with testcases at ``<snippet_out>/readable_tests/tests.csv``.

    Parameters
    ----------
    c_file : str
        Path to the snippet source file.
    snippet_out : str
        Directory for all per-snippet artifacts (will be created).
    """
    base = os.path.splitext(os.path.basename(c_file))[0]
    snippet_out = os.path.join(OUTPUT_BASE, base)
    os.makedirs(snippet_out, exist_ok=True)
    logger.info(f"--- Start Processing: {c_file} ---")

    code = open(c_file).read()
    entry = find_entry_function(code)

    orig_bc = os.path.join(snippet_out, f"{base}.bc")

    run_command(['clang', '-O1', '-funsigned-char', '-Dstatic=', '-emit-llvm', '-g', '-c', c_file, '-o', orig_bc])

    combined_bc = os.path.join(snippet_out, f"{base}_combined.bc")
    link_bitcode(orig_bc, combined_bc)
    target_bc = combined_bc

    klee_cmd = [
        'klee', 
        '--libc=uclibc', 
        '--posix-runtime', 
        '--optimize',
        '-readable-posix-inputs',
        '--search=nurs:covnew',
        '--only-output-states-covering-new',
        "--external-calls=all",
        "--use-batching-search",
        "--batch-instructions=1000",
        f"--max-instructions={MAX_KLEE_INSTR}",
        f"--max-time={KLEE_STATE_TIMEOUT}",
        "--watchdog",                
        "-link-llvm-lib=/opt/llvm-libs/libgmp.bc", 
        "-link-llvm-lib=/opt/llvm-libs/libgmpxx.bc",
        target_bc,
        "-sym-stdin", "10"
    ]

    run_command(klee_cmd, timeout=KLEE_TIMEOUT)

    replay_bin = build_replay_binary(c_file,
                                     os.path.join(snippet_out, base + '_replay'))

    klee_out = os.path.join(snippet_out, 'klee-out-0')
    dump_ktest_files(klee_out, replay_bin,
                     os.path.join(snippet_out, 'readable_tests', 'tests.csv'))


def main():
    """Entry point: iterate over snippets and run generation + coverage phases.

    For each ``*.c`` file under ``SNIPPETS_DIR``:
    - Run KLEE-based test generation (with timeouts and robust logging).
    - Attempt coverage replay/collection (gcov). Any step failure is logged and
      processing continues with the next snippet.
    """
    
    os.makedirs(OUTPUT_BASE, exist_ok=True)
    snippets = []

    for fn in os.listdir(SNIPPETS_DIR):
        if fn.endswith('.c'):
            c_path = os.path.join(SNIPPETS_DIR, fn)
            outdir = os.path.join(OUTPUT_BASE,
                                  os.path.splitext(fn)[0])
            snippets.append((c_path, outdir))
            try:
                generate_tests_only(c_path, outdir)
            except subprocess.TimeoutExpired:
                logger.warning(f"KLEE Timeout for {c_path}")
            except Exception as e:
                logger.error(f"KLEE Error at {fn}: {e}")

            try:
                coverage_for_snippet(c_path, outdir)
            except subprocess.TimeoutExpired:
                logger.warning(f"Coverage Timeout for {c_path}")
            except Exception as e:
                logger.error(f"Coverage Error at {c_path}: {e}")


if __name__ == '__main__':
    main()
