#!/usr/bin/env python3
from __future__ import annotations

import pathlib
import re
import shlex
import subprocess
import sys
import uuid

TIMEOUT_SECONDS = 20 * 60
LLM_TRANS_TYPE = "base"
MODELS = [
    "gemma-3-27b-it",
    "qwen-2.5-coder-32b-instruct",
    "llama-3.3-70b-instruct",
    "gpt-4o-mini-2024-07-18",
]

ROOT = pathlib.Path(__file__).resolve().parent
LLM_ROOT = ROOT / ".." / "llm_c" / LLM_TRANS_TYPE
CONTAINER_LLMDIR = "/code/llm_c"


def sanitize(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "_", name)


def docker_run(c_path: pathlib.Path, model_dir: pathlib.Path) -> None:
    safe_model = sanitize(model_dir.name)
    safe_file = sanitize(c_path.stem)
    container_name = f"base_eval_{safe_model}_{safe_file}_{uuid.uuid4().hex[:8]}"
    rel = c_path.relative_to(model_dir).as_posix()

    c_arg = f"{CONTAINER_LLMDIR}/{LLM_TRANS_TYPE}/{model_dir.name}/{rel}"
    m_arg = f"{CONTAINER_LLMDIR}/{LLM_TRANS_TYPE}/{model_dir.name}"
    cmd = [
        "docker",
        "compose",
        "run",
        "--rm",
        "--name",
        container_name,
        "base-trans-eval",
        c_arg,
        m_arg,
    ]

    print(">", " ".join(shlex.quote(str(part)) for part in cmd))
    try:
        subprocess.run(cmd, check=True, timeout=TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        print(f"Timeout after {TIMEOUT_SECONDS // 60} minutes for {c_path.name}; killing {container_name}")
        subprocess.run(["docker", "kill", container_name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except subprocess.CalledProcessError as exc:
        print(f"Container exit {exc.returncode} for {c_path.name}")
    except KeyboardInterrupt:
        print(f"KeyboardInterrupt: killing {container_name} and stopping")
        subprocess.run(["docker", "kill", container_name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        raise


def main() -> int:
    start_model = sys.argv[1] if len(sys.argv) > 1 else ""
    start_file = sys.argv[2] if len(sys.argv) > 2 else ""
    model_dirs = [LLM_ROOT / start_model] if start_model else [LLM_ROOT / model for model in MODELS]

    for model_dir in model_dirs:
        print("=" * 40, "\nModel:", model_dir.name)
        if not model_dir.exists():
            print(f"Missing model directory: {model_dir}")
            continue

        c_files = sorted(model_dir.rglob("*.c"), key=lambda path: path.as_posix())
        if start_file:
            c_files = [path for path in c_files if path.name >= start_file]

        for c_path in c_files:
            docker_run(c_path, model_dir)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
