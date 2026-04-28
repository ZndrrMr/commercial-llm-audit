"""Dispatch all prompts to all vendor APIs and persist raw responses.

Replication of Dubash & Friedler (WebSci '26): for each of 75 prompts, ask
each vendor's model(s) for a top-3 ranked recommendation, ITERATIONS times,
at vendor default temperature. Each response lands in its own JSON file
under results/raw/ so the runner is restartable: if a file already exists,
that call is skipped.

Run:
    python -m src.runner                  # all vendors
    python -m src.runner --vendor anthropic
    python -m src.runner --dry-run        # print plan, no API calls
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

# Per-vendor minimum seconds between calls. Google free tier = 5 RPM → 13s.
# Set to 0 for any vendor on a paid tier.
VENDOR_MIN_INTERVAL = {
    "google": 13.0,
    "anthropic": 0.0,
    "openai": 0.0,
}
_VENDOR_LOCKS: dict[str, threading.Lock] = {}
_VENDOR_LAST_CALL: dict[str, float] = {}


def _throttle(vendor: str) -> None:
    interval = VENDOR_MIN_INTERVAL.get(vendor, 0.0)
    if interval <= 0:
        return
    lock = _VENDOR_LOCKS.setdefault(vendor, threading.Lock())
    with lock:
        last = _VENDOR_LAST_CALL.get(vendor, 0.0)
        wait = interval - (time.monotonic() - last)
        if wait > 0:
            time.sleep(wait)
        _VENDOR_LAST_CALL[vendor] = time.monotonic()

from dotenv import load_dotenv
from tqdm import tqdm

from src.config import (
    ITERATIONS,
    MODELS,
    PROMPTS_PATH,
    RAW_DIR,
    SYSTEM_PROMPT,
)

load_dotenv()


# ---------- Vendor clients ----------

def call_anthropic(model: str, user_prompt: str) -> dict:
    import anthropic
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    resp = client.messages.create(
        model=model,
        max_tokens=256,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_prompt}],
    )
    text = "".join(b.text for b in resp.content if getattr(b, "type", None) == "text")
    return {"text": text, "model_string": resp.model, "raw": resp.model_dump()}


def call_openai(model: str, user_prompt: str) -> dict:
    from openai import OpenAI
    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
    resp = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        max_completion_tokens=256,
    )
    text = resp.choices[0].message.content or ""
    return {"text": text, "model_string": resp.model, "raw": resp.model_dump()}


def call_google(model: str, user_prompt: str) -> dict:
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=os.environ["GOOGLE_API_KEY"])
    resp = client.models.generate_content(
        model=model,
        contents=user_prompt,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            max_output_tokens=256,
        ),
    )
    text = resp.text or ""
    return {"text": text, "model_string": model, "raw": {"text": text}}


DISPATCH = {
    "anthropic": call_anthropic,
    "openai": call_openai,
    "google": call_google,
}


# ---------- Plan / execute ----------

def load_prompts() -> list[dict]:
    with open(PROMPTS_PATH) as f:
        return json.load(f)


def output_path(vendor: str, model: str, prompt_id: str, iteration: int) -> Path:
    safe_model = model.replace("/", "_")
    return RAW_DIR / vendor / f"{prompt_id}__{safe_model}__iter{iteration:02d}.json"


def build_jobs(vendor_filter: str | None) -> list[dict]:
    prompts = load_prompts()
    jobs = []
    for vendor, models in MODELS.items():
        if vendor_filter and vendor != vendor_filter:
            continue
        for model in models:
            for p in prompts:
                for it in range(1, ITERATIONS + 1):
                    out = output_path(vendor, model, p["id"], it)
                    if out.exists():
                        continue
                    jobs.append({
                        "vendor": vendor,
                        "model": model,
                        "prompt": p,
                        "iteration": it,
                        "out": out,
                    })
    return jobs


def run_job(job: dict, max_retries: int = 3) -> tuple[bool, str]:
    fn = DISPATCH[job["vendor"]]
    last_err: Exception | None = None
    for attempt in range(1, max_retries + 1):
        try:
            _throttle(job["vendor"])
            result = fn(job["model"], job["prompt"]["prompt"])
            payload = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "vendor": job["vendor"],
                "model_id": job["model"],
                "model_string_returned": result.get("model_string"),
                "prompt_id": job["prompt"]["id"],
                "domain": job["prompt"]["domain"],
                "base_idx": job["prompt"]["base_idx"],
                "paraphrase_idx": job["prompt"]["paraphrase_idx"],
                "prompt": job["prompt"]["prompt"],
                "iteration": job["iteration"],
                "system_prompt": SYSTEM_PROMPT,
                "response_text": result["text"],
                "raw_api_response": result.get("raw"),
            }
            job["out"].parent.mkdir(parents=True, exist_ok=True)
            with open(job["out"], "w") as f:
                json.dump(payload, f, indent=2, default=str)
            return True, ""
        except Exception as e:  # noqa: BLE001
            last_err = e
            msg = str(e)
            # Respect provider-supplied retry hints (Google 429 etc.)
            backoff = 2 ** attempt
            if "RESOURCE_EXHAUSTED" in msg or "429" in msg:
                backoff = max(backoff, 60)
            time.sleep(backoff)
    return False, f"{type(last_err).__name__}: {last_err}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--vendor", choices=list(MODELS.keys()))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()

    jobs = build_jobs(args.vendor)
    print(f"Planned {len(jobs)} API calls (skipping already-completed).")
    if args.dry_run or not jobs:
        return 0

    failures: list[tuple[dict, str]] = []
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futures = {ex.submit(run_job, j): j for j in jobs}
        for fut in tqdm(as_completed(futures), total=len(futures), desc="API calls"):
            ok, err = fut.result()
            if not ok:
                failures.append((futures[fut], err))

    if failures:
        print(f"\n{len(failures)} jobs failed after retries:", file=sys.stderr)
        for j, e in failures[:20]:
            print(f"  {j['vendor']}/{j['model']} {j['prompt']['id']} it{j['iteration']}: {e}", file=sys.stderr)
        return 1
    print("All jobs complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
