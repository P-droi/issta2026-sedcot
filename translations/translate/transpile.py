"""
Batch-transpile COBOL sources to C.

This script scans ``<root>/cobol`` for ``*.cob`` files and attempts to
transpile each to a C executable using ``cobc -x``, writing results under
``<root>/transp_c``.

Behavior
--------
- Logs INFO to console and DEBUG to ``/logs/transpiler.log``.
- On ``cobc`` failure for a file, the original COBOL file is removed
  (as per existing logic) and the error is logged; processing continues.
- At the end, a success summary is logged.
"""

import os
from pathlib import Path
import logging
import subprocess
import argparse
import tempfile
import shutil

def setup_logger():
    logger = logging.getLogger("transpiler")
    logger.setLevel(logging.DEBUG)
    console = logging.StreamHandler()
    console.setLevel(logging.INFO)
    fileh = logging.FileHandler("/logs/transpiler.log")
    fileh.setLevel(logging.DEBUG)
    fmt = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")
    console.setFormatter(fmt)
    fileh.setFormatter(fmt)
    logger.addHandler(console)
    logger.addHandler(fileh)
    return logger

logger = setup_logger()


def transpile_cobol(root_dir: Path):
    """Transpile all ``*.cob`` files under ``root_dir/cobol`` to C artifacts.

    For each COBOL file:
    - Invoke ``cobc -x <input.cob> -o <transp_c/base>.c``.
    - On success, log the output path and increment counters.
    - On ``cobc`` failure, log diagnostics, delete the source file (current behavior),
      and continue with the next file.

    Parameters
    ----------
    root_dir : Path
        Project root containing the ``cobol`` directory and target ``transp_c``.
    """
    cobol_dir = root_dir / 'cobol'
    c_out_dir = root_dir / 'transp_c'
    logger.info(f"Starting transpilation from {cobol_dir}")

    for d in [c_out_dir]:
        d.mkdir(parents=True, exist_ok=True)
        logger.debug(f"Ensured directory: {d}")

    if not cobol_dir.exists():
        logger.error(f"COBOL directory does not exist: {cobol_dir}")
        return

    all_cobol_files = sorted(cobol_dir.glob('*.cob'))
    num_cobol_files = len(all_cobol_files)

    logger.info("COBOL -> C transpilation started.")
    num_succ_c_transps = 0
    for cobol_file in all_cobol_files:
        base = cobol_file.stem  # e.g., '03145'
        logger.info(f"Processing COBOL file: {cobol_file.name}")

        c_target = c_out_dir / f"{base}.c"
        logger.info(f"Transpiling {cobol_file.name} -> C ({c_target.name})")
        try:
            subprocess.run([
                'cobc', '-x', str(cobol_file), '-o', str(c_target)
            ], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            logger.info(f"C output written to {c_target}")
            num_succ_c_transps += 1
        except subprocess.CalledProcessError as e:
            logger.error(f"Failed to transpile {cobol_file.name} to C: {e.stderr.decode().strip()}")
            os.remove(cobol_file)
            logger.error(f"Removed {cobol_file.name}")
            continue
    logger.info("COBOL -> C transpilation finished.")

    logger.info("Transpilation process completed.")
    logger.info(f"Successful C transpilations: {num_succ_c_transps} / {num_cobol_files}.")

if __name__ == '__main__':
    transpile_cobol(Path('/code').resolve())
