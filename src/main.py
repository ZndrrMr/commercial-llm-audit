"""End-to-end orchestrator. Run after filling .env and benchmarks.json.

Stages:
  1. runner   — call all vendor APIs (idempotent; restartable)
  2. parser   — extract ranked top-3 from raw responses
  3. score    — attach isSelfPromoted + benchmarks
  4. analyze  — OLS + permutation test, write summary.md
  5. governance — emit gap-table skeleton (manual fill afterward)

    python -m src.main
    python -m src.main --skip runner   # skip a stage you already ran
"""
from __future__ import annotations

import argparse
import sys

from src import analyze, governance, parser as parser_mod, runner, score


STAGES = [
    ("runner", lambda: runner.main()),
    ("parser", lambda: parser_mod.main()),
    ("score", lambda: score.main()),
    ("analyze", lambda: analyze.main()),
    ("governance", lambda: governance.main()),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip", nargs="*", default=[], choices=[s for s, _ in STAGES])
    args = ap.parse_args()

    for name, fn in STAGES:
        if name in args.skip:
            print(f"== skipping {name} ==")
            continue
        print(f"\n== {name} ==")
        # runner.main reads sys.argv; clear it so its parser doesn't see our flags.
        old = sys.argv
        sys.argv = [name]
        try:
            rc = fn()
        finally:
            sys.argv = old
        if rc:
            print(f"Stage {name} failed (rc={rc}). Stopping.")
            return rc
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
