#!/usr/bin/env python3

import os
import sys
import json
import subprocess
import textwrap
import logging
import re
import csv
import httpx
import time
from pathlib import Path

import openai

openai.api_key = os.getenv("OPENAI_API_KEY")
MODELS = [
    "openai/gpt-4o-mini-2024-07-18",
    "meta-llama/llama-3.3-70b-instruct:free",
    "google/gemma-3-27b-it:free",
    "qwen/qwen-2.5-coder-32b-instruct:free",
]
COBOL_SRC_DIR = Path("/code/cobol")
OUTPUT_DIR = Path("/code/llm_tests") 
BIN_DIR = OUTPUT_DIR / "bin"
TIMEOUT_SEC = 10 
START_FILE = 'p02547'

def setup_logger() -> logging.Logger:
    Path("/logs").mkdir(exist_ok=True)
    log_path = Path("/logs/llm_testgen.log")
    logger = logging.getLogger("llm_testgen")
    logger.setLevel(logging.DEBUG)
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(message)s")
    sh = logging.StreamHandler(); sh.setLevel(logging.INFO); sh.setFormatter(fmt)
    fh = logging.FileHandler(log_path); fh.setLevel(logging.DEBUG); fh.setFormatter(fmt)
    logger.addHandler(sh)
    logger.addHandler(fh)
    return logger

log = setup_logger()

if not COBOL_SRC_DIR.is_dir():
    log.error(f"Source folder does not exist: {COBOL_SRC_DIR}")
    sys.exit(1)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
BIN_DIR.mkdir(parents=True, exist_ok=True)

def extract_json_array(text: str) -> list:
    """Extract the first top-level JSON array substring from text.

    Parameters
    ----------
    text : str
        Free-form model response that should contain a JSON array.

    Returns
    -------
    list
        Parsed Python list corresponding to the first ``[...]`` block.

    Raises
    ------
    ValueError
        If no JSON array could be located/parsed.
    """

    match = re.search(r"\[\s*\{[\s\S]*?\}\s*\]", text)
    if not match:
        raise ValueError(f"No JSON array found in response: {text[:200]}...")
    return json.loads(match.group(0))

def generate_test_cases(code: str, model: str) -> list:
    """Request high-coverage test cases from a given LLM.

    Sends a prompt containing the COBOL program; expects ONLY a JSON array with
    objects of the shape ``{ "input": "<stdin lines separated by \\n>" }``.

    Parameters
    ----------
    code : str
        COBOL source code.
    model : str
        Model identifier; OpenAI models are detected by 'gpt' substring.

    Returns
    -------
    list
        List of dicts with at least the ``input`` key. Returns an empty list
        on parse errors, or ``None`` if no answer was received.

    Notes
    -----
    - OpenAI calls use ``openai.chat.completions.create``.
    - Non-OpenAI models are called via OpenRouter (requires OPENROUTER_API_KEY).
    - Simple retry/backoff is applied for robustness.
    """

    backoff = 2
    retries = 3

    prompt = textwrap.dedent(f"""
        Act as a COBOL and testing expert.
        Generate test cases achieving full branch & line coverage.
        Return ONLY a JSON array of objects with field \"input\" as stdin (lines separated by '\\n').

        ```cobol
{code}
        ```
    """)

    content = None

    for attempt in range(1, retries + 1):
        try:
            if model.find('gpt') == -1:
                log.debug(f"Requesting {model}, attempt {attempt}")
                url = "https://openrouter.ai/api/v1/chat/completions"
                api_key = os.environ.get("OPENROUTER_API_KEY")
                if not api_key:
                    raise RuntimeError("Missing OPENROUTER_API_KEY environment variable")

                headers = {
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json"
                }
                payload = {
                    "model": model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.0,
                }

                r = httpx.post(url, json=payload, headers=headers, timeout=60.0)
                r.raise_for_status()

                content = r.json()["choices"][0]["message"]["content"]
            else:
                model = model.split("/")[1]
                log.debug(f"Requesting {model}")
                resp = openai.chat.completions.create(
                    model=model,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.0
                )
                content = resp.choices[0].message.content.strip()

            if content and content != "":
                break
        except Exception as e:
            log.warning(f"Attempt {attempt} failed: {e!r}, retrying in {backoff}s…")
        time.sleep(2)

    if not content:
        log.error("No answer received")
        return
        
    try:
        cases = extract_json_array(content)
        if not isinstance(cases, list):
            raise ValueError("JSON array received but wrong format.")
        log.info(f"Generated {len(cases)} test cases.")
        return cases
    except Exception as e:
        log.error(f"Error while parsing test cases: {e}")
        return []

def run_program(exe_path: Path, input_str: str) -> str:
    """Execute a compiled program with the provided stdin and return stdout.

    Parameters
    ----------
    exe_path : Path
        Filesystem path to the executable.
    input_str : str
        Text fed to stdin (newlines included).

    Returns
    -------
    str
        Captured stdout as text (stderr is ignored unless non-zero exit code).

    Raises
    ------
    subprocess.TimeoutExpired
        If execution exceeds ``TIMEOUT_SEC`` seconds.
    """

    try:
        proc = subprocess.run(
            [str(exe_path)],
            input=input_str,
            capture_output=True,
            text=True,
            timeout=TIMEOUT_SEC
        )
        if proc.returncode != 0:
            log.warning(f"Exit {proc.returncode} for {exe_path.name} with input '{input_str[:50]}...'")
        return proc.stdout

    except subprocess.TimeoutExpired:
        log.error(f"Timeout after {TIMEOUT_SEC}s for {exe_path.name} with input '{input_str[:50]}...'")
        raise

def main():
    """Generate tests with multiple models and record golden outputs.

    Steps
    -----
    1) Enumerate COBOL sources (``*.cob``/``*.cbl``).
    2) For each model:
       - Open/create a CSV file under ``OUTPUT_DIR`` (one per model).
       - Optionally skip until ``START_FILE``.
       - Compile each source with ``cobc -x`` into ``BIN_DIR``.
       - Generate cases with ``generate_test_cases``.
       - Run each case with ``run_program`` and append rows to the CSV.

    Notes
    -----
    The CSV is opened in append mode and a header is written on every run,
    which may lead to repeated headers if the file already exists.
    """

    cobol_files = list(COBOL_SRC_DIR.glob("*.cob")) + list(COBOL_SRC_DIR.glob("*.cbl"))
    log.info(f"Detected COBOL files: {[f.name for f in cobol_files]} \n")
    log.info(f"Number of COBOL files: {len(cobol_files)} \n")
    if not cobol_files:
        log.error("No COBOL files found.")
        return

    for model in MODELS:
        OUTPUT_FILE = OUTPUT_DIR / (model.split('/')[1].split(':')[0] + '.csv')
        with open(OUTPUT_FILE, "a", encoding="utf-8", newline="") as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=["program", "testcase", "input", "expected_output"])
            writer.writeheader()
            csvfile.flush()

            skip_until = True

            for src in cobol_files:
                name = src.stem
                exe = BIN_DIR / name

                if name == START_FILE:
                    skip_until = False
                if skip_until:
                    log.info(f"Skipping {name}")
                    continue

                log.info(f"Processing {src.name}...")
                try:
                    subprocess.run(["cobc", "-x", str(src), "-o", str(exe)], check=True)
                except subprocess.CalledProcessError as e:
                    log.error(f"Compile Error {src.name}: {e}")
                    continue

                code = src.read_text(encoding="utf-8")
                cases = generate_test_cases(code, model)
                if not cases:
                    log.warning(f"No cases for {name}, skipping.")
                    continue

                try:
                    for i, tc in enumerate(cases, start=1):
                        inp = tc.get("input", "").rstrip("\n")
                        out = run_program(exe, inp)
                        writer.writerow({
                            "program": name,
                            "testcase": i,
                            "input": inp,
                            "expected_output": out.rstrip("\n")
                        })
                        csvfile.flush()
                except subprocess.TimeoutExpired:
                    log.error(f"Stopping {name} after timeout. Proceeding with next program.")
                    continue
                except:
                    log.error(f"Unknown error")

        log.info(f"Wrote test cases to {OUTPUT_FILE}")

if __name__ == "__main__":
    main()
