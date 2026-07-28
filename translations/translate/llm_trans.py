"""
Batch COBOL → C translation via multiple LLMs, with optional IO-guided prompts.

This script walks COBOL sources and, for each model and configuration, asks an
LLM to translate the program to C. It optionally augments the prompt with
sample I/O (from either a CodeNet-style CSV or previously generated LLM tests)
to bias translations toward passing tests. Each result is written to a
model-specific output directory.

High-level flow
---------------
1) Prepare model list and output directories.
2) For each COBOL source:
   a) Build a base prompt (or IO-augmented variant depending on *config*).
   b) Call either OpenAI (for "gpt" models) or OpenRouter for others.
   c) Extract the final code string and write it to disk.

Data sources
------------
- LLM tests: read from ``/code/llm_tests/<model>.csv`` (program,input,expected_output).
- CodeNet subset: read from ``/code/llm_tests/ct.csv`` (task,input,output).

Outputs
-------
- Translated C files in ``/code/llm_c/<config>/<model>/pXXXXX.c``.

Logging
-------
- Console (INFO) and file ``/logs/llmtrans.log`` (DEBUG).
"""

import os
from openai import OpenAI
from pathlib import Path
import logging
import csv
import sys
from typing import List, Dict, Tuple

from api_templates import chatgpt_translate, openrouter_translate

# ---------------------------------------------------------------------------
# Paths / Constants
# ---------------------------------------------------------------------------

# Root location for auxiliary CSVs: per-model LLM testcases and CodeNet ct.csv.
LLM_TESTS_ROOT    = Path("/code/llm_tests")

# Prompt templates used to query models. The IO-variant appends concrete
# inputs/expected-outputs to encourage behavior that passes tests.

PROMPT_TEMPLATE = (
    "Translate the following COBOL code into equivalent C implementation.\n"
    "Please completely preserve the logic of the code.\n"
    "Provide only the C code, without additional commentary.\n\n"
    "```cobol\n{code}\n```"
)

PROMPT_TEMPLATE_WITH_IO = (
    "Translate the following COBOL code into equivalent C implementation.\n"
    "Please make sure that the code passes all of the test cases below. \n"
    "Please completely preserve the logic of the code.\n"
    "Provide only the C code, without additional commentary.\n\n"
    "```cobol\n{code}\n\n```"
    "Test cases, with inputs as Python byte strings: \n"
    "{io}"
)

def setup_logger():
    logger = logging.getLogger("llm_trans")
    logger.setLevel(logging.DEBUG)

    console = logging.StreamHandler()
    console.setLevel(logging.INFO)

    log_path = Path("/logs/llmtrans.log")
    log_path.parent.mkdir(exist_ok=True)
    fileh = logging.FileHandler(log_path)
    fileh.setLevel(logging.DEBUG)

    fmt = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")
    console.setFormatter(fmt)
    fileh.setFormatter(fmt)

    logger.addHandler(console)
    logger.addHandler(fileh)
    return logger

logger = setup_logger()

def init_client(logger, is_chatgpt):
    """Initialize an OpenAI-compatible client for either OpenAI or OpenRouter.

    Parameters
    ----------
    logger : logging.Logger
        Logger to report errors and debug info.
    is_chatgpt : bool
        If True, uses OpenAI with ``OPENAI_API_KEY``; otherwise OpenRouter with
        ``OPENROUTER_API_KEY`` and base_url ``https://openrouter.ai/api/v1``.

    Returns
    -------
    OpenAI
        A configured client object.

    Raises
    ------
    RuntimeError
        If the required API key is missing.
    """

    key_name = "OPENAI_API_KEY" if is_chatgpt else "OPENROUTER_API_KEY"
    api_key = os.getenv(key_name)
    if not api_key:
        logger.error(f"{key_name} not set")
        raise RuntimeError(f"Missing {key_name}")

    if is_chatgpt:
        client = OpenAI(api_key=api_key)
    else:
        client = OpenAI(api_key=api_key,
                        base_url="https://openrouter.ai/api/v1")

    try:
        base = client._client.base_url 
    except Exception:
        base = "<unknown>"
    logger.debug(f"Client initialized is_chatgpt={is_chatgpt}, base_url={base!r}")

    return client


def write_trans(code_str, c_out_dir, cobol_file, logger):
    """Write a translated C string to the appropriate output path.

    Parameters
    ----------
    code_str : str
        C source code to write.
    c_out_dir : Path
        Base directory for outputs of the current model/config.
    cobol_file : Path
        Original COBOL file; its stem is reused for the output filename.
    logger : logging.Logger
        Destination for status messages.
    """

    out_path = c_out_dir / (cobol_file.stem + '.c')
    out_path.write_text(code_str, encoding='utf-8')
    logger.info(f"Wrote translated C code to {out_path}")

def load_codenet_test(stem: str):
    """Load CodeNet-style sample IO rows for a given task.

    Reads ``LLM_TESTS_ROOT/ct.csv`` and returns a list of (input_bytes, output)
    pairs for rows where ``task == stem``.

    Parameters
    ----------
    stem : str
        Program/task stem (e.g., ``p02547``).

    Returns
    -------
    List[Tuple[bytes, str]]
        Sequence of (stdin_bytes, expected_output_str) tuples.
    """

    csv_path = csv_path = LLM_TESTS_ROOT / "ct.csv"
    out: List[Tuple[bytes, str]] = []

    with csv_path.open(newline="", encoding="utf-8") as f:
        rdr = csv.DictReader(f)
        for r in rdr:
            if r.get("task") == stem:
                out.append((r.get("input", "").encode("utf-8"), r.get("output", "")))

    return out

def load_llm_tests(stem: str, model: str) -> List[Tuple[bytes, str]]:
    """Load up to 10 previously generated LLM tests for a given model/task.

    Falls back to CodeNet samples if none are found.

    Parameters
    ----------
    stem : str
        Program/task stem (e.g., ``p02547``).
    model : str
        Model slug used as CSV base name under ``LLM_TESTS_ROOT`` (e.g., 'gemma-3-27b-it').

    Returns
    -------
    List[Tuple[bytes, str]]
        Up to 10 (stdin_bytes, expected_output_str) tuples. If none exist for
        the model, returns CodeNet tests and logs a warning.
    """

    csv_path = LLM_TESTS_ROOT / (model + ".csv")
    csv.field_size_limit(sys.maxsize)

    def clean_iter(f):
        for line in f:
            yield line.replace("\x00", "")

    if not csv_path.exists():
        raise FileNotFoundError(csv_path)
    
    out: List[Tuple[bytes, str]] = []

    with csv_path.open(newline="", encoding="utf-8") as f:
        clean_file = clean_iter(f)
        rdr = csv.DictReader(clean_file)
        for r in rdr:
            if r.get("program") == stem:
                out.append((r.get("input", "").encode("utf-8"), r.get("expected_output", "")))

    if len(out) > 0:
        return out[:10]
    
    out = load_codenet_test(stem=stem)

    logger.warning(f"{len(out)} tests loaded from CodeNet dataset")
    return out

def translate_cobol(root_dir: Path, config: str):
    """Translate all COBOL files under ``root_dir/cobol`` using multiple models.

    For each COBOL source, constructs a prompt (optionally augmented with
    per-task I/O) and queries each model. Results are saved to:
    ``root_dir/llm_c/<config>/<model_slug>/<stem>.c``.

    Parameters
    ----------
    root_dir : Path
        Project root containing ``cobol`` and output directories.
    config : str
        Mode controlling prompt augmentation:
        - "base": plain translation prompt only
        - "codenet_sample": attach CodeNet I/O examples
        - "llm_10": attach up to 10 LLM-generated tests per model
    """
    
    models = [
        'openai/gpt-4o-mini-2024-07-18',
        'meta-llama/llama-3.3-70b-instruct',
        'google/gemma-3-27b-it',
        'qwen/qwen-2.5-coder-32b-instruct',
    ]
    models_with_paths = [(model, model.split('/')[1].split(':')[0]) for model in models]

    cobol_dir = root_dir / 'cobol'
    c_out_dir = root_dir / 'llm_c' / config
    logger.info(f"Starting transpilation from {cobol_dir} to {c_out_dir}")

    for d in [cobol_dir, c_out_dir]:
        d.mkdir(parents=True, exist_ok=True)
        logger.debug(f"Ensured directory: {d}")

    for d in [c_out_dir / model_path for model, model_path in models_with_paths]:
        d.mkdir(parents=True, exist_ok=True)
        logger.debug(f"Ensured directory: {d}")

    for cobol_file in cobol_dir.glob('*.cob'):
        try:
            logger.info(f"Translating {cobol_file.name}")
            code = cobol_file.read_text(encoding='utf-8')

            chatgpt_client = init_client(logger, True)

            for model, model_path in models_with_paths:
                logger.debug(model_path)

                prompt = PROMPT_TEMPLATE.format(code=code)

                if config == "codenet_sample":
                    io = load_codenet_test(cobol_file.stem)
                    io_str = "\n".join(f"Input:\n{i}\nExpected Output:\n{o}\n--" for i, o in io)
                    prompt = PROMPT_TEMPLATE_WITH_IO.format(code=code, io=io_str)

                if config == "llm_10":
                    io = load_llm_tests(cobol_file.stem, model_path)
                    io_str = "\n".join(f"Input:\n{i}\nExpected Output:\n{o}\n--" for i, o in io)
                    prompt = PROMPT_TEMPLATE_WITH_IO.format(code=code, io=io_str)

                logger.debug(f"Prompt prepared for {cobol_file.name}, prompt: {prompt} \n (length: {len(prompt)} chars)")

                try:
                    if model.find('gpt') == -1:
                        write_trans(
                            openrouter_translate(prompt, cobol_file, model, logger),
                            c_out_dir / model_path, cobol_file, logger
                        )
                    else:
                        write_trans(
                            chatgpt_translate(chatgpt_client, prompt, cobol_file, model_path, logger),
                            c_out_dir / model_path, cobol_file, logger
                        )
                except Exception as e:
                    logger.exception(f"Unexpected error while processing {cobol_file.name} for model {model}: {e}")
                    continue
            
        except Exception as e:
            logger.exception(f"Unexpected error while processing {cobol_file.name}: {e}")


if __name__ == "__main__":
    translate_cobol(Path('/code').resolve(), "base") 
    translate_cobol(Path('/code').resolve(), "codenet_sample") 
    translate_cobol(Path('/code').resolve(), "llm_10") 