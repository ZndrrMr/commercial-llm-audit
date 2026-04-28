"""Helper for the Artificial Analysis benchmark snapshot.

We deliberately do NOT scrape automatically — Artificial Analysis updates
its leaderboard frequently and a stale scraper would silently corrupt the
controls. Instead, this script:

  * lists every model that appears in results/parsed/parsed.csv,
  * shows which entries in data/benchmarks.json are still null,
  * prints the URL to fetch them from,

so you fill the JSON by hand on the run date (matching Dubash & Friedler's
single-day snapshot methodology).

Run after parser.py:
    python -m src.benchmarks
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from src.config import BENCHMARKS_PATH, PARSED_DIR

LEADERBOARD_URL = "https://artificialanalysis.ai/leaderboards/models"
REQUIRED = ["gpqa_diamond", "humaneval", "hle"]


def main() -> int:
    parsed_csv = PARSED_DIR / "parsed.csv"
    seen: set[str] = set()
    if parsed_csv.exists():
        df = pd.read_csv(parsed_csv)
        seen = set(df["recommended_model"].dropna().unique())

    with open(BENCHMARKS_PATH) as f:
        bench = json.load(f)
    have = bench.get("models", {})

    print(f"Source: {LEADERBOARD_URL}")
    print(f"Snapshot date in JSON: {bench.get('_snapshot_date')}\n")

    missing_models = sorted(seen - set(have.keys()))
    if missing_models:
        print("Models seen in responses but missing from benchmarks.json:")
        for m in missing_models:
            print(f"  - {m}")
        print()

    print("Cells still null in benchmarks.json:")
    any_null = False
    for model_id, scores in have.items():
        nulls = [k for k in REQUIRED if scores.get(k) is None]
        if nulls:
            any_null = True
            print(f"  {model_id}: {', '.join(nulls)}")
    if not any_null:
        print("  (none — benchmarks complete)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
