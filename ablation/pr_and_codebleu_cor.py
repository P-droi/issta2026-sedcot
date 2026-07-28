#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from pathlib import Path
import re
import numpy as np
import pandas as pd
import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.ticker import MultipleLocator, FormatStrFormatter
from matplotlib.backends.backend_pdf import PdfPages

mpl.rcParams.update({
    "font.family": "Times New Roman",
    "font.size": 10,
    "axes.titlesize": 11,
    "axes.labelsize": 10,
    "xtick.labelsize": 9,
    "ytick.labelsize": 9,
    "legend.fontsize": 9,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "axes.linewidth": 0.5,
    "xtick.major.width": 0.5,
    "ytick.major.width": 0.5,
    "savefig.dpi": 300,
})

# -----------------------------
# Fixed defaults (edit here if needed)
# -----------------------------
INPUT_CODEBLEU = Path("ablation.csv")
INPUT_LLM_EVAL = Path("ablation_llm_eval.csv")
CONFIG_FILTER = "full"
PASS_BINS = None
NBINS = 5
NCOLS = 4
OUT_CODEBLEU = Path("boxplots_codebleu_4_per_row.pdf")
OUT_LLM_EVAL = Path("boxplots_llmeval_4_per_row.pdf")

# -----------------------------
# Utilities
# -----------------------------
def shorten_name(name: str, maxlen: int = 30) -> str:
    name = name.replace(",", ".")
    parts = name.split("-")
    if len(parts) > 3:
        name = "-".join(parts[:3])
    if len(name) > maxlen:
        name = name[:maxlen] + "…"
    return name.strip()

def normalize_model(name: str) -> str:
    s = str(name).strip()
    s = s.replace(",", ".")
    key = s.lower()
    mapping = {
        "gemma-3-27b-it": "Gemma-3",
        "gpt-4o-mini-2024-07-18": "GPT-4o-mini",
        "llama-3.3-70b-instruct": "Llama-3.3",
        "qwen-2.5-coder-32b-instruct": "Qwen-2.5-coder",
    }
    return mapping.get(key, s)

def safe_filename(name: str, replacement: str = "_") -> str:
    import re
    name = re.sub(r'[\/\\\:\*\?"<>\|\x00-\x1f]', replacement, name)
    name = name.replace("…", "_")
    name = name.strip(" .")
    return name if name else "model"

def require_columns(df: pd.DataFrame, required: set[str]) -> pd.DataFrame:
    df = df.copy()
    df.columns = [c.strip() for c in df.columns]
    rename_map = {}
    for want in required:
        match = next((c for c in df.columns if c.lower() == want), None)
        if match and match != want:
            rename_map[match] = want
    if rename_map:
        df = df.rename(columns=rename_map)
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Missing required columns: {sorted(missing)}")
    return df


def load_plot_df(path: Path, metric_col: str) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(path)
    df = pd.read_csv(path).copy()
    df = require_columns(df, {"configuration", "model", "task", "total_tests", "passed", metric_col})

    if CONFIG_FILTER is not None:
        df = df[df["configuration"].astype(str).str.strip().str.lower()
                == str(CONFIG_FILTER).strip().lower()].copy()

    for c in ("total_tests", "passed", metric_col):
        df[c] = pd.to_numeric(df[c], errors="coerce")

    df["pass_ratio"] = np.where(
        (df["total_tests"] > 0) & (~df["total_tests"].isna()),
        df["passed"] / df["total_tests"],
        np.nan
    )

    df = df.dropna(subset=["pass_ratio", metric_col, "model"]).copy()
    df["modell"] = df["model"].astype(str).apply(normalize_model).apply(shorten_name)
    return df.rename(columns={"pass_ratio": "val1", metric_col: "val2"})[["modell", "val1", "val2"]]

def parse_bins(bins_arg: str | None, nbins: int = 5) -> np.ndarray:
    if bins_arg:
        edges = [float(x.strip()) for x in bins_arg.split(",")]
        if len(edges) < 2:
            raise ValueError("--bins needs at least 2 edges.")
        return np.array(edges, dtype=float)
    else:
        return np.linspace(0.0, 1.0, nbins + 1)

# (box_stats removed; not used in this variant)

# -----------------------------
# Plot PDF
# -----------------------------
def boxplots_models_row_pdf(
    df: pd.DataFrame,
    outfile: Path,
    bins: np.ndarray | None = None,
    xcol: str = "val1",
    ycol: str = "val2",
    groupcol: str = "modell",
    ncols: int = 4,
    y_limits: tuple[float, float] = (0.0, 0.6),
    y_major: float = 0.1,
    y_minor: float = 0.05,
):
    if bins is None:
        bins = np.array([0.0, 0.2, 0.4, 0.6, 0.8, 1.0], dtype=float)

    df = df.assign(_bin=pd.cut(df[xcol], bins=bins, include_lowest=True, right=True))
    all_bins = list(df["_bin"].cat.categories)
    groups = [(m, g[[xcol, ycol, "_bin"]].dropna(subset=[xcol, ycol, "_bin"]))
              for m, g in df.groupby(groupcol)]

    ymin, ymax = y_limits
    major_locator = MultipleLocator(y_major)
    minor_locator = MultipleLocator(y_minor)
    x_positions_all = [i + 1 for i in range(len(all_bins))]

    if np.allclose(bins, np.linspace(0, 1, 6)):
        x_labels = ["0-20%", "20-40%", "40-60%", "60-80%", "80-100%"]
    else:
        def _fmt_pct(x: float) -> str:
            return f"{x*100:.0f}%"
        x_labels = [f"{_fmt_pct(iv.left)}-{_fmt_pct(iv.right)}" for iv in all_bins]

    outfile = Path(outfile)
    outfile.parent.mkdir(parents=True, exist_ok=True)

    single_w, single_h = 2.2, 1.6
    fig_w = single_w * ncols
    fig_h = single_h

    def _page_chunks(seq, k):
        for i in range(0, len(seq), k):
            yield seq[i:i+k]

    with PdfPages(outfile) as pdf:
        for chunk in _page_chunks(groups, ncols):
            fig, axes = plt.subplots(1, ncols, figsize=(fig_w, fig_h))
            if ncols == 1:
                axes = [axes]
            for ax in axes:
                ax.set_visible(False)

            for ax, (model, g) in zip(axes, chunk):
                ax.set_visible(True)
                data_for_boxes = []
                for interval in all_bins:
                    vals = g.loc[g["_bin"] == interval, ycol].dropna().values
                    data_for_boxes.append(vals)

                plot_positions = [i + 1 for i, arr in enumerate(data_for_boxes) if arr.size > 0]
                plot_data = [arr for arr in data_for_boxes if arr.size > 0]

                if plot_data:
                    ax.boxplot(
                        plot_data,
                        positions=plot_positions,
                        widths=0.55,
                        patch_artist=False,
                        showfliers=False,
                        medianprops={"linewidth": 0.9},
                        whiskerprops={"linewidth": 0.8},
                        capprops={"linewidth": 0.8},
                        boxprops={"linewidth": 0.8},
                    )

                ax.set_xticks(x_positions_all)
                ax.set_xticklabels(x_labels, rotation=35, ha="right", fontsize=10, fontweight="bold")
                ax.set_ylim(ymin, ymax)
                ax.yaxis.set_major_locator(major_locator)
                ax.yaxis.set_minor_locator(minor_locator)
                ax.yaxis.set_major_formatter(FormatStrFormatter("%.1f"))
                ax.grid(axis="y", which="major", linestyle=":", linewidth=0.5, alpha=0.6)
                ax.grid(axis="y", which="minor", linestyle=":", linewidth=0.35, alpha=0.4)
                ax.set_xlim(0.5, len(all_bins) + 0.5)
                ax.tick_params(axis="y", labelsize=10)
                plt.setp(ax.get_yticklabels(), fontweight="bold")
                ax.set_title(str(model), fontsize=12, fontweight="bold", pad=2)
                ax.set_xlabel("")
                ax.set_ylabel("")

            plt.tight_layout(pad=0.6, w_pad=0.8)
            pdf.savefig(fig, bbox_inches="tight")
            plt.close(fig)

    print(f"Saved plot to {outfile}")

def main():
    bins = parse_bins(PASS_BINS, nbins=NBINS)

    if INPUT_CODEBLEU.exists():
        df_codebleu = load_plot_df(INPUT_CODEBLEU, "codebleu")
        boxplots_models_row_pdf(
            df_codebleu,
            outfile=OUT_CODEBLEU,
            bins=bins,
            xcol="val1",
            ycol="val2",
            groupcol="modell",
            ncols=NCOLS,
            y_limits=(0.0, 0.6),
            y_major=0.1,
            y_minor=0.05,
        )
    else:
        print(f"Missing CodeBLEU input: {INPUT_CODEBLEU}")

    llm_path = INPUT_LLM_EVAL if INPUT_LLM_EVAL.exists() else INPUT_CODEBLEU
    if llm_path.exists():
        try:
            df_llm = load_plot_df(llm_path, "llm_eval")
        except ValueError as exc:
            print(f"Skipping LLM eval plot: {exc}")
            df_llm = None
        if df_llm is not None:
            boxplots_models_row_pdf(
                df_llm,
                outfile=OUT_LLM_EVAL,
                bins=bins,
                xcol="val1",
                ycol="val2",
                groupcol="modell",
                ncols=NCOLS,
                y_limits=(1.0, 5.0),
                y_major=1.0,
                y_minor=0.5,
            )
    else:
        print(f"Missing LLM eval input: {INPUT_LLM_EVAL}")

if __name__ == "__main__":
    main()
