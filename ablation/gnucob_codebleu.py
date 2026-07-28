#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Compute CodeBLEU for C files in `transp_c/` against reference files in `target_c/`.

For each `transp_c/<name>.c` this script looks up `target_c/<name>.c`.
If the reference is missing or CodeBLEU fails, the score is 0.0.

Output: CSV with columns: file, codebleu
"""

from __future__ import annotations

import csv
import logging
import os
from pathlib import Path

from codebleu import calc_codebleu

# -----------------------------
# Configuration
# -----------------------------
CODE_ROOT   = Path(os.getenv("CODE_ROOT", "/code"))
TRANSP_DIR  = CODE_ROOT / "transp_c"
TARGET_DIR  = CODE_ROOT / "target_c"
LOG_FILE    = Path(os.getenv("LOG_FILE", "/logs/codebleu_transp.log"))
OUT_CSV     = Path(os.getenv("OUT_CSV", "./ablation/gnucob_codebleu.csv"))

# -----------------------------
# Logging (simple, to stdout + file)
# -----------------------------
LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.StreamHandler(), logging.FileHandler(LOG_FILE)],
)
log = logging.getLogger("codebleu-transp")

# -----------------------------
# Helpers
# -----------------------------
def codebleu_score(transp_path: Path) -> float:
    """
    Compute CodeBLEU(transpiled, target) in language 'c'.

    Returns 0.0 if the target reference is missing or if CodeBLEU errors.
    """
    target_path = TARGET_DIR / transp_path.name
    if not target_path.exists():
        log.warning("Missing reference: %s", target_path)
        return 0.0
    try:
        ref = target_path.read_text()
        hyp = transp_path.read_text()
        return float(calc_codebleu([ref], [hyp], lang="c").get("codebleu", 0.0))
    except Exception as e:
        log.warning("CodeBLEU failed for %s: %r", transp_path.name, e)
        return 0.0

# -----------------------------
# Main
# -----------------------------
def main() -> None:
    if not TRANSP_DIR.exists():
        log.error("Directory not found: %s", TRANSP_DIR)
        return

    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)

    files = sorted(TRANSP_DIR.glob("*.c"))
    log.info("Found %d C files in %s", len(files), TRANSP_DIR)

    with OUT_CSV.open("w", newline="", encoding="utf-8") as fh:
        wr = csv.writer(fh)
        wr.writerow(["file", "codebleu"])

        for idx, cfile in enumerate(files, 1):
            log.info("[%d/%d] %s", idx, len(files), cfile.name)
            score = codebleu_score(cfile)
            wr.writerow([cfile.name, f"{score:.6f}"])
            fh.flush()

    log.info("Done. CSV written to %s", OUT_CSV)

if __name__ == "__main__":
    main()
