#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Initial failure analysis from a single results CSV.

Reads one CSV with header:
file,model,config,stage,passed,total,klee_passed,klee_total,llm_passed,llm_total,notes,golden_passed,golden_total,best

Outputs, per model:
- Counts of programs that initially fail KLEE, LLM, or both (using the 'compiling' stage).
- A two-set Venn diagram PDF per model (KLEE vs. LLM failure).
"""

import os
import re
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from matplotlib_venn import venn2

RESULTS_CSV = "results.csv"   # single unified CSV
CONFIG_FILTER = "full"        # set to None to disable

def p(x, y):
    return f"{x}/{y} ({(x / y):.2%})" if y else "—"

def safe_filename(name: str) -> str:
    s = name.lower()
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return s or "model"

# ---- Load & normalize (single CSV) ----
stages = pd.read_csv(RESULTS_CSV).copy()

for col in ("file", "model", "config", "stage"):
    if col in stages.columns:
        stages[col] = stages[col].astype(str).str.strip()

if CONFIG_FILTER is not None and "config" in stages.columns:
    stages = stages[stages["config"].str.lower() == CONFIG_FILTER.lower()].copy()

for col in ["passed", "total", "klee_passed", "klee_total", "llm_passed", "llm_total"]:
    if col in stages.columns:
        stages[col] = pd.to_numeric(stages[col], errors="coerce").fillna(0).astype(int)

# ---- Initial failures at compiling (aggregate robustly per key) ----
KEY = ["file", "model", "config"]
init_rows = stages[stages["stage"].astype(str).str.lower() == "compiling"].copy()

if init_rows.empty:
    print("\n[1] Initial triggering at 'compiling': no rows found.")
else:
    init_agg = init_rows.groupby(KEY, as_index=False).agg({
        "klee_passed": "sum", "klee_total": "sum",
        "llm_passed": "sum",  "llm_total":  "sum"
    })
    g1 = init_agg.copy()
    g1["fail_klee"] = g1["klee_passed"] < g1["klee_total"]
    g1["fail_llm"]  = g1["llm_passed"]  < g1["llm_total"]

    print("\n[1] Initial triggering at 'compiling' (config=full) — per model" if CONFIG_FILTER
          else "\n[1] Initial triggering at 'compiling' — per model")

    models = sorted(g1["model"].unique())
    for model, sub in g1.groupby("model"):
        nU = len(sub)
        nK = int(sub["fail_klee"].sum())
        nL = int(sub["fail_llm"].sum())
        nBoth = int((sub["fail_klee"] & sub["fail_llm"]).sum())
        print(f"\nModel: {model}")
        print(f"  Universe:       {nU}")
        print(f"  Failed by KLEE: {p(nK, nU)}")
        print(f"  Failed by LLM:  {p(nL, nU)}")
        print(f"  Both:           {p(nBoth, nU)}")

    # ---- Per-model Venn PDFs ----
    for model in models:
        sub = g1[g1["model"] == model]
        nK = int(sub["fail_klee"].sum())
        nL = int(sub["fail_llm"].sum())
        nBoth = int((sub["fail_klee"] & sub["fail_llm"]).sum())

        fig, ax = plt.subplots(figsize=(4.0, 3.8))
        venn2(subsets=(nK - nBoth, nL - nBoth, nBoth), set_labels=("", ""), ax=ax)
        ax.set_title(""); ax.set_xlabel(""); ax.set_ylabel("")
        ax.set_xticks([]); ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_visible(False)

        pdf_name = f"{safe_filename(model)}.pdf"
        plt.tight_layout(pad=0.5)
        plt.savefig(pdf_name)
        plt.close()
        print(f"  -> Venn saved: {pdf_name}")
