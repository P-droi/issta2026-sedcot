#!/usr/bin/env python3
"""
LLM readability scoring for ablation results.

This script adds a readability score (1–5) and a short justification to each
row in ``ablation.csv``. It also produces comparable scores for baseline C
sources (transpiled GnuCOBOL, human references) and LLM-refactored C outputs.

High-level flow
---------------
1) Load ablation.csv and (optionally) filter by configuration.
2) Resolve repaired C sources and score readability via OpenRouter.
3) Independently score ``transp_c/``, ``target_c/``, and ``ref_c/`` outputs.
4) Write ``ablation_full_llm_eval.csv`` with two added columns:
   - llm_eval
   - llm_reasoning
"""
from __future__ import annotations

import csv
import json
import logging
import os
import re
import subprocess
import sys
import time
import textwrap
import urllib.request
from pathlib import Path
from typing import Dict, List, Tuple

# ---------------------------------------------------------------------- Config
CODE_ROOT = Path(os.getenv("CODE_ROOT", "/code"))
REPAIRED_ROOT = CODE_ROOT / "repaired"
REFAC_ROOT = CODE_ROOT / "ref_c"
IN_CSV = Path(os.getenv("IN_CSV", "./ablation/ablation.csv"))
OUT_CSV = Path(os.getenv("OUT_CSV", "./ablation/ablation_llm_eval.csv"))
TRANSP_C_DIR = CODE_ROOT / "transp_c"
TARGET_C_DIR = CODE_ROOT / "target_c"

SUB_ORDER = ("v3", "v2", "v1", "compiling")

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "x-ai/grok-code-fast-1")
OPENROUTER_URL = os.getenv("OPENROUTER_URL", "https://openrouter.ai/api/v1/chat/completions")
OPENROUTER_REFERRER = os.getenv("OPENROUTER_REFERRER", "")
OPENROUTER_APP_NAME = os.getenv("OPENROUTER_APP_NAME", "")

SLEEP_SECS = float(os.getenv("SLEEP_SECS", "0.3"))
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))

LOG_FILE = Path(os.getenv("LOG_FILE", "/logs/llm_eval.log"))

# Parallel sharding (set SHARD_INDEX to run a single shard).
SHARD_COUNT = int(os.getenv("SHARD_COUNT", "4"))
SHARD_INDEX = os.getenv("SHARD_INDEX", "").strip()

# Ablation rows to score. Default is the \"full\" SEDCoT pipeline.
REPAIRED_CONFIG_FILTER = os.getenv("REPAIRED_CONFIG_FILTER", "full").strip()

# Label used for LLM-refactored outputs under /code/ref_c.
REFAC_CONFIG = os.getenv("REFAC_CONFIG", "refac").strip() or "refac"

# Optional subset for faster runs.
# If DEFAULT_TARGETS is empty, all tasks are processed.
# Set DEFAULT_TARGETS = () to score the full dataset.
DEFAULT_TARGETS = ()
TARGET_TASKS = tuple(t.strip() for t in DEFAULT_TARGETS if t.strip())

# Optional override for target selection (comma-separated stems).
# Use LLM_EVAL_TARGETS=ALL to score the full dataset.
_env_targets = os.getenv("LLM_EVAL_TARGETS", "").strip()
if _env_targets:
    if _env_targets.lower() in {"all", "*"}:
        TARGET_TASKS = ()
    else:
        TARGET_TASKS = tuple(t.strip() for t in _env_targets.split(",") if t.strip())

# ---------------------------------------------------------------------- Logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.StreamHandler(sys.stdout), logging.FileHandler(LOG_FILE)],
)
log = logging.getLogger("llm_eval")


# ---------------------------------------------------------------------- Helpers
def gather_repaired_map() -> Dict[Tuple[str, str, str], Path]:
    """
    Build a map (configuration, model, task) -> c-file path.
    Uses SUB_ORDER to pick the first available version per task.
    """
    results: Dict[Tuple[str, str, str], Path] = {}
    if not REPAIRED_ROOT.exists():
        log.error("Repaired root not found: %s", REPAIRED_ROOT)
        return results

    for config_dir in sorted(REPAIRED_ROOT.iterdir()):
        if not config_dir.is_dir():
            continue
        config = config_dir.name
        for model_dir in sorted(config_dir.iterdir()):
            if not model_dir.is_dir():
                continue
            model = model_dir.name
            stem_map: Dict[str, Path] = {}
            for ver in SUB_ORDER:
                ver_dir = model_dir / ver
                if not ver_dir.is_dir():
                    continue
                for cfile in ver_dir.glob("*.c"):
                    if cfile.stem not in stem_map:
                        stem_map[cfile.stem] = cfile
            for stem, path in stem_map.items():
                results[(config, model, stem)] = path
    return results


def gather_refac_map() -> Dict[Tuple[str, str], Path]:
    """Build a map (model, task) -> c-file path for refactored outputs.

    Expected directory layout:
        REFAC_ROOT/<model>/*.c
    or (legacy):
        REFAC_ROOT/<model>/*.c
    """
    results: Dict[Tuple[str, str], Path] = {}
    if not REFAC_ROOT.exists():
        log.warning("Refactor root not found: %s", REFAC_ROOT)
        return results

    for model_dir in sorted(REFAC_ROOT.iterdir()):
        if not model_dir.is_dir():
            continue
        model = model_dir.name

        # Prefer versioned directories if present, otherwise use flat *.c files.
        stem_map: Dict[str, Path] = {}
        for cfile in model_dir.glob("*.c"):
            stem_map[cfile.stem] = cfile

        for stem, path in stem_map.items():
            results[(model, stem)] = path
    return results


def _headers() -> Dict[str, str]:
    if not OPENROUTER_API_KEY:
        raise RuntimeError("OPENROUTER_API_KEY is not set")
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
    }
    if OPENROUTER_REFERRER:
        headers["HTTP-Referer"] = OPENROUTER_REFERRER
    if OPENROUTER_APP_NAME:
        headers["X-Title"] = OPENROUTER_APP_NAME
    return headers


def _parse_score(text: str) -> tuple[int, str]:
    try:
        data = json.loads(text.strip())
    except json.JSONDecodeError as exc:
        raise ValueError(f"Could not parse JSON from: {text!r}") from exc

    if not isinstance(data, dict) or "score" not in data:
        raise ValueError(f"Missing score in response: {text!r}")

    score = data["score"]
    reasoning = data.get("reasoning", "")
    if reasoning is None:
        reasoning = ""
    if not isinstance(reasoning, str):
        reasoning = str(reasoning)
    if isinstance(score, str):
        score = score.strip()
    try:
        score_int = int(score)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid score in response: {text!r}") from exc

    if score_int < 1 or score_int > 5:
        raise ValueError(f"Score out of range: {score_int}")
    return score_int, reasoning.strip()


def llm_eval(code: str) -> tuple[int, str]:
    user = textwrap.dedent(f"""
        You are a software engineering student evaluating C code readability.

        In research, code readability is defined as the judgment about how easy a block of code is to understand.
        You should explicitly use the following criteria for your evaluation:

        - Code Structure: Logical separation of functionality vs. tangled code
        - Nesting: Flat, linear code vs. deeply nested blocks
        - Understandable Goal: Clear task or function vs. ambiguous purpose
        - Code Length: Concise and readable vs. unnecessarily long code
        - Inline Actions: One action per line vs. multiple actions in the same line
        - Reading Flow: Natural, top-to-bottom logic vs. disorganized flow

        Return the result on a five-point Likert scale, where 1 indicates very poor readability and 5 indicates excellent readability.
        Respond ONLY with JSON: {{"score": "1-5", "reasoning": "explicit justification, max 450 chars"}}
        
        ```c\n{code}\n```        
    """)

    payload = {
        "model": OPENROUTER_MODEL,
        "messages": [
            {"role": "user", "content": user},
        ],
        "temperature": 0,
        "max_tokens": 200,
    }

    req = urllib.request.Request(
        OPENROUTER_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers=_headers(),
        method="POST",
    )

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                body = resp.read().decode("utf-8", "replace")
            data = json.loads(body)
            content = data["choices"][0]["message"]["content"]
            return _parse_score(content)
        except Exception as exc:
            if attempt >= MAX_RETRIES:
                raise
            backoff = 1.5 ** attempt
            log.warning("LLM eval failed (attempt %d/%d): %s", attempt, MAX_RETRIES, exc)
            time.sleep(backoff)
    raise RuntimeError("LLM eval failed after retries")


def _strip_enter_prompts(code: str) -> str:
    filtered = [
        ln for ln in code.splitlines()
        if not re.match(r'\s*printf\(\s*"Enter', ln)
    ]
    return "\n".join(filtered).strip()


def load_existing_scores(path: Path) -> Dict[Tuple[str, str, str], tuple[str, str]]:
    scores: Dict[Tuple[str, str, str], tuple[str, str]] = {}
    if not path.exists():
        return scores
    with path.open(newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            key = (row.get("configuration", ""), row.get("model", ""), row.get("task", ""))
            if row.get("llm_eval"):
                scores[key] = (row.get("llm_eval", ""), row.get("llm_reasoning", ""))
    return scores


def eval_repaired_rows(
    writer: csv.DictWriter, f_out, existing_scores: Dict[Tuple[str, str, str], tuple[str, str]]
) -> None:
    repaired_map = gather_repaired_map()

    if not IN_CSV.exists():
        log.error("Input CSV not found: %s", IN_CSV)
        sys.exit(1)

    with IN_CSV.open(newline="") as f_in:
        reader = csv.DictReader(f_in)
        if not reader.fieldnames:
            log.error("Input CSV has no headers: %s", IN_CSV)
            sys.exit(1)

        for row in reader:
            config_val = (row.get("configuration") or "").strip()
            if REPAIRED_CONFIG_FILTER and REPAIRED_CONFIG_FILTER not in {"*", "all", "ALL"}:
                if config_val.lower() != REPAIRED_CONFIG_FILTER.lower():
                    continue
            task = (row.get("task") or "").strip()
            if TARGET_TASKS and task not in TARGET_TASKS:
                continue

            key = (row.get("configuration", ""), row.get("model", ""), task)
            if key in existing_scores:
                row["llm_eval"], row["llm_reasoning"] = existing_scores[key]
                writer.writerow(row)
                f_out.flush()
                os.fsync(f_out.fileno())
                continue

            src = repaired_map.get(key)
            if not src or not src.exists():
                log.warning("Missing source for %s", key)
                row["llm_eval"] = ""
                row["llm_reasoning"] = ""
                writer.writerow(row)
                f_out.flush()
                os.fsync(f_out.fileno())
                continue

            try:
                code = src.read_text(encoding="utf-8", errors="replace")
                score, reasoning = llm_eval(code)
                row["llm_eval"] = str(score)
                row["llm_reasoning"] = reasoning
                writer.writerow(row)
                f_out.flush()
                os.fsync(f_out.fileno())
                log.info("Scored %s -> %s", key, score)
            except Exception as exc:
                log.error("LLM eval failed for %s: %s", key, exc)
                row["llm_eval"] = ""
                row["llm_reasoning"] = ""
                writer.writerow(row)
                f_out.flush()
                os.fsync(f_out.fileno())

            if SLEEP_SECS > 0:
                time.sleep(SLEEP_SECS)


def eval_transp_c_rows(
    writer: csv.DictWriter, f_out, existing_scores: Dict[Tuple[str, str, str], tuple[str, str]]
) -> None:
    if not TRANSP_C_DIR.exists():
        log.warning("transp_c directory not found: %s", TRANSP_C_DIR)
        return

    config = "gnucobol"
    model = "gnucobol"

    for cfile in sorted(TRANSP_C_DIR.glob("*.c")):
        task = cfile.stem
        if TARGET_TASKS and task not in TARGET_TASKS:
            continue
        key = (config, model, task)
        row = {
            "configuration": config,
            "model": model,
            "task": task,
            "llm_eval": "",
            "llm_reasoning": "",
        }

        if key in existing_scores:
            row["llm_eval"], row["llm_reasoning"] = existing_scores[key]
            writer.writerow(row)
            f_out.flush()
            os.fsync(f_out.fileno())
            continue

        try:
            code = cfile.read_text(encoding="utf-8", errors="replace")
            score, reasoning = llm_eval(code)
            row["llm_eval"] = str(score)
            row["llm_reasoning"] = reasoning
            writer.writerow(row)
            f_out.flush()
            os.fsync(f_out.fileno())
            log.info("Scored transp_c %s -> %s", task, score)
        except Exception as exc:
            log.error("LLM eval failed for transp_c %s: %s", task, exc)
            row["llm_reasoning"] = ""
            writer.writerow(row)
            f_out.flush()
            os.fsync(f_out.fileno())

        if SLEEP_SECS > 0:
            time.sleep(SLEEP_SECS)


def eval_target_c_rows(
    writer: csv.DictWriter, f_out, existing_scores: Dict[Tuple[str, str, str], tuple[str, str]]
) -> None:
    if not TARGET_C_DIR.exists():
        log.warning("target_c directory not found: %s", TARGET_C_DIR)
        return

    config = "human"
    model = "human"

    for cfile in sorted(TARGET_C_DIR.glob("*.c")):
        task = cfile.stem
        if TARGET_TASKS and task not in TARGET_TASKS:
            continue
        key = (config, model, task)
        row = {
            "configuration": config,
            "model": model,
            "task": task,
            "llm_eval": "",
            "llm_reasoning": "",
        }

        if key in existing_scores:
            row["llm_eval"], row["llm_reasoning"] = existing_scores[key]
            writer.writerow(row)
            f_out.flush()
            os.fsync(f_out.fileno())
            continue

        try:
            code = cfile.read_text(encoding="utf-8", errors="replace")
            score, reasoning = llm_eval(code)
            row["llm_eval"] = str(score)
            row["llm_reasoning"] = reasoning
            writer.writerow(row)
            f_out.flush()
            os.fsync(f_out.fileno())
            log.info("Scored target_c %s -> %s", task, score)
        except Exception as exc:
            log.error("LLM eval failed for target_c %s: %s", task, exc)
            writer.writerow(row)
            f_out.flush()
            os.fsync(f_out.fileno())

        if SLEEP_SECS > 0:
            time.sleep(SLEEP_SECS)


def eval_refac_rows(
    writer: csv.DictWriter, f_out, existing_scores: Dict[Tuple[str, str, str], tuple[str, str]]
) -> None:
    refac_map = gather_refac_map()
    if not refac_map:
        return

    for (model, task), cfile in sorted(refac_map.items()):
        if TARGET_TASKS and task not in TARGET_TASKS:
            continue
        key = (REFAC_CONFIG, model, task)
        row = {
            "configuration": REFAC_CONFIG,
            "model": model,
            "task": task,
            "llm_eval": "",
            "llm_reasoning": "",
        }

        if key in existing_scores:
            row["llm_eval"], row["llm_reasoning"] = existing_scores[key]
            writer.writerow(row)
            f_out.flush()
            os.fsync(f_out.fileno())
            continue

        try:
            code = cfile.read_text(encoding="utf-8", errors="replace")
            code = _strip_enter_prompts(code)
            score, reasoning = llm_eval(code)
            row["llm_eval"] = str(score)
            row["llm_reasoning"] = reasoning
            writer.writerow(row)
            f_out.flush()
            os.fsync(f_out.fileno())
            log.info("Scored refac %s/%s -> %s", model, task, score)
        except Exception as exc:
            log.error("LLM eval failed for refac %s/%s: %s", model, task, exc)
            writer.writerow(row)
            f_out.flush()
            os.fsync(f_out.fileno())

        if SLEEP_SECS > 0:
            time.sleep(SLEEP_SECS)


def main() -> None:
    # Orchestrate sharded runs by default for speed.
    if SHARD_COUNT > 1 and not SHARD_INDEX:
        if not IN_CSV.exists():
            log.error("Input CSV not found: %s", IN_CSV)
            sys.exit(1)

        tasks: List[str] = []
        with IN_CSV.open(newline="") as f_in:
            reader = csv.DictReader(f_in)
            for row in reader:
                config_val = (row.get("configuration") or "").strip()
                if REPAIRED_CONFIG_FILTER and REPAIRED_CONFIG_FILTER not in {"*", "all", "ALL"}:
                    if config_val.lower() != REPAIRED_CONFIG_FILTER.lower():
                        continue
                task = (row.get("task") or "").strip()
                if task:
                    tasks.append(task)

        if not tasks:
            log.error("No tasks found to shard.")
            sys.exit(1)

        # Stable order for reproducible shards.
        tasks = sorted(set(tasks))
        chunks = [tasks[i::SHARD_COUNT] for i in range(SHARD_COUNT)]

        out_base = OUT_CSV
        part_paths = []
        procs = []
        for idx, chunk in enumerate(chunks):
            if not chunk:
                continue
            out_path = out_base.with_name(f"{out_base.stem}_part{idx+1}{out_base.suffix}")
            log_path = LOG_FILE.with_name(f"{LOG_FILE.stem}_part{idx+1}{LOG_FILE.suffix}")
            part_paths.append(out_path)

            env = os.environ.copy()
            env["SHARD_INDEX"] = str(idx + 1)
            env["LLM_EVAL_TARGETS"] = ",".join(chunk)
            env["OUT_CSV"] = str(out_path)
            env["LOG_FILE"] = str(log_path)
            env["IN_CSV"] = str(IN_CSV)

            cmd = [sys.executable, str(Path(__file__).resolve())]
            procs.append(subprocess.Popen(cmd, env=env))

        for proc in procs:
            if proc.wait() != 0:
                log.error("A shard process failed.")
                sys.exit(1)

        # Merge shard outputs.
        if part_paths:
            with part_paths[0].open(newline="") as f0:
                reader = csv.reader(f0)
                header = next(reader)
                rows = [header]
                for r in reader:
                    rows.append(r)

            for p in part_paths[1:]:
                with p.open(newline="") as fh:
                    reader = csv.reader(fh)
                    _ = next(reader, None)
                    rows.extend(list(reader))

            OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
            with OUT_CSV.open("w", newline="") as out_f:
                writer = csv.writer(out_f)
                writer.writerows(rows)

            log.info("Sharded run complete. Wrote %s", OUT_CSV)

            # Remove shard outputs after successful merge.
            for p in part_paths:
                try:
                    p.unlink()
                except OSError:
                    log.warning("Failed to remove shard file: %s", p)
        return

    existing_scores = load_existing_scores(OUT_CSV)

    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with IN_CSV.open(newline="") as f_in:
        reader = csv.DictReader(f_in)
        if not reader.fieldnames:
            log.error("Input CSV has no headers: %s", IN_CSV)
            sys.exit(1)
        fieldnames = list(reader.fieldnames)
        if "llm_eval" not in fieldnames:
            fieldnames.append("llm_eval")
        if "llm_reasoning" not in fieldnames:
            fieldnames.append("llm_reasoning")

    with OUT_CSV.open("w", newline="") as f_out:
        writer = csv.DictWriter(f_out, fieldnames=fieldnames)
        writer.writeheader()

        eval_repaired_rows(writer, f_out, existing_scores)
        eval_transp_c_rows(writer, f_out, existing_scores)
        eval_target_c_rows(writer, f_out, existing_scores)
        eval_refac_rows(writer, f_out, existing_scores)

    log.info("Done. Wrote %s", OUT_CSV)


if __name__ == "__main__":
    main()
