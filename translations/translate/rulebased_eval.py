"""
This script executes TinyCOBOL, capturing generated assembler output.

This script scans ``/code/cobol`` for COBOL programs and, for each source,
invokes TinyCOBOL.

Outputs are written below ``/code/rulebased/<translator>`` and named after the
original COBOL stem whenever the translator emits a single source artifact.
If a translator emits multiple source files, they are stored under a
translator-specific subdirectory named after the program stem.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import Iterable, List, Sequence, Tuple


CODE_ROOT = Path("/code")
COBOL_ROOT = CODE_ROOT / "cobol"
RULEBASED_ROOT = CODE_ROOT / "rulebased"
LOG_PATH = Path("/logs/rulebased_eval.log")
SKIP_EXISTING = os.getenv("RULEBASED_SKIP_EXISTING", "0").lower() in {"1", "true", "yes"}


def setup_logger() -> logging.Logger:
    logger = logging.getLogger("rulebased_eval")
    logger.setLevel(logging.DEBUG)

    if logger.handlers:
        return logger

    console = logging.StreamHandler()
    console.setLevel(logging.INFO)

    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    fileh = logging.FileHandler(LOG_PATH)
    fileh.setLevel(logging.DEBUG)

    fmt = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")
    console.setFormatter(fmt)
    fileh.setFormatter(fmt)

    logger.addHandler(console)
    logger.addHandler(fileh)
    return logger


logger = setup_logger()

Artifact = Tuple[str, bytes]


def is_free_format(source: Path) -> bool:
    for line in source.read_text(encoding="utf-8", errors="ignore").splitlines():
        stripped = line.lstrip()
        if not stripped:
            continue
        if stripped.startswith("*>"):
            return True
        if line[:6].strip():
            return True
        return False
    return True


def write_outputs(translator: str, stem: str, artifacts: Sequence[Artifact]) -> List[Path]:
    base_dir = RULEBASED_ROOT / translator
    base_dir.mkdir(parents=True, exist_ok=True)

    if len(artifacts) == 1:
        suffix = Path(artifacts[0][0]).suffix
        dest = base_dir / f"{stem}{suffix}"
        dest.write_bytes(artifacts[0][1])
        return [dest]

    dest_dir = base_dir / stem
    if dest_dir.exists():
        shutil.rmtree(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)

    written: List[Path] = []
    for name, content in artifacts:
        dest = dest_dir / Path(name).name
        dest.write_bytes(content)
        written.append(dest)
    return written


def run_command(
    cmd: Sequence[str],
    cwd: Path,
    env: dict[str, str] | None = None,
    timeout: int | None = None,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    logger.debug("Running command in %s: %s", cwd, " ".join(cmd))
    return subprocess.run(
        cmd,
        cwd=cwd,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=check,
        timeout=timeout,
    )


def extract_failure_reason(text: str) -> str:
    interesting_markers = (
        "Analyzer Error",
        "error:",
        "error ",
        "Unexpected",
        "Expected",
        "Compilation process cancelled",
        "Unhandled exception",
        "fatal error",
        "No input file name provided",
    )
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    selected: List[str] = []
    for line in lines:
        if any(marker in line for marker in interesting_markers):
            selected.append(line)
        if len(selected) == 3:
            break
    if selected:
        return " | ".join(selected)
    return lines[-1] if lines else "translator exited without producing diagnostics"


def translator_targets(translator: str, stem: str) -> Iterable[Path]:
    base = RULEBASED_ROOT / translator
    suffix = {
        "tinycobol": ".s",
    }[translator]
    yield base / f"{stem}{suffix}"
    yield base / stem


def should_skip(translator: str, stem: str) -> bool:
    if not SKIP_EXISTING:
        return False
    return any(path.exists() for path in translator_targets(translator, stem))


def collect_artifacts(paths: Sequence[Path]) -> List[Artifact]:
    return [(path.name, path.read_bytes()) for path in paths]


def run_tinycobol(src: Path) -> List[Artifact]:
    free_flag = "-X" if is_free_format(src) else "-F"
    with tempfile.TemporaryDirectory(prefix=f"tinycobol_{src.stem}_") as tmp:
        tmpdir = Path(tmp)
        local_src = tmpdir / src.name
        shutil.copy2(src, local_src)

        env = os.environ.copy()
        env["LD_LIBRARY_PATH"] = ":".join(
            filter(None, ["/usr/local/db4.8/lib", "/usr/local/lib", env.get("LD_LIBRARY_PATH", "")])
        )

        result = run_command(
            ["htcobol", "-S", "-t", free_flag, local_src.name],
            cwd=tmpdir,
            env=env,
            check=False,
        )
        if result.returncode != 0 and result.stderr.strip():
            logger.debug("TinyCOBOL stderr for %s:\n%s", src.name, result.stderr.strip())

        artifacts = sorted(tmpdir.glob("*.s"))
        if not artifacts:
            raise RuntimeError(extract_failure_reason("\n".join([result.stdout, result.stderr])))
        return collect_artifacts(artifacts)


def translate_all() -> None:
    if not COBOL_ROOT.exists():
        raise FileNotFoundError(f"COBOL directory not found: {COBOL_ROOT}")

    RULEBASED_ROOT.mkdir(parents=True, exist_ok=True)
    cobol_files = sorted(
        [*COBOL_ROOT.glob("*.cob"), *COBOL_ROOT.glob("*.cbl")],
        key=lambda path: path.name,
    )

    translators = {
        "tinycobol": run_tinycobol,
    }
    summary = {name: {"ok": 0, "failed": 0, "skipped": 0} for name in translators}

    for src in cobol_files:
        for name, runner in translators.items():
            if should_skip(name, src.stem):
                summary[name]["skipped"] += 1
                continue

            try:
                artifacts = runner(src)
                write_outputs(name, src.stem, artifacts)
                summary[name]["ok"] += 1
            except Exception as exc:
                summary[name]["failed"] += 1
                reason = str(exc)
                logger.debug("%s failed for %s: %s", name, src.name, reason)

    for name, counts in summary.items():
        logger.info(
            "%s summary: ok=%d failed=%d skipped=%d",
            name,
            counts["ok"],
            counts["failed"],
            counts["skipped"],
        )


if __name__ == "__main__":
    translate_all()
