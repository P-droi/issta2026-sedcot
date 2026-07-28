#!/usr/bin/env python3
"""
Extract coverage statistics from a log file and write them to CSV.

This script parses a test generation log file (e.g. from gcov or a similar
coverage tool) to extract per-file coverage percentages for:
- Lines
- Branches
- Taken at least once
- Calls

It then writes the coverage summary into a CSV file with columns:
["File", "Lines", "Branches", "Taken", "Calls"]

Additionally, it computes descriptive statistics (average, min, max) across
all files and prints them to stdout.

Input
-----
- log_path: Plaintext log with coverage info, must contain repeated blocks like:
    File 'p123.c'
    Lines executed:...%
    Branches executed:...%
    Taken at least once:...%
    Calls executed:...%

Output
------
- coverage_summary.csv with per-file coverage metrics.
- Printed summary statistics for each metric.
"""

import re
import csv
import matplotlib.pyplot as plt

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
path_prefix = "../tests/"

# Path to the coverage log file to parse.
log_path   = path_prefix + "testgen.log"
# Destination CSV file to store the parsed coverage summary.
output_csv = path_prefix + "coverage_summary.csv"

# ---------------------------------------------------------------------------
# Log parsing
# ---------------------------------------------------------------------------
with open(log_path, "r", encoding="utf-8") as f:
    text = f.read()

# Regex to capture coverage metrics from each file block.
block_re = re.compile(
    r"File '(?P<file>p\d+\.c)'\s*"
    r"Lines executed:(?P<Lines>[\d.]+)%.*?"
    r"Branches executed:(?P<Branches>[\d.]+)%.*?"
    r"Taken at least once:(?P<Taken>[\d.]+)%.*?"
    r"Calls executed:(?P<Calls>[\d.]+)%",
    re.DOTALL,
)

# Dictionary keyed by filename -> metric dictionary
data = {}
for m in block_re.finditer(text):
    fn = m.group("file")
    data[fn] = {
        "Lines":    float(m.group("Lines")),
        "Branches": float(m.group("Branches")),
        "Taken":    float(m.group("Taken")),
        "Calls":    float(m.group("Calls")),
    }

# ---------------------------------------------------------------------------
# Write CSV
# ---------------------------------------------------------------------------
with open(output_csv, "w", newline="", encoding="utf-8") as csvfile:
    writer = csv.writer(csvfile)
    writer.writerow(["File", "Lines", "Branches", "Taken", "Calls"])
    for fn, mets in sorted(data.items()):
        writer.writerow([fn, mets["Lines"], mets["Branches"], mets["Taken"], mets["Calls"]])

# ---------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------
def compute_stats(vals):
    """Compute average, minimum, and maximum of a numeric sequence.

    Parameters
    ----------
    vals : Sequence[float]
        Input values (coverage percentages).

    Returns
    -------
    dict
        Dictionary with keys:
        - "avg": arithmetic mean (float, 0 if empty)
        - "min": minimum value (float, 0 if empty)
        - "max": maximum value (float, 0 if empty)
    """
    return {
        "avg": sum(vals) / len(vals) if vals else 0,
        "min": min(vals)           if vals else 0,
        "max": max(vals)           if vals else 0,
    }

metrics = ["Lines", "Branches", "Taken", "Calls"]
stats = {}
for key in metrics:
    vals = [mets[key] for mets in data.values()]
    stats[key] = compute_stats(vals)

# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------
print("Statistics (Average, Min, Max):")
print(f"#Programs: {len(data)}")
for key in metrics:
    s = stats[key]
    print(f"{key:9s}: ⌀ {s['avg']:.2f}% | min {s['min']:.2f}% | max {s['max']:.2f}%")

print(f"\nCSV file saved as: {output_csv}")
