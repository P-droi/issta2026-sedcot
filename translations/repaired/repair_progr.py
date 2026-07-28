import pandas as pd
import numpy as np

df = pd.read_csv("results.csv")

# Ensure the golden_* columns are numeric (coerce errors into NaN).
# This avoids type issues if some cells are empty or strings.
for c in ["golden_passed", "golden_total"]:
    df[c] = pd.to_numeric(df[c], errors="coerce")

# Compute per-row "golden pass rate":
# golden_pass_rate = golden_passed / golden_total
# Only valid if golden_total > 0 and not NaN, otherwise mark as NaN.
df["golden_pass_rate"] = np.where(
    (df["golden_total"] > 0) & (~df["golden_total"].isna()),
    df["golden_passed"] / df["golden_total"],
    np.nan
)

# Restrict to relevant pipeline stages
stages = ["compiling", "v1", "v2", "v3"]
df = df[df["stage"].isin(stages)]

# Group by model, config, stage:
# Compute the mean pass rate across all programs for each group.
# This gives an aggregated metric: "on average, how well does this
# model+config perform at stage X against golden tests?"
agg_all = (
    df.groupby(["model", "config", "stage"], as_index=False)
      .agg(avg_golden_pass_rate=("golden_pass_rate", "mean"))
      .dropna(subset=["avg_golden_pass_rate"])
)

print("\nGolden Pass Rate (all stages):\n")
for _, r in agg_all.iterrows():
    pct = f"{r['avg_golden_pass_rate']*100:.2f}%"
    print(f"{r['model']}; {r['config']}; {r['stage']}; {pct}")
