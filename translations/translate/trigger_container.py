#!/usr/bin/env python3

import os, sys, subprocess, shlex, pathlib, uuid, re, time

TIMEOUT_SECONDS = 20 * 60

def sanitize(name: str) -> str:
    return re.sub(r'[^A-Za-z0-9_-]', '_', name)

ROOT        = pathlib.Path(__file__).resolve().parents[0]
LLM_TRANS_TYPE =  "base" # "base" or "llm_10" or "codenet_sample"
LLM_ROOT    = ROOT / ".." / "llm_c" / LLM_TRANS_TYPE          
CONTAINER_LLMDIR = "/code/llm_c"               
MODELS      = [
    "gemma-3-27b-it",
    "qwen-2.5-coder-32b-instruct",
    "llama-3.3-70b-instruct",
    "gpt-4o-mini-2024-07-18",
]

START_MODEL = sys.argv[1] if len(sys.argv) > 1 else "" 
START_FILE  = sys.argv[2] if len(sys.argv) > 2 else ""  

def docker_run(c_path: pathlib.Path, model_dir: pathlib.Path) -> None:
    safe_model = sanitize(model_dir.name)
    safe_file  = sanitize(c_path.stem)
    short_id   = uuid.uuid4().hex[:8]
    container_name = f"repair_{safe_model}_{safe_file}_{short_id}"

    rel = c_path.relative_to(model_dir).as_posix()

    c_arg = f"{CONTAINER_LLMDIR}/{LLM_TRANS_TYPE}/{model_dir.name}/{rel}"
    m_arg = f"{CONTAINER_LLMDIR}/{LLM_TRANS_TYPE}/{model_dir.name}"

    cmd = [
        "docker", "compose", "run", "--rm",
        "--name", container_name,
        "repair",
        c_arg,
        m_arg,
    ]

    print(">", " ".join(shlex.quote(str(x)) for x in cmd))

    try:
        subprocess.run(cmd, check=True, timeout=TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        print(f"Timeout after {TIMEOUT_SECONDS//60} minutes for {c_path.name}; kill container {container_name}")
        subprocess.run(["docker", "kill", container_name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except subprocess.CalledProcessError as e:
        print(f"Container exit {e.returncode} for {c_path.name}")
    except KeyboardInterrupt:
        print(f"KeyboardInterrupt: kill container {container_name} and proceed with next file")
        subprocess.run(["docker", "kill", container_name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def main() -> None:
    model_dirs = []
    if START_MODEL:
        model_dirs.append(LLM_ROOT / START_MODEL)
    elif MODELS:
        model_dirs = [LLM_ROOT / m for m in MODELS]
    else:                                   
        model_dirs = sorted(p for p in LLM_ROOT.iterdir() if p.is_dir())

    for mdir in model_dirs:
        print("=" * 40, "\nModel:", mdir.name)

        c_files = sorted(mdir.rglob("*.c"), key=lambda p: p.as_posix())
        if START_FILE:
            c_files = [p for p in c_files if p.name >= START_FILE]

        file_counter = 0
        for c_path in c_files:
            try:
                docker_run(c_path, mdir)
                file_counter += 1
            except Exception as e:
                print(f"Unknown error at {c_path.name}: {e}")

if __name__ == "__main__":
    main()
