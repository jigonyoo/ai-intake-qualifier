#!/usr/bin/env python3
"""Run the intake pipeline over the sample leads and write outputs.

Usage:
    python run_demo.py                 # offline, deterministic (no API key needed)
    python run_demo.py --mode openai   # uses OPENAI_API_KEY if set, else falls back
    python run_demo.py --in data/sample_leads.json --out sample_output
"""
from __future__ import annotations

import argparse
import csv
import json
import os
from pathlib import Path

from pipeline import process_batch


def _write_json(path: Path, leads) -> None:
    payload = [ql.to_dict() for ql in leads]
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str))


def _write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        path.write_text("")
        return
    fields = list(rows[0].keys())
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    ap = argparse.ArgumentParser(description="AI Intake Qualifier demo")
    ap.add_argument("--in", dest="infile", default="data/sample_leads.json")
    ap.add_argument("--out", dest="outdir", default="sample_output")
    ap.add_argument("--mode", choices=["offline", "openai"], default="offline")
    args = ap.parse_args()

    rows = json.loads(Path(args.infile).read_text())
    leads = process_batch(rows, mode=args.mode)

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    _write_json(outdir / "structured.json", leads)

    auto = [ql.to_row() for ql in leads if not ql.validation.needs_review]
    review = [ql.to_row() for ql in leads if ql.validation.needs_review]
    _write_csv(outdir / "qualified_leads.csv", auto)
    _write_csv(outdir / "review_queue.csv", review)

    # console summary
    print(f"\nProcessed {len(leads)} leads (mode={args.mode})")
    print(f"  auto-routed : {len(auto)}")
    print(f"  need review : {len(review)}")
    print("-" * 72)
    for ql in leads:
        flag = "REVIEW" if ql.validation.needs_review else "auto  "
        print(f"[{flag}] {ql.lead_id}  {ql.tier:11s} score={ql.score:3d} "
              f"conf={ql.validation.confidence:.2f}  {ql.category}")
        if ql.validation.needs_review:
            print(f"          ↳ {', '.join(ql.validation.reasons)}")
    print("-" * 72)
    print(f"Outputs written to {outdir}/ "
          f"(structured.json, qualified_leads.csv, review_queue.csv)")


if __name__ == "__main__":
    main()
