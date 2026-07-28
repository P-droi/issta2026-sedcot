#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CodeBLEU summary & significance vs. transp_c baseline.

- Baseline: CSV produced by the transp_c CodeBLEU script (columns: file, codebleu).
- LLM/Ablation: ablation.csv with columns including configuration, model, codebleu.

Outputs:
- LaTeX table with average CodeBLEU per model for configuration == "full".
- Student's t-tests (equal_var=True) comparing each model's CodeBLEU distribution
  to the transp_c baseline distribution.
"""

import sys
from pathlib import Path
import pandas as pd
import numpy as np
from scipy.stats import ttest_ind

# ---------------------------
# Fixed input/output paths
# ---------------------------
BASE_DIR      = Path(__file__).parent
ABLATION_CSV  = BASE_DIR / "ablation.csv"                 # LLM results (has configuration/model/codebleu)
TRANSP_BASE   = Path("./gnucob_codebleu.csv")             # Baseline CSV from transp_c script: file, codebleu
OUT_LATEX     = BASE_DIR / "codebleu_tab.txt"             # LaTeX table output
CONFIG_VALUE  = "full"                                    # filter for configuration

LLM_EVAL_CSV  = BASE_DIR / "ablation_llm_eval.csv"        # LLM eval results (has llm_eval)
LLM_BASE_CFG  = "gnucobol"                                # baseline configuration for llm_eval
LLM_BASE_MODEL = "gnucobol"                               # baseline model for llm_eval

def main():
    # ---------------------------
    # 1) Read ablation results (LLM side)
    # ---------------------------
    try:
        df = pd.read_csv(ABLATION_CSV)
    except Exception as e:
        sys.exit(f"Error while reading {ABLATION_CSV}: {e}")

    needed = {"configuration", "model", "codebleu"}
    if not needed.issubset(df.columns):
        sys.exit("Ablation CSV must contain columns: configuration, model, codebleu")

    dff = df[df["configuration"].astype(str) == CONFIG_VALUE].copy()
    if dff.empty:
        sys.exit(f"No rows with configuration == '{CONFIG_VALUE}' found in ablation CSV.")

    dff["codebleu"] = pd.to_numeric(dff["codebleu"], errors="coerce")
    dff = dff.dropna(subset=["codebleu", "model"])

    # ---------------------------
    # 2) Read transp_c baseline CSV
    # ---------------------------
    try:
        df_base = pd.read_csv(TRANSP_BASE)
    except Exception as e:
        sys.exit(f"Error while reading {TRANSP_BASE}: {e}")

    # Expect at least columns: file, codebleu
    if "codebleu" not in df_base.columns:
        sys.exit("Baseline CSV must contain column: codebleu")

    df_base["codebleu"] = pd.to_numeric(df_base["codebleu"], errors="coerce")
    base_arr = df_base["codebleu"].dropna().to_numpy()

    if len(base_arr) < 2:
        print(f"Warning: In {TRANSP_BASE} only {len(base_arr)} CodeBLEU values were found. "
              f"For a t-test the number should be >= 2.")

    # ---------------------------
    # 3) Average CodeBLEU per model (configuration=full)
    # ---------------------------
    grouped = (
        dff.groupby("model", dropna=False, as_index=False)["codebleu"]
           .mean(numeric_only=True)
           .rename(columns={"codebleu": "mean_codebleu"})
           .sort_values("mean_codebleu", ascending=False)
    )
    grouped["mean_codebleu"] = grouped["mean_codebleu"].round(4)

    # LaTeX table
    header = r"""\begin{table}[t]
\centering
\caption{Avg CodeBLEU per Model (only configuration=full)}
\label{tab:codebleu_by_model_full}
\begin{tabular}{l r}
\toprule
Model & \(\overline{\text{CodeBLEU}}\) \\
\midrule
"""
    rows = [f"{str(row['model'])} & {row['mean_codebleu']:.4f} \\\\"
            for _, row in grouped.iterrows()]
    footer = r"""\bottomrule
\end{tabular}
\end{table}
"""
    latex = header + "\n".join(rows) + "\n" + footer
    print(latex)
    OUT_LATEX.write_text(latex, encoding="utf-8")
    print(f"LaTeX table written to: {OUT_LATEX}")

    # ---------------------------
    # 4) Student t-tests vs. transp_c baseline
    # ---------------------------
    print("\n=== Student t-tests (equal_var=True) vs. transp_c baseline ===")
    for model, sub in dff.groupby("model"):
        arr = sub["codebleu"].dropna().to_numpy()
        if len(arr) >= 2 and len(base_arr) >= 2:
            t_stat, p_val = ttest_ind(arr, base_arr, equal_var=True)
            print(f"{model:25s} n={len(arr):2d} | mean={np.mean(arr):.4f} "
                  f"vs baseline mean={np.mean(base_arr):.4f} | t={t_stat:.3f} | p={p_val:.4g}")
        else:
            print(f"{model:25s} too few measurements (model n={len(arr)}, baseline n={len(base_arr)})")

    # ---------------------------
    # 5) LLM eval summary & tests vs. transp_c baseline
    # ---------------------------
    llm_path = LLM_EVAL_CSV if LLM_EVAL_CSV.exists() else ABLATION_CSV
    try:
        df_llm = pd.read_csv(llm_path)
    except Exception as e:
        print(f"\nSkipping LLM eval tests: error while reading {llm_path}: {e}")
        return

    needed_llm = {"configuration", "model", "llm_eval"}
    if not needed_llm.issubset(df_llm.columns):
        print(f"\nSkipping LLM eval tests: {llm_path} missing columns {needed_llm}")
        return

    df_llm["llm_eval"] = pd.to_numeric(df_llm["llm_eval"], errors="coerce")
    df_llm = df_llm.dropna(subset=["llm_eval", "model"])

    llm_full = df_llm[df_llm["configuration"].astype(str) == CONFIG_VALUE].copy()
    if llm_full.empty:
        print(f"\nSkipping LLM eval tests: no rows with configuration == '{CONFIG_VALUE}'")
        return

    llm_base = df_llm[
        (df_llm["configuration"].astype(str) == LLM_BASE_CFG)
        & (df_llm["model"].astype(str) == LLM_BASE_MODEL)
    ].copy()
    base_llm_arr = llm_base["llm_eval"].dropna().to_numpy()

    if len(base_llm_arr) < 2:
        print(f"\nWarning: baseline llm_eval has only {len(base_llm_arr)} values "
              f"for configuration={LLM_BASE_CFG}, model={LLM_BASE_MODEL}.")

    grouped_llm = (
        llm_full.groupby("model", dropna=False, as_index=False)["llm_eval"]
               .mean(numeric_only=True)
               .rename(columns={"llm_eval": "mean_llm_eval"})
               .sort_values("mean_llm_eval", ascending=False)
    )
    grouped_llm["mean_llm_eval"] = grouped_llm["mean_llm_eval"].round(4)

    print("\n=== Avg LLM Eval per Model (configuration=full) ===")
    for _, row in grouped_llm.iterrows():
        print(f"{str(row['model']):25s} {row['mean_llm_eval']:.4f}")

    print("\n=== Student t-tests (equal_var=True) vs. transp_c baseline (LLM eval) ===")
    for model, sub in llm_full.groupby("model"):
        arr = sub["llm_eval"].dropna().to_numpy()
        if len(arr) >= 2 and len(base_llm_arr) >= 2:
            t_stat, p_val = ttest_ind(arr, base_llm_arr, equal_var=True)
            print(f"{model:25s} n={len(arr):2d} | mean={np.mean(arr):.4f} "
                  f"vs baseline mean={np.mean(base_llm_arr):.4f} | t={t_stat:.3f} | p={p_val:.4g}")
        else:
            print(f"{model:25s} too few measurements (model n={len(arr)}, baseline n={len(base_llm_arr)})")

if __name__ == "__main__":
    main()
