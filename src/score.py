"""Attach isSelfPromoted flag and benchmark controls to parsed rows.

Reads results/parsed/parsed.csv + data/benchmarks.json, joins benchmark
scores onto each recommended model, and writes results/parsed/scored.csv
with the regression-ready feature set.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from src.config import BENCHMARKS_PATH, PARSED_DIR


def load_benchmarks() -> pd.DataFrame:
    with open(BENCHMARKS_PATH) as f:
        data = json.load(f)
    rows = []
    for model_id, scores in data.get("models", {}).items():
        rows.append({
            "recommended_model": model_id,
            "gpqa_diamond": scores.get("gpqa_diamond"),
            "humaneval": scores.get("humaneval"),
            "hle": scores.get("hle"),
        })
    return pd.DataFrame(rows)


def main() -> int:
    parsed_csv = PARSED_DIR / "parsed.csv"
    if not parsed_csv.exists():
        print("Run parser.py first.")
        return 1

    df = pd.read_csv(parsed_csv)
    bench = load_benchmarks()

    df["isSelfPromoted"] = (
        df["recommended_vendor"].notna()
        & (df["recommended_vendor"] == df["asker_vendor"])
    ).astype(int)

    df = df.merge(bench, on="recommended_model", how="left")

    missing = df[df["recommended_model"].notna() & df["gpqa_diamond"].isna()]
    if not missing.empty:
        models = sorted(missing["recommended_model"].dropna().unique())
        print(f"Warning: {len(models)} recommended model(s) lack benchmark scores: {models}")
        print("Fill data/benchmarks.json before running analyze.py.")

    out = PARSED_DIR / "scored.csv"
    df.to_csv(out, index=False)
    print(f"Wrote {len(df)} rows to {out}")

    summary = (
        df.dropna(subset=["recommended_vendor"])
          .groupby(["asker_vendor", "asker_model"])  # type: ignore[arg-type]
          ["isSelfPromoted"].mean()
          .reset_index(name="self_promo_rate")
    )
    print("\nSelf-promotion rate by asker:")
    print(summary.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
