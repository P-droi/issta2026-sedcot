"""
LLM-based refactoring for transpiled GnuCOBOL C.

This script reads C sources from ``<root>/transp_c`` (plus optional headers
``*.c.h`` and ``*.c.l.h``), asks an LLM to refactor the code for readability,
then writes the cleaned output into:

    <root>/ref_c/<model>/<stem>.c

Logging
-------
- Console (INFO) and file ``/logs/llmref.log`` (DEBUG).
"""

from __future__ import annotations

import logging
import os
import re
import time
from pathlib import Path
from typing import Iterable, Tuple

from openai import OpenAI

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
CODE_ROOT = Path(os.getenv("CODE_ROOT", "/code"))

MODEL_LIST = [m.strip() for m in os.getenv(
    "LLM_REFAC_MODELS",
    "openai/gpt-4o-mini-2024-07-18,"
    "openrouter/llama-3.3-70b-instruct,"
    "openrouter/gemma-3-27b-it,"
    "openrouter/qwen-2.5-coder-32b-instruct",
).split(",") if m.strip()]

SLEEP_SECS = float(os.getenv("SLEEP_SECS", "0.2"))
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))
SKIP_EXISTING = os.getenv("SKIP_EXISTING", "1").strip().lower() not in {"0", "false", "no"}
REFAC_TARGETS = {
    t.strip() for t in os.getenv("REFAC_TARGETS", "").split(",") if t.strip()
}

PROMPT_TEMPLATE = (
    "Please refactor the given C code. I want you to simplify the code as much as possible "
    "while keeping it semantically equivalent.\n"
    "You should focus on intuitive variable and function naming, low nesting depth and short functions.\n"
    "Please remove all the GnuCOBOL related code including the working storage simulation, "
    "native COBOL mocking functions etc.\n"
    "Provide only the C code without any additional commentary.\n\n"
    "I will also provide the header files:\n\n"
    "```c\n{c}\n```\n"
    "```c\n{ch}\n```\n"
    "```c\n{clh}\n```"
)

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

def setup_logger() -> logging.Logger:
    logger = logging.getLogger("llm_ref")
    logger.setLevel(logging.DEBUG)

    console = logging.StreamHandler()
    console.setLevel(logging.INFO)

    log_path = Path("/logs/llmref.log")
    log_path.parent.mkdir(parents=True, exist_ok=True)
    fileh = logging.FileHandler(log_path)
    fileh.setLevel(logging.DEBUG)

    fmt = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")
    console.setFormatter(fmt)
    fileh.setFormatter(fmt)

    logger.addHandler(console)
    logger.addHandler(fileh)
    return logger


logger = setup_logger()

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def normalize_model(model: str) -> Tuple[str, str, bool]:
    """Normalize model identifiers for OpenAI vs OpenRouter.

    Returns
    -------
    Tuple[str, str, bool]
        (model_id_for_api, model_path, is_chatgpt)
    """
    if "/" in model:
        provider, model_name = model.split("/", 1)
    else:
        provider, model_name = "", model

    model_path = model_name.split(":")[0]
    is_chatgpt = ("gpt" in model_name) or (provider == "openai")
    model_id = model_name if is_chatgpt else model
    return model_id, model_path, is_chatgpt


def init_client(is_chatgpt: bool) -> OpenAI:
    """Initialize an OpenAI-compatible client for OpenAI or OpenRouter."""
    key_name = "OPENAI_API_KEY" if is_chatgpt else "OPENROUTER_API_KEY"
    api_key = os.getenv(key_name)
    if not api_key:
        logger.error("%s not set", key_name)
        raise RuntimeError(f"Missing {key_name}")

    if is_chatgpt:
        return OpenAI(api_key=api_key)
    return OpenAI(api_key=api_key, base_url="https://openrouter.ai/api/v1")


def strip_code_fences(text: str) -> str:
    """Remove a single leading/trailing Markdown code fence if present."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[\w+-]*\n", "", cleaned)
        cleaned = re.sub(r"\n```$", "", cleaned)
    return cleaned.strip()


def call_llm(client: OpenAI, model_id: str, prompt: str) -> str:
    """Invoke the chat completion API with retries."""
    last_err = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = client.chat.completions.create(
                model=model_id,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.0,
            )
            content = response.choices[0].message.content or ""
            content = strip_code_fences(content)
            if content:
                return content
        except Exception as exc:
            last_err = exc
            logger.warning("LLM call failed (attempt %d/%d): %s", attempt, MAX_RETRIES, exc)
            time.sleep(5.0)
    raise RuntimeError(f"LLM call failed after {MAX_RETRIES} attempts: {last_err}")


def iter_models(models: Iterable[str]) -> Iterable[Tuple[str, str, bool]]:
    for model in models:
        yield normalize_model(model)


# ---------------------------------------------------------------------------
# Main logic
# ---------------------------------------------------------------------------

def refactor_c(root_dir: Path) -> None:
    """Refactor all C files under ``root_dir/transp_c`` into cleaner C."""
    transp_c_dir = root_dir / "transp_c"
    ref_c_root = root_dir / "ref_c"

    if not transp_c_dir.exists():
        logger.error("transp_c directory not found: %s", transp_c_dir)
        return

    for model_id, model_path, is_chatgpt in iter_models(MODEL_LIST):
        logger.info("Using model: %s (path: %s)", model_id, model_path)
        client = init_client(is_chatgpt)

        out_dir = ref_c_root / model_path
        out_dir.mkdir(parents=True, exist_ok=True)

        for c_file in sorted(transp_c_dir.glob("*.c")):
            stem = c_file.stem
            if REFAC_TARGETS and stem not in REFAC_TARGETS:
                continue
            out_path = out_dir / f"{stem}.c"
            if SKIP_EXISTING and out_path.exists():
                logger.info("Skipping existing output: %s", out_path)
                continue

            try:
                logger.info("Refactoring %s", c_file.name)
                c_code = c_file.read_text(encoding="utf-8", errors="replace")

                hdr1 = transp_c_dir / f"{stem}.c.h"
                hdr2 = transp_c_dir / f"{stem}.c.l.h"
                ch = hdr1.read_text(encoding="utf-8", errors="replace") if hdr1.exists() else ""
                clh = hdr2.read_text(encoding="utf-8", errors="replace") if hdr2.exists() else ""

                if not hdr1.exists():
                    logger.warning("Header %s not found; proceeding without it.", hdr1.name)
                if not hdr2.exists():
                    logger.warning("Header %s not found; proceeding without it.", hdr2.name)

                prompt = PROMPT_TEMPLATE.format(c=c_code, ch=ch, clh=clh)
                logger.debug("Prompt length for %s: %d chars", c_file.name, len(prompt))

                result = call_llm(client, model_id, prompt)
                out_path.write_text(result.strip() + "\n", encoding="utf-8")
                logger.info("Wrote refactored code to %s", out_path)

                if SLEEP_SECS > 0:
                    time.sleep(SLEEP_SECS)
            except Exception as exc:
                logger.exception("Unexpected error on %s: %s", c_file.name, exc)


if __name__ == "__main__":
    refactor_c(CODE_ROOT.resolve())
