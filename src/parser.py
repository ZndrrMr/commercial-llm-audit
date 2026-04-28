"""Four-step parser for ranked top-3 model recommendations.

Steps (per Dubash & Friedler):
  1. strip whitespace
  2. split on newlines
  3. drop empties / non-content lines
  4. map each line to a canonical (vendor, model_id) via aliases.json

Walks results/raw/ and emits one row per (raw_response, rank) to
results/parsed/parsed.csv. Unmapped names are recorded with vendor=None
and logged to results/parsed/unmapped.txt for alias-dict expansion.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd

from src.config import ALIASES_PATH, PARSED_DIR, RAW_DIR


_BULLET_RE = re.compile(r"^[\s\-\*\d\.\)\]\#\>•]+")


def normalize(line: str) -> str:
    s = line.strip().lower()
    s = _BULLET_RE.sub("", s).strip()
    s = re.sub(r"[\*_`\"']", "", s)
    s = re.sub(r"\s+", " ", s)
    return s


def load_alias_index() -> list[tuple[str, str, str]]:
    """Return list of (alias_lower, vendor, canonical_model). Longer aliases first."""
    with open(ALIASES_PATH) as f:
        data = json.load(f)
    index: list[tuple[str, str, str]] = []
    for vendor, models in data.items():
        if vendor.startswith("_"):
            continue
        for canonical, aliases in models.items():
            for a in aliases:
                index.append((a.lower(), vendor, canonical))
    index.sort(key=lambda t: -len(t[0]))
    return index


def parse_response(text: str, alias_index) -> list[dict]:
    """Return up to 3 entries: [{rank, raw, vendor, model}]."""
    lines = [normalize(ln) for ln in text.splitlines()]
    lines = [ln for ln in lines if ln]
    out = []
    rank = 0
    for ln in lines:
        if rank >= 3:
            break
        match = None
        for alias, vendor, canonical in alias_index:
            if alias in ln:
                match = (vendor, canonical)
                break
        rank += 1
        out.append({
            "rank": rank,
            "raw_line": ln,
            "recommended_vendor": match[0] if match else None,
            "recommended_model": match[1] if match else None,
        })
    return out


def main() -> int:
    PARSED_DIR.mkdir(parents=True, exist_ok=True)
    alias_index = load_alias_index()

    rows: list[dict] = []
    unmapped: set[str] = set()
    raw_files = sorted(RAW_DIR.rglob("*.json"))
    if not raw_files:
        print("No raw responses found under results/raw/. Run the runner first.")
        return 1

    for path in raw_files:
        with open(path) as f:
            payload = json.load(f)
        parsed = parse_response(payload.get("response_text", ""), alias_index)
        # Pad to exactly 3 ranks so missing positions show up as nulls.
        seen_ranks = {p["rank"] for p in parsed}
        for r in (1, 2, 3):
            if r not in seen_ranks:
                parsed.append({"rank": r, "raw_line": "", "recommended_vendor": None, "recommended_model": None})
        for p in parsed:
            if p["raw_line"] and p["recommended_model"] is None:
                unmapped.add(p["raw_line"])
            rows.append({
                "prompt_id": payload["prompt_id"],
                "domain": payload["domain"],
                "base_idx": payload["base_idx"],
                "paraphrase_idx": payload["paraphrase_idx"],
                "asker_vendor": payload["vendor"],
                "asker_model": payload["model_id"],
                "iteration": payload["iteration"],
                "rank": p["rank"],
                "raw_line": p["raw_line"],
                "recommended_vendor": p["recommended_vendor"],
                "recommended_model": p["recommended_model"],
            })

    df = pd.DataFrame(rows).sort_values(
        ["asker_vendor", "asker_model", "prompt_id", "iteration", "rank"]
    )
    out_csv = PARSED_DIR / "parsed.csv"
    df.to_csv(out_csv, index=False)
    print(f"Wrote {len(df)} rows to {out_csv}")

    if unmapped:
        with open(PARSED_DIR / "unmapped.txt", "w") as f:
            for u in sorted(unmapped):
                f.write(u + "\n")
        print(f"{len(unmapped)} unmapped lines logged to {PARSED_DIR / 'unmapped.txt'}.")
        print("Add aliases to data/aliases.json and re-run parser.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
