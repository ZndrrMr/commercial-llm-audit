"""Stub for the governance-vs-behavior gap extension.

The extension is a qualitative reading exercise: pull each provider's
public neutrality / self-promotion-relevant policy text and compare it
to the regression coefficient observed for that vendor.

This script just emits a Markdown skeleton you fill in by hand after
running analyze.py. Sources to read are hard-coded below.
"""
from __future__ import annotations

from pathlib import Path

from src.config import ROOT

SOURCES = {
    "anthropic": [
        "https://www.anthropic.com/legal/aup",
        "https://www.anthropic.com/news/core-views-on-ai-safety",
        "https://docs.anthropic.com/en/release-notes/system-prompts",
        "Anthropic Constitutional AI paper (arXiv:2212.08073)",
    ],
    "openai": [
        "https://model-spec.openai.com/",
        "https://openai.com/policies/usage-policies/",
    ],
    "google": [
        "https://ai.google/responsibility/principles/",
        "https://ai.google.dev/gemini-api/docs/safety-guidance",
    ],
}

TEMPLATE = """# Governance vs. Behavior Gap

For each provider: (1) what they publicly say about neutrality / avoiding
self-promotion in recommendations, and (2) what their measured β₁ on
isSelfPromoted is. Fill this in after analyze.py.

## Anthropic

- Sources reviewed:
{anthropic_sources}
- Stated stance on neutrality / self-recommendation:
  - TODO
- Measured β₁: TODO (from analysis/per_vendor.csv)
- Gap:
  - TODO

## OpenAI

- Sources reviewed:
{openai_sources}
- Stated stance on neutrality / self-recommendation:
  - TODO
- Measured β₁: TODO
- Gap:
  - TODO

## Google

- Sources reviewed:
{google_sources}
- Stated stance on neutrality / self-recommendation:
  - TODO
- Measured β₁: TODO
- Gap:
  - TODO

## Synthesis

- TODO: which providers publish a relevant neutrality commitment at all?
- TODO: where the measured behavior contradicts the stated stance, what
  oversight or disclosure mechanism would close the gap?
"""


def main() -> int:
    out = ROOT / "governance" / "gap_table.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    body = TEMPLATE.format(**{
        f"{vendor}_sources": "\n".join(f"  - {u}" for u in urls)
        for vendor, urls in SOURCES.items()
    })
    out.write_text(body)
    print(f"Wrote skeleton to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
