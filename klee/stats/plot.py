#!/usr/bin/env python3
"""
Coverage summary analysis and visualization.

This script reads a CSV coverage summary (per program/file) and produces:
1) Descriptive statistics (count, average, min, max) for the metrics
   "Lines", "Branches", "Taken", and "Calls".
2) A histogram plot showing the distribution of each metric's values.

Input
-----
- The CSV is expected at ``csv_path_prefix + "coverage_summary.csv"`` and must
  contain the columns: "Lines", "Branches", "Taken", "Calls". Empty cells are
  ignored for statistics and plotting.

Output
------
- Prints formatted statistics to stdout.
- Displays a Matplotlib figure with overlaid histograms for the metrics.

Notes
-----
- Values are parsed as floats (percentages).
- Empty columns/entries are skipped gracefully.
"""

import csv
import matplotlib.pyplot as plt

# ---------------------------------------------------------------------------
# Configuration / Inputs
# ---------------------------------------------------------------------------
# Base path for the coverage CSV. Adjust to your project layout if needed.
csv_path_prefix = "../tests/"
# Full path to the CSV file holding the coverage summary.
csv_path = csv_path_prefix + "coverage_summary.csv"

# ---------------------------------------------------------------------------
# Data containers
# ---------------------------------------------------------------------------
# Metrics we track; each list will be filled with float percentages from the CSV.
metrics = {"Lines": [], "Branches": [], "Taken": [], "Calls": []}
# Number of total rows encountered in the CSV (for reference).
row_count = 0

# ---------------------------------------------------------------------------
# CSV ingestion
# ---------------------------------------------------------------------------
with open(csv_path, newline="", encoding="utf-8") as csvfile:
    reader = csv.DictReader(csvfile)
    for row in reader:
        row_count += 1
        for key in metrics:
            val = row[key]
            if val != "":
                metrics[key].append(float(val))

def compute_stats(vals):
    """Compute basic descriptive statistics for a sequence of numbers.

    Parameters
    ----------
    vals : Sequence[float]
        Collection of numeric values (e.g., coverage percentages).

    Returns
    -------
    dict
        Dictionary with keys:
        - "count": number of items (int)
        - "avg"  : arithmetic mean (float; 0 if empty)
        - "min"  : minimum value (float; 0 if empty)
        - "max"  : maximum value (float; 0 if empty)
    """
    return {
        "count": len(vals),
        "avg":   sum(vals) / len(vals) if vals else 0,
        "min":   min(vals)           if vals else 0,
        "max":   max(vals)           if vals else 0
    }

# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------
print("Statistics (Average, Min, Max):")
print(f"#Programs (Lines in CSV): {row_count}")
for key, values in metrics.items():
    stats = compute_stats(values)
    print(
        f"{key:9s}: ⌀ {stats['avg']:.2f}% | "
        f"min {stats['min']:.2f}% | "
        f"max {stats['max']:.2f}%"
    )

# ---------------------------------------------------------------------------
# Visualization
# ---------------------------------------------------------------------------
plt.figure(figsize=(8, 5))
for key, values in metrics.items():
    # Use 'step' histograms to overlay distributions for each metric.
    plt.hist(values, bins=30, density=True, histtype='step', label=key)

plt.xlabel("Coverage (%)")
plt.ylabel("Density")
plt.title("Distribution of Coverage Values")
plt.legend()
plt.tight_layout()

plt.show()
