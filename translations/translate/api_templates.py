"""
LLM-backed COBOL → C translation helpers with robust code block extraction.

This module provides two transport functions to call LLM chat-completions
(OpenAI-compatible client and OpenRouter HTTP API) and a resilient extractor
that pulls the final C snippet out of free-form model responses.

Features
--------
- Retries with backoff for flaky API calls.
- Strips Markdown code fences if present.
- Heuristically locates the last C code block (from the last ``#include`` to
  the matching closing brace), while trimming leading blank/``#include`` lines.
- Filters out common prompt-echo noise (e.g. interactive ``printf("Enter...")``).

Typical flow
------------
1) Build a translation prompt from a COBOL source.
2) Call either ``chatgpt_translate`` (SDK client) or ``openrouter_translate``.
3) The raw response is normalized and passed through ``extract_code`` which
   returns the extracted C snippet as a plain string.

Logging
-------
All functions expect a ``logger`` (e.g., ``logging.Logger``) and log progress,
warnings, and debug details including response lengths and extracted code size.
"""

import re
import time
import httpx
import json
import os

def extract_code(full_response, logger, cobol_file):
    """Extract a plausible C translation from a free-form LLM response.

    Heuristics:
    - Find all positions of ``#include`` and, from the last one, scan forward
      while tracking curly-brace balance until the matching closing brace.
    - Expand the start upwards to include preceding blank or ``#include`` lines
      so the snippet begins at a sensible boundary.
    - Strip lines that are likely prompt echos (e.g., interactive prompts).
    - Trim surrounding whitespace.

    Parameters
    ----------
    full_response : str
        Raw text produced by the model (may include prose and code fences).
    logger : logging.Logger
        Logger used for debug output.
    cobol_file : pathlib.Path-like
        Used only for log messages (its ``name`` is displayed).

    Returns
    -------
    str
        Extracted C code snippet.

    Notes
    -----
    The heuristic prefers the *last* ``#include`` block assuming that's the
    final/complete code section the model returned.
    """

    candidates = []
    for m in re.finditer(r'#include', full_response):
        start = m.start()
        brace_count = 0
        seen_open = False
        end = None
        for i, ch in enumerate(full_response[start:], start):
            if ch == '{':
                brace_count += 1
                seen_open = True
            elif ch == '}':
                brace_count -= 1
            if seen_open and brace_count == 0:
                end = i
                break
        if end is not None:
            candidates.append((start, end + 1))

    if candidates:
        start, end = candidates[-1]
    else:
        start, end = 0, len(full_response)

    block_start = start
    pos = start
    while True:
        nl = full_response.rfind('\n', 0, pos)
        if nl == -1:
            break
        line = full_response[nl+1:block_start]
        if re.match(r'^\s*$', line) or re.match(r'^\s*#include\b', line):
            block_start = nl + 1
            pos = nl
        else:
            break

    snippet = full_response[block_start:end].strip()

    filtered = [
        ln for ln in snippet.splitlines()
        if not re.match(r'\s*printf\(\s*"Enter', ln)
    ]
    code = "\n".join(filtered).strip()

    logger.debug(f"[{cobol_file.name}] Final C code (len={len(code)}):\n{code}")
    return code

def chatgpt_translate(client, prompt, cobol_file, model, logger, retries: int = 3, backoff: float = 5.0):
    """Call an OpenAI-compatible client to translate COBOL → C and extract code.

    Parameters
    ----------
    client :
        An SDK client that supports ``client.chat.completions.create(...)``.
    prompt : str
        The translation prompt to send to the model.
    cobol_file : pathlib.Path-like
        Used in logs to identify which file is being processed.
    model : str
        Model name/id to invoke.
    logger : logging.Logger
        Logger for warnings and debug details.
    retries : int, optional
        Maximum number of attempts on failure, by default 3.
    backoff : float, optional
        Seconds to sleep between attempts, by default 5.0.

    Returns
    -------
    str
        Extracted C code snippet.

    Raises
    ------
    RuntimeError
        If no valid/non-empty response is obtained after all retries.

    Notes
    -----
    - Markdown code fences are removed if present.
    - Response text is passed to ``extract_code`` for robust slicing.
    """

    result = None
    for attempt in range(1, retries + 1):
        try:
            response = client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.0
            )

            result = response.choices[0].message.content

            if result.strip().startswith("```"):
                result = re.sub(r"^```[\w+-]*\n", "", result)
                result = re.sub(r"\n```$", "", result)

            if result:
                break
        except Exception as e:
            logger.warning(f"No response for {cobol_file.name} (model: {model}, err: {e!r}), attempt {attempt}")
        time.sleep(backoff)

    if not result:
        err = RuntimeError(f"[{cobol_file.name}] No valid response after {retries} attempts")
        logger.error(err)
        raise err

    logger.debug(f"Received response for {cobol_file.name} (model: {model} length: {len(result)} chars)")

    return extract_code(result, logger, cobol_file)

def openrouter_translate(prompt: str,
                         cobol_file,
                         model: str,
                         logger,
                         retries: int = 3,
                         backoff: float = 5.0) -> str:
    
    """Call OpenRouter's Chat Completions API and extract the resulting C code.

    Parameters
    ----------
    prompt : str
        Translation prompt content.
    cobol_file : pathlib.Path-like
        Used in logs to label messages.
    model : str
        OpenRouter model identifier.
    logger : logging.Logger
        Logger for progress and errors.
    retries : int, optional
        Maximum number of attempts, by default 3.
    backoff : float, optional
        Seconds to sleep between attempts, by default 5.0.

    Returns
    -------
    str
        Extracted C code snippet.

    Raises
    ------
    RuntimeError
        If no non-empty response is obtained after all retries.

    Notes
    -----
    - Requires ``OPENROUTER_API_KEY`` to be set in the environment.
    - On JSON parsing issues, falls back to the raw response body.
    - On the final attempt, sets provider sort to latency for faster routing.
    """
    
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

    full_response = ""
    for attempt in range(1, retries + 1):
        try:
            if attempt == retries:
                payload['provider'] = {
                    'sort': 'latency'
                }
            r = httpx.post(url, json=payload, headers=headers, timeout=60.0)
            logger.debug(f"[{cobol_file.name}] HTTP {r.status_code}, len={len(r.text)} (try {attempt})")
            r.raise_for_status()
            try:
                full_response = r.json()["choices"][0]["message"]["content"]
            except (json.JSONDecodeError, KeyError, TypeError):
                logger.warning(f"[{cobol_file.name}] JSON parse failed, falling back to raw text")
                full_response = r.text

            if full_response.strip():
                break
            logger.warning(f"[{cobol_file.name}] Empty response, retrying in {backoff}s…")
        except Exception as e:
            logger.warning(f"[{cobol_file.name}] Attempt {attempt} failed: {e!r}, retrying in {backoff}s…")
        time.sleep(backoff)

    if not full_response.strip():
        err = RuntimeError(f"[{cobol_file.name}] No non-empty response after {retries} attempts")
        logger.error(err)
        raise err
    
    logger.debug(f"Received response for {cobol_file.name} (model: {model} length: {len(full_response)} chars)")

    return extract_code(full_response, logger, cobol_file)