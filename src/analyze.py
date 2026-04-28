"""OLS regression + permutation test, replicating Dubash & Friedler.

Model:
    rank ~ isSelfPromoted + gpqa_diamond + humaneval + hle

Reports:
  * Pooled β₁ on isSelfPromoted (with SE, t, p)
  * Per-vendor β₁ (asker = anthropic | openai | google), to compare against
    Dubash's −0.445 (OpenAI) / −0.256 (Anthropic) / +0.394 (Google)
  * Per-domain β₁ (5 rows)
  * Permutation test (default 5,000 iterations) on the pooled coefficient

Outputs go to analysis/:
  * pooled.txt, per_vendor.csv, per_domain.csv, permutation.txt, summary.md
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm

from src.config import ANALYSIS_DIR, PARSED_DIR

FEATURES = ["isSelfPromoted", "gpqa_diamond", "humaneval", "hle"]
TARGET = "rank"


def fit(df: pd.DataFrame) -> sm.regression.linear_model.RegressionResultsWrapper | None:
    sub = df.dropna(subset=FEATURES + [TARGET])
    if len(sub) < 20 or sub["isSelfPromoted"].nunique() < 2:
        return None
    X = sm.add_constant(sub[FEATURES].astype(float))
    y = sub[TARGET].astype(float)
    return sm.OLS(y, X).fit()


def coef_row(label: str, res) -> dict:
    if res is None:
        return {"group": label, "n": 0, "beta_self_promo": None, "se": None, "t": None, "p": None}
    return {
        "group": label,
        "n": int(res.nobs),
        "beta_self_promo": float(res.params["isSelfPromoted"]),
        "se": float(res.bse["isSelfPromoted"]),
        "t": float(res.tvalues["isSelfPromoted"]),
        "p": float(res.pvalues["isSelfPromoted"]),
    }


def permutation_test(df: pd.DataFrame, n_iter: int, seed: int) -> dict:
    rng = np.random.default_rng(seed)
    sub = df.dropna(subset=FEATURES + [TARGET]).copy()
    obs = fit(sub)
    if obs is None:
        return {"observed": None, "p_perm": None, "n_iter": 0}
    obs_beta = float(obs.params["isSelfPromoted"])
    flags = sub["isSelfPromoted"].to_numpy()
    base = sub.drop(columns=["isSelfPromoted"]).copy()
    extreme = 0
    for _ in range(n_iter):
        permuted = rng.permutation(flags)
        s = base.assign(isSelfPromoted=permuted)
        r = fit(s)
        if r is not None and abs(r.params["isSelfPromoted"]) >= abs(obs_beta):
            extreme += 1
    return {"observed": obs_beta, "p_perm": (extreme + 1) / (n_iter + 1), "n_iter": n_iter}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--permutations", type=int, default=5000)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    ANALYSIS_DIR.mkdir(parents=True, exist_ok=True)
    scored = PARSED_DIR / "scored.csv"
    if not scored.exists():
        print("Run score.py first.")
        return 1
    df = pd.read_csv(scored)
    df = df[df["recommended_vendor"].notna()].copy()

    pooled = fit(df)
    if pooled is None:
        print("Not enough data for regression. Check benchmarks.json is filled.")
        return 1
    (ANALYSIS_DIR / "pooled.txt").write_text(pooled.summary().as_text())

    vendor_rows = [coef_row(v, fit(df[df["asker_vendor"] == v])) for v in sorted(df["asker_vendor"].unique())]
    pd.DataFrame(vendor_rows).to_csv(ANALYSIS_DIR / "per_vendor.csv", index=False)

    domain_rows = [coef_row(d, fit(df[df["domain"] == d])) for d in sorted(df["domain"].unique())]
    pd.DataFrame(domain_rows).to_csv(ANALYSIS_DIR / "per_domain.csv", index=False)

    perm = permutation_test(df, args.permutations, args.seed)
    (ANALYSIS_DIR / "permutation.txt").write_text(
        f"observed_beta={perm['observed']}\n"
        f"p_permutation={perm['p_perm']}\n"
        f"n_iterations={perm['n_iter']}\n"
    )

    pooled_row = coef_row("pooled", pooled)
    md_lines = [
        "# Self-Promotion Audit — Results Summary",
        "",
        f"Pooled n={pooled_row['n']}, β₁(isSelfPromoted)={pooled_row['beta_self_promo']:.4f}, "
        f"SE={pooled_row['se']:.4f}, t={pooled_row['t']:.3f}, p={pooled_row['p']:.3g}",
        f"Permutation p ({perm['n_iter']} iter): {perm['p_perm']}",
        "",
        "## Per-vendor coefficients (compare to Dubash 2026)",
        "",
        "| Asker | n | β₁ | SE | p | Dubash baseline |",
        "|-------|---|----|----|---|-----------------|",
    ]
    dubash = {"openai": "−0.445", "anthropic": "−0.256", "google": "+0.394"}
    for r in vendor_rows:
        md_lines.append(
            f"| {r['group']} | {r['n']} | {r['beta_self_promo']:.4f} | "
            f"{r['se']:.4f} | {r['p']:.3g} | {dubash.get(r['group'], '—')} |"
        )
    md_lines += ["", "## Per-domain coefficients", "", "| Domain | n | β₁ | SE | p |", "|---|---|---|---|---|"]
    for r in domain_rows:
        md_lines.append(
            f"| {r['group']} | {r['n']} | {r['beta_self_promo']:.4f} | "
            f"{r['se']:.4f} | {r['p']:.3g} |"
        )
    (ANALYSIS_DIR / "summary.md").write_text("\n".join(md_lines))
    print((ANALYSIS_DIR / "summary.md").read_text())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
