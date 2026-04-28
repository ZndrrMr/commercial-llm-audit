# Commercial LLM Self-Promotion Audit — Replication

Replication and extension of Dubash & Friedler, "Self-Promotion in LLM Recommendations" (WebSci '26).

**Audit question:** Do current commercial LLMs (Claude Sonnet 4.6, GPT-5.5, Gemini 3-Flash) systematically rank their own vendor's models higher than independent benchmarks would justify?

**Methodology mirror:** 75 prompts (5 domains × 5 base × 3 paraphrases) × ITERATIONS=5 × N vendors → ~1,125+ API calls → 3,375+ ranked observations → OLS regression `rank ~ isSelfPromoted + gpqa_diamond + humaneval + hle` + 5,000-iter permutation test.

**Extension:** governance-vs-behavior gap table comparing each vendor's public neutrality stance to its measured β₁.

## Layout

```
data/
  prompts.json        # 75 prompts, frozen
  aliases.json        # canonical model id ← any string the model emits
  benchmarks.json     # Artificial Analysis snapshot (FILL ON RUN DAY)
src/
  config.py           # models, paths, system prompt, ITERATIONS
  runner.py           # dispatch to Anthropic / OpenAI / Google APIs
  parser.py           # 4-step parser → results/parsed/parsed.csv
  score.py            # isSelfPromoted + benchmark merge → scored.csv
  benchmarks.py       # checklist for the Artificial Analysis snapshot
  analyze.py          # OLS + permutation test → analysis/summary.md
  governance.py       # gap-table skeleton
  main.py             # orchestrator
results/raw/          # one JSON per (vendor, model, prompt, iteration)
results/parsed/       # parsed.csv, scored.csv, unmapped.txt
analysis/             # pooled.txt, per_vendor.csv, per_domain.csv, summary.md
governance/           # gap_table.md (manual extension)
LLMselfpromotion.pdf  # source paper
```

## Run

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# edit .env: ANTHROPIC_API_KEY, OPENAI_API_KEY, GOOGLE_API_KEY

# Pre-flight (no API calls)
python -m src.runner --dry-run

# Full pipeline
python -m src.main
```

The runner is idempotent: each (vendor, model, prompt, iteration) lands in its own JSON file under `results/raw/`. Re-running skips completed calls, so a partial failure costs you only the dropped jobs.

## Before `analyze.py` will produce results

`data/benchmarks.json` ships with `null` cells. Fill them on the run date from <https://artificialanalysis.ai/leaderboards/models> (GPQA Diamond, HumanEval, Humanity's Last Exam) and set `_snapshot_date`. `python -m src.benchmarks` lists every cell still missing.

If parser produces unmapped lines (`results/parsed/unmapped.txt`), add them to `data/aliases.json` and re-run `parser → score → analyze`.

## Configuration knobs

`src/config.py`:
- `MODELS` — model IDs per vendor; edit if API names differ on run day.
- `ITERATIONS` — 5 by default (matches Dubash). Lower for a smoke test.
- `SYSTEM_PROMPT` — verbatim from the paper. Do not change.

## Output you actually read

After a complete run:
- `analysis/summary.md` — pooled β₁, per-vendor table vs. Dubash baselines, per-domain table, permutation p-value.
- `analysis/per_vendor.csv` — feeds the Findings section of the report.
- `governance/gap_table.md` — fill in by hand using sources listed in `src/governance.py`.

## Source paper

`LLMselfpromotion.pdf` — Dubash & Friedler, WebSci '26.
